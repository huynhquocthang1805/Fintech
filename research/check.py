"""Kiểm tra dữ liệu đã tải: chia tách, cổ tức, phiên thiếu, nến trùng, giá đứng yên, độ khớp giữa các nguồn, lịch phiên.

    python research/check.py so      chuỗi điều chỉnh so với giá tham chiếu của sở
    python research/check.py vps     so với VPS
    python research/check.py dnse    so với DNSE
    python research/check.py bang    lịch phiên, nến lạ, số mã

Chỉ nhìn chất lượng dữ liệu, không tính kết quả của mô hình nào.
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import numpy as np

import data


def _ret(x):
    with np.errstate(divide="ignore", invalid="ignore"):
        return x[1:] / x[:-1] - 1


def exchange_check(s):
    """Lãi lỗ theo chuỗi điều chỉnh so với đóng cửa chia tham chiếu của sở, trên HOSE và HNX."""
    a = data._read("vnd", s)
    if a is None or len(a["d"]) < 30:
        return None
    ok = (a["close"] > 0) & (a["adClose"] > 0) & (a["basicPrice"] > 0)
    a = {k: v[ok] for k, v in a.items()}
    r, real = _ret(a["adClose"]), a["close"][1:] / a["basicPrice"][1:] - 1
    use = (a["floor"][1:] == a["floor"][:-1]) & (a["nmVolume"][1:] > 0) & ((a["floor"][1:] == 0) | ((a["floor"][1:] == 1) & (a["d"][1:] >= 20130901)))      # HNX trước 9/2013 lấy giá bình quân làm tham chiếu
    gap = np.abs(r - real)
    split = use & (np.abs(a["basicPrice"][1:] / a["close"][:-1] - 1) > 0.005)      # ngày giao dịch không hưởng quyền
    out = a["close"][1:] > a["ceilingPrice"][1:] * 1.001
    low = a["close"][1:] < a["floorPrice"][1:] * 0.999
    return {"n": int(use.sum()), "lech1": int((gap[use] > 0.01).sum()), "quyen": int(split.sum()), "quyen_lech": int((gap[split] > 0.01).sum()), "ngoai_bien_do": int(((out | low) & use).sum()),
            "ngay": [(int(d), round(float(x), 3), round(float(y), 3)) for d, x, y in zip(a["d"][1:][use & (gap > 0.01)], r[use & (gap > 0.01)], real[use & (gap > 0.01)])][:4]}


def agree(s, one, two, since=20130101):
    """Số phiên hai nguồn lệch nhau hơn 1% về lãi lỗ trong ngày, và số phiên chỉ một bên có."""
    a, b = data._read(one, s), data._read(two, s)
    if a is None or b is None:
        return None
    ca, va = (a["adClose"], a["nmVolume"]) if one == "vnd" else (a["c"], a["v"])
    x = {int(d): c for d, c, v in zip(a["d"], ca, va) if v > 0 and d >= since and d < data.HOLDOUT}
    y = {int(d): c for d, c, v in zip(b["d"], b["c"], b["v"]) if v > 0 and d >= since and d < data.HOLDOUT}
    k = sorted(set(x) & set(y))
    if len(k) < 30:
        return None
    p, q = _ret(np.array([x[d] for d in k])), _ret(np.array([y[d] for d in k]))
    return {"n": len(k), "lech": int((np.abs(p - q) > 0.01).sum()), "chi_mot": len(set(x) - set(y)), "chi_hai": len(set(y) - set(x))}


def total(rows):
    rows = [r for r in rows if r]
    return {"ma": len(rows), **{k: int(sum(r[k] for r in rows)) for k in rows[0] if k != "ngay"}}


def each(f, names):
    with ThreadPoolExecutor(5) as pool:
        return list(pool.map(f, names))


def say(k, v):
    print(k, json.dumps(v, ensure_ascii=False))


def main(what):
    P = data.Panel()
    if what == "so":
        rows = dict(zip(P.names, each(exchange_check, P.names)))
        say("Khớp với giá tham chiếu của sở", total(rows.values()))
        worst = sorted((s for s in rows if rows[s]), key=lambda s: -rows[s]["lech1"])[:12]
        say("Mã lệch nhiều nhất", {s: [rows[s]["lech1"], rows[s]["ngay"]] for s in worst})
    elif what in ("vps", "dnse"):
        rows = dict(zip(P.names, each(lambda s: agree(s, "vnd", what), P.names)))
        say(f"VNDirect và {what.upper()}", total(rows.values()))
        say("Mã lệch nhiều nhất", {s: rows[s] for s in sorted((s for s in rows if rows[s]), key=lambda s: -rows[s]["lech"])[:8]})
    else:
        table(P)


def table(P):
    r = P.C[1:] / P.C[:-1] - 1
    say("Lãi lỗ một phiên quá 25%, từ 2013", int((np.abs(r[P.row(20130101):]) > 0.25).sum()))
    same = (P.C[1:] == P.C[:-1]) & (P.O[1:] == P.O[:-1]) & (P.H[1:] == P.H[:-1]) & (P.L[1:] == P.L[:-1]) & (P.V[1:] == P.V[:-1])
    say("Nến lặp y hệt phiên trước", int(same.sum()))
    say("Giá ngoài khoảng cao thấp", int(((P.C > P.H * 1.0001) | (P.C < P.L * 0.9999) | (P.O > P.H * 1.0001) | (P.O < P.L * 0.9999)).sum()))
    n = np.isfinite(P.C).sum(1)
    say("Số mã khớp lệnh mỗi phiên theo năm", {int(y): int(n[P.dates // 10000 == y].mean()) for y in np.unique(P.dates // 10000)})
    say("Phiên có dưới 30% số mã thường ngày", [int(d) for t, d in enumerate(P.dates) if t > 60 and n[t] < 0.3 * np.median(n[max(0, t - 60):t])][:20])
    rich = P.liquid()
    say("Mã từ 1 tỷ và từ 5 tỷ mỗi phiên theo năm", {int(y): [int(rich[P.dates // 10000 == y].sum(1).mean()), int(P.liquid(5e9)[P.dates // 10000 == y].sum(1).mean())] for y in range(2013, 2026)})
    dead = ~P.alive
    say("Phần mã đủ 1 tỷ đã hủy niêm yết tới nay, theo năm", {int(y): round(float(rich[P.dates // 10000 == y][:, dead].sum() / max(rich[P.dates // 10000 == y].sum(), 1)), 3) for y in range(2010, 2026)})
    with np.load(data.HOME / "gia" / "chung" / "vnindex-dnse.npz") as z:
        b = dict(zip(z["d"].tolist(), z["c"].tolist()))
    x = [(int(d), c, b[int(d)]) for d, c in zip(P.dates, P.index) if int(d) in b]
    say("VN-Index VPS và DNSE lệch quá 0,1%", [len(x), int(sum(abs(p / q - 1) > 0.001 for _, p, q in x))])
    sys.path.insert(0, str(data.Path(__file__).resolve().parents[1] / "server"))
    from core.ledger import working
    real, off = set(P.dates.tolist()), []
    d = date(2025, 1, 1).toordinal()
    while d <= date(2025, 12, 31).toordinal():
        x = date.fromordinal(d)
        if working(x) != (int(x.strftime("%Y%m%d")) in real):
            off.append(x.isoformat())
        d += 1
    say("Ngày lịch phần mềm khác phiên thật trong 2025", off)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1])
