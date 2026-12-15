import secrets

from django.conf import settings
from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from . import banks

# không có 0/O, 1/I: đọc mã đơn qua điện thoại không bị nhầm
REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def vnd(value):
    return f"{int(value or 0):,}".replace(",", ".") + "đ"


class Paper(models.Model):
    """Một dòng của bảng giá. Giá tính theo TỜ giấy; để trống = không nhận in kiểu đó."""

    name = models.CharField("loại giấy", max_length=60, help_text="Ví dụ: A4 thường, A4 dày, A3.")
    description = models.CharField("mô tả ngắn", max_length=120, blank=True, help_text="Ví dụ: 70gsm, hợp in tài liệu.")
    price_single = models.PositiveIntegerField("giá in 1 mặt", null=True, blank=True)
    price_double = models.PositiveIntegerField("giá in 2 mặt", null=True, blank=True)
    is_active = models.BooleanField("đang nhận in", default=True)
    position = models.PositiveSmallIntegerField("thứ tự", default=0)

    class Meta:
        verbose_name = "loại giấy"
        verbose_name_plural = "bảng giá in"
        ordering = ("position", "id")

    def __str__(self):
        return self.name

    def price(self, sides):
        return self.price_double if int(sides) == 2 else self.price_single

    def as_dict(self):
        return {"id": self.pk, "name": self.name, "description": self.description,
                "prices": {"1": self.price_single, "2": self.price_double}}


class Extra(models.Model):
    """Gia công thêm, hiện tiệm chỉ có đóng ghim."""

    class Unit(models.TextChoices):
        COPY = "copy", "mỗi bản"
        SHEET = "sheet", "mỗi tờ"
        FILE = "file", "mỗi file"

    name = models.CharField("tên", max_length=60)
    price = models.PositiveIntegerField("giá (đ)", default=0)
    unit = models.CharField("tính theo", max_length=8, choices=Unit, default=Unit.COPY)
    is_active = models.BooleanField("đang nhận", default=True)
    position = models.PositiveSmallIntegerField("thứ tự", default=0)

    class Meta:
        verbose_name = "gia công"
        verbose_name_plural = "gia công thêm"
        ordering = ("position", "id")

    def __str__(self):
        return self.name

    def as_dict(self):
        return {"id": self.pk, "name": self.name, "price": self.price, "unit": self.unit,
                "unitLabel": self.get_unit_display()}


class Shop(models.Model):
    """Thông tin tiệm, chỉ có một dòng (pk=1). Ô nào trống thì trang khách không hiện."""

    name = models.CharField("tên tiệm", max_length=60, default="In Nhanh")
    headline = models.CharField("tiêu đề trang chủ", max_length=90, default="Gửi file ở nhà, ghé lấy bản in")
    intro = models.TextField("lời giới thiệu", max_length=300, blank=True,
                             default="Thả file PDF, Word hay ảnh vào đây. Tiệm xem, in xong sẽ báo để bạn ghé lấy.")
    notice = models.CharField("thông báo đầu trang", max_length=160, blank=True,
                              help_text="Ví dụ: Tiệm nghỉ lễ 30/4 đến 2/5.")
    accepting = models.BooleanField("đang nhận đơn", default=True, help_text="Bỏ chọn để tạm ngưng nhận đơn mới.")
    phone = models.CharField("điện thoại", max_length=20, blank=True)
    zalo = models.URLField("link Zalo", blank=True, help_text="Dạng https://zalo.me/ kèm số điện thoại.")
    address = models.CharField("địa chỉ", max_length=200, blank=True)
    map_url = models.URLField("link Google Maps", blank=True, max_length=500)
    hours = models.CharField("giờ mở cửa", max_length=120, blank=True, help_text="Ví dụ: 7:30 đến 21:00 mỗi ngày.")
    max_file_mb = models.PositiveIntegerField("dung lượng tối đa mỗi file (MB)", default=200,
                                              validators=[MinValueValidator(1), MaxValueValidator(2000)])
    keep_days = models.PositiveIntegerField("tự xoá file sau (ngày)", default=30, validators=[MaxValueValidator(3650)],
                                            help_text="Tính từ lúc đơn kết thúc (đã lấy, từ chối, huỷ). 0 = không tự xoá.")
    telegram_token = models.CharField("token của bot", max_length=100, blank=True,
                                      help_text="Nhắn @BotFather lệnh /newbot để lấy. Xoá trống là tắt báo đơn.")
    telegram_chats = models.CharField("chat id nhận tin", max_length=200, blank=True,
                                      help_text="Để trống, web tự tìm sau khi bạn bấm Start ở bot. Nhiều nơi nhận thì cách nhau dấu phẩy.")
    bank_bin = models.CharField("ngân hàng", max_length=6, blank=True, choices=banks.CHOICES,
                                help_text="Chọn ngân hàng hoặc ví nhận tiền. Để trống thì khách chỉ trả tiền mặt.")
    bank_account = models.CharField("số tài khoản", max_length=30, blank=True,
                                    help_text="Ví MoMo, Viettel Money thì nhập số điện thoại của ví.")
    bank_holder = models.CharField("tên chủ tài khoản", max_length=60, blank=True,
                                   help_text="Viết hoa không dấu như trên thẻ, ví dụ NGUYEN VAN A. Khách đọc để kiểm tra trước khi chuyển.")
    cleaned_at = models.DateTimeField(null=True, editable=False)

    class Meta:
        verbose_name = "thông tin tiệm"
        verbose_name_plural = "thông tin tiệm"

    def __str__(self):
        return self.name

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]

    @property
    def takes_transfer(self):
        return bool(self.bank_bin and self.bank_account)

    @property
    def bank_name(self):
        return banks.NAMES.get(self.bank_bin, "")


class Customer(User):
    class Meta:
        proxy = True
        verbose_name = "khách hàng"
        verbose_name_plural = "khách hàng"

    def __str__(self):
        return f"{self.first_name or self.username} · {self.username}"


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Chờ duyệt"
        PRINTING = "printing", "Đang in"
        READY = "ready", "Chờ lấy"
        DONE = "done", "Đã lấy"
        REJECTED = "rejected", "Từ chối"
        CANCELLED = "cancelled", "Khách huỷ"

    CLOSED = (Status.DONE, Status.REJECTED, Status.CANCELLED)

    class Payment(models.TextChoices):
        CASH = "cash", "Tiền mặt"
        TRANSFER = "transfer", "Chuyển khoản"

    reference = models.CharField("mã đơn", max_length=12, unique=True, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="orders", verbose_name="khách")
    status = models.CharField("trạng thái", max_length=10, choices=Status, default=Status.PENDING, db_index=True)
    note = models.TextField("khách dặn", max_length=1000, blank=True)
    pickup_at = models.DateTimeField("khách hẹn lấy", null=True, blank=True)
    staff_message = models.TextField("lời nhắn cho khách", max_length=500, blank=True,
                                     help_text="Khách thấy trong trang Đơn của tôi. Khi từ chối, ghi lý do ở đây.")
    adjustment = models.IntegerField("cộng thêm / giảm bớt (đ)", default=0, help_text="Số âm để giảm, ví dụ -5000.")
    total = models.PositiveIntegerField("tổng tiền", default=0, editable=False)
    payment = models.CharField("cách trả", max_length=10, choices=Payment, default=Payment.CASH)
    # tiệm tự xem ảnh và đối chiếu tài khoản rồi đánh dấu, không có gì tự động
    paid = models.BooleanField("đã nhận chuyển khoản", default=False,
                               help_text="Đánh dấu sau khi đã thấy tiền vào tài khoản của tiệm.")
    paid_at = models.DateTimeField("nhận tiền lúc", null=True, editable=False)
    proof_key = models.CharField(max_length=300, blank=True, editable=False)
    proof_name = models.CharField("ảnh chuyển khoản", max_length=255, blank=True, editable=False)
    proof_at = models.DateTimeField("gửi ảnh lúc", null=True, editable=False)
    created_at = models.DateTimeField("gửi lúc", auto_now_add=True, db_index=True)
    printing_at = models.DateTimeField("duyệt lúc", null=True, editable=False)
    ready_at = models.DateTimeField("in xong lúc", null=True, editable=False)
    closed_at = models.DateTimeField("kết thúc lúc", null=True, editable=False)

    class Meta:
        verbose_name = "đơn in"
        verbose_name_plural = "đơn in"
        ordering = ("-created_at",)

    def __str__(self):
        return self.reference

    def save(self, *args, **kwargs):
        if not self.reference:
            while True:
                self.reference = "IN-" + "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(5))
                if not Order.objects.filter(reference=self.reference).exists():
                    break
        self.stamp()
        self.paid_at = (self.paid_at or timezone.now()) if self.paid else None
        if "paid" in (kwargs.get("update_fields") or ()):
            kwargs["update_fields"] = {*kwargs["update_fields"], "paid_at"}
        super().save(*args, **kwargs)

    def stamp(self):
        """Ghi lại mốc giờ theo trạng thái; lùi trạng thái thì xoá mốc phía sau."""
        now, status = timezone.now(), self.status
        if status == self.Status.PENDING:
            self.printing_at = self.ready_at = self.closed_at = None
        elif status == self.Status.PRINTING:
            self.printing_at = self.printing_at or now
            self.ready_at = self.closed_at = None
        elif status == self.Status.READY:
            self.printing_at = self.printing_at or now
            self.ready_at = self.ready_at or now
            self.closed_at = None
        else:
            self.closed_at = self.closed_at or now

    def update_total(self):
        self.total = max(0, sum(f.line_total for f in OrderFile.objects.filter(order=self)) + self.adjustment)
        self.save(update_fields=("total",))

    @property
    def total_display(self):
        return vnd(self.total)

    @property
    def is_closed(self):
        return self.status in self.CLOSED

    @property
    def by_transfer(self):
        return self.payment == self.Payment.TRANSFER

    @property
    def transfer_note(self):
        """Nội dung chuyển khoản: mã đơn bỏ dấu gạch, vì ngân hàng hay xoá hoặc đổi dấu này."""
        return self.reference.replace("-", "")

    @property
    def can_pay(self):
        """Mã QR và nút gửi ảnh hiện từ lúc tiệm duyệt (đã chốt giá) tới lúc khách lấy đồ."""
        return self.by_transfer and not self.paid and self.status in (self.Status.PRINTING, self.Status.READY)

    def qr_url(self, shop):
        return banks.qr_url(shop.bank_bin, shop.bank_account, self.total, self.transfer_note, shop.bank_holder)


class OrderFile(models.Model):
    class Sides(models.IntegerChoices):
        ONE = 1, "1 mặt"
        TWO = 2, "2 mặt"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="print_files",
                              verbose_name="người gửi", editable=False)
    # trống = đã tải lên nhưng chưa bấm gửi đơn
    order = models.ForeignKey(Order, models.CASCADE, null=True, related_name="files", verbose_name="đơn")
    name = models.CharField("tên file", max_length=255, editable=False)
    key = models.CharField(max_length=300, unique=True, editable=False)
    size = models.PositiveBigIntegerField("dung lượng", editable=False)
    content_type = models.CharField(max_length=120, editable=False)
    paper = models.ForeignKey(Paper, models.SET_NULL, null=True, verbose_name="giấy")
    paper_name = models.CharField(max_length=60, blank=True, editable=False)
    sides = models.PositiveSmallIntegerField("mặt in", choices=Sides, default=Sides.ONE)
    pages = models.PositiveIntegerField("số trang", default=1, validators=[MinValueValidator(1), MaxValueValidator(5000)])
    copies = models.PositiveIntegerField("số bản", default=1, validators=[MinValueValidator(1), MaxValueValidator(1000)])
    note = models.CharField("dặn riêng", max_length=300, blank=True)
    # chép lại giá lúc đặt: sửa bảng giá không làm đổi đơn cũ
    unit_price = models.PositiveIntegerField("giá mỗi tờ", default=0, editable=False)
    extras = models.JSONField("gia công", default=list, editable=False)
    line_total = models.PositiveIntegerField("thành tiền", default=0, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    deleted_at = models.DateTimeField("đã xoá file lúc", null=True, editable=False)

    class Meta:
        verbose_name = "file in"
        verbose_name_plural = "file in"
        ordering = ("id",)

    def __str__(self):
        return self.name

    @property
    def sheets(self):
        """Số tờ giấy của một bản: in 2 mặt thì trang lẻ cuối vẫn tốn một tờ."""
        return -(-self.pages // 2) if self.sides == 2 else self.pages

    def take_prices(self, extras=None):
        """Lấy giá hiện hành trong bảng giá. `extras` trống = giữ các gia công đang có."""
        if self.paper:
            self.paper_name = self.paper.name
            self.unit_price = self.paper.price(self.sides) or 0
        if extras is not None:
            self.extras = [{"id": e.pk, "name": e.name, "price": e.price, "unit": e.unit} for e in extras]

    def reprice(self):
        """Tính lại thành tiền từ giá đã chép. Công thức song sinh: static/site/js/price.js."""
        times = {"copy": self.copies, "sheet": self.sheets * self.copies, "file": 1}
        for extra in self.extras:
            extra["amount"] = extra["price"] * times[extra["unit"]]
        self.line_total = self.sheets * self.copies * self.unit_price + sum(e["amount"] for e in self.extras)

    @property
    def extension(self):
        return self.name.rsplit(".", 1)[-1].lower() if "." in self.name else "?"

    @property
    def size_display(self):
        size = self.size / 1024
        return f"{max(size, 1):.0f} KB" if size < 1024 else f"{size / 1024:.1f} MB".replace(".", ",")

    @property
    def spec(self):
        return f"{self.paper_name or 'Chưa chọn giấy'} · {self.get_sides_display()} · {self.pages} trang × {self.copies} bản"

    @property
    def extras_text(self):
        return ", ".join(e["name"] for e in self.extras)

    @property
    def total_display(self):
        return vnd(self.line_total)
