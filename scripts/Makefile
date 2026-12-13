# Lệnh chung của dự án. Chạy ở thư mục gốc bằng GNU make (Windows: Git Bash hoặc PowerShell đều được).

ifeq ($(OS),Windows_NT)
PYTHON := backend/.venv/Scripts/python.exe
else
PYTHON := backend/.venv/bin/python
endif

# Thêm env=prod để chạy lệnh lên database / R2 thật (đọc backend/.env.prod), ví dụ: make migrate env=prod
ifeq ($(env),prod)
export DJANGO_ENV_FILE := .env.prod
endif
export PYTHONUTF8 := 1

.PHONY: help setup install run demo migrate makemigrations bootstrap superuser changepassword r2 clean-files flowers shell check test collectstatic

help: ## Xem danh sach lenh.
	@node scripts/make-help.mjs

setup: install migrate bootstrap ## Cai dat lan dau: thu vien, database, admin.

install: ## Tao backend/.venv va cai thu vien Python.
	python -m venv backend/.venv
	$(PYTHON) -m pip install -r backend/requirements.txt

run: ## Chay web tai http://localhost:8000 (admin: /admin/).
	$(PYTHON) backend/manage.py runserver 127.0.0.1:8000

demo: export DJANGO_ENV_FILE := .env.demo.example
demo: ## Chay thu tai http://localhost:8001 voi SQLite, khong dung Supabase va R2 that.
	$(PYTHON) backend/manage.py migrate
	$(PYTHON) backend/manage.py bootstrap
	$(PYTHON) backend/manage.py runserver 127.0.0.1:8001

migrate: ## Cap nhat database (them env=prod cho database that).
	$(PYTHON) backend/manage.py migrate

makemigrations: ## Tao migration sau khi sua models.py.
	$(PYTHON) backend/manage.py makemigrations

bootstrap: ## Tao vai tro nhan vien va admin dau tien.
	$(PYTHON) backend/manage.py bootstrap

superuser: ## Tao them tai khoan admin (env=prod cho database that).
	$(PYTHON) backend/manage.py createsuperuser

changepassword: ## Doi mat khau: make changepassword user=admin env=prod
	$(PYTHON) backend/manage.py changepassword $(user)

r2: ## Dat CORS cho bucket R2 va kiem tra khoa (env=prod).
	$(PYTHON) backend/manage.py setup_r2

clean-files: ## Xoa ngay cac file da qua han tren R2.
	$(PYTHON) backend/manage.py clean_files

flowers: ## Ve lai cac ban kem hoa CMYK tren trang chu.
	$(PYTHON) scripts/make_flowers.py

shell: ## Mo Django shell.
	$(PYTHON) backend/manage.py shell

check: ## Kiem tra cau hinh va migration.
	$(PYTHON) backend/manage.py check
	$(PYTHON) backend/manage.py makemigrations --check --dry-run

test: ## Chay test.
	$(PYTHON) backend/manage.py test printing

collectstatic: ## Gom file tinh nhu luc deploy.
	$(PYTHON) backend/manage.py collectstatic --noinput
