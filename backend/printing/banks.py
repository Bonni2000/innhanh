"""Ngân hàng và ví nhận chuyển khoản, cùng link ảnh VietQR để khách quét.

Mã QR mang mã NAPAS BIN (cột thứ tư), không phải tên viết tắt: sai một số là tiền khách
chuyển sang ngân hàng khác. Danh sách lấy từ Haven (doctors/migrations/0007_seed_banks.py).
"""

from urllib.parse import urlencode

# thứ tự, tên, mã viết tắt, NAPAS BIN, loại
BANKS = [
    (1, "Vietcombank", "VCB", "970436", "BANK"),
    (2, "VietinBank", "CTG", "970415", "BANK"),
    (3, "BIDV", "BIDV", "970418", "BANK"),
    (4, "Agribank", "AGRIBANK", "970405", "BANK"),
    (5, "Techcombank", "TCB", "970407", "BANK"),
    (6, "ACB", "ACB", "970416", "BANK"),
    (7, "VPBank", "VPB", "970432", "BANK"),
    (8, "MB Bank", "MBB", "970422", "BANK"),
    (9, "Sacombank", "STB", "970403", "BANK"),
    (10, "TPBank", "TPB", "970423", "BANK"),
    (11, "SHB", "SHB", "970443", "BANK"),
    (12, "HDBank", "HDB", "970437", "BANK"),
    (13, "OCB", "OCB", "970448", "BANK"),
    (14, "SeABank", "SEABANK", "970440", "BANK"),
    (15, "Eximbank", "EIB", "970431", "BANK"),
    (16, "MSB", "MSB", "970426", "BANK"),
    (17, "LPBank", "LPB", "970449", "BANK"),
    (18, "Nam A Bank", "NAB", "970428", "BANK"),
    (19, "Bac A Bank", "BAB", "970409", "BANK"),
    (20, "BVBank", "BVBANK", "970454", "BANK"),
    (21, "MoMo", "MOMO", "971025", "WALLET"),
    (22, "Viettel Money", "VIETTELPAY", "971005", "WALLET"),
]

CHOICES = [(bin_, f"{name} (ví điện tử)" if kind == "WALLET" else name) for _, name, _, bin_, kind in sorted(BANKS)]
NAMES = {bin_: name for _, name, _, bin_, _ in BANKS}


def qr_url(bank_bin, account, amount=None, note="", holder=""):
    """Link ảnh VietQR (img.vietqr.io), quét bằng app ngân hàng nào cũng được. Thiếu tài khoản thì trả ""."""
    if not bank_bin or not account:
        return ""
    params = {"addInfo": note}
    if amount:
        params["amount"] = int(amount)
    if holder:
        params["accountName"] = holder
    return f"https://img.vietqr.io/image/{bank_bin}-{account}-qr_only.png?{urlencode(params)}"
