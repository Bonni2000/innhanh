"""Bảng giá mẫu để có cái mà chỉnh: sửa trong admin, mục Bảng giá in và Gia công thêm."""

from django.db import migrations

PAPERS = (
    ("A4 thường", "Giấy 70gsm, hợp in tài liệu", 500, 800, 2000, 3500),
    ("A4 dày", "Giấy 100gsm, hợp hồ sơ, bìa", 1000, 1500, 3000, 5000),
    ("A3", "Bản vẽ, áp phích nhỏ", 1500, 2500, 5000, 9000),
    ("Giấy ảnh A4", "Mặt bóng, in ảnh", None, None, 10000, None),
)
EXTRAS = (("Đóng ghim", 0, "copy"), ("Gáy lò xo, bìa kính", 15000, "copy"), ("Ép plastic", 5000, "sheet"))


def seed(apps, schema_editor):
    Paper, Extra = apps.get_model("printing", "Paper"), apps.get_model("printing", "Extra")
    for i, (name, description, b1, b2, c1, c2) in enumerate(PAPERS, 1):
        Paper.objects.create(name=name, description=description, bw_single=b1, bw_double=b2,
                             color_single=c1, color_double=c2, position=i)
    for i, (name, price, unit) in enumerate(EXTRAS, 1):
        Extra.objects.create(name=name, price=price, unit=unit, position=i)
    apps.get_model("printing", "Shop").objects.get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [("printing", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
