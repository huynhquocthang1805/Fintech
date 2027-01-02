"""Giá thị trường từ các nguồn công khai, mỗi loại dữ liệu có nguồn dự phòng.

Cổ phiếu: DNSE, VNDirect (lịch sử), VPS (bảng giá). Crypto: Binance, OKX.
"""
from __future__ import annotations

import http.client
import json
import re
import ssl
import threading
import time
import zlib
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from .ledger import working

VN_TZ = timezone(timedelta(hours=7))
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; so-giao-dich/1.0)", "Accept": "application/json, */*;q=0.8", "Accept-Encoding": "gzip"}      # VNDirect trả lỗi 406 nếu chỉ nhận json
HOURS = {"1h": 1, "4h": 4, "1d": 24, "1w": 168}
INDEX = {"vn": "VNINDEX", "crypto": "BTCUSDT"}
INDEX_NAME = {"vn": "VN-Index", "crypto": "Bitcoin"}
COINS = {
    "BTC": "Bitcoin", "ETH": "Ethereum", "BNB": "BNB", "SOL": "Solana", "XRP": "XRP", "DOGE": "Dogecoin", "ADA": "Cardano",
    "TRX": "TRON", "LINK": "Chainlink", "AVAX": "Avalanche", "TON": "Toncoin", "SUI": "Sui", "DOT": "Polkadot",
    "LTC": "Litecoin", "BCH": "Bitcoin Cash", "NEAR": "NEAR", "APT": "Aptos", "UNI": "Uniswap", "AAVE": "Aave",
    "ARB": "Arbitrum", "OP": "Optimism", "ATOM": "Cosmos", "FIL": "Filecoin", "ICP": "Internet Computer", "ETC": "Ethereum Classic",
    "XLM": "Stellar", "HBAR": "Hedera", "INJ": "Injective", "PEPE": "Pepe", "SHIB": "Shiba Inu",
}


class NotFound(Exception):
    """Nguồn trả lời được nhưng không có mã này."""


class Offline(Exception):
    """Không nguồn nào trả lời."""


def _context():
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except Exception:
        pass
    return ctx


_CTX = _context()


_DOWN = {}   # máy chủ vừa lỗi thì bỏ qua một lúc, để không phải chờ hết giờ ở từng mã


def unpack(r, limit=60_000_000):
    """Đọc thân trả lời, tự giải nén nếu nguồn có nén. Giới hạn độ dài để một trang lạ không làm đầy bộ nhớ."""
    data = r.read(limit)
    if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
        data = zlib.decompressobj(31).decompress(data, limit)
    return data


def fetch(url, timeout=12):
    host = urllib.parse.urlsplit(url).hostname
    if _DOWN.get(host, 0) > time.time():
        raise Offline(f"{host}: vừa lỗi, đang tạm bỏ qua")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout, context=_CTX) as r:
            return json.loads(unpack(r).decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (400, 404, 422):
            raise NotFound(url)
        _DOWN[host] = time.time() + 30
        raise Offline(f"{host}: HTTP {e.code}")
    except (OSError, ValueError, zlib.error, http.client.HTTPException) as e:
        _DOWN[host] = time.time() + 30
        raise Offline(f"{host}: {e}")


def first(*sources):
    """Thử lần lượt từng nguồn. Chỉ kết luận không có mã khi mọi nguồn trả lời được đều nói vậy."""
    missing, errors = 0, []
    for f in sources:
        try:
            return f()
        except NotFound:
            missing += 1
        except (Offline, KeyError, IndexError, TypeError, ValueError) as e:
            errors.append(str(e))
    if missing:
        raise NotFound()
    raise Offline("; ".join(errors))


def clean(market, text):
    s = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    if market == "crypto" and s and not re.search(r"(USDT|USDC)$", s[1:]):
        s += "USDT"
    return s[:20]


# ---------- đọc từng nguồn ----------

def _pack(rows):
    """rows: (nhãn ngày, giây unix, o, h, l, c, v), thêm khối lượng mua chủ động nếu nguồn có. Bỏ nến hỏng và nến trùng."""
    keys = ("d", "t", "o", "h", "l", "c", "v", "b")[:max((len(r) for r in rows), default=7)]
    out, seen = {k: [] for k in keys}, set()
    for d, t, o, h, l, c, v, *more in sorted(rows, key=lambda r: r[1]):
        o, h, l, c, v = float(o), float(h), float(l), float(c), float(v or 0)
        if d in seen or min(o, h, l, c) <= 0:
            continue
        seen.add(d)
        for k, x in zip(keys, (d, int(t), o, max(o, h, l, c), min(o, h, l, c), c, v, *map(float, more))):
            out[k].append(x)
    if not out["c"]:
        raise NotFound()
    return out


def _udf(j):
    if not j.get("t"):
        raise NotFound()
    return _pack([(datetime.fromtimestamp(t, VN_TZ).strftime("%Y-%m-%d"), t, o, h, l, c, v)
                  for t, o, h, l, c, v in zip(j["t"], j["o"], j["h"], j["l"], j["c"], j["v"])])


def _dnse(s, since=1325350800):
    kind = "index" if s in ("VNINDEX", "VN30", "HNX", "UPCOM") else "stock"
    return _udf(fetch(f"https://services.entrade.com.vn/chart-api/v2/ohlcs/{kind}?from={since}&to={int(time.time()) + 86400}&symbol={s}&resolution=1D"))


def _vndirect(s, since=1325350800):
    return _udf(fetch(f"https://dchart-api.vndirect.com.vn/dchart/history?resolution=D&symbol={s}&from={since}&to={int(time.time()) + 86400}"))


def _label(ms, tf):
    f = "%Y-%m-%d" if HOURS[tf] >= 24 else "%Y-%m-%dT%H:%M"
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime(f)


def _binance(host):
    def go(s, tf):
        rows, end = [], ""
        for _ in range(3):
            part = fetch(f"https://{host}/api/v3/klines?symbol={s}&interval={tf}&limit=1000{end}")
            rows = part + rows
            if len(part) < 1000:
                break
            end = f"&endTime={part[0][0] - 1}"
        return _pack([(_label(r[0], tf), r[0] / 1000, *r[1:6], r[9]) for r in rows])
    return go


def _okx_id(s):
    m = re.match(r"(.+?)(USDT|USDC)$", s)
    if not m:
        raise NotFound()
    return f"{m[1]}-{m[2]}"


def _okx(s, tf):
    bar, rows, after = {"1h": "1H", "4h": "4H", "1d": "1Dutc", "1w": "1Wutc"}[tf], [], ""
    for _ in range(5):
        j = fetch(f"https://www.okx.com/api/v5/market/candles?instId={_okx_id(s)}&bar={bar}&limit=300{after}")
        if j.get("code") != "0":
            raise NotFound()
        rows += j["data"]
        if len(j["data"]) < 300:
            break
        after = f"&after={j['data'][-1][0]}"
    return _pack([(_label(int(r[0]), tf), int(r[0]) / 1000, *r[1:6]) for r in rows])


def weekly(b):
    """Gộp nến ngày thành nến tuần, nhãn là thứ Hai của tuần đó."""
    out = {k: [] for k in b}
    for i, d in enumerate(b["d"]):
        x = date.fromisoformat(d)
        w = (x - timedelta(days=x.weekday())).isoformat()
        if out["d"] and out["d"][-1] == w:
            out["h"][-1], out["l"][-1] = max(out["h"][-1], b["h"][i]), min(out["l"][-1], b["l"][i])
            out["c"][-1] = b["c"][i]
            out["v"][-1] += b["v"][i]
        else:
            for k, v in (("d", w), ("t", b["t"][i]), ("o", b["o"][i]), ("h", b["h"][i]), ("l", b["l"][i]), ("c", b["c"][i]), ("v", b["v"][i])):
                out[k].append(v)
    return out


# ---------- giờ giao dịch ----------

def now_vn():
    return datetime.now(VN_TZ)


def session(market, at=None):
    """Trạng thái phiên: 'open', 'break' hoặc 'closed'."""
    if market == "crypto":
        return "open"
    n = at or now_vn()
    m = n.hour * 60 + n.minute
    if not working(n.date()) or m < 540 or m >= 900:
        return "closed"
    return "break" if 690 <= m < 780 else "open"


def last_closed(market, tf, bars, at=None):
    """Vị trí nến đã đóng gần nhất. Tín hiệu chỉ tính trên nến đã đóng để không đổi giữa phiên."""
    i = len(bars["c"]) - 1
    if market == "vn":
        n = at or now_vn()
        d = date.fromisoformat(bars["d"][i])
        end = d if tf == "1d" else d + timedelta(days=4)
        closed = (n.date(), n.hour) >= (end, 15)
    else:
        closed = (at.timestamp() if at else time.time()) >= bars["t"][i] + HOURS[tf] * 3600
    return i if closed else i - 1


# ---------- bộ lấy dữ liệu có lưu tạm ----------

class Market:
    def __init__(self, db):
        self.db = db
        self.pool = ThreadPoolExecutor(6)
        self.locks, self.guard = {}, threading.Lock()
        self.memo, self.quoted, self.status = {}, {}, {"vn": None, "crypto": None}
        self.signed = {}        # tín hiệu đã tính từng mã, mọi sổ dùng chung, xem service.signal
        self.listed = {}
        self.feed = None        # luồng giá trực tiếp, xem live.py

    def _lock(self, key):
        with self.guard:
            return self.locks.setdefault(key, threading.Lock())

    def _ttl(self, market, tf):
        if market == "vn":
            return 300 if session("vn") == "open" else 1200   # tín hiệu dùng nến đã đóng, giá mới lấy từ bảng giá
        return {"1h": 60, "4h": 120, "1d": 180, "1w": 600}[tf]

    def bars(self, market, symbol, tf="1d"):
        if market == "vn" and tf == "1w":
            return weekly(self.bars(market, symbol, "1d"))
        key = f"bars.{market}.{symbol}.{tf}"
        with self._lock(key):
            at, body = self.memo.get(key, (0, None))
            if body is None:
                at, body = self.db.cached(key)
            if body and time.time() - at < self._ttl(market, tf):
                self.memo[key] = (at, body)
                return body
            try:
                if market == "vn":
                    new = first(lambda: _dnse(symbol), lambda: _vndirect(symbol))
                else:
                    new = first(lambda: _binance("data-api.binance.vision")(symbol, tf), lambda: _binance("api.binance.com")(symbol, tf),
                                lambda: _okx(symbol, tf))
            except Offline as e:
                self.status[market] = str(e)
                if body:
                    self.memo[key] = (time.time() - self._ttl(market, tf) + 30, body)
                    return body
                raise
            self.status[market] = None
            self.memo[key] = (time.time(), new)
            self.db.keep(key, new)
            return new

    def many(self, market, symbols, tf="1d"):
        """Lấy nhiều mã cùng lúc, mã nào lỗi thì bỏ qua."""
        def one(s):
            try:
                return s, self.bars(market, s, tf)
            except (NotFound, Offline):
                return s, None
        return {s: b for s, b in self.pool.map(one, dict.fromkeys(symbols)) if b}

    def recent(self, symbol, days):
        """Giá cổ phiếu của chừng ấy ngày gần đây, gọn hơn nhiều so với lấy cả lịch sử."""
        since = int(time.time()) - days * 86400
        return first(lambda: _dnse(symbol, since), lambda: _vndirect(symbol, since))

    def index(self, market, tf="1d"):
        try:
            return self.bars(market, INDEX[market], tf)
        except (NotFound, Offline):
            return {k: [] for k in ("d", "t", "o", "h", "l", "c", "v")}

    # ----- giá mới nhất -----

    def quotes(self, market, symbols, ttl=None):
        """ttl: chấp nhận giá đã có sẵn cũ chừng ấy giây, bỏ trống thì lấy giá mới nhất."""
        symbols = [s for s in dict.fromkeys(symbols) if s and s != "VNINDEX"]
        ttl = ttl or (3 if session(market) == "open" else 45)
        now = time.time()
        need = [s for s in symbols if self.feed or now - self.quoted.get((market, s), (0, 0))[0] > ttl]
        if need:
            got = {}
            try:
                got = self.feed.quotes(market, need, ttl) if self.feed else self._quotes_vn(need) if market == "vn" else self._quotes_crypto(need)
            except (NotFound, Offline, KeyError, TypeError, ValueError):
                pass
            missing = [s for s in need if s not in got]
            if missing:
                for s, b in self.many(market, missing).items():
                    c = b["c"]
                    got[s] = {"price": c[-1], "ref": c[-2] if len(c) > 1 else c[-1], "at": b["d"][-1]}
            for s, q in got.items():
                self.quoted[market, s] = (now, q)
        return {s: self.quoted[market, s][1] for s in symbols if (market, s) in self.quoted}

    def _quotes_vn(self, symbols):
        out = {}
        for k in range(0, len(symbols), 40):
            for r in fetch("https://bgapidatafeed.vps.com.vn/getliststockdata/" + ",".join(symbols[k:k + 40]), 8):
                ref = float(r["r"])
                px = float(r["lastPrice"]) or ref
                if px > 0:
                    out[r["sym"]] = {"price": px, "ref": ref, "ceil": float(r["c"]), "floor": float(r["f"]),
                                     "o": float(r.get("openPrice") or 0), "h": float(r.get("highPrice") or 0), "l": float(r.get("lowPrice") or 0),
                                     "vol": float(r.get("lot") or 0) * 10, "traded": float(r["lastPrice"]) > 0,
                                     "board": {"UPX": "UPCOM", "STX": "HNX"}.get(r.get("marketId"), "HOSE")}
        return out

    def _quotes_crypto(self, symbols):
        """Hỏi theo lô 100 coin. Một mã không có thật làm hỏng cả lô, nên lô bị từ chối thì chẻ đôi để các mã còn lại vẫn có giá."""
        if len(symbols) > 100:
            return {s: q for k in range(0, len(symbols), 100) for s, q in self._quotes_crypto(symbols[k:k + 100]).items()}
        try:
            return self._ask_crypto(symbols)
        except NotFound:
            if len(symbols) < 2:
                return {}
            k = len(symbols) // 2
            return {**self._quotes_crypto(symbols[:k]), **self._quotes_crypto(symbols[k:])}

    def _ask_crypto(self, symbols):
        def binance(host):
            q = urllib.parse.quote(json.dumps(symbols, separators=(",", ":")))
            return {r["symbol"]: {"price": float(r["lastPrice"]), "ref": float(r["openPrice"]), "vol": float(r["volume"]), "h": float(r.get("highPrice") or 0) or None, "l": float(r.get("lowPrice") or 0) or None, "val": float(r.get("quoteVolume") or 0)}
                    for r in fetch(f"https://{host}/api/v3/ticker/24hr?symbols={q}&type=MINI", 8)}

        def okx():
            out = {}
            for s in symbols:
                j = fetch(f"https://www.okx.com/api/v5/market/ticker?instId={_okx_id(s)}", 8)
                if j.get("data"):
                    out[s] = {"price": float(j["data"][0]["last"]), "ref": float(j["data"][0]["open24h"]), "vol": float(j["data"][0]["vol24h"])}
            return out
        return first(lambda: binance("data-api.binance.vision"), lambda: binance("api.binance.com"), okx)

    def index_quote(self, market):
        if market == "crypto":
            q = self.quotes("crypto", ["BTCUSDT"]).get("BTCUSDT")
            return q and {"name": "Bitcoin", **q}
        at, q = self.quoted.get("index", (0, None))
        if self.feed and self.feed.mode["vn"] == "live" and self.feed.index_quote():
            return self.feed.index_quote()
        if time.time() - at < (4 if session("vn") == "open" else 60):
            return q
        try:
            rows = fetch("https://bgapidatafeed.vps.com.vn/getlistindexdetail/10,11,02,03", 8)
            r = next(x for x in rows if str(x.get("mc", "10")) == "10")
            q = {"name": "VN-Index", "price": float(r["cIndex"]), "ref": float(r["oIndex"])}
            for x in rows if self.feed else ():
                self.feed._index(x)
            if q["price"] <= 0:
                raise ValueError
        except (NotFound, Offline, KeyError, IndexError, TypeError, ValueError, StopIteration):
            c = self.index("vn")["c"]
            q = {"name": "VN-Index", "price": c[-1], "ref": c[-2]} if len(c) > 1 else None
        self.quoted["index"] = (time.time(), q)
        return q

    # ----- danh sách mã -----

    def symbols(self, market):
        if market == "crypto":
            return [{"s": k + "USDT", "n": v, "x": ""} for k, v in COINS.items()]
        with self._lock("symbols"):
            until, body = self.listed.get(market, (0, None))
            if time.time() < until:
                return body
            body, ok = self._load_symbols()
            self.listed[market] = (time.time() + (86400 if ok else 300), body)
            return body

    def _load_symbols(self):
        at, body = self.db.cached("symbols.vn2")
        fresh = bool(body) and time.time() - at < 3 * 86400
        if not fresh:
            try:
                body = sorted(first(_names_vnd, _names_ssi), key=lambda r: r["s"])
                self.db.keep("symbols.vn2", body)
                fresh = True
            except (NotFound, Offline, KeyError, TypeError):
                body = body or []
        return body, fresh

    def info(self, market, symbol):
        return next((r for r in self.symbols(market) if r["s"] == symbol), {"s": symbol, "n": "", "x": ""})


def _names_vnd():
    j = fetch("https://api-finfo.vndirect.com.vn/v4/stocks?q=type:STOCK,ETF,IFC~status:LISTED&fields=code,type,companyName,shortName,floor&size=3000", 20)
    return [{"s": r["code"], "n": r.get("companyName") or r.get("shortName") or "", "x": r.get("floor") or "", "k": r.get("type") or "STOCK"} for r in j["data"]]


def _names_ssi():
    """Dự phòng: bảng giá SSI cũng kèm tên công ty và sàn."""
    out = {}
    for ex in ("hose", "upcom"):
        for r in fetch(f"https://iboard-query.ssi.com.vn/stock/exchange/{ex}", 25)["data"]:
            s = r.get("stockSymbol") or ""
            fund = s.startswith(("E1", "FU"))
            if len(s) == 3 or fund:      # chứng quyền có mã dài hơn, không phải cổ phiếu
                out[s] = {"s": s, "n": r.get("companyNameVi") or r.get("clientName") or "", "x": (r.get("exchange") or ex).upper(), "k": "ETF" if fund else "STOCK"}
    if len(out) < 500:
        raise ValueError("danh sách mã")
    return list(out.values())


# ---------- quy định giao dịch ----------

def limit_of(market, board):
    """Biên độ trong ngày. Từ 28/12/2026 cổ phiếu niêm yết HNX chuyển hết về HOSE nên chỉ còn hai mức."""
    return None if market == "crypto" else 0.15 if board == "UPCOM" else 0.07


def tick_of(market, board, symbol, price):
    """Bước giá, cổ phiếu tính theo nghìn đồng."""
    if market == "crypto":
        for edge, t in ((1000, 0.01), (100, 0.01), (10, 0.001), (1, 0.0001), (0.01, 0.00001)):
            if price >= edge:
                return t
        return 0.00000001
    if board == "UPCOM":
        return 0.1
    if len(symbol) > 3:
        return 0.01
    return 0.01 if price < 10 else 0.05 if price < 50 else 0.1


def snap(x, tick, up=False):
    n = x / tick
    k = round(n) if abs(n - round(n)) < 1e-6 else int(n) + (1 if up else 0)
    return round(k * tick, 10)
