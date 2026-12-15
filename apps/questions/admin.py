from django.contrib import admin

from .models import Question


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("prompt", "category", "question_type", "is_active")
    list_filter = ("category", "question_type", "is_active")
    search_fields = ("prompt",)
