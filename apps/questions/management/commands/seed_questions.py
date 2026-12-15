from django.core.management.base import BaseCommand

from apps.questions.models import Category, Question, QuestionType
from apps.questions.seed_data import (
    DIFFICULTY_OVERRIDES,
    MULTIPLE_CHOICE,
    MULTIPLE_CHOICE_CULTURE,
    MULTIPLE_CHOICE_GENERAL,
    MULTIPLE_CHOICE_HARDER,
    MULTIPLE_CHOICE_HISTORY,
    NUMERIC_GUESS,
    NUMERIC_GUESS_HARDER,
    NUMERIC_GUESS_MORE,
)


class Command(BaseCommand):
    help = "Örnek soru havuzunu yükler (tekrar çalıştırmak güvenlidir; soru metnine göre günceller)."

    def handle(self, *args, **options):
        created = 0
        mcq = [(*row, DIFFICULTY_OVERRIDES.get(row[1], 1)) for row in MULTIPLE_CHOICE] + MULTIPLE_CHOICE_HARDER + MULTIPLE_CHOICE_CULTURE + MULTIPLE_CHOICE_GENERAL + MULTIPLE_CHOICE_HISTORY
        numeric = [(*row, DIFFICULTY_OVERRIDES.get(row[0], 1)) for row in NUMERIC_GUESS] + NUMERIC_GUESS_HARDER + NUMERIC_GUESS_MORE
        for category, prompt, options, correct, difficulty in mcq:
            _, was_created = Question.objects.update_or_create(
                prompt=prompt,
                defaults={
                    "category": category,
                    "question_type": QuestionType.MULTIPLE_CHOICE,
                    "options": options,
                    "correct_option_index": correct,
                    "difficulty": difficulty,
                    "is_active": True,
                },
            )
            created += was_created
        for prompt, value, unit, ratio, difficulty in numeric:
            _, was_created = Question.objects.update_or_create(
                prompt=prompt,
                defaults={
                    "category": Category.CLOSEST_GUESS,
                    "question_type": QuestionType.NUMERIC_GUESS,
                    "numeric_answer": value,
                    "numeric_tolerance_ratio": ratio,
                    "unit_label": unit,
                    "difficulty": difficulty,
                    "is_active": True,
                },
            )
            created += was_created
        total = Question.objects.count()
        self.stdout.write(self.style.SUCCESS(f"{created} yeni soru eklendi, havuzda toplam {total} soru var."))
