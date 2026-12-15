"""Bir oyuncunun gördüğü maç durumu. Doğru cevap yalnızca tur bittikten sonra açıklanır."""
from apps.questions.models import QuestionType

from . import engine
from .abilities import ABILITIES
from .constants import ADJACENCY, DISTRICTS, GATES
from .engine import deadline_of
from .models import Match, MatchTurn


def _iso(dt):
    return dt.isoformat() if dt else None


def _remaining(dt, now):
    return max(0.0, round((dt - now).total_seconds(), 2)) if dt else None


def _public_question(q, hide_category=False):
    data = {
        "id": str(q.id),
        "category": None if hide_category else q.category,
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
        "target_gate_code": turn.target_gate_code,
        "stage": turn.stage,
        "stages": turn.stages,
        "ability": turn.ability,
        "defense_ability": turn.defense_ability,
        "duel": turn.duel,
        "extra_penalty": turn.extra_penalty,
    }


def _joker_view(match, viewer, now):
    """Oyuncunun tek kullanımlık jokeri. İpucu yalnızca onu kullanan oyuncuya görünür."""
    fx = engine._fx(match)
    mine = str(viewer.id) in fx["joker_used"]
    hint = fx["joker"] if fx["joker"] and fx["joker"]["player"] == str(viewer.id) else None
    turn = match.turns.order_by("-turn_number").first()
    if hint and (turn is None or str(turn.id) != hint["turn"] or turn.status != MatchTurn.Status.ANSWERING):
        hint = None
    reason = engine.joker_block_reason(match, viewer, now)
    return {
        "used": mine,
        "usable": reason is None,
        "reason": reason,
        "hint": {"removed_options": hint.get("removed"), "range": hint.get("range")} if hint else None,
    }


def _ability_view(match, viewer):
    key = viewer.avatar if viewer.avatar in ABILITIES else None
    if key is None:
        return None
    info = ABILITIES[key]
    reason = engine.ability_block_reason(match, viewer)
    return {
        "key": key,
        "name": info["name"],
        "description": info["description"],
        "needs": info["needs"],
        "used": str(viewer.id) in engine._fx(match)["used"],
        "usable": reason is None,
        "reason": reason,
    }


def build_state(match, viewer, now):
    fx = engine._fx(match)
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
                "slot": slot,
                "district_count": counts.get(p.id, 0),
                "ability": p.avatar if p.avatar in ABILITIES else None,
                "ability_used": str(p.id) in fx["used"],
                "gates_breached": engine._breach_count(match, p.id),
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
                "question": _public_question(turn.question, turn.hidden_category),
                "target_gate_code": turn.target_gate_code,
                "stage": turn.stage,
                "stages": turn.stages,
                "time_limit_seconds": turn.time_limit_seconds,
                "ability": turn.ability,
                "duel": turn.duel,
                "category_hidden": turn.hidden_category,
                "difficulty": turn.question.difficulty,
                "started_at": _iso(turn.question_started_at),
                "deadline": _iso(deadline_of(turn)),
                "must_answer": role is not None and getattr(turn, f"{role}_answered_at") is None,
                "you_answered": role is not None and getattr(turn, f"{role}_answered_at") is not None,
            }
        else:
            if turn.status == MatchTurn.Status.AWAITING_SELECTION:
                pending = {
                    "kind": turn.selection_kind,
                    "player_id": str(turn.selection_player_id or turn.attacker_id),
                    "turn_id": str(turn.id),
                    "deadline": _iso(match.step_deadline),
                }

    # Sonuç kartı için son biten tur (tahkimatlı 2. soru sürerken 1. sorunun sonucu da görünsün)
    resolved = match.turns.select_related("question").exclude(status=MatchTurn.Status.ANSWERING).order_by("-turn_number").first()
    if resolved is not None:
        last_turn = _revealed_turn(resolved)

    attackable = []
    if match.status == Match.Status.IN_PROGRESS and match.phase == Match.Phase.CHALLENGE and match.step == Match.Step.IDLE and match.current_turn_player_id == viewer.id:
        attackable = engine._attackable(match, viewer.id)
    armed = fx["armed"]

    gates = []
    for p in (match.player1, match.player2):
        if p is None:
            continue
        rows = {g.gate_code: g for g in match.gates.filter(defender_id=p.id)}
        gates.append(
            {
                "defender_id": str(p.id),
                "gates": [
                    {"code": code, "name": name, "order": i + 1, "is_breached": bool(rows.get(code) and rows[code].is_breached)}
                    for i, (code, name) in enumerate(GATES)
                ],
            }
        )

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
                "neighbors": ADJACENCY[code],
                "fortified": code in fx["fortified"],
                "locked_until_turn": fx["locks"].get(code),
            }
            for code, (name, side) in DISTRICTS.items()
        ],
        "current_turn_player_id": str(match.current_turn_player_id) if match.current_turn_player_id else None,
        "is_my_turn": match.current_turn_player_id == viewer.id,
        "match_ends_at": _iso(match.ends_at),
        "match_remaining_seconds": _remaining(match.ends_at, now) if match.status == Match.Status.IN_PROGRESS else None,
        "step_deadline": _iso(match.step_deadline),
        "step_remaining_seconds": _remaining(match.step_deadline, now),
        "turn_count": match.turns.count(),
        "attackable": attackable,
        "ability": _ability_view(match, viewer),
        "joker": _joker_view(match, viewer, now),
        "effects": {
            "armed_by": armed["player"] if armed else None,
            "armed_ability": armed["ability"] if armed else None,
            "mehter_target": fx["mehter_target"],
            "akinci_chain": fx["akinci_chain"],
        },
        "gates": gates,
        "siege": (
            {"attacker_id": str(match.current_turn_player_id), "defender_id": str(match.opponent_id(match.current_turn_player_id))}
            if match.phase == Match.Phase.CAPITAL_SIEGE
            else None
        ),
        "active_turn": active_turn,
        "pending_selection": pending,
        "last_turn": last_turn,
        "result": result,
    }
