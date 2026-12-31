"""Phần tư vấn: việc cần xử lý với vị thế đang giữ, và nhận xét thói quen từ các lệnh đã đóng."""
from __future__ import annotations

from math import floor, sqrt
from statistics import median

from . import fmt
from .ledger import UNIT, drawdown
from .signals import SELL_AT, STOP_ATR, TRAIL_ATR


def trailing_stop(bars, ind, opened, avg):
    """Dừng lỗ kéo theo đỉnh kể từ ngày mua, giống hệt cách phần thử lại quá khứ đang làm."""
    idx = [i for i, d in enumerate(bars["d"]) if d >= opened[:10] and ind["atr"][i] is not None]
    if not idx:
        return None
    stop, hi = avg - STOP_ATR * ind["atr"][idx[0]], avg
    for i in idx:
        hi = max(hi, bars["c"][i])
        stop = max(stop, hi - TRAIL_ATR * ind["atr"][i])
    return stop


def todo(market, book, rows, equity, conf, side, index_name, assumed=False):
    """rows: các vị thế đã kèm giá, dừng lỗ, tín hiệu. Trả về danh sách việc, gấp trước."""
    out = []
    P = lambda x: fmt.price(market, x)

    def add(level, sym, text, action=None):
        out.append({"level": level, "symbol": sym, "text": text, "action": action})

    for r in rows:
        s, px, stop, tgt = r["symbol"], r["price"], r["stop"], r["target"]
        if px is None:
            add(1, s, "chưa lấy được giá, tạm tính theo giá vốn.")
            continue
        trail = r["trail"]
        if stop and px <= stop:
            late = f" Còn {fmt.qty(r['pending'])} chưa về tài khoản nên chưa bán được phần đó." if r["pending"] else ""
            add(3, s, f"giá {P(px)} đã {'chạm' if px == stop else 'thủng'} dừng lỗ {P(stop)}. Theo kế hoạch bạn đặt là bán.{late}", {"do": "sell", "label": "Ghi lệnh bán"})
        elif not stop:
            ok = trail and trail < px
            tip = f" Mức theo biến động hiện tại: {P(trail)}." if ok else \
                " Giá đã xuống dưới cả mức dừng lỗ tính theo biến động." if trail else ""
            add(2, s, "chưa đặt dừng lỗ." + tip, {"do": "stop", "price": trail, "label": f"Đặt {P(trail)}"} if ok else
                {"do": "plan", "label": "Đặt dừng lỗ"})
        elif trail and trail > stop * 1.005 and trail < px and px > r["avg"]:
            keep = "khóa được lãi" if trail > r["avg"] else "giảm phần có thể mất"
            add(1, s, f"có thể kéo dừng lỗ từ {P(stop)} lên {P(trail)} để {keep}.",
                {"do": "stop", "price": trail, "label": f"Kéo lên {P(trail)}"})
        if tgt and px >= tgt and not (stop and px <= stop):
            add(2, s, f"giá {P(px)} đã tới mục tiêu {P(tgt)}. Chốt một phần hoặc kéo dừng lỗ lên.", {"do": "sell", "label": "Ghi lệnh bán"})
        if r["score"] is not None and r["score"] <= SELL_AT and not (stop and px <= stop):
            add(2, s, f"tín hiệu đang xấu ({fmt.signed(r['score'])} điểm). Quy tắc của phần mềm thoát ở mức này.",
                {"do": "view", "label": "Xem phân tích"})
        if r["weight"] > conf["max_weight"] / 100 + 0.005:
            add(1, s, f"chiếm {fmt.pct(r['weight'], 0)} tài sản, trên mức tối đa {fmt.num(conf['max_weight'])}% bạn đặt.",
                {"do": "view", "label": "Xem phân tích"})
    if equity > 0:
        risk = sum(r["at_risk"] or 0 for r in rows)
        if risk / equity > conf["max_risk"] / 100:
            add(2, None, f"Nếu mọi dừng lỗ cùng chạm, bạn mất {fmt.money(market, risk)}, bằng {fmt.pct(risk / equity)} tài sản. "
                f"Mức tối đa bạn đặt là {fmt.num(conf['max_risk'])}%.")
    if assumed:
        add(2, None, f"Bạn chưa ghi vốn, đang tạm coi vốn bằng số tiền đã mua ({fmt.money(market, book['invested'])}). "
            "Ghi vốn thật thì tỷ trọng và khối lượng gợi ý mới đúng.", {"do": "deposit", "label": "Ghi vốn ban đầu"})
    elif book["cash"] < -1:
        add(2, None, f"Tiền mặt đang âm {fmt.money(market, -book['cash'])}. Có thể bạn chưa ghi một lần nạp tiền.",
            {"do": "deposit", "label": "Ghi nạp tiền"})
    if side == (False, False):
        add(1, None, f"{index_name} nằm dưới cả MA50 và MA200. Lệnh mua mới dễ thất bại hơn, nên giảm quy mô.")
    return sorted(out, key=lambda x: -x["level"])


def _wilson(k, n, z=1.96):
    if not n:
        return 0.0, 1.0
    p = k / n
    a, b = p + z * z / (2 * n), z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    q = 1 + z * z / n
    return (a - b) / q, (a + b) / q


def stats(closed):
    n = len(closed)
    if not n:
        return {"n": 0}
    win, loss = [x for x in closed if x["pnl"] > 0], [x for x in closed if x["pnl"] <= 0]
    w = sum(x["pnl"] for x in win) / len(win) if win else 0.0
    l = -sum(x["pnl"] for x in loss) / len(loss) if loss else 0.0
    rs = [x["r"] for x in closed if x["r"] is not None]
    lo, hi = _wilson(len(win), n)
    return {
        "n": n, "wins": len(win), "win_rate": len(win) / n, "ci": [lo, hi], "avg_win": w, "avg_loss": l,
        "payoff": w / l if l else None, "breakeven": l / (w + l) if w + l else None,
        "expect": sum(x["pnl"] for x in closed) / n, "avg_r": sum(rs) / len(rs) if rs else None, "with_r": len(rs),
        "total": sum(x["pnl"] for x in closed), "fees": sum(x["fees"] for x in closed),
        "days_win": median(x["days"] for x in win) if win else None,
        "days_loss": median(x["days"] for x in loss) if loss else None,
        "best": max(closed, key=lambda x: x["pnl"])["symbol"], "best_pnl": max(x["pnl"] for x in closed),
        "worst": min(closed, key=lambda x: x["pnl"])["symbol"], "worst_pnl": min(x["pnl"] for x in closed),
    }


def habits(market, closed, reg, index_name):
    """Nhận xét rút ra từ chính các lệnh đã đóng. Mỗi nhận xét chỉ xuất hiện khi đủ mẫu."""
    out = []
    M, n = (lambda x: fmt.money(market, x)), len(closed)
    if n < 5:
        return out
    st = stats(closed)
    win, loss = [x for x in closed if x["pnl"] > 0], [x for x in closed if x["pnl"] <= 0]

    def add(level, title, text):
        out.append({"level": level, "title": title, "text": text})

    rate = lambda xs: sum(x["pnl"] > 0 for x in xs) / len(xs)
    total = lambda xs: sum(x["pnl"] for x in xs)
    signed = lambda x: ("+" if x > 0 else "−" if x < 0 else "") + M(abs(x))

    if win and loss:
        a, b = st["win_rate"], st["breakeven"]
        base = f"Lệnh lãi trung bình {M(st['avg_win'])}, lệnh lỗ trung bình {M(st['avg_loss'])}, nên cần thắng {fmt.pct(b, 0)} mới hòa vốn. Bạn đang thắng {fmt.pct(a, 0)}."
        add("good" if a > b else "bad", "Đang có lợi thế" if a > b else "Tỷ lệ thắng chưa đủ bù lệnh lỗ", base)
    if len(win) >= 3 and len(loss) >= 3:
        a, b = st["days_win"], st["days_loss"]
        if b > max(a * 1.3, a + 2):
            add("bad", "Gồng lỗ lâu, chốt lãi sớm", f"Lệnh lỗ giữ trung vị {fmt.num(b)} ngày, lệnh lãi chỉ {fmt.num(a)} ngày.")
        elif a > max(b * 1.3, b + 2) and st["payoff"] >= 1:
            add("good", "Cắt lỗ nhanh, giữ lãi lâu", f"Lệnh lãi giữ trung vị {fmt.num(a)} ngày, lệnh lỗ chỉ {fmt.num(b)} ngày.")
    none = [x for x in closed if not x["stop"]]
    if len(none) / n > 0.3:
        add("bad", "Vào lệnh khi chưa có điểm thoát", f"{len(none)}/{n} vị thế không ghi dừng lỗ lúc mua. Nhóm này có tổng {signed(total(none))}.")
    planned = [x for x in loss if x["risk"]]
    over = [x for x in planned if x["r"] < -1.3]
    if over:
        extra = sum(-x["pnl"] - x["risk"] for x in over)
        add("bad", "Lỗ vượt kế hoạch", f"{len(over)}/{len(planned)} lệnh lỗ mất nhiều hơn mức dừng lỗ đã đặt, tổng cộng thêm {M(extra)}.")
    elif len(planned) >= 5:
        add("good", "Giữ kỷ luật dừng lỗ", f"Cả {len(planned)} lệnh lỗ có đặt dừng lỗ đều không vượt quá kế hoạch.")
    down, rest = [x for x in closed if x["avg_down"]], [x for x in closed if not x["avg_down"]]
    if len(down) >= 3 and total(down) < 0:
        add("bad", "Mua thêm khi đang lỗ", f"{len(down)} vị thế từng trung bình giá xuống, tổng {signed(total(down))}. Các vị thế còn lại tổng {signed(total(rest))}.")
    ends = sorted((x["closed"], x["opened"]) for x in loss)
    hot = [x for x in closed if any(o < x["opened"] and 0 <= _gap(c, x["opened"]) <= 1 for c, o in ends)]
    cool = [x for x in closed if x not in hot]
    if len(hot) >= 4 and cool and rate(hot) < rate(cool) - 0.1 and total(hot) < 0:
        add("bad", "Vào lại ngay sau khi vừa lỗ", f"{len(hot)} lệnh mở trong vòng một ngày sau một lệnh lỗ: thắng {fmt.pct(rate(hot), 0)}, tổng {signed(total(hot))}. Các lệnh khác thắng {fmt.pct(rate(cool), 0)}.")
    gross = total(win)
    if gross > 0 and st["fees"] / gross > 0.2:
        add("warn", "Phí và thuế ăn mòn lãi", f"Đã trả {M(st['fees'])}, bằng {fmt.pct(st['fees'] / gross, 0)} tổng lãi của các lệnh thắng. Giao dịch ít lại sẽ giữ được phần này.")
    on = [x for x in closed if reg.get(x["opened"], (None,))[0] is True]
    off = [x for x in closed if reg.get(x["opened"], (None,))[0] is False]
    if len(on) >= 4 and len(off) >= 4 and rate(on) > rate(off) + 0.12 and total(off) < min(0, total(on)):
        add("warn", "Mua ngược thị trường chung",
            f"Mua lúc {index_name} dưới MA50: thắng {fmt.pct(rate(off), 0)}, tổng {signed(total(off))}. Lúc trên MA50: thắng {fmt.pct(rate(on), 0)}, tổng {signed(total(on))}.")
    if len(win) >= 3 and len(loss) >= 3:
        a, b = median(x["paid"] for x in win), median(x["paid"] for x in loss)
        if b > a * 1.3:
            add("bad", "Lệnh thua to hơn lệnh thắng", f"Số tiền vào các lệnh lỗ trung vị {M(b)}, các lệnh lãi chỉ {M(a)}.")
    if len(win) >= 3 and st["total"] > 0 and st["best_pnl"] > 0.6 * st["total"]:
        add("warn", "Kết quả dựa vào một lệnh", f"Riêng một lệnh {st['best']} lãi {M(st['best_pnl'])}, bỏ nó ra thì tổng còn {signed(st['total'] - st['best_pnl'])}.")
    rank = {"bad": 0, "warn": 1, "good": 2}
    return sorted(out, key=lambda x: rank[x["level"]])


def _gap(a, b):
    from datetime import date
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def groups(closed, key):
    g = {}
    for x in closed:
        g.setdefault(x[key] or "", []).append(x)
    rows = [{"name": k, "n": len(v), "win_rate": sum(x["pnl"] > 0 for x in v) / len(v), "total": sum(x["pnl"] for x in v),
             "ret": sum(x["ret"] for x in v) / len(v)} for k, v in g.items()]
    return sorted(rows, key=lambda r: -r["total"])


def monthly(eq, realized):
    """Hiệu suất từng tháng của danh mục và của chỉ số, cộng lãi/lỗ đã chốt trong tháng."""
    if not eq:
        return []
    end = {}
    for d, a, b in zip(eq["d"], eq["twr"], eq["index"]):
        end[d[:7]] = (a, b)
    done, out, pa, pb = {}, [], 0.0, 0.0
    for d, _, g in realized:
        done[d[:7]] = done.get(d[:7], 0.0) + g
    for m in sorted(end):
        a, b = end[m]
        out.append({"month": m, "mine": (1 + a) / (1 + pa) - 1 if pa > -1 else 0.0,
                    "index": (1 + b) / (1 + pb) - 1 if b is not None else None, "realized": done.get(m, 0.0)})
        pa, pb = a, b if b is not None else pb
    return out[::-1]


def at_risk(market, row, conf):
    """Số tiền mất so với giá hiện tại nếu dừng lỗ chạm, đã tính phí và thuế bán."""
    if not row["stop"] or row["price"] is None:
        return None
    exit_px = min(row["stop"], row["price"])
    cost = exit_px * (conf["fee_sell"] + conf["tax_sell"]) / 100
    return max(0.0, (row["price"] - exit_px + cost) * row["qty"] * UNIT[market])


def size(market, entry, stop, risk, equity, cash, held, conf):
    """Khối lượng nên mua để chỉ mất đúng mức rủi ro đã chọn khi dừng lỗ chạm. Giống hệt cách tính ở trang Phân tích."""
    unit, fb, fs = UNIT[market], 1 + conf["fee_buy"] / 100, 1 - (conf["fee_sell"] + conf["tax_sell"]) / 100
    if not (entry > 0 and 0 < stop < entry and equity > 0):
        return None
    lose, pay = (entry * fb - stop * fs) * unit, entry * fb * unit
    caps = {"risk": equity * risk / 100 / lose, "weight": max(0.0, equity * conf["max_weight"] / 100 - held) / pay, "cash": max(0.0, cash) / pay}
    why = min(caps, key=caps.get)
    raw = caps[why] * (1 + 1e-9)
    if market == "vn":
        n = floor(raw / 100) * 100 if raw >= 100 else floor(raw)
    else:
        d = 5 if entry >= 1e4 else 4 if entry >= 100 else 2 if entry >= 1 else 0
        n = floor(raw * 10 ** d) / 10 ** d
    return {"qty": n, "why": why, "lose": n * lose, "pay": n * pay}


__all__ = ["todo", "habits", "stats", "groups", "monthly", "at_risk", "trailing_stop", "drawdown", "size"]
