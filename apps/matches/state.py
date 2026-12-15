"""Bir oyuncunun gördüğü maç durumu. Doğru cevap yalnızca tur bittikten sonra açıklanır."""
from apps.questions.models import QuestionType

from .constants import DISTRICTS
from .engine import deadline_of
from .models import Match, MatchTurn


def _iso(dt):
    return dt.isoformat() if dt else None


def _remaining(dt, now):
    return max(0.0, round((dt - now).total_seconds(), 2)) if dt else None


def _public_question(q):
    data = {
        "id": str(q.id),
        "category": q.category,
        "type": q.question_type,
        "prompt": q.prompt,
        "unit_label": q.unit_label,
    }
    if q.question_type == QuestionType.MULTIPLE_CHOICE:
        data["options"] = q.options
    return data


def _revealed_turn(turn):
    q = turn.question
    correct = (
        {"option_index": q.correct_option_index}
        if q.question_type == QuestionType.MULTIPLE_CHOICE
        else {"numeric_value": q.numeric_answer}
    )
    return {
        "id": str(turn.id),
        "turn_number": turn.turn_number,
        "attacker_id": str(turn.attacker_id),
        "defender_id": str(turn.defender_id) if turn.defender_id else None,
        "target_district_code": turn.target_district_code,
        "question": _public_question(q),
        "correct_answer": correct,
        "attacker_answer": turn.attacker_answer,
        "defender_answer": turn.defender_answer,
        "attacker_won": turn.is_attacker_correct,
        "transferred_district_code": turn.transferred_district_code,
    }


def build_state(match, viewer, now):
    owners = {d.district_code: d.owner_id for d in match.districts.all()}
    counts = {}
    for owner in owners.values():
        if owner:
            counts[owner] = counts.get(owner, 0) + 1

    players = []
    for slot, p in ((1, match.player1), (2, match.player2)):
        if p is None:
            continue
        players.append(
            {
                "id": str(p.id),
                "username": p.username,
                "is_bot": p.is_bot,
                "avatar": p.avatar,
                "slot": slot,  # 1 = mercan, 2 = turkuaz
                "district_count": counts.get(p.id, 0),
            }
        )

    turn = match.turns.select_related("question").order_by("-turn_number").first()
    active_turn = last_turn = pending = None
    if turn is not None:
        if turn.status == MatchTurn.Status.ANSWERING:
            role = "attacker" if viewer.id == turn.attacker_id else "defender" if viewer.id == turn.defender_id else None
            active_turn = {
                "id": str(turn.id),
                "turn_number": turn.turn_number,
                "attacker_id": str(turn.attacker_id),
                "defender_id": str(turn.defender_id) if turn.defender_id else None,
                "target_district_code": turn.target_district_code,
                "question": _public_question(turn.question),
                "started_at": _iso(turn.question_started_at),
                "deadline": _iso(deadline_of(turn)),
                "must_answer": role is not None and getattr(turn, f"{role}_answered_at") is None,
                "you_answered": role is not None and getattr(turn, f"{role}_answered_at") is not None,
            }
        else:
            last_turn = _revealed_turn(turn)
            if turn.status == MatchTurn.Status.AWAITING_SELECTION:
                pending = {
                    "kind": turn.selection_kind,
                    "player_id": str(turn.attacker_id),
                    "turn_id": str(turn.id),
                    "deadline": _iso(match.step_deadline),
                }

    result = None
    if match.status in (Match.Status.COMPLETED, Match.Status.CANCELLED):
        result = {
            "winner_id": str(match.winner_id) if match.winner_id else None,
            "is_draw": match.is_draw,
            "reason": match.end_reason,
        }

    return {
        "id": str(match.id),
        "room_code": match.room_code,
        "mode": match.mode,
        "bot_difficulty": match.bot_difficulty or None,
        "version": match.version,
        "server_time": _iso(now),
        "status": match.status,
        "phase": match.phase,
        "step": match.step,
        "you": {"player_id": str(viewer.id), "slot": 1 if match.player1_id == viewer.id else 2},
        "players": players,
        "districts": [
            {
                "code": code,
                "name": name,
                "side": side,
                "owner_id": str(owners[code]) if owners.get(code) else None,
            }
            for code, (name, side) in DISTRICTS.items()
        ],
        "current_turn_player_id": str(match.current_turn_player_id) if match.current_turn_player_id else None,
        "is_my_turn": match.current_turn_player_id == viewer.id,
        "match_ends_at": _iso(match.ends_at),
        "match_remaining_seconds": _remaining(match.ends_at, now) if match.status == Match.Status.IN_PROGRESS else None,
        "step_deadline": _iso(match.step_deadline),
        "step_remaining_seconds": _remaining(match.step_deadline, now),
        "active_turn": active_turn,
        "pending_selection": pending,
        "last_turn": last_turn,
        "result": result,
    }
