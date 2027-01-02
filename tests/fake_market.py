"""Thị trường giả cho các bài kiểm tra: trả lời đúng dạng của từng nguồn giá mà không dùng internet.

Giá đi ngẫu nhiên nhưng lần nào chạy cũng ra đúng như vậy. Nguồn nào không có ở đây thì coi như đang mất mạng.
"""
import json
import random
import time
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from urllib.parse import parse_qs, urlsplit

from core import market as mk

BIG = ("ACB", "BID", "CTG", "FPT", "GAS", "HPG", "MBB", "MSN", "MWG", "SSI", "STB", "TCB", "VCB", "VHM", "VIC", "VNM")
LISTED = {**{s: "HOSE" for s in (*BIG, "DGC", "PNJ", "REE", "XYZ")}, **{f"Q{a}{b}": "UPCOM" for a in "ABCDEFGHIJ" for b in "ABCDEFGHIJKL"}}      # đủ nhiều để bảng giá coi là cả thị trường
RARE = ("CHPG2601", "CVNM2602")      # chứng quyền: có giá nhưng không có tên trong danh sách mã
COINS = tuple(mk.COINS) + ("ZZZ", "YYY")      # hai coin nhỏ không có tên trong phần mềm
START = {"VNINDEX": 1700, "VN30": 1900, "HNX": 260, "UPCOM": 120, "BTCUSDT": 90_000, "ETHUSDT": 3000, "PEPEUSDT": .00001, "SHIBUSDT": .00002}
BARS = 400


def sessions(crypto):
    """Các phiên đã đóng, cũ trước."""
    d, out = mk.now_vn().date() - timedelta(days=1), []
    while len(out) < BARS:
        if crypto or mk.working(d):
            out.append(d)
        d -= timedelta(days=1)
    return out[::-1]


@lru_cache(None)
def walk(s, today=None):
    """[(ngày, giây, mở, cao, thấp, đóng, khối lượng)]."""
    r, crypto, rows = random.Random(s), s.endswith("USDT"), []
    last = START.get(s) or r.uniform(10, 120)
    for d in sessions(crypto):
        o, c = last * (1 + r.gauss(0, .003)), last * (1 + r.gauss(.0003, .015))
        at = datetime(d.year, d.month, d.day, 0 if crypto else 2, tzinfo=timezone.utc)
        rows.append((d.isoformat(), int(at.timestamp()), o, max(o, c) * 1.004, min(o, c) * .996, c, r.uniform(2e5, 3e6)))
        last = c
    return rows


def known(s):
    return s in LISTED or s in RARE or s in START or s.endswith("USDT") and s[:-4] in COINS


def udf(q):
    s = q["symbol"]
    if q["resolution"] not in ("1D", "D"):
        raise mk.Offline("thị trường giả không có nến phút")
    if not known(s):
        raise mk.NotFound(s)
    rows = [r for r in walk(s) if r[1] >= int(q["from"])]
    return {k: [r[i] for r in rows] for k, i in zip("tohlcv", (1, 2, 3, 4, 5, 6))}


def vps(s):
    *_, (_, _, _, _, _, ref, _) = walk(s)
    px = ref * 1.01
    return {"sym": s, "r": ref, "c": ref * 1.07, "f": ref * .93, "lastPrice": px, "openPrice": ref, "highPrice": px, "lowPrice": ref, "avePrice": px, "lot": 50_000, "marketId": "UPX" if LISTED.get(s) == "UPCOM" else "STO", "fBValue": 2e9, "fSValue": 1e9}


def mini(s):
    last = walk(s)[-1]
    return {"symbol": s, "lastPrice": last[5] * 1.01, "openPrice": last[5], "highPrice": last[3] * 1.01, "lowPrice": last[4], "volume": last[6], "quoteVolume": last[6] * last[5] + 2e4}


def fetch(url, timeout=12):
    """Thay cho core.market.fetch."""
    u = urlsplit(url)
    q, tail = {k: v[0] for k, v in parse_qs(u.query).items()}, u.path.rsplit("/", 1)[-1]
    if "/ohlcs/" in u.path or u.path.endswith("/dchart/history"):
        return udf(q)
    if "/getliststockdata/" in u.path:
        return [vps(s) for s in tail.split(",") if s in LISTED or s in RARE]
    if "/getlistindexdetail/" in u.path:
        return [{"mc": "10", "cIndex": 1710.0, "oIndex": 1700.0, "vol": 5e8, "value": 1.5e7, "ot": "||1|200|50|150", "time": "15:00:00"}]
    if u.path == "/v4/stocks":
        return {"data": [{"code": s, "type": "STOCK", "companyName": f"Công ty {s}", "floor": x} for s, x in LISTED.items()]}
    if u.path.endswith("/klines"):
        if not known(q["symbol"]):
            raise mk.NotFound(q["symbol"])
        if "endTime" in q:
            return []
        return [[t * 1000, o, h, l, c, v, 0, 0, 0, v / 2] for _, t, o, h, l, c, v in walk(q["symbol"])]
    if u.path.endswith("/ticker/24hr"):
        want = json.loads(q["symbols"]) if "symbols" in q else [c + "USDT" for c in COINS]
        if not all(map(known, want)):
            raise mk.NotFound(url)
        return [mini(s) for s in want]
    raise mk.Offline(f"thị trường giả không có {u.hostname}")
