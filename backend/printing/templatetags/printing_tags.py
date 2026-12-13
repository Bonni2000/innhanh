from django import template
from django.utils import timezone

from printing.models import vnd as format_vnd

register = template.Library()


@register.filter
def vnd(value):
    """12500 -> 12.500đ; ô giá để trống -> rỗng."""
    return "" if value is None else format_vnd(value)


@register.filter
def when(moment):
    """Giờ kiểu nói chuyện: "14:30 hôm nay", "8:05 thứ hai, 14/12"."""
    if not moment:
        return ""
    local = timezone.localtime(moment)
    days = (local.date() - timezone.localdate()).days
    names = ("thứ hai", "thứ ba", "thứ tư", "thứ năm", "thứ sáu", "thứ bảy", "chủ nhật")
    day = {0: "hôm nay", 1: "ngày mai", -1: "hôm qua"}.get(days) or f"{names[local.weekday()]}, {local.day}/{local.month}"
    return f"{local.hour}:{local:%M} {day}"


@register.filter
def pipes(text):
    return text.split("|")
