"""Trang lỗi: /api/ trả JSON, còn lại trả trang đẹp (config/templates/error.html)."""

from django.http import JsonResponse
from django.shortcuts import render

PAGES = {
    400: ("Yêu cầu không đọc được", "Bạn quay lại và thử thêm lần nữa nhé."),
    403: ("Bạn không mở được trang này", "Hãy đăng nhập bằng tài khoản khác rồi thử lại."),
    404: ("Không tìm thấy trang", "Đường dẫn có thể đã cũ hoặc gõ nhầm."),
    500: ("Máy chủ đang gặp lỗi", "Lỗi đã được ghi lại. Bạn thử lại sau ít phút nhé."),
}


def _respond(request, status, detail=None):
    title, line = PAGES[status]
    if request.path.startswith("/api/"):
        return JsonResponse({"error": detail or f"{title}. {line}"}, status=status)
    return render(request, "error.html", {"status": status, "title": title, "line": detail or line}, status=status)


def bad_request(request, exception=None):
    return _respond(request, 400)


def permission_denied(request, exception=None):
    return _respond(request, 403)


def page_not_found(request, exception=None):
    return _respond(request, 404)


def server_error(request):
    return _respond(request, 500)


def csrf_failure(request, reason=""):
    return _respond(request, 403, "Trang đã mở quá lâu. Bạn tải lại trang rồi thử lại nhé.")
