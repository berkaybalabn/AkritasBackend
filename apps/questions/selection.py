import random

from .models import Question


def choose_category(recent, candidates, rng=random):
    """Art arda en fazla 2 kez aynı kategori: son ikisi aynıysa o kategori aday havuzundan çıkar."""
    pool = sorted(candidates)
    if len(recent) >= 2 and recent[-1] == recent[-2]:
        reduced = [c for c in pool if c != recent[-1]]
        pool = reduced or pool
    return rng.choice(pool)


def pick_question(recent_categories, used_question_ids, rng=random, force_category=None, difficulty=None):
    """Maçta sorulmamış, kategori kuralına uyan rastgele bir soru döndürür.

    `difficulty` verilirse o seviye tercih edilir; o seviyede soru yoksa en yakın seviyeye geçilir.
    Soru havuzu tükenirse (çok uzun maç) son çare olarak tekrar sorulmasına izin verilir.
    """
    active = Question.objects.filter(is_active=True)
    fresh = active.exclude(id__in=list(used_question_ids))
    if not fresh.exists():
        fresh = active
    if not fresh.exists():
        raise LookupError("Soru havuzu boş. `python manage.py seed_questions` çalıştırın.")

    levels = sorted(set(fresh.values_list("difficulty", flat=True)))
    if difficulty is not None:
        levels.sort(key=lambda d: (abs(d - difficulty), d))
    for level in levels if difficulty is not None else [None]:
        pool = fresh if level is None else fresh.filter(difficulty=level)
        categories = set(pool.values_list("category", flat=True))
        if not categories:
            continue
        if force_category and force_category in categories:  # Şeyhülislam fetvası / Kazasker düellosu
            category = force_category
        else:
            category = choose_category(recent_categories, categories, rng)
        ids = list(pool.filter(category=category).values_list("id", flat=True))
        return Question.objects.get(id=rng.choice(ids))
    raise LookupError("Uygun soru bulunamadı.")
