from django.apps import AppConfig


class PlayersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.players"

    def ready(self):
        from . import schema  # noqa: F401  (OpenAPI auth şemasını kaydeder)
