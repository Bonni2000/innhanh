"""Tiệm chỉ in đen trắng và chỉ đóng ghim: bỏ giấy chỉ in màu và các gia công mẫu khác."""

from django.db import migrations


def prune(apps, schema_editor):
    apps.get_model("printing", "Paper").objects.filter(bw_single=None, bw_double=None).delete()
    apps.get_model("printing", "Extra").objects.filter(name__in=("Gáy lò xo, bìa kính", "Ép plastic")).delete()


class Migration(migrations.Migration):
    dependencies = [("printing", "0002_bang_gia_mau")]
    operations = [migrations.RunPython(prune, migrations.RunPython.noop)]
