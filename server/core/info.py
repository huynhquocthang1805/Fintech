"""Tin tức, chỉ số tài chính và tâm lý thị trường làm dữ liệu đầu vào cho bot.

Tin cổ phiếu và chỉ số tài chính: VNDirect. Tin chung: RSS của các báo, do newsroom.py đọc theo nhịp. Crypto: Cointelegraph, chỉ số Fear & Greed.
"""
from __future__ import annotations

import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from xml.etree import ElementTree as ET

from . import market as mk
from . import news

FINFO = "https://api-finfo.vndirect.com.vn/v4"
# mã chỉ số: (tên, kiểu) với kiểu x: lần, %: tỷ lệ, d: số tiền, n: số
RATIOS = {
    "PRICE_TO_EARNINGS": ("P/E", "x"), "PRICE_TO_EARNINGS_AVG_CR_3Y": ("P/E trung bình 3 năm", "x"),
    "PRICE_TO_BOOK": ("P/B", "x"), "PRICE_TO_BOOK_AVG_CR_3Y": ("P/B trung bình 3 năm", "x"),
    "ROAE_TR_AVG5Q": ("ROE 4 quý gần nhất", "%"), "NET_MARGIN_TR": ("Biên lợi nhuận ròng 4 quý", "%"),
    "NET_SALES_TR_GRYOY": ("Doanh thu 4 quý so với cùng kỳ", "%"), "NET_SALES_QR_GRYOY": ("Doanh thu quý gần nhất so với cùng kỳ", "%"),
    "NET_PROFIT_TR_GRYOY": ("Lợi nhuận 4 quý so với cùng kỳ", "%"), "NET_PROFIT_QR_GRYOY": ("Lợi nhuận quý gần nhất so với cùng kỳ", "%"),
    "CFO_TR_GRYOY": ("Dòng tiền kinh doanh 4 quý so với cùng kỳ", "%"), "DEBT_EBITDA": ("Nợ vay trên EBITDA", "x"),
    "EQUITY_TO_ASSET_AQ": ("Vốn chủ trên tổng tài sản", "%"), "DIVIDEND_YIELD": ("Cổ tức trên thị giá", "%"),
    "MARKETCAP": ("Vốn hóa", "d"), "FOREIGN_OWNERSHIP": ("Khối ngoại sở hữu", "%"),
    "FOREIGN_BUY_VALUE_CR_WTD": ("Khối ngoại mua trong tuần", "d"), "FOREIGN_SELL_VALUE_CR_WTD": ("Khối ngoại bán trong tuần", "d"),
    "INFO_DISCLOSE": ("Số lần vi phạm công bố thông tin 12 tháng", "n"),
}
# (nguồn, nhóm, địa chỉ)
FEEDS = {"vn": (("CafeF", "Thị trường", "https://cafef.vn/thi-truong-chung-khoan.rss"), ("CafeF", "Doanh nghiệp", "https://cafef.vn/doanh-nghiep.rss"),
                ("CafeF", "Vĩ mô trong nước", "https://cafef.vn/vi-mo-dau-tu.rss"), ("CafeF", "Vĩ mô trong nước", "https://cafef.vn/tai-chinh-ngan-hang.rss"),
                ("CafeF", "Doanh nghiệp", "https://cafef.vn/bat-dong-san.rss"), ("CafeF", "Thế giới", "https://cafef.vn/tai-chinh-quoc-te.rss"),
                ("VnExpress", "Vĩ mô trong nước", "https://vnexpress.net/rss/kinh-doanh.rss"), ("Vietstock", "Doanh nghiệp", "https://vietstock.vn/830/chung-khoan/co-phieu.rss"),
                ("Vietnambiz", "Doanh nghiệp", "https://vietnambiz.vn/chung-khoan.rss"), ("VnEconomy", "Thị trường", "https://vneconomy.vn/chung-khoan.rss"), ("Người Quan Sát", "Thị trường", "https://nguoiquansat.vn/rss/chung-khoan")),
         "crypto": (("Cointelegraph", "Thị trường", "https://cointelegraph.com/rss"), ("CafeF", "Thế giới", "https://cafef.vn/tai-chinh-quoc-te.rss"))}
HALF = 1.5   # tin cứ sau chừng này ngày thì giảm một nửa sức nặng
MOOD = {"Extreme Fear": "cực kỳ sợ hãi", "Fear": "sợ hãi", "Neutral": "trung lập", "Greed": "tham lam", "Extreme Greed": "cực kỳ tham lam"}


# mã trùng với từ thường gặp thì chỉ nhận khi viết rõ là cổ phiếu
TWIN = {"HCM", "CEO", "CTD", "DIG", "SAM", "HAI", "VIP", "TIN", "CAN", "GAS", "BTC", "CII", "TOS", "AAA", "VND", "PAN", "TOT", "OIL", "NET", "PRO", "SEA", "TOP", "API", "ONE", "CAP", "VIX", "TCT", "BCC", "ICT", "PPP", "SSC", "BOT"}


def about(text, symbols):
    """Các mã được nhắc trong một đoạn tin."""
    out = set()
    for s in symbols:
        if s not in text:
            continue
        rx = rf"(?:[Cc]ổ phiếu|[Cc]hứng khoán|[Mm]ã|\(|HOSE:|HNX:|UPCoM:)\s*{s}(?!\w)|^\s*{s}\s*:" if s in TWIN and s != "GAS" else rf"(?<![\w.]){s}(?!\w)"
        if re.search(rx, text):
            out.add(s)
    return out


def raw(url, timeout=12):
    """Như market.fetch nhưng trả về văn bản, dùng cho RSS."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=mk.HEADERS), timeout=timeout, context=mk._CTX) as r:
            return mk.unpack(r, 3_000_000)
    except (OSError, ValueError, mk.zlib.error, mk.http.client.HTTPException) as e:
        raise mk.Offline(str(e))


def clean(text, limit=320):
    t = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()
    return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0] + "…"


def when(text):
    """Giờ đăng tin theo giờ Việt Nam. Có báo ghi GMT+7 thay vì +0700, có báo không ghi múi giờ."""
    try:
        at = parsedate_to_datetime(re.sub(r"(?:GMT|UTC)\s*\+\s*0?7(?::?00)?\b", "+0700", text))
    except (TypeError, ValueError, IndexError):
        return ""
    return (at.replace(tzinfo=mk.VN_TZ) if at.tzinfo is None else at.astimezone(mk.VN_TZ)).strftime("%Y-%m-%dT%H:%M")


def rss(data, source):
    out = []
    root = ET.fromstring(data)
    for it in root.iter("item"):
        get = lambda k: (it.findtext(k) or "").strip()
        at = when(get("pubDate"))
        if get("title"):
            out.append({"at": at, "source": source, "title": clean(get("title"), 200), "text": clean(get("description")), "url": get("link")})
    return out


def kept(db, key, ttl, load):
    """Lấy bản lưu trong db nếu còn mới, hỏng mạng thì dùng tạm bản cũ."""
    at, body = db.cached(key)
    if body is not None and time.time() - at < ttl:
        return body
    try:
        body = load()
        db.keep(key, body)
    except (mk.Offline, mk.NotFound, ET.ParseError, KeyError, TypeError, ValueError, IndexError):
        pass
    return body


class Info:
    def __init__(self, db):
        self.db = db
        self.pool = ThreadPoolExecutor(6)
        self.room, self.last_market = None, "vn"      # room: phòng tin, xem newsroom.py

    def _keep(self, key, ttl, load):
        return kept(self.db, key, ttl, load)

    def ratios(self, symbol):
        """{mã chỉ số: (giá trị, ngày)}; rỗng nếu không có."""
        def part(codes):
            try:
                j = mk.fetch(f"{FINFO}/ratios/latest?filter=ratioCode:{','.join(codes)}&where=code:{symbol}&order=reportDate")
                return {r["ratioCode"]: [float(r["value"]), r["reportDate"]] for r in j["data"] if r.get("value") is not None}
            except mk.NotFound:
                return {}

        def load():
            codes, got = list(RATIOS), {}
            for x in self.pool.map(part, [codes[k:k + 3] for k in range(0, len(codes), 3)]):   # hỏi nhiều chỉ số một lần thì nguồn này từ chối
                got.update(x)
            return got
        return self._keep(f"ratios.{symbol}", 12 * 3600, load) or {}

    def feed(self, market, days=8):
        """Tin báo chí mấy ngày gần đây, mới trước. Phòng tin đã đọc sẵn, chưa có gì thì đọc ngay một lượt."""
        since = (mk.now_vn() - timedelta(days=days)).isoformat()[:16]
        ask = lambda: self.db.all("SELECT at, source, title, text, url, grp AS 'group' FROM news WHERE market=? AND at>=? AND grp<>'Công bố' ORDER BY at DESC LIMIT 700", market, since)
        rows = ask()
        if not rows and self.room and time.time() - self.room.at[market] > 60:
            self.room.pull(market)
            rows = ask()
        return rows

    def pulse(self, market, known=()):
        """Nhịp tin tức: sắc thái chung theo nhóm, chuyện đang được nhắc nhiều, và các mã lên báo."""
        now, rows = mk.now_vn().replace(tzinfo=None), []
        for x in self.feed(market):
            if not x["at"]:
                continue
            age = max(0.0, (now - datetime.fromisoformat(x["at"])).total_seconds() / 86400)
            if age <= 7:
                s = news.score(x["title"], x["text"])
                tops_ = news.topics(x["title"], x["text"])   # tin không dính tới kinh tế thì gần như bỏ qua
                rows.append({**x, "score": round(s, 2), "label": news.label(s), "w": 0.5 ** (age / HALF) * (1.0 if tops_ or x["group"] == "Thị trường" else 0.1), "topics": tops_})
        rows = [x for x in rows if x["w"] > 0.02 or x["topics"]]
        if not rows:
            return None

        def mood(part):
            w = sum(x["w"] for x in part)
            return {"n": len(part), "index": round(sum(x["score"] * x["w"] for x in part) / w, 3) if w else 0.0, "good": sum(x["label"] == "good" for x in part), "bad": sum(x["label"] == "bad" for x in part)}
        groups, tops, tags = {}, {}, {}
        for x in rows:
            groups.setdefault(x["group"], []).append(x)
            for t in x["topics"]:
                tops.setdefault(t, []).append(x)
        for x in rows:
            hit = about(x["title"] + " " + x["text"], known)
            head = set(news.topics(x["title"], ""))   # xét riêng tiêu đề: bài đời sống hay nhắc tiền bạc trong phần tóm tắt
            x["near"] = 1.6 if hit or head & {"Thị trường chứng khoán", "Lãi suất và tiền tệ", "Kết quả kinh doanh"} else 1.0 if head - {"Pháp lý và vi phạm"} or x["group"] == "Thị trường" else 0.15
            for s in hit:
                tags.setdefault(s, []).append(x)
        slim = lambda x: {k: x[k] for k in ("at", "source", "title", "url", "label", "score", "group")}
        stories = [[rows[i] for i in g] for g in news.cluster(rows[:220])]
        stories = [g for g in stories if max(x["near"] for x in g) >= 1] or stories   # bỏ chuyện không dính tới kinh tế
        stories.sort(key=lambda g: -sum(x["w"] * x["near"] * (0.35 + abs(x["score"])) for x in g))
        out = {"all": mood(rows), "groups": [{"name": k, **mood(v)} for k, v in groups.items()], "topics": sorted(({"name": k, **mood(v)} for k, v in tops.items() if len(v) >= 2), key=lambda t: -t["n"])[:8],
               "stories": [{**slim(max(g, key=lambda x: abs(x["score"]))), "count": len(g)} for g in stories[:12]], "tags": sorted(({"symbol": k, **mood(v)} for k, v in tags.items()), key=lambda t: (-t["n"], t["symbol"]))[:14]}
        past = self.db.get(f"news.index.{market}") or {}
        past[now.date().isoformat()] = [out["all"]["index"], out["all"]["n"]]
        self.db.put(f"news.index.{market}", dict(sorted(past.items())[-400:]))
        out["path"] = [[d, *v] for d, v in sorted(past.items())[-60:]]
        return out

    def news(self, market, symbol, name="", limit=10):
        """Tin nhắc tới một mã, mới trước."""
        out = []
        if market == "vn":
            def load():
                q = "&fields=newsTitle,newsAbstract,newsDate,newsTime,newsSource,newsUrl"
                j = mk.fetch(f"{FINFO}/news?q=tagCodes:{symbol}&sort=newsDate:desc,newsTime:desc&size=12{q}")
                return [{"at": f"{r['newsDate']}T{(r.get('newsTime') or '00:00')[:5]}", "source": r.get("newsSource") or "VNDirect",
                         "title": clean(r["newsTitle"], 200), "text": clean(r.get("newsAbstract")), "url": r.get("newsUrl") or ""} for r in j["data"] if r.get("newsTitle")]
            out += self._keep(f"news.{symbol}", 300, load) or []
            hit = lambda t: bool(about(t, [symbol]))
        else:
            pat = re.compile(r"(?<!\w)(" + "|".join(re.escape(w) for w in (symbol.replace("USDT", ""), name) if len(w) > 1) + r")(?!\w)")
            hit = lambda t: bool(pat.search(t))
        out += self.db.all("SELECT at, source, title, text, url FROM news WHERE market=? AND syms LIKE ? ORDER BY at DESC LIMIT 20", market, f"%,{symbol.replace('USDT', '')},%")
        out += [{k: x[k] for k in ("at", "source", "title", "text", "url")} for x in self.feed(market) if hit(x["title"] + " " + x["text"])]
        seen, keep = set(), []
        for x in sorted(out, key=lambda x: x["at"], reverse=True):
            k = re.sub(r"\W", "", x["title"].lower())[:60]
            if k not in seen:
                seen.add(k)
                keep.append({**x, "label": news.label(news.score(x["title"], x["text"]))})
        return keep[:limit]

    def mood(self):
        """Chỉ số sợ hãi và tham lam của crypto, 0 đến 100."""
        def load():
            d = mk.fetch("https://api.alternative.me/fng/?limit=8")["data"]
            return {"value": int(d[0]["value"]), "label": MOOD.get(d[0]["value_classification"], d[0]["value_classification"]), "week": int(d[-1]["value"])}
        return self._keep("mood", 3600, load)

    # ----- lịch sự kiện -----

    def events(self):
        """Quyền cổ đông sắp tới của mọi mã: cổ tức, phát hành, họp, niêm yết thêm."""
        def load():
            a, b = (mk.now_vn() - timedelta(days=4)).date().isoformat(), (mk.now_vn() + timedelta(days=75)).date().isoformat()
            j = mk.fetch(f"{FINFO}/events?q=effectiveDate:gte:{a}~effectiveDate:lte:{b}~locale:VN&sort=effectiveDate:asc&size=1500", 25)
            out = []
            for r in j["data"]:
                kind = EVENTS.get(r.get("type"))
                if kind and len(r.get("code") or "") == 3:
                    out.append({"s": r["code"], "k": kind[0], "name": kind[1], "day": r["effectiveDate"], "pay": r.get("actualDate"), "cash": r.get("dividend"), "ratio": r.get("ratio"), "price": r.get("price"), "from": r.get("tradingStartDate"), "to": r.get("tradingEndDate"), "note": clean(r.get("note"), 160)})
            return sorted(out, key=lambda e: e["day"])
        return self._keep("events.vn", 2 * 3600, load) or []

    def world(self):
        """Chỉ số thế giới, hàng hóa, tỷ giá trong ngày, trễ chừng 10 đến 15 phút. Nguồn không trả lời thì bỏ qua."""
        def one(x):
            code, name, unit, d = x
            try:
                m = mk.fetch(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(code)}?interval=5m&range=1d", 10)["chart"]["result"][0]["meta"]
                return {"id": code, "name": name, "unit": unit, "d": d, "price": float(m["regularMarketPrice"]), "ref": float(m["chartPreviousClose"]), "at": int(m["regularMarketTime"])}
            except (mk.Offline, mk.NotFound, KeyError, TypeError, IndexError, ValueError):
                return None

        def load():
            got = [x for x in self.pool.map(one, WORLD) if x]
            if not got:
                raise mk.Offline("yahoo")
            return got
        return self._keep("world", 60, load) or []


EVENTS = {"DIVIDEND": ("cash", "Cổ tức tiền"), "STOCKDIV": ("stock", "Cổ tức cổ phiếu"), "KINDDIV": ("stock", "Thưởng cổ phiếu"), "BONUS": ("stock", "Thưởng cổ phiếu"), "ISSUE": ("issue", "Phát hành thêm"), "MEETING": ("meet", "Họp cổ đông"), "meetingRight": ("meet", "Chốt danh sách họp cổ đông"),
          "POLL": ("meet", "Lấy ý kiến cổ đông"), "LISTED": ("more", "Cổ phiếu mới vào giao dịch"), "delisted": ("off", "Hủy niêm yết"), "delistedUpcom": ("off", "Rời UPCoM"), "delistedHose": ("off", "Hủy niêm yết"), "delistedHnx": ("off", "Hủy niêm yết")}
WORLD = (("ES=F", "S&P 500 tương lai", "", 0), ("^VIX", "VIX", "", 2), ("^TNX", "Lợi suất Mỹ 10 năm", "%", 2), ("DX-Y.NYB", "Chỉ số USD", "", 2), ("VND=X", "USD/VND", "", 0), ("BZ=F", "Dầu Brent", "", 2), ("GC=F", "Vàng", "", 0), ("^N225", "Nikkei 225", "", 0), ("000001.SS", "Thượng Hải", "", 0), ("BTC-USD", "Bitcoin", "", 0))
