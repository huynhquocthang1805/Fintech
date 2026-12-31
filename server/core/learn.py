"""Phần học: lộ trình kiểm tra bằng chính sổ lệnh, và thử mua đều hằng tháng trên giá thật."""
from __future__ import annotations

from math import floor, sqrt
from statistics import median, stdev

from . import coach, fmt, ledger
from .service import Bad

READY = ("quy-du-phong", "het-no", "tien-nhan-roi", "khong-vay")   # bốn điều tự xác nhận trước khi dùng tiền thật
LESSONS = 9
FUNDS = {"vn": ("E1VFVN30", "FUEVFVND", "FUEVN100"), "crypto": ("BTCUSDT", "ETHUSDT")}


def edge(closed):
    """Lãi/lỗ trung bình theo đơn vị rủi ro, và mức thấp nhất còn hợp lý khi mẫu còn ít."""
    rs = [x["r"] for x in closed if x["r"] is not None]
    if len(rs) < 2:
        return None
    m = sum(rs) / len(rs)
    return {"n": len(rs), "mean": m, "low": m - 1.64 * stdev(rs) / sqrt(len(rs))}


def discipline(closed):
    """Tỷ lệ lệnh có dừng lỗ từ đầu, và tỷ lệ lệnh lỗ không mất quá kế hoạch."""
    loss = [x for x in closed if x["r"] is not None and x["pnl"] <= 0]
    return {"stops": sum(x["stop"] is not None for x in closed) / len(closed) if closed else 0.0,
            "kept": sum(x["r"] >= -1.3 for x in loss) / len(loss) if loss else None}


def path(real, paper, market, done):
    """Năm chặng, mỗi chặng có điều kiện đo được. done: những gì người dùng đã đánh dấu."""
    P = lambda x: fmt.pct(x, 0)

    def item(ok, text, now=""):
        return {"ok": bool(ok), "text": text, "now": now}

    def trades(closed, need, name):
        d = discipline(closed)
        return [item(len(closed) >= need, f"Đóng ít nhất {need} vị thế {name}", f"{len(closed)}/{need}"),
                item(closed and d["stops"] >= 0.9, "Ít nhất 90% lệnh có dừng lỗ ngay lúc mua", P(d["stops"]) if closed else ""),
                item(d["kept"] is not None and d["kept"] >= 0.8, "Ít nhất 80% lệnh lỗ không mất quá kế hoạch", P(d["kept"]) if d["kept"] is not None else "")]
    pb, rb = (ledger.build(s.db.txs(market), market)["closed"] for s in (paper, real))
    e, conf = edge(rb), real.db.conf(market)
    q = real.equity(market) if rb else None
    ix = [x for x in q["index"] if x is not None] if q else []
    beat, days = (q["twr"][-1] - ix[-1] if ix else None), len(q["d"]) if q else 0
    stages = [
        {"id": "tien", "title": "Chuẩn bị tiền", "items": [{**item(k in done, None), "id": k} for k in READY]},
        {"id": "bai", "title": "Nắm các bài cơ bản", "items": [item(sum(x.startswith("bai-") for x in done) >= LESSONS, f"Đọc hết {LESSONS} bài", f"{min(LESSONS, sum(x.startswith('bai-') for x in done))}/{LESSONS}")]},
        {"id": "tap", "title": "Luyện tập bằng tiền ảo", "items": trades(pb, 20, "luyện tập")},
        {"id": "nho", "title": "Tiền thật, quy mô nhỏ", "items": trades(rb, 30, "thật") + [item(conf["risk"] <= 1, "Mỗi lệnh chỉ chịu mất tối đa 1% tài sản", f"đang đặt {fmt.num(conf['risk'], 1)}%")]},
        {"id": "tang", "title": "Chỉ tăng vốn khi có bằng chứng", "items": [
            item(e and e["n"] >= 30 and e["low"] > 0, "Lãi trung bình mỗi lệnh dương, kể cả khi trừ sai số do ít mẫu", f"{fmt.signed(e['mean'], 2)} lần rủi ro, thấp nhất hợp lý {fmt.signed(e['low'], 2)}" if e else ""),
            item(beat is not None and beat > 0 and days >= 120, "Hơn chỉ số chung trong ít nhất 6 tháng", f"{fmt.signed(beat * 100, 1)}% sau {days} phiên" if beat is not None else "")]},
    ]
    for s in stages:
        s["ok"] = all(i["ok"] for i in s["items"])
    now = next((s["id"] for s in stages if not s["ok"]), None)
    return {"stages": stages, "now": now}


def monthly_plan(mk, market, conf, symbol, monthly, rate, start=0):
    """Mỗi tháng mua một lần ở phiên đầu tháng, trên giá thật. So với gửi tiết kiệm cùng số tiền."""
    if symbol not in FUNDS[market]:
        raise Bad("Chọn một quỹ trong danh sách.")
    try:
        monthly, rate, start = float(monthly), float(rate) / 100, float(start or 0)
    except (TypeError, ValueError):
        raise Bad("Có ô số chưa đúng.")
    if not (0 < monthly <= 1e12 and 0 <= start <= 1e13 and 0 <= rate <= 0.5):
        raise Bad("Số tiền phải là số dương, lãi tiết kiệm từ 0 đến 50% mỗi năm.")
    b, unit, fee = mk.bars(market, symbol), ledger.UNIT[market], conf["fee_buy"] / 100
    first, seen = [], set()
    for i, d in enumerate(b["d"]):
        if d[:7] not in seen:
            seen.add(d[:7])
            first.append(i)
    if len(first) < 13:
        raise Bad("Quỹ này chưa đủ một năm dữ liệu giá.")

    def run(months, lump=0.0, curve=False):
        cash = shares = put = saved = 0.0
        low, out, k = 0.0, {"d": [], "put": [], "fund": [], "saved": []}, 0
        g = (1 + rate) ** (1 / 12)
        end = months[-1] if not curve else len(b["d"]) - 1
        marks = set(months)
        for i in range(months[0], end + 1):
            if i in marks:
                add = monthly + (lump if k == 0 else 0)
                saved = saved * g + add if k else add
                k += 1
                put, cash = put + add, cash + add
                n = cash / (b["o"][i] * unit * (1 + fee))
                n = floor(n) if market == "vn" else n
                cash -= n * b["o"][i] * unit * (1 + fee)
                shares += n
            v = cash + shares * b["c"][i] * unit
            low = min(low, v / put - 1)
            if curve:
                for key, x in zip(out, (b["d"][i], put, v, saved)):
                    out[key].append(x)
        return cash + shares * b["c"][end] * unit, put, saved, low, out
    value, put, saved, low, curve = run(first, start, True)
    step = max(1, len(curve["d"]) // 500)
    keep = sorted(set(range(0, len(curve["d"]), step)) | {len(curve["d"]) - 1})
    n = 60 if len(first) >= 84 else 36 if len(first) >= 48 else 12
    spans = [run(first[i:i + n + 1])[:2] for i in range(len(first) - n)]
    multi = sorted(v / p for v, p in spans)
    flows = [monthly + (start if i == 0 else 0) for i in range(len(first))]
    return {"symbol": symbol, "name": mk.info(market, symbol)["n"], "from": b["d"][first[0]], "to": b["d"][-1], "months": len(first), "put": put, "value": value, "saved": saved,
            "irr": irr(flows, value), "low": low, "curve": {k: [round(v[i], 2) if k != "d" else v[i] for i in keep] for k, v in curve.items()},
            "windows": {"months": n, "n": len(multi), "lost": sum(x < 1 for x in multi) / len(multi), "worst": multi[0] - 1, "mid": median(multi) - 1, "best": multi[-1] - 1} if multi else None}


def irr(flows, value):
    """Lãi mỗi năm quy đổi khi góp dần từng tháng."""
    f = lambda r: sum(x * (1 + r) ** (len(flows) - 1 - i) for i, x in enumerate(flows)) - value
    lo, hi = -0.5, 0.5
    if f(lo) > 0 or f(hi) < 0:
        return None
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
    return (1 + lo) ** 12 - 1


def progress(db, key, on):
    done = set(db.get("hoc") or [])
    ok = READY + tuple(f"bai-{i}" for i in range(1, LESSONS + 1))
    if key not in ok:
        raise Bad("Không có mục này.")
    done = done | {key} if on else done - {key}
    db.put("hoc", sorted(done))
    return sorted(done)


def overview(real, paper, market):
    done = real.db.get("hoc") or []
    st = coach.stats(ledger.build(real.db.txs(market), market)["closed"])
    pt = coach.stats(ledger.build(paper.db.txs(market), market)["closed"])
    mine = next((s for s in (st, pt) if s["n"] >= 20 and s["payoff"]), None)
    return {"done": done, **path(real, paper, market, done), "funds": FUNDS[market], "paper": bool(paper.db.txs(market)),
            "mine": mine and {"win": mine["win_rate"], "payoff": mine["payoff"], "n": mine["n"], "real": mine is st}, "conf": real.db.conf(market)}
