"""Cả thị trường cổ phiếu: giá mọi mã đang niêm yết, lịch sử gọn của từng mã và phần chấm nến, dòng tiền chạy ở phía sau.

Giá trong phiên: SSI iBoard (có mua bán chủ động, sổ lệnh, khối ngoại), dự phòng VPS rồi VNDirect.
Lịch sử: VNDirect trả nhiều phiên một lần cho mọi mã, DNSE trả chuỗi dài của từng mã. Lưu riêng ở thi-truong.npz, xóa đi thì lấy lại được.
"""
from __future__ import annotations

import os
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import candles, fmt, signals
from . import market as mk
from .info import FINFO
from .ml.nen import Nen

KEEP = 340       # số phiên giữ cho mỗi mã
BASE = 70        # lần đầu lấy chừng này phiên cho mọi mã
CHUNK = 10       # số phiên mỗi lần hỏi VNDirect
RICH = 1e9       # giao dịch trung bình từ mức này mỗi phiên mới lấy chuỗi dài và chấm điểm
MINI = 12        # số nến thu nhỏ vẽ trong bảng
SSI = "https://iboard-query.ssi.com.vn/stock"
VPS = "https://bgapidatafeed.vps.com.vn"
KEYS = ("o", "h", "l", "c", "v", "b", "s", "f")   # b, s: khối lượng mua, bán chủ động; f: khối ngoại ròng, tỷ đồng
STATIC = ("name", "floor", "group", "val20", "vol20", "last", "day", "r5", "r20", "r60", "r250", "hi", "lo", "rsi", "cmf", "mfi", "gom", "xa", "vwap", "f20", "f20p", "found", "mini", "rule", "key", "nen", "m50")
LIVE = ("price", "ref", "ceil", "floor", "o", "h", "l", "vol", "val", "buy", "sell", "foreign", "bid", "ask")
STABLE = {"USDC", "FDUSD", "TUSD", "USDP", "BUSD", "DAI", "EUR", "AEUR", "EURI", "USD1", "XUSD", "USDE", "BFUSD", "USDS", "RLUSD", "U", "GBP", "AUD", "TRY", "BRL"}


def num(x):
    """Số từ nguồn ngoài, có thể là chữ, trống hoặc chữ ATO, ATC."""
    try:
        v = float(x)
        return v if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


# ---------- kho lịch sử ----------

class Store:
    """Bảng (phiên, mã). Giá theo nghìn đồng đã điều chỉnh, ô trống là phiên không khớp lệnh."""

    def __init__(self, path):
        self.path, self.dates, self.names, self.long = path, [], [], {}
        self.A = {k: np.zeros((0, 0)) for k in KEYS}
        self.at = {}

    def load(self):
        try:
            with np.load(self.path, allow_pickle=False) as z:
                self.dates, self.names = [str(x) for x in z["dates"]], [str(x) for x in z["names"]]
                self.A = {k: z[k].astype(float) for k in KEYS}
                self.long = {s: str(d) for s, d in zip(self.names, z["long"]) if d}
            if any(self.A[k].shape != (len(self.dates), len(self.names)) for k in KEYS):
                raise ValueError("kích thước")
        except (OSError, KeyError, ValueError, EOFError, mk.zlib.error):
            self.dates, self.names, self.long, self.A = [], [], {}, {k: np.zeros((0, 0)) for k in KEYS}
        self.at = {s: i for i, s in enumerate(self.names)}

    def save(self):
        tmp = str(self.path) + ".moi.npz"
        kind = {"o": np.float64, "h": np.float64, "l": np.float64, "c": np.float64}
        try:
            np.savez_compressed(tmp, dates=np.array(self.dates, dtype=str), names=np.array(self.names, dtype=str), long=np.array([self.long.get(s, "") for s in self.names], dtype=str), **{k: self.A[k].astype(kind.get(k, np.float32)) for k in KEYS})
            os.replace(tmp, self.path)
        except OSError:
            traceback.print_exc()

    def span(self, dates, names):
        """Đổi sang trục ngày và danh sách mã mới, giữ lại phần trùng."""
        if dates == self.dates and names == self.names:
            return
        old, D = {d: i for i, d in enumerate(self.dates)}, len(dates)
        r = [(i, old[d]) for i, d in enumerate(dates) if d in old]
        c = [(j, self.at[s]) for j, s in enumerate(names) if s in self.at]
        for k in KEYS:
            x = np.full((D, len(names)), np.nan)
            if r and c:
                x[np.ix_([i for i, _ in r], [j for j, _ in c])] = self.A[k][np.ix_([i for _, i in r], [j for _, j in c])]
            self.A[k] = x
        self.dates, self.names, self.at = list(dates), list(names), {s: i for i, s in enumerate(names)}
        self.long = {s: d for s, d in self.long.items() if s in self.at}

    def put(self, s, b):
        """Thay cả cột giá của một mã bằng chuỗi vừa lấy, giữ nguyên phần mua bán chủ động và khối ngoại."""
        j, row = self.at[s], {d: i for i, d in enumerate(self.dates)}
        pick = [(i, row[d]) for i, d in enumerate(b["d"]) if d in row and b["v"][i] > 0]
        for k in "ohlcv":
            self.A[k][:, j] = np.nan
            if pick:
                self.A[k][[t for _, t in pick], j] = [b[k][i] for i, _ in pick]

    def series(self, s):
        """Chuỗi giá của một mã, bỏ các phiên không khớp lệnh."""
        j = self.at.get(s)
        if j is None:
            return None
        t = np.where(np.isfinite(self.A["c"][:, j]) & (self.A["v"][:, j] > 0))[0]
        return {"i": t, **{k: self.A[k][t, j] for k in "ohlcv"}}

    def bars(self, s):
        """Như Market.bars, để đưa vào các hàm sẵn có."""
        b = self.series(s)
        if b is None or not len(b["i"]):
            return None
        return {"d": [self.dates[i] for i in b["i"]], "t": [0] * len(b["i"]), **{k: b[k].tolist() for k in "ohlcv"}}

    def value(self, n=20):
        """Giá trị giao dịch trung bình mỗi phiên, đồng."""
        x = np.nan_to_num(self.A["c"][-n:] * self.A["v"][-n:])
        return x.sum(0) / max(1, len(x)) * 1000


# ---------- bảng cả thị trường ----------

class Board:
    def __init__(self, db, market, info):
        self.db, self.mk, self.info = db, market, info
        self.store, self.nen = Store(db.path.parent / "thi-truong.npz"), Nen()
        self.guard, self.busy, self.step, self.error, self.tried = threading.Lock(), False, "", None, 0
        self.rows, self.version, self.day, self.loaded = {}, "", None, False
        self.X, self.Xn = None, []            # đặc trưng nến phiên cuối của các mã đủ thanh khoản
        self.live_lock, self.live_memo, self.coin_memo = threading.Lock(), (0, {}, None, None), (0, {})
        self.parts = {}
        self.born = time.time()
        self.core = set()                     # nhóm mã gốc của bot học máy, luôn giữ chuỗi dài
        self.learner = None                   # bot học máy, để lấy thứ hạng
        self.after = None                     # việc chạy tiếp khi đã có dữ liệu mới
        self.feed = None                      # luồng giá trực tiếp, xem live.py
        self.codes = frozenset()              # mã có trong lần chụp cả thị trường gần nhất

    # ----- giá trong phiên -----

    def live(self):
        """(thời điểm, {mã: giá trị theo LIVE}, nguồn, ngày giao dịch). Mỗi nguồn hỏng thì chuyển sang nguồn sau."""
        ttl = 240 if mk.session("vn") != "open" else 90 if self.feed and self.feed.mode["vn"] == "live" else 16
        with self.live_lock:
            at, rows, src, day = self.live_memo
            if rows and time.time() - at < ttl:
                return self.live_memo
            for name, f in (("SSI", self._ssi), ("VPS", self._vps), ("VNDirect", self._vnd)):
                try:
                    got, d = f()
                    if len(got) >= 100:
                        self.codes = frozenset(got)
                        got = self.feed.merge(got, d) if self.feed else got
                        self.live_memo = (time.time(), got, name, d)
                        self._keep_flow(got, d)
                        return self.live_memo
                except (mk.Offline, mk.NotFound, KeyError, TypeError, ValueError, IndexError):
                    continue
            if rows:
                self.live_memo = (time.time() - ttl + 20, rows, src, day)
            return self.live_memo

    def common(self):
        """Giá của những mã ai cũng thấy. Kho giá trực tiếp còn có cả mã lạ mà chỉ một người đang giữ, như chứng quyền, không bày ra cho người khác."""
        return {s: r for s, r in self.live()[1].items() if s in self.codes}

    def _ssi(self):
        """Hai bảng của SSI khá nặng. UPCoM giao dịch thưa nên hỏi lại chậm hơn để đỡ tốn mạng."""
        out, day = {}, None
        for ex, ttl in (("hose", 0), ("upcom", 50)):
            at, rows = self.parts.get(ex, (0, None))
            if rows is None or time.time() - at >= ttl:
                self.parts[ex] = (time.time(), mk.fetch(f"{SSI}/exchange/{ex}", 25)["data"])
        for r in (r for _, rows in self.parts.values() for r in rows):
            x = self.ssi_row(r)
            if x:
                out[r["stockSymbol"]] = x
                day = max(day or "", str(r.get("tradingDate") or ""))
        return out, f"{day[:4]}-{day[4:6]}-{day[6:8]}" if day and len(day) == 8 else None

    @staticmethod
    def ssi_row(r):
        if str(r.get("stockType") or "s").lower() in ("w", "b", "f", "d") or len(r.get("stockSymbol") or "") < 3:   # bỏ chứng quyền, trái phiếu
            return None
        g = lambda k, m=1.0: (lambda v: None if v is None else v / m)(num(r.get(k)))
        ref, px = g("refPrice", 1000), g("matchedPrice", 1000)
        if not ref:
            return None
        bid, ask = (sum(num(r.get(f"best{i}{k}Vol")) or 0 for i in (1, 2, 3)) for k in ("Bid", "Offer"))
        fb, fs = g("buyForeignValue", 1e9), g("sellForeignValue", 1e9)
        return [px or ref, ref, g("ceiling", 1000), g("floor", 1000), g("openPrice", 1000), g("highest", 1000), g("lowest", 1000), g("nmTotalTradedQty") or 0 if px else 0, round((g("nmTotalTradedValue", 1e9) or 0), 3),
                g("stockBUVol"), g("stockSDVol"), None if fb is None or fs is None else round(fb - fs, 3), bid, ask]

    @staticmethod
    def vps_row(r):
        ref, px = num(r.get("r")), num(r.get("lastPrice"))
        if not ref:
            return None
        lv = lambda k: (num(str(r.get(k) or "").split("|")[1]) or 0) * 10 if str(r.get(k) or "").count("|") >= 1 else 0
        vol, avg = (num(r.get("lot")) or 0) * 10, num(r.get("avePrice"))
        fb, fs = num(r.get("fBValue")), num(r.get("fSValue"))
        return [px or ref, ref, num(r.get("c")), num(r.get("f")), num(r.get("openPrice")), num(r.get("highPrice")), num(r.get("lowPrice")), vol, round(vol * (avg or px or ref) / 1e6, 3), None, None,
                None if fb is None or fs is None else round((fb - fs) / 1e6, 3), sum(lv(k) for k in ("g1", "g2", "g3")), sum(lv(k) for k in ("g4", "g5", "g6"))]

    def _vps(self):
        names, out = [r["s"] for r in self.mk.symbols("vn")], {}

        def part(k):
            return mk.fetch(f"{VPS}/getliststockdata/" + ",".join(names[k:k + 45]), 15)
        with ThreadPoolExecutor(4) as pool:
            for rows in pool.map(part, range(0, len(names), 45)):
                for r in rows:
                    x = self.vps_row(r)
                    if x:
                        out[r["sym"]] = x
        return out, mk.now_vn().date().isoformat()

    def _vnd(self):
        day = mk.now_vn().date().isoformat()
        rows = mk.fetch(f"{FINFO}/stock_prices?q=type:STOCK,ETF,IFC~date:{day}&fields=code,basicPrice,ceilingPrice,floorPrice,open,high,low,close,nmVolume,nmValue&size=3000", 25)["data"]
        g = lambda r, k: num(r.get(k))
        return {r["code"]: [g(r, "close") or g(r, "basicPrice"), g(r, "basicPrice"), g(r, "ceilingPrice"), g(r, "floorPrice"), g(r, "open"), g(r, "high"), g(r, "low"), g(r, "nmVolume") or 0, round((g(r, "nmValue") or 0) / 1e9, 3), None, None, None, None, None]
                for r in rows if g(r, "basicPrice")}, day

    def _keep_flow(self, rows, day):
        """Hết phiên thì cất lượng mua bán chủ động thật của từng mã, vì không nguồn nào cho xem lại."""
        st = self.store
        if self.busy or not day or day not in st.dates[-3:] or mk.session("vn") != "closed" or (mk.now_vn().date().isoformat() == day and mk.now_vn().hour < 15):
            return
        t, new = st.dates.index(day), False
        for s, x in rows.items():
            j = st.at.get(s)
            if j is not None and x[9] is not None and x[10] is not None and x[7] and not np.isfinite(st.A["b"][t, j]):
                st.A["b"][t, j], st.A["s"][t, j], new = x[9], x[10], True
        if new:
            st.save()

    # ----- crypto -----

    def coins(self):
        """Mọi cặp USDT đang giao dịch trên Binance."""
        at, rows = self.coin_memo
        if rows and time.time() - at < 20:
            return rows
        for host in ("data-api.binance.vision", "api.binance.com"):
            try:
                out = {}
                for r in mk.fetch(f"https://{host}/api/v3/ticker/24hr?type=MINI", 25):
                    s, px, ref, val = r["symbol"], num(r["lastPrice"]), num(r["openPrice"]), num(r["quoteVolume"])
                    if s.endswith("USDT") and s[:-4] not in STABLE and px and ref and val and val > 1e4 and s.isascii():
                        out[s] = [px, ref, None, None, ref, num(r["highPrice"]), num(r["lowPrice"]), num(r["volume"]), val, None, None, None, None, None]
                if out:
                    self.coin_memo = (time.time(), out)
                    return out
            except (mk.Offline, mk.NotFound, KeyError, TypeError, ValueError):
                continue
        return rows

    # ----- trả về cho trang -----

    def table(self, market, have=""):
        if market == "crypto":
            rows = self.coins()
            names = {k + "USDT": v for k, v in mk.COINS.items()}
            return {"market": market, "v": "crypto", "cols": LIVE, "live": rows, "names": names, "error": None if rows else "Chưa lấy được giá. Kiểm tra mạng, phần mềm sẽ tự thử lại."}
        self.wake()
        at, _, src, day = self.live()
        live = self.common()
        ml, also = (self.learner.kept(), self.learner.busy) if self.learner else ({}, False)
        v = f"{self.version or '0'}.{ml.get('day')}.{ml.get('n')}"
        out = {"market": market, "v": v, "day": self.day, "busy": self.busy or also, "step": self.step if self.busy else f"Bot học máy: {self.learner.step[:1].lower()}{self.learner.step[1:]}" if also else "", "error": None if self.busy or also else self.error or (None if live or self.rows else "Chưa lấy được giá. Kiểm tra mạng, phần mềm sẽ tự thử lại."), "session": mk.session("vn"), "at": round(at), "source": src, "live_day": day, "cols": LIVE, "live": live}
        if have != v:
            out["static"] = {"cols": STATIC, "rows": self.rows or self._plain(), "notes": self.nen.notes(), "names": {k: [n, side] for k, (n, side, _) in candles.PATTERNS.items()},
                             "ml": {s: r["rank"] for s, r in (ml.get("rows") or {}).items()}, "mln": ml.get("n")}
        return out

    def _plain(self):
        """Chưa có lịch sử thì vẫn hiện đủ tên mã."""
        g = self.groups()
        return {r["s"]: [r["n"], r["x"], self._kind(r, g)] + [None] * (len(STATIC) - 3) for r in self.mk.symbols("vn")}

    @staticmethod
    def _kind(r, groups):
        return groups.get(r.get("s")) or ("Quỹ ETF, chứng chỉ quỹ" if r.get("k") in ("ETF", "IFC") else "")

    def groups(self):
        """{mã: ngành} theo phân ngành cấp 2 của VNDirect."""
        def load():
            out = {}
            for r in mk.fetch(f"{FINFO}/industry_classification?q=industryLevel:2&size=100", 20)["data"]:
                codes = r["codeList"].split(",") if isinstance(r["codeList"], str) else r["codeList"]
                for c in codes:
                    out[c.strip()] = r["vietnameseName"].strip()
            if len(out) < 300:
                raise ValueError("ngành")
            return out
        return self.info._keep("groups.vn", 7 * 86400, load) or (self.learner.profile["groups"] if self.learner and self.learner.profile else {})

    # ----- lịch sử, chạy ở phía sau -----

    def tick(self):
        """Gọi mỗi lần trang hỏi giá. Mới mở phần mềm thì nhường vài giây cho trang hiện lên trước."""
        if time.time() - self.born > 6:
            self.wake()

    def wake(self):
        """Có phiên mới đóng cửa thì cập nhật. Gọi bao nhiêu lần cũng được."""
        if self.busy or time.time() - self.tried < (60 if self.error else 5):
            return
        ix = self.mk.index("vn")
        k = mk.last_closed("vn", "1d", ix) if ix["d"] else -1
        if k < 0 or (self.day == ix["d"][k] and not self.error):
            return
        with self.guard:
            if self.busy:
                return
            self.busy, self.error, self.step, self.tried = True, None, "Đang mở kho giá", time.time()
        threading.Thread(target=self._run, args=(ix["d"][max(0, k + 1 - KEEP):k + 1],), daemon=True).start()

    def _run(self, days):
        try:
            self._update(days)
        except (mk.Offline, mk.NotFound):
            self.error = "Chưa lấy đủ lịch sử giá. Kiểm tra mạng, phần mềm sẽ tự thử lại."
        except Exception as e:
            traceback.print_exc()
            self.error = f"Phần chấm điểm gặp lỗi: {type(e).__name__}."
        finally:
            self.tried, self.busy = time.time(), False
        if not self.error:
            try:
                self.live_memo = (0, *self.live_memo[1:])
                self.live()          # cất lượng mua bán chủ động của phiên vừa xong
                if self.after:
                    self.after()
            except Exception:
                traceback.print_exc()

    def _days(self, lo, hi):
        """Giá đã điều chỉnh của mọi mã trong một khoảng phiên."""
        page, out = 1, []
        while True:
            j = mk.fetch(f"{FINFO}/stock_prices?q=type:STOCK,ETF,IFC~date:gte:{lo}~date:lte:{hi}&fields=code,date,adOpen,adHigh,adLow,adClose,nmVolume&size=20000&page={page}", 60)
            out += j["data"]
            if page >= int(j.get("totalPages") or 1) or page >= 5:
                return out
            page += 1

    def _update(self, days):
        st, day = self.store, days[-1]
        if not self.loaded:
            st.load()
            self.loaded = True
            if st.dates and st.dates[-1] >= days[-3 if len(days) > 2 else 0]:   # có kho cũ còn mới thì hiện ngay, cập nhật sau
                self._judge()
        old = st.dates[-1] if st.dates else ""
        names = sorted({r["s"] for r in self.mk.symbols("vn")} | {s for s in st.names if s in st.long})
        have = set(st.dates)
        fresh = [d for d in days if d > old] if old in days else days[-BASE:]
        fresh = sorted(set(fresh[-BASE:]) | {d for d in days[-BASE:] if d not in have})
        st.span(days, names)
        row, redo = {d: i for i, d in enumerate(days)}, set()
        parts, lost = [fresh[max(0, k - CHUNK):k] for k in range(len(fresh), 0, -CHUNK)], False
        try:
            for n, part in enumerate(parts):
                self.step = f"Đang lấy giá mọi mã, {min(len(fresh), (n + 1) * CHUNK)}/{len(fresh)} phiên"
                check = old if n == len(parts) - 1 and old in row else None    # lấy kèm phiên cuối đã có để biết mã nào vừa chia tách, trả cổ tức
                for r in self._days(min(part[0], check or part[0]), part[-1]):
                    j, t, c, v = st.at.get(r["code"]), row.get(r["date"]), num(r.get("adClose")), num(r.get("nmVolume"))
                    if j is None or t is None or not c or not v:
                        continue
                    if r["date"] == check:
                        was = st.A["c"][t, j]
                        if np.isfinite(was) and abs(c / was - 1) > 0.0015:
                            redo.add(r["code"])
                        continue
                    x = [num(r.get(k)) or c for k in ("adOpen", "adHigh", "adLow")]
                    for k, y in zip("ohlcv", (x[0], max(*x, c), min(*x, c), c, v)):
                        st.A[k][t, j] = y
        except (mk.Offline, mk.NotFound, KeyError, TypeError):
            lost = True      # nguồn cho cả thị trường không trả lời thì lấy từng mã đủ thanh khoản
        self._foreign(days[-20:])
        if len(fresh) > 5:
            self._judge()
        mine = {r["symbol"] for r in self.db.all("SELECT symbol FROM watch WHERE market='vn'")} | {r["symbol"] for r in self.db.all("SELECT DISTINCT symbol FROM tx WHERE market IN ('vn','vn.paper') AND symbol IS NOT NULL")}
        val = st.value()
        if lost:
            live = self.live()[1]
            val = np.maximum(val, [live[s][8] * 1e9 if s in live else 0.0 for s in names])
        need = [s for j, s in enumerate(names) if s in redo or ((lost or s not in st.long) and (val[j] >= RICH or s in mine or s in self.core))]
        need.sort(key=lambda s: -val[st.at[s]])
        self._long(need, day)
        self._judge()
        self.day = day
        st.save()

    def _long(self, need, day):
        """Chuỗi dài của từng mã, mã giao dịch nhiều lấy trước."""
        done, miss = [0], []

        def one(s):
            for k in range(3):
                try:
                    return s, self.mk.recent(s, int(KEEP * 1.46) + 30)
                except mk.NotFound:
                    return s, None
                except mk.Offline:
                    time.sleep(2 * (k + 1))
            return s, False
        with ThreadPoolExecutor(6) as pool:
            for s, b in pool.map(one, need):
                done[0] += 1
                self.step = f"Đang lấy lịch sử dài {done[0]}/{len(need)} mã"
                if b is False:
                    miss.append(s)
                    continue
                if b and b["d"][-1] >= self.store.dates[-5]:
                    self.store.put(s, b)
                self.store.long[s] = day
                if done[0] % 120 == 0:
                    self._judge()
                    self.store.save()
        if miss and len(miss) > len(need) * 0.2:
            raise mk.Offline("thiếu nhiều mã")

    def _foreign(self, days):
        """Khối ngoại mua bán ròng từng mã trong 20 phiên, tỷ đồng."""
        st = self.store
        row = {d: i for i, d in enumerate(st.dates)}
        need = [d for d in days if not np.isfinite(st.A["f"][row[d]]).any()]
        for k in range(0, len(need), CHUNK):
            self.step = "Đang lấy giao dịch khối ngoại"
            part = need[k:k + CHUNK]
            try:
                for r in mk.fetch(f"{FINFO}/foreigns?q=type:STOCK~tradingDate:gte:{part[0]}~tradingDate:lte:{part[-1]}&fields=code,tradingDate,netVal&size=20000", 45)["data"]:
                    j, t, v = st.at.get(r["code"]), row.get(r["tradingDate"]), num(r.get("netVal"))
                    if j is not None and t is not None and v is not None:
                        st.A["f"][t, j] = v / 1e9
            except (mk.Offline, mk.NotFound, KeyError, TypeError):
                return   # thiếu khối ngoại thì vẫn chấm được phần còn lại

    # ----- chấm điểm mọi mã -----

    def _judge(self):
        """Tính mọi cột phân tích từ lịch sử đang có."""
        st, T, info, group = self.store, len(self.store.dates), {r["s"]: r for r in self.mk.symbols("vn")}, self.groups()
        if not T:
            return
        val, reg, rows, X, Xn = st.value(), signals.regime(self.mk.index("vn")), {}, [], []
        r4 = lambda x, d=4: None if x is None or not np.isfinite(x) else round(float(x), d)
        for j, s in enumerate(st.names):
            who, b = info.get(s, {}), st.series(s)
            row = dict.fromkeys(STATIC)
            row.update(name=who.get("n", ""), floor=who.get("x", ""), group=self._kind(who, group), val20=round(float(val[j]) / 1e9, 2))
            rows[s] = row
            t, n = b["i"], len(b["i"])
            if not n:
                continue
            o, h, l, c, v = (b[k] for k in "ohlcv")
            back = lambda k: r4(c[-1] / c[-1 - k] - 1) if n > k else None
            row.update(last=r4(c[-1]), day=st.dates[t[-1]], vol20=round(float(np.nansum(np.where(np.isfinite(st.A["v"][-20:, j]), st.A["v"][-20:, j], 0)) / 20)), r5=back(5), r20=back(20), r60=back(60), r250=back(250), hi=r4(h[-250:].max()), lo=r4(l[-250:].min()), mini=mini(o, h, l, c))
            f = st.A["f"][-20:, j]
            if np.isfinite(f).any():
                row.update(f20=round(float(np.nansum(f)), 2), f20p=r4(np.nansum(f) / max(float(val[j]) * 20 / 1e9, 1e-6), 3))
            if n < 30 or t[-1] < T - 5:   # ngừng giao dịch lâu thì nến cũ không còn nghĩa
                continue
            g, hit = candles.gauges(o, h, l, c, v), candles.detect(o, h, l, c, v)
            row["m50"] = r4(c[-1] / c[-50:].mean() - 1) if n >= 50 else None
            row.update(cmf=r4(g["cmf20"][-1], 3), mfi=r4(g["mfi14"][-1], 3), gom=r4(g["gom"][-1], 0), xa=r4(g["xa"][-1], 0), vwap=r4(g["vwap20"][-1]))
            if t[-1] == T - 1:
                row["found"] = [k for k in candles.PATTERNS if hit[k][-1]]
            if val[j] < RICH:
                continue
            bars = {"d": [st.dates[i] for i in t], **{k: b[k].tolist() for k in "ohlcv"}}
            ind = signals.indicators(bars)
            row["rsi"] = r4(ind["rsi"][-1], 1) if ind["rsi"][-1] is not None else None
            sc = signals.scores(bars, ind, reg)[-1]
            if sc is not None:
                row["rule"] = int(sc)
                row["key"] = signals.verdict(int(sc), signals.far_from_ma(n - 1, bars, ind))[0]
            if n >= 65 and t[-1] == T - 1:
                X.append(candles.features(o[-90:], h[-90:], l[-90:], c[-90:], v[-90:])[-1])
                Xn.append(s)
        if len(X) >= 40:
            X = np.stack(X)
            for s, p in zip(Xn, rank(self.nen.raw(X))):
                rows[s]["nen"] = int(p)
            self.X, self.Xn = X, Xn
        self.rows = {s: [r[k] for k in STATIC] for s, r in rows.items()}
        self.version = f"{st.dates[-1]}.{int(time.time())}"

    # ----- cho trang phân tích và bot học máy -----

    def row(self, s):
        r = self.rows.get(s)
        return dict(zip(STATIC, r)) if r else None

    def scored(self):
        """Mọi mã đủ thanh khoản đã được quy tắc chấm, mã giao dịch nhiều đứng trước."""
        rows = [{"s": s, **dict(zip(STATIC, r))} for s, r in self.rows.items() if r[STATIC.index("rule")] is not None]
        return sorted(rows, key=lambda r: -r["val20"])

    def pick(self, kind):
        """Lọc nhanh cả thị trường cho trợ lý, mỗi mã một dòng."""
        if not self.rows:
            return ["Bảng cả thị trường chưa có dữ liệu."]
        live, got = self.common(), []
        for s, r in self.rows.items():
            x, q = dict(zip(STATIC, r)), dict(zip(LIVE, live[s])) if s in live else None
            if not q or not q["vol"] or (x["val20"] or 0) < 1:
                continue
            ch, both = q["price"] / q["ref"] - 1, (q["buy"] or 0) + (q["sell"] or 0)
            net, side = ((q["buy"] - q["sell"]) / both if both else 0), sum(candles.PATTERNS[k][1] for k in x["found"] or [])
            test, order = {
                "tang": (ch > 0, -ch), "giam": (ch < 0, ch), "tran": (bool(q["ceil"]) and q["price"] >= q["ceil"], -q["val"]), "san": (bool(q["floor"]) and q["price"] <= q["floor"], -q["val"]),
                "khoi_luong": (q["vol"] >= 2 * (x["vol20"] or 1e18), -q["vol"] / (x["vol20"] or 1e18)), "ben_mua": (net >= 0.25, -net), "ben_ban": (net <= -0.45, net),
                "khoi_ngoai_mua": ((x["f20"] or 0) > 0, -(x["f20"] or 0)), "khoi_ngoai_ban": ((x["f20"] or 0) < 0, x["f20"] or 0), "nen_tang": (side > 0, -(x["nen"] or 0)), "nen_giam": (side < 0, x["nen"] or 0),
                "diem_nen": ((x["nen"] or 0) >= 90, -(x["nen"] or 0)), "vuot_dinh": ("break_up" in (x["found"] or []), -q["val"])}.get(kind, (False, 0))
            if test:
                got.append((order, f"{s}: giá {fmt.price('vn', q['price'])}, {fmt.signed(ch * 100, 1)}%, giao dịch {fmt.num(q['val'], 1)} tỷ đồng, mua chủ động {fmt.pct((1 + net) / 2, 0)}" + (f", điểm nến {x['nen']}/100" if x["nen"] else "") + (f", khối ngoại 20 phiên {fmt.signed(x['f20'], 1)} tỷ" if x["f20"] else "") +
                            (f", nến: {', '.join(candles.PATTERNS[k][0] for k in x['found'])}" if x["found"] else "") + "."))
        got.sort(key=lambda r: r[0])
        return [f"Có {len(got)} mã khớp, tính trên các mã giao dịch từ 1 tỷ đồng mỗi phiên."] + [t for _, t in got[:15]]

    def rich(self, day):
        """Các mã đủ thanh khoản đã có chuỗi dài tới phiên day."""
        st = self.store
        if self.day != day or not st.dates:
            return []
        val = st.value()
        return [s for j, s in enumerate(st.names) if val[j] >= RICH and s in st.long]

    def lately(self, day, skip=(), n=130):
        """Mã từng đủ thanh khoản trong vài tháng qua, kèm chuỗi giá đang có. Bot học máy cần chúng để so từng ngày với đúng những mã có mặt ngày ấy."""
        st = self.store
        if self.day != day or len(st.dates) < 20:
            return {}
        v = np.cumsum(np.vstack([np.zeros(len(st.names)), np.nan_to_num(st.A["c"][-n:] * st.A["v"][-n:])]), 0)
        hot = ((v[20:] - v[:-20]) / 20 * 1000 >= RICH).any(0)
        got = {s: st.bars(s) for j, s in enumerate(st.names) if hot[j] and s not in skip}
        return {s: b for s, b in got.items() if b and len(b["d"]) >= 30}

    def bars(self, s, day):
        """Chuỗi dài tới phiên day, không có thì trả None."""
        if self.day != day or s not in self.store.long:
            return None
        b = self.store.bars(s)
        return b if b and len(b["d"]) >= 200 else None

    def active(self, s, n=20):
        """Mua bán chủ động đã cất của các phiên trước: [[ngày, mua, bán]]."""
        st, j = self.store, self.store.at.get(s)
        if j is None:
            return []
        b, k = st.A["b"][-n:, j], st.A["s"][-n:, j]
        return [[d, float(x), float(y)] for d, x, y in zip(st.dates[-n:], b, k) if np.isfinite(x) and np.isfinite(y)]


def rank(x):
    """Vị trí từ 1 đến 100 so với các mã khác, 100 là cao nhất."""
    order = np.empty(len(x))
    order[np.argsort(x, kind="stable")] = np.arange(len(x))
    return np.clip(np.ceil((order + 0.5) / len(x) * 100), 1, 100).astype(int)


def mini(o, h, l, c):
    """Mười hai cây nến cuối nén thành chuỗi chữ, bốn chữ một cây, thang 0 đến 88 theo khoảng giá đang vẽ."""
    o, h, l, c = (x[-MINI:] for x in (o, h, l, c))
    lo, hi = float(l.min()), float(h.max())
    k = 88 / (hi - lo) if hi > lo else 0
    return "".join(chr(35 + int(round((float(y) - lo) * k)) if k else 79) for i in range(len(c)) for y in (o[i], h[i], l[i], c[i]))
