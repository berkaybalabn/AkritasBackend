"""Doküman v2.0: komşuluk, piyon yetenekleri ve başkent kuşatması."""
import pytest

from apps.core.exceptions import GameError
from apps.matches import engine
from apps.matches.models import Match, MatchDistrict, MatchTurn
from apps.questions.models import Question
from tests.conftest import correct_answer, secs, wrong_answer
from tests.test_engine import fill_map, mcq_only, owners, play_turn

pytestmark = pytest.mark.django_db


def set_avatars(players, a_key, b_key="yeniceri"):
    a, b = players
    a.avatar, b.avatar = a_key, b_key
    a.save()
    b.save()


def challenge(match, a, b, a_codes):
    mcq_only()
    fill_map(match, a, b, a_codes)
    match.step = Match.Step.IDLE
    match.save()


def activate(match, player, t, **payload):
    engine.activate_ability(match, player, payload, t)


# ------------------------------------------------------------------ komşuluk

def test_challenge_only_adjacent_districts(pvp, players, t0):
    a, b = players
    challenge(pvp, a, b, {"bakirkoy", "uskudar"})
    with pytest.raises(GameError) as e:  # sisli ne bakirkoy ne uskudar ile komşu değil
        engine.start_turn(pvp, a, "sisli", t0)
    assert e.value.error_code == "not_adjacent"
    engine.start_turn(pvp, a, "fatih", t0)  # bakirkoy-fatih komşu


def test_attackable_falls_back_when_all_locked(pvp, players, t0):
    a, b = players
    challenge(pvp, a, b, {"bakirkoy"})
    assert engine._attackable(pvp, a.id) == ["fatih"]


# ------------------------------------------------------------------ yetenekler

def test_ability_needs_matching_phase_and_once_only(pvp, players, t0):
    a, b = players
    set_avatars(players, "akinci")
    with pytest.raises(GameError):  # fetih aşamasında Akıncı kullanılamaz
        activate(pvp, a, t0)
    challenge(pvp, a, b, {"bakirkoy", "uskudar"})
    activate(pvp, a, t0)
    with pytest.raises(GameError):
        activate(pvp, a, t0)  # tek kullanım


def test_akinci_double_attack_and_risk(pvp, players, t0):
    a, b = players
    set_avatars(players, "akinci")
    challenge(pvp, a, b, {"bakirkoy", "uskudar", "kadikoy"})
    activate(pvp, a, t0)
    _, t = play_turn(pvp, a, t0, correct_answer, target="fatih", other=b, other_fn=wrong_answer)
    assert owners(pvp)["fatih"] == a.id
    assert pvp.current_turn_player_id == a.id and pvp.step == Match.Step.IDLE  # sıra rakibe geçmedi
    turn, t = play_turn(pvp, a, t + secs(1), wrong_answer, target="beyoglu", other=b, other_fn=correct_answer)
    assert turn.extra_penalty == 1
    assert pvp.step == Match.Step.SELECTING
    engine.forfeit_district(pvp, a, "bakirkoy", t)
    lost = [c for c, o in owners(pvp).items() if o == b.id]
    assert "bakirkoy" in lost and len(lost) >= 4 + 1  # seçilen + rastgele ek ilçe
    assert pvp.current_turn_player_id == b.id


def test_lagimci_ignores_adjacency(pvp, players, t0):
    a, b = players
    set_avatars(players, "lagimci")
    challenge(pvp, a, b, {"bakirkoy"})
    with pytest.raises(GameError):
        engine.start_turn(pvp, a, "sisli", t0)
    activate(pvp, a, t0)
    engine.start_turn(pvp, a, "sisli", t0)


def test_topcu_lock_blocks_next_attack(pvp, players, t0):
    a, b = players
    set_avatars(players, "topcu")
    challenge(pvp, a, b, {"bakirkoy", "uskudar"})
    activate(pvp, a, t0)
    _, t = play_turn(pvp, a, t0, correct_answer, target="fatih", other=b, other_fn=wrong_answer)
    assert owners(pvp)["fatih"] == a.id and pvp.current_turn_player_id == b.id
    with pytest.raises(GameError) as e:
        engine.start_turn(pvp, b, "fatih", t + secs(1))
    assert e.value.error_code == "district_locked"


def test_yeniceri_fortified_needs_two_questions(pvp, players, t0):
    a, b = players
    set_avatars(players, "kazasker", "yeniceri")  # savunan yeniçeri
    challenge(pvp, a, b, {"bakirkoy", "uskudar"})
    pvp.current_turn_player_id = b.id
    pvp.save()
    activate(pvp, b, t0, target_district_code="beyoglu")
    pvp.current_turn_player_id = a.id
    pvp.save()
    turn = engine.start_turn(pvp, a, "fatih", t0)  # tahkimsiz hedefte tek soru
    assert turn.stages == 1
    engine.leave_match  # noqa
    # tahkimli ilçeye komşu olmak için fatih'i a'ya ver
    MatchDistrict.objects.filter(match=pvp, district_code="fatih").update(owner=a)
    pvp.step = Match.Step.IDLE
    MatchTurn.objects.filter(match=pvp).delete()
    pvp.save()
    turn = engine.start_turn(pvp, a, "beyoglu", t0 + secs(30))
    assert turn.stages == 2
    t = t0 + secs(33)
    engine.submit_answer(pvp, turn.id, a, correct_answer(turn.question), t)
    engine.submit_answer(pvp, turn.id, b, wrong_answer(turn.question), t)
    assert owners(pvp)["beyoglu"] == b.id  # 1. soru doğru ama ilçe henüz düşmedi
    second = pvp.turns.order_by("-turn_number").first()
    assert second.stage == 2 and pvp.step == Match.Step.ANSWERING
    t += secs(10)
    engine.submit_answer(pvp, second.id, a, correct_answer(second.question), t)
    engine.submit_answer(pvp, second.id, b, wrong_answer(second.question), t)
    assert owners(pvp)["beyoglu"] == a.id


def test_mehter_cuts_time_and_hides_category(pvp, players, t0):
    a, b = players
    set_avatars(players, "mehter")
    challenge(pvp, a, b, {"bakirkoy", "uskudar"})
    activate(pvp, a, t0)
    pvp.current_turn_player_id = b.id
    pvp.save()
    turn = engine.start_turn(pvp, b, "uskudar", t0 + secs(1)) if False else None
    # b'nin saldıracağı komşu ilçe: besiktas b'ye ait, uskudar a'ya ait
    turn = engine.start_turn(pvp, b, "uskudar", t0 + secs(1))
    assert turn.time_limit_seconds == 9 and turn.hidden_category


def test_seyhulislam_chooses_category(pvp, players, t0):
    a, b = players
    set_avatars(players, "seyhulislam")
    challenge(pvp, a, b, {"bakirkoy", "uskudar"})
    Question.objects.all().update(is_active=True)
    activate(pvp, a, t0, chosen_category="history")
    turn = engine.start_turn(pvp, a, "fatih", t0)
    assert turn.question.category == "history"
    with pytest.raises(GameError):
        activate(pvp, a, t0, chosen_category="nonsense")


def test_sipahi_cancels_forfeit(pvp, players, t0):
    a, b = players
    set_avatars(players, "sipahi")
    challenge(pvp, a, b, {"bakirkoy", "uskudar"})
    _, t = play_turn(pvp, a, t0, wrong_answer, target="fatih", other=b, other_fn=correct_answer)
    assert pvp.step == Match.Step.SELECTING
    activate(pvp, a, t)
    assert owners(pvp)["bakirkoy"] == a.id and owners(pvp)["uskudar"] == a.id
    assert pvp.current_turn_player_id == b.id and pvp.step == Match.Step.IDLE


def test_kazasker_duel_win_keeps_district(pvp, players, t0):
    a, b = players
    set_avatars(players, "kazasker")
    challenge(pvp, a, b, {"bakirkoy", "uskudar"})
    _, t = play_turn(pvp, a, t0, wrong_answer, target="fatih", other=b, other_fn=correct_answer)
    Question.objects.filter(category="closest_guess").update(is_active=True)
    activate(pvp, a, t)
    duel = pvp.turns.order_by("-turn_number").first()
    assert duel.duel and duel.question.category == "closest_guess"
    truth = duel.question.numeric_answer
    engine.submit_answer(pvp, duel.id, a, {"numeric_value": truth}, t + secs(2))
    engine.submit_answer(pvp, duel.id, b, {"numeric_value": truth + 999}, t + secs(3))
    assert owners(pvp)["bakirkoy"] == a.id and owners(pvp)["uskudar"] == a.id
    assert pvp.current_turn_player_id == b.id


def test_kazasker_duel_loss_forfeits(pvp, players, t0):
    a, b = players
    set_avatars(players, "kazasker")
    challenge(pvp, a, b, {"bakirkoy", "uskudar"})
    _, t = play_turn(pvp, a, t0, wrong_answer, target="fatih", other=b, other_fn=correct_answer)
    Question.objects.filter(category="closest_guess").update(is_active=True)
    activate(pvp, a, t)
    duel = pvp.turns.order_by("-turn_number").first()
    truth = duel.question.numeric_answer
    engine.submit_answer(pvp, duel.id, a, {"numeric_value": truth + 999}, t + secs(2))
    engine.submit_answer(pvp, duel.id, b, {"numeric_value": truth}, t + secs(3))
    assert pvp.step == Match.Step.SELECTING


def test_armed_ability_refunded_when_turn_times_out(pvp, players, t0):
    a, b = players
    set_avatars(players, "lagimci")
    challenge(pvp, a, b, {"bakirkoy"})
    activate(pvp, a, t0)
    engine.advance(pvp, t0 + secs(25))  # a soruyu başlatmadı
    assert pvp.current_turn_player_id == b.id
    assert engine._fx(pvp)["armed"] is None and str(a.id) not in engine._fx(pvp)["used"]


# ------------------------------------------------------------------ kuşatma

def siege(match, a, b):
    mcq_only()
    fill_map(match, a, b, set(match.districts.values_list("district_code", flat=True)))
    match.phase = Match.Phase.CAPITAL_SIEGE
    match.current_turn_player_id = a.id
    match.step = Match.Step.IDLE
    match.save()


def test_siege_starts_at_7_0_and_gates_break_in_order(pvp, players, t0):
    a, b = players
    siege(pvp, a, b)
    t = t0
    for expected in ["yedikule", "samatya", "balat", "eminonu"]:
        turn = engine.start_turn(pvp, a, None, t)
        assert turn.target_gate_code == expected
        engine.submit_answer(pvp, turn.id, a, correct_answer(turn.question), t + secs(2))
        assert pvp.status == Match.Status.IN_PROGRESS and pvp.current_turn_player_id == a.id
        t += secs(4)
    turn = engine.start_turn(pvp, a, None, t)
    assert turn.target_gate_code == "sultanahmet"
    engine.submit_answer(pvp, turn.id, a, correct_answer(turn.question), t + secs(2))
    assert pvp.status == Match.Status.COMPLETED and pvp.winner_id == a.id and pvp.end_reason == "capital_conquered"


def test_siege_failure_lets_defender_retake_and_damage_persists(pvp, players, t0):
    a, b = players
    siege(pvp, a, b)
    turn = engine.start_turn(pvp, a, None, t0)
    engine.submit_answer(pvp, turn.id, a, correct_answer(turn.question), t0 + secs(2))  # yedikule yıkıldı
    turn = engine.start_turn(pvp, a, None, t0 + secs(5))
    engine.submit_answer(pvp, turn.id, a, wrong_answer(turn.question), t0 + secs(7))
    assert pvp.step == Match.Step.SELECTING
    pending = pvp.turns.order_by("-turn_number").first()
    assert pending.selection_kind == "retake" and pending.selection_player_id == b.id
    with pytest.raises(GameError):
        engine.claim_district(pvp, a, "fatih", t0 + secs(8))  # seçim savunanın
    engine.claim_district(pvp, b, "fatih", t0 + secs(8))
    assert owners(pvp)["fatih"] == b.id
    assert pvp.phase == Match.Phase.CHALLENGE and pvp.current_turn_player_id == b.id
    assert engine._breach_count(pvp, b.id) == 1  # hasar kalıcı


def test_siege_retake_auto_picks_on_timeout(pvp, players, t0):
    a, b = players
    siege(pvp, a, b)
    turn = engine.start_turn(pvp, a, None, t0)
    engine.submit_answer(pvp, turn.id, a, wrong_answer(turn.question), t0 + secs(2))
    engine.advance(pvp, t0 + secs(30))
    assert pvp.phase == Match.Phase.CHALLENGE
    assert sum(1 for o in owners(pvp).values() if o == b.id) == 1


def test_lagimci_chooses_gate_in_siege(pvp, players, t0):
    a, b = players
    set_avatars(players, "lagimci")
    siege(pvp, a, b)
    activate(pvp, a, t0)
    turn = engine.start_turn(pvp, a, "sultanahmet", t0)
    assert turn.target_gate_code == "sultanahmet"
    pvp.turns.all().delete()


def test_siege_time_up_decided_by_breached_gates_when_districts_equal(pvp, players, t0):
    a, b = players
    for code, owner in [("fatih", a), ("sisli", a), ("uskudar", a), ("bakirkoy", b), ("beyoglu", b), ("besiktas", b)]:
        MatchDistrict.objects.filter(match=pvp, district_code=code).update(owner=owner)  # 3-3, kadikoy boş
    for g in pvp.gates.filter(defender=b, gate_order__lte=2):
        g.is_breached = True
        g.save()
    engine._finish_match(pvp, t0, "time_up")
    assert pvp.winner_id == a.id


# ------------------------------------------------------------------ zorluk ve joker

def test_difficulty_grows_with_gates_and_turns(pvp):
    assert engine.question_difficulty(pvp, gate="yedikule") == 1
    assert engine.question_difficulty(pvp, gate="balat") == 2
    assert engine.question_difficulty(pvp, gate="sultanahmet") == 3
    assert engine.question_difficulty(pvp) == 1


def test_pick_question_prefers_requested_difficulty(questions):
    import random

    from apps.questions.selection import pick_question

    q = pick_question([], [], random.Random(1), difficulty=3)
    assert q.difficulty == 3


def test_joker_removes_two_wrong_options_once(pvp, players, t0):
    a, b = players
    challenge(pvp, a, b, {"bakirkoy", "uskudar"})
    engine.start_turn(pvp, a, "fatih", t0)
    t1 = t0 + secs(1)
    engine.use_joker(pvp, a, t1)
    turn = pvp.turns.get()
    hint = engine._fx(pvp)["joker"]
    q = turn.question
    assert len(hint["removed"]) == 2 and q.correct_option_index not in hint["removed"]
    with pytest.raises(GameError) as e:
        engine.use_joker(pvp, a, t1)
    assert e.value.error_code == "joker_unavailable"
    # rakibin ipucu görmediği durum: state yalnızca kullanana gösterir
    from apps.matches.state import build_state

    assert build_state(pvp, a, t1)["joker"]["hint"]["removed_options"] == hint["removed"]
    assert build_state(pvp, b, t1)["joker"]["hint"] is None
    assert build_state(pvp, b, t1)["joker"]["used"] is False


def test_joker_gives_range_for_numeric(pvp, players, t0):
    a, b = players
    challenge(pvp, a, b, {"bakirkoy", "uskudar"})
    Question.objects.exclude(category="closest_guess").update(is_active=False)
    Question.objects.filter(category="closest_guess").update(is_active=True)
    engine.start_turn(pvp, a, "fatih", t0)
    engine.use_joker(pvp, a, t0 + secs(1))
    lo, hi = engine._fx(pvp)["joker"]["range"]
    ans = float(pvp.turns.get().question.numeric_answer)
    assert lo <= ans <= hi
