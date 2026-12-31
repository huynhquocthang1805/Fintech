"""Ghép sổ lệnh, giá thị trường và phần tư vấn thành dữ liệu cho giao diện."""
from __future__ import annotations

import math
import re
import threading
from datetime import datetime, timedelta

from . import coach, fmt, holidays, ledger, pressure, sheet, signals, tidy
from .market import INDEX, INDEX_NAME, NotFound, Offline, clean, last_closed, limit_of, now_vn, session, tick_of, snap

MARKETS = ("vn", "crypto")
FRAMES = {"vn": ("1d", "1w"), "crypto": ("1h", "4h", "1d", "1w")}


class Bad(Exception):
    """Lỗi do dữ liệu nhập, hiện nguyên văn cho người dùng."""


KINDS = {"buy": "Mua", "sell": "Bán", "div": "Cổ tức tiền", "bonus": "Cổ phiếu thưởng", "deposit": "Nạp tiền", "withdraw": "Rút tiền"}


def told(market, t):
    """Một lệnh viết thành câu ngắn cho nhật ký."""
    name = (t["symbol"] or "").replace("USDT", "") if market == "crypto" else t["symbol"]
    if t["kind"] in ("buy", "sell"):
        fee = (t["fee"] or 0) + (t["tax"] or 0)
        late = f". Tiền về trưa {fmt.day(ledger.settle_day(t['ts']).isoformat())}" if t["kind"] == "sell" and market == "vn" else ""
        return f"{KINDS[t['kind']]} {fmt.qty(t['qty'])} {name} giá {fmt.price(market, t['price'])}, phí{' và thuế' if t['tax'] else ''} {fmt.money(market, fee)}{late}"
    if t["kind"] == "bonus":
        return f"Nhận {fmt.qty(t['qty'])} cổ phiếu thưởng {name}"
    return KINDS[t["kind"]] + (f" {name}" if name else "")


def moved(market, t):
    """Tiền thay đổi vì một lệnh."""
    value = (t["qty"] or 0) * (t["price"] or 0) * ledger.UNIT[market]
    return {"buy": -value - (t["fee"] or 0), "sell": value - (t["fee"] or 0) - (t["tax"] or 0), "div": (t["amount"] or 0) - (t["tax"] or 0), "deposit": t["amount"], "withdraw": -(t["amount"] or 0)}.get(t["kind"])


class Service:
    book = "real"

    def __init__(self, db, market, bus=None):
        self.db, self.mk, self.bus = db, market, bus
        self.memo, self.guard = market.signed if market else {}, threading.Lock()
        self.watcher = None        # người canh giá, xem guard.py

    # ---------- nhật ký và sổ tiền ----------

    def hold(self, market):
        """Tiền đang giữ cho các lệnh chờ khớp. Sổ thật không có."""
        return 0.0

    def free(self, market):
        """Tiền dùng được ngay: trừ tiền bán chưa về và tiền giữ cho lệnh chờ."""
        b = ledger.build(self.db.txs(market), market, now_vn().isoformat()[:16])
        return b["cash"] - b["coming"] - self.hold(market)

    def jot(self, market, kind, text, symbol=None, change=None, **more):
        self.db.note(market, kind, text, symbol, change, self.free(market), **more)

    def jot_tx(self, market, tid):
        t = next((x for x in self.db.txs(market) if x["id"] == tid), None)
        if t:
            late = "" if t["ts"][:10] == now_vn().date().isoformat() else f". Lệnh của ngày {fmt.day(t['ts'])}"      # ghi bù lệnh cũ thì nói rõ ngày giao dịch
            self.jot(market, t["kind"], told(market, t) + late, t["symbol"], moved(market, t), key=f"tx.{tid}")

    def arrivals(self, market):
        """Tới trưa T+2 thì ghi tiền bán, cổ phiếu mua đã về. Mỗi khoản một lần."""
        if market != "vn":
            return
        now, old = now_vn().isoformat()[:16], (now_vn() - timedelta(days=20)).isoformat()[:16]      # qua Tết, T+2 có thể dài tới 11 ngày
        txs = self.db.txs(market)
        near = [t for t in txs if t["kind"] in ("buy", "sell") and old <= t["ts"] and ledger.due_at(t["ts"]) <= now]
        if not near:
            return
        after = {(r["id"], r["kind"]): r["free"] for r in ledger.flow(txs, market, now)}
        for t in near:
            due, d = ledger.due_at(t["ts"]), fmt.day(t["ts"])
            if t["kind"] == "sell":
                self.db.note(market, "settle", f"Tiền bán {fmt.qty(t['qty'])} {t['symbol']} ngày {d} đã về", t["symbol"], moved(market, t), after.get((t["id"], "settle")), at=due, key=f"ve.{t['id']}")
            else:
                self.db.note(market, "settle", f"{fmt.qty(t['qty'])} {t['symbol']} mua ngày {d} đã về, bán được từ phiên chiều", t["symbol"], at=due, key=f"ve.{t['id']}")

    def seed(self, market):
        """Sổ có từ trước khi có nhật ký thì dựng lại nhật ký từ các lệnh đã ghi."""
        txs = self.db.txs(market)
        if not txs or self.db.notes(market, 1):
            return
        after = {(r["id"], r["kind"]): r["free"] for r in ledger.flow(txs, market, "9999")}
        for t in txs:
            self.db.note(market, t["kind"], told(market, t), t["symbol"], moved(market, t), after.get((t["id"], t["kind"])), at=t["ts"], key=f"tx.{t['id']}")

    def history(self, market):
        """Mọi thứ cho trang Lịch sử: lệnh, sổ tiền và nhật ký thao tác."""
        txs, now, hold = self.db.txs(market), now_vn().isoformat()[:16], self.hold(market)
        b = ledger.build(txs, market, now)
        return {"tx": txs[::-1], "cash": ledger.flow(txs, market, now), "log": self.recent(market, 400), "orders": self.db.orders(market)[::-1] if self.book == "paper" else [], "hold": hold, "book": self.book,
                "free": b["cash"] - b["coming"] - hold, "coming": b["coming"], "due": b["due"], "invested": b["invested"], "fees": b["fees"], "realized": b["realized_total"]}

    def recent(self, market, n):
        return [{k: v for k, v in r.items() if k != "body"} for r in self.db.notes(market, n)]

    # ---------- tín hiệu ----------

    def signal(self, market, symbol, tf="1d"):
        """Chỉ báo và điểm số, chỉ tính lại khi có nến mới."""
        bars, index = self.mk.bars(market, symbol, tf), self.mk.index(market, tf)
        i = last_closed(market, tf, bars)
        key, src, k = (market, symbol, tf), bars, self.basis(symbol) if market == "vn" else 1.0
        old = self.memo.get(key)
        if old and old["src"] is src and old["k"] == k and old["index"] is index and old["i"] == i:
            return old
        if k != 1:
            bars = {**bars, **{f: [round(x * k, 4) for x in bars[f]] for f in "ohlc"}}
        ind, reg = signals.indicators(bars), self.regime(market, tf, index)
        sc = signals.scores(bars, ind, reg)
        ok = i >= 0 and sc[i] is not None
        out = {"bars": bars, "src": src, "k": k, "index": index, "ind": ind, "reg": reg, "sc": sc, "i": i, "score": math.trunc(sc[i]) if ok else None,   # cắt phần lẻ để số hiện ra luôn khớp với ngưỡng mua bán
              
               "far": signals.far_from_ma(i, bars, ind) if ok else 0.0}
        self.memo[key] = out
        return out

    def regime(self, market, tf, index):
        """Thị trường chung từng ngày. Mọi mã dùng chung một bảng, chỉ số có nến mới thì mới tính lại."""
        old = self.memo.get((market, "regime", tf))
        if not old or old[0] is not index:
            old = self.memo[market, "regime", tf] = (index, signals.regime(index))
        return old[1]

    def basis(self, symbol):
        """Tối trước ngày giao dịch không hưởng quyền, nguồn lịch sử đã hạ mọi giá cũ còn bảng giá vẫn giữ giá vừa đóng cửa.
        Trả về hệ số đưa lịch sử về mặt bằng giá của phiên vừa xong, bình thường là 1."""
        q, b = self.mk.quoted.get(("vn", symbol), (0, None))[1], self.mk.memo.get(f"bars.vn.{symbol}.1d", (0, None))[1]
        if not q or not b or not b["d"] or not q.get("traded") or session("vn") != "closed" or b["d"][-1] != self.mk.index("vn")["d"][-1]:
            return 1.0
        r = [q[a] / b[z][-1] for a, z in (("o", "o"), ("h", "h"), ("l", "l"), ("price", "c")) if q.get(a) and b[z][-1]]
        return r[-1] if len(r) == 4 and abs(r[-1] - 1) > 0.008 and max(r) / min(r) < 1.01 else 1.0      # cả bốn giá lệch cùng một tỷ lệ mới là điều chỉnh, không phải nguồn khớp trễ

    def _quiet(self, market, symbol, tf="1d"):
        try:
            return self.signal(market, symbol, tf)
        except (NotFound, Offline):
            return None

    # ---------- trang danh mục ----------

    def state(self, market, extra=()):
        conf, txs = self.db.conf(market), self.db.txs(market)
        book = ledger.build(txs, market, now_vn().isoformat()[:16])
        assumed = book["invested"] <= 0 and book["cash"] < 0   # chưa ghi vốn: tạm coi vốn vừa bằng số tiền đã mua
        if assumed:
            book = {**book, "invested": -book["cash"], "cash": 0.0, "coming": 0.0, "due": []}
        hold = self.hold(market)
        plans = self.db.plans(market)
        watch = self.watched(market)
        alerts = self.db.all("SELECT * FROM alert WHERE market=? ORDER BY hit IS NOT NULL, id DESC", market)
        held = list(book["positions"])
        quotes = self.mk.quotes(market, held + watch + [a["symbol"] for a in alerts if not a["hit"]] + [clean(market, s) for s in extra])
        rows, unit = [], ledger.UNIT[market]
        self.mk.many(market, held)
        ix = self.mk.index(market)
        since = (now_vn() - timedelta(days=1)).isoformat()[:16] if market == "crypto" else ix["d"][-1] if ix["d"] else "9"
        for s, p in book["positions"].items():
            q, sg, plan = quotes.get(s) or {}, self._quiet(market, s), plans.get(s) or {}
            px = q.get("price")
            row = {"symbol": s, "name": self.mk.info(market, s)["n"], "qty": p["qty"], "pending": p["pending"], "avg": p["avg"],
                   "cost": p["cost"], "opened": p["opened"][:10], "tag": p["tag"], "price": px, "quote": q,
                   "value": p["qty"] * (px if px is not None else p["avg"]) * unit, "stop": plan.get("stop"), "target": plan.get("target"),
                   "score": None, "label": None, "key": None, "trail": None}
            row["pnl"] = row["value"] - p["cost"]
            row["ret"] = row["pnl"] / p["cost"] if p["cost"] > 0 else 0.0
            row["day"] = self._today(p, px, q["ref"], since) * unit if px is not None and q.get("ref") else 0.0
            row["new"] = self._new(p, since)
            if sg and sg["score"] is not None:
                row["score"] = sg["score"]
                row["key"], row["label"] = signals.verdict(sg["score"], sg["far"], holding=True)
            if sg:
                t = coach.trailing_stop(sg["bars"], sg["ind"], p["opened"], p["avg"])
                row["trail"] = self._snap(market, s, q, t) if t and t > 0 else None
            row["at_risk"] = coach.at_risk(market, row, conf)
            rows.append(row)
        stock = sum(r["value"] for r in rows)
        equity = book["cash"] + stock
        if abs(equity) < (1 if market == "vn" else 0.01):
            equity = 0.0
        for r in rows:
            r["weight"] = r["value"] / equity if equity > 0 else 0.0
        rows.sort(key=lambda r: -r["value"])
        side = self.regime(market, "1d", ix).get(ix["d"][-1]) if ix["d"] else None
        fired = self._fire(alerts, quotes)
        return {
            "market": market, "book": self.book, "conf": conf, "session": session(market), "next": ledger.trade_day(now_vn()).isoformat() if market == "vn" else None, "settle": ledger.settle_day(ledger.trade_day(now_vn()).isoformat()).isoformat() if market == "vn" else None, "now": now_vn().isoformat(timespec="minutes"), "log": self.recent(market, 8),
            "index": self.mk.index_quote(market), "side": side, "error": self.mk.status[market],
            "summary": {"equity": equity, "cash": book["cash"], "free": book["cash"] - book["coming"] - hold, "coming": book["coming"], "due": book["due"], "hold": hold, "stock": stock, "unreal": sum(r["pnl"] for r in rows),
                        "realized": book["realized_total"], "invested": book["invested"], "day": sum(r["day"] for r in rows),
                        "at_risk": sum(r["at_risk"] or 0 for r in rows), "no_stop": sum(not r["stop"] for r in rows), "fees": book["fees"]},
            "positions": rows, "todo": coach.todo(market, book, rows, equity, conf, side, INDEX_NAME[market], assumed) + self._calendar(market) if txs else [],
            "watch": watch, "quotes": quotes, "alerts": alerts, "fired": fired, "count": len(txs), "demo": any(t["demo"] for t in txs),
        }

    @staticmethod
    def _calendar(market):
        """Thiếu lịch nghỉ lễ thì nói ra ở mục Cần xử lý và trong bản tin, không lẳng lặng tính bừa ngày hàng và tiền về."""
        say = market == "vn" and holidays.warning(now_vn().date())
        return [{"level": 1, "symbol": None, "text": say, "action": None}] if say else []

    @staticmethod
    def _today(p, px, ref, since):
        """Lãi/lỗ trong phiên: phần mua ngay trong phiên tính từ giá mua, phần còn lại tính từ giá tham chiếu."""
        fresh, paid = Service._new(p, since)
        return (p["qty"] - fresh) * (px - ref) + fresh * (px - paid)

    @staticmethod
    def _new(p, since):
        """[khối lượng mua trong phiên, giá mua trung bình của phần đó]"""
        new = [(n, c) for ts, n, c in p["lots"] if ts >= since and c]
        return [min(sum(n for n, _ in new), p["qty"]), sum(n * c for n, c in new) / sum(n for n, _ in new) if new else 0.0]

    def _snap(self, market, s, q, x):
        return snap(x, tick_of(market, q.get("board") or self.mk.info(market, s)["x"], s, x))

    def _fire(self, alerts, quotes):
        """Cảnh báo giá đã chạm. Có người canh (guard.py) thì để người canh báo, tránh báo hai lần."""
        out = []
        for a in alerts:
            px = (quotes.get(a["symbol"]) or {}).get("price")
            if a["hit"] or px is None:
                continue
            if px >= a["price"] if a["op"] == ">=" else px <= a["price"]:
                a["hit"] = now_vn().isoformat(timespec="minutes")
                if self.watcher:
                    self.watcher.fire(a["market"], a, px)
                else:
                    self.db.run("UPDATE alert SET hit=? WHERE id=?", a["hit"], a["id"])
                out.append({**a, "now": px})
        return out

    def prices(self, market, txs):
        """Giá đóng cửa từng ngày của mọi mã từng có trong sổ, ngày đang chạy thì lấy giá hiện tại."""
        prices = {s: dict(zip(b["d"], b["c"])) for s, b in self.mk.many(market, {t["symbol"] for t in txs if t["symbol"]}).items()}
        held, today = ledger.build(txs, market)["positions"], now_vn().date().isoformat()
        for s, q in self.mk.quotes(market, held).items():
            if s in prices and session(market) != "closed":
                prices[s][max(today, max(prices[s]))] = q["price"]
        return prices

    def yard(self, market):
        """Chỉ số chung từng ngày để so, ngày đang chạy thì lấy số hiện tại như giá các mã."""
        ix = self.mk.index(market)
        q = self.mk.index_quote(market) if ix["d"] and session(market) != "closed" else None
        if not q or not q.get("price"):
            return ix
        day, d, c = max(now_vn().date().isoformat(), ix["d"][-1]), list(ix["d"]), list(ix["c"])
        if d[-1] == day:
            c[-1] = q["price"]
        else:
            d.append(day)
            c.append(q["price"])
        return {"d": d, "c": c}

    def equity(self, market):
        txs = self.db.txs(market)
        if not txs:
            return None
        prices = self.prices(market, txs)
        eq = ledger.equity(txs, market, prices, self.yard(market))
        eq["dd"] = coach.drawdown(eq["twr"])
        ix = [x for x in eq["index"] if x is not None]
        eq["index_dd"] = coach.drawdown(ix) if ix else 0.0
        eq["name"] = INDEX_NAME[market]
        return eq

    # ---------- trang phân tích ----------

    def side(self, market):
        """Chỉ số chung đang (trên MA50, trên MA200) hay không."""
        ix = self.mk.index(market)
        return self.regime(market, "1d", ix).get(ix["d"][-1]) if ix["d"] else None

    def analyze(self, market, symbol, tf):
        symbol = clean(market, symbol)
        if not symbol:
            raise Bad("Nhập mã cần xem.")
        if tf not in FRAMES[market]:
            tf = "1d"
        q = self.mk.quotes(market, [symbol]).get(symbol) or {}      # lấy trước, vì mặt bằng giá của lịch sử phải theo bảng giá
        try:
            sg = self.signal(market, symbol, tf)
        except NotFound:
            raise Bad(f"Không tìm thấy mã {symbol}.")
        except Offline as e:
            raise Bad(f"Không lấy được giá {symbol}. Kiểm tra kết nối mạng rồi thử lại. ({e})")
        info, conf = self.mk.info(market, symbol), self.db.conf(market)
        bars, ind, i = sg["bars"], sg["ind"], sg["i"]
        board = q.get("board") or info["x"] or "HOSE"
        px = q.get("price") or bars["c"][-1]
        P = lambda x: fmt.price(market, x)
        out = {"symbol": symbol, "name": info["n"], "board": board if market == "vn" else "", "tf": tf, "frames": FRAMES[market],
               "price": px, "quote": q, "conf": conf, "index_name": INDEX_NAME[market],
               "limit": limit_of(market, board), "lot": 100 if market == "vn" else 0, "bars_total": len(bars["c"])}
        n0 = max(0, len(bars["c"]) - 900)
        cut = lambda a, d: [None if v is None else round(v, d) for v in a[n0:]]
        dp = 4 if market == "vn" else 8
        out["bars"] = {k: bars[k][n0:] for k in ("d", "t", "o", "h", "l", "c", "v")}
        if "marks" not in sg:
            sg["marks"], sg["money"] = pressure.marks(bars, i), pressure.money_flow(bars, i)
        out["ind"] = {**{k: cut(ind[k], dp) for k in ("ma20", "ma50", "ma200", "macd", "macds", "macdh")}, "rsi": cut(ind["rsi"], 1), **{k: v[n0:] for k, v in sg["money"].items()}}
        out["marks"] = sg["marks"]
        self._live(market, tf, out["bars"], q)
        a = ind["atr"][i] if i >= 0 else None
        out["atr"] = a
        out["avg_vol"] = ind["vol20"][i] if i >= 0 else None
        out["as_of"] = bars["d"][i] if i >= 0 else None
        out["forming"] = i < len(bars["c"]) - 1
        tick = tick_of(market, board, symbol, px)
        out["tick"] = tick
        if a:
            stop = self._snap(market, symbol, q, px - signals.STOP_ATR * a)
            stop = stop if stop > 0 else tick
            out["plan"] = {"entry": px, "stop": stop, "target": snap(px + 2 * (px - stop), tick, True)}
        else:
            out["plan"] = None
        if sg["score"] is not None:
            key, label = signals.verdict(sg["score"], sg["far"])
            out["signal"] = {"score": sg["score"], "key": key, "label": label, "far": sg["far"],
                             "parts": signals.explain(i, bars, ind, sg["reg"], INDEX_NAME[market], P)}
        else:
            out["signal"] = None
        year = min(len(bars["c"]), {"1h": 720, "4h": 540, "1d": 250 if market == "vn" else 365, "1w": 52}[tf])
        out["levels"] = {"hi": max(bars["h"][-year:]), "lo": min(bars["l"][-year:]), "span": year}
        out["test"] = self._test(market, symbol, tf, sg, conf, board)
        out["fan"] = self._fan(market, symbol, sg, px) if tf == "1d" else None
        out["settle"] = ledger.settle_day(ledger.trade_day(now_vn()).isoformat()).isoformat() if market == "vn" else None
        out["mine"] = [{"d": t["ts"], "kind": t["kind"], "qty": t["qty"], "price": t["price"]}
                       for t in self.db.txs(market) if t["symbol"] == symbol and t["kind"] in ("buy", "sell")]
        plan = self.db.plans(market).get(symbol)
        out["held"] = {"stop": plan and plan["stop"], "target": plan and plan["target"]}
        return out

    def _live(self, market, tf, b, q):
        """Ghép giá mới nhất vào nến cuối, hoặc mở nến hôm nay nếu nguồn lịch sử chưa có."""
        px = q.get("price")
        if px is None or session(market) == "closed":
            return
        today = now_vn().date()
        if market == "vn":
            if not q.get("traded"):
                return
            label = (today - timedelta(days=today.weekday())).isoformat() if tf == "1w" else today.isoformat()
            same = (q.get("o"), q.get("h"), q.get("l"), px) == (b["o"][-1], b["h"][-1], b["l"][-1], b["c"][-1])
            if b["d"][-1] < label and same:   # ngày nghỉ, bảng giá vẫn treo số của phiên trước
                return
            if b["d"][-1] < label:
                for k, v in (("d", label), ("t", int(now_vn().timestamp())), ("o", q.get("o") or px), ("h", q.get("h") or px),
                             ("l", q.get("l") or px), ("c", px), ("v", q.get("vol") or 0)):
                    b[k].append(v)
                return
        b["h"], b["l"], b["c"] = b["h"][:], b["l"][:], b["c"][:]
        b["h"][-1], b["l"][-1], b["c"][-1] = max(b["h"][-1], px), min(b["l"][-1], px), px

    def _fan(self, market, symbol, sg, px):
        """Khoảng giá 20 phiên tới tính từ giá đang chạy, kèm kết quả thử lại trên chính mã này."""
        key, old = (market, symbol, "fan"), self.memo.get((market, symbol, "fan"))
        if not old or old[0] is not sg["bars"]:
            from .ml import fan
            k, c, got = fan.conf().get("index" if symbol == "VNINDEX" else "stock"), sg["bars"]["c"][:sg["i"] + 1], None
            if k:
                k = k if market == "vn" else fan.own(c, k)
                got = fan.ahead(c, k)
                got = got and {**got, "check": fan.check(c, k), "at": c[-1]}
            old = self.memo[key] = (sg["bars"], got)
        f = old[1]
        return f and {"h": f["h"], "q": [[round(v * px / f["at"], 6) for v in row] for row in f["q"]], "check": f["check"]}

    def _test(self, market, symbol, tf, sg, conf, board):
        key = (market, symbol, tf, "test", *(conf[k] for k in ("fee_buy", "fee_sell", "tax_sell")))
        stamp = (sg["i"], board)
        old = self.memo.get(key)
        if old and old[0] is sg["bars"] and old[1] == stamp:
            return old[2]
        end = sg["i"] + 1
        bars = {k: v[:end] for k, v in sg["bars"].items()}
        cost = (conf["fee_buy"] / 100, conf["fee_sell"] / 100, conf["tax_sell"] / 100)
        r = signals.backtest(bars, sg["ind"], sg["sc"][:end], cost, 2 if market == "vn" and tf == "1d" else 0,
                             limit_of(market, board) if tf == "1d" else None)
        if r:
            step = max(1, math.ceil(len(r["curve"]) / 400))
            keep = list(range(0, len(r["curve"]), step))
            if keep[-1] != len(r["curve"]) - 1:
                keep.append(len(r["curve"]) - 1)
            r = {**r, "dates": [r["dates"][k] for k in keep], "curve": [round(r["curve"][k], 5) for k in keep],
                 "hold_curve": [round(r["hold_curve"][k], 5) for k in keep], "trades": r["trades"][-60:]}
        self.memo[key] = (sg["bars"], stamp, r)
        return r

    # ---------- trang theo dõi ----------

    def watched(self, market):
        return [r["symbol"] for r in self.db.all("SELECT symbol FROM watch WHERE market=? ORDER BY pos", market)]

    def scan(self, market, symbols=None):
        watch = self.watched(market) if symbols is None else symbols
        held = set(ledger.build(self.db.txs(market), market)["positions"])
        got = self.mk.many(market, watch)
        self.mk.index(market)
        quotes, rows = self.mk.quotes(market, watch), []
        for s in watch:
            row = {"symbol": s, "name": self.mk.info(market, s)["n"], "quote": quotes.get(s), "held": s in held, "score": None,
                   "error": None if s in got else "Chưa lấy được giá"}
            sg = self._quiet(market, s) if s in got else None
            if sg:
                b, i, ind = sg["bars"], sg["i"], sg["ind"]
                row["spark"] = b["c"][-60:]
                row["price"] = (quotes.get(s) or {}).get("price") or b["c"][-1]
                if sg["score"] is not None:
                    row["score"] = sg["score"]
                    row["key"], row["label"] = signals.verdict(sg["score"], sg["far"])
                    row["rsi"] = ind["rsi"][i]
                    row["vol"] = b["v"][i] / ind["vol20"][i] if ind["vol20"][i] else None
                    row["from50"] = b["c"][i] / ind["ma50"][i] - 1
                    row["atr"] = ind["atr"][i] / b["c"][i]
                else:
                    row["error"] = f"Mới có {len(b['c'])} phiên, cần {signals.WARMUP + 1} để chấm điểm"
            rows.append(row)
        return {"rows": rows, "error": self.mk.status[market]}

    # ---------- trang đánh giá ----------

    def review(self, market):
        txs = self.db.txs(market)
        book = ledger.build(txs, market)
        closed = book["closed"]
        reg = {}
        for d, side in signals.regime(self.mk.index(market)).items():
            reg[d] = side
        for x in closed:   # ngày mua rơi vào ngày không có chỉ số thì lấy phiên gần nhất trước đó
            if x["opened"] not in reg:
                before = [d for d in reg if d < x["opened"]]
                if before:
                    reg[x["opened"]] = reg[max(before)]
        eq = self.equity(market)
        return {"stats": coach.stats(closed), "habits": coach.habits(market, closed, reg, INDEX_NAME[market]),
                "tags": coach.groups(closed, "tag"), "symbols": coach.groups(closed, "symbol"), "closed": closed[::-1],
                "months": coach.monthly(eq, book["realized"]), "dd": eq and eq["dd"], "index_dd": eq and eq["index_dd"],
                "index_name": INDEX_NAME[market]}

    # ---------- ghi, sửa, xóa lệnh ----------

    def _price_unit(self, market, symbol, x):
        """Giá cổ phiếu lưu theo nghìn đồng; ai gõ 47100 thì hiểu là 47,1."""
        if market != "vn" or not x:
            return x
        _, body = self.mk.db.cached(f"bars.vn.{symbol}.1d")
        near = body["c"][-1] if body and body.get("c") else None
        if near:
            return min((x, x / 1000), key=lambda v: abs(math.log(v / near)))
        return x / 1000 if x >= 1000 else x

    def _check(self, market, raw):
        k = raw.get("kind")
        if k not in sheet.KINDS:
            raise Bad("Chọn loại giao dịch.")
        t = {f: raw.get(f) for f in ("kind", "ts", "qty", "price", "amount", "fee", "tax", "stop", "target")}
        t["tag"], t["note"] = str(raw.get("tag") or "").strip()[:60], str(raw.get("note") or "").strip()[:500]
        for f in ("qty", "price", "amount", "fee", "tax", "stop", "target"):
            if t[f] in ("", None):
                t[f] = None
            else:
                try:
                    t[f] = float(t[f])
                except (TypeError, ValueError):
                    raise Bad("Có ô số chưa đúng.")
                if not math.isfinite(t[f]) or t[f] < 0:
                    raise Bad("Số tiền, giá và khối lượng phải là số dương.")
        ts = str(t["ts"] or "")
        if not re.fullmatch(r"\d{4}-\d\d-\d\d(T\d\d:\d\d)?", ts):
            raise Bad("Ngày giao dịch chưa đúng.")
        try:
            at = datetime.fromisoformat(ts)
        except ValueError:
            raise Bad("Ngày giao dịch chưa đúng.")
        if at > now_vn().replace(tzinfo=None) + timedelta(days=1):
            raise Bad("Ngày giao dịch đang ở tương lai.")
        t["ts"] = ts if "T" in ts else ts + "T09:00"
        conf, unit = self.db.conf(market), ledger.UNIT[market]
        if k in ("deposit", "withdraw"):
            if not t["amount"]:
                raise Bad("Nhập số tiền.")
            return {**t, "symbol": None, "qty": None, "price": None, "fee": 0, "tax": 0, "stop": None, "target": None}
        t["symbol"] = clean(market, raw.get("symbol"))
        if not t["symbol"]:
            raise Bad("Nhập mã giao dịch.")
        if k == "div":
            if not t["amount"]:
                raise Bad("Nhập số tiền cổ tức.")
            return {**t, "qty": None, "price": None, "fee": 0, "tax": t["amount"] * 0.05 if t["tax"] is None and market == "vn" else t["tax"] or 0}
        if not t["qty"]:
            raise Bad("Nhập khối lượng.")
        if market == "vn" and abs(t["qty"] - round(t["qty"])) > 1e-9:
            raise Bad("Khối lượng cổ phiếu phải là số nguyên.")
        if k == "bonus":
            return {**t, "price": 0, "amount": None, "fee": 0, "tax": 0, "stop": None, "target": None}
        if not t["price"]:
            raise Bad("Nhập giá.")
        for f in ("price", "stop", "target"):
            t[f] = self._price_unit(market, t["symbol"], t[f])
        if k == "buy" and t["stop"] and t["stop"] >= t["price"]:
            raise Bad("Dừng lỗ phải thấp hơn giá mua.")
        if k == "buy" and t["target"] and t["target"] <= t["price"]:
            raise Bad("Mục tiêu phải cao hơn giá mua.")
        value = t["qty"] * t["price"] * unit
        t["amount"] = None
        if t["fee"] is None:
            t["fee"] = value * conf["fee_buy" if k == "buy" else "fee_sell"] / 100
        if t["tax"] is None:
            t["tax"] = value * conf["tax_sell"] / 100 if k == "sell" else 0
        if market == "vn":
            t["fee"], t["tax"] = round(t["fee"]), round(t["tax"])
        if k == "sell":
            t["stop"] = t["target"] = None
        return t

    def _known(self, market, symbol):
        """Mã gõ nhầm thì báo ngay, còn mất mạng thì vẫn cho ghi."""
        try:
            self.mk.bars(market, symbol)
        except NotFound:
            raise Bad(f"Không tìm thấy mã {symbol}.")
        except Offline:
            pass

    def _replay(self, market, txs):
        try:
            return ledger.build(txs, market)
        except ledger.LedgerError as e:
            raise Bad(str(e))

    def save_tx(self, market, raw, tid=None):
        if raw.get("symbol") and raw.get("kind") not in ("deposit", "withdraw"):
            self._known(market, clean(market, raw["symbol"]))
        t, txs = self._check(market, raw), self.db.txs(market)
        old = next((x for x in txs if x["id"] == tid), None)
        if tid and not old:
            raise Bad("Lệnh này không còn trong sổ.")
        rest = [x for x in txs if x["id"] != tid]
        before = self._replay(market, txs)["positions"]
        after = self._replay(market, rest + [{**t, "id": tid}])["positions"]
        demo = int(any(x["demo"] for x in txs))
        if tid:
            self.db.set_tx(tid, t)
            was, now = told(market, old), told(market, t)
            self.jot(market, "edit", f"Sửa lệnh: {was}, thành: {now}" if was != now else f"Sửa ghi chú: {now}", t["symbol"], body=old)
        else:
            tid = self.db.add_tx(market, t, demo)
            self.jot_tx(market, tid)
        s, plan = t["symbol"], self.db.plans(market).get(t["symbol"]) or {}
        moved = not old or (t["stop"], t["target"]) != (old["stop"], old["target"])
        if t["kind"] == "buy" and s in after and moved and (t["stop"] or t["target"]):
            self.db.set_plan(market, s, t["stop"] or plan.get("stop"), t["target"] or plan.get("target"))
        if t["kind"] == "bonus" and not old and s in before and plan:
            f = before[s]["qty"] / (before[s]["qty"] + t["qty"])
            self.db.set_plan(market, s, *(self._snap(market, s, {}, v * f) if v else None for v in (plan.get("stop"), plan.get("target"))))
        self._tidy(market, after)
        return {"id": tid}

    def delete_tx(self, market, tid):
        txs = self.db.txs(market)
        old = next((x for x in txs if x["id"] == tid), None)
        if not old:
            raise Bad("Lệnh này không còn trong sổ.")
        after = self._replay(market, [x for x in txs if x["id"] != tid])["positions"]
        self.db.del_tx(tid)
        back = moved(market, old)
        self.jot(market, "delete", f"Xóa lệnh: {told(market, old)}", old["symbol"], -back if back else None, body=old)
        self._tidy(market, after)
        return {}

    def _tidy(self, market, positions):
        for s in self.db.plans(market):
            if s not in positions:
                self.db.drop_plan(market, s)

    def set_plan(self, market, symbol, stop, target):
        symbol = clean(market, symbol)
        held = ledger.build(self.db.txs(market), market)["positions"]
        if symbol not in held:
            raise Bad(f"Bạn không giữ {symbol}.")
        vals = []
        for v in (stop, target):
            if v in ("", None, 0):
                vals.append(None)
                continue
            try:
                v = float(v)
            except (TypeError, ValueError):
                raise Bad("Giá chưa đúng.")
            if not math.isfinite(v) or v <= 0:
                raise Bad("Giá phải là số dương.")
            vals.append(self._price_unit(market, symbol, v))
        if vals[0] and vals[1] and vals[0] >= vals[1]:
            raise Bad("Dừng lỗ phải thấp hơn mục tiêu.")
        was = self.db.plans(market).get(symbol) or {}
        self.db.set_plan(market, symbol, *vals)
        if vals != [was.get("stop"), was.get("target")]:
            P = lambda v: fmt.price(market, v) if v else "bỏ trống"
            self.jot(market, "plan", f"{symbol.replace('USDT', '') if market == 'crypto' else symbol}: dừng lỗ {P(vals[0])}, mục tiêu {P(vals[1])}", symbol, body={"stop": vals[0], "target": vals[1]})
        return {}

    def set_conf(self, market, raw):
        conf, tops = {}, {"fee_buy": 5, "fee_sell": 5, "tax_sell": 5, "risk": 100, "max_weight": 100, "max_risk": 100}
        for k, top in tops.items():
            try:
                v = float(raw[k])
            except (KeyError, TypeError, ValueError):
                raise Bad("Có ô số chưa đúng.")
            if not 0 <= v <= top or (k in ("risk", "max_weight", "max_risk") and v == 0):
                raise Bad(f"Giá trị phải nằm trong khoảng 0 đến {top}%.")
            conf[k] = v
        self.db.set_conf(market, conf)
        return conf

    # ---------- theo dõi và cảnh báo ----------

    def watch(self, market, symbol, on):
        symbol = clean(market, symbol)
        if not symbol:
            raise Bad("Nhập mã cần theo dõi.")
        if on:
            self._known(market, symbol)
            self.db.run("INSERT OR IGNORE INTO watch SELECT ?,?,COALESCE(MAX(pos),0)+1 FROM watch WHERE market=?", market, symbol, market)
        else:
            self.db.run("DELETE FROM watch WHERE market=? AND symbol=?", market, symbol)
        return {"symbol": symbol}

    def _codes(self, market):
        """Hàm đổi chữ thành mã có thật. Có danh sách niêm yết thì tra ngay, không có mới hỏi nguồn giá."""
        listed = {r["s"] for r in self.mk.symbols(market)}

        def one(text):
            s = clean(market, str(text))
            if not s:
                raise Bad("Có mã để trống.")
            if s not in listed:
                self._known(market, s)
            return s
        return one

    def watch_list(self, market, symbols):
        """Thay cả danh sách theo dõi bằng danh sách mới, giữ đúng thứ tự người dùng xếp."""
        if not isinstance(symbols, list) or len(symbols) > 300:
            raise Bad("Danh sách dài quá, tối đa 300 mã.")
        code, old = self._codes(market), set(self.watched(market))
        want = list(dict.fromkeys(s if s in old else code(s) for s in symbols))
        with self.db.lock:
            self.db.run("BEGIN IMMEDIATE")
            try:
                self.db.run("DELETE FROM watch WHERE market=?", market)
                for i, s in enumerate(want):
                    self.db.run("INSERT INTO watch VALUES(?,?,?)", market, s, i)
                self.db.run("COMMIT")
            except Exception:
                self.db.run("ROLLBACK")
                raise
        return {"symbols": want}

    def tabs(self, market):
        """Bộ tab người dùng đã sửa ở Bảng giá, cùng các mã vừa xem."""
        return {"tabs": self.db.get(f"tabs.{market}") or [], "seen": tidy.seen(self.db, market)}

    def set_tabs(self, market, rows):
        have, code = {s for t in self.db.get(f"tabs.{market}") or [] for s in t.get("list") or []}, self._codes(market)
        try:
            rows = tidy.tabs(rows, lambda s: s if s in have else code(s))      # mã đã nằm trong tab từ trước thì nhận luôn, lỡ có mã vừa hủy niêm yết vẫn sửa tab được
        except ValueError as e:
            raise Bad(str(e))
        self.db.put(f"tabs.{market}", rows)
        return self.tabs(market)

    def look(self, market, symbol, tf="1d"):
        """Mở xem một mã: phân tích rồi ghi lại là vừa xem."""
        out = self.analyze(market, symbol, tf)
        tidy.mark(self.db, market, out["symbol"])
        return out

    def add_alert(self, market, symbol, price):
        symbol = clean(market, symbol)
        self._known(market, symbol)
        try:
            price = self._price_unit(market, symbol, float(price))
        except (TypeError, ValueError):
            raise Bad("Giá chưa đúng.")
        if not price > 0:
            raise Bad("Giá phải là số dương.")
        q = self.mk.quotes(market, [symbol]).get(symbol)
        if not q:
            raise Bad("Chưa lấy được giá hiện tại nên chưa đặt được cảnh báo.")
        op = ">=" if price > q["price"] else "<="
        self.db.run("INSERT INTO alert(market,symbol,op,price,made) VALUES(?,?,?,?,?)", market, symbol, op, price, now_vn().isoformat(timespec="minutes"))
        return {"op": op}

    # ---------- nhập, xuất ----------

    def load(self, market, data, name, commit):
        try:
            rows, errors = sheet.parse(sheet.read(data, name), market == "vn")
        except ValueError as e:
            raise Bad(str(e))
        except Exception:
            raise Bad("Không đọc được file này. Lưu lại thành .xlsx hoặc .csv rồi thử lại.")
        have = {(t["kind"], t["symbol"], t["ts"][:10], t["qty"], round(t["price"] or t["amount"] or 0, 6)) for t in self.db.txs(market)}
        ready, dup = [], 0
        self.mk.many(market, {clean(market, t["symbol"]) for t in rows if t["symbol"]})
        for t in rows:
            try:
                x = self._check(market, t)
            except Bad as e:
                errors.append(f"{t['ts'][:10]} {t['symbol']}: {e}")
                continue
            if (x["kind"], x["symbol"], x["ts"][:10], x["qty"], round(x["price"] or x["amount"] or 0, 6)) in have:
                dup += 1
            else:
                ready.append(x)
        old = self.db.txs(market)
        problem = None
        try:
            after = ledger.build(old + [{**x, "id": 10 ** 9 + i} for i, x in enumerate(ready)], market)["positions"]
        except ledger.LedgerError as e:
            problem = str(e) + " Có thể file thiếu các lệnh mua trước đó."
        if commit and problem:
            raise Bad(problem)
        if commit:
            demo = int(any(x["demo"] for x in old))
            with self.db.lock:
                self.db.run("BEGIN")
                ids = [self.db.add_tx(market, x, demo) for x in ready]
                self.db.run("COMMIT")
            after_ = {(r["id"], r["kind"]): r["free"] for r in ledger.flow(self.db.txs(market), market, "9999")}
            with self.db.lock:
                self.db.run("BEGIN")
                for i, x in zip(ids, ready):
                    self.db.note(market, x["kind"], told(market, x), x["symbol"], moved(market, x), after_.get((i, x["kind"])), at=x["ts"], key=f"tx.{i}")
                self.db.run("COMMIT")
            self.jot(market, "import", f"Nhập {len(ready)} lệnh từ file" + (f" {name}" if name else ""))
            for x in ready:
                if x["kind"] == "buy" and x["symbol"] in after and (x["stop"] or x["target"]):
                    self.db.set_plan(market, x["symbol"], x["stop"], x["target"])
        return {"rows": ready[:300], "count": len(ready), "errors": errors[:20], "dup": dup, "problem": problem}

    # ---------- dữ liệu mẫu ----------

    def demo(self, market):
        """Lệnh giả đặt trên giá thật, để xem thử các màn hình trước khi nhập lệnh của mình."""
        if self.db.txs(market):
            raise Bad("Sổ đã có lệnh nên không nạp dữ liệu mẫu nữa.")
        vn = market == "vn"
        syms = "FPT HPG MWG SSI VCB TCB VNM MBB".split() if vn else "BTCUSDT ETHUSDT SOLUSDT BNBUSDT LINKUSDT XRPUSDT".split()
        data = self.mk.many(market, syms)
        if len(data) < 4:
            raise Bad("Cần có mạng để lấy giá cho dữ liệu mẫu.")
        syms = [s for s in syms if s in data]
        capital = 300_000_000 if vn else 10_000
        base = data[syms[0]]["d"]
        out = [{"kind": "deposit", "ts": base[-190] + "T08:30", "amount": capital, "note": "Vốn ban đầu"}]
        # (thứ tự mã, mua cách đây bao nhiêu phiên, giữ bao nhiêu phiên hoặc None nếu còn giữ, tỷ trọng, lý do, có dừng lỗ không)
        script = [(0, 186, 12, .20, "Vượt đỉnh", 1), (1, 183, 34, .15, "Bắt đáy", 0), (2, 172, 9, .18, "Theo xu hướng", 1), (3, 168, 6, .15, "Theo tin", 0),
                  (4, 160, 25, .20, "Theo xu hướng", 1), (5, 147, 8, .18, "Vượt đỉnh", 1), (1, 146, 30, .20, "Bắt đáy", 0), (6, 136, 11, .15, "Theo tin", 0),
                  (7, 130, 21, .18, "Theo xu hướng", 1), (3, 118, 7, .22, "Theo tin", 0), (0, 110, 16, .20, "Vượt đỉnh", 1), (2, 104, 28, .15, "Bắt đáy", 0),
                  (5, 90, 13, .18, "Theo xu hướng", 1), (4, 74, 19, .20, "Theo xu hướng", 1), (7, 66, 8, .15, "Vượt đỉnh", 1), (3, 52, 15, .15, "Bắt đáy", 0),
                  (0, 38, None, .18, "Theo xu hướng", 1), (5, 24, None, .20, "Vượt đỉnh", 0), (6, 12, None, .15, "Theo xu hướng", 1)]
        for n, back, hold, w, tag, has_stop in script:
            s = syms[n % len(syms)]
            b = data[s]
            i = len(b["c"]) - 1 - back
            if i < 30:
                continue
            a = signals.atr(b["h"], b["l"], b["c"])[i] or b["c"][i] * .03
            px = b["c"][i]
            tick = tick_of(market, "HOSE", s, px)
            qty = capital * w / (px * ledger.UNIT[market])
            qty = max(100, round(qty / 100) * 100) if vn else round(qty, 4 if px < 10_000 else 5)
            stop = snap(px - 2.5 * a, tick) if has_stop else None
            buy = {"kind": "buy", "symbol": s, "ts": b["d"][i] + "T10:05", "qty": qty, "price": px, "tag": tag, "stop": stop}
            out.append(buy)
            if hold:
                j = i + hold
                if has_stop:
                    j = next((k for k in range(i + 2, j) if b["c"][k] <= stop), j)
                out.append({"kind": "sell", "symbol": s, "ts": b["d"][j] + "T14:10", "qty": qty, "price": b["c"][j]})
        kept = []
        for t in sorted(out, key=lambda t: t["ts"]):
            x = self._check(market, t)
            try:
                ledger.build(kept + [{**x, "id": len(kept) + 1}], market)
            except ledger.LedgerError:
                continue
            kept.append({**x, "id": len(kept) + 1})
        for x in kept:
            self.db.add_tx(market, x, 1)
        self.seed(market)
        held = ledger.build(kept, market)["positions"]
        for s, p in held.items():
            if p["stop0"]:
                self.db.set_plan(market, s, p["stop0"], None)
        return {"count": len(kept)}

    def clear_demo(self, market):
        self.db.clear_demo(market)
        if not self.db.txs(market):
            self.db.run("DELETE FROM log WHERE market=?", market)
        self._tidy(market, ledger.build(self.db.txs(market), market)["positions"])
        return {}


__all__ = ["Service", "Bad", "MARKETS", "INDEX"]
