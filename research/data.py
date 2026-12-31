"""Ghép giá đã tải thành bảng (phiên, mã) và khóa kỳ giữ kín. Kiểm tra dữ liệu nằm ở check.py.

    python research/data.py

Giá theo nghìn đồng. O, H, L, C đã điều chỉnh. V là khối lượng điều chỉnh cùng tỷ lệ với giá, nên C * V luôn là giá trị thật của ngày đó.
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HOME = Path(os.environ.get("SO_NGHIEN_CUU") or Path.home() / ".cache" / "so-giao-dich-mo-hinh")
BOX = HOME / "bang"
HOLDOUT = 20260101      # từ ngày này là kỳ giữ kín, xem mục 4 của PROTOCOL.md
FIRST = 20070101
FLOAT = ("O", "H", "L", "C", "V", "VAL", "RAWO", "RAWC", "REF", "TOP", "LOW")
RICH = 1e9              # đồng mỗi phiên, trung bình 20 phiên


def _index():
    with np.load(HOME / "gia" / "chung" / "vnindex-vps.npz") as z:
        return z["d"], z["c"], z["o"], z["h"], z["l"]


def _read(name, s):
    p = HOME / "gia" / name / f"{s}.npz"
    if not p.exists():
        return None
    with np.load(p) as z:
        return {k: z[k] for k in z.files}


def build():
    """Từ 2013 lấy VNDirect, trước đó nối VPS vào theo tỷ lệ giá của phiên chung đầu tiên."""
    info = json.loads((HOME / "gia" / "danh-sach.json").read_text(encoding="utf-8"))
    d, c, *_ = _index()
    dates = d[d >= FIRST]
    row = {int(x): i for i, x in enumerate(dates)}
    T, keep, cols, stat = len(dates), [], [], {"co_vnd": 0, "chi_vps": 0, "khong_co": 0, "ngay_la": 0, "trung": 0, "noi": 0, "noi_lech": 0}
    with ThreadPoolExecutor(6) as pool:
        for k in range(0, len(info), 48):      # từng nhóm nhỏ để không giữ cả nghìn file trong bộ nhớ
            for s, a, b in pool.map(lambda r: (r["s"], _read("vnd", r["s"]), _read("vps", r["s"])), info[k:k + 48]):
                _join(s, a, b, row, T, stat, keep, cols)
    BOX.mkdir(exist_ok=True)
    A = {k: np.stack([x.pop(k) for x in cols], 1) for k in FLOAT + ("EX",)}
    stat.update(repair(A, dates))
    for k, x in A.items():
        np.save(BOX / f"{k}.npy", x)
    alive, off = {r["s"]: r["alive"] for r in info}, {r["s"]: r["to"] for r in info}
    np.savez(BOX / "ten.npz", dates=dates, names=np.array(keep), index=c[d >= FIRST], alive=np.array([alive[s] for s in keep]), off=np.array([int((off[s] or "0").replace("-", "")) for s in keep]))
    print(json.dumps({**{k: int(v) for k, v in stat.items()}, "phien": T, "ma_tung_du_thanh_khoan": len(keep), "trong_do_da_huy": int(sum(not alive[s] for s in keep))}, ensure_ascii=False))


def limits(ex, day):
    """Biên độ của sàn ở từng thời điểm: HOSE 5% rồi 7%, HNX 7% rồi 10%, UPCOM 10% rồi 15%."""
    d = day[:, None]
    return np.where(ex == 0, np.where(d < 20130115, 0.05, 0.07), np.where(ex == 1, np.where(d < 20130115, 0.07, 0.10), np.where(d < 20150701, 0.10, 0.15)))


def repair(A, dates):
    """Sửa hai lỗi của nguồn, chỉ trên HOSE và HNX là nơi tham chiếu bằng giá đóng cửa phiên trước.

    1. Sở đã trừ quyền mà chuỗi điều chỉnh chưa: nối lại theo tham chiếu của sở.
    2. Ô tham chiếu, trần, sàn bị ghi sai (tập trung ở khoảng 30 ngày): tính lại từ giá đóng cửa phiên trước.
    HNX trước 9/2013 lấy giá bình quân làm tham chiếu nên không kiểm được, để nguyên.
    """
    T, N = A["C"].shape
    live, lim = np.isfinite(A["C"]) & np.isfinite(A["RAWC"]), limits(A["EX"], dates)
    prev = np.maximum.accumulate(np.where(live, np.arange(T)[:, None], -1), 0)
    prev = np.vstack([np.full((1, N), -1), prev[:-1]])
    at = lambda x: np.where(prev >= 0, np.take_along_axis(x, np.maximum(prev, 0), 0), np.nan)
    known = live & (prev >= 0) & (A["EX"] < 2) & (at(A["EX"].astype(float)) == A["EX"]) & ~((A["EX"] == 1) & (dates[:, None] < 20130901))
    with np.errstate(invalid="ignore", divide="ignore"):
        ref = at(A["C"]) * A["RAWC"] / A["C"]                     # giá đóng cửa phiên trước, quy về thang giá gốc hôm nay
        r, real = A["RAWC"] / ref - 1, A["RAWC"] / A["REF"] - 1
        off = known & (np.abs(A["REF"] / ref - 1) > 0.01)
        cut = off & (np.abs(r) > lim + 0.012) & (np.abs(real) <= lim + 0.006)
    for t, j in np.argwhere(cut):
        k = (1 + r[t, j]) / (1 + real[t, j])
        for x in ("O", "H", "L", "C"):
            A[x][:t, j] *= k
        A["V"][:t, j] /= k
    fix = off & ~cut
    A["REF"][fix] = ref[fix]
    A["TOP"][fix], A["LOW"][fix] = (ref * (1 + lim))[fix], (ref * (1 - lim))[fix]
    return {"noi_lai_theo_so": int(cut.sum()), "sua_tran_san": int(fix.sum())}


def _join(s, a, b, row, T, stat, keep, cols):
    if a is None and b is None:
        stat["khong_co"] += 1
        return
    x = {k: np.full(T, np.nan) for k in FLOAT}
    x["EX"] = np.full(T, -1, np.int8)
    if a is not None:
        stat["co_vnd"] += 1
        stat["trung"] += len(a["d"]) - len(np.unique(a["d"]))
        at = np.array([row.get(int(v), -1) for v in a["d"]])
        stat["ngay_la"] += int(((at < 0) & (a["d"] >= FIRST) & (a["nmVolume"] > 0)).sum())
        ok = (at >= 0) & (a["close"] > 0) & (a["adClose"] > 0)
        i, g = at[ok], {k: v[ok] for k, v in a.items()}
        f = g["adClose"] / g["close"]
        live = g["nmVolume"] > 0
        x["REF"][i], x["TOP"][i], x["LOW"][i], x["EX"][i] = g["basicPrice"], g["ceilingPrice"], g["floorPrice"], g["floor"]
        i, g, f = i[live], {k: v[live] for k, v in g.items()}, f[live]
        o = np.where(g["open"] > 0, g["open"], g["close"])
        x["RAWO"][i], x["RAWC"][i], x["VAL"][i] = o, g["close"], g["nmValue"]
        x["O"][i], x["C"][i], x["V"][i] = o * f, g["adClose"], g["nmVolume"] / f
        x["H"][i], x["L"][i] = np.maximum.reduce([g["high"] * f, o * f, g["adClose"]]), np.minimum.reduce([np.where(g["low"] > 0, g["low"], g["close"]) * f, o * f, g["adClose"]])
    if b is not None:
        at = np.array([row.get(int(v), -1) for v in b["d"]])
        first = np.where(np.isfinite(x["C"]))[0]
        cut = first[0] if len(first) else T
        use = (at >= 0) & (at < cut) & (b["c"] > 0) & (b["o"] > 0) & (b["v"] > 0)
        if a is None:
            stat["chi_vps"] += 1
        if use.any():
            k = up = 1.0
            if cut < T:      # đổi thang giá VPS sang thang VNDirect tại phiên chung đầu tiên
                same = np.where(at == cut)[0]
                if not len(same) or b["c"][same[0]] <= 0:
                    use[:] = False
                else:
                    k, up = x["C"][cut] / b["c"][same[0]], x["RAWC"][cut] / x["C"][cut]
                    stat["noi"] += 1
                    stat["noi_lech"] += abs(k - 1) > 0.01
            i = at[use]
            for n, m in (("O", "o"), ("H", "h"), ("L", "l"), ("C", "c")):
                x[n][i] = b[m][use] * k
            x["V"][i] = b["v"][use] * up      # bù các lần chia tách từ 2013. Những lần trước đó thì nguồn không cho biết
            x["VAL"][i] = x["C"][i] * x["V"][i] * 1000
    if not np.isfinite(x["C"]).any():
        stat["khong_co"] += 1
        return
    v = np.concatenate([[0.0], np.cumsum(np.nan_to_num(x["VAL"]))])
    if len(v) > 20 and (v[20:] - v[:-20]).max() / 20 < RICH:
        return      # chưa bao giờ đủ thanh khoản để được xếp hạng
    keep.append(s)
    cols.append({k: (y if k == "EX" else y.astype(np.float32)) for k, y in x.items()})


class Panel:
    """Bảng giá đã cắt ở kỳ giữ kín. Chỉ step2_open() mới thấy năm 2026, và lần nào mở cũng ghi lại."""

    def __init__(self, end=HOLDOUT):
        if end > HOLDOUT:
            raise PermissionError("Năm 2026 là kỳ giữ kín. Dùng step2_open() ở bước 2.")
        self._load(end)

    def _load(self, end):
        with np.load(BOX / "ten.npz") as z:
            dates, self.names, index, self.alive, self.off = z["dates"], [str(s) for s in z["names"]], z["index"], z["alive"], z["off"]
        self.T = int((dates < end).sum())
        self.dates, self.index, self.N = dates[:self.T], index[:self.T].astype(float), len(self.names)

    def __getattr__(self, k):
        if k in FLOAT or k == "EX":
            x = np.array(np.load(BOX / f"{k}.npy", mmap_mode="r")[:self.T])
            setattr(self, k, x)
            return x
        raise AttributeError(k)

    def row(self, day):
        """Phiên đầu tiên từ ngày day, viết dạng 20150101."""
        return int(np.searchsorted(self.dates, day))

    def liquid(self, least=RICH, n=20):
        """Giá trị khớp thật trung bình n phiên từ least đồng. Phiên không khớp tính là 0."""
        v = np.cumsum(np.vstack([np.zeros((1, self.N)), np.nan_to_num(self.VAL)]).astype(np.float64), 0)
        out = np.zeros((self.T, self.N), bool)
        out[n - 1:] = (v[n:] - v[:-n]) / n >= least
        return out


def step2_open(reason):
    """Mở kỳ giữ kín đúng một lần ở bước 2. Ghi lý do và thời điểm để ai cũng kiểm tra được."""
    from datetime import datetime
    with open(Path(__file__).with_name("mo-ky-giu-kin.txt"), "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M} {reason}\n")
    p = Panel.__new__(Panel)
    p._load(99999999)
    return p


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    build()
