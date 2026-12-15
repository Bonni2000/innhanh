"""Nơi chứa file: Cloudflare R2. Trình duyệt PUT thẳng lên bằng link ký sẵn, file không đi qua Django.

Chạy máy mình mà chưa có khoá R2 thì link đó trỏ về Django và file nằm trong backend/media.
"""

from functools import lru_cache
from urllib.parse import quote

from django.conf import settings
from django.core import signing
from django.urls import reverse

UPLOAD_SECONDS = 6 * 60 * 60  # file lớn, mạng chậm
VIEW_SECONDS = 60 * 60


class StorageNotReady(Exception):
    pass


@lru_cache(maxsize=1)
def client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=f"https://{settings.R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
        aws_access_key_id=settings.R2_ACCESS_KEY_ID,
        aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
        region_name="auto",
        # boto3 mới tự thêm checksum vào link ký sẵn, trình duyệt không gửi kèm được
        config=Config(signature_version="s3v4", request_checksum_calculation="when_required",
                      response_checksum_validation="when_required", connect_timeout=5, read_timeout=15),
    )


def _check():
    if not settings.R2_READY and not settings.LOCAL_UPLOADS:
        raise StorageNotReady("R2 chưa được cấu hình")


def upload_url(key, size, content_type):
    _check()
    if settings.LOCAL_UPLOADS:
        return reverse("upload-local", args=[signing.dumps({"key": key, "size": size}, salt="upload")])
    return client().generate_presigned_url(
        "put_object",
        Params={"Bucket": settings.R2_BUCKET, "Key": key, "ContentType": content_type, "ContentLength": size},
        ExpiresIn=UPLOAD_SECONDS,
    )


def save(key, upload, content_type):
    """Cất một file nhỏ mà Django đã nhận (ảnh chuyển khoản)."""
    _check()
    if settings.LOCAL_UPLOADS:
        path = settings.MEDIA_ROOT / key
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as out:
            for chunk in upload.chunks():
                out.write(chunk)
        return
    upload.seek(0)
    client().upload_fileobj(upload, settings.R2_BUCKET, key, ExtraArgs={"ContentType": content_type})


def stored_size(key):
    """Dung lượng thật của file đã lên, hoặc None khi chưa có."""
    _check()
    if settings.LOCAL_UPLOADS:
        path = settings.MEDIA_ROOT / key
        return path.stat().st_size if path.is_file() else None
    from botocore.exceptions import ClientError

    try:
        return client().head_object(Bucket=settings.R2_BUCKET, Key=key)["ContentLength"]
    except ClientError as exc:
        if exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
            return None
        raise


def disposition(name, download):
    return f"{'attachment' if download else 'inline'}; filename*=UTF-8''{quote(name)}"


def view_url(key, name, content_type, download=False):
    """Link tạm để mở hoặc tải file từ R2."""
    _check()
    return client().generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.R2_BUCKET, "Key": key, "ResponseContentType": content_type,
                "ResponseContentDisposition": disposition(name, download)},
        ExpiresIn=VIEW_SECONDS,
    )


def delete(keys):
    keys = list(keys)
    _check()
    if settings.LOCAL_UPLOADS:
        for key in keys:
            (settings.MEDIA_ROOT / key).unlink(missing_ok=True)
        return
    for key in keys:  # từng file một: DeleteObjects đòi checksum mà R2 hay từ chối
        client().delete_object(Bucket=settings.R2_BUCKET, Key=key)
