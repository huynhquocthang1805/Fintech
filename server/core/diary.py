"""Nhìn lại: lãi lỗ từng ngày, chuỗi phiên giữ kỷ luật, và câu chuyện của một tháng hay một năm."""
from __future__ import annotations

import json
import re
from datetime import date

from . import fmt, ledger
from .market import now_vn, session
from .service import INDEX_NAME, Bad

SLACK = 1.25                                   # giá khớp lệch một hai bước so với lúc tính khối lượng thì chưa tính là vượt rủi ro
MILES = (5, 10, 20, 40, 60, 120, 250, 500)     # các mốc của chuỗi kỷ luật, tính bằng phiên
RULES = {"stop": "Mua là đặt dừng lỗ ngay trong ngày", "why": "Ghi lý do trước khi mua", "risk": "Mỗi lệnh chỉ mất trong mức rủi ro đã đặt", "hold": "Thủng dừng lỗ thì bán, không gồng"}
WEEK = ("thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật")


# ---------- từng ngày ----------

def days(sv, market, eq=None):
    """Mỗi phiên một dòng: lãi/lỗ trong ngày không tính tiền nạp rút, phần trăm, chỉ số chung, số lệnh."""
    eq = eq or sv.equity(market)
    if not eq:
        return []
    count = {}
    for t in sv.db.txs(market):
        if t["kind"] in ("buy", "sell"):
            count[t["ts"][:10]] = count.get(t["ts"][:10], 0) + 1
    out, pa, pb, d2 = [], 0.0, 0.0, 0 if market == "vn" else 2
    for d, g, ix, pnl, v in zip(eq["d"], eq["twr"], eq["index"], eq["pnl"], eq["value"]):
        out.append({"d": d, "pnl": round(pnl, d2), "ret": (1 + g) / (1 + pa) - 1 if pa > -1 else 0.0, "ix": (1 + ix) / (1 + pb) - 1 if ix is not None else None, "n": count.get(d, 0), "v": round(v, d2)})
        pa, pb = g, ix if ix is not None else pb
    return out


def calendar(sv, market):
    got = days(sv, market)
    return {"rows": [{k: x[k] for k in ("d", "pnl", "ret", "ix", "n")} for x in got], "index": INDEX_NAME[market], "habit": {x["d"]: x["why"] for x in habit(sv, market)["days"] if not x["ok"]}}


def one(sv, market, d):
    """Một ngày cụ thể: đã làm gì, mã nào kéo lên, mã nào kéo xuống."""
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", d or ""):
        raise Bad("Ngày chưa đúng.")
    row = next((x for x in days(sv, market) if x["d"] == d), None)
    if not row:
        raise Bad("Ngày này chưa có trong sổ.")
    txs = sv.db.txs(market)
    by = ledger.by_symbol(txs, market, sv.prices(market, txs), d, d)
    return {**row, "index": INDEX_NAME[market], "by": sorted(({"s": s, "pnl": v} for s, v in by.items()), key=lambda x: -abs(x["pnl"])),
            "tx": [t for t in txs if t["ts"][:10] == d], "broke": next((x["why"] for x in habit(sv, market)["days"] if x["d"] == d), [])}


# ---------- chuỗi kỷ luật ----------

def _stops(sv, market, txs):
    """Dừng lỗ của từng mã thay đổi ra sao: {mã: [(lúc, giá)]}. Sổ cũ chưa có nhật ký thì lấy kế hoạch hiện tại."""
    out = {}
    for t in txs:
        if t["kind"] == "buy" and t["stop"]:
            out.setdefault(t["symbol"], []).append((t["ts"], t["stop"]))
    for r in sv.db.notes(market, 5000):
        if r["kind"] != "plan" or not r["symbol"]:
            continue
        body = json.loads(r["body"]) if r["body"] else None
        if body is None:
            m = re.search(r"dừng lỗ (\d[\d.]*(?:,\d+)?)", r["text"] or "")
            body = {"stop": float(m[1].replace(".", "").replace(",", ".")) if m else None}
        out.setdefault(r["symbol"], []).append((r["at"], body.get("stop")))
    for s, p in sv.db.plans(market).items():
        if p.get("stop") and s not in out:
            out[s] = [("", p["stop"])]
    return {s: sorted(v, key=lambda x: x[0]) for s, v in out.items()}


def habit(sv, market, eq=None):
    """Mỗi phiên từ lệnh mua đầu tiên: có giữ đủ bốn quy tắc không. Phiên không mua bán gì mà không gồng lỗ cũng là giữ kỷ luật."""
    txs = sorted(sv.db.txs(market), key=ledger.sort_key)
    buys = [t for t in txs if t["kind"] == "buy"]
    empty = {"streak": 0, "best": 0, "since": None, "next": MILES[0], "days": [], "rules": []}
    eq = (eq or sv.equity(market)) if buys else None      # mới nạp tiền, chưa mua gì thì chưa có phiên nào để chấm
    if not eq:
        return empty
    conf, unit, value, stops = sv.db.conf(market), ledger.UNIT[market], dict(zip(eq["d"], eq["value"])), _stops(sv, market, txs)
    prices = sv.prices(market, txs)

    def stop_at(s, when):
        got = [px for at, px in stops.get(s, []) if at <= when]
        return got[-1] if got else None
    all_days = [d for d in eq["d"] if d >= buys[0]["ts"][:10] and (market == "crypto" or ledger.working(date.fromisoformat(d)))]
    tally, broke = {k: [0, 0] for k in RULES}, {}

    def judge(rule, ok, d, text):
        tally[rule][0] += bool(ok)
        tally[rule][1] += 1
        if not ok:
            broke.setdefault(d, []).append({"rule": rule, "text": text})
    name = lambda s: s.replace("USDT", "") if market == "crypto" else s
    for t in buys:
        d, s = t["ts"][:10], t["symbol"]
        stop = stop_at(s, d + "T23:59")
        judge("stop", stop, d, f"Mua {name(s)} mà không đặt dừng lỗ")
        judge("why", (t["tag"] or "").strip() or (t["note"] or "").strip(), d, f"Mua {name(s)} mà không ghi lý do")
        if stop and stop < t["price"] and value.get(d, 0) > 0:
            lose = ((t["price"] - stop) * t["qty"] * unit + (t["fee"] or 0) + stop * t["qty"] * unit * (conf["fee_sell"] + conf["tax_sell"]) / 100) / value[d]
            judge("risk", lose <= conf["risk"] / 100 * SLACK, d, f"Mua {name(s)} chịu mất {fmt.pct(lose)} tài sản, mức bạn đặt là {fmt.num(conf['risk'], 1)}%")
    # gồng lỗ: phiên trước đóng cửa dưới dừng lỗ, hàng đã về mà hết phiên này vẫn giữ
    qty, back, k, today = {}, {}, 0, now_vn().date().isoformat()
    for i, d in enumerate(all_days):
        while k < len(txs) and txs[k]["ts"][:10] <= d:
            t = txs[k]
            k += 1
            if t["kind"] in ("buy", "sell", "bonus"):
                qty[t["symbol"]] = qty.get(t["symbol"], 0.0) + (-t["qty"] if t["kind"] == "sell" else t["qty"])
            if t["kind"] == "buy":
                back[t["symbol"]] = ledger.due_at(t["ts"])[:10] if market == "vn" else t["ts"][:10]
        if not i or (d == today and session(market) != "closed"):
            continue
        for s, q in qty.items():
            was, stop = prices.get(s, {}).get(all_days[i - 1]), stop_at(s, all_days[i - 1] + "T23:59")
            if q > ledger.EPS and was and stop and was < stop and back.get(s, "9") <= d:
                judge("hold", False, d, f"{name(s)} đã đóng cửa dưới dừng lỗ {fmt.price(market, stop)} mà vẫn giữ")
    held = sum(1 for s in stops if any(t["symbol"] == s and t["kind"] == "buy" for t in txs))
    tally["hold"] = [held - len({b["text"].split(" ")[0] for v in broke.values() for b in v if b["rule"] == "hold"}), held]
    run = best = 0
    out, count = [], {}
    for t in txs:
        if t["kind"] in ("buy", "sell"):
            count[t["ts"][:10]] = count.get(t["ts"][:10], 0) + 1
    for d in all_days:
        run = 0 if d in broke else run + 1
        best = max(best, run)
        out.append({"d": d, "ok": d not in broke, "n": count.get(d, 0), "why": [x["text"] for x in broke.get(d, [])]})
    return {"streak": run, "best": best, "since": all_days[-run] if run else None, "next": next((m for m in MILES if m > run), None), "days": out[-130:],
            "rules": [{"id": r, "name": RULES[r], "kept": a, "all": b} for r, (a, b) in tally.items() if b]}


# ---------- nhìn lại một tháng, một năm ----------

def recap(sv, market, p=""):
    txs = sv.db.txs(market)
    eq = sv.equity(market)
    if not eq:
        return {"p": None, "months": [], "years": []}
    everything = days(sv, market, eq)
    months, years = sorted({x["d"][:7] for x in everything}), sorted({x["d"][:4] for x in everything})
    if p not in months and p not in years:
        p = months[-1]
    rows, unit = [x for x in everything if x["d"].startswith(p)], ledger.UNIT[market]
    mine = idx = 1.0
    line = [[rows[0]["d"], 0.0, 0.0]]
    for x in rows:
        mine *= 1 + x["ret"]
        idx *= 1 + (x["ix"] or 0.0)
        line.append([x["d"], round(mine - 1, 5), round(idx - 1, 5)])
    book = ledger.build(txs, market)
    did = [t for t in txs if t["ts"].startswith(p) and t["kind"] in ("buy", "sell")]
    closed = [x for x in book["closed"] if x["closed"].startswith(p)]
    by = sorted(ledger.by_symbol(txs, market, sv.prices(market, txs), rows[0]["d"], rows[-1]["d"]).items(), key=lambda x: -x[1])
    fees, avg = sum((t["fee"] or 0) + (t["tax"] or 0) for t in did), sum(x["v"] for x in rows) / len(rows)
    moved, hb = [x for x in rows if abs(x["pnl"]) > (1 if market == "vn" else .01)], habit(sv, market, eq)
    kept = [x for x in hb["days"] if x["d"].startswith(p)]
    broke = {}
    for x in kept:
        for w in x["why"]:
            key = next((r for r, k in (("stop", "không đặt dừng lỗ"), ("why", "không ghi lý do"), ("risk", "chịu mất"), ("hold", "vẫn giữ")) if k in w), "hold")
            broke[key] = broke.get(key, 0) + 1
    slot = {}
    for t in did:
        h = int(t["ts"][11:13] or 0)
        name = "đầu phiên sáng" if h < 10 else "cuối phiên sáng" if h < 12 else "phiên chiều" if h < 14 else "cuối phiên chiều" if h < 15 else "ngoài giờ"
        slot[name] = slot.get(name, 0) + 1
    week = {}
    for t in did:
        w = WEEK[date.fromisoformat(t["ts"][:10]).weekday()]
        week[w] = week.get(w, 0) + 1
    top = lambda m: max(m.items(), key=lambda x: x[1]) if m else None
    out = {"p": p, "months": months, "years": years, "title": f"Tháng {int(p[5:])}/{p[:4]}" if len(p) == 7 else f"Năm {p}", "index_name": INDEX_NAME[market], "book": sv.book, "over": p < now_vn().date().isoformat()[:len(p)],
           "sessions": len(rows), "ret": mine - 1, "index": idx - 1, "pnl": sum(x["pnl"] for x in rows), "line": line,
           "best": max(moved, key=lambda x: x["pnl"], default=None), "worst": min(moved, key=lambda x: x["pnl"], default=None), "green": sum(x["pnl"] > 0 for x in moved), "red": sum(x["pnl"] < 0 for x in moved),
           "buys": sum(t["kind"] == "buy" for t in did), "sells": sum(t["kind"] == "sell" for t in did), "fees": fees, "fee_share": fees / avg if avg > 0 else 0.0,
           "turn": sum((t["qty"] or 0) * (t["price"] or 0) * unit for t in did) / avg if avg > 0 else 0.0,
           "closed": {"n": len(closed), "win": sum(x["pnl"] > 0 for x in closed), "days": round(sum(x["days"] for x in closed) / len(closed)) if closed else None,
                      "best": _trade(max(closed, key=lambda x: x["pnl"])) if closed else None, "worst": _trade(min(closed, key=lambda x: x["pnl"])) if len(closed) > 1 else None},
           "up": [{"s": s, "pnl": v} for s, v in by if v > 0][:3], "down": [{"s": s, "pnl": v} for s, v in by[::-1] if v < 0][:3],
           "habit": {"kept": sum(x["ok"] for x in kept), "all": len(kept), "broke": [{"rule": k, "name": RULES[k], "n": n} for k, n in sorted(broke.items(), key=lambda x: -x[1])]},
           "slot": top(slot), "week": top(week)}
    out["tip"] = _tip(out, broke)
    return out


def _trade(x):
    return {k: x[k] for k in ("symbol", "pnl", "ret", "days", "tag", "opened", "closed", "stop")}


def _tip(r, broke):
    """Một việc đáng sửa nhất cho kỳ sau, chọn theo điều vi phạm nhiều nhất rồi mới tới phí và kết quả."""
    if broke:
        worst = max(broke, key=broke.get)
        return {"stop": f"{broke[worst]} lần mua mà không đặt dừng lỗ. Kỳ tới, chưa biết bán ở đâu khi sai thì chưa mua.",
                "why": f"{broke[worst]} lần mua mà không ghi lý do. Viết một câu trước khi bấm mua, cuối kỳ mới biết cách nào có ích.",
                "risk": f"{broke[worst]} lần mua quá mức rủi ro bạn tự đặt. Dùng nút Theo rủi ro khi ghi lệnh để phần mềm tính khối lượng.",
                "hold": f"{broke[worst]} phiên giữ mã đã thủng dừng lỗ. Đặt lệnh bán ngay sáng hôm sau, đừng đợi giá quay lại."}[worst]
    if r["fee_share"] > .01:
        return f"Phí và thuế ăn mất {fmt.pct(r['fee_share'], 1)} tài sản trung bình trong kỳ. Mua bán ít hơn là cách tăng lãi chắc chắn nhất."
    if r["buys"] + r["sells"] == 0:
        return "Kỳ này bạn không mua bán gì. Không có cơ hội rõ thì đứng ngoài cũng là một quyết định tốt."
    if r["ret"] < r["index"] - .01:
        return f"Danh mục kém {r['index_name']} {fmt.num((r['index'] - r['ret']) * 100, 1)} điểm phần trăm. Kém nhiều kỳ liền thì nên chuyển một phần sang quỹ chỉ số."
    return "Bạn giữ đủ các quy tắc đã đặt. Giữ nguyên cách làm này, đừng tăng tiền chỉ vì một kỳ thuận lợi."
