"""Báo đơn mới qua bot Telegram. Token và chat id dán trong admin, mục Thông tin tiệm; để trống thì không gửi gì."""

import json
import logging
import threading
import time
from html import escape
from urllib.error import HTTPError
from urllib.request import Request, urlopen


from .models import Shop, vnd
from .templatetags.printing_tags import when

logger = logging.getLogger(__name__)
MAX_LINES = 10


class TelegramError(Exception):
    pass


def call(token, method, **data):
    """Gọi Bot API. Lỗi ném ra không bao giờ kèm token."""
    request = Request(f"https://api.telegram.org/bot{token}/{method}",
                      json.dumps(data).encode(), {"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=6) as response:
            return json.load(response)["result"]
    except HTTPError as exc:
        try:
            reason = json.load(exc)["description"]
        except (ValueError, KeyError, TypeError):
            reason = exc.reason
        raise TelegramError(f"{exc.code} {reason}") from None
    except (OSError, ValueError, KeyError) as exc:
        raise TelegramError(type(exc).__name__) from None


def chat_ids(text):
    return [part.strip() for part in text.split(",") if part.strip()]


def find_chats(token):
    """Những nơi vừa nhắn cho bot: {chat id: tên}."""
    chats = {}
    for update in call(token, "getUpdates"):
        chat = (update.get("message") or update.get("my_chat_member") or update.get("channel_post") or {}).get("chat")
        if chat:
            chats[str(chat["id"])] = chat.get("title") or chat.get("first_name") or "không tên"
    return chats


def send(token, chats, text, link=""):
    # Telegram từ chối nút trỏ về localhost
    extra = {"reply_markup": {"inline_keyboard": [[{"text": "Mở bàn in", "url": link}]]}} if link.startswith("https://") else {}
    for chat in chats:
        for attempt in range(3):
            try:
                call(token, "sendMessage", chat_id=chat, text=text, parse_mode="HTML", **extra)
                break
            except TelegramError as exc:
                logger.warning("Telegram, lần %s: %s", attempt + 1, exc)
                if str(exc).startswith("4") and not str(exc).startswith("429"):
                    break  # sai token hoặc chat id, thử lại cũng vậy
                time.sleep(2 * (attempt + 1))


def _cut(text, limit):
    return escape(text if len(text) <= limit else text[:limit - 1] + "…")


def _file_lines(files):
    """Gom các file in giống nhau thành một cụm. Tên ảnh toàn mã máy tự đặt nên chỉ đếm số ảnh."""
    groups = {}
    for item in files:
        key = (item.content_type.startswith("image/"), item.paper_name, item.sides, item.copies, item.extras_text, item.note)
        groups.setdefault(key, []).append(item)
    shown = 0
    for (picture, paper, sides, copies, extras, note), items in groups.items():
        kind = "ảnh" if picture else "file"
        each = f"{copies} bản" + (f" mỗi {kind}" if len(items) > 1 else "")
        yield ""
        yield f"{'🖼' if picture else '📄'} <b>{len(items)} {kind}</b>"
        if not picture:
            for item in items[:max(MAX_LINES - shown, 0)]:
                yield f"{_cut(item.name, 60)} ({item.pages} trang)"
            if shown + len(items) > MAX_LINES:
                yield "và các file khác, xem ở bàn in"
            shown += len(items)
        yield escape(", ".join(filter(None, (paper, f"{sides} mặt", each, extras.lower()))))
        if note:
            yield f"<i>Dặn: {_cut(note, 100)}</i>"


def order_text(order, files):
    customer = order.customer
    lines = [f"🖨 <b>ĐƠN MỚI {order.reference}</b>", "",
             f"💰 <b>{vnd(order.total)}</b>",
             f"👤 {_cut(customer.first_name or customer.username, 80)}",
             f"📞 {escape(customer.username)}"]
    if order.by_transfer:
        lines.append("💳 Trả bằng chuyển khoản, mã QR hiện cho khách sau khi duyệt")
    if order.pickup_at:
        lines.append(f"⏰ Hẹn lấy {when(order.pickup_at)}")
    lines += _file_lines(files)
    if order.note:
        lines += ["", f"💬 <b>Khách dặn:</b> {_cut(order.note, 500)}"]
    return "\n".join(lines)


def _post(text, link):
    """Gửi ở luồng riêng: Telegram chậm hay hỏng thì khách vẫn thao tác bình thường."""
    shop = Shop.load()
    chats = chat_ids(shop.telegram_chats)
    if shop.telegram_token and chats:
        threading.Thread(target=send, args=(shop.telegram_token, chats, text, link), daemon=True).start()


def announce(order, files, link):
    _post(order_text(order, files), link)


def announce_proof(order, link):
    customer = order.customer
    _post("\n".join([f"💸 <b>{order.reference}: khách gửi ảnh chuyển khoản</b>", "",
                     f"💰 {vnd(order.total)}, nội dung {escape(order.transfer_note)}",
                     f"👤 {_cut(customer.first_name or customer.username, 80)} · {escape(customer.username)}", "",
                     "Kiểm tra tài khoản rồi bấm Đã nhận tiền ở bàn in."]), link)
