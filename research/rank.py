"""Phần 1: xếp hạng 20 phiên. Huấn luyện lại từng năm, chấm bằng danh mục mô phỏng.

    python research/rank.py cay that viet20 rand20 ...     huấn luyện cuốn chiếu, cất điểm từng dòng
    python research/rank.py cham that [tên ...]            chấm danh mục các bản đã có điểm, mỗi bản một file kết quả
    python research/rank.py bang that                      in bảng so sánh, đã trừ phần may do thử nhiều
    python research/rank.py so that "mốc" ["bản" ...]      so từng bản với một mốc, kèm Sharpe, mức sụt và lãi từng năm

Điểm của mỗi bản là một mảng theo dòng của bảng dài trong feats.py, chỉ có giá trị ở các năm kiểm tra.
"""
from __future__ import annotations

import json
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


def order(X, y, Xt, t, leaves=15, rounds=300, rate=0.03, seed=0, jobs=JOBS):
    """Cây học thẳng thứ tự trong phiên (lambdarank), chú trọng nhóm đầu bảng. Nhãn là năm bậc theo hạng."""
    import lightgbm as lgb
    p = dict(objective="lambdarank", num_leaves=leaves, learning_rate=rate, min_data_in_leaf=500, feature_fraction=0.5, force_col_wise=True, lambda_l2=1.0, max_bin=63, seed=seed, num_threads=jobs, verbosity=-1, label_gain=[0, 1, 3, 7, 15], lambdarank_truncation_level=40)
    step = np.clip(((y + 0.5) * 5).astype(int), 0, 4)
    m = lgb.train(p, lgb.Dataset(X, step, group=np.unique(t, return_counts=True)[1], params={"max_bin": 63, "verbosity": -1}), rounds)
    return m.predict(Xt, num_threads=jobs), m


def walk(task, fit, cols=None, label=None, h=None, span=None, only=None, years=YEARS, seeds=1, say=None, days=False):
    """Huấn luyện từng năm rồi ghép điểm các năm kiểm tra. fit(X, y, Xt, seed=...) trả về (điểm, mô hình). days: đưa thêm số phiên t của từng dòng học."""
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
        more = {"t": task.t[a][ok]} if days else {}
        out[b] = np.mean([fit(X, v[ok], Xt, seed=s, **more)[0] for s in range(seeds)], 0)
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


# ---------- gộp nhiều bản ----------

OTHER = ("điểm kỹ thuật", "asia20 đi kèm (không hoàn toàn sạch)", "transformer bỏ biến thị trường", "transformer nhỏ")      # xem extra.py và net_train.py
TREES, NETS, SMALL = ("viet20", "rand20", "cat20"), ("form20", "form60", "form5"), ("form20 nhỏ", "form60 nhỏ", "form5 nhỏ")
MIX = {      # gộp như phần mềm: xếp hạng từng bản trong ngày rồi cộng đều
    "ba loại cây": TREES, "ba đầu ra transformer": NETS, "thiết kế hiện tại, học lại": NETS + TREES, "thiết kế hiện tại, transformer nhỏ hơn": SMALL + TREES,
    "đủ bảy thành phần, kể cả cây học từ Trung Quốc": NETS + TREES + ("asia20 đi kèm (không hoàn toàn sạch)",),
    "transformer và tuyến tính": NETS + ("tuyến tính",), "cây và tuyến tính": TREES + ("tuyến tính",),
    "cây không biến thị trường": ("viet20 bỏ biến thị trường", "rand20 bỏ biến thị trường", "cat20"),
    "cây cộng gần đỉnh và dao động thấp": TREES + ("gần đỉnh và dao động thấp",) * 3, "cây cộng một nửa gần đỉnh và dao động thấp": TREES * 2 + ("gần đỉnh và dao động thấp",) * 3,
    "thiết kế hiện tại cộng gần đỉnh và dao động thấp": NETS + TREES + ("gần đỉnh và dao động thấp",) * 6, "transformer nhỏ cộng gần đỉnh và dao động thấp": SMALL + ("gần đỉnh và dao động thấp",) * 3,
    "cây nhiều nhãn": ("viet20", "rand20", "cat20", "viet20 nhãn 60 phiên", "viet20 nhãn chia dao động")}


def points(task, name):
    """Điểm của một bản theo tên: mốc đơn giản, bản đã huấn luyện, hoặc bản gộp."""
    if name in SIMPLE:
        return simple(task, name)
    if name in MIX:
        return np.sum([feats.dayrank(points(task, k), task.day) for k in MIX[name]], 0)
    x = have(task.kind, name)
    if x is None:
        raise SystemExit(f"chưa có điểm của {name}")
    return x


def smooth(task, score, n):
    """Trung bình điểm n phiên gần nhất của từng mã, phiên nào không được chấm thì bỏ qua."""
    S, ok = np.zeros((task.P.T, task.P.N), np.float32), np.zeros((task.P.T, task.P.N), np.float32)
    v = np.isfinite(score)
    S[task.t[v], task.j[v]], ok[task.t[v], task.j[v]] = score[v], 1
    a, b = (np.cumsum(np.vstack([np.zeros((1, task.P.N)), x]), 0) for x in (S, ok))
    lo = np.maximum(np.arange(task.P.T) + 1 - n, 0)
    out = (a[1:] - a[lo]) / np.maximum(b[1:] - b[lo], 1)
    return np.where(v, out[task.t, task.j], np.nan).astype(np.float32)


def sticky(score, ok, k=None, share=0.1, stay=0.3, every=20, least=5):
    """Mã đang giữ chỉ bị thay khi rớt khỏi nhóm stay đứng đầu. Mỗi lịch đổi danh mục nhớ danh sách của riêng nó."""
    memo = {}

    def picks(t):
        j = np.where(ok[t] & np.isfinite(score[t]))[0]
        j = j[np.argsort(-score[t, j], kind="stable")]
        n = k or max(least, int(round(len(j) * share)))
        old = memo.get(t - every)
        if old is not None:
            safe = set(j[:max(n, int(round(len(j) * stay)))].tolist())
            kept = [x for x in old if x in safe][:n]
            j = np.array(kept + [x for x in j.tolist() if x not in set(kept)][:n - len(kept)], np.int64)
        memo[t] = j[:n].tolist()
        return j[:n], np.full(min(n, len(j)), 1.0 / max(n, 1))
    return picks


# ---------- chấm ----------

class Judge:
    """Chấm mọi bản trên cùng một thị trường mô phỏng, cùng các năm 2015 đến 2025."""

    def __init__(self, task, start=20150101, end=None, trade=TRADE, market=None):
        P = task.P
        self.task, self.a, self.b = task, P.row(start) + 1, P.T if end is None else P.row(end)      # quyết ở phiên đầu của kỳ kiểm tra, khớp ở phiên sau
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

    def judge(self, name, score, part="1", log=True, every=20, stay=None, ok=None):
        S, ok = self.table(score), self.ok if ok is None else self.ok & ok
        pick = (lambda **n: sim.top(S, ok, **n)) if stay is None else (lambda **n: sticky(S, ok, stay=stay, every=every, **n))
        ten, dec = self.run(pick(k=10), every=every), self.run(pick(share=0.1), every=every)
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
    "viet20 cây lớn gấp bốn": lambda q: walk(q, lambda X, y, Xt, seed: gbm(X, y, Xt, 63, 600, seed=seed, least=200), seeds=2, say="cây lớn"),
    "viet20 học thứ tự": lambda q: walk(q, lambda X, y, Xt, seed, t: order(X, y, Xt, t, seed=seed), seeds=2, say="học thứ tự", days=True),
    "viet20 nặng về năm gần": lambda q: walk(q, lambda X, y, Xt, seed, t: gbm(X, y, Xt, 15, 300, seed=seed, weight=0.5 ** ((t.max() - t) / 750)), seeds=2, say="năm gần", days=True),
    "viet20 chỉ học mã từ 5 tỷ": lambda q: walk(q, fit_viet(), only=q.P.liquid(TRADE)[q.t, q.j], say="chỉ mã 5 tỷ"),
}


# ---------- chấm hàng loạt ----------

GO = {      # cách giữ và cách chọn khác nhau trên cùng một điểm: (bản lấy điểm, tùy chọn)
    "gộp, giữ tới khi rớt khỏi 30% đầu": {"stay": 0.3}, "gộp, giữ 40 phiên": {"every": 40}, "gộp, giữ 60 phiên": {"every": 60}, "gộp, đổi mỗi 10 phiên": {"every": 10},
    "gộp, trung bình điểm 5 phiên": {"smooth": 5}, "gộp, bỏ một phần ba dao động mạnh nhất": {"calm": True}, "gộp, giữ 40 phiên và rớt khỏi 30% mới bán": {"every": 40, "stay": 0.3}}


def box(kind):
    p = data.HOME / "ket-qua" / "1" / kind
    p.mkdir(parents=True, exist_ok=True)
    return p


def names(kind):
    """Mọi bản chấm được với những điểm đang có, theo thứ tự: mốc, từng bản, bản gộp, cách giữ."""
    got = {p.stem for p in (SCORES / kind).glob("*.npy")}
    mixes = [k for k, v in MIX.items() if set(v) <= got | set(SIMPLE)]
    return list(SIMPLE) + [k for k in [*TRAIN, *NETS, *OTHER] if k in got] + mixes + (list(GO) if lead(kind) in mixes else [])


def lead(kind):
    """Bản gộp dùng để thử các cách giữ: đủ sáu thành phần nếu đã có transformer."""
    return "thiết kế hiện tại, học lại" if (SCORES / kind / "form20.npy").exists() else "ba loại cây"


def judge_all(kind, want):
    """Chấm các bản chưa có kết quả. Mỗi bản ghi ngay một file nên dừng lúc nào cũng được."""
    todo = [k for k in (want or names(kind)) if not (box(kind) / f"{k}.npz").exists()]
    if not todo:
        return
    q = Task(kind)
    J = Judge(q)
    if not (box(kind) / "mọi mã.npz").exists():
        np.savez(box(kind) / "mọi mã.npz", tang=J.base, nav=J.all[0], so=json.dumps(stats.measure(*J.all[:3], years=J.years), ensure_ascii=False))
    for name in todo:
        began, o = time.time(), dict(GO.get(name, {}))
        score = points(q, lead(kind) if name in GO else name)
        if "smooth" in o:
            score = smooth(q, score, o.pop("smooth"))
        if o.pop("calm", False):
            calm = np.zeros((q.P.T, q.P.N), bool)
            calm[q.t, q.j] = np.asarray(q.X[:, AT["vol60"]]) < 1 / 6
            o["ok"] = calm
        r = J.judge(name, score, part="1" if kind == "that" else f"1 {kind}", **o)
        np.savez(box(kind) / f"{name}.npz", tang=r["tang"], ic=r["ic_ngay"], nav10=r["nav10"], navd=r["navd"], so=json.dumps({k: r[k] for k in ("ten", "ic", "hon", "nhom", "top10")}, ensure_ascii=False))
        print(f"{name}: hơn mọi mã {r['hon'] * 100:+.1f}% mỗi năm, IC {r['ic']:.3f}, {time.time() - began:.0f} giây", flush=True)


def results(kind):
    out = {}
    for name in names(kind):
        p = box(kind) / f"{name}.npz"
        if p.exists():
            with np.load(p) as z:
                out[name] = {**json.loads(str(z["so"])), "tang": z["tang"], "ic_ngay": z["ic"]}
    return out


def table(kind):
    R = results(kind)
    base = np.load(box(kind) / "mọi mã.npz")
    k = json.loads(str(base["so"]))
    print(f"{kind}: rổ mọi mã {k['lai'] * 100:.1f}% mỗi năm, Sharpe {k['sharpe']:.2f}, sụt {k['sut'] * 100:.0f}%, vòng quay {k['vong_quay']:.1f}")
    show(list(R.values()))
    v = stats.versus(np.stack([r["tang"] - base["tang"] for r in R.values()], 1), list(R), scale=stats.YEAR)
    print(f"\nHơn rổ mọi mã, lãi kép mỗi năm sau phí. Đã trừ phần may của {len(R)} bản:")
    for r in sorted(v, key=lambda r: -r["hon"]):
        print(f"{r['ten'][:46]:46s} {r['hon'] * 100:+6.1f}%  [{r['thap'] * 100:+5.1f}, {r['cao'] * 100:+5.1f}]  p một {r['p_mot']:.3f}  p cả bộ {r['p_nhieu']:.3f}  còn lại {r['con_lai'] * 100:+5.1f}%")


def sharpe_gap(a, b, block=stats.BLOCK, times=stats.TIMES):
    """Chênh lệch Sharpe giữa hai bản trên cùng các phiên bốc lại: (chênh, thấp, cao, xác suất a không hơn b)."""
    W = stats._counts(len(a), block, times)
    f = lambda x: (W @ x / len(x)) / np.sqrt(np.maximum(W @ (x * x) / len(x) - (W @ x / len(x)) ** 2, 1e-18)) * np.sqrt(stats.YEAR)
    d, now = f(a) - f(b), (a.mean() / a.std() - b.mean() / b.std()) * np.sqrt(stats.YEAR)
    return float(now), float(np.quantile(d, 0.05)), float(np.quantile(d, 0.95)), float(np.mean(d <= 0))


def against(kind, ref, want=()):
    """So từng bản với một mốc, trên nhóm 10% và Top 10: lãi, Sharpe, mức sụt, và từng năm."""
    R, P = results(kind), data.Panel()
    dates = P.dates[P.row(20150101) + 1:]
    nav = {k: {b: np.load(box(kind) / f"{k}.npz")[b] for b in ("navd", "nav10")} for k in [ref, *(want or [k for k in R if k != ref])]}
    print(f"Xếp hạng đúng hơn bao nhiêu so với “{ref}” (IC 20 phiên {R[ref]['ic']:.3f}):")
    others = [k for k in nav if k != ref]
    for r in stats.versus(np.stack([R[k]["ic_ngay"] - R[ref]["ic_ngay"] for k in others], 1), others):
        print(f"{r['ten'][:44]:44s} IC {R[r['ten']]['ic']:.3f}, hơn {r['hon']:+.3f} [{r['thap']:+.3f}, {r['cao']:+.3f}] p một {r['p_mot']:.3f} p cả bộ {r['p_nhieu']:.3f}")
    for b, label in (("navd", "nhóm 10%"), ("nav10", "Top 10")):
        G = {k: stats.growth(v[b]) for k, v in nav.items()}
        names = [k for k in nav if k != ref]
        print(f"\n{label}: mỗi bản so với “{ref}”")
        for r in sorted(stats.versus(np.stack([G[k] - G[ref] for k in names], 1), names, scale=stats.YEAR), key=lambda r: -r["hon"]):
            z = sharpe_gap(G[r["ten"]], G[ref])
            print(f"{r['ten'][:44]:44s} lãi {r['hon'] * 100:+5.1f}% [{r['thap'] * 100:+5.1f}, {r['cao'] * 100:+5.1f}] p một {r['p_mot']:.3f} p cả bộ {r['p_nhieu']:.3f} | Sharpe {z[0]:+.2f} [{z[1]:+.2f}, {z[2]:+.2f}] | sụt {R[r['ten']]['nhom' if b == 'navd' else 'top10']['sut'] * 100:.0f}% so với {R[ref]['nhom' if b == 'navd' else 'top10']['sut'] * 100:.0f}%")
    if want:
        print("\nLãi từng năm của Top 10:")
        for k, v in nav.items():
            print(f"{k[:44]:44s}", {y: f"{x * 100:.0f}%" for y, x in stats.by_year(v["nav10"], dates).items()})


def main(args):
    kind = args[1]
    if args[0] == "cay":
        q = Task(kind)
        for name in args[2:]:
            if have(kind, name) is None:
                began = time.time()
                keep(kind, name, TRAIN[name](q))
                print(f"xong {name} trong {time.time() - began:.0f} giây", flush=True)
    elif args[0] == "cham":
        judge_all(kind, args[2:])
    elif args[0] == "bang":
        table(kind)
    elif args[0] == "so":
        against(kind, args[2], args[3:])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
