"""Giá trực tiếp: giữ một kết nối đẩy tới nguồn, có lệnh khớp tới đâu thì số trên màn hình nhảy tới đó.

Cổ phiếu và chỉ số: VPS. Crypto: Binance. Đứt kết nối thì tự nối lại, trong lúc đó hỏi giá theo nhịp vài giây.
Chỉ nhận những mã đang cần: mã giữ, theo dõi, có cảnh báo, đang xem. Mở Bảng giá thì nhận cả thị trường.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import select
import socket
import struct
import threading
import time
import traceback
import urllib.request
from collections import deque
from urllib.parse import urlsplit

from . import market as mk
from .board import VPS, Board, num

SOCKET = {"vn": ("wss://bgdatafeed.vps.com.vn/socket.io/?EIO=3&transport=websocket",), "crypto": ("wss://data-stream.binance.vision", "wss://stream.binance.com:9443")}
INDEXES = {"10": "VNINDEX", "11": "VN30", "02": "HNX", "03": "UPCOM"}
NAMES = {"VNINDEX": "VN-Index", "VN30": "VN30", "HNX": "HNX", "UPCOM": "UPCoM"}
PX, REF, CEIL, FLOOR, O, H, L, VOL, VAL, BUY, SELL, FOREIGN, BID, ASK = range(14)
WHALE = 1.0         # tỷ đồng: từ mức này thì gọi là lệnh lớn
QUIET = 45          # chừng này giây không nhận được gì thì coi như đứt
WIDE = 200          # quá chừng này coin thì nhận luôn bảng mọi coin, một kết nối không ghép thêm tên được nữa
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class Closed(Exception):
    """Đầu kia đóng kết nối."""


def readable(s, sec):
    """Chờ tối đa sec giây xem có gì để đọc. select trên Linux hỏng khi phần mềm mở quá 1.024 file và kết nối, nên có poll thì dùng poll."""
    if hasattr(select, "poll"):
        p = select.poll()
        p.register(s, select.POLLIN)
        return bool(p.poll(sec * 1000))
    return bool(select.select([s], [], [], sec)[0])


class Wire:
    """Kết nối WebSocket tối giản, chỉ dùng thư viện có sẵn của Python."""

    def __init__(self, url, timeout=15):
        u = urlsplit(url)
        tls, self.buf = u.scheme == "wss", bytearray()
        port = u.port or (443 if tls else 80)
        proxy = urllib.request.getproxies().get("https" if tls else "http")
        if proxy and u.hostname not in ("127.0.0.1", "localhost") and not urllib.request.proxy_bypass(u.hostname):
            p = urlsplit(proxy if "://" in proxy else "http://" + proxy)
            s = socket.create_connection((p.hostname, p.port or 8080), timeout)
            s.sendall(f"CONNECT {u.hostname}:{port} HTTP/1.1\r\nHost: {u.hostname}:{port}\r\n\r\n".encode())
            if b" 200" not in self._head(s).split(b"\r\n", 1)[0]:
                raise OSError("máy chủ trung gian từ chối")
        else:
            s = socket.create_connection((u.hostname, port), timeout)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.s = mk._CTX.wrap_socket(s, server_hostname=u.hostname) if tls else s
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET {u.path or '/'}{'?' + u.query if u.query else ''} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nUser-Agent: {mk.HEADERS['User-Agent']}\r\n\r\n").encode())
        head = self._head(self.s)
        if b" 101" not in head.split(b"\r\n", 1)[0] or base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()) not in head:
            raise OSError("nguồn không nhận kết nối trực tiếp: " + head.split(b"\r\n", 1)[0].decode("latin-1")[:60])

    def _head(self, s):
        while b"\r\n\r\n" not in self.buf:
            part = s.recv(4096)
            if not part or len(self.buf) > 65536:
                raise Closed()
            self.buf += part
        k = self.buf.index(b"\r\n\r\n") + 4
        head = bytes(self.buf[:k])
        del self.buf[:k]
        return head

    def _take(self, n):
        while len(self.buf) < n:
            part = self.s.recv(65536)
            if not part:
                raise Closed()
            self.buf += part
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def ready(self, sec):
        return bool(self.buf) or bool(getattr(self.s, "pending", lambda: 0)()) or readable(self.s, sec)

    def read(self):
        """Tin nhắn chữ kế tiếp, hoặc None nếu vừa nhận khung điều khiển."""
        whole = b""
        while True:
            a, b = self._take(2)
            n = b & 127
            n = struct.unpack(">H", self._take(2))[0] if n == 126 else struct.unpack(">Q", self._take(8))[0] if n == 127 else n
            if n > 20_000_000:
                raise Closed()
            mask = self._take(4) if b & 128 else None
            body = self._take(n)
            if mask:
                body = bytes(x ^ mask[i & 3] for i, x in enumerate(body))
            op = a & 15
            if op == 8:
                raise Closed()
            if op == 9:
                self.send(body, 10)
            if op >= 8:
                if whole:
                    continue
                return None
            whole += body
            if a & 128:
                return whole.decode("utf-8", "replace")

    def send(self, data, op=1):
        b, mask = data.encode() if isinstance(data, str) else data, os.urandom(4)
        n = len(b)
        head = bytes([128 | op]) + (bytes([128 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536 else b"\xff" + struct.pack(">Q", n))
        self.s.sendall(head + mask + bytes(x ^ mask[i & 3] for i, x in enumerate(b)))

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


class Sub:
    """Một trang đang mở và những mã nó cần. who: người canh giá (guard.Guard) của người mở trang, trang chỉ nhận chuyện và mã của người đó."""

    def __init__(self, who, market, everyone, symbols, focus=None):
        self.who, self.m, self.all, self.syms, self.focus = who, market, everyone, frozenset(symbols), focus
        self.dirty, self.tape, self.notes, self.ix, self.depth, self.ev, self.seen = set(), deque(maxlen=400), deque(maxlen=40), True, False, threading.Event(), None
        self.big, self.gone = deque(maxlen=60), False      # gone: thôi đẩy, đóng kết nối của trang này

    def cut(self):
        self.gone = True
        self.ev.set()


class Live:
    tapes = 13      # giữ từng lệnh khớp của tối đa chừng này mã

    def __init__(self, market, board, patrol):
        self.mk, self.board, self.patrol = market, board, patrol
        self.rows = {"vn": {}, "crypto": {}}          # mã: hàng số theo thứ tự board.LIVE, sửa tại chỗ
        self.took = {"vn": {}, "crypto": {}}          # mã: lần cuối hỏi trọn hàng
        self.ix, self.day = {}, None                  # chỉ số: [giá, tham chiếu, khối lượng, giá trị tỷ, tăng, giảm, đứng, giờ]
        self.mode, self.why, self.last = {"vn": "off", "crypto": "off"}, {"vn": "", "crypto": ""}, {"vn": 0.0, "crypto": 0.0}
        self.joined, self.depth, self.tape = {"vn": set(), "crypto": set()}, {}, {}
        self.subs, self.guard, self.hooks = set(), threading.Lock(), []
        self.kick, self.basis = {"vn": threading.Event(), "crypto": threading.Event()}, {"vn": (0, {}), "crypto": (0, {})}      # basis: lần đọc gần nhất và các mã luôn cần của từng người
        self.running = False
        self.big, self.run = deque(maxlen=60), {}      # lệnh lớn vừa khớp, và loạt khớp đang cộng dồn của từng mã
        board.feed, market.feed = self, self

    def start(self):
        if not self.running:
            self.running = True
            for f in (self._loop_vn, self._loop_crypto, self._poll):
                threading.Thread(target=f, daemon=True).start()

    # ----- ai đang cần gì -----

    def always(self, m):
        """Các mã phải nhận giá dù trang không hỏi, gộp của mọi người. Ai đang mở trang thì kèm cả mã người đó theo dõi."""
        at, got = self.basis[m]
        if time.time() - at > 4:
            here, got = {s.who for s in list(self.subs) if s.m == m}, {}
            self.patrol.each(lambda g: got.update({g: set(g.symbols(m) if g in here else g.vital(m))}))
            self.basis[m] = (time.time(), got)
        return set().union(*got.values())

    def own(self, sub):
        """Riêng phần mã của người mở trang này."""
        return self.basis[sub.m][1].get(sub.who) or set()

    def sees(self, sub, s):
        """Trang này có được nhận giá mã s không. Mở cả thị trường cũng chỉ nhận mã có trên bảng chung, để không ai nhìn bảng mà biết người khác đang giữ một mã lạ."""
        return sub.all and s in (self.board.codes if sub.m == "vn" else self.board.coin_memo[1]) or s in sub.syms or s in self.own(sub)

    def wanted(self, m):
        out = set(self.always(m))
        for s in list(self.subs):
            if s.m == m:
                if s.all:
                    out |= {r["s"] for r in self.mk.symbols("vn")} if m == "vn" else {"*"}
                out |= s.syms
        return out

    def active(self, m):
        """Có nên giữ kết nối lúc này không."""
        if m == "crypto":
            return bool(self.wanted("crypto"))
        n = mk.now_vn()
        return mk.working(n.date()) and 525 <= n.hour * 60 + n.minute < 910

    def join(self, sub):
        with self.guard:
            self.subs.add(sub)
        self.basis[sub.m] = (0, self.basis[sub.m][1])
        self.kick[sub.m].set()
        sub.depth = sub.m == "vn" and sub.focus in self.depth      # sổ lệnh đang có thì đưa ngay, khỏi đợi lần đổi kế tiếp
        self.always(sub.m)
        sub.dirty |= {s for s in list(self.rows[sub.m]) if self.sees(sub, s)}
        if sub.all and sub.m == "vn":
            sub.big.extend(r for r in list(self.big) if self.sees(sub, r[1]))
        sub.ev.set()
        return sub

    def leave(self, sub):
        with self.guard:
            self.subs.discard(sub)

    def fresh(self):
        """Danh sách canh vừa đổi (thêm cảnh báo, mua mã mới), đọc lại ngay."""
        self.basis = {m: (0, got) for m, (_, got) in self.basis.items()}

    # ----- báo cho trang -----

    def hear(self, who, row):
        """Chuyện vừa xảy ra với một người (khớp lệnh, chạm giá, tin mới): đẩy tới mọi trang người đó đang mở."""
        for x in list(self.subs):
            if x.who is who:
                x.notes.append(row)
                x.ev.set()

    def mark(self, m, s, trade=None):
        for x in list(self.subs):
            if x.m == m and self.sees(x, s):
                x.dirty.add(s)
                if trade and x.focus == s:
                    x.tape.append(trade)
                x.ev.set()

    def _whale(self, s, t, side, px, q):
        """Một lệnh lớn thường bị chẻ thành nhiều lần khớp cùng giây, cùng bên: cộng lại rồi mới xét có lớn không."""
        now, r = time.time(), self.run.get(s)
        if r and r[0] == t and r[1] == side:
            r[3] += q
            r[4] += q * px / 1e6
            r[2] = px
            return
        if r:
            self._splash(s, r)
        self.run[s] = [t, side, px, q, q * px / 1e6, now]

    def _splash(self, s, r):
        if r[4] < WHALE:
            return
        row = [r[0], s, r[1], r[2], r[3], round(r[4], 2)]
        self.big.append(row)
        for x in list(self.subs):
            if x.all and x.m == "vn" and self.sees(x, s):
                x.big.append(row)
                x.ev.set()

    def _calm(self):
        """Loạt khớp đã dừng hơn hai giây thì chốt lại."""
        old = time.time() - 2
        for s in [s for s, r in list(self.run.items()) if r[5] < old]:
            r = self.run.pop(s, None)
            if r:
                self._splash(s, r)

    def _moved(self, m, s, px, was):
        for f in self.hooks:
            try:
                f(m, s, px, was)
            except Exception:
                traceback.print_exc()

    def status(self, m):
        on = self.mode[m]
        if m == "vn" and on != "off" and mk.session("vn") == "closed":
            on = "off"
        return {"on": on, "at": round(self.last[m]), "ss": mk.session(m)}

    def next(self, sub, beat=8):
        """Chờ có gì mới rồi gom lại thành một gói, tối đa khoảng bốn gói mỗi giây."""
        if sub.ev.wait(beat):
            time.sleep(0.22)
            sub.ev.clear()
        rows, q, left = self.rows[sub.m], {}, len(sub.dirty)
        while sub.dirty and left > 0:
            left -= 1
            s = sub.dirty.pop()
            if s in rows:
                q[s] = rows[s]
        out = {**self.status(sub.m), **({"q": q} if q else {})}
        if sub.ix:
            sub.ix = False
            out["ix"] = {k: v for k, v in self.ix.items() if v[2] or k != "HNX"}
        if sub.focus and sub.depth:
            sub.depth = False
            out["book"] = self.depth.get(sub.focus)
        if sub.tape:
            out["tape"] = [sub.tape.popleft() for _ in range(len(sub.tape))]
        if sub.big:
            out["big"] = [sub.big.popleft() for _ in range(len(sub.big))]
        if sub.notes:
            out["notes"] = [sub.notes.popleft() for _ in range(len(sub.notes))]
        return out

    # ----- nhận giá -----

    def merge(self, got, day=None):
        """Ghép một ảnh chụp cả bảng vào các hàng đang chạy. Ảnh chụp cũ hơn thì giữ phần khớp lệnh đang có."""
        rows = self.rows["vn"]
        if day and day != self.day:
            rows.clear()
            self.day, self.depth, self.tape, self.run = day, {}, {}, {}
            self.big.clear()
        now = time.time()
        for s, new in got.items():
            old = rows.get(s)
            if old is None:
                rows[s] = list(new)
                self.mark("vn", s)
            else:
                x = [b if b is not None else a for a, b in zip(old, new)]
                if (old[VOL] or 0) > (new[VOL] or 0):
                    for k in (PX, O, H, L, VOL, VAL, BUY, SELL):
                        x[k] = old[k]
                if x != old:
                    was = old[PX]
                    old[:] = x
                    self.mark("vn", s)
                    if x[PX] != was:
                        self._moved("vn", s, x[PX], was)
            self.took["vn"][s] = now
        return rows

    def _trade(self, d):
        s, px, r = d.get("sym"), num(d.get("lastPrice")), self.rows["vn"].get(d.get("sym"))
        if not px or r is None:
            return
        vol, q, side = (num(d.get("totalVol")) or 0) * 10, (num(d.get("lastVol")) or 0) * 10, d.get("side") or ""
        if vol and vol < (r[VOL] or 0):   # gói đến muộn
            return
        was = r[PX] if r[VOL] else None
        r[PX], r[O] = px, num(d.get("openPrice")) or r[O] or px
        r[H], r[L] = num(d.get("hp")) or max(r[H] or px, px), num(d.get("lp")) or min(r[L] or px, px)
        r[VOL] = vol or (r[VOL] or 0) + q
        r[VAL] = round(r[VOL] * (num(d.get("ap")) or px) / 1e6, 3)
        k = {"B": BUY, "S": SELL}.get(side)
        if k and r[k] is not None:
            r[k] += q
        trade = [str(d.get("time") or "")[:8], px, q, side]
        self._whale(s, trade[0], side, px, q)
        if s in self.tape:
            self.tape[s].append((*trade, vol))
        self.mark("vn", s, trade)
        if px != was:
            self._moved("vn", s, px, was)

    @staticmethod
    def _levels(d, keys):
        """[[giá, khối lượng chờ]] từ các ô "giá|khối lượng|màu" của nguồn."""
        out = []
        for k in keys:
            p, _, rest = str(d.get(k) or "").partition("|")
            v = num(rest.split("|")[0]) or 0
            if v and (num(p) or p in ("ATO", "ATC")):
                out.append([num(p) or p, v * 10])
        return out

    def _depth(self, d):
        s, side = d.get("sym"), d.get("side")
        r = self.rows["vn"].get(s)
        if side not in ("B", "S") or r is None:
            return
        lv = self._levels(d, ("g1", "g2", "g3"))
        self.depth.setdefault(s, {"B": [], "S": []})[side] = lv
        r[BID if side == "B" else ASK] = sum(v for _, v in lv)
        for x in list(self.subs):
            if x.focus == s and x.m == "vn":
                x.depth = True
                x.ev.set()
            elif x.all and x.m == "vn" and self.sees(x, s):
                x.dirty.add(s)      # chờ đi cùng gói sau, không đánh thức trang chỉ vì sổ lệnh đổi

    def _index(self, d):
        name = INDEXES.get(str(d.get("mc") or ""))
        px, ref = num(d.get("cIndex")), num(d.get("oIndex"))
        if not name or not px or not ref:
            return
        ot = str(d.get("ot") or "").split("|")
        n = [int(num(x) or 0) for x in ot[3:6]] + [0, 0, 0]
        row = [px, ref, num(d.get("vol")) or 0, round((num(d.get("value")) or 0) / 1e3, 1), *n[:3], str(d.get("time") or "")[:8]]
        old = self.ix.get(name)
        self.ix[name] = row
        if not old or old[:7] != row[:7]:
            for x in list(self.subs):
                x.ix = True
                x.ev.set()

    def _vps(self, text):
        head = text[:12]
        if head.startswith('42["stock",'):
            d = json.loads(text[2:])[1]["data"]
            if d.get("id") == 3220:
                self._trade(d)
        elif head.startswith('42["board",'):
            d = json.loads(text[2:])[1]["data"]
            if d.get("id") == 3210:
                self._depth(d)
            elif d.get("id") == 3250:
                r, a, b = self.rows["vn"].get(d.get("symbol")), num(d.get("fBValue")), num(d.get("fSValue"))
                if r is not None and a is not None and b is not None:
                    r[FOREIGN] = round((a - b) / 1e6, 3)
        elif head.startswith('42["index",'):
            self._index(json.loads(text[2:])[1]["data"])

    # ----- giữ kết nối cổ phiếu -----

    def _set(self, m, mode, why=""):
        if self.mode[m] != mode:
            self.mode[m] = mode
            for x in list(self.subs):
                x.ev.set()
        self.why[m] = why

    def _loop_vn(self):
        back = 1
        while True:
            if not self.active("vn"):
                self._set("vn", "off")
                self.kick["vn"].wait(15)
                self.kick["vn"].clear()
                continue
            t0 = time.time()
            try:
                self._hold_vn()
                why = ""
            except (OSError, Closed, ValueError, KeyError, TypeError, IndexError) as e:
                why = str(e) or type(e).__name__
            except Exception as e:
                traceback.print_exc()
                why = type(e).__name__
            self.joined["vn"] = set()
            self._set("vn", "poll", why)
            back = 1 if time.time() - t0 > 60 else min(back * 2, 30)
            time.sleep(back)

    def _hold_vn(self):
        w = Wire(SOCKET["vn"][0])
        try:
            on, beat, heard, looked = False, time.time(), time.time(), 0.0
            while self.active("vn"):
                now = time.time()
                if now - beat > 20:
                    w.send("2")
                    beat = now
                if now - heard > QUIET:
                    raise Closed("im lặng quá lâu")
                if on and now - looked > 0.6:
                    looked = now
                    self._seats(w)
                if not w.ready(0.4):
                    continue
                text = w.read()
                heard = time.time()
                if not text:
                    continue
                if text.startswith("40"):
                    on = True
                    self._set("vn", "live")
                elif text.startswith("42"):
                    self.last["vn"] = heard
                    self._vps(text)
                elif text.startswith("41"):
                    raise Closed("nguồn ngắt")
        finally:
            w.close()

    def _seats(self, w):
        """Đăng ký thêm mã mới cần, thôi nhận mã không còn ai xem."""
        want, have = self.wanted("vn"), self.joined["vn"]
        add, drop = sorted(want - have), sorted(have - want)
        say = lambda act, part: w.send("42" + json.dumps(["regs", json.dumps({"action": act, "list": ",".join(part)})]))
        if add:
            self._whole([s for s in add if s not in self.rows["vn"] or time.time() - self.took["vn"].get(s, 0) > 20], wide=len(add) > 300)
            for k in range(0, len(add), 300):
                say("join", add[k:k + 300])
        for k in range(0, len(drop), 300):
            say("leave", drop[k:k + 300])
        self.joined["vn"] = set(want)

    def _whole(self, need, wide=False):
        """Lấy trọn hàng số (tham chiếu, trần, sàn, khối lượng) trước khi ghép từng lệnh khớp vào."""
        if not need:
            return
        if wide:
            self.board.live()
            return
        for k in range(0, len(need), 45):
            try:
                self.merge(*self._asked(need[k:k + 45]))
            except (mk.Offline, mk.NotFound, KeyError, TypeError, ValueError):
                return

    def _asked(self, part):
        got = {}
        for r in mk.fetch(f"{VPS}/getliststockdata/" + ",".join(part), 8):
            x, s = Board.vps_row(r), r.get("sym")
            if not x:
                continue
            got[s] = x
            book = {"B": self._levels(r, ("g1", "g2", "g3")), "S": self._levels(r, ("g4", "g5", "g6"))}
            if (book["B"] or book["S"]) and book != self.depth.get(s):
                self.depth[s] = book
                for sub in list(self.subs):
                    if sub.focus == s and sub.m == "vn":
                        sub.depth = True
                        sub.ev.set()
        return got, None

    # ----- giữ kết nối crypto -----

    def _loop_crypto(self):
        back, n = 1, 0
        while True:
            if not self.active("crypto"):
                self._set("crypto", "off")
                self.kick["crypto"].wait(6)
                self.kick["crypto"].clear()
                continue
            t0 = time.time()
            try:
                self._hold_crypto(SOCKET["crypto"][n % len(SOCKET["crypto"])])
                why = ""
            except (OSError, Closed, ValueError, KeyError, TypeError, IndexError) as e:
                why, n = str(e) or type(e).__name__, n + 1
            except Exception as e:
                traceback.print_exc()
                why = type(e).__name__
            if why:
                self._set("crypto", "poll", why)
                back = 1 if time.time() - t0 > 60 else min(back * 2, 30)
                time.sleep(back)

    def _hold_crypto(self, host):
        want = self.wanted("crypto")
        every = "*" in want or len(want) > WIDE
        names = ["!miniTicker@arr"] if every else [f"{s.lower()}@miniTicker" for s in sorted(want)]
        w = Wire(f"{host}/stream?streams=" + "/".join(names))
        try:
            self._set("crypto", "live")
            self.joined["crypto"] = want | {"*"} if every else want
            heard, looked = time.time(), time.time()
            while True:
                now = time.time()
                if now - looked > 1:
                    looked = now
                    new = self.wanted("crypto")
                    if not self.active("crypto") or ("*" in new or len(new) > (WIDE * 0.75 if every else WIDE)) != every or not (every or new <= want):
                        return
                    if every:
                        self.joined["crypto"] = new | {"*"}
                if now - heard > QUIET:
                    raise Closed("im lặng quá lâu")
                if not w.ready(0.5):
                    continue
                text = w.read()
                heard = time.time()
                if text:
                    self.last["crypto"] = heard
                    d = json.loads(text).get("data")
                    for x in d if isinstance(d, list) else [d]:
                        self._ticker(x)
        finally:
            w.close()

    def _ticker(self, x):
        s = x.get("s") or ""
        rows, px, o = self.rows["crypto"], num(x.get("c")), num(x.get("o"))
        if not s.endswith("USDT") or not px or not o:
            return
        r = rows.get(s)
        was = r and r[PX]
        new = [px, o, None, None, o, num(x.get("h")), num(x.get("l")), num(x.get("v")), num(x.get("q")), None, None, None, None, None]
        if r is None:
            if "*" in self.joined["crypto"] and s not in self.joined["crypto"] and s not in self.board.coin_memo[1] and s not in self.always("crypto"):
                return      # đồng ổn định giá, cặp quá ít giao dịch: bảng không hiện nên bỏ qua
            rows[s] = new
        elif r != new:
            r[:] = new
        else:
            return
        self.took["crypto"][s] = time.time()
        self.mark("crypto", s)
        if px != was:
            self._moved("crypto", s, px, was)

    # ----- dự phòng: hỏi theo nhịp -----

    def _poll(self):
        while True:
            time.sleep(3)
            self._calm()
            try:
                if mk.session("vn") == "open" and self.mode["vn"] != "live":
                    self.ask("vn")
                if self.mode["crypto"] == "poll" and self.active("crypto"):
                    self.ask("crypto")
            except (mk.Offline, mk.NotFound, KeyError, TypeError, ValueError, IndexError):
                continue
            except Exception:
                traceback.print_exc()

    def ask(self, m):
        want = self.wanted(m)
        if m == "crypto":
            if "*" in want:
                for s, r in self.board.coins().items():
                    self._ticker({"s": s, "c": r[PX], "o": r[REF], "h": r[H], "l": r[L], "v": r[VOL], "q": r[VAL]})
            else:
                self.quotes("crypto", sorted(want), 2)
            self.last["crypto"] = time.time()
            return
        if len(want) > 135:
            self.board.live()
            want = self.always("vn")
        part = sorted(want)[:135]
        for k in range(0, len(part), 45):
            self.merge(*self._asked(part[k:k + 45]))
        for r in mk.fetch(f"{VPS}/getlistindexdetail/10,11,02,03", 8):
            self._index(r)
        self.last["vn"] = time.time()

    # ----- trả giá cho phần còn lại của phần mềm -----

    def quotes(self, m, symbols, ttl):
        """Giá mới nhất từng mã. Mã đang nhận trực tiếp thì trả ngay, còn lại hỏi nguồn."""
        now, live = time.time(), self.mode[m] == "live"
        fine = lambda s: s in self.rows[m] and ((live and (s in self.joined[m] or "*" in self.joined[m])) or now - self.took[m].get(s, 0) < ttl)
        need = [s for s in symbols if not fine(s)]
        if need and m == "vn":
            for k in range(0, len(need), 45):
                self.merge(*self._asked(need[k:k + 45]))
        elif need:
            for s, q in self.mk._quotes_crypto(need).items():
                self._ticker({"s": s, "c": q["price"], "o": q["ref"], "h": q.get("h"), "l": q.get("l"), "v": q["vol"], "q": q.get("val")})
                self.took["crypto"][s] = now
        out = {}
        for s in symbols:
            r = self.rows[m].get(s)
            if r and r[PX]:
                out[s] = self.plain(m, s, r)
        return out

    def plain(self, m, s, r):
        q = {"price": r[PX], "ref": r[REF], "vol": r[VOL] or 0}
        if m == "crypto":
            return q
        return {**q, "ceil": r[CEIL], "floor": r[FLOOR], "o": r[O] or 0, "h": r[H] or 0, "l": r[L] or 0, "traded": bool(r[VOL]), "board": self.mk.info("vn", s)["x"] or "HOSE"}

    def index_quote(self, name="VNINDEX"):
        x = self.ix.get(name)
        return x and {"name": NAMES[name], "price": x[0], "ref": x[1]}

    def watch_tape(self, s):
        """Bắt đầu giữ từng lệnh khớp của một mã đang xem kỹ."""
        if s not in self.tape:
            if len(self.tape) >= self.tapes:
                self.tape.pop(next(iter(self.tape)))
            self.tape[s] = deque(maxlen=60_000)
        return self.tape[s]
