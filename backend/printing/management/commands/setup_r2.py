"""make r2: cho phép trình duyệt tải file thẳng lên bucket (CORS), rồi thử ghi, đọc, xoá một file."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from printing import storage

ORIGINS = ["https://innhanh.vietdon.vn", "https://innhanh.onrender.com", "http://localhost:8000", "http://127.0.0.1:8000"]
RULES = [{
    "AllowedOrigins": ORIGINS,
    "AllowedMethods": ["PUT", "GET", "HEAD"],
    "AllowedHeaders": ["*"],
    "ExposeHeaders": ["ETag"],
    "MaxAgeSeconds": 3600,
}]


class Command(BaseCommand):
    help = "Đặt CORS cho bucket R2 và kiểm tra khoá."

    def handle(self, *args, **options):
        if not settings.R2_READY:
            raise CommandError("Chưa có đủ R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET.")
        from botocore.exceptions import BotoCoreError, ClientError

        client, bucket = storage.client(), settings.R2_BUCKET
        try:
            client.put_object(Bucket=bucket, Key="kiem-tra.txt", Body=b"ok")
            if storage.stored_size("kiem-tra.txt") != 2:
                raise CommandError("Ghi được nhưng đọc lại không đúng.")
            storage.delete(["kiem-tra.txt"])
        except (BotoCoreError, ClientError) as exc:
            raise CommandError(f"Khoá R2 chưa dùng được với bucket '{bucket}': {exc}") from None
        self.stdout.write("Ghi, đọc, xoá: được.")
        try:
            client.put_bucket_cors(Bucket=bucket, CORSConfiguration={"CORSRules": RULES})
            self.stdout.write("CORS: đã đặt cho " + ", ".join(ORIGINS))
        except ClientError as exc:
            raise CommandError(
                "Khoá này không có quyền sửa CORS (cần Admin Read & Write). Vào Cloudflare > R2 > bucket > Settings > "
                f"CORS Policy và dán nội dung file r2-cors.json ở thư mục gốc. ({exc})") from None
