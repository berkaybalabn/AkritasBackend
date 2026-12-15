"""Bilgisayar rakibi. Saf fonksiyonlar: veritabanına dokunmaz, rastgelelik `rng` ile enjekte edilir."""
import math

from apps.questions.models import QuestionType

ACCURACY = {"easy": 0.45, "normal": 0.65, "hard": 0.85}
# Zor bot daha hızlı düşünür.
SPEED = {"easy": 1.3, "normal": 1.0, "hard": 0.7}


def think_delay(kind, difficulty, rng):
    """Botun hamleden önce 'düşünme' süresi (saniye)."""
    low, high = {"start": (1.5, 3.5), "answer": (3.0, 9.0), "select": (1.0, 2.5)}[kind]
    return rng.uniform(low, high) * SPEED.get(difficulty, 1.0)


def make_answer(question, difficulty, rng):
    accuracy = ACCURACY.get(difficulty, 0.65)
    if question.question_type == QuestionType.MULTIPLE_CHOICE:
        wrong = [i for i in range(len(question.options)) if i != question.correct_option_index]
        if rng.random() < accuracy or not wrong:
            return {"option_index": question.correct_option_index}
        return {"option_index": rng.choice(wrong)}

    truth = question.numeric_answer
    tol = question.tolerance() or max(abs(truth) * 0.2, 1.0)
    if rng.random() < accuracy:
        guess = truth + rng.uniform(-0.6, 0.6) * tol  # toleransın içinde
    else:
        guess = truth + rng.choice([-1, 1]) * rng.uniform(1.3, 3.0) * tol  # toleransın dışında
    if float(truth).is_integer() and not math.isclose(tol, 0):
        guess = round(guess)
    return {"numeric_value": float(guess)}
