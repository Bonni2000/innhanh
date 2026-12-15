import re

from django import forms
from django.contrib import admin, messages
from django.contrib.admin.sites import NotRegistered
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils.html import format_html

from admin_ui.templatetags.admin_ui import status_tone

from . import banks, telegram
from .models import Customer, Extra, Order, OrderFile, Paper, Shop, vnd
from .templatetags.printing_tags import when

Status = Order.Status


def two_lines(primary, secondary=""):
    if not secondary:
        return format_html("<strong>{}</strong>", primary)
    return format_html('<strong>{}</strong><span class="hv-cell-sub">{}</span>', primary, secondary)


# ── bảng giá ──

@admin.register(Paper)
class PaperAdmin(admin.ModelAdmin):
    list_title = "Bảng giá in"
    add_label = "Thêm loại giấy"
    actions = None
    list_display = ("name", "price_single", "price_double", "is_active", "position")
    list_editable = ("price_single", "price_double", "is_active", "position")
    list_display_links = ("name",)
    fieldsets = (
        (None, {"fields": ("name", "description", ("is_active", "position"))}),
        ("Giá mỗi tờ (đồng)", {
            "description": "Giá tính cho một tờ giấy, in 2 mặt thì một tờ chứa 2 trang. Để trống nếu tiệm không nhận in kiểu đó.",
            "fields": (("price_single", "price_double"),),
        }),
    )

    def changelist_view(self, request, extra_context=None):
        note = "Gõ giá mới vào ô rồi bấm Lưu. Giá tính theo đồng, cho mỗi tờ giấy. Ô trống = không nhận in kiểu đó. Đơn đã gửi giữ giá cũ."
        return super().changelist_view(request, {**(extra_context or {}), "subtitle": note})


@admin.register(Extra)
class ExtraAdmin(admin.ModelAdmin):
    list_title = "Gia công thêm"
    add_label = "Thêm gia công"
    actions = None
    list_display = ("name", "price", "unit", "is_active", "position")
    list_editable = ("price", "unit", "is_active", "position")

    def changelist_view(self, request, extra_context=None):
        note = "Khách tick chọn khi gửi file. Giá 0 thì trang khách ghi là miễn phí."
        return super().changelist_view(request, {**(extra_context or {}), "subtitle": note})


class ShopForm(forms.ModelForm):
    def clean_telegram_token(self):
        text = self.cleaned_data["telegram_token"].strip()
        if not text:
            return ""
        found = re.search(r"\d{6,}:[\w-]{30,}", text)
        if not found:
            raise forms.ValidationError("Token chưa đúng. Token có dạng 123456789:AAE… do @BotFather gửi.")
        return found.group()

    def clean_telegram_chats(self):
        chats = telegram.chat_ids(self.cleaned_data["telegram_chats"])
        if not all(re.fullmatch(r"-?\d+|@\w+", chat) for chat in chats):
            raise forms.ValidationError("Chat id là một dãy số, ví dụ 123456789, nhóm thì có dấu trừ phía trước.")
        return ", ".join(chats)

    def clean_bank_account(self):
        account = re.sub(r"[\s.\-]", "", self.cleaned_data["bank_account"])  # hay được dán kèm dấu cách, dấu chấm
        if account and not re.fullmatch(r"[0-9]{6,19}", account):
            raise forms.ValidationError("Số tài khoản chỉ gồm chữ số, từ 6 đến 19 số.")
        return account

    def clean_bank_holder(self):
        return " ".join(self.cleaned_data["bank_holder"].split()).upper()

    def clean(self):
        data = super().clean()
        if "bank_account" in data and bool(data.get("bank_bin")) != bool(data["bank_account"]):
            self.add_error("bank_account" if data.get("bank_bin") else "bank_bin",
                           "Chọn ngân hàng và nhập số tài khoản cùng lúc, hoặc xoá cả hai để chỉ nhận tiền mặt.")
        return data


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    form = ShopForm
    readonly_fields = ("telegram_test", "bank_preview")
    fieldsets = (
        ("Trang chủ", {"fields": ("name", "headline", "intro", "notice", "accepting")}),
        ("Liên hệ", {"description": "Ô nào để trống thì trang khách không hiện.", "fields": ("address", "map_url", "hours", "phone", "zalo")}),
        ("Chuyển khoản", {
            "description": "Điền đủ ngân hàng và số tài khoản thì khách được chọn trả bằng chuyển khoản. Tiệm duyệt đơn xong, "
                           "khách thấy mã QR đúng số tiền, chuyển rồi gửi ảnh chụp màn hình. Bạn kiểm tra tài khoản rồi bấm "
                           "Đã nhận tiền ở bàn in. Hệ thống không tự đối chiếu tiền về.",
            "fields": ("bank_bin", "bank_account", "bank_holder", "bank_preview"),
        }),
        ("Telegram báo đơn", {
            "description": "Có đơn mới thì bot nhắn cho bạn. Mở bot bấm Start trước (hoặc thêm bot vào nhóm rồi nhắn /start), "
                           "dán token vào đây và lưu, web tự kết nối rồi gửi một tin thử.",
            "fields": ("telegram_token", "telegram_chats", "telegram_test"),
        }),
        ("File", {"fields": ("max_file_mb", "keep_days")}),
    )

    @admin.display(description="kiểm tra")
    def telegram_test(self, obj):
        # type="button": để phím Enter ở các ô khác vẫn chỉ là Lưu
        return format_html('<input type="hidden" name="_telegram" value="1" disabled><button type="button" class="button" '
                           'onclick="this.previousElementSibling.disabled=false;this.form.requestSubmit()">{}</button>', "Lưu và gửi tin thử")

    @admin.display(description="mã QR thử")
    def bank_preview(self, obj):
        if not obj.takes_transfer:
            return "Lưu ngân hàng và số tài khoản để xem mã QR."
        url = banks.qr_url(obj.bank_bin, obj.bank_account, 1000, "THU", obj.bank_holder)
        return format_html('<img src="{}" alt="Mã QR chuyển khoản thử" width="180" height="180" loading="lazy">'
                           '<span class="hv-cell-sub">Quét bằng app ngân hàng (chưa cần chuyển) để chắc tên người nhận hiện đúng.</span>', url)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        changed = {"telegram_token", "telegram_chats"} & set(form.changed_data)
        if obj.telegram_token and (changed or "_telegram" in request.POST or not obj.telegram_chats):
            self.connect_telegram(request, obj)
        elif "_telegram" in request.POST:
            messages.warning(request, "Bạn dán token của bot vào trước nhé.")

    def connect_telegram(self, request, shop):
        try:
            bot = telegram.call(shop.telegram_token, "getMe")["username"]
            if not shop.telegram_chats:
                chats = telegram.find_chats(shop.telegram_token)
                if not chats:
                    return messages.warning(request, f"Đã nhận bot @{bot}, còn một bước: mở t.me/{bot} bấm Start, rồi quay lại đây bấm Lưu và gửi tin thử.")
                if len(chats) > 1:  # không tự chọn, kẻo thông tin khách tới nhầm người
                    names = "; ".join(f"{title}: {pk}" for pk, title in chats.items())
                    return messages.warning(request, f"Có nhiều nơi đã nhắn cho bot. Bạn chép số của nơi cần nhận vào ô chat id rồi lưu lại. {names}")
                shop.telegram_chats = next(iter(chats))
                shop.save(update_fields=["telegram_chats"])
            for chat in telegram.chat_ids(shop.telegram_chats):
                telegram.call(shop.telegram_token, "sendMessage", chat_id=chat, text=f"{shop.name}: đã kết nối. Có đơn mới bot sẽ báo ở đây.")
        except telegram.TelegramError as exc:
            hint = "Token sai hoặc đã bị thu hồi." if str(exc).startswith(("401", "404")) else \
                "Bot chưa nhắn được tới chat id này: bạn mở bot bấm Start, hoặc xoá trống ô chat id để web tự tìm." if str(exc).startswith(("400", "403")) else \
                "Bạn bấm thử lại sau ít phút nhé."
            return messages.error(request, f"Đã lưu nhưng bot chưa chạy. {hint} (Telegram: {exc})")
        messages.success(request, f"Bot @{bot} đã chạy, tin thử vừa gửi vào Telegram của bạn.")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        return redirect("admin:printing_shop_change", Shop.load().pk)

    def response_post_save_change(self, request, obj):
        return redirect("admin:printing_shop_change", obj.pk)


# ── đơn in ──

class OrderFileInline(admin.TabularInline):
    model = OrderFile
    extra = 0
    can_delete = False
    fields = ("file", "paper", "sides", "pages", "copies", "more", "money")
    readonly_fields = ("file", "more", "money")

    def has_add_permission(self, request, obj=None):
        return False

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "paper":  # chỉ chọn, muốn thêm giấy thì vào Bảng giá
            field.widget.can_add_related = field.widget.can_change_related = field.widget.can_view_related = False
        return field

    @admin.display(description="file")
    def file(self, obj):
        if obj.deleted_at:
            return two_lines(obj.name, "File đã xoá khỏi kho")
        url = reverse("open-file", args=[obj.pk])
        return format_html('<a class="pn-file" href="{0}" target="_blank" rel="noopener">{1}</a>'
                           '<span class="hv-cell-sub">{2} · <a href="{0}?tai=1">Tải về</a></span>', url, obj.name, obj.size_display)

    @admin.display(description="gia công, dặn riêng")
    def more(self, obj):
        return two_lines(obj.extras_text or "Không", obj.note)

    @admin.display(description="thành tiền")
    def money(self, obj):
        return two_lines(vnd(obj.line_total), f"{obj.sheets * obj.copies} tờ × {vnd(obj.unit_price)}")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_title = "Tất cả đơn in"
    list_display = ("code", "who", "what", "state", "money", "pay", "sent")
    list_filter = ("status", "payment", "paid", "created_at")
    search_fields = ("reference", "customer__username", "customer__first_name", "files__name")
    search_help_text = "Tìm theo mã đơn, số điện thoại, tên khách hoặc tên file"
    list_per_page = 40
    inlines = (OrderFileInline,)
    readonly_fields = ("who", "note", "pickup_at", "money", "proof", "created_at", "printing_at", "ready_at", "closed_at")
    fieldsets = (
        (None, {"fields": (("who", "status"), ("note", "pickup_at"), "staff_message")}),
        ("Tiền", {"fields": (("money", "adjustment"), ("payment", "paid"), "proof")}),
        ("Mốc giờ", {"fields": (("created_at", "printing_at"), ("ready_at", "closed_at"))}),
    )
    actions = None

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "staff_message":
            field.widget.attrs["rows"] = 3
        return field

    def has_add_permission(self, request):
        return False

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("customer").prefetch_related("files")

    @admin.display(description="mã đơn", ordering="reference")
    def code(self, obj):
        return format_html('<span class="hv-ref">{}</span>', obj.reference)

    @admin.display(description="khách", ordering="customer__first_name")
    def who(self, obj):
        return two_lines(obj.customer.first_name or obj.customer.username, obj.customer.username)

    @admin.display(description="file")
    def what(self, obj):
        files = list(obj.files.all())
        more = f" và {len(files) - 1} file nữa" if len(files) > 1 else ""
        return two_lines(files[0].name + more, files[0].spec) if files else "Không có"

    @admin.display(description="trạng thái", ordering="status")
    def state(self, obj):
        return format_html('<span class="hv-chip hv-chip-{}">{}</span>', status_tone(obj.status), obj.get_status_display())

    @admin.display(description="tổng tiền", ordering="total")
    def money(self, obj):
        return format_html('<span class="hv-money">{}</span>', obj.total_display)

    @admin.display(description="trả tiền", ordering="payment")
    def pay(self, obj):
        if not obj.by_transfer:
            return "Tiền mặt"
        if obj.paid:
            return format_html('<span class="hv-chip hv-tone-good">Đã nhận CK</span>')
        if obj.proof_at:
            return format_html('<span class="hv-chip hv-tone-warn">Có ảnh CK, chờ kiểm</span>')
        return "Chuyển khoản"

    @admin.display(description="ảnh chuyển khoản")
    def proof(self, obj):
        if not obj.proof_at:
            return "Khách chưa gửi ảnh." if obj.by_transfer else "Không cần, khách trả tiền mặt."
        if not obj.proof_key:
            return two_lines(obj.proof_name, f"Gửi {when(obj.proof_at)}, ảnh đã tự xoá")
        return format_html('<a href="{}" target="_blank" rel="noopener">{}</a><span class="hv-cell-sub">Gửi {}. Nội dung CK đúng phải là {}</span>',
                           reverse("open-proof", args=[obj.pk]), obj.proof_name, when(obj.proof_at), obj.transfer_note)

    @admin.display(description="gửi lúc", ordering="created_at")
    def sent(self, obj):
        return when(obj.created_at)

    def save_formset(self, request, form, formset, change):
        if formset.model is not OrderFile:
            return super().save_formset(request, form, formset, change)
        for row in formset.forms:
            if not row.has_changed():
                continue
            item = row.save(commit=False)
            if {"paper", "sides"} & set(row.changed_data):
                if item.paper and item.paper.price(item.sides) is None:
                    messages.warning(request, f"Bảng giá chưa có giá cho “{item.name}” kiểu này nên đang tính 0đ. Thêm giá rồi lưu lại, "
                                              "hoặc bù vào ô cộng thêm.")
                item.take_prices()
            item.reprice()
            item.save()
        formset.new_objects, formset.changed_objects, formset.deleted_objects = [], [], []

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        form.instance.update_total()

    # ── bàn duyệt in ──

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path("ban-in/", view(self.desk), name="printing_order_desk"),
            path("ban-in/<int:pk>/", view(self.desk_move), name="printing_order_move"),
            path("ban-in/<int:pk>/da-nhan-tien/", view(self.desk_paid), name="printing_order_paid"),
            path("<int:pk>/phieu/", view(self.ticket), name="printing_order_ticket"),
            *super().get_urls(),
        ]

    def desk(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        waiting = self.get_queryset(request).filter(status__in=(Status.PENDING, Status.PRINTING, Status.READY)).order_by("created_at")
        columns = [
            {"status": status, "title": status.label, "empty": empty, "orders": [o for o in waiting if o.status == status]}
            for status, empty in (
                (Status.PENDING, "Không có đơn nào chờ duyệt."),
                (Status.PRINTING, "Chưa có đơn nào đang in."),
                (Status.READY, "Không có đồ nào chờ khách lấy."),
            )
        ]
        return render(request, "admin/printing/desk.html", {
            **self.admin_site.each_context(request), "title": "Bàn in", "columns": columns,
            "can_move": self.has_change_permission(request),
        })

    MOVES = {
        Status.PENDING: (Status.PRINTING, Status.REJECTED),
        Status.PRINTING: (Status.READY, Status.PENDING),
        Status.READY: (Status.DONE, Status.PRINTING),
    }

    def desk_move(self, request, pk):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not self.has_change_permission(request):
            raise PermissionDenied
        target, message = request.POST.get("status"), request.POST.get("message", "").strip()[:500]
        with transaction.atomic():
            order = get_object_or_404(Order.objects.select_for_update(), pk=pk)
            # khách có thể vừa huỷ, hoặc người khác vừa bấm
            if order.status != request.POST.get("from") or target not in self.MOVES.get(order.status, ()):
                messages.warning(request, f"{order.reference} vừa đổi sang “{order.get_status_display()}”, bàn in đã cập nhật lại.")
            elif target == Status.REJECTED and not message:
                messages.error(request, "Ghi lý do từ chối để khách biết phải làm gì.")
            else:
                order.status = target
                if message:
                    order.staff_message = message
                order.save()
                self.log_change(request, order, f"Chuyển sang {order.get_status_display()}")
                messages.success(request, f"{order.reference}: {order.get_status_display().lower()}.")
        return redirect("admin:printing_order_desk")

    def desk_paid(self, request, pk):
        """Nhân viên đã thấy tiền vào tài khoản: đánh dấu đã nhận chuyển khoản."""
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not self.has_change_permission(request):
            raise PermissionDenied
        with transaction.atomic():
            order = get_object_or_404(Order.objects.select_for_update(), pk=pk)
            if order.paid or not order.by_transfer:
                messages.warning(request, f"{order.reference} không chờ chuyển khoản nữa, bàn in đã cập nhật lại.")
            else:
                order.paid = True
                order.save(update_fields=("paid",))
                self.log_change(request, order, "Đã nhận chuyển khoản")
                messages.success(request, f"{order.reference}: đã nhận {order.total_display} chuyển khoản.")
        return redirect("admin:printing_order_desk")

    def ticket(self, request, pk):
        if not self.has_view_permission(request):
            raise PermissionDenied
        return render(request, "admin/printing/ticket.html", {"o": get_object_or_404(self.get_queryset(request), pk=pk), "shop": Shop.load()})


# ── người dùng ──

@admin.register(Customer)
class CustomerAdmin(UserAdmin):
    """Khách tự đăng ký; ở đây chỉ để tra cứu, đổi mật khẩu giúp khách quên, hoặc khoá tài khoản."""

    list_title = "Khách hàng"
    list_display = ("who", "order_count", "is_active", "date_joined")
    list_filter = ("is_active",)
    search_fields = ("username", "first_name")
    search_help_text = "Tìm theo tên hoặc số điện thoại"
    ordering = ("-date_joined",)
    filter_horizontal = ()
    actions = None
    fieldsets = ((None, {"fields": ("first_name", "username", "password", "is_active")}),)

    def has_add_permission(self, request):
        return False

    def get_queryset(self, request):
        from django.db.models import Count

        return super().get_queryset(request).filter(is_staff=False).annotate(order_total=Count("orders"))

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if field and db_field.name in ("first_name", "username"):
            field.label = {"first_name": "Tên khách", "username": "Số điện thoại"}[db_field.name]
            field.help_text = "" if db_field.name == "first_name" else "Dùng để đăng nhập."
        return field

    @admin.display(description="khách", ordering="first_name")
    def who(self, obj):
        return two_lines(obj.first_name or obj.username, obj.username)

    @admin.display(description="số đơn", ordering="order_total")
    def order_count(self, obj):
        return obj.order_total


try:
    admin.site.unregister(User)
except NotRegistered:
    pass


@admin.register(User)
class StaffAdmin(UserAdmin):
    list_title = "Nhân viên"
    add_label = "Thêm nhân viên"
    list_display = ("username", "first_name", "is_superuser", "is_active", "last_login")
    list_filter = ("is_active", "groups")
    actions = None
    fieldsets = (
        (None, {"fields": ("username", "first_name", "password")}),
        ("Quyền", {"description": "Chọn vai trò “Nhân viên in” cho người chỉ duyệt và in đơn. Superuser làm được mọi thứ, kể cả sửa giá.",
                   "fields": ("is_active", "groups", "is_superuser")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("username", "password1", "password2")}),)

    def get_queryset(self, request):
        return super().get_queryset(request).filter(is_staff=True)

    def save_model(self, request, obj, form, change):
        obj.is_staff = True
        super().save_model(request, obj, form, change)
