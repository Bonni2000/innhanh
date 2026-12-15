from django.contrib import admin
from django.urls import path

from printing import views

admin.site.site_header = "In Nhanh"
admin.site.site_title = "Quản trị In Nhanh"
admin.site.index_title = "Tổng quan"

handler400 = "config.errors.bad_request"
handler403 = "config.errors.permission_denied"
handler404 = "config.errors.page_not_found"
handler500 = "config.errors.server_error"

urlpatterns = [
    path("", views.home, name="home"),
    path("don-cua-toi/", views.my_orders, name="my-orders"),
    path("tep/<int:pk>/", views.open_file, name="open-file"),
    path("api/register/", views.register, name="register"),
    path("api/login/", views.login, name="login"),
    path("api/logout/", views.logout, name="logout"),
    path("api/uploads/", views.upload_create, name="upload-create"),
    path("api/uploads/local/<str:token>/", views.upload_local, name="upload-local"),
    path("api/orders/", views.order_create, name="order-create"),
    path("api/orders/<int:pk>/cancel/", views.order_cancel, name="order-cancel"),
    path("api/orders/<int:pk>/proof/", views.order_proof, name="order-proof"),
    path("chung-tu/<int:pk>/", views.open_proof, name="open-proof"),
    path("health/", views.health, name="health"),
    path("health", views.health),  # dịch vụ ping hay bỏ dấu / cuối
    path("health/live/", views.live, name="live"),
    path("admin/", admin.site.urls),
]
