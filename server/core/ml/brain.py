"""Phần nặng của bot học máy, chỉ nạp khi cần vì phải dùng numpy."""
from __future__ import annotations

import json

import numpy as np

from .. import fmt
from . import fan
from . import features as F
from . import trend
from .bot import BACK, GROUPS, MIN_VALUE
from .former import HORIZONS, Former
from .trees import Even, Trees

NETS = ("form20", "form60", "form5")      # ba đầu ra xếp hạng của transformer: 20, 60 và 5 phiên
KEEP = {"form5": 0, "form20": 1, "form60": 2}


class Brain:
    """Mọi mô hình đang chấm. Danh sách và thứ tự nằm trong hồ sơ, thêm bớt mô hình không phải sửa mã."""

    def __init__(self, path, profile):
        z = np.load(path)
        part = lambda p: {k.split("|", 1)[1]: z[k] for k in z.files if k.startswith(p + "|")}
        self.order, self.woods = tuple(profile["experts"]), profile["trees"]
        self.nets = [Former(part(f"form{i}")) for i in range(profile["nets"])]
        self.trees = {w: [(Even if k == "even" else Trees)(part(f"{w}.{i}")) for i in range(n)] for w, (k, n) in self.woods.items()}

    def raw(self, D, t, use, tab=None):
        """Điểm thô của từng mô hình cho các mã trong use ở phiên t, kèm mức dao động và phân vị của transformer."""
        S, M = D["S"][t - F.SEQ + 1:t + 1][:, use].transpose(1, 0, 2), D["M"][t - F.SEQ + 1:t + 1]
        X, n = D["X"][t - D["start"], use] if tab is None else tab, len(F.STOCK)
        got = [net(S, X[:, :n], X[0, n:], M, D["group"][use]) for net in self.nets]
        rank = np.mean([_z(r) for r, _ in got], 0)
        out = {k: rank[:, i] for k, i in KEEP.items()}
        out.update({w: np.mean([m(X) for m in ms], 0) for w, ms in self.trees.items()})
        return np.stack([out[k] for k in self.order], 1), rank[:, 3], np.mean([q for _, q in got], 0)

    def experts(self, D, t, use):
        """Điểm của từng mô hình đã xếp hạng trong ngày."""
        x, vol, q = self.raw(D, t, use)
        return F.rank(x.T).T, F.rank(vol[None])[0], q

    def reasons(self, D, t, use, w):
        """Bỏ thử từng nhóm đặc trưng, điểm tụt bao nhiêu là nhóm đó đang góp bấy nhiêu."""
        X = D["X"][t - D["start"], use]
        mix = lambda tab: _z(self.raw(D, t, use, tab)[0]) @ w / max(np.abs(w).sum(), 1e-9)
        full, out = mix(X), []
        for _, names in GROUPS:
            x = X.copy()
            x[:, [F.STOCK.index(n) for n in names]] = 0
            d = full - mix(x)
            out.append(d - d.mean())
        return np.stack(out, 1)


def _z(x):
    return (x - x.mean(0)) / np.maximum(x.std(0), 1e-6)


def weights(profile):
    return np.array([profile["weights"][k] for k in profile["experts"]])


def learn(profile, db, D, dates):
    """Cập nhật trọng số bằng các phiên sau ngày huấn luyện đã biết kết quả. Mỗi 20 phiên chồng nhau chỉ tính như một phiên độc lập."""
    w0, prior = weights(profile), profile["prior"]
    y, at = F.labels(D["O"], D["C"], 20), {d: i for i, d in enumerate(dates)}
    col, A, b, ics, each = {s: i for i, s in enumerate(D["names"])}, prior * np.array(profile["gram"]), 0, [], []
    for r in db.all("SELECT day, body FROM ml_day WHERE day > ? ORDER BY day", profile["trained_to"]):
        t = at.get(r["day"])
        if t is None or t + 20 >= len(dates):
            continue
        rows = json.loads(r["body"])
        s = [k for k in rows if k in col and len(rows[k]) == len(w0) and np.isfinite(y[t, col[k]])]
        if len(s) < 40:
            continue
        X, v = np.array([rows[k] for k in s]), F.rank(np.array([[y[t, col[k]] for k in s]]))[0]
        A, b = A + X.T @ X / len(s) / 20, b + X.T @ v / len(s) / 20
        p = X @ w0
        each.append([float(np.corrcoef(X[:, j], v)[0, 1]) for j in range(X.shape[1])])
        ics.append((r["day"], float(np.corrcoef(F.rank(p[None])[0], v)[0, 1]), float(np.mean(v[np.argsort(-p)[:10]] > 0))))
    w = np.linalg.solve(A, prior * np.array(profile["gram"]) @ w0 + b)
    w = np.maximum(w, 0)
    return (w / w.sum() * w0.sum() if w.sum() > 0 else w0), ics, {k: {"n": len(each), "ic": round(float(np.nanmean([x[j] for x in each])), 4)} for j, k in enumerate(profile["experts"])} if each else {}


def score(model, profile, bars, day, db, need):
    count = {}
    for b in bars.values():
        for d in b["d"]:
            count[d] = count.get(d, 0) + 1
    dates = [d for d in sorted(count) if count[d] >= max(10, 0.2 * len(bars)) and d <= day]
    start = max(F.WARM, len(dates) - BACK)
    D = F.build(dates, bars, profile["groups"], start, MIN_VALUE, set(profile["core"]))
    D["group"] = np.array([F.hash_group(profile["groups"].get(s)) for s in D["names"]])
    val = np.nan_to_num(D["val"])
    liq = np.stack([val[max(0, t - 19):t + 1].sum(0) / 20 for t in range(start, len(dates))]) * 1000
    ok = D["ok"] & (liq >= MIN_VALUE) & np.isfinite(D["C"][start:])
    db.run("CREATE TABLE IF NOT EXISTS ml_day(day TEXT PRIMARY KEY, body TEXT)")
    if db.get("ml.day.model") != profile["id"]:      # bản mới có mô hình khác nên điểm cũ không so được nữa
        db.run("DELETE FROM ml_day")
        db.put("ml.day.model", profile["id"])
    have = {r["day"] for r in db.all("SELECT day FROM ml_day")}
    last = len(dates) - 1
    for t in range(start, last + 1):
        if dates[t] in have or (t < last and dates[t] <= profile["trained_to"]):
            continue
        use = np.where(ok[t - start])[0]
        if len(use) >= 40:
            X = model.experts(D, t, use)[0]
            db.run("INSERT OR REPLACE INTO ml_day VALUES(?,?)", dates[t], json.dumps({D["names"][j]: [round(float(v), 4) for v in x] for j, x in zip(use, X)}))
    w, ics, by = learn(profile, db, D, dates)
    use = np.where(ok[last - start])[0]
    X, vol, Q = model.experts(D, last, use)
    mix = X @ w
    order = np.argsort(-mix)
    place = np.empty(len(use), int)
    place[order] = np.arange(1, len(use) + 1)
    part, cal, rows, n = model.reasons(D, last, use, w), profile["calibration"], {}, len(use)
    k = fan.conf().get("stock")
    spread = np.maximum(np.abs(part).max(), 1e-6)
    for i, j in enumerate(use):
        s, c = D["names"][j], float(bars[D["names"][j]]["c"][bars[D["names"][j]]["d"].index(dates[last])])
        bucket = cal[min(len(cal) - 1, int((place[i] - 0.5) / n * len(cal)))]
        f = D["C"][:, j][np.isfinite(D["C"][:, j])]
        f = fan.ahead(f / f[-1] * c, k) if k else None
        far = f["q"][f["h"].index(20)] if f else None      # cùng một khoảng dự báo với quạt trên biểu đồ
        rows[s] = {"rank": int(place[i]), "prob": bucket["prob"], "edge": bucket["edge"], "liq": round(float(liq[last - start, j]) / 1e9, 1), "price": c, "low": far and far[fan.LOW], "mid": far and far[fan.MID], "high": far and far[fan.HIGH],
                   "parts": [round(float(x), 3) for x in X[i]], "why": explain(D, last - start, j, part[i] / spread, ok[last - start])}
    names = D["names"]
    pct = {names[j]: 1 - (place[i] - 0.5) / n for i, j in enumerate(use)}
    out = {names[j]: "Giao dịch dưới 1 tỷ đồng mỗi phiên, quá mỏng để chấm." if liq[last - start, j] < MIN_VALUE else "Chưa đủ 260 phiên giá để chấm." for j in range(len(names)) if names[j] not in rows}
    out.update({s: "Không lấy được giá mã này." for s in need if s not in rows and s not in out})
    base, mid = core(D, profile["core"]), Q[:, HORIZONS.index(20), 3]
    return {"model": profile["id"], "day": dates[last], "n": n, "rows": rows, "out": out, "trend": {**trend.read(base, profile["trend"]), "days": dates[-120:]}, "sectors": sectors({**D, "mr": base["mr"]}, profile, use, pct), "weights": dict(zip(profile["experts"], (round(float(x), 3) for x in w / w.sum()))),
            "deep": {"n": n, "up": round(float(np.mean(mid > 0)), 3), **profile["deep"]}, "live": {"n": len(ics), "by": by, "ic": float(np.mean([x[1] for x in ics])) if ics else None, "up": float(np.mean([x[1] > 0 for x in ics])) if ics else None, "from": ics[0][0] if ics else None}}


def core(D, names):
    """Phần nhìn thị trường chung chỉ tính trên nhóm mã gốc, vì các ngưỡng được đo trên nhóm này."""
    names = set(names)
    k = np.array([s in names for s in D["names"]])
    ret = D["ret"][:, k]
    cnt = np.isfinite(ret).sum(1)
    return {"C": D["C"][:, k], "ret": ret, "mr": np.where(cnt >= 5, np.nansum(np.clip(ret, -0.16, 0.16), 1) / np.maximum(cnt, 1), 0.0)}


def explain(D, t, j, part, ok):
    """Mỗi nhóm một câu kèm số thật và vị trí so với các mã khác."""
    raw = D["raw"]

    def beat(k):
        x = raw[k][t]
        m = ok & np.isfinite(x)
        return float(np.mean(x[m] < x[j])) if np.isfinite(x[j]) and m.any() else None

    def say(k, name, show):
        x, b = raw[k][t, j], beat(k)
        return f"{name} {show(float(x))}, cao hơn {fmt.pct(b, 0)} số mã." if b is not None else ""
    sp = lambda x: fmt.signed(x * 100, 1) + "%"
    text = [say("r250", "250 phiên qua", sp) + " " + say("r60", "60 phiên", sp), say("r20", "20 phiên qua", sp) + " " + say("r5", "5 phiên", sp),
            say("vol20", "Dao động mỗi phiên", lambda x: fmt.pct(x)), say("v_trend", "Khối lượng 5 phiên so với 60 phiên", lambda x: fmt.num(x, 1) + " lần") + " " + say("flow20", "Chênh mua bán 20 phiên", sp),
            say("ind_gap", "20 phiên so với trung bình ngành", sp)]
    return [{"name": g, "value": round(float(v), 2), "text": x.strip()} for (g, _), v, x in zip(GROUPS, part, text)]


def sectors(D, profile, use, pct):
    """Từng ngành: điểm học máy trung bình, sức mạnh so với cả thị trường và độ lan tỏa."""
    C, last, names, g = D["C"], len(D["C"]) - 1, D["names"], {}
    ew = np.cumprod(1 + D["mr"])
    for j in use:
        k = profile["groups"].get(names[j])
        if k:
            g.setdefault(k, []).append(j)

    def rel(js, n):
        x = C[last, js] / C[last - n, js] - 1
        x = x[np.isfinite(x)]
        return float(np.mean(x) - (ew[-1] / ew[-1 - n] - 1)) if len(x) else 0.0
    rows = []
    for k, js in g.items():
        if len(js) < 2:
            continue
        ma = np.array([np.nanmean(C[last - 49:last + 1, j]) for j in js])
        top = sorted(js, key=lambda j: -pct[names[j]])[:3]
        rows.append({"name": k, "n": len(js), "score": round(float(np.mean([pct[names[j]] for j in js])), 3), "r20": round(rel(js, 20), 4), "r60": round(rel(js, 60), 4), "r120": round(rel(js, 120), 4), "above": round(float(np.mean(C[last, js] > ma)), 2),
                     "top": [names[j] for j in top], "all": [names[j] for j in js]})
    return sorted(rows, key=lambda r: -r["score"])
