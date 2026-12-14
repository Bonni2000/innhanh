"""Việc lặt vặt cho `make run`. Viết bằng Python để cmd, PowerShell và sh đều chạy như nhau.

prepare.py env: tạo backend/.env từ file mẫu. prepare.py installed: đánh dấu đã cài thư viện.
"""

import shutil
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
if sys.argv[1] == "env":
    shutil.copy(BACKEND / ".env.example", BACKEND / ".env")
else:
    (BACKEND / ".venv" / "installed").touch()
