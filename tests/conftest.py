import random
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.matches import engine
from apps.matches.models import Match
from apps.players.models import Player
from apps.questions.models import Question


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


@pytest.fixture
def t0():
    return timezone.now()


@pytest.fixture
def rng():
    return random.Random(1234)


@pytest.fixture
def questions(db):
    """Gerçek seed verisi."""
    from django.core.management import call_command

    call_command("seed_questions", verbosity=0)


@pytest.fixture
def players(db):
    return Player.objects.create(username="Ali"), Player.objects.create(username="Veli")


@pytest.fixture
def pvp(players, questions, t0):
    """Başlamış iki oyunculu maç; sıra her zaman players[0]'da."""
    a, b = players
    match = engine.create_match(a, Match.Mode.PVP, "", t0)
    engine.join_match(match, b, t0)
    match.current_turn_player_id = a.id
    match.save()
    return match


def refresh(match):
    return Match.objects.select_related("player1", "player2").get(id=match.id)


def correct_answer(question):
    if question.question_type == "multiple_choice":
        return {"option_index": question.correct_option_index}
    return {"numeric_value": question.numeric_answer}


def wrong_answer(question):
    if question.question_type == "multiple_choice":
        return {"option_index": (question.correct_option_index + 1) % 4}
    return {"numeric_value": question.numeric_answer * 5 + 100}


def secs(n):
    return timedelta(seconds=n)
