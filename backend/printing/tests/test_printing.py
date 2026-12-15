import io
import json
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import OperationalError
from django.test import TestCase, override_settings
from django.utils import timezone

from printing import telegram
from printing.cleanup import clean
from printing.models import Extra, Order, OrderFile, Paper, Shop
from printing.views import clean_phone

TOKEN = "123456789:" + "A" * 35
MEDIA = Path(tempfile.mkdtemp())


@override_settings(MEDIA_ROOT=MEDIA)
class Flow(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.a4 = Paper.objects.get(name="A4 thường")  # 500 / 800
        self.one_side = Paper.objects.create(name="Bìa cứng", price_single=2000)  # không in 2 mặt
        self.staple = Extra.objects.get()  # bảng mẫu chỉ có đóng ghim, miễn phí
        Extra.objects.update(price=1000)
        self.join("0901234567")

    def api(self, url, body=None):
        response = self.client.post(url, json.dumps(body or {}), content_type="application/json")
        return response.status_code, response.json()

    def join(self, phone):
        return self.api("/api/register/", {"name": "Lan Anh", "phone": phone, "password": "matkhau1"})

    def upload(self, name="Báo cáo.pdf", data=b"%PDF-1.4 thu"):
        status, ticket = self.api("/api/uploads/", {"name": name, "size": len(data)})
        self.assertEqual(status, 201, ticket)
        self.assertEqual(self.client.put(ticket["url"], data, content_type=ticket["headers"]["Content-Type"]).status_code, 200)
        return ticket["id"]

    def line(self, pk, **extra):
        return {"id": pk, "paper": self.a4.pk, "sides": 2, "pages": 7, "copies": 3, "extras": [], **extra}

    def order(self, *lines, **extra):
        return self.api("/api/orders/", {"files": list(lines), **extra})

    def staff(self):
        call_command("bootstrap", stdout=io.StringIO())
        user = User.objects.create_superuser("chu", password="matkhau1")
        self.client.force_login(user)

    def test_phone(self):
        self.assertEqual(clean_phone("+84 901.234.567"), "0901234567")
        self.assertIsNone(clean_phone("12345"))

    def test_register_twice_and_login(self):
        self.assertEqual(self.join("0901234567")[0], 409)
        self.client.logout()
        self.assertEqual(self.api("/api/login/", {"phone": "84901234567", "password": "matkhau1"})[0], 200)
        self.assertEqual(self.api("/api/login/", {"phone": "0901234567", "password": "sai"})[0], 400)

    def test_order_is_priced_by_the_server(self):
        pk = self.upload()
        status, data = self.order(self.line(pk, extras=[self.staple.pk], total=1))
        self.assertEqual(status, 201, data)
        # 7 trang 2 mặt = 4 tờ × 3 bản × 800 + 3 lần ghim × 1.000
        self.assertEqual(data["total"], 4 * 3 * 800 + 3 * 1000)
        self.assertContains(self.client.get("/don-cua-toi/"), data["reference"])

    def test_price_change_keeps_old_orders(self):
        _, data = self.order(self.line(self.upload()))
        Paper.objects.filter(pk=self.a4.pk).update(price_double=99999)
        order = Order.objects.get(reference=data["reference"])
        item = order.files.get()
        item.pages = 2
        item.reprice()
        item.save()
        order.update_total()
        self.assertEqual(order.total, 1 * 3 * 800)

    def test_refusals(self):
        self.assertEqual(self.api("/api/uploads/", {"name": "virus.exe", "size": 5})[0], 400)
        self.assertEqual(self.api("/api/uploads/", {"name": "to.pdf", "size": 10**12})[0], 400)
        pk = self.upload()
        self.assertEqual(self.order(self.line(pk, paper=self.one_side.pk))[0], 400)
        self.assertEqual(self.order(self.line(pk, pages=0))[0], 400)
        self.assertEqual(self.order(self.line(pk), pickupAt="2020-01-01T08:00")[0], 400)
        self.assertEqual(self.order(self.line(pk))[0], 201)
        self.assertEqual(self.order(self.line(pk))[0], 409)  # gửi lại cùng file
        _, ticket = self.api("/api/uploads/", {"name": "chua-len.pdf", "size": 9})
        self.assertEqual(self.order(self.line(ticket["id"]))[0], 409)

    def test_strangers_cannot_touch_files(self):
        pk = self.upload()
        self.assertEqual(self.client.get(f"/tep/{pk}/").status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(f"/tep/{pk}/").status_code, 302)
        self.join("0912345678")
        self.assertEqual(self.client.get(f"/tep/{pk}/").status_code, 404)
        self.assertEqual(self.order(self.line(pk))[0], 409)

    def test_cancel_only_while_pending(self):
        _, data = self.order(self.line(self.upload()))
        order = Order.objects.get(reference=data["reference"])
        Order.objects.filter(pk=order.pk).update(status="printing")
        self.assertEqual(self.api(f"/api/orders/{order.pk}/cancel/")[0], 409)
        Order.objects.filter(pk=order.pk).update(status="pending")
        self.assertEqual(self.api(f"/api/orders/{order.pk}/cancel/")[0], 200)

    def test_desk(self):
        _, data = self.order(self.line(self.upload()), note="Cần gấp")
        order = Order.objects.get(reference=data["reference"])
        self.assertEqual(self.client.get("/admin/printing/order/ban-in/").status_code, 302)  # khách không vào được
        self.staff()
        self.assertContains(self.client.get("/admin/printing/order/ban-in/"), "Cần gấp")
        move = f"/admin/printing/order/ban-in/{order.pk}/"
        self.client.post(move, {"from": "pending", "status": "rejected", "message": ""})
        order.refresh_from_db()
        self.assertEqual(order.status, "pending")  # từ chối phải có lý do
        for before, after in (("pending", "printing"), ("printing", "ready"), ("ready", "done")):
            self.client.post(move, {"from": before, "status": after})
            order.refresh_from_db()
            self.assertEqual(order.status, after)
        self.assertIsNotNone(order.closed_at)

    def test_admin_pages_open_and_edits_reprice(self):
        _, data = self.order(self.line(self.upload()))
        order = Order.objects.get(reference=data["reference"])
        item = order.files.get()
        self.staff()
        for url in ("", "printing/order/", f"printing/order/{order.pk}/change/", f"printing/order/{order.pk}/phieu/", "printing/paper/",
                    "printing/paper/add/", "printing/extra/", "printing/shop/1/change/", "printing/customer/",
                    f"printing/customer/{order.customer_id}/change/", f"printing/customer/{order.customer_id}/password/",
                    "auth/user/", "auth/user/add/", "auth/group/", "printing/"):
            with self.subTest(url):
                self.assertEqual(self.client.get("/admin/" + url).status_code, 200)
        response = self.client.post(f"/admin/printing/order/{order.pk}/change/", {
            "status": "pending", "staff_message": "", "adjustment": "-1000", "payment": "cash",
            "files-TOTAL_FORMS": 1, "files-INITIAL_FORMS": 1, "files-MIN_NUM_FORMS": 0, "files-MAX_NUM_FORMS": 0,
            "files-0-id": item.pk, "files-0-order": order.pk, "files-0-paper": self.a4.pk,
            "files-0-sides": 1, "files-0-pages": 10, "files-0-copies": 1})
        self.assertEqual(response.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.total, 10 * 500 - 1000)

    def test_new_staff_can_sign_in_to_admin(self):
        self.staff()
        self.client.post("/admin/auth/user/add/", {"username": "ti", "usable_password": "true", "password1": "matkhau1", "password2": "matkhau1"})
        self.assertTrue(User.objects.get(username="ti").is_staff)

    def test_cleanup(self):
        _, data = self.order(self.line(self.upload()))
        orphan = self.upload("bo-quen.pdf")
        old = timezone.now() - timedelta(days=31)
        Order.objects.filter(reference=data["reference"]).update(status="done", closed_at=old)
        OrderFile.objects.filter(pk=orphan).update(created_at=old)
        paths = [MEDIA / key for key in OrderFile.objects.values_list("key", flat=True)]
        self.assertTrue(all(p.is_file() for p in paths))
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(clean(), 2)
        self.assertFalse(any(p.is_file() for p in paths))
        self.assertContains(self.client.get("/don-cua-toi/"), data["reference"])

    def test_health_tells_database_apart_from_server(self):
        for url in ("/health/", "/health"):
            self.assertEqual(self.client.get(url).json(), {"status": "ok", "database": "ok"})
        with mock.patch("printing.views.connection.cursor", side_effect=OperationalError), self.assertLogs("printing.views", "ERROR"):
            self.assertEqual(self.client.get("/health/").status_code, 503)
            self.assertEqual(self.client.get("/health/live/").status_code, 200)

    def test_telegram_tells_about_new_orders(self):
        Shop.objects.update(telegram_token=TOKEN, telegram_chats="1, -2")
        with mock.patch("printing.telegram.call") as call, mock.patch("printing.telegram.threading.Thread") as thread:
            self.order(self.line(self.upload("a<b>.pdf")), self.line(self.upload("1.jpg"), sides=1, pages=1),
                       self.line(self.upload("2.jpg"), sides=1, pages=1), note="Gấp & đẹp")
            thread.call_args.kwargs["target"](*thread.call_args.kwargs["args"])
        self.assertEqual([c.kwargs["chat_id"] for c in call.call_args_list], ["1", "-2"])
        text = call.call_args.kwargs["text"]
        for part in (Order.objects.get().reference, "12.600đ", "Lan Anh", "0901234567", "a&lt;b&gt;.pdf (7 trang)", "2 ảnh", "3 bản mỗi ảnh", "Gấp &amp; đẹp"):
            self.assertIn(part, text)
        self.assertNotIn("1.jpg", text)
        self.assertNotIn("reply_markup", call.call_args.kwargs)  # http://testserver
        with mock.patch("printing.telegram.call") as call:
            telegram.send(TOKEN, ["1"], "thử", "https://innhanh.vietdon.vn/admin/")
        self.assertIn("reply_markup", call.call_args.kwargs)

    def test_broken_telegram_is_quiet_about_the_token(self):
        with mock.patch("printing.telegram.urlopen", side_effect=OSError), mock.patch("printing.telegram.time.sleep"), \
                self.assertLogs("printing.telegram", "WARNING") as logs:
            telegram.send(TOKEN, ["1"], "thử")
        self.assertEqual(len(logs.output), 3)
        self.assertNotIn(TOKEN, "".join(logs.output))

    def test_telegram_is_set_up_in_admin(self):
        self.staff()
        chats = [{"message": {"chat": {"id": 55, "first_name": "Chủ tiệm"}}}]

        def api(token, method, **data):
            return {"getMe": {"username": "innhanh_bot"}, "getUpdates": chats}.get(method, {})

        def save(**extra):
            form = self.client.get("/admin/printing/shop/1/change/").context["adminform"].form
            data = {k: v for k, v in form.initial.items() if k in form.fields and v not in (None, False)}
            with mock.patch("printing.telegram.call", side_effect=api) as call:
                response = self.client.post("/admin/printing/shop/1/change/", {**data, **extra}, follow=True)
            return response, [c.args[1] for c in call.call_args_list], Shop.load()

        response, calls, shop = save(telegram_token="linh tinh")
        self.assertContains(response, "Token chưa đúng")
        response, calls, shop = save(telegram_token=f"Use this token: {TOKEN}")  # dán cả câu của BotFather cũng được
        self.assertEqual((shop.telegram_token, shop.telegram_chats), (TOKEN, "55"))
        self.assertEqual(calls, ["getMe", "getUpdates", "sendMessage"])
        self.assertContains(response, "@innhanh_bot đã chạy")
        self.assertEqual(save(phone="0900")[1], [])  # sửa ô khác thì không làm phiền
        self.assertEqual(save(_telegram="1")[1], ["getMe", "sendMessage"])
        chats.append({"message": {"chat": {"id": 66, "first_name": "Người lạ"}}})
        self.assertEqual(save(telegram_chats="")[2].telegram_chats, "")  # nhiều người thì để chủ tiệm chọn
        self.assertNotContains(self.client.get("/"), TOKEN)

    def bank(self):
        Shop.objects.update(bank_bin="970436", bank_account="0123456789", bank_holder="NGUYEN VAN A")

    def proof(self, order, name="ck.png", data=b"\x89PNG anh"):
        response = self.client.post(f"/api/orders/{order.pk}/proof/", {"file": SimpleUploadedFile(name, data, content_type="image/png")})
        return response.status_code, response.json()

    def test_transfer_needs_a_bank_account(self):
        pk = self.upload()
        self.assertNotContains(self.client.get("/"), 'value="transfer"')
        self.assertEqual(self.order(self.line(pk), payment="transfer")[0], 400)
        self.assertEqual(self.order(self.line(pk), payment="the-cao")[0], 400)
        self.bank()
        self.assertContains(self.client.get("/"), 'value="transfer"')
        status, data = self.order(self.line(pk), payment="transfer")
        self.assertEqual(status, 201, data)
        self.assertEqual(Order.objects.get().payment, "transfer")

    def test_transfer_qr_proof_and_paid(self):
        self.bank()
        _, data = self.order(self.line(self.upload()), payment="transfer")
        order = Order.objects.get(reference=data["reference"])
        note = order.reference.replace("-", "")

        # chưa duyệt: giá còn đổi, chưa hiện mã
        page = self.client.get("/don-cua-toi/")
        self.assertContains(page, "mã QR sẽ hiện ở đây")
        self.assertNotContains(page, "img.vietqr.io")
        self.assertEqual(self.proof(order)[0], 409)

        Order.objects.filter(pk=order.pk).update(status="printing")
        page = self.client.get("/don-cua-toi/")
        self.assertContains(page, f"https://img.vietqr.io/image/970436-0123456789-qr_only.png?addInfo={note}&amp;amount={order.total}")
        self.assertContains(page, "NGUYEN VAN A")
        self.assertContains(page, f"<b>{note}</b>")

        self.assertEqual(self.proof(order, "virus.exe")[0], 400)
        self.assertEqual(self.proof(order, "to.png", b"x" * (10 * 1024 * 1024 + 1))[0], 400)
        with mock.patch("printing.telegram.announce_proof") as announce:
            self.assertEqual(self.proof(order, "Ảnh CK.png")[0], 200)
        announce.assert_called_once()
        order.refresh_from_db()
        first = MEDIA / order.proof_key
        self.assertTrue(first.is_file())
        opened = self.client.get(f"/chung-tu/{order.pk}/")
        self.assertEqual((opened.status_code, opened["Content-Type"]), (200, "image/png"))
        opened.close()  # Windows không cho xoá file đang mở
        self.assertEqual(self.proof(order, "lai.jpg")[0], 200)  # gửi lại thì ảnh cũ bị xoá
        order.refresh_from_db()
        self.assertFalse(first.is_file())
        self.assertTrue((MEDIA / order.proof_key).is_file())
        self.assertContains(self.client.get("/don-cua-toi/"), "Tiệm đang kiểm tra")

        self.client.logout()
        self.assertEqual(self.client.get(f"/chung-tu/{order.pk}/").status_code, 302)
        self.join("0912345678")
        self.assertEqual(self.client.get(f"/chung-tu/{order.pk}/").status_code, 404)
        self.assertEqual(self.proof(order)[0], 404)

        self.staff()
        desk = self.client.get("/admin/printing/order/ban-in/")
        self.assertContains(desk, "Xem ảnh khách gửi")
        self.assertContains(self.client.get(f"/admin/printing/order/{order.pk}/change/"), f"Nội dung CK đúng phải là {note}")
        self.assertContains(self.client.get("/admin/printing/order/"), "Có ảnh CK, chờ kiểm")
        paid = f"/admin/printing/order/ban-in/{order.pk}/da-nhan-tien/"
        self.assertEqual(self.client.get(paid).status_code, 405)
        self.client.post(paid)
        order.refresh_from_db()
        self.assertTrue(order.paid)
        self.assertIsNotNone(order.paid_at)
        Order.objects.filter(pk=order.pk).update(status="ready")
        self.assertContains(self.client.get("/admin/printing/order/ban-in/"), "Đã giao, khách đã chuyển khoản")
        self.assertContains(self.client.get(f"/admin/printing/order/{order.pk}/phieu/"), "Đã chuyển khoản")

        self.client.force_login(order.customer)
        page = self.client.get("/don-cua-toi/")
        self.assertContains(page, "Tiệm đã nhận")
        self.assertNotContains(page, "img.vietqr.io")
        self.assertEqual(self.proof(order)[0], 409)

    def test_old_transfer_proofs_are_cleaned(self):
        self.bank()
        _, data = self.order(self.line(self.upload()), payment="transfer")
        order = Order.objects.get(reference=data["reference"])
        Order.objects.filter(pk=order.pk).update(status="ready")
        self.proof(order)
        order.refresh_from_db()
        path = MEDIA / order.proof_key
        Order.objects.filter(pk=order.pk).update(status="done", closed_at=timezone.now() - timedelta(days=31))
        with self.captureOnCommitCallbacks(execute=True):
            clean()
        order.refresh_from_db()
        self.assertFalse(path.is_file())
        self.assertEqual((order.proof_key, order.proof_name), ("", "ck.png"))

    def test_bank_is_set_up_in_admin(self):
        self.staff()

        def save(**bank):
            form = self.client.get("/admin/printing/shop/1/change/").context["adminform"].form
            data = {k: v for k, v in form.initial.items() if k in form.fields and v not in (None, False)}
            return self.client.post("/admin/printing/shop/1/change/", {**data, **bank}, follow=True)

        self.assertContains(save(bank_bin="970422"), "Chọn ngân hàng và nhập số tài khoản cùng lúc")
        self.assertContains(save(bank_bin="970422", bank_account="12ab"), "chỉ gồm chữ số")
        save(bank_bin="970422", bank_account="0123 456.789", bank_holder="  tran  thi b ")
        shop = Shop.load()
        self.assertEqual((shop.bank_account, shop.bank_holder, shop.bank_name), ("0123456789", "TRAN THI B", "MB Bank"))
        self.assertContains(self.client.get("/admin/printing/shop/1/change/"), "img.vietqr.io/image/970422-0123456789-qr_only.png")

    def test_home_and_health(self):
        self.assertContains(self.client.get("/"), "A4 thường")
        self.assertEqual(self.client.get("/khong-co/").status_code, 404)
