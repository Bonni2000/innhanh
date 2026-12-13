import logging

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from . import storage
from .models import OrderFile

logger = logging.getLogger(__name__)


@receiver(post_delete, sender=OrderFile)
def drop_stored_file(sender, instance, **kwargs):
    """Xoá dòng trong database thì xoá luôn file trên R2."""
    if instance.deleted_at:
        return

    def drop():
        try:
            storage.delete([instance.key])
        except Exception:  # R2 lỗi không được làm hỏng thao tác của nhân viên
            logger.exception("Không xoá được %s", instance.key)

    transaction.on_commit(drop)
