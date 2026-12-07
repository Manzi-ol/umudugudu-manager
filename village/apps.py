from django.apps import AppConfig


class VillageConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "village"
    verbose_name = "Village management"

    def ready(self):
        from . import signals  # noqa: F401
