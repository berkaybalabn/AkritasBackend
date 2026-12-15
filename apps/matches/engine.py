"""Oyun motoru. Tüm kurallar burada; view'lar yalnızca bu fonksiyonları çağırır.

Tasarım:
* Arka plan işçisi yok. Zaman aşımları (cevap süresi, tur başlatmama, ilçe seçimi, bağlantı kopması,
  maç bitişi) "tembel" işlenir: her istek `advance(match, now)` çağırır, böylece süresi dolmuş her
  adım sırayla uygulanır. Bot hamleleri de aynı mekanizmayla planlanan zamanda uygulanır.
* Tüm fonksiyonlar `now` alır (testlerde zamanı kontrol etmek için). Çağıran, maçı
  `select_for_update` ile kilitleyip bir transaction içinde çağırmalıdır.
* Maç adımları (`Match.step`): idle -> answering -> (selecting) -> idle ...
* Fazlar: conquest (boş ilçe) -> challenge (komşu ilçeye meydan okuma) -> capital_siege (7-0 olunca 5 sur kapısı).
* Yetenekler `Match.effects` içinde tutulur (bkz. `_fx`).
"""
import math
import random
import secrets
from datetime import timedelta

from apps.core.exceptions import GameError
from apps.players.models import BOT_AVATAR, Player
from apps.questions.models import Category, QuestionType
from apps.questions.selection import pick_question

from . import bot as botlogic
from .abilities import ABILITIES, ARMED_ABILITIES, PENALTY_ABILITIES
from .constants import ADJACENCY, BOT_USERNAME, DISTRICT_CODES, GATE_CODES, GATES, ROOM_CODE_ALPHABET
from .models import Match, MatchCapitalGate, MatchDistrict, MatchTurn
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


REVEAL_PAUSE_SECONDS = 4  # Tahkimatlı ilçede 2. soru, 1. sorunun sonucu gösterildikten sonra başlar


def _fx(match):
    """Yetenek durumu. Oyuncu kimlikleri JSON için metindir."""
    fx = match.effects if isinstance(match.effects, dict) else {}
    fx.setdefault("used", [])  # yeteneğini kullanan oyuncular
    fx.setdefault("armed", None)  # {"player": id, "ability": anahtar, "category": ...}: sıradaki turda uygulanacak
    fx.setdefault("mehter_target", None)  # süresi kısalacak oyuncu
    fx.setdefault("fortified", [])  # Yeniçeri tahkimatlı ilçeler
    fx.setdefault("locks", {})  # Topçu kilidi: ilçe -> bu tur numarasına kadar saldırılamaz
    fx.setdefault("akinci_chain", None)  # ikinci saldırı hakkı olan oyuncu
    fx.setdefault("joker_used", [])  # jokerini kullanan oyuncular
    fx.setdefault("joker", None)  # {"turn": id, "player": id, "removed": [...]} | {..., "range": [lo, hi]}
    match.effects = fx
    return fx


def _ensure_gates(match):
    if match.gates.exists() or match.player2_id is None:
        return
    MatchCapitalGate.objects.bulk_create(
        [
            MatchCapitalGate(match=match, defender_id=pid, gate_code=code, gate_order=i + 1)
            for pid in (match.player1_id, match.player2_id)
            for i, (code, _) in enumerate(GATES)
        ]
    )


def _unbreached_gates(match, defender_id):
    return [g for g in match.gates.filter(defender_id=defender_id).order_by("gate_order") if not g.is_breached]


def _breach_count(match, defender_id):
    return match.gates.filter(defender_id=defender_id, is_breached=True).count()


def _locked(match, code, turn_number):
    return _fx(match)["locks"].get(code, 0) >= turn_number


def _attackable(match, player_id, ignore_adjacency=False):
    """Meydan okunabilecek rakip ilçeler: komşu olanlar (Lağımcı ile hepsi), kilitli olmayanlar."""
    opp = match.opponent_id(player_id)
    theirs = _owned_by(match, opp)
    mine = set(_owned_by(match, player_id))
    nxt = match.turns.count() + 1
    pool = theirs if ignore_adjacency or not mine else [c for c in theirs if mine & set(ADJACENCY[c])]
    free = [c for c in pool if not _locked(match, c, nxt)]
    return free or [c for c in theirs if not _locked(match, c, nxt)] or theirs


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
    return turn.question_started_at + _secs(turn.time_limit_seconds)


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
    _ensure_gates(match)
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


def question_difficulty(match, defender_id=None, gate=None):
    """Sorular giderek zorlaşır: kuşatmada kapı sırasına, normal oyunda tur sayısına göre."""
    if gate is not None:
        order = [code for code, _ in GATES].index(gate)
        return (1, 1, 2, 2, 3)[order]
    n = match.turns.count() + 1
    return 1 if n <= 4 else 2 if n <= 11 else 3


def _create_turn(match, attacker, defender_id, target, now, rng, *, force_category=None, time_limit=None,
                 stage=1, stages=1, ability="", hidden=False, duel=False, gate=None, started_at=None, extra=0):
    used = match.turns.values_list("question_id", flat=True)
    question = pick_question(
        match.recent_categories, used, rng, force_category=force_category, difficulty=question_difficulty(match, gate=gate)
    )
    match.recent_categories = (match.recent_categories + [question.category])[-10:]
    turn = MatchTurn.objects.create(
        match=match,
        turn_number=match.turns.count() + 1,
        attacker=attacker,
        defender_id=defender_id,
        target_district_code=target,
        target_gate_code=gate,
        question=question,
        question_started_at=started_at or now,
        time_limit_seconds=time_limit or rule("ANSWER_SECONDS"),
        stage=stage,
        stages=stages,
        ability=ability,
        hidden_category=hidden,
        duel=duel,
        extra_penalty=extra,
    )
    match.step = Step.ANSWERING
    match.step_deadline = answer_cutoff(turn)
    bot_in_turn = any(
        (p := match.player_by_id(pid)) is not None and p.is_bot for pid in (attacker.id, defender_id) if pid
    )
    lead = (turn.question_started_at - now).total_seconds() if turn.question_started_at > now else 0
    match.bot_act_at = now + _secs(lead) + _bot_delay(match, "answer", rng) if bot_in_turn else None
    _bump(match)
    return turn


def start_turn(match, player, target_district_code, now, rng=random):
    _require_in_progress(match)
    if match.step != Step.IDLE:
        raise GameError("turn_in_progress", "Zaten aktif bir tur var.", 409)
    if match.current_turn_player_id != player.id:
        raise GameError("not_your_turn", "Sıra sizde değil.", 403)
    if now >= match.ends_at:
        raise GameError("match_over", "Maç süresi doldu.", 409)

    fx = _fx(match)
    me = str(player.id)
    armed = fx["armed"] if fx["armed"] and fx["armed"]["player"] == me else None
    armed_key = armed["ability"] if armed else ""
    defender_id = None
    gate = None
    target = None
    next_number = match.turns.count() + 1

    if match.phase == Phase.CAPITAL_SIEGE:
        defender_id_of_siege = match.opponent_id(player.id)
        remaining = _unbreached_gates(match, defender_id_of_siege)
        if not remaining:
            raise GameError("no_gate", "Yıkılacak kapı kalmadı.", 409)
        chosen = target_district_code
        if chosen and chosen != remaining[0].gate_code:
            if armed_key != "lagimci" or chosen not in [g.gate_code for g in remaining]:
                raise GameError("invalid_target", "Kapılar sırayla yıkılır (Lağımcı ile istediğini seçebilirsin).")
        gate = chosen or remaining[0].gate_code
    elif match.phase == Phase.CHALLENGE:
        opponent_id = match.opponent_id(player.id)
        if target_district_code not in _owned_by(match, opponent_id):
            raise GameError("invalid_target", "Meydan okunacak ilçe rakibe ait olmalı.")
        if _locked(match, target_district_code, next_number):
            raise GameError("district_locked", "Bu ilçe Topçu kilidi altında, bu turda saldırılamaz.")
        if armed_key != "lagimci" and target_district_code not in _attackable(match, player.id):
            raise GameError("not_adjacent", "Yalnızca kendi ilçelerine komşu rakip ilçelere meydan okuyabilirsin.")
        defender_id = opponent_id
        target = target_district_code
    elif target_district_code:
        raise GameError("invalid_target", "Fetih aşamasında hedef ilçe seçilmez.")

    time_limit = None
    hidden = False
    if fx["mehter_target"] == me:  # rakibin Hücum Marşı
        time_limit, hidden = 9, True
        fx["mehter_target"] = None

    force = armed["category"] if armed_key == "seyhulislam" else None
    stages = 2 if target and target in fx["fortified"] else 1
    ability = armed_key if armed_key in ("akinci", "topcu") else ""
    if fx["akinci_chain"] == me:
        ability, fx["akinci_chain"] = "akinci2", None
    if armed:
        fx["armed"] = None

    turn = _create_turn(
        match, player, defender_id, target, now, rng, force_category=force, time_limit=time_limit,
        stages=stages, ability=ability, hidden=hidden, gate=gate,
        extra=1 if ability == "akinci2" else 0,
    )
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


def _resolve_turn(match, turn, now, rng=random):
    question = turn.question
    if turn.defender_id is not None and question.question_type == QuestionType.NUMERIC_GUESS:
        won = _challenge_numeric_attacker_wins(turn)
    else:
        won = _is_correct(question, turn.attacker_answer)
    turn.is_attacker_correct = won
    turn.resolved_at = now

    if match.phase == Phase.CAPITAL_SIEGE:
        _resolve_siege(match, turn, won, now)
    elif match.phase == Phase.CONQUEST:
        if won:
            _await_selection(match, turn, MatchTurn.SelectionKind.CLAIM, turn.attacker_id, now)
        else:
            _close_turn(match, turn, now)
    elif turn.duel:  # Kazasker düellosu: kazanan ilçesini korur, kaybeden cezasını çeker
        if won:
            _close_turn(match, turn, now)
        else:
            _forfeit_flow(match, turn, now)
    elif won:
        if turn.stage < turn.stages:  # tahkimatlı ilçe: ikinci soru
            _start_next_stage(match, turn, now, rng)
            return
        _capture(match, turn)
        _close_turn(match, turn, now)
    else:
        _forfeit_flow(match, turn, now)


def _start_next_stage(match, turn, now, rng):
    turn.status = TurnStatus.RESOLVED
    turn.save()
    _create_turn(
        match, turn.attacker, turn.defender_id, turn.target_district_code, now, rng,
        stage=turn.stage + 1, stages=turn.stages, ability=turn.ability,
        started_at=now + _secs(REVEAL_PAUSE_SECONDS),
    )


def _capture(match, turn):
    """Meydan okuma kazanıldı: ilçe el değiştirir."""
    fx = _fx(match)
    code = turn.target_district_code
    _set_owner(match, code, turn.attacker_id)
    turn.transferred_district_code = code
    if code in fx["fortified"]:
        fx["fortified"].remove(code)  # tahkimat düşen ilçeyle birlikte gider
    if turn.ability == "topcu":
        fx["locks"][code] = turn.turn_number + 1
    if turn.ability == "akinci":
        fx["akinci_chain"] = str(turn.attacker_id)


def _forfeit_flow(match, turn, now):
    mine = _owned_by(match, turn.attacker_id)
    opponent_id = turn.defender_id
    if len(mine) <= 1:  # tek ilçe kaldıysa seçim atlanır, otomatik devredilir
        if mine:
            _set_owner(match, mine[0], opponent_id)
            turn.transferred_district_code = mine[0]
        _close_turn(match, turn, now)
    else:
        _await_selection(match, turn, MatchTurn.SelectionKind.FORFEIT, turn.attacker_id, now)


def _resolve_siege(match, turn, won, now):
    siege_defender = match.opponent_id(turn.attacker_id)
    if won:
        gate = match.gates.get(defender_id=siege_defender, gate_code=turn.target_gate_code)
        gate.is_breached = True
        gate.breached_at = now
        gate.save()
        if not _unbreached_gates(match, siege_defender):
            turn.status = TurnStatus.RESOLVED
            turn.save()
            _finish_match(match, now, "capital_conquered", winner_id=turn.attacker_id)
            return
        _close_turn(match, turn, now)
    else:  # kuşatma kırıldı: savunan, saldıranın ilçelerinden birini geri alır
        _await_selection(match, turn, MatchTurn.SelectionKind.RETAKE, siege_defender, now)


def _await_selection(match, turn, kind, selector_id, now, rng=random):
    turn.status = TurnStatus.AWAITING_SELECTION
    turn.selection_kind = kind
    turn.selection_player_id = selector_id
    turn.save()
    match.step = Step.SELECTING
    match.step_deadline = now + _secs(rule("SELECTION_TIMEOUT_SECONDS"))
    selector = match.player_by_id(selector_id)
    match.bot_act_at = now + _bot_delay(match, "select", rng) if selector.is_bot else None
    _bump(match)


def claim_district(match, player, code, now):
    """Faz 1: boş ilçe al. Kuşatma kırıldıysa: saldıranın bir ilçesini geri al."""
    latest = _latest_turn(match)
    if latest is not None and latest.selection_kind == MatchTurn.SelectionKind.RETAKE and match.step == Step.SELECTING:
        turn = _selection_turn(match, player, MatchTurn.SelectionKind.RETAKE)
        if code not in _owned_by(match, match.opponent_id(player.id)):
            raise GameError("district_not_owned", "Geri alınacak ilçe rakibe ait olmalı.")
        _retake(match, turn, code, player.id, now)
        return
    turn = _selection_turn(match, player, MatchTurn.SelectionKind.CLAIM)
    if code not in _free_districts(match):
        raise GameError("district_not_free", "Bu ilçe boş değil.")
    _set_owner(match, code, player.id)
    if turn.ability == "topcu":
        _fx(match)["locks"][code] = turn.turn_number + 1
    _complete_selection(match, turn, code, now)


def forfeit_district(match, player, code, now):
    turn = _selection_turn(match, player, MatchTurn.SelectionKind.FORFEIT)
    if code not in _owned_by(match, player.id):
        raise GameError("district_not_owned", "Bu ilçe size ait değil.")
    _set_owner(match, code, turn.defender_id)
    _forfeit_extra(match, turn)
    _complete_selection(match, turn, code, now)


def _forfeit_extra(match, turn):
    """Akıncı'nın riskli ikinci saldırısı: seçilen ilçeye ek olarak rastgele bir ilçe daha gider."""
    for _ in range(turn.extra_penalty):
        left = _owned_by(match, turn.attacker_id)
        if left:
            _set_owner(match, random.choice(left), turn.defender_id)


def _retake(match, turn, code, taker_id, now):
    _set_owner(match, code, taker_id)
    turn.transferred_district_code = code
    match.phase = Phase.CHALLENGE
    _complete_selection(match, turn, code, now)


def _selection_turn(match, player, kind):
    _require_in_progress(match)
    turn = _latest_turn(match)
    if match.step != Step.SELECTING or turn is None or turn.selection_kind != kind:
        raise GameError("no_selection_pending", "Şu anda bu türde bir ilçe seçimi beklenmiyor.", 409)
    if turn.selection_player_id != player.id:
        raise GameError("not_your_selection", "İlçe seçme sırası sizde değil.", 403)
    return turn


def _complete_selection(match, turn, code, now):
    turn.transferred_district_code = code
    _close_turn(match, turn, now)


def _close_turn(match, turn, now, rng=random):
    """Tur tamamen bitti: fazı güncelle, bitiş koşullarını kontrol et, sırayı belirle."""
    turn.status = TurnStatus.RESOLVED
    turn.save()
    fx = _fx(match)

    if match.phase == Phase.CONQUEST and not _free_districts(match):
        match.phase = Phase.CHALLENGE
    if now >= match.ends_at:
        _finish_match(match, now, "time_up")
        return
    if match.phase == Phase.CHALLENGE:
        for pid in (match.player1_id, match.player2_id):
            if not _owned_by(match, pid):  # biri tüm ilçelerini kaybetti: rakibi başkenti kuşatır
                _start_siege(match, match.opponent_id(pid), now, rng)
                return
    if match.phase == Phase.CAPITAL_SIEGE:  # kapı yıkıldı: saldıran devam eder
        _enter_idle(match, now, rng)
        return
    if fx["akinci_chain"] == str(match.current_turn_player_id):  # Akıncı: ikinci saldırı
        _enter_idle(match, now, rng)
        return
    match.current_turn_player_id = match.opponent_id(match.current_turn_player_id)
    _enter_idle(match, now, rng)


def _start_siege(match, attacker_id, now, rng=random):
    fx = _fx(match)
    match.phase = Phase.CAPITAL_SIEGE
    match.current_turn_player_id = attacker_id
    fx["armed"] = None
    fx["akinci_chain"] = None
    fx["fortified"] = []
    fx["locks"] = {}
    _ensure_gates(match)
    _enter_idle(match, now, rng)


def _finish_match(match, now, reason, winner_id=None, draw=False):
    if winner_id is None and not draw:
        c1 = len(_owned_by(match, match.player1_id))
        c2 = len(_owned_by(match, match.player2_id))
        if c1 == c2:  # eşitlikte yıkılan sur kapısı sayısı (rakibin kapılarından kaç tanesini yıktı)
            c1 = _breach_count(match, match.player2_id)
            c2 = _breach_count(match, match.player1_id)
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


# --------------------------------------------------------------------------- yetenekler

def ability_of(player):
    return player.avatar if player is not None and player.avatar in ABILITIES else None


def ability_block_reason(match, player, payload=None):
    """Yetenek şu an kullanılamıyorsa nedenini (metin), kullanılabiliyorsa None döndürür."""
    key = ability_of(player)
    if key is None:
        return "Bu karakterin yeteneği yok."
    if match.status != Status.IN_PROGRESS:
        return "Maç aktif değil."
    fx = _fx(match)
    if str(player.id) in fx["used"]:
        return "Yeteneğini bu maçta zaten kullandın."
    if fx["armed"]:
        return "Başka bir yetenek zaten hazır."
    mine = match.current_turn_player_id == player.id
    idle = match.step == Step.IDLE and mine
    latest = _latest_turn(match)
    penalty = (
        match.step == Step.SELECTING and latest is not None
        and latest.selection_kind == MatchTurn.SelectionKind.FORFEIT and latest.selection_player_id == player.id
    )
    phase = match.phase
    if key in PENALTY_ABILITIES:
        return None if penalty else "Yalnızca meydan okumayı kaybedip ilçe devretmen gerekirken kullanılır."
    if not idle:
        return "Yeteneği yalnızca kendi sıranda, soruyu başlatmadan önce kullanabilirsin."
    if key == "akinci" and phase != Phase.CHALLENGE:
        return "Yıldırım Baskını yalnızca meydan okuma aşamasında kullanılır."
    if key == "lagimci" and phase not in (Phase.CHALLENGE, Phase.CAPITAL_SIEGE):
        return "Sur Altı Tüneli meydan okuma ve kuşatmada kullanılır."
    if key in ("topcu", "yeniceri") and phase not in (Phase.CONQUEST, Phase.CHALLENGE):
        return "Bu yetenek kuşatmada kullanılamaz."
    if key == "yeniceri":
        free = [c for c in _owned_by(match, player.id) if c not in fx["fortified"]]
        if not free:
            return "Tahkim edecek ilçen yok."
        if payload is not None and payload.get("target_district_code") not in free:
            return "Tahkim edilecek ilçe sana ait ve tahkimsiz olmalı."
    if key == "seyhulislam" and payload is not None and payload.get("chosen_category") not in Category.values:
        return "Geçerli bir kategori seçmelisin."
    return None


JOKER_REMOVE = 2  # çoktan seçmelide elenen yanlış şık sayısı
JOKER_RANGE = 0.5  # sayısal tahminde ipucu aralığı: doğru cevap ± %50


def joker_block_reason(match, player, now):
    if match.status != Match.Status.IN_PROGRESS:
        return "Maç sürmüyor."
    if str(player.id) in _fx(match)["joker_used"]:
        return "Jokerini zaten kullandın."
    turn = _latest_turn(match)
    if turn is None or turn.status != TurnStatus.ANSWERING:
        return "Joker yalnızca soru ekrandayken kullanılır."
    if player.id not in (turn.attacker_id, turn.defender_id):
        return "Bu soruda yarışmıyorsun."
    role = "attacker" if player.id == turn.attacker_id else "defender"
    if getattr(turn, f"{role}_answered_at") is not None:
        return "Bu soruyu zaten cevapladın."
    if turn.question_started_at > now:
        return "Soru henüz başlamadı."
    return None


def use_joker(match, player, now, rng=random):
    """Yarı yarıya (2 yanlış şık elenir) ya da sayısal tahminde aralık ipucu. Maçta bir kez."""
    _require_in_progress(match)
    reason = joker_block_reason(match, player, now)
    if reason:
        raise GameError("joker_unavailable", reason, 409)
    turn = _latest_turn(match)
    q = turn.question
    joker = {"turn": str(turn.id), "player": str(player.id)}
    if q.question_type == QuestionType.MULTIPLE_CHOICE:
        wrong = [i for i in range(len(q.options)) if i != q.correct_option_index]
        joker["removed"] = sorted(rng.sample(wrong, min(JOKER_REMOVE, len(wrong))))
    else:
        answer = float(q.numeric_answer)
        spread = abs(answer) * JOKER_RANGE
        offset = rng.uniform(-spread * 0.6, spread * 0.6)  # aralık doğru cevabın ortasında olmasın
        joker["range"] = [round(answer - spread + offset, 2), round(answer + spread + offset, 2)]
    fx = _fx(match)
    fx["joker_used"].append(str(player.id))
    fx["joker"] = joker
    _bump(match)


def activate_ability(match, player, payload, now, rng=random):
    _require_in_progress(match)
    key = ability_of(player)
    wanted = payload.get("ability_type")
    if wanted and wanted != key:
        raise GameError("wrong_ability", "Bu karakterin yeteneği farklı.", 400)
    reason = ability_block_reason(match, player, payload)
    if reason:
        raise GameError("ability_unavailable", reason, 409)
    fx = _fx(match)
    me = str(player.id)
    opp = str(match.opponent_id(player.id))

    if key in ARMED_ABILITIES:
        fx["armed"] = {"player": me, "ability": key, "category": payload.get("chosen_category") if key == "seyhulislam" else None}
    elif key == "mehter":
        fx["mehter_target"] = opp
    elif key == "yeniceri":
        fx["fortified"].append(payload["target_district_code"])
    elif key == "sipahi":
        turn = _latest_turn(match)
        turn.defense_ability = "sipahi"
        turn.transferred_district_code = None
        fx["used"].append(me)
        _close_turn(match, turn, now, rng)  # ceza iptal, sıra rakibe geçer
        _bump(match)
        return
    elif key == "kazasker":
        prev = _latest_turn(match)
        prev.defense_ability = "kazasker"
        prev.status = TurnStatus.RESOLVED
        prev.save()
        fx["used"].append(me)
        _create_turn(
            match, player, prev.defender_id, prev.target_district_code, now, rng,
            force_category=Category.CLOSEST_GUESS, ability="kazasker", duel=True, extra=prev.extra_penalty,
        )
        return
    fx["used"].append(me)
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
            _refund_armed(match, match.current_turn_player_id)
            if match.phase != Phase.CAPITAL_SIEGE:  # kuşatmada sıra saldırandan çıkmaz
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


def _refund_armed(match, player_id):
    """Hazırlanmış yetenek kullanılmadan tur geçtiyse yetenek harcanmış sayılmaz."""
    fx = _fx(match)
    armed = fx["armed"]
    if armed and armed["player"] == str(player_id):
        fx["armed"] = None
        if str(player_id) in fx["used"]:
            fx["used"].remove(str(player_id))
    fx["akinci_chain"] = None


def _bot_start_turn(match, now, rng):
    bot = match.player_by_id(match.current_turn_player_id)
    target = None
    if match.phase == Phase.CHALLENGE:
        target = rng.choice(_attackable(match, bot.id))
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
    kind = turn.selection_kind
    if kind == MatchTurn.SelectionKind.CLAIM:
        code = rng.choice(_free_districts(match))
        _set_owner(match, code, turn.attacker_id)
        if turn.ability == "topcu":
            _fx(match)["locks"][code] = turn.turn_number + 1
    elif kind == MatchTurn.SelectionKind.RETAKE:
        code = rng.choice(_owned_by(match, match.opponent_id(turn.selection_player_id)))
        _retake(match, turn, code, turn.selection_player_id, now)
        return
    else:
        code = rng.choice(_owned_by(match, turn.attacker_id))
        _set_owner(match, code, turn.defender_id)
        _forfeit_extra(match, turn)
    _complete_selection(match, turn, code, now)
