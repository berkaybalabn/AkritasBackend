import pytest

from apps.core.exceptions import GameError
from apps.matches import engine
from apps.matches.constants import DISTRICT_CODES
from apps.matches.models import Match, MatchDistrict, MatchTurn
from apps.questions.models import Question
from tests.conftest import correct_answer, refresh, secs, wrong_answer

pytestmark = pytest.mark.django_db


def owners(match):
    return {d.district_code: d.owner_id for d in match.districts.all()}


def play_turn(match, player, t, answer_fn, target=None, other=None, other_fn=None):
    turn = engine.start_turn(match, player, target, t)
    t = t + secs(3)
    engine.submit_answer(match, turn.id, player, answer_fn(turn.question), t)
    if other is not None:
        engine.submit_answer(match, turn.id, other, other_fn(turn.question), t + secs(1))
    return turn, t


def fill_map(match, a, b, a_codes):
    for code in DISTRICT_CODES:
        MatchDistrict.objects.filter(match=match, district_code=code).update(
            owner=a if code in a_codes else b
        )
    match.phase = Match.Phase.CHALLENGE
    match.save()


# ------------------------------------------------------------------ Faz 1

def test_conquest_correct_answer_then_claim(pvp, players, t0):
    a, b = players
    turn, t = play_turn(pvp, a, t0, correct_answer)
    assert pvp.step == Match.Step.SELECTING
    engine.claim_district(pvp, a, "fatih", t)
    assert owners(pvp)["fatih"] == a.id
    assert pvp.current_turn_player_id == b.id and pvp.step == Match.Step.IDLE


def test_conquest_wrong_answer_passes_turn(pvp, players, t0):
    a, b = players
    play_turn(pvp, a, t0, wrong_answer)
    assert pvp.current_turn_player_id == b.id
    assert not any(owners(pvp).values())


def test_cannot_claim_taken_district_or_out_of_turn(pvp, players, t0):
    a, b = players
    _, t = play_turn(pvp, a, t0, correct_answer)
    with pytest.raises(GameError):
        engine.claim_district(pvp, b, "fatih", t)  # sıra/seçim a'da
    engine.claim_district(pvp, a, "fatih", t)
    _, t = play_turn(pvp, b, t, correct_answer)
    with pytest.raises(GameError) as e:
        engine.claim_district(pvp, b, "fatih", t)
    assert e.value.error_code == "district_not_free"


def test_answer_after_grace_rejected_and_turn_times_out(pvp, players, t0):
    a, _ = players
    turn = engine.start_turn(pvp, a, None, t0)
    with pytest.raises(GameError) as e:
        engine.submit_answer(pvp, turn.id, a, correct_answer(turn.question), t0 + secs(16.6))
    assert e.value.error_code == "too_late"
    # 16.4 sn (15 + 1.5 tolerans içinde) kabul
    engine.submit_answer(pvp, turn.id, a, correct_answer(turn.question), t0 + secs(16.4))
    assert pvp.step == Match.Step.SELECTING


def test_no_answer_counts_as_wrong_after_timeout(pvp, players, t0):
    a, b = players
    engine.start_turn(pvp, a, None, t0)
    assert not engine.advance(pvp, t0 + secs(16))
    assert engine.advance(pvp, t0 + secs(17))
    assert pvp.current_turn_player_id == b.id and pvp.step == Match.Step.IDLE


def test_double_answer_and_wrong_player_rejected(pvp, players, t0):
    a, b = players
    turn = engine.start_turn(pvp, a, None, t0)
    with pytest.raises(GameError):
        engine.submit_answer(pvp, turn.id, b, correct_answer(turn.question), t0 + secs(1))
    with pytest.raises(GameError):
        engine.submit_answer(pvp, turn.id, a, {"option_index": 9, "numeric_value": "x"}, t0 + secs(1))


def test_turn_not_started_in_time_passes_without_penalty(pvp, players, t0):
    a, b = players
    engine.advance(pvp, t0 + secs(21))
    assert pvp.current_turn_player_id == b.id
    assert pvp.turns.count() == 0


def test_cannot_start_out_of_turn_or_with_target_in_conquest(pvp, players, t0):
    a, b = players
    with pytest.raises(GameError):
        engine.start_turn(pvp, b, None, t0)
    with pytest.raises(GameError):
        engine.start_turn(pvp, a, "fatih", t0)


def test_no_repeated_questions_in_a_match(pvp, players, t0):
    a, b = players
    t = t0
    for i in range(20):
        p = a if i % 2 == 0 else b
        pvp.current_turn_player_id = p.id
        turn, t = play_turn(pvp, p, t, wrong_answer)
        t += secs(1)
    ids = list(pvp.turns.values_list("question_id", flat=True))
    assert len(ids) == len(set(ids)) == 20


def test_conquest_completes_into_challenge(pvp, players, t0):
    a, b = players
    t = t0
    codes = iter(DISTRICT_CODES)
    while pvp.phase == Match.Phase.CONQUEST:
        p = pvp.player_by_id(pvp.current_turn_player_id)
        _, t = play_turn(pvp, p, t, correct_answer)
        engine.claim_district(pvp, p, next(codes), t)
    assert pvp.phase == Match.Phase.CHALLENGE and pvp.status == Match.Status.IN_PROGRESS


# ------------------------------------------------------------------ Faz 2

def mcq_only(monkeypatch=None):
    Question.objects.exclude(question_type="multiple_choice").update(is_active=False)


def test_challenge_correct_takes_district(pvp, players, t0):
    a, b = players
    mcq_only()
    fill_map(pvp, a, b, {"fatih", "sisli", "uskudar"})
    pvp.current_turn_player_id = a.id
    _, t = play_turn(pvp, a, t0, correct_answer, target="beyoglu", other=b, other_fn=wrong_answer)
    assert owners(pvp)["beyoglu"] == a.id
    assert pvp.current_turn_player_id == b.id


def test_challenge_wrong_forces_forfeit_selection(pvp, players, t0):
    a, b = players
    mcq_only()
    fill_map(pvp, a, b, {"fatih", "sisli", "uskudar"})
    _, t = play_turn(pvp, a, t0, wrong_answer, target="beyoglu", other=b, other_fn=correct_answer)
    assert pvp.step == Match.Step.SELECTING
    with pytest.raises(GameError):
        engine.forfeit_district(pvp, a, "beyoglu", t)  # kendi ilçesi değil
    engine.forfeit_district(pvp, a, "sisli", t)
    assert owners(pvp)["sisli"] == b.id and owners(pvp)["beyoglu"] == b.id
    assert pvp.current_turn_player_id == b.id


def test_challenge_requires_both_answers_or_timeout(pvp, players, t0):
    a, b = players
    mcq_only()
    fill_map(pvp, a, b, {"fatih", "sisli", "uskudar"})
    turn = engine.start_turn(pvp, a, "beyoglu", t0)
    engine.submit_answer(pvp, turn.id, a, correct_answer(turn.question), t0 + secs(2))
    assert pvp.step == Match.Step.ANSWERING  # savunan bekleniyor
    engine.advance(pvp, t0 + secs(17))
    assert owners(pvp)["beyoglu"] == a.id


def test_challenge_target_must_belong_to_opponent(pvp, players, t0):
    a, b = players
    fill_map(pvp, a, b, {"fatih", "sisli", "uskudar"})
    with pytest.raises(GameError):
        engine.start_turn(pvp, a, "fatih", t0)
    with pytest.raises(GameError):
        engine.start_turn(pvp, a, None, t0)


def test_last_district_auto_forfeited_and_siege_starts(pvp, players, t0):
    a, b = players
    mcq_only()
    fill_map(pvp, a, b, {"fatih"})
    _, t = play_turn(pvp, a, t0, wrong_answer, target="beyoglu", other=b, other_fn=correct_answer)
    assert pvp.status == Match.Status.IN_PROGRESS
    assert pvp.phase == Match.Phase.CAPITAL_SIEGE  # 7-0: başkent kuşatması
    assert pvp.current_turn_player_id == b.id


def test_numeric_challenge_closest_wins_even_outside_tolerance(pvp, players, t0):
    a, b = players
    Question.objects.exclude(prompt__startswith="Türkiye'de kaç il").update(is_active=False)
    fill_map(pvp, a, b, {"fatih", "sisli", "uskudar"})
    turn = engine.start_turn(pvp, a, "beyoglu", t0)
    engine.submit_answer(pvp, turn.id, a, {"numeric_value": 60}, t0 + secs(5))  # fark 21
    engine.submit_answer(pvp, turn.id, b, {"numeric_value": 20}, t0 + secs(4))  # fark 61
    assert owners(pvp)["beyoglu"] == a.id


def test_numeric_challenge_tie_goes_to_faster(pvp, players, t0):
    a, b = players
    Question.objects.exclude(prompt__startswith="Türkiye'de kaç il").update(is_active=False)
    fill_map(pvp, a, b, {"fatih", "sisli", "uskudar"})
    turn = engine.start_turn(pvp, a, "beyoglu", t0)
    engine.submit_answer(pvp, turn.id, a, {"numeric_value": 80}, t0 + secs(5))  # fark 1
    engine.submit_answer(pvp, turn.id, b, {"numeric_value": 82}, t0 + secs(3))  # fark 1, daha hızlı
    assert owners(pvp)["beyoglu"] == b.id and pvp.step == Match.Step.SELECTING


def test_numeric_challenge_nobody_answers_attacker_loses(pvp, players, t0):
    a, b = players
    Question.objects.exclude(prompt__startswith="Türkiye'de kaç il").update(is_active=False)
    fill_map(pvp, a, b, {"fatih", "sisli", "uskudar"})
    engine.start_turn(pvp, a, "beyoglu", t0)
    engine.advance(pvp, t0 + secs(17))
    assert pvp.step == Match.Step.SELECTING
    assert pvp.turns.get().is_attacker_correct is False


def test_numeric_conquest_uses_tolerance(pvp, players, t0):
    a, _ = players
    Question.objects.exclude(prompt__startswith="Türkiye'de kaç il").update(is_active=False)
    turn = engine.start_turn(pvp, a, None, t0)
    engine.submit_answer(pvp, turn.id, a, {"numeric_value": 95}, t0 + secs(2))  # 81 ±%20 = 16.2 -> 97.2
    assert pvp.step == Match.Step.SELECTING


def test_selection_timeout_picks_random(pvp, players, t0):
    a, b = players
    _, t = play_turn(pvp, a, t0, correct_answer)
    engine.advance(pvp, t + secs(16))
    assert list(owners(pvp).values()).count(a.id) == 1
    assert pvp.current_turn_player_id == b.id


# ------------------------------------------------------------------ Maç sonu

def test_time_up_winner_by_district_count(pvp, players, t0):
    a, b = players
    MatchDistrict.objects.filter(match=pvp, district_code__in=["fatih", "sisli"]).update(owner=a)
    MatchDistrict.objects.filter(match=pvp, district_code="uskudar").update(owner=b)
    engine.mark_seen(pvp, a.id, t0 + secs(300)); engine.mark_seen(pvp, b.id, t0 + secs(300))
    engine.advance(pvp, t0 + secs(301))
    assert pvp.status == Match.Status.COMPLETED and pvp.winner_id == a.id and pvp.end_reason == "time_up"


def test_time_up_equal_is_draw(pvp, players, t0):
    a, b = players
    engine.mark_seen(pvp, a.id, t0 + secs(300)); engine.mark_seen(pvp, b.id, t0 + secs(300))
    engine.advance(pvp, t0 + secs(301))
    assert pvp.is_draw and pvp.winner_id is None


def test_active_question_completes_after_time_up(pvp, players, t0):
    a, b = players
    start = t0 + secs(295)
    for p in (a, b):
        engine.mark_seen(pvp, p.id, start)
    pvp.step_deadline = start + secs(20)
    turn = engine.start_turn(pvp, a, None, start)
    engine.mark_seen(pvp, a.id, start + secs(8)); engine.mark_seen(pvp, b.id, start + secs(8))
    engine.advance(pvp, start + secs(8))  # maç süresi (300) doldu ama soru sürüyor
    assert pvp.status == Match.Status.IN_PROGRESS
    engine.submit_answer(pvp, turn.id, a, correct_answer(turn.question), start + secs(9))
    engine.claim_district(pvp, a, "fatih", start + secs(10))
    assert pvp.status == Match.Status.COMPLETED and pvp.winner_id == a.id


def test_disconnect_after_35_seconds_forfeits(pvp, players, t0):
    a, b = players
    engine.mark_seen(pvp, a.id, t0 + secs(30))
    engine.advance(pvp, t0 + secs(34))
    assert pvp.status == Match.Status.IN_PROGRESS  # b son görülme: t0, 34 sn
    engine.advance(pvp, t0 + secs(36))
    assert pvp.status == Match.Status.COMPLETED
    assert pvp.winner_id == a.id and pvp.end_reason == "disconnect"


def test_leave_match_gives_win_to_opponent(pvp, players, t0):
    a, b = players
    engine.leave_match(pvp, a, t0 + secs(1))
    assert pvp.winner_id == b.id and pvp.end_reason == "forfeit"


def test_waiting_room_expires_and_cannot_be_joined(players, questions, t0):
    a, b = players
    match = engine.create_match(a, Match.Mode.PVP, "", t0)
    engine.advance(match, t0 + secs(601))
    assert match.status == Match.Status.CANCELLED
    with pytest.raises(GameError):
        engine.join_match(match, b, t0 + secs(602))


def test_cannot_join_own_room(players, questions, t0):
    a, _ = players
    match = engine.create_match(a, Match.Mode.PVP, "", t0)
    with pytest.raises(GameError):
        engine.join_match(match, a, t0)


# ------------------------------------------------------------------ Bot

@pytest.mark.parametrize("difficulty", ["easy", "normal", "hard"])
def test_bot_match_runs_to_completion(players, questions, t0, rng, difficulty):
    """İnsan hep doğru bilir ve hızlı oynar; maç sonunda biter, takılma yok."""
    human, _ = players
    match = engine.create_match(human, Match.Mode.BOT, difficulty, t0, rng=rng)
    t = t0
    for _ in range(3000):
        t += secs(1)
        engine.mark_seen(match, human.id, t)
        engine.advance(match, t, rng)
        if match.status == Match.Status.COMPLETED:
            break
        turn = match.turns.select_related("question").order_by("-turn_number").first()
        if match.step == Match.Step.IDLE and match.current_turn_player_id == human.id:
            target = None
            if match.phase == Match.Phase.CHALLENGE:
                target = rng.choice(engine._attackable(match, human.id))
            engine.start_turn(match, human, target, t, rng)
        elif match.step == Match.Step.ANSWERING:
            role_defender = turn.defender_id == human.id
            if not (turn.defender_answered_at if role_defender else turn.attacker_answered_at) and human.id in (turn.attacker_id, turn.defender_id):
                engine.submit_answer(match, turn.id, human, correct_answer(turn.question), t)
        elif match.step == Match.Step.SELECTING and turn.selection_player_id == human.id:
            if turn.selection_kind == "claim":
                engine.claim_district(match, human, engine._free_districts(match)[0], t)
            elif turn.selection_kind == "retake":
                engine.claim_district(match, human, engine._owned_by(match, match.opponent_id(human.id))[0], t)
            else:
                engine.forfeit_district(match, human, engine._owned_by(match, human.id)[0], t)
    assert match.status == Match.Status.COMPLETED
    assert match.end_reason in {"time_up", "capital_conquered"}


def test_bot_never_logs_in(players):
    from apps.players.auth import BearerPlayerAuthentication
    from rest_framework.exceptions import AuthenticationFailed
    from rest_framework.test import APIRequestFactory

    bot = engine.get_bot()
    req = APIRequestFactory().get("/", HTTP_AUTHORIZATION=f"Bearer {bot.session_token}")
    with pytest.raises(AuthenticationFailed):
        BearerPlayerAuthentication().authenticate(req)
