r"""
   \==================================================================
   \==   @ Henvo                                                    ==
   \==   @ author: Mai Quoc Viet                                    ==
   \==   @ project: knowledge                                       ==
   \==   @ copyright: (c) 2026 Henvo. All rights reserved.          ==
   \==================================================================
"""

from django.contrib import admin
from django.urls import NoReverseMatch, reverse

# Các trang không phải bảng dữ liệu.
DESKS = {
    "dashboard": {"label": "Tổng quan", "icon": "home", "url": "admin:index", "perm": None},
    "print": {"label": "Bàn in", "icon": "clipboard", "url": "admin:printing_order_desk", "perm": "printing.view_order",
              "badge": "orders_pending"},
}

# Menu bên trái, xếp theo việc cần làm.
SECTIONS = (
    (None, ("desk:dashboard", "desk:print")),
    ("Đơn và khách", ("printing.order", "printing.customer")),
    ("Giá và tiệm", ("printing.paper", "printing.extra", "printing.shop")),
    ("Nhân viên", ("auth.user", "auth.group")),
)

# Icon trong static/admin_ui/img/admin-icons.svg.
MODEL_ICONS = {
    "printing.order": "list",
    "printing.customer": "users",
    "printing.paper": "tag",
    "printing.extra": "layers",
    "printing.shop": "store",
    "auth.user": "shield-user",
    "auth.group": "shield-check",
}

MODEL_LABELS = {
    "printing.order": "Tất cả đơn in",
    "printing.customer": "Khách hàng",
    "printing.paper": "Bảng giá in",
    "printing.extra": "Gia công thêm",
    "printing.shop": "Thông tin tiệm",
    "auth.user": "Tài khoản nhân viên",
    "auth.group": "Vai trò",
}

MODEL_BADGES = {}


def badge_counts(keys) -> dict:
    """Số việc đang chờ trên menu. Database lỗi thì menu mất số, không mất trang."""
    from django.db import DatabaseError

    from printing.models import Order

    try:
        return {"orders_pending": Order.objects.filter(status=Order.Status.PENDING).count()} if "orders_pending" in keys else {}
    except DatabaseError:
        return {}


def _model_entries(request) -> dict:
    """What this user may open, from the admin itself, keyed by 'app.model'."""
    entries = {}
    for app in admin.site.get_app_list(request):
        for model in app["models"]:
            url = model.get("admin_url")
            if url:
                entries[f"{app['app_label']}.{model['object_name'].lower()}"] = {"name": str(model["name"]), "url": url}
    return entries


def _desk_entry(key, user):
    """A desk the user may open, or None."""
    desk = DESKS[key]
    if desk["perm"] and not user.has_perm(desk["perm"]):
        return None
    if desk.get("superuser") and not user.is_superuser:
        return None
    try:
        url = reverse(desk["url"])
    except NoReverseMatch:
        return None
    return {"name": desk["label"], "url": url, "icon": desk["icon"], "badge_key": desk.get("badge")}


def build_nav(request) -> list:
    """Sections with the items this user may open; empty sections are dropped."""
    user = request.user
    entries = _model_entries(request)
    sections = []
    for section_label, keys in SECTIONS:
        items = []
        for key in keys:
            if key.startswith("desk:"):
                item = _desk_entry(key[5:], user)
            elif key in entries:
                item = {
                    "name": MODEL_LABELS.get(key, entries[key]["name"]),
                    "url": entries[key]["url"],
                    "icon": MODEL_ICONS.get(key, "dot"),
                    "badge_key": MODEL_BADGES.get(key),
                }
            else:
                item = None
            if item:
                items.append(item)
        if items:
            sections.append({"title": section_label, "items": items})

    # Models registered but missing from SECTIONS still get a menu entry, so
    # nothing silently disappears; add them to SECTIONS to place them properly.
    listed = {key for _, keys in SECTIONS for key in keys}
    leftovers = [
        {"name": entry["name"], "url": entry["url"], "icon": MODEL_ICONS.get(key, "dot"), "badge_key": None}
        for key, entry in entries.items()
        if key not in listed
    ]
    if leftovers:
        sections.append({"title": "Khác", "items": leftovers})

    _mark_active(sections, request.path)
    wanted = {i["badge_key"] for s in sections for i in s["items"] if i["badge_key"]}
    counts = badge_counts(wanted) if wanted else {}
    for section in sections:
        for item in section["items"]:
            item["badge"] = counts.get(item["badge_key"]) or 0
    return sections


def _mark_active(sections, path):
    """Light the item whose URL is the LONGEST prefix of this page (dashboard only on itself)."""
    best = None
    for section in sections:
        for item in section["items"]:
            item["active"] = False
            url = item["url"]
            matches = path == url if url.rstrip("/").endswith("/admin") else path.startswith(url)
            if matches and (best is None or len(url) > len(best["url"])):
                best = item
    if best:
        best["active"] = True
