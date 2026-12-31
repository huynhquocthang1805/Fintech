"""So một mã với các mã cùng ngành: định giá, khả năng sinh lời và tăng trưởng."""
from __future__ import annotations

from . import fmt
from . import market as mk
from .info import FINFO

CODES = {"PRICE_TO_EARNINGS": "pe", "PRICE_TO_BOOK": "pb", "ROAE_TR_AVG5Q": "roe", "NET_PROFIT_TR_GRYOY": "grow", "DIVIDEND_YIELD": "div", "MARKETCAP": "cap"}
SHOW = 12


def load(info, codes):
    """{mã: {pe, pb, roe, grow, div, cap}} cho cả ngành. Nguồn chỉ nhận ba chỉ số một lần hỏi."""
    keys, out = list(CODES), {}
    jobs = [(keys[k:k + 3], codes[i:i + 40]) for k in range(0, len(keys), 3) for i in range(0, len(codes), 40)]

    def one(x):
        return mk.fetch(f"{FINFO}/ratios/latest?filter=ratioCode:{','.join(x[0])}&where=code:{','.join(x[1])}&order=reportDate", 20)["data"]
    for part in info.pool.map(one, jobs):
        for r in part:
            if r.get("value") is not None and r.get("ratioCode") in CODES:
                out.setdefault(r["code"], {})[CODES[r["ratioCode"]]] = float(r["value"])
    if not out:
        raise mk.NotFound()
    return out


def middle(xs):
    xs = sorted(xs)
    n = len(xs)
    return None if not n else xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def compare(sv, info, board, symbol):
    group = board.groups().get(symbol)
    if not group:
        return {"group": None}
    codes = sorted(s for s, g in board.groups().items() if g == group and len(s) == 3)
    got = info._keep(f"peers.{group}", 12 * 3600, lambda: load(info, codes)) or {}
    me = got.get(symbol)
    if not me:
        return {"group": group, "rows": []}
    alive = {s: r for s, r in got.items() if r.get("cap") and (s == symbol or r.get("pb"))}
    top = sorted(alive, key=lambda s: -alive[s]["cap"])
    keep = top[:SHOW] if symbol in top[:SHOW] else top[:SHOW - 1] + [symbol]
    pool = [alive[s] for s in top[:30]] + ([me] if symbol not in top[:30] else [])      # so với 30 mã lớn nhất ngành, bỏ các mã quá nhỏ
    good = {"pe": lambda v: 0 < v < 100, "pb": lambda v: 0 < v < 30}
    mid, place = {}, {}
    for k in ("pe", "pb", "roe", "grow", "div"):
        xs = [r[k] for r in pool if r.get(k) is not None and good.get(k, lambda v: True)(r[k])]
        mid[k] = middle(xs)
        v = me.get(k)
        place[k] = [sum(x < v for x in xs), len(xs)] if v is not None and good.get(k, lambda v: True)(v) and len(xs) >= 4 else None
    q = sv.mk.quotes("vn", [symbol]).get(symbol) or {}
    px, fair = q.get("price"), {}
    for k in ("pe", "pb"):
        if px and mid[k] and me.get(k) and good[k](me[k]):
            fair[k] = round(px * mid[k] / me[k], 2)
    rate = lambda k: place[k][0] / max(1, place[k][1] - 1) if place[k] else None
    dear, fine = [x for x in (rate("pe"), rate("pb")) if x is not None], [x for x in (rate("roe"), rate("grow")) if x is not None]
    out = {"group": group, "symbol": symbol, "rows": [{"symbol": s, **alive[s], "r60": (board.row(s) or {}).get("r60"), "price": (board.row(s) or {}).get("last")} for s in keep], "mid": mid, "place": place, "fair": fair, "price": px, "n": len(pool), "title": None}
    if dear and fine:
        a, b = sum(dear) / len(dear), sum(fine) / len(fine)
        cheap, strong = a < 0.42, b > 0.55
        out["title"] = ("Rẻ hơn phần lớn mã cùng ngành mà làm ăn không kém" if strong else "Rẻ hơn ngành, nhưng sinh lời hoặc tăng trưởng cũng kém hơn") if cheap else \
            ("Đắt hơn ngành, bù lại làm ăn tốt hơn" if strong else "Đắt hơn ngành mà chưa thấy nổi trội hơn") if a > 0.58 else ("Giá ngang ngành, làm ăn tốt hơn phần đông" if strong else "Giá ngang ngành, không có gì khác biệt lớn")
        out["call"] = "good" if a <= 0.58 and strong else "bad" if a > 0.58 and not strong else "flat"
    return out


def lines(d):
    """Vài dòng cho bot doanh nghiệp đọc."""
    if not d.get("title"):
        return []
    say = lambda k, name, f: f"{name} {f(d['rows'][next(i for i, r in enumerate(d['rows']) if r['symbol'] == d['symbol'])].get(k))}, cao hơn {d['place'][k][0]} trên {d['place'][k][1] - 1} mã khác, mức giữa của ngành {f(d['mid'][k])}." if d["place"].get(k) else None
    x, p = (lambda v: fmt.num(v, 1) + " lần"), (lambda v: fmt.pct(v))
    return [f"So với {d['n'] - 1} mã khác trong ngành {d['group']}: {d['title'].lower()}."] + [y for y in (say("pe", "P/E", x), say("pb", "P/B", x), say("roe", "ROE", p), say("grow", "Lợi nhuận 4 quý so với cùng kỳ", p)) if y]
