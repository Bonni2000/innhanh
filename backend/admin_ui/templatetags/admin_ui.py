r"""
   \==================================================================
   \==   @ Henvo                                                    ==
   \==   @ author: Mai Quoc Viet                                    ==
   \==   @ project: knowledge                                       ==
   \==   @ copyright: (c) 2026 Henvo. All rights reserved.          ==
   \==================================================================
"""

from django import template
from django.utils import timezone
from django.utils.html import format_html
from django.templatetags.static import static

from admin_ui.charts import WEEKDAY_SHORT, column_chart
from admin_ui.nav import build_nav
from admin_ui.text_format import group_digits

register = template.Library()

ICON_SPRITE = "admin_ui/img/admin-icons.svg"

@register.simple_tag(takes_context=True)
def admin_nav(context):
    """The sidebar sections for the signed-in staff member, or none."""
    request = context.get("request")
    if request is None or not getattr(request.user, "is_staff", False):
        return []
    return build_nav(request)


@register.simple_tag
def icon(name, extra=""):
    """
    One glyph from the admin's own icon sprite.

    A sprite rather than an icon font: every glyph is drawn in the same 24-unit
    grid with the same stroke, takes its colour from the text around it, and
    nothing is fetched from a third party.
    """
    classes = f"hv-i {extra}".strip()
    return format_html(
        '<svg class="{}" aria-hidden="true" focusable="false"><use href="{}#{}"></use></svg>',
        classes,
        static(ICON_SPRITE),
        name,
    )


@register.filter
def initials(user):
    """Two letters for the avatar circle: first and last name, else the username."""
    first = (getattr(user, "first_name", "") or "").strip()
    last = (getattr(user, "last_name", "") or "").strip()
    if first or last:
        letters = (last[:1] + first[:1]) if last and first else (first or last)[:2]
    else:
        letters = (getattr(user, "username", "") or "?")[:2]
    return letters.upper()


@register.filter
def digits(value):
    """450000 as 450.000, for numbers set in running text."""
    return group_digits(value)


# Màu trạng thái, giống nhau ở mọi trang.
STATUS_TONES = {"pending": "warn", "printing": "info", "ready": "good", "done": "quiet", "rejected": "bad", "cancelled": "quiet"}


@register.filter
def status_tone(status):
    return STATUS_TONES.get(status, "quiet")


@register.simple_tag
def today_label():
    today = timezone.localdate()
    names = ("Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy", "Chủ nhật")
    return f"{names[today.weekday()]}, {today.day}/{today.month}/{today.year}"


@register.simple_tag
def greeting():
    hour = timezone.localtime().hour
    return "Chào buổi sáng" if hour < 11 else "Chào buổi trưa" if hour < 13 else "Chào buổi chiều" if hour < 18 else "Chào buổi tối"


@register.simple_tag
def print_dashboard():
    """Số liệu trang tổng quan."""
    from datetime import timedelta

    from django.db.models import Count, Sum
    from django.db.models.functions import TruncDate

    from printing.models import Customer, Order, vnd

    Status = Order.Status
    today = timezone.localdate()
    start = today - timedelta(days=13)
    by_status = dict(Order.objects.order_by().values_list("status").annotate(n=Count("id")))
    days = dict(
        Order.objects.filter(status=Status.DONE, closed_at__date__gte=start).order_by()
        .annotate(day=TruncDate("closed_at")).values_list("day").annotate(money=Sum("total"))
    )
    points = []
    for offset in range(14):
        day = start + timedelta(days=offset)
        points.append((f"{day.day}/{day.month}", days.get(day, 0), f"{WEEKDAY_SHORT[day.weekday()]} {day.day}/{day.month}"))
    return {
        "pending": by_status.get(Status.PENDING, 0),
        "printing": by_status.get(Status.PRINTING, 0),
        "ready": by_status.get(Status.READY, 0),
        "new_today": Order.objects.filter(created_at__date=today).count(),
        "money_today": vnd(days.get(today, 0)),
        "money_total": vnd(sum(days.values())),
        "customers": Customer.objects.filter(is_staff=False).count(),
        "chart": column_chart(points, unit="đ", money=True, label_every=1),
        "queue": Order.objects.filter(status=Status.PENDING).select_related("customer").prefetch_related("files").order_by("created_at")[:6],
    }
