"""Sổ lệnh: giá vốn bình quân, lãi/lỗ, tiền mặt, vị thế đã đóng và hiệu suất theo thời gian."""
from __future__ import annotations

from datetime import date, timedelta

EPS = 1e-9
UNIT = {"vn": 1000, "crypto": 1}   # giá cổ phiếu ghi theo nghìn đồng
ORDER = {"deposit": 0, "bonus": 1, "div": 2, "buy": 3, "sell": 4, "withdraw": 5}


class LedgerError(Exception):
    pass


def sort_key(t):
    return t["ts"], t["id"] or 10 ** 12


def working(x):
    """Ngày có phiên. Chỉ biết các ngày lễ dương lịch cố định, chưa tính Tết và Giỗ Tổ. Ngày Văn hóa Việt Nam 24/11 nghỉ từ năm 2026."""
    return x.weekday() < 5 and (x.month, x.day) not in ((1, 1), (4, 30), (5, 1), (9, 2)) and not (x.year >= 2026 and (x.month, x.day) == (11, 24))


def trade_day(now):
    """Phiên gần nhất còn đặt lệnh được, tính từ thời điểm now."""
    x = now.date()
    if now.hour >= 15:
        x += timedelta(days=1)
    while not working(x):
        x += timedelta(days=1)
    return x


def settle_day(d, sessions=2):
    """Ngày cổ phiếu mua ngày d về tài khoản."""
    x = date.fromisoformat(d[:10])
    while sessions:
        x += timedelta(days=1)
        if working(x):
            sessions -= 1
    return x


def due_at(ts):
    """Lúc cổ phiếu mua hoặc tiền bán của ngày ts về tài khoản: trưa ngày T+2, kịp phiên chiều."""
    return settle_day(ts).isoformat() + "T12:00"


def build(txs, market, now=None):
    """Chạy lại toàn bộ sổ theo thời gian. Báo lỗi nếu có lệnh bán vượt số đang giữ.

    now: thời điểm đang xét, để biết hàng và tiền nào chưa về.
    """
    unit = UNIT[market]
    cash = invested = fees = other = 0.0
    pos, closed, realized, sold = {}, [], [], []
    for t in sorted(txs, key=sort_key):
        k, s = t["kind"], t["symbol"]
        fee, tax = t["fee"] or 0.0, t["tax"] or 0.0
        fees += fee + tax
        if k in ("deposit", "withdraw"):
            v = t["amount"] if k == "deposit" else -t["amount"]
            cash += v
            invested += v
            continue
        p = pos.get(s)
        if k == "buy":
            value = t["qty"] * t["price"] * unit
            cash -= value + fee
            if p is None:
                p = pos[s] = {"symbol": s, "qty": 0.0, "cost": 0.0, "opened": t["ts"], "bought": 0.0, "paid": 0.0,
                              "sold": 0.0, "got": 0.0, "pnl": 0.0, "fees": 0.0, "stop0": t["stop"], "entry0": t["price"],
                              "qty0": t["qty"], "target0": t["target"], "tag": t["tag"] or "", "note": t["note"] or "",
                              "avg_down": False, "lots": [], "buys": 0}
            elif t["price"] * unit < p["cost"] / p["qty"] * 0.99:
                p["avg_down"] = True
            p["stop0"] = p["stop0"] or t["stop"]
            p["tag"] = p["tag"] or t["tag"] or ""
            p["qty"] += t["qty"]
            p["cost"] += value + fee
            p["bought"] += t["qty"]
            p["paid"] += value + fee
            p["fees"] += fee
            p["buys"] += 1
            p["lots"].append((t["ts"], t["qty"], t["price"]))
        elif k == "sell":
            if p is None or t["qty"] > p["qty"] * (1 + 1e-9) + EPS:
                have = 0 if p is None else p["qty"]
                raise LedgerError(f"Ngày {_dmy(t['ts'])} bán {_q(t['qty'])} {s} nhưng lúc đó chỉ có {_q(have)}.")
            avg = p["cost"] / p["qty"]
            net = t["qty"] * t["price"] * unit - fee - tax
            gain = net - avg * t["qty"]
            cash += net
            sold.append((t["ts"], net, s))
            p["qty"] -= t["qty"]
            p["cost"] -= avg * t["qty"]
            p["sold"] += t["qty"]
            p["got"] += net
            p["pnl"] += gain
            p["fees"] += fee + tax
            realized.append((t["ts"][:10], s, gain))
            if p["qty"] <= max(EPS, p["bought"] * 1e-9):
                closed.append(_close(p, t, unit))
                del pos[s]
        elif k == "div":
            cash += t["amount"] - tax
            if p is None:
                other += t["amount"] - tax
            else:
                p["pnl"] += t["amount"] - tax
            realized.append((t["ts"][:10], s, t["amount"] - tax))
        elif k == "bonus":
            if p is None:
                raise LedgerError(f"Ngày {_dmy(t['ts'])} nhận cổ phiếu thưởng {s} nhưng lúc đó không giữ mã này.")
            p["lots"].append((t["ts"], t["qty"], None))
            p["qty"] += t["qty"]
    today = (now or date.today()).isoformat() if not isinstance(now, str) else now
    due = {}
    if market == "vn":
        for ts, net, _ in sold[-400:]:
            at = due_at(ts)
            if at > today:
                due[at] = due.get(at, 0.0) + net
    for p in pos.values():
        p["avg"] = p["cost"] / p["qty"] / unit
        p["pending"] = 0.0
        if market == "vn":
            wait = sum(q for ts, q, _ in p["lots"][-200:] if due_at(ts) > today)
            p["pending"] = min(wait, p["qty"])
    return {"cash": cash, "coming": sum(due.values()), "due": sorted(due.items()), "invested": invested, "fees": fees, "positions": pos, "closed": closed,
            "realized": realized, "realized_total": sum(x[2] for x in realized)}


def flow(txs, market, now):
    """Sổ tiền: từng khoản cộng, trừ đúng lúc nó xảy ra, kèm số dư sau đó. Mới nhất đứng trước.

    Bán cổ phiếu thì tiền nằm ở phần chờ về, tới trưa T+2 mới cộng vào tiền dùng được.
    """
    unit, rows = UNIT[market], []
    for n, t in enumerate(sorted(txs, key=sort_key)):
        k, fee, tax = t["kind"], t["fee"] or 0.0, t["tax"] or 0.0
        row = {"at": t["ts"], "kind": k, "symbol": t["symbol"], "qty": t["qty"], "price": t["price"], "fee": fee, "tax": tax, "id": t["id"], "change": 0.0, "coming": 0.0}
        value = (t["qty"] or 0) * (t["price"] or 0) * unit
        if k == "sell" and market == "vn":
            row["due"], row["coming"] = due_at(t["ts"]), value - fee - tax
            rows.append(((row["at"], 0, n), row))
            rows.append(((row["due"], 1, n), {**row, "at": row["due"], "kind": "settle", "change": row["coming"], "coming": -row["coming"], "fee": 0.0, "tax": 0.0}))
            continue
        row["change"] = {"deposit": t["amount"] or 0.0, "withdraw": -(t["amount"] or 0.0), "buy": -value - fee, "sell": value - fee - tax, "div": (t["amount"] or 0.0) - tax}.get(k, 0.0)
        if k != "bonus":
            rows.append(((row["at"], 0, n), row))
    free = coming = 0.0
    out = []
    for _, r in sorted(rows, key=lambda x: x[0]):
        free, coming = free + r["change"], coming + r["coming"]
        out.append({**r, "free": free, "wait": coming, "ahead": r["at"] > now})
    return out[::-1]


def _close(p, t, unit):
    entry = p["paid"] / p["bought"] / unit
    risk = (p["entry0"] - p["stop0"]) * unit * p["bought"] if p["stop0"] and p["stop0"] < p["entry0"] else None
    days = (date.fromisoformat(t["ts"][:10]) - date.fromisoformat(p["opened"][:10])).days
    return {"symbol": p["symbol"], "opened": p["opened"][:10], "closed": t["ts"][:10], "days": days, "qty": p["bought"],
            "buy": entry, "sell": p["got"] / p["sold"] / unit, "last": t["price"], "pnl": p["pnl"], "paid": p["paid"],
            "ret": p["pnl"] / p["paid"] if p["paid"] else 0.0, "fees": p["fees"], "stop": p["stop0"],
            "entry0": p["entry0"], "risk": risk, "r": p["pnl"] / risk if risk else None, "tag": p["tag"],
            "avg_down": p["avg_down"], "buys": p["buys"]}


def equity(txs, market, prices, index_bars):
    """Giá trị tài sản mỗi ngày và hiệu suất đã loại ảnh hưởng của nạp/rút tiền.

    prices: {mã: {ngày: giá đóng cửa}} đã điều chỉnh chia tách, nên khối lượng quá khứ
    cũng được nhân ngược theo cổ phiếu thưởng nhận về sau.
    """
    txs = sorted(txs, key=sort_key)
    if not txs:
        return None
    unit = UNIT[market]
    first = txs[0]["ts"][:10]
    days = {d for d in index_bars["d"] if d >= first} | {t["ts"][:10] for t in txs}
    for s in prices:
        days |= {d for d in prices[s] if d >= first}
    days = sorted(days)
    factor = _bonus_factors(txs)
    idx = dict(zip(index_bars["d"], index_bars["c"]))
    qty, last, cash, k = {}, {}, 0.0, 0
    lent = 0.0   # phần tiền chưa ghi nạp mà đã dùng để mua, coi như nạp vào đúng ngày đó
    out = {"d": [], "value": [], "twr": [], "index": [], "pnl": []}
    prev, growth, base, ix = 0.0, 1.0, None, None
    for s, m in prices.items():
        before = [d for d in m if d < first]
        if before:
            last[s] = m[max(before)]
    earlier = [d for d in idx if d < first]
    if earlier:
        ix = base = idx[max(earlier)]
    for d in days:
        flow = 0.0
        while k < len(txs) and txs[k]["ts"][:10] <= d:
            t = txs[k]
            k += 1
            s, fee, tax = t["symbol"], t["fee"] or 0.0, t["tax"] or 0.0
            if t["kind"] == "deposit":
                flow += t["amount"]
                cash += t["amount"]
            elif t["kind"] == "withdraw":
                flow -= t["amount"]
                cash -= t["amount"]
            elif t["kind"] == "div":
                cash += t["amount"] - tax
            elif t["kind"] == "bonus":
                qty[s] = qty.get(s, 0.0) + t["qty"]
            else:
                sign = 1 if t["kind"] == "buy" else -1
                qty[s] = qty.get(s, 0.0) + sign * t["qty"]
                cash -= sign * t["qty"] * t["price"] * unit + fee + tax
                last[s] = t["price"] / _factor_after(factor, s, t["ts"])
                if cash + lent < 0:
                    flow -= cash + lent
                    lent = -cash
        value = cash
        for s, q in qty.items():
            if d in prices.get(s, {}):
                last[s] = prices[s][d]
            if q > EPS:
                value += q * _factor_after(factor, s, d + "T99") * last.get(s, 0.0) * unit
        start = prev + flow
        if start > 0:
            growth *= (value + lent) / start
        out["pnl"].append(value + lent - start)
        prev = value + lent
        ix = idx.get(d, ix)
        base = base or ix
        out["d"].append(d)
        out["value"].append(value)
        out["twr"].append(growth - 1)
        out["index"].append(ix / base - 1 if ix and base else None)
    return out


def by_symbol(txs, market, prices, first, last):
    """Lãi/lỗ của riêng từng mã từ ngày first tới hết ngày last: giá trị cuối trừ đầu, cộng tiền bán và cổ tức, trừ tiền mua, phí, thuế."""
    txs, unit = sorted(txs, key=sort_key), UNIT[market]
    factor, qty, out = _bonus_factors(txs), {}, {}

    def close(s, day):
        """Giá mới nhất tính tới ngày day: giá đóng cửa, hoặc giá khớp nếu mua bán vào ngày không có giá đóng cửa."""
        at = max((x for x in prices.get(s, {}) if x <= day), default="")
        own = next((t for t in reversed(txs) if t["symbol"] == s and t["kind"] in ("buy", "sell") and at < t["ts"][:10] <= day), None)
        return own["price"] / _factor_after(factor, s, own["ts"]) if own else prices[s][at] if at else None

    def worth(s, day, stamp):
        q = qty.get(s, 0.0)
        px = close(s, day)
        return 0.0 if q <= EPS else None if px is None else q * _factor_after(factor, s, stamp) * px * unit
    for t in txs:
        if t["ts"][:10] >= first:
            break
        if t["kind"] in ("buy", "bonus", "sell"):
            qty[t["symbol"]] = qty.get(t["symbol"], 0.0) + (-t["qty"] if t["kind"] == "sell" else t["qty"])
    eve = (date.fromisoformat(first) - timedelta(days=1)).isoformat()
    start = {s: worth(s, eve, eve + "T99") for s, q in qty.items() if q > EPS}
    cash = dict.fromkeys(start, 0.0)
    for t in txs:
        if not first <= t["ts"][:10] <= last or t["kind"] in ("deposit", "withdraw"):
            continue
        s, cost = t["symbol"], (t["fee"] or 0.0) + (t["tax"] or 0.0)
        gross = (t["qty"] or 0) * (t["price"] or 0) * unit
        cash[s] = cash.get(s, 0.0) + {"buy": -gross - cost, "sell": gross - cost, "div": (t["amount"] or 0) - (t["tax"] or 0.0)}.get(t["kind"], 0.0)
        if t["kind"] in ("buy", "bonus", "sell"):
            qty[s] = qty.get(s, 0.0) + (-t["qty"] if t["kind"] == "sell" else t["qty"])
    for s, c in cash.items():
        a, z = start.get(s, 0.0), worth(s, last, last + "T99")
        if a is None or z is None:
            continue
        out[s] = z - a + c
    return out


def _bonus_factors(txs):
    """Mỗi lần nhận cổ phiếu thưởng: (thời điểm, mã, hệ số nhân khối lượng)."""
    qty, out = {}, []
    for t in txs:
        s = t["symbol"]
        if t["kind"] == "bonus" and qty.get(s, 0) > 0:
            out.append((t["ts"], s, 1 + t["qty"] / qty[s]))
        if t["kind"] in ("buy", "bonus"):
            qty[s] = qty.get(s, 0.0) + t["qty"]
        elif t["kind"] == "sell":
            qty[s] = qty.get(s, 0.0) - t["qty"]
    return out


def _factor_after(factors, s, ts):
    f = 1.0
    for at, sym, x in factors:
        if sym == s and at > ts:
            f *= x
    return f


def drawdown(growth):
    peak, dd = 1.0, 0.0
    for g in growth:
        peak = max(peak, 1 + g)
        dd = min(dd, (1 + g) / peak - 1)
    return dd


def _dmy(ts):
    return f"{ts[8:10]}/{ts[5:7]}/{ts[:4]}"


def _q(x):
    s = f"{x:,.8f}".rstrip("0").rstrip(".")
    return s.replace(",", "_").replace(".", ",").replace("_", ".")
