# In Nhanh

Web nhận file in: khách đăng ký, tải file lên, chọn kiểu in, thấy giá, rồi ghé tiệm lấy. Chạy tại https://innhanh.vietdon.vn

Một server Django lo tất cả: `/` cho khách, `/admin/` cho tiệm. File đi thẳng từ trình duyệt lên Cloudflare R2, không qua Django.

## Chạy trên máy

```
make setup    # lần đầu: thư viện, database, admin
make demo     # chạy thử ở http://localhost:8001, SQLite + file trên máy, không đụng dữ liệu thật
make run      # chạy ở http://localhost:8000 với backend/.env
make test
make help     # mọi lệnh khác
```

Nếu `backend/.env` có `DATABASE_URL` và `R2_*` thật thì `make run` dùng dữ liệu thật.
Thêm `env=prod` để chạy lệnh với `backend/.env.prod`, ví dụ `make superuser env=prod`.

## Đưa lên Render

1. R2: vào bucket `innhanh` > Settings > CORS Policy, dán nội dung `r2-cors.json`. Thiếu bước này trình duyệt không tải file lên được.
2. Render: New > Blueprint, chọn repo (đọc `render.yaml`). Render hỏi 6 giá trị, chép từ `backend/.env.prod`: `DATABASE_URL`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`.
3. Tên miền: thêm CNAME `innhanh` ở `vietdon.vn` trỏ về địa chỉ `*.onrender.com` của service.
4. Ping `https://innhanh.vietdon.vn/health/` 5 phút một lần.

| Đường | Ai gọi | Kiểm tra |
| --- | --- | --- |
| `/health/` | dịch vụ ping | server và database, kèm dọn file cũ; mất database thì trả 503 |
| `/health/live/` | Render | chỉ server, để database chớp tắt không làm web bị khởi động lại |

## Trong admin

- **Bàn in**: đơn chờ duyệt, đang in, chờ lấy. Mở file, duyệt, báo khách, thu tiền.
- **Bảng giá in**: giá mỗi tờ cho 1 mặt, 2 mặt (tiệm chỉ in đen trắng). Ô trống là không nhận in kiểu đó.
- **Gia công thêm**: đóng ghim.
- **Thông tin tiệm**: địa chỉ, giờ mở cửa, câu chữ trang chủ, tạm ngưng nhận đơn, số ngày giữ file.

Đơn đã gửi giữ giá lúc gửi, sửa bảng giá không làm đổi đơn cũ.

## Code

- `backend/printing/`: toàn bộ nghiệp vụ. Cách tính tiền ở `OrderFile.reprice()` (models.py), bản song sinh trong `static/site/js/price.js`.
- `backend/admin_ui/`: giao diện admin, lấy từ sole-coffee; lớp màu riêng ở `css/innhanh.css`.
- `scripts/make_flowers.py`: vẽ hoa, mỗi màu mực một file SVG.
