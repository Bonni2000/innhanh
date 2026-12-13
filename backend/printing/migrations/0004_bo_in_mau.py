from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("printing", "0003_chi_in_den_trang")]
    operations = [
        migrations.RemoveField("orderfile", "color"),
        migrations.RemoveField("paper", "color_single"),
        migrations.RemoveField("paper", "color_double"),
        migrations.RenameField("paper", "bw_single", "price_single"),
        migrations.RenameField("paper", "bw_double", "price_double"),
        migrations.AlterField("paper", "price_single", models.PositiveIntegerField("giá in 1 mặt", blank=True, null=True)),
        migrations.AlterField("paper", "price_double", models.PositiveIntegerField("giá in 2 mặt", blank=True, null=True)),
        migrations.AlterField("paper", "name", models.CharField("loại giấy", help_text="Ví dụ: A4 thường, A4 dày, A3.", max_length=60)),
    ]
