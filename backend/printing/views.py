import json
import logging
import re
import unicodedata
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, password_validation
from django.contrib.auth import login as auth_login
from django.contrib.auth import logout as auth_logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie
from django.views.decorators.http import require_POST

from . import storage, telegram
from .cleanup import maybe_clean
from .models import Extra, Order, OrderFile, Paper, Shop

logger = logging.getLogger(__name__)

# Kiểu file do máy chủ quyết định theo đuôi, không tin trình duyệt.
FILE_TYPES = {
    "pdf": "application/pdf",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ppt": "application/vnd.ms-powerpoint",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "odt": "application/vnd.oasis.opendocument.text",
    "rtf": "application/rtf",
    "txt": "text/plain; charset=utf-8",
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif",
    "bmp": "image/bmp", "tif": "image/tiff", "tiff": "image/tiff", "heic": "image/heic",
    "ai": "application/postscript", "psd": "image/vnd.adobe.photoshop",
    "zip": "application/zip", "rar": "application/vnd.rar",
}
MAX_FILES = 30
MAX_WAITING = 100  # file đã tải lên mà chưa gửi đơn trong một ngày, mỗi khách


def _payload(request):
    try:
        data = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _error(message, status=400, field=None):
    return JsonResponse({"error": message, "field": field}, status=status)


def _need_login(request):
    if not request.user.is_authenticated:
        return _error("Bạn cần đăng nhập để tiếp tục.", 401)
    return None


# ── trang ──

@ensure_csrf_cookie
@never_cache
def home(request):
    shop, user = Shop.load(), request.user
    papers = Paper.objects.filter(is_active=True)
    extras = Extra.objects.filter(is_active=True)
    return render(request, "site/home.html", {
        "shop": shop,
        "papers": papers,
        "extras": extras,
        "boot": {
            "papers": [p.as_dict() for p in papers],
            "extras": [e.as_dict() for e in extras],
            "maxMb": shop.max_file_mb,
            "maxFiles": MAX_FILES,
            "types": list(FILE_TYPES),
            "accepting": shop.accepting,
            "transfer": shop.takes_transfer,
            "signedIn": user.is_authenticated,
        },
        "accept": ",".join("." + ext for ext in FILE_TYPES),
    })


@ensure_csrf_cookie
@never_cache
@login_required
def my_orders(request):
    shop = Shop.load()
    orders = list(request.user.orders.prefetch_related("files")[:60])
    for order in orders:
        order.qr = order.qr_url(shop) if order.can_pay else ""
    return render(request, "site/orders.html", {"shop": shop, "orders": orders, "new": request.GET.get("moi", "")})


@login_required
def open_file(request, pk):
    """Mở (hoặc ?tai=1 để tải) một file: chủ file hoặc nhân viên có quyền xem đơn."""
    item = get_object_or_404(OrderFile, pk=pk)
    user = request.user
    if item.owner_id != user.pk and not (user.is_staff and user.has_perm("printing.view_order")):
        raise Http404
    if item.deleted_at:
        raise Http404
    download = "tai" in request.GET
    if settings.LOCAL_UPLOADS:
        path = settings.MEDIA_ROOT / item.key
        if not path.is_file():
            raise Http404
        response = FileResponse(path.open("rb"), content_type=item.content_type)
        response["Content-Disposition"] = storage.disposition(item.name, download)
        return response
    return redirect(storage.view_url(item.key, item.name, item.content_type, download))


# ── tài khoản ──

def clean_phone(value):
    """Số di động Việt Nam ở dạng 0xxxxxxxxx, hoặc None."""
    digits = re.sub(r"\D", "", str(value or ""))
    if digits.startswith("84") and len(digits) == 11:
        digits = "0" + digits[2:]
    return digits if re.fullmatch(r"0[35789][0-9]{8}", digits) else None


def _signed_in(request, user):
    # token CSRF đổi sau khi đăng nhập: trả token mới để trang tải file tiếp mà không cần tải lại
    return JsonResponse({"name": user.first_name or user.username, "staff": user.is_staff, "csrf": get_token(request)})


@require_POST
def register(request):
    data = _payload(request)
    name = " ".join(str(data.get("name") or "").split())[:150]
    phone, password = clean_phone(data.get("phone")), str(data.get("password") or "")
    if not name:
        return _error("Bạn cho tiệm biết tên để gọi khi lấy đồ nhé.", field="name")
    if not phone:
        return _error("Số điện thoại chưa đúng. Số di động có 10 chữ số, bắt đầu bằng 0.", field="phone")
    try:
        password_validation.validate_password(password)
    except ValidationError:
        return _error("Mật khẩu cần ít nhất 6 ký tự.", field="password")
    taken = "Số này đã đăng ký rồi. Bạn chuyển sang Đăng nhập nhé."
    if User.objects.filter(username=phone).exists():
        return _error(taken, 409, "phone")
    try:
        with transaction.atomic():
            user = User.objects.create_user(phone, password=password, first_name=name)
    except IntegrityError:
        return _error(taken, 409, "phone")
    auth_login(request, user)
    return _signed_in(request, user)


@require_POST
def login(request):
    data = _payload(request)
    typed = str(data.get("phone") or "").strip()
    user = authenticate(request, username=clean_phone(typed) or typed, password=str(data.get("password") or ""))
    if user is None:
        return _error("Số điện thoại hoặc mật khẩu chưa đúng.", field="password")
    auth_login(request, user)
    return _signed_in(request, user)


@require_POST
def logout(request):
    auth_logout(request)
    return redirect("home")


# ── tải file ──

def _safe_name(name):
    name = unicodedata.normalize("NFC", str(name or "")).replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(c for c in name if c.isprintable()).strip()
    if len(name) > 200:
        stem, _, ext = name.rpartition(".")
        name = f"{stem[:190]}.{ext[:8]}"
    return name


@require_POST
def upload_create(request):
    """Xin link để trình duyệt PUT một file thẳng lên R2."""
    if denied := _need_login(request):
        return denied
    shop, data = Shop.load(), _payload(request)
    if not shop.accepting:
        return _error("Tiệm đang tạm ngưng nhận đơn mới.", 403)
    name = _safe_name(data.get("name"))
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in FILE_TYPES:
        return _error("Tiệm chưa nhận loại file này. Bạn lưu lại thành PDF rồi gửi nhé.")
    size = _number(data.get("size"), 1, 2**40)
    if size is None:
        return _error("File này trống, bạn kiểm tra lại nhé.")
    if size > shop.max_file_mb * 1024 * 1024:
        return _error(f"File lớn hơn {shop.max_file_mb} MB. Bạn nén lại hoặc chia nhỏ giúp tiệm nhé.")
    day_ago = timezone.now() - timedelta(days=1)
    if OrderFile.objects.filter(owner=request.user, order=None, created_at__gt=day_ago).count() >= MAX_WAITING:
        return _error("Bạn đang có quá nhiều file chưa gửi. Hãy thử lại vào ngày mai nhé.", 429)
    content_type = FILE_TYPES[ext]
    key = f"don/{timezone.localdate():%Y/%m}/{request.user.pk}/{uuid.uuid4().hex}.{ext}"
    try:
        url = storage.upload_url(key, size, content_type)
    except storage.StorageNotReady:
        logger.error("Các biến R2_* chưa được đặt, khách không tải file lên được")
        return _error("Kho chứa file đang bảo trì, bạn thử lại sau nhé.", 503)
    item = OrderFile.objects.create(owner=request.user, name=name, key=key, size=size, content_type=content_type)
    return JsonResponse({"id": item.pk, "url": url, "headers": {"Content-Type": content_type}}, status=201)


@csrf_exempt  # token ký sẵn thay cho CSRF, giống link của R2
def upload_local(request, token):
    """Đóng vai R2 khi chạy máy mình."""
    if not settings.LOCAL_UPLOADS or request.method != "PUT":
        raise Http404
    try:
        data = signing.loads(token, salt="upload", max_age=storage.UPLOAD_SECONDS)
    except signing.BadSignature:
        return HttpResponse(status=403)
    path = settings.MEDIA_ROOT / data["key"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as out:
        while chunk := request.read(1024 * 1024):
            out.write(chunk)
    return HttpResponse(status=200)


# ── đơn in ──

def _number(value, low, high):
    try:
        value = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if low <= value <= high else None


def _pickup(value):
    """Giờ hẹn lấy từ ô datetime-local (giờ Việt Nam). Trống = None; sai hoặc đã qua = ValueError."""
    if not value:
        return None
    moment = parse_datetime(str(value))
    if moment is None:
        raise ValueError
    if timezone.is_naive(moment):
        moment = timezone.make_aware(moment)
    if not timezone.now() - timedelta(minutes=10) < moment < timezone.now() + timedelta(days=60):
        raise ValueError
    return moment


@require_POST
def order_create(request):
    if denied := _need_login(request):
        return denied
    if not Shop.load().accepting:
        return _error("Tiệm đang tạm ngưng nhận đơn mới.", 403)
    data = _payload(request)
    lines = data.get("files")
    if not isinstance(lines, list) or not lines or not all(isinstance(line, dict) for line in lines):
        return _error("Đơn chưa có file nào.")
    if len(lines) > MAX_FILES:
        return _error(f"Mỗi đơn tối đa {MAX_FILES} file.")
    try:
        pickup_at = _pickup(data.get("pickupAt"))
    except (ValueError, OverflowError):
        return _error("Giờ hẹn lấy đã qua hoặc quá xa, bạn chọn lại nhé.", field="pickupAt")
    payment = data.get("payment") or Order.Payment.CASH
    if payment not in Order.Payment.values:
        return _error("Cách trả tiền chưa đúng, bạn tải lại trang nhé.")
    if payment == Order.Payment.TRANSFER and not Shop.load().takes_transfer:
        return _error("Tiệm chưa nhận chuyển khoản, bạn chọn trả tiền mặt khi lấy nhé.", field="payment")

    papers = {p.pk: p for p in Paper.objects.filter(is_active=True)}
    extras = {e.pk: e for e in Extra.objects.filter(is_active=True)}
    ids = [_number(line.get("id"), 1, 2**62) for line in lines]
    if len(set(ids)) != len(ids):
        return _error("Đơn có file bị trùng, bạn tải lại trang nhé.")

    with transaction.atomic():
        # khoá các dòng: bấm gửi hai lần không tạo ra hai đơn
        rows = OrderFile.objects.select_for_update().filter(pk__in=[i for i in ids if i], owner=request.user, order=None)
        found = {f.pk: f for f in rows}
        ready = []
        for line, pk in zip(lines, ids):
            item = found.get(pk)
            if item is None:
                return _error("Có file không còn trên hệ thống, bạn tải lại trang và gửi lại nhé.", 409)
            paper = papers.get(_number(line.get("paper"), 1, 2**62))
            sides = _number(line.get("sides"), 1, 2)
            if paper is None or sides is None or paper.price(sides) is None:
                return _error(f"Kiểu in của “{item.name}” hiện không nhận. Bạn chọn lại giấy hoặc số mặt nhé.")
            item.paper, item.sides = paper, sides
            item.pages, item.copies = _number(line.get("pages"), 1, 5000), _number(line.get("copies"), 1, 1000)
            if item.pages is None or item.copies is None:
                return _error(f"Số trang hoặc số bản của “{item.name}” chưa đúng.")
            item.note = str(line.get("note") or "").strip()[:300]
            wanted = line.get("extras") if isinstance(line.get("extras"), list) else []
            item.take_prices([extra for pk, extra in extras.items() if pk in wanted])
            item.reprice()
            ready.append(item)

        for item in ready:
            if storage.stored_size(item.key) != item.size:
                return _error(f"“{item.name}” chưa tải lên xong. Bạn bỏ file này ra và thêm lại nhé.", 409)

        order = Order.objects.create(customer=request.user, pickup_at=pickup_at, payment=payment,
                                     note=str(data.get("note") or "").strip()[:1000])
        for item in ready:
            item.order = order
            item.save()
        order.update_total()
    telegram.announce(order, ready, request.build_absolute_uri(reverse("admin:printing_order_desk")))
    return JsonResponse({"reference": order.reference, "total": order.total}, status=201)


@require_POST
def order_cancel(request, pk):
    if denied := _need_login(request):
        return denied
    changed = Order.objects.filter(pk=pk, customer=request.user, status=Order.Status.PENDING).update(
        status=Order.Status.CANCELLED, closed_at=timezone.now())
    if not changed:
        return _error("Đơn đã được duyệt nên không tự huỷ được. Bạn gọi tiệm giúp nhé.", 409)
    return JsonResponse({"ok": True})


PROOF_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp",
               "heic": "image/heic", "heif": "image/heif", "pdf": "application/pdf"}
PROOF_MAX_MB = 10


@require_POST
def order_proof(request, pk):
    """Khách gửi ảnh chụp màn hình đã chuyển khoản. Tiệm xem rồi tự đánh dấu đã nhận tiền."""
    if denied := _need_login(request):
        return denied
    order = get_object_or_404(Order, pk=pk, customer=request.user)
    if not order.can_pay:
        return _error("Đơn này không cần gửi ảnh chuyển khoản nữa.", 409)
    upload = request.FILES.get("file")
    if upload is None or not upload.size:
        return _error("Bạn chọn ảnh chụp màn hình chuyển khoản nhé.", field="file")
    ext = upload.name.rsplit(".", 1)[-1].lower() if "." in upload.name else ""
    if ext not in PROOF_TYPES:
        return _error("Bạn gửi ảnh (JPG, PNG) hoặc PDF nhé.", field="file")
    if upload.size > PROOF_MAX_MB * 1024 * 1024:
        return _error(f"Ảnh lớn hơn {PROOF_MAX_MB} MB, bạn chụp lại màn hình giúp tiệm nhé.", field="file")
    key = f"chung-tu/{timezone.localdate():%Y/%m}/{request.user.pk}/{uuid.uuid4().hex}.{ext}"
    try:
        storage.save(key, upload, PROOF_TYPES[ext])
    except storage.StorageNotReady:
        logger.error("Các biến R2_* chưa được đặt, khách không gửi được ảnh chuyển khoản")
        return _error("Kho chứa file đang bảo trì, bạn thử lại sau nhé.", 503)
    old = order.proof_key
    order.proof_key, order.proof_name, order.proof_at = key, _safe_name(upload.name), timezone.now()
    order.save(update_fields=("proof_key", "proof_name", "proof_at"))
    if old:
        try:
            storage.delete([old])
        except Exception:  # ảnh cũ còn sót trên R2 không làm hỏng việc gửi ảnh mới
            logger.exception("Không xoá được ảnh chuyển khoản cũ")
    telegram.announce_proof(order, request.build_absolute_uri(reverse("admin:printing_order_desk")))
    return JsonResponse({"ok": True})


@login_required
def open_proof(request, pk):
    """Mở ảnh chuyển khoản: khách của đơn hoặc nhân viên có quyền xem đơn."""
    order = get_object_or_404(Order, pk=pk)
    user = request.user
    if order.customer_id != user.pk and not (user.is_staff and user.has_perm("printing.view_order")):
        raise Http404
    if not order.proof_key:
        raise Http404
    ext = order.proof_key.rsplit(".", 1)[-1]
    content_type = PROOF_TYPES.get(ext, "application/octet-stream")
    if settings.LOCAL_UPLOADS:
        path = settings.MEDIA_ROOT / order.proof_key
        if not path.is_file():
            raise Http404
        response = FileResponse(path.open("rb"), content_type=content_type)
        response["Content-Disposition"] = storage.disposition(order.proof_name, False)
        return response
    return redirect(storage.view_url(order.proof_key, order.proof_name, content_type))


@never_cache
def live(request):
    """Render hỏi đường này: chỉ xem tiến trình còn chạy. Không hỏi database, kẻo Supabase chớp một cái là web bị khởi động lại."""
    return JsonResponse({"status": "ok"})


@never_cache
def health(request):
    """Ping 5 phút một lần vào đây: giữ server và Supabase cùng thức, báo 503 khi mất database."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        maybe_clean()
    except DatabaseError:
        logger.exception("Health check failed")
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok", "database": "ok"})
