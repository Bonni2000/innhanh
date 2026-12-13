from django.apps import AppConfig
from django.conf import settings
from django.db.backends.signals import connection_created


def use_schema(sender, connection, **kwargs):
    """Giữ các bảng của In Nhanh trong schema riêng, để dùng chung Supabase với dự án khác."""
    schema = settings.DB_SCHEMA
    if schema and connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
            cursor.execute(f'SET search_path TO "{schema}"')


class CoreConfig(AppConfig):
    name = "config"
    verbose_name = "In Nhanh"

    def ready(self):
        connection_created.connect(use_schema, dispatch_uid="innhanh-db-schema")
