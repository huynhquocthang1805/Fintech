"""Định dạng số kiểu Việt Nam cho các câu nhận xét, và tên phần mềm."""

APP = "T - Trading"      # tên người dùng thấy. Thư mục SoGiaoDich, biến SO_GIAO_DICH và chữ so-giao-dich là tên kỹ thuật, không đổi theo


def num(x, d=0):
    s = f"{x:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    if not s.strip("-0,."):
        return s.lstrip("-")
    return s.replace("-", "−")


def signed(x, d=0):
    s = num(x, d)
    return "+" + s if x > 0 and s.strip("0,.") else s


def price(market, x):
    if market == "vn":
        return num(x, 2)
    a = abs(x)
    d = 2 if a >= 100 else 3 if a >= 10 else 4 if a >= 1 else 5 if a >= 0.01 else 8
    s = num(x, d)
    return s.rstrip("0").rstrip(",") if a < 1 else s


def money(market, x):
    return f"{num(x)} đ" if market == "vn" else f"{num(x, 2)} USDT"


def pct(x, d=1):
    return f"{num(x * 100, d)}%"


def qty(x):
    s = num(x, 8)
    return s.rstrip("0").rstrip(",") if "," in s else s


def day(d):
    """29/12 từ 2026-12-29."""
    return f"{d[8:10]}/{d[5:7]}"
