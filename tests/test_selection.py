import random

import pytest

from apps.questions.models import Question
from apps.questions.selection import choose_category, pick_question

ALL = {"general_knowledge", "chemistry", "closest_guess", "history", "pop_culture"}


def test_same_category_excluded_after_two_in_a_row():
    rng = random.Random(0)
    for _ in range(200):
        assert choose_category(["history", "history"], ALL, rng) != "history"


def test_same_category_allowed_after_single_repeat():
    rng = random.Random(0)
    seen = {choose_category(["chemistry", "history"], ALL, rng) for _ in range(300)}
    assert "history" in seen


def test_never_three_in_a_row_over_long_run():
    rng = random.Random(7)
    recent = []
    for _ in range(2000):
        recent.append(choose_category(recent, ALL, rng))
    assert not any(recent[i] == recent[i + 1] == recent[i + 2] for i in range(len(recent) - 2))


def test_single_category_pool_falls_back():
    assert choose_category(["history", "history"], {"history"}, random.Random(0)) == "history"


@pytest.mark.django_db
def test_pick_question_skips_used_and_inactive(questions):
    used = set(Question.objects.filter(category="history").values_list("id", flat=True)[:11])
    picks = {pick_question([], used, random.Random(i)).id for i in range(100)}
    assert not picks & used
    Question.objects.update(is_active=False)
    with pytest.raises(LookupError):
        pick_question([], set())
