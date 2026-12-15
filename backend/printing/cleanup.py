"""Dọn file cũ trên R2. Render free không có cron, nên /health/ (được ping 5 phút một lần) gọi nhờ, tối đa mỗi 6 giờ."""

import logging
import threading
from datetime import timedelta

from django.db import connection
from django.db.models import Q
from django.utils import timezone

from . import storage
from .models import Order, OrderFile, Shop

logger = logging.getLogger(__name__)


def clean():
    """Xoá file của đơn đã kết thúc quá hạn, và file tải lên mà không gửi đơn sau một ngày."""
    now, shop = timezone.now(), Shop.load()
    orphans = OrderFile.objects.filter(order=None, created_at__lt=now - timedelta(days=1))
    count = 0
    for item in orphans[:500]:
        item.delete()  # file trên R2 xoá theo (signals.py)
        count += 1
    if shop.keep_days:
        old = OrderFile.objects.filter(deleted_at=None, order__closed_at__lt=now - timedelta(days=shop.keep_days),
                                       order__status__in=Order.CLOSED)
        keys = list(old.values_list("key", flat=True)[:500])
        if keys:
            storage.delete(keys)
            OrderFile.objects.filter(key__in=keys).update(deleted_at=now)
        count += len(keys)
        # ảnh chuyển khoản: xoá ảnh, giữ tên và giờ gửi để tra lại
        proofs = list(Order.objects.filter(closed_at__lt=now - timedelta(days=shop.keep_days), status__in=Order.CLOSED)
                      .exclude(proof_key="").values_list("proof_key", flat=True)[:500])
        if proofs:
            storage.delete(proofs)
            Order.objects.filter(proof_key__in=proofs).update(proof_key="")
        count += len(proofs)
    return count


def _run():
    try:
        logger.info("cleanup: %s file", clean())
    except Exception:
        logger.exception("cleanup failed")
    finally:
        connection.close()


def maybe_clean():
    now = timezone.now()
    due = Shop.objects.filter(pk=1).filter(Q(cleaned_at=None) | Q(cleaned_at__lt=now - timedelta(hours=6)))
    if due.update(cleaned_at=now):  # một tiến trình giành được lượt
        threading.Thread(target=_run, daemon=True).start()
