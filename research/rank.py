"""Phần 1: xếp hạng 20 phiên. Huấn luyện lại từng năm, chấm bằng danh mục mô phỏng.

    python research/rank.py cay viet20 rand20 ...     huấn luyện cuốn chiếu, cất điểm từng dòng
    python research/rank.py cham                      chấm mọi bản đã có điểm

Điểm của mỗi bản là một mảng theo dòng của bảng dài trong feats.py, chỉ có giá trị ở các năm kiểm tra.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("NUMBA_NUM_THREADS", "8")
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "server"), str(Path(__file__).resolve().parent)]
import numpy as np  # noqa: E402

import data  # noqa: E402
import feats  # noqa: E402
import sim  # noqa: E402
import stats  # noqa: E402
from core.ml import features as F  # noqa: E402

YEARS = tuple(range(2015, 2026))
JOBS = int(os.environ.get("SO_LUONG", "10"))
AT = {k: i for i, k in enumerate(F.STOCK + F.MARKET)}
SCORES = data.HOME / "diem"
TRADE = 5e9      # chỉ mua mã từ 5 tỷ đồng mỗi phiên


class Task:
    """Bảng dài, nhãn và cách chia năm. Mỗi năm học tới phiên cách đầu năm 2h phiên."""

    def __init__(self, kind="that", h=20):
        self.P, self.kind, self.h = data.Panel(), kind, h
        D = feats.load(kind)
        self.rows, self.day, self.X, self.group = D["rows"], D["day"], D["X"], D["group"]
        self.t, self.j = self.rows[:, 0], self.rows[:, 1]
        self.ret = feats.forward(self.P, h)[self.t, self.j]
        self.y = feats.dayrank(self.ret, self.day)

    def split(self, year, h=None, gap=None, span=None):
        """(dòng học, dòng kiểm tra) dạng khoảng. span: số năm học gần nhất, bỏ trống là học hết."""
        h = h or self.h
        s0, s1 = self.P.row(year * 10000 + 101), self.P.row(year * 10000 + 10101)
        last = s0 - (2 * h if gap is None else gap)
        first = 0 if span is None else self.P.row((year - span) * 10000 + 101)
        return slice(self.day[first], self.day[max(last, 0) + 1]), slice(self.day[s0], self.day[min(s1, self.P.T)])


# ---------- mô hình ----------
# Số lá, số cây, độ sâu đọc từ trọng số đi kèm phần mềm. Tốc độ học suy ra từ biên độ lá: khoảng 0,03 và 0,02 cho cây ngẫu nhiên.
# Số mẫu tối thiểu mỗi lá và tỷ lệ lấy mẫu không để lại dấu vết trong trọng số nên là lựa chọn của bản làm lại này.

def gbm(X, y, Xt, leaves=15, rounds=300, extra=False, rate=0.03, seed=0, least=500, frac=0.5, bag=0.5, weight=None, jobs=JOBS):
    import lightgbm as lgb
    p = dict(objective="regression", num_leaves=leaves, learning_rate=rate, extra_trees=extra, min_data_in_leaf=least, feature_fraction=frac, bagging_fraction=bag, bagging_freq=5, force_col_wise=True, lambda_l2=1.0, max_bin=63, seed=seed, num_threads=jobs, verbosity=-1)
    m = lgb.train(p, lgb.Dataset(X, y, weight=weight, params={"max_bin": 63, "verbosity": -1}), rounds)
    return m.predict(Xt, num_threads=jobs), m


def cat(X, y, Xt, rounds=500, depth=6, rate=0.03, seed=0, jobs=JOBS):
    from catboost import CatBoostRegressor
    m = CatBoostRegressor(iterations=rounds, depth=depth, learning_rate=rate, l2_leaf_reg=10, random_seed=seed, thread_count=jobs, verbose=False, border_count=63, allow_writing_files=False, task_type="GPU", devices="0", gpu_ram_part=0.4)
    m.fit(X, y)
    return m.predict(Xt), m


def ridge(X, y, Xt, k=2000.0):
    """Hồi quy tuyến tính có kéo về 0. Đặc trưng đã xếp hạng nên không cần chuẩn hóa."""
    X = np.asarray(X, np.float64)
    w = np.linalg.solve(X.T @ X + k * np.eye(X.shape[1]), X.T @ np.asarray(y, np.float64))
    return np.asarray(Xt, np.float64) @ w, w


def walk(task, fit, cols=None, label=None, h=None, span=None, only=None, years=YEARS, seeds=1, say=None):
    """Huấn luyện từng năm rồi ghép điểm các năm kiểm tra. fit(X, y, Xt, seed=...) trả về (điểm, mô hình)."""
    out = np.full(len(task.t), np.nan, np.float32)
    y = task.y if label is None else label
    for year in years:
        began = time.time()
        a, b = task.split(year, h, span=span)
        X, v = np.asarray(task.X[a]), y[a]
        ok = np.isfinite(v)
        if only is not None:
            ok &= only[a]
        X, Xt = X[ok], np.asarray(task.X[b])
        if cols is not None:
            X, Xt = X[:, cols], Xt[:, cols]
        out[b] = np.mean([fit(X, v[ok], Xt, seed=s)[0] for s in range(seeds)], 0)
        if say:
            print(f"{say} {year}: học {int(ok.sum())} dòng, {time.time() - began:.0f} giây", flush=True)
    return out


def keep(kind, name, score):
    p = SCORES / kind
    p.mkdir(parents=True, exist_ok=True)
    np.save(p / f"{name}.npy", score.astype(np.float32))


def have(kind, name):
    p = SCORES / kind / f"{name}.npy"
    return np.load(p) if p.exists() else None


# ---------- mốc đơn giản ----------

SIMPLE = {
    "đà 12 tháng bỏ tháng cuối": ((1, "mom12_1"),), "đà 6 tháng": ((1, "r120"),), "đà 3 tháng": ((1, "r60"),), "đảo chiều 5 phiên": ((-1, "r5"),), "đảo chiều 20 phiên": ((-1, "r20"),),
    "dao động thấp": ((-1, "vol60"),), "gần đỉnh 52 tuần": ((1, "high250"),), "thanh khoản thấp": ((-1, "value20"),),
    "đà 12 tháng và dao động thấp": ((1, "mom12_1"), (-1, "vol60")), "gần đỉnh và dao động thấp": ((1, "high250"), (-1, "vol60")),
    "đà, gần đỉnh, dao động thấp": ((1, "mom12_1"), (1, "high250"), (-1, "vol60"))}


def simple(task, name):
    return np.sum([s * np.asarray(task.X[:, AT[k]]) for s, k in SIMPLE[name]], 0).astype(np.float32)


# ---------- chấm ----------

class Judge:
    """Chấm mọi bản trên cùng một thị trường mô phỏng, cùng các năm 2015 đến 2025."""

    def __init__(self, task, start=20150101, end=None, trade=TRADE, market=None):
        P = task.P
        self.task, self.a, self.b = task, P.row(start), P.T if end is None else P.row(end)
        self.M = market or sim.Market(P)
        self.ok = np.zeros((P.T, P.N), bool)
        self.ok[task.t, task.j] = True
        self.ok &= P.liquid(trade)
        self.years = (self.b - self.a) / stats.YEAR
        self.ics = feats.dayrank(task.ret, task.day)
        self.all = self.run(sim.everything(self.ok))
        self.base = stats.growth(self.all[0])

    def run(self, picks, **more):
        return sim.simulate(self.M, picks, self.a, self.b, **more)

    def table(self, score):
        S = np.full((self.task.P.T, self.task.P.N), np.nan, np.float32)
        S[self.task.t, self.task.j] = score
        return S

    def ic(self, score):
        return stats.daily_ic(feats.dayrank(score, self.task.day), self.ics, self.task.day)[self.a:self.b]

    def judge(self, name, score, part="1", log=True, every=20):
        S = self.table(score)
        ten, dec = self.run(sim.top(S, self.ok, k=10), every=every), self.run(sim.top(S, self.ok, share=0.1), every=every)
        g, i = stats.growth(dec[0]), self.ic(score)
        out = {"ten": name, "tang": g, "ic_ngay": i, "nav10": ten[0], "navd": dec[0], "ic": float(np.nanmean(i)), "top10": stats.measure(*ten[:3], years=self.years), "nhom": stats.measure(*dec[:3], years=self.years),
               "hon": float((g - self.base).mean() * stats.YEAR)}
        if log:
            stats.note(part, name, ic=out["ic"], hon_moi_ma=out["hon"], lai_nhom=out["nhom"]["lai"], sut_nhom=out["nhom"]["sut"], lai_top10=out["top10"]["lai"], sharpe_top10=out["top10"]["sharpe"], sut_top10=out["top10"]["sut"])
        return out


def show(rows):
    print(f"{'bản':34s} {'IC':>6s} {'hơn mọi mã':>10s} | {'nhóm 10%':>8s} {'Sharpe':>6s} {'sụt':>6s} {'quay':>5s} | {'Top 10':>7s} {'Sharpe':>6s} {'sụt':>6s} {'lệch lịch':>13s}")
    for r in rows:
        a, b = r["nhom"], r["top10"]
        print(f"{r['ten'][:34]:34s} {r['ic']:6.3f} {r['hon'] * 100:9.1f}% | {a['lai'] * 100:7.1f}% {a['sharpe']:6.2f} {a['sut'] * 100:5.0f}% {a['vong_quay']:5.1f} | {b['lai'] * 100:6.1f}% {b['sharpe']:6.2f} {b['sut'] * 100:5.0f}% {b['lai_thap'] * 100:5.0f}..{b['lai_cao'] * 100:4.0f}%")


# ---------- các bản có huấn luyện ----------

N = len(F.STOCK)
ONE = list(range(N))                    # chỉ đặc trưng của từng mã, bỏ tám biến chung của thị trường
LIGHT = [AT[k] for k in ("r5", "r20", "mom12_1", "high250", "vol60", "max20", "value20", "illiq", "flow20", "v_trend", "ind_gap", "beta")]


def fit_viet(**k):
    return lambda X, y, Xt, seed: gbm(X, y, Xt, 15, 300, seed=seed, **k)


def fit_rand(**k):
    return lambda X, y, Xt, seed: gbm(X, y, Xt, 31, 300, extra=True, rate=0.02, seed=seed, **k)


def label(task, h, by=None):
    """Nhãn khác: tầm nhìn h phiên, hoặc lãi chia cho mức dao động của mã."""
    r = feats.forward(task.P, h)[task.t, task.j]
    if by is not None:
        r = r / np.maximum(by, 0.004)
    return feats.dayrank(r, task.day)


def raw(task, name):
    D = np.load(data.HOME / "dac-trung" / task.kind / "raw.npy", mmap_mode="r")
    return np.asarray(D[:, F.STOCK.index(name)])


TRAIN = {
    # thiết kế hiện tại, phần học được từ dữ liệu Việt Nam
    "viet20": lambda q: walk(q, fit_viet(), seeds=2, say="viet20"),
    "rand20": lambda q: walk(q, fit_rand(), seeds=2, say="rand20"),
    "cat20": lambda q: walk(q, lambda X, y, Xt, seed: cat(X, y, Xt, seed=seed), cols=ONE, say="cat20"),
    # ý tưởng rẻ
    "tuyến tính": lambda q: walk(q, lambda X, y, Xt, seed: ridge(X, y, Xt), cols=ONE),
    "tuyến tính 12 đặc trưng": lambda q: walk(q, lambda X, y, Xt, seed: ridge(X, y, Xt), cols=LIGHT),
    "viet20 bỏ biến thị trường": lambda q: walk(q, fit_viet(), cols=ONE, say="không biến thị trường"),
    "rand20 bỏ biến thị trường": lambda q: walk(q, fit_rand(), cols=ONE, say="rand không biến thị trường"),
    "viet20 nhãn 60 phiên": lambda q: walk(q, fit_viet(), label=label(q, 60), h=60, say="nhãn 60"),
    "viet20 nhãn chia dao động": lambda q: walk(q, fit_viet(), label=label(q, 20, raw(q, "vol60")), say="nhãn chia dao động"),
    "viet20 học 6 năm gần nhất": lambda q: walk(q, fit_viet(), span=6, say="6 năm"),
    "viet20 chỉ học mã còn niêm yết": lambda q: walk(q, fit_viet(), only=q.P.alive[q.j], say="chỉ mã còn"),
    "viet20 chỉ học mã từ 5 tỷ": lambda q: walk(q, fit_viet(), only=q.P.liquid(TRADE)[q.t, q.j], say="chỉ mã 5 tỷ"),
}


def main(args):
    if args[0] == "cay":
        kind = args[1]
        q = Task(kind)
        for name in args[2:]:
            if have(kind, name) is None:
                began = time.time()
                keep(kind, name, TRAIN[name](q))
                print(f"xong {name} trong {time.time() - began:.0f} giây", flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
