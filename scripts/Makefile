# Lệnh chung của dự án. Chạy ở thư mục gốc bằng GNU make (Windows: Git Bash hoặc PowerShell đều được).

ifeq ($(OS),Windows_NT)
PYTHON := backend/.venv/Scripts/python.exe
SYSTEM_PYTHON := python
else
PYTHON := backend/.venv/bin/python
SYSTEM_PYTHON := python3
endif

# Thêm env=prod để chạy lệnh lên database / R2 thật (đọc backend/.env.prod), ví dụ: make migrate env=prod
ifeq ($(env),prod)
export DJANGO_ENV_FILE := .env.prod
endif
export PYTHONUTF8 := 1
port ?= 8000

.PHONY: help setup install run migrate makemigrations bootstrap superuser changepassword r2 clean-files flowers shell check test collectstatic

help: ## Xem danh sach lenh.
	@node scripts/make-help.mjs

setup: backend/.env install migrate bootstrap ## Cai dat lan dau, khong chay web (make run da tu lam viec nay).

# Chi cai lai khi chua co .venv hoac requirements.txt thay doi.
INSTALLED := backend/.venv/installed
install: $(INSTALLED) ## Tao backend/.venv va cai thu vien Python.

$(PYTHON):
	$(SYSTEM_PYTHON) -m venv backend/.venv

$(INSTALLED): backend/requirements.txt | $(PYTHON)
	$(PYTHON) -m pip install -r backend/requirements.txt
	$(PYTHON) scripts/prepare.py installed

backend/.env:
	$(SYSTEM_PYTHON) scripts/prepare.py env

run: backend/.env install ## Chay web tai http://localhost:8000 (admin: /admin/), tu cai dat neu la lan dau.
	$(PYTHON) backend/manage.py migrate
	$(PYTHON) backend/manage.py bootstrap
	$(PYTHON) backend/manage.py runserver 127.0.0.1:$(port)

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
