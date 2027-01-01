"""Phần 2: điểm nến 5 phiên. Ba câu hỏi: xếp hạng đúng tới đâu, giao dịch riêng nó có lãi không, và chờ điểm nến trên 70 mới mua có lợi không.

    python research/candle.py hoc that          huấn luyện cuốn chiếu
    python research/candle.py cham that         chấm xếp hạng và giao dịch riêng
    python research/candle.py cho that          chấm cách chờ điểm nến rồi mới mua các mã đầu bảng xếp hạng 20 phiên
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np

import rank      # đặt đường dẫn tới phần mềm và số luồng
import data
import feats
import sim
import stats
from core import candles

H = 5
AT = {k: i for i, k in enumerate(candles.FEATURES)}
BOX = data.HOME / "ket-qua" / "2"


def task(kind):
    """Như phần 1 nhưng nhãn 5 phiên và đặc trưng nến."""
    q = rank.Task(kind, H)
    q.K = np.load(data.HOME / "dac-trung" / kind / "K.npy", mmap_mode="r")
    return q


def learn(kind):
    q = task(kind)
    q.X = q.K
    todo = {"điểm nến (bản hiện tại)": (lambda X, y, Xt, seed: rank.gbm(X, y, Xt, 31, 400, seed=seed), 2), "nến, tuyến tính": (lambda X, y, Xt, seed: rank.ridge(*fix(X, y, Xt)), 1)}
    for name, (fit, seeds) in todo.items():
        if rank.have(kind, name) is None:
            rank.keep(kind, name, rank.walk(q, fit, h=H, seeds=seeds, say=name))


def fix(X, y, Xt):
    """Cho hồi quy tuyến tính: chặn hai đầu, chuẩn hóa bằng đoạn học, ô trống thành 0."""
    lo, hi = np.nanquantile(X[::20], (0.01, 0.99), 0)
    X, Xt = np.clip(X, lo, hi), np.clip(Xt, lo, hi)
    m, s = np.nanmean(X, 0), np.maximum(np.nanstd(X, 0), 1e-9)
    return np.nan_to_num((X - m) / s), y, np.nan_to_num((Xt - m) / s)


def points(q, name):
    """Điểm của các mốc đơn giản và các bản đã học."""
    X = lambda k: np.asarray(q.X[:, rank.AT[k]])
    simple = {"đảo chiều 1 phiên": lambda: -X("r1"), "đảo chiều 5 phiên": lambda: -X("r5"), "khối lượng đột biến": lambda: X("v_now"), "khối lượng cạn": lambda: -X("v_now"), "thanh khoản thấp": lambda: -X("value20"),
              "đảo chiều 1 và 5 phiên, dao động thấp": lambda: -X("r1") - X("r5") - X("vol20"), "bảng xếp hạng 20 phiên": lambda: rank.points(q, rank.lead(q.kind))}
    return simple[name]().astype(np.float32) if name in simple else rank.have(q.kind, name)


NAMES = ("điểm nến (bản hiện tại)", "nến, tuyến tính", "đảo chiều 1 phiên", "đảo chiều 5 phiên", "khối lượng đột biến", "khối lượng cạn", "thanh khoản thấp", "đảo chiều 1 và 5 phiên, dao động thấp", "bảng xếp hạng 20 phiên")


def judge(kind):
    """Xếp hạng 5 phiên và giao dịch riêng: giữ 10% đứng đầu, đổi mỗi 5 phiên."""
    q = task(kind)
    J = rank.Judge(q)
    free = sim.Market(q.P, flat_cost=0.0)
    ew = J.run(sim.everything(J.ok), every=H)
    print(f"mọi mã, đổi mỗi 5 phiên: {stats.measure(*ew[:3], years=J.years)}")
    print(f"mọi mã, đổi mỗi 20 phiên: {stats.measure(*J.all[:3], years=J.years)}")
    out, D, ics = {}, [], []
    for name in NAMES:
        s = points(q, name)
        if s is None:
            continue
        S = J.table(s)
        ic = J.ic(s)
        net = J.run(sim.top(S, J.ok, share=0.1), every=H)
        gross = sim.simulate(free, sim.top(S, J.ok, share=0.1), J.a, J.b, every=H)
        g = stats.growth(net[0]) - J.base
        a, b = stats.measure(*net[:3], years=J.years), stats.measure(*gross[:3], years=J.years)
        y = q.P.dates[J.a:J.b] // 10000
        out[name] = {"ic": float(np.nanmean(ic)), "ic_nam": {int(k): round(float(np.nanmean(ic[y == k])), 3) for k in np.unique(y)}, "rong": a, "gop": b, "hon": float(g.mean() * stats.YEAR)}
        D.append(g)
        ics.append(ic)
        stats.note("2 giao dịch riêng", name, ic=out[name]["ic"], lai_truoc_phi=b["lai"], lai_sau_phi=a["lai"], sut=a["sut"], vong_quay=a["vong_quay"])
        c = stats.mean_ci(ic)
        print(f"{name:40s} IC {c['tb']:.3f} [{c['thap']:.3f}, {c['cao']:.3f}] | trước phí {b['lai'] * 100:6.1f}% sau phí {a['lai'] * 100:6.1f}% sụt {a['sut'] * 100:4.0f}% quay {a['vong_quay']:5.1f} vòng mỗi năm | {out[name]['ic_nam']}", flush=True)
    print("\nHơn rổ mọi mã (đổi mỗi 20 phiên), sau phí:")
    for r in stats.versus(np.stack(D, 1), list(out), scale=stats.YEAR):
        print(f"{r['ten']:40s} {r['hon'] * 100:+6.1f}% [{r['thap'] * 100:+6.1f}, {r['cao'] * 100:+6.1f}] p cả bộ {r['p_nhieu']:.3f}")
    BOX.mkdir(parents=True, exist_ok=True)
    np.savez(BOX / f"rieng-{kind}.npz", D=np.stack(D, 1), ics=np.stack(ics, 1), so=json.dumps(out, ensure_ascii=False))


def wait(kind):
    """Mua các mã đầu bảng 20 phiên: mua ngay, hay chờ điểm nến lên trên 70 (trong bảng cả thị trường ngày ấy)."""
    q = rank.Task(kind)
    J = rank.Judge(q)
    S, N = J.table(rank.points(q, rank.lead(kind))), J.table(feats.dayrank(rank.have(kind, "điểm nến (bản hiện tại)"), q.day))
    rng = np.random.default_rng(4)
    mark = {"chờ điểm nến trên 70, tối đa 10 phiên": (N > 0.2, 10), "chờ điểm nến trên 70 tới kỳ đổi sau": (N > 0.2, 19), "chờ điểm nến trên 50, tối đa 5 phiên": (N > 0.0, 5), "chờ ngẫu nhiên 30% số phiên, tối đa 10 phiên": (rng.random(N.shape) < 0.3, 10)}
    now = {k: J.run(sim.top(S, J.ok, **v)) for k, v in (("top10", {"k": 10}), ("nhom", {"share": 0.1}))}
    base = {k: stats.growth(v[0]) for k, v in now.items()}
    for k, v in now.items():
        print("mua ngay", k, stats.measure(*v[:3], years=J.years))
    D, names = [], []
    for name, (gate, n) in mark.items():
        for k, v in (("nhom", {"share": 0.1}), ("top10", {"k": 10})):
            r = J.run(sim.top(S, J.ok, **v), gate=gate, wait=n)
            m, g = stats.measure(*r[:3], years=J.years), stats.growth(r[0]) - base[k]
            stats.note("2 chọn lúc mua", f"{name} ({k})", hon_mua_ngay=g.mean() * stats.YEAR, lai=m["lai"], sut=m["sut"], co_phieu=m["co_phieu"])
            D.append(g)
            names.append(f"{name} ({k})")
            print(names[-1], m, flush=True)
    # cộng thẳng điểm nến vào bảng xếp hạng
    for w in (0.25, 0.5, 1.0):
        A = J.table(feats.dayrank(rank.points(q, rank.lead(kind)), q.day)) + w * N
        for k, v in (("nhom", {"share": 0.1}), ("top10", {"k": 10})):
            r = J.run(sim.top(A, J.ok, **v))
            m, g = stats.measure(*r[:3], years=J.years), stats.growth(r[0]) - base[k]
            names.append(f"cộng {w} lần điểm nến vào bảng xếp hạng ({k})")
            stats.note("2 chọn lúc mua", names[-1], hon_mua_ngay=g.mean() * stats.YEAR, lai=m["lai"], sut=m["sut"], co_phieu=m["co_phieu"])
            D.append(g)
            print(names[-1], m, flush=True)
    print("\nHơn cách mua ngay, lãi kép mỗi năm sau phí:")
    for r in stats.versus(np.stack(D, 1), names, scale=stats.YEAR):
        print(f"{r['ten']:62s} {r['hon'] * 100:+6.1f}% [{r['thap'] * 100:+6.1f}, {r['cao'] * 100:+6.1f}] p một {r['p_mot']:.3f} p cả bộ {r['p_nhieu']:.3f}")
    BOX.mkdir(parents=True, exist_ok=True)
    np.savez(BOX / f"cho-{kind}.npz", D=np.stack(D, 1), names=np.array(names))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    began = time.time()
    {"hoc": learn, "cham": judge, "cho": wait}[sys.argv[1]](sys.argv[2])
    print(f"{time.time() - began:.0f} giây")
