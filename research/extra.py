"""Thêm bản cho phần 1 từ những nguồn ngoài bảng đặc trưng: điểm kỹ thuật của phần mềm, khối ngoại, cây đi kèm phần mềm.

    python research/extra.py ky-thuat that      chấm điểm kỹ thuật (signals.py) cho mọi mã, mọi phiên
    python research/extra.py ngoai that         khối ngoại mua ròng 5 và 20 phiên, có từ 30/8/2018
    python research/extra.py trao that          học với nhãn bị tráo: phép đo không rò rỉ thì điểm phải vô dụng
    python research/extra.py cham-tre that      mua chậm thêm 1, 2, 5 phiên: kết quả thật thì không được sụp
    python research/extra.py asia that          cây asia20 đi kèm phần mềm, chỉ học bằng cổ phiếu Trung Quốc tới 2026: không hoàn toàn sạch
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

import rank      # đặt đường dẫn tới phần mềm và số luồng
import data
import fans
import feats
import sim
import stats
from core import signals


def technical(kind):
    """Điểm −100 đến 100 của signals.py. Mã nào chưa đủ 210 phiên thì trống."""
    q = rank.Task(kind)
    P = q.P
    d, c, *_ = fans.index_series()
    reg = signals.regime({"d": d.tolist(), "c": c.tolist()})
    S, began = np.full((P.T, P.N), np.nan, np.float32), time.time()
    for j in range(P.N):
        p = np.where(np.isfinite(P.C[:, j]))[0]
        if len(p) < signals.WARMUP + 5:
            continue
        bars = {"d": P.dates[p].tolist(), **{k: x[p, j].astype(float).tolist() for k, x in (("o", P.O), ("h", P.H), ("l", P.L), ("c", P.C), ("v", P.V))}}
        got = signals.scores(bars, signals.indicators(bars), reg)
        S[p, j] = [np.nan if v is None else v for v in got]
    rank.keep(kind, "điểm kỹ thuật", S[q.t, q.j])
    print(f"điểm kỹ thuật: {np.isfinite(S[q.t, q.j]).mean():.3f} số dòng có điểm, {time.time() - began:.0f} giây")


def foreign(kind):
    """Mua ròng của khối ngoại chia cho giá trị khớp. Trước 9/2018 nguồn không có."""
    q = rank.Task(kind)
    P = q.P
    N = np.full((P.T, P.N), np.nan)
    for j, s in enumerate(P.names):
        f = data.HOME / "gia" / "ngoai" / f"{s}.npz"
        if f.exists():
            with np.load(f) as z:
                at = np.searchsorted(P.dates, z["d"])
                ok = (at < P.T) & (P.dates[np.minimum(at, P.T - 1)] == z["d"])
                N[at[ok], j] = z["buyVal"][ok] - z["sellVal"][ok]
    first = P.row(20180901)
    print("số mã có dữ liệu mỗi phiên:", int(np.isfinite(N[first:]).sum(1).mean()))
    n, v = (np.cumsum(np.vstack([np.zeros((1, P.N)), np.nan_to_num(x).astype(float)]), 0) for x in (N, P.VAL))
    for days in (5, 20):
        X = np.full((P.T, P.N), np.nan, np.float32)
        X[days - 1:] = (n[days:] - n[:-days]) / np.maximum(v[days:] - v[:-days], 1e6)
        X[:first + days] = np.nan
        x = X[q.t, q.j]
        day = feats.dayrank(q.ret, q.day)
        for a, b in ((20190101, 20260101), (20190101, 20220101), (20220101, 20260101)):
            i, j = P.row(a), P.row(b) if b < 20260101 else P.T
            ic = stats.daily_ic(feats.dayrank(x, q.day), day, q.day)[i:j]
            m = stats.mean_ci(ic)
            print(f"khối ngoại {days} phiên, {a // 10000}-{(b - 1) // 10000}: IC {m['tb']:.4f} [{m['thap']:.4f}, {m['cao']:.4f}]")
        J = rank.Judge(q, start=20190101)
        J.base = stats.growth(J.all[0])
        for name, sc in ((f"khối ngoại mua ròng {days} phiên", x), (f"khối ngoại bán ròng {days} phiên", -x), (f"ba loại cây cộng khối ngoại {days} phiên", feats.dayrank(rank.points(q, "ba loại cây"), q.day) + 0.25 * np.nan_to_num(feats.dayrank(x, q.day))), ("ba loại cây, cùng kỳ", rank.points(q, "ba loại cây"))):
            r = J.judge(name, sc, part="1 từ 2019")
            v2 = stats.versus((r["tang"] - J.base)[:, None], [name], scale=stats.YEAR)[0]
            print(f"  {name}: IC {r['ic']:.4f}, nhóm 10% hơn mọi mã {v2['hon'] * 100:+.1f}% [{v2['thap'] * 100:+.1f}, {v2['cao'] * 100:+.1f}], Top 10 {r['top10']['lai'] * 100:.1f}%")


def shuffled(kind, seeds=2):
    """Học đúng như viet20 nhưng nhãn bị tráo giữa các mã trong cùng phiên. Mọi thứ khác giữ nguyên, nên IC khác 0 rõ rệt nghĩa là có rò rỉ."""
    q = rank.Task(kind)
    J, out = rank.Judge(q), []
    for s in range(seeds):
        rng, y = np.random.default_rng(100 + s), q.y.copy()
        for a, b in zip(q.day[:-1], q.day[1:]):
            y[a:b] = y[a + rng.permutation(b - a)]
        score = rank.walk(q, rank.fit_viet(), label=y)
        out.append(J.judge(f"nhãn bị tráo, lần {s + 1}", score, part="kiểm tra rò rỉ"))
        ic = stats.mean_ci(out[-1]["ic_ngay"])
        print(f"nhãn bị tráo, lần {s + 1}: IC {ic['tb']:+.4f} [{ic['thap']:+.4f}, {ic['cao']:+.4f}], nhóm 10% hơn mọi mã {out[-1]['hon'] * 100:+.1f}% mỗi năm", flush=True)


def late(kind, name=None):
    """Cùng danh sách nhưng mua bán chậm thêm vài phiên. Lợi thế chỉ có ở đúng một phiên là dấu hiệu của rò rỉ hoặc của giá không mua được."""
    q = rank.Task(kind)
    J, name = rank.Judge(q), name or rank.lead(kind)
    S = J.table(rank.points(q, name))
    for wait in (0, 1, 2, 5):
        L = np.full_like(S, np.nan)
        L[wait:] = S[:len(S) - wait]
        r = {k: J.run(sim.top(L, J.ok, **n)) for k, n in (("Top 10", {"k": 10}), ("nhóm 10%", {"share": 0.1}))}
        m = {k: stats.measure(*v[:3], years=J.years) for k, v in r.items()}
        over = float((stats.growth(r["nhóm 10%"][0]) - J.base).mean() * stats.YEAR)
        stats.note("kiểm tra rò rỉ", f"{name}, chậm {wait} phiên", hon_moi_ma=over, lai_top10=m["Top 10"]["lai"], sut_top10=m["Top 10"]["sut"])
        print(f"{name}, chậm {wait} phiên: nhóm 10% hơn mọi mã {over * 100:+.1f}% mỗi năm, Top 10 {m['Top 10']['lai'] * 100:.1f}% sụt {m['Top 10']['sut'] * 100:.0f}%", flush=True)


def asia(kind):
    from core.ml.trees import Trees
    root = Path(__file__).resolve().parents[1] / "server/core/ml"
    q = rank.Task(kind)
    with np.load(root / "mo-hinh.npz") as z:
        trees = [Trees({k: z[f"asia20.{i}|{k}"] for k in "ftlrv"}) for i in range(2)]
    a = q.day[q.P.row(20150101)]
    out = np.full(len(q.t), np.nan, np.float32)
    X = np.asarray(q.X[a:])
    for k in range(0, len(X), 100_000):
        out[a + k:a + k + 100_000] = np.mean([t(X[k:k + 100_000]) for t in trees], 0)
    rank.keep(kind, "asia20 đi kèm (không hoàn toàn sạch)", out)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"ky-thuat": technical, "ngoai": foreign, "asia": asia, "trao": shuffled, "cham-tre": late}[sys.argv[1]](sys.argv[2])
