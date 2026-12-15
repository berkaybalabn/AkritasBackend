import uuid

from django.db import models


class Category(models.TextChoices):
    GENERAL_KNOWLEDGE = "general_knowledge", "Genel Kültür"
    CHEMISTRY = "chemistry", "Kimya"
    CLOSEST_GUESS = "closest_guess", "En Yakını Tahmin Etme"
    HISTORY = "history", "Tarih"
    POP_CULTURE = "pop_culture", "Kültür & Sanat"


class QuestionType(models.TextChoices):
    MULTIPLE_CHOICE = "multiple_choice", "Çoktan seçmeli"
    NUMERIC_GUESS = "numeric_guess", "Sayısal tahmin"


class Question(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category = models.CharField(max_length=30, choices=Category.choices, db_index=True)
    question_type = models.CharField(max_length=20, choices=QuestionType.choices)
    prompt = models.TextField(unique=True)
    options = models.JSONField(null=True, blank=True)  # ["A", "B", "C", "D"]
    correct_option_index = models.SmallIntegerField(null=True, blank=True)
    numeric_answer = models.FloatField(null=True, blank=True)
    numeric_tolerance_ratio = models.FloatField(default=0.20)
    # Cevabı 0 olan sorular için oran işe yaramaz; doluysa oranın yerine geçer.
    numeric_tolerance_abs = models.FloatField(null=True, blank=True)
    unit_label = models.CharField(max_length=30, null=True, blank=True)
    # 1 kolay, 2 orta, 3 zor: maç ilerledikçe ve kuşatmada kapılar yıkıldıkça zorlaşır
    difficulty = models.SmallIntegerField(default=1, db_index=True)
    is_active = models.BooleanField(default=True)

    def tolerance(self):
        if self.numeric_tolerance_abs is not None:
            return abs(self.numeric_tolerance_abs)
        return abs(self.numeric_answer or 0) * self.numeric_tolerance_ratio

    def __str__(self):
        return f"[{self.category}] {self.prompt[:60]}"
