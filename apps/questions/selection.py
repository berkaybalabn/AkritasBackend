import random

from .models import Question


def choose_category(recent, candidates, rng=random):
    """Art arda en fazla 2 kez aynı kategori: son ikisi aynıysa o kategori aday havuzundan çıkar."""
    pool = sorted(candidates)
    if len(recent) >= 2 and recent[-1] == recent[-2]:
        reduced = [c for c in pool if c != recent[-1]]
        pool = reduced or pool
    return rng.choice(pool)


def pick_question(recent_categories, used_question_ids, rng=random, force_category=None):
    """Maçta sorulmamış, kategori kuralına uyan rastgele bir soru döndürür.

    Soru havuzu tükenirse (çok uzun maç) son çare olarak tekrar sorulmasına izin verilir.
    """
    active = Question.objects.filter(is_active=True)
    fresh = active.exclude(id__in=list(used_question_ids))
    categories = set(fresh.values_list("category", flat=True))
    if not categories:
        fresh = active
        categories = set(active.values_list("category", flat=True))
    if not categories:
        raise LookupError("Soru havuzu boş. `python manage.py seed_questions` çalıştırın.")
    if force_category and force_category in categories:  # Şeyhülislam fetvası / Kazasker düellosu
        category = force_category
    else:
        category = choose_category(recent_categories, categories, rng)
    ids = list(fresh.filter(category=category).values_list("id", flat=True))
    return Question.objects.get(id=rng.choice(ids))
