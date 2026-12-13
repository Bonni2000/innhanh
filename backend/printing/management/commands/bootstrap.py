"""Chạy mỗi lần deploy (render.yaml), lặp lại bao nhiêu lần cũng được:
cập nhật vai trò "Nhân viên in" và tạo tài khoản admin đầu tiên từ ADMIN_USERNAME / ADMIN_PASSWORD nếu chưa có."""

import os

from django.apps import apps
from django.contrib.auth.management import create_permissions
from django.contrib.auth.models import Group, Permission, User
from django.core.management.base import BaseCommand

from printing.models import Shop

STAFF_ROLE = "Nhân viên in"
STAFF_PERMISSIONS = ("view_order", "change_order", "view_orderfile", "change_orderfile", "view_customer", "view_paper", "view_extra")


class Command(BaseCommand):
    help = "Tạo vai trò nhân viên, thông tin tiệm và tài khoản admin đầu tiên."

    def handle(self, *args, **options):
        for config in apps.get_app_configs():
            create_permissions(config, verbosity=0)
        group, _ = Group.objects.get_or_create(name=STAFF_ROLE)
        group.permissions.set(Permission.objects.filter(content_type__app_label="printing", codename__in=STAFF_PERMISSIONS))
        Shop.load()
        username, password = os.getenv("ADMIN_USERNAME", "").strip(), os.getenv("ADMIN_PASSWORD", "")
        if username and password and not User.objects.filter(username=username).exists():
            User.objects.create_superuser(username, password=password)
            self.stdout.write(f"bootstrap: đã tạo admin '{username}'")
        self.stdout.write("bootstrap: xong")
