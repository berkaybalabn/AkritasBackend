"""Oyun motoru. Tüm kurallar burada; view'lar yalnızca bu fonksiyonları çağırır.

Tasarım:
* Arka plan işçisi yok. Zaman aşımları (cevap süresi, tur başlatmama, ilçe seçimi, bağlantı kopması,
  maç bitişi) "tembel" işlenir: her istek `advance(match, now)` çağırır, böylece süresi dolmuş her
  adım sırayla uygulanır. Bot hamleleri de aynı mekanizmayla planlanan zamanda uygulanır.
* Tüm fonksiyonlar `now` alır (testlerde zamanı kontrol etmek için). Çağıran, maçı
  `select_for_update` ile kilitleyip bir transaction içinde çağırmalıdır.
* Maç adımları (`Match.step`): idle -> answering -> (selecting) -> idle ...
"""
import math
import random
import secrets
from datetime import timedelta

from apps.core.exceptions import GameError
from apps.players.models import BOT_AVATAR, Player
from apps.questions.models import QuestionType
from apps.questions.selection import pick_question

from . import bot as botlogic
from .constants import BOT_USERNAME, DISTRICT_CODES, ROOM_CODE_ALPHABET
from .models import Match, MatchDistrict, MatchTurn
from .rules import rule

Step = Match.Step
Phase = Match.Phase
Status = Match.Status
TurnStatus = MatchTurn.Status


# --------------------------------------------------------------------------- yardımcılar

def _bump(match):
    match.version += 1


def _secs(value):
    return timedelta(seconds=value)


def _new_room_code():
    while True:
        code = "".join(secrets.choice(ROOM_CODE_ALPHABET) for _ in range(6))
        if not Match.objects.filter(room_code=code).exists():
            return code


def _owner_map(match):
    return {d.district_code: d.owner_id for d in match.districts.all()}


def _owned_by(match, player_id):
    return [code for code, owner in _owner_map(match).items() if owner == player_id]


def _free_districts(match):
    return [code for code, owner in _owner_map(match).items() if owner is None]


def _set_owner(match, code, owner_id):
    MatchDistrict.objects.filter(match=match, district_code=code).update(owner_id=owner_id)


def _latest_turn(match):
    return match.turns.select_related("question").order_by("-turn_number").first()


def _bot_player_of(match):
    for p in (match.player1, match.player2):
        if p is not None and p.is_bot:
            return p
    return None


def _bot_delay(match, kind, rng=random):
    return _secs(botlogic.think_delay(kind, match.bot_difficulty, rng))


def get_bot():
    bot, _ = Player.objects.get_or_create(is_bot=True, defaults={"username": BOT_USERNAME, "avatar": BOT_AVATAR})
    if bot.avatar != BOT_AVATAR:
        bot.avatar = BOT_AVATAR
        bot.save(update_fields=["avatar"])
    return bot


def deadline_of(turn):
    return turn.question_started_at + _secs(rule("ANSWER_SECONDS"))


def answer_cutoff(turn):
    return deadline_of(turn) + _secs(rule("ANSWER_GRACE_SECONDS"))


def mark_seen(match, player_id, now):
    if match.player1_id == player_id:
        match.player1_seen_at = now
    elif match.player2_id == player_id:
        match.player2_seen_at = now


# --------------------------------------------------------------------------- oda yaşam döngüsü

def create_match(player, mode, difficulty, now, duration=None, rng=random):
    match = Match(
        room_code=_new_room_code(),
        mode=mode,
        bot_difficulty=difficulty if mode == Match.Mode.BOT else "",
        player1=player,
        duration_seconds=duration or rule("MATCH_DURATION_SECONDS"),
        player1_seen_at=now,
    )
    match.save()
    MatchDistrict.objects.bulk_create([MatchDistrict(match=match, district_code=c) for c in DISTRICT_CODES])
    if mode == Match.Mode.BOT:
        match.player2 = get_bot()
        _start_match(match, now, rng)
    _bump(match)
    match.save()
    return match


def join_match(match, player, now, rng=random):
    if match.status != Status.WAITING:
        raise GameError("room_not_joinable", "Bu oda artık katılıma açık değil.", 409)
    if match.player1_id == player.id:
        raise GameError("cannot_join_own_room", "Kendi odanıza katılamazsınız.", 409)
    if match.mode != Match.Mode.PVP:
        raise GameError("room_not_joinable", "Bu oda bilgisayara karşı oynanıyor.", 409)
    match.player2 = player
    match.player2_seen_at = now
    _start_match(match, now, rng)
    _bump(match)


def _start_match(match, now, rng):
    match.status = Status.IN_PROGRESS
    match.phase = Phase.CONQUEST
    match.started_at = now
    match.ends_at = now + _secs(match.duration_seconds)
    match.current_turn_player_id = rng.choice([match.player1_id, match.player2_id])
    if match.player2_seen_at is None and not match.player2.is_bot:
        match.player2_seen_at = now
    _enter_idle(match, now, rng)


def leave_match(match, player, now):
    """Oyuncu pes eder (veya bekleme odasını kapatır)."""
    if match.status == Status.WAITING:
        match.status = Status.CANCELLED
        match.end_reason = "cancelled"
        _bump(match)
        return
    if match.status != Status.IN_PROGRESS:
        raise GameError("match_not_active", "Maç zaten bitti.", 409)
    _finish_match(match, now, "forfeit", winner_id=match.opponent_id(player.id))


# --------------------------------------------------------------------------- tur akışı

def _enter_idle(match, now, rng=random):
    match.step = Step.IDLE
    match.step_deadline = now + _secs(rule("TURN_START_TIMEOUT_SECONDS"))
    current = match.player_by_id(match.current_turn_player_id)
    match.bot_act_at = now + _bot_delay(match, "start", rng) if current and current.is_bot else None
    _bump(match)


def start_turn(match, player, target_district_code, now, rng=random):
    _require_in_progress(match)
    if match.step != Step.IDLE:
        raise GameError("turn_in_progress", "Zaten aktif bir tur var.", 409)
    if match.current_turn_player_id != player.id:
        raise GameError("not_your_turn", "Sıra sizde değil.", 403)
    if now >= match.ends_at:
        raise GameError("match_over", "Maç süresi doldu.", 409)

    defender_id = None
    if match.phase == Phase.CHALLENGE:
        opponent_id = match.opponent_id(player.id)
        if target_district_code not in _owned_by(match, opponent_id):
            raise GameError("invalid_target", "Meydan okunacak ilçe rakibe ait olmalı.")
        defender_id = opponent_id
    elif target_district_code:
        raise GameError("invalid_target", "Fetih aşamasında hedef ilçe seçilmez.")
    else:
        target_district_code = None

    used = match.turns.values_list("question_id", flat=True)
    question = pick_question(match.recent_categories, used, rng)
    match.recent_categories = (match.recent_categories + [question.category])[-10:]

    turn = MatchTurn.objects.create(
        match=match,
        turn_number=match.turns.count() + 1,
        attacker=player,
        defender_id=defender_id,
        target_district_code=target_district_code,
        question=question,
        question_started_at=now,
    )
    match.step = Step.ANSWERING
    match.step_deadline = answer_cutoff(turn)
    bot_in_turn = any(
        (p := match.player_by_id(pid)) is not None and p.is_bot for pid in (player.id, defender_id) if pid
    )
    match.bot_act_at = now + _bot_delay(match, "answer", rng) if bot_in_turn else None
    _bump(match)
    return turn


def _parse_answer(question, data):
    if question.question_type == QuestionType.MULTIPLE_CHOICE:
        idx = data.get("option_index")
        if isinstance(idx, bool) or not isinstance(idx, int) or not 0 <= idx < len(question.options):
            raise GameError("invalid_answer", "option_index 0-3 arasında bir tam sayı olmalı.")
        return {"option_index": idx}
    value = data.get("numeric_value")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise GameError("invalid_answer", "numeric_value sonlu bir sayı olmalı.")
    return {"numeric_value": float(value)}


def submit_answer(match, turn_id, player, data, now):
    _require_in_progress(match)
    turn = match.turns.select_related("question").filter(id=turn_id).first()
    if turn is None:
        raise GameError("turn_not_found", "Tur bulunamadı.", 404)
    if turn.status != TurnStatus.ANSWERING:
        raise GameError("turn_not_active", "Bu turun cevap süresi bitti.", 409)
    if now > answer_cutoff(turn):
        raise GameError("too_late", "Süre doldu.", 409)
    if player.id == turn.attacker_id:
        role = "attacker"
    elif player.id == turn.defender_id:
        role = "defender"
    else:
        raise GameError("not_in_turn", "Bu turda cevap veremezsiniz.", 403)
    if getattr(turn, f"{role}_answered_at") is not None:
        raise GameError("already_answered", "Bu soruyu zaten cevapladınız.", 409)

    _record_answer(turn, role, _parse_answer(turn.question, data), now)
    _bump(match)
    _resolve_if_ready(match, turn, now)
    return turn


def _record_answer(turn, role, payload, at):
    setattr(turn, f"{role}_answer", payload)
    setattr(turn, f"{role}_answered_at", at)
    turn.save(update_fields=[f"{role}_answer", f"{role}_answered_at"])


def _resolve_if_ready(match, turn, now):
    if turn.defender_id is None:  # Faz 1: yalnızca sırası gelen oyuncu cevaplar
        ready = turn.attacker_answered_at is not None
    else:  # Faz 2: iki oyuncu da cevaplar
        ready = turn.attacker_answered_at is not None and turn.defender_answered_at is not None
    if ready:
        _resolve_turn(match, turn, now)


def _is_correct(question, answer):
    if answer is None:
        return False
    if question.question_type == QuestionType.MULTIPLE_CHOICE:
        return answer["option_index"] == question.correct_option_index
    return abs(answer["numeric_value"] - question.numeric_answer) <= question.tolerance()


def _challenge_numeric_attacker_wins(turn):
    """Mutlak farkı küçük olan kazanır; eşitlikte daha erken cevap veren; ikisi de cevapsızsa saldıran kaybeder."""
    truth = turn.question.numeric_answer

    def distance(answer):
        return math.inf if answer is None else abs(answer["numeric_value"] - truth)

    da, dd = distance(turn.attacker_answer), distance(turn.defender_answer)
    if da == math.inf and dd == math.inf:
        return False
    if da != dd:
        return da < dd
    return turn.attacker_answered_at < turn.defender_answered_at  # tam eşitlikte savunan avantajlı


def _resolve_turn(match, turn, now):
    question = turn.question
    if turn.defender_id is not None and question.question_type == QuestionType.NUMERIC_GUESS:
        won = _challenge_numeric_attacker_wins(turn)
    else:
        won = _is_correct(question, turn.attacker_answer)
    turn.is_attacker_correct = won
    turn.resolved_at = now

    if match.phase == Phase.CONQUEST:
        if won:
            _await_selection(match, turn, MatchTurn.SelectionKind.CLAIM, now)
        else:
            _close_turn(match, turn, now)
    else:
        opponent_id = turn.defender_id
        if won:
            _set_owner(match, turn.target_district_code, turn.attacker_id)
            turn.transferred_district_code = turn.target_district_code
            _close_turn(match, turn, now)
        else:
            mine = _owned_by(match, turn.attacker_id)
            if len(mine) <= 1:  # tek ilçe kaldıysa seçim atlanır, otomatik devredilir
                if mine:
                    _set_owner(match, mine[0], opponent_id)
                    turn.transferred_district_code = mine[0]
                _close_turn(match, turn, now)
            else:
                _await_selection(match, turn, MatchTurn.SelectionKind.FORFEIT, now)


def _await_selection(match, turn, kind, now, rng=random):
    turn.status = TurnStatus.AWAITING_SELECTION
    turn.selection_kind = kind
    turn.save()
    match.step = Step.SELECTING
    match.step_deadline = now + _secs(rule("SELECTION_TIMEOUT_SECONDS"))
    attacker = match.player_by_id(turn.attacker_id)
    match.bot_act_at = now + _bot_delay(match, "select", rng) if attacker.is_bot else None
    _bump(match)


def claim_district(match, player, code, now):
    turn = _selection_turn(match, player, MatchTurn.SelectionKind.CLAIM)
    if code not in _free_districts(match):
        raise GameError("district_not_free", "Bu ilçe boş değil.")
    _set_owner(match, code, player.id)
    _complete_selection(match, turn, code, now)


def forfeit_district(match, player, code, now):
    turn = _selection_turn(match, player, MatchTurn.SelectionKind.FORFEIT)
    if code not in _owned_by(match, player.id):
        raise GameError("district_not_owned", "Bu ilçe size ait değil.")
    _set_owner(match, code, turn.defender_id)
    _complete_selection(match, turn, code, now)


def _selection_turn(match, player, kind):
    _require_in_progress(match)
    turn = _latest_turn(match)
    if match.step != Step.SELECTING or turn is None or turn.selection_kind != kind:
        raise GameError("no_selection_pending", "Şu anda bu türde bir ilçe seçimi beklenmiyor.", 409)
    if turn.attacker_id != player.id:
        raise GameError("not_your_selection", "İlçe seçme sırası sizde değil.", 403)
    return turn


def _complete_selection(match, turn, code, now):
    turn.transferred_district_code = code
    _close_turn(match, turn, now)


def _close_turn(match, turn, now, rng=random):
    """Tur tamamen bitti: fazı güncelle, bitiş koşullarını kontrol et, sırayı rakibe ver."""
    turn.status = TurnStatus.RESOLVED
    turn.save()

    if match.phase == Phase.CONQUEST and not _free_districts(match):
        match.phase = Phase.CHALLENGE
    if match.phase == Phase.CHALLENGE:
        for pid in (match.player1_id, match.player2_id):
            if not _owned_by(match, pid):  # bir oyuncu tüm ilçelerini kaybetti
                _finish_match(match, now, "all_conquered", winner_id=match.opponent_id(pid))
                return
    if now >= match.ends_at:
        _finish_match(match, now, "time_up")
        return
    match.current_turn_player_id = match.opponent_id(match.current_turn_player_id)
    _enter_idle(match, now, rng)


def _finish_match(match, now, reason, winner_id=None, draw=False):
    if winner_id is None and not draw:
        c1 = len(_owned_by(match, match.player1_id))
        c2 = len(_owned_by(match, match.player2_id))
        if c1 == c2:
            draw = True
        else:
            winner_id = match.player1_id if c1 > c2 else match.player2_id
    match.status = Status.COMPLETED
    match.phase = Phase.FINISHED
    match.step = Step.IDLE
    match.step_deadline = None
    match.bot_act_at = None
    match.current_turn_player = None
    match.winner_id = winner_id
    match.is_draw = draw
    match.end_reason = reason
    _bump(match)


def _require_in_progress(match):
    if match.status != Status.IN_PROGRESS:
        raise GameError("match_not_active", "Maç aktif değil.", 409)


# --------------------------------------------------------------------------- zaman aşımları ve bot

def advance(match, now, rng=random):
    """Süresi dolmuş tüm adımları sırayla uygular. Bir şey değiştiyse True döner."""
    changed = False
    for _ in range(50):  # sonsuz döngüye karşı emniyet
        if not _advance_once(match, now, rng):
            break
        changed = True
    return changed


def _advance_once(match, now, rng):
    if match.status == Status.WAITING:
        if now >= match.created_at + _secs(rule("ROOM_EXPIRY_SECONDS")):
            match.status = Status.CANCELLED
            match.end_reason = "expired"
            _bump(match)
            return True
        return False
    if match.status != Status.IN_PROGRESS:
        return False

    if _check_disconnect(match, now):
        return True

    if match.step == Step.IDLE:
        if now >= match.ends_at:
            _finish_match(match, now, "time_up")
        elif match.bot_act_at and now >= match.bot_act_at:
            _bot_start_turn(match, now, rng)
        elif now >= match.step_deadline:  # oyuncu soruyu başlatmadı: tur ceza olmadan rakibe geçer
            match.current_turn_player_id = match.opponent_id(match.current_turn_player_id)
            _enter_idle(match, now, rng)
        else:
            return False
        return True

    turn = _latest_turn(match)
    if match.step == Step.ANSWERING:
        if match.bot_act_at and now >= match.bot_act_at:
            _bot_answer(match, turn, rng)
            return True
        if now >= answer_cutoff(turn):  # süre doldu: cevapsız taraflar yanlış sayılır
            _resolve_turn(match, turn, now)
            return True
        return False

    if match.step == Step.SELECTING:
        bot_due = match.bot_act_at and now >= match.bot_act_at
        if bot_due or now >= match.step_deadline:
            _auto_select(match, turn, now, rng)
            return True
    return False


def _check_disconnect(match, now):
    limit = _secs(rule("DISCONNECT_SECONDS"))
    stale = []
    for player, seen in ((match.player1, match.player1_seen_at), (match.player2, match.player2_seen_at)):
        if player.is_bot:
            continue
        if seen is None or now - seen > limit:
            stale.append(player.id)
    if not stale:
        return False
    if len(stale) == 2:
        _finish_match(match, now, "disconnect", draw=True)
    else:
        _finish_match(match, now, "disconnect", winner_id=match.opponent_id(stale[0]))
    return True


def _bot_start_turn(match, now, rng):
    bot = match.player_by_id(match.current_turn_player_id)
    target = None
    if match.phase == Phase.CHALLENGE:
        target = rng.choice(_owned_by(match, match.opponent_id(bot.id)))
    start_turn(match, bot, target, now, rng)


def _bot_answer(match, turn, rng):
    """Bot, planlanan zamanda (bot_act_at) cevap vermiş sayılır; böylece eşitlikte adil karşılaştırılır."""
    at = match.bot_act_at
    match.bot_act_at = None
    for role, pid in (("attacker", turn.attacker_id), ("defender", turn.defender_id)):
        player = match.player_by_id(pid) if pid else None
        if player is not None and player.is_bot and getattr(turn, f"{role}_answered_at") is None:
            payload = botlogic.make_answer(turn.question, match.bot_difficulty, rng)
            _record_answer(turn, role, payload, at)
    _bump(match)
    _resolve_if_ready(match, turn, at)


def _auto_select(match, turn, now, rng):
    """Seçim süresi doldu (veya bot sırası): rastgele ilçe seçilir."""
    if turn.selection_kind == MatchTurn.SelectionKind.CLAIM:
        code = rng.choice(_free_districts(match))
        _set_owner(match, code, turn.attacker_id)
    else:
        code = rng.choice(_owned_by(match, turn.attacker_id))
        _set_owner(match, code, turn.defender_id)
    _complete_selection(match, turn, code, now)
