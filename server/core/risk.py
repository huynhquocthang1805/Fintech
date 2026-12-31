"""Đo rủi ro của cả danh mục: mã nào cùng lên cùng xuống, mất bao nhiêu nếu thị trường giảm mạnh, thoát hết thì mất mấy phiên."""
from __future__ import annotations

import numpy as np

from . import fmt
from .market import INDEX_NAME

LOOK, CORR = 500, 120
SHOCK = 0.10


def grid(dates, bars):
    """Lợi nhuận từng phiên theo lịch của chỉ số. Phiên không khớp lệnh thì giá coi như đứng yên."""
    out = np.zeros((len(dates), len(bars)))
    for j, b in enumerate(bars):
        at, last, px = dict(zip(b["d"], b["c"])), np.nan, []
        for d in dates:
            last = at.get(d, last)
            px.append(last)
        px = np.array(px, float)
        r = np.full(len(px), np.nan)
        r[1:] = px[1:] / px[:-1] - 1
        out[:, j] = r
    return out[1:]


def measure(sv, market, groups=None):
    st = sv.state(market)
    pos, eq = [p for p in st["positions"] if p["value"] > 0], st["summary"]["equity"]
    if not pos or eq <= 0:
        return {"n": 0}
    got, ix = sv.mk.many(market, [p["symbol"] for p in pos]), sv.mk.index(market)
    pos = [p for p in pos if p["symbol"] in got and len(got[p["symbol"]]["c"]) > 40]
    if not pos or len(ix["c"]) < 60:
        return {"n": 0, "error": "Chưa đủ lịch sử giá để đo."}
    names, dates = [p["symbol"] for p in pos], ix["d"][-LOOK - 1:]
    R = grid(dates, [got[s] for s in names])
    m = np.array(ix["c"][-LOOK - 1:], float)
    m = m[1:] / m[:-1] - 1
    w = np.array([p["value"] / eq for p in pos])
    beta = []
    for j in range(len(names)):
        ok = np.isfinite(R[:, j])
        x, y = m[ok][-250:], R[ok, j][-250:]
        b = float(np.cov(x, y)[0, 1] / np.var(x, ddof=1)) if len(x) > 40 and np.var(x) > 0 else 1.0
        beta.append(0.67 * b + 0.33)       # kéo nhẹ về 1 vì beta đo từ quá khứ hay bị quá tay
    beta, filled = np.array(beta), np.nan_to_num(R)
    day = filled @ w
    C = np.eye(len(names))
    if len(names) > 1:
        cut = filled[-CORR:]
        with np.errstate(invalid="ignore", divide="ignore"):
            C = np.nan_to_num(np.corrcoef(cut.T))
        np.fill_diagonal(C, 1.0)
    month = np.array([np.prod(1 + day[k:k + 20]) - 1 for k in range(0, len(day) - 19)]) if len(day) >= 60 else np.array([0.0])
    path = np.cumprod(1 + day[-250:])
    worst = [{"d": dates[1:][k], "index": float(m[k]), "mine": float(day[k])} for k in np.argsort(m)[:5]]
    share, sd = w / w.sum(), filled[-CORR:].std(0)
    vol = float(np.sqrt(share @ (C * np.outer(sd, sd)) @ share)) or 1e-9
    bets = float((share @ sd / vol) ** 2)       # số khoản đặt cược thật sự khác nhau
    group = {}
    for s, x in zip(names, w):
        k = (groups or {}).get(s) or "Khác"
        group[k] = group.get(k, 0.0) + float(x)
    rows = []
    for j, p in enumerate(pos):
        v = got[p["symbol"]]["v"][-20:]
        avg = sum(v) / len(v) if v else 0
        rows.append({"symbol": p["symbol"], "weight": float(w[j]), "beta": round(float(beta[j]), 2), "lose": float(w[j] * beta[j] * SHOCK * eq), "vol": float(sd[j]), "days": float(p["qty"] / (0.1 * avg)) if avg else None, "group": (groups or {}).get(p["symbol"], "")})
    pairs = sorted(((float(C[i, j]), names[i], names[j]) for i in range(len(names)) for j in range(i)), reverse=True)
    out = {"n": len(names), "names": names, "corr": np.round(C, 2).tolist(), "rows": sorted(rows, key=lambda r: -r["lose"]), "beta": float(w @ beta), "shock": SHOCK, "lose": float(w @ beta * SHOCK * eq), "equity": eq, "index": INDEX_NAME[market],
           "day95": float(-np.percentile(day, 5) * eq), "month95": float(-min(np.percentile(month, 5), 0) * eq), "dd": float((path / np.maximum.accumulate(path) - 1).min()), "worst": worst, "bets": bets, "cash": st["summary"]["cash"] / eq,
           "groups": sorted(([k, v] for k, v in group.items()), key=lambda x: -x[1]) if market == "vn" else [], "pairs": [[a, b, round(c, 2)] for c, a, b in pairs[:6]], "span": len(day)}
    out["notes"] = notes(out, market)
    return out


def notes(r, market):
    """Vài câu nói thẳng chỗ đáng lo nhất, kèm cách sửa."""
    out, P = [], lambda x: fmt.pct(x, 0)
    if r["n"] >= 2 and r["bets"] < max(1.5, r["n"] * 0.45):
        out.append(["warn", f"Bạn giữ {r['n']} mã nhưng chỉ như {fmt.num(r['bets'], 1)} khoản khác nhau, vì chúng hay lên xuống cùng lúc. Thêm một mã cùng nhóm gần như không giảm được rủi ro."])
    if r["groups"] and r["groups"][0][1] >= 0.4 and r["groups"][0][0] != "Khác":
        out.append(["warn", f"{P(r['groups'][0][1])} tài sản nằm ở ngành {r['groups'][0][0]}. Một tin xấu của ngành này là cả danh mục cùng chịu."])
    if r["beta"] > 1.15:
        out.append(["warn", f"Danh mục nhạy hơn thị trường: {r['index']} giảm 1% thì bạn mất chừng {fmt.num(r['beta'], 1)}%. Muốn nhẹ hơn thì tăng tiền mặt hoặc bớt mã có beta cao."])
    elif r["beta"] < 0.5:
        out.append(["good", f"Danh mục khá nhẹ: {r['index']} giảm 1% thì bạn mất chừng {fmt.num(r['beta'], 1)}%, nhờ còn {P(max(r['cash'], 0))} tiền mặt."])
    slow = [x for x in r["rows"] if x["days"] and x["days"] > 3]
    if slow and market == "vn":
        out.append(["warn", f"{', '.join(x['symbol'] for x in slow[:4])} khó bán nhanh: muốn không làm giá rơi thì cần khoảng {fmt.num(max(x['days'] for x in slow))} phiên."])
    if not out:
        out.append(["good", "Chưa thấy chỗ nào dồn rủi ro quá mức."])
    return out
