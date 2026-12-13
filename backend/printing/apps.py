from django.apps import AppConfig


class PrintingConfig(AppConfig):
    name = "printing"
    verbose_name = "In ấn"

    def ready(self):
        from . import signals  # noqa: F401
