from django.core.management.base import BaseCommand

from printing.cleanup import clean


class Command(BaseCommand):
    help = "Xoá các file đã quá hạn giữ (bình thường /health/ tự làm việc này)."

    def handle(self, *args, **options):
        self.stdout.write(f"Đã xoá {clean()} file.")
