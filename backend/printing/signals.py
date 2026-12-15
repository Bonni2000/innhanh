import logging

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from . import storage
from .models import Order, OrderFile

logger = logging.getLogger(__name__)


def _drop_later(key):
    def drop():
        try:
            storage.delete([key])
        except Exception:  # R2 lỗi không được làm hỏng thao tác của nhân viên
            logger.exception("Không xoá được %s", key)

    transaction.on_commit(drop)


@receiver(post_delete, sender=OrderFile)
def drop_stored_file(sender, instance, **kwargs):
    """Xoá dòng trong database thì xoá luôn file trên R2."""
    if not instance.deleted_at:
        _drop_later(instance.key)


@receiver(post_delete, sender=Order)
def drop_proof(sender, instance, **kwargs):
    if instance.proof_key:
        _drop_later(instance.proof_key)
