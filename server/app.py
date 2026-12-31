"""Sổ giao dịch: máy chủ nhỏ chạy trên máy bạn. Mặc định chỉ máy này vào được, bật thêm thì điện thoại đã ghép mới vào được.

Chạy: python app.py            Tùy chọn: --port 8765  --no-browser
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

if sys.version_info < (3, 8):
    sys.exit("Can Python 3.8 tro len.")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import diary, fmt, learn, ledger, llm, peers, phone, risk, sheet, tidy, vault
from core.arena import Arena
from core.bots import Bots
from core.bus import Bus
from core.daily import Daily, said
from core.db import DB, PaperDB, PastDB
from core.guard import Guard
from core.lab import Lab
from core.ledger import LedgerError
from core.live import Live, Sub
from core.market import COINS, Market, NotFound, Offline, clean, now_vn
from core.newsroom import Newsroom
from core.play import Play
from core.practice import START, Practice
from core.service import MARKETS, Bad, Service
from core.today import Today

VERSION = "2.5"
WEB = Path(__file__).resolve().parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json", ".txt": "text/plain; charset=utf-8"}
MAX_BODY = 15_000_000
SV: Service = None      # sổ thật, gán trong setup()
PR: Practice = None     # tài khoản luyện tập
AI: Bots = None
BUS = GUARD = LIVE = ROOM = ARENA = DAILY = LAB = TODAY = PLAY = PUSH = DOOR = None

# điện thoại chỉ xem và ghi lệnh, không đụng tới khóa AI, sao lưu và việc ghép máy
HOME_ONLY = ("ai/", "phone", "push", "vault", "restore", "backup", "about", "tidy")

# (phương thức, đường dẫn) → hàm(sổ đang mở, market, tham số, thân yêu cầu)
ROUTES = {
    ("GET", "state"): lambda s, m, q, b: (AI.board.tick() if m == "vn" else None, s.state(m, [q["symbol"]] if q.get("symbol") else ()))[1],
    ("GET", "equity"): lambda s, m, q, b: s.equity(m),
    ("GET", "analyze"): lambda s, m, q, b: s.look(m, q.get("symbol"), q.get("tf") or "1d"),
    ("GET", "scan"): lambda s, m, q, b: s.scan(m),
    ("GET", "board"): lambda s, m, q, b: AI.board.table(m, q.get("v") or ""),
    ("GET", "pressure"): lambda s, m, q, b: AI.press.read(s, m, clean(m, q.get("symbol"))),
    ("GET", "review"): lambda s, m, q, b: s.review(m),
    ("GET", "tx"): lambda s, m, q, b: s.db.txs(m)[::-1],
    ("GET", "symbols"): lambda s, m, q, b: s.mk.symbols(m),
    ("GET", "about"): lambda s, m, q, b: {"path": str(s.db.path), "version": VERSION},
    ("POST", "tx"): lambda s, m, q, b: s.save_tx(m, b, b.get("id")),
    ("POST", "tx/delete"): lambda s, m, q, b: s.delete_tx(m, b.get("id")),
    ("POST", "plan"): lambda s, m, q, b: s.set_plan(m, b.get("symbol"), b.get("stop"), b.get("target")),
    ("POST", "conf"): lambda s, m, q, b: s.set_conf(m, b),
    ("POST", "watch"): lambda s, m, q, b: s.watch(m, b.get("symbol"), b.get("on")),
    ("POST", "watch/list"): lambda s, m, q, b: s.watch_list(m, b.get("symbols")),
    ("GET", "tabs"): lambda s, m, q, b: s.tabs(m),
    ("POST", "tabs"): lambda s, m, q, b: s.set_tabs(m, b.get("tabs")),
    ("POST", "alert"): lambda s, m, q, b: s.add_alert(m, b.get("symbol"), b.get("price")),
    ("POST", "alert/delete"): lambda s, m, q, b: s.db.run("DELETE FROM alert WHERE id=?", b.get("id")) and {},
    ("POST", "demo"): lambda s, m, q, b: s.demo(m),
    ("POST", "demo/clear"): lambda s, m, q, b: s.clear_demo(m),
    # AI
    ("GET", "ai"): lambda s, m, q, b: AI.conf.public(),
    ("GET", "ai/detect"): lambda s, m, q, b: llm.detect(),
    ("GET", "ai/models"): lambda s, m, q, b: {"models": llm.models(AI.conf.load())[0]} if AI.conf.load() else {"models": []},
    ("POST", "ai/connect"): lambda s, m, q, b: llm.connect(AI.conf, b),
    ("POST", "ai/forget"): lambda s, m, q, b: AI.conf.forget(b.get("provider")) or {},
    ("POST", "ai/critic"): lambda s, m, q, b: AI.conf.critic(b.get("provider")) or {},
    ("GET", "council"): lambda s, m, q, b: AI.last(m, q.get("symbol") or ""),
    ("GET", "ideas"): lambda s, m, q, b: AI.ideas(s, m, q.get("wide") == "1"),
    ("GET", "brief"): lambda s, m, q, b: s.db.get(f"brief.{m}.{book(q)}"),
    ("GET", "chat"): lambda s, m, q, b: AI.history(m, book(q)),
    ("POST", "chat/clear"): lambda s, m, q, b: AI.forget_chat(m, book(q)) or {},
    ("GET", "ml"): lambda s, m, q, b: AI.ml.overview() if m == "vn" else {"ready": False},
    ("GET", "ml/one"): lambda s, m, q, b: AI.reading(s, q.get("symbol") or "") if m == "vn" else {"ready": False},
    ("GET", "trend"): lambda s, m, q, b: AI.view.build(m, book(q)),
    ("GET", "outlook"): lambda s, m, q, b: s.db.get(f"outlook.{m}"),
    ("GET", "forum"): lambda s, m, q, b: AI.forum.page(SV) if m == "vn" else {"last": None, "ready": False},
    ("GET", "news"): lambda s, m, q, b: AI.info.news(m, q.get("symbol") or "", s.mk.info(m, q.get("symbol") or "")["n"], 12),
    ("GET", "record"): lambda s, m, q, b: AI.record(m),
    # học và luyện tập
    ("GET", "learn"): lambda s, m, q, b: {**learn.overview(SV, PR, m), "start": START[m]},
    ("POST", "learn/mark"): lambda s, m, q, b: {"done": learn.progress(SV.db, b.get("key"), b.get("on"))},
    ("GET", "learn/monthly"): lambda s, m, q, b: learn.monthly_plan(SV.mk, m, SV.db.conf(m), q.get("symbol"), q.get("monthly"), q.get("rate"), q.get("start")),
    ("POST", "paper/start"): lambda s, m, q, b: PR.start(m, b.get("amount")),
    ("POST", "paper/cancel"): lambda s, m, q, b: PR.cancel(m, b.get("id"), b.get("made"), b.get("symbol")),
    # lịch sử, tin tức, sự kiện
    ("GET", "history"): lambda s, m, q, b: (Service(PastDB(SV.db, q["round"]), SV.mk) if q.get("round", "").isdigit() else s).history(m) | {"rounds": PR.db.rounds(m)},
    ("GET", "newsfeed"): lambda s, m, q, b: ROOM.page(m, q.get("scope") or "all", (q.get("find") or "")[:40], min(int(q.get("size") or 60), 200), q.get("before") or ""),
    ("GET", "events"): lambda s, m, q, b: events(s, m),
    ("GET", "world"): lambda s, m, q, b: AI.info.world(),
    ("GET", "today"): lambda s, m, q, b: TODAY.read(s, m),
    ("GET", "peek"): lambda s, m, q, b: TODAY.peek(s, m, [clean(m, x) for x in (q.get("s") or "").split(",")[:8] if x.strip()]),
    # nhìn lại
    ("GET", "calendar"): lambda s, m, q, b: diary.calendar(s, m),
    ("GET", "day"): lambda s, m, q, b: diary.one(s, m, q.get("d")),
    ("GET", "habit"): lambda s, m, q, b: diary.habit(s, m),
    ("GET", "recap"): lambda s, m, q, b: diary.recap(s, m, q.get("p") or ""),
    # chơi theo giá trực tiếp
    ("GET", "play"): lambda s, m, q, b: PLAY.page(m),
    ("POST", "play/save"): lambda s, m, q, b: PLAY.save(m, b),
    ("POST", "play/clear"): lambda s, m, q, b: PLAY.clear(m),
    # việc hằng ngày, bot đấu, rủi ro, định giá, thử chiến lược
    ("GET", "daily"): lambda s, m, q, b: DAILY.page(),
    ("POST", "daily/on"): lambda s, m, q, b: SV.db.put("daily.conf", {"on": bool(b.get("on"))}) or DAILY.page(),
    ("POST", "daily/write"): lambda s, m, q, b: DAILY.write("chieu" if b.get("slot") == "chieu" else "sang") and DAILY.page(),
    ("GET", "arena"): lambda s, m, q, b: ARENA.table(),
    ("POST", "arena/on"): lambda s, m, q, b: ARENA.keep(on=bool(b.get("on"))) or ARENA.table(),
    ("POST", "arena/reset"): lambda s, m, q, b: ARENA.reset() or ARENA.table(),
    ("GET", "risk"): lambda s, m, q, b: risk.measure(s, m, AI.board.groups() if m == "vn" else None),
    ("GET", "peers"): lambda s, m, q, b: peers.compare(s, AI.info, AI.board, clean(m, q.get("symbol"))) if m == "vn" else {"group": None},
    ("GET", "lab"): lambda s, m, q, b: LAB.page(),
    ("POST", "lab/fetch"): lambda s, m, q, b: LAB.fetch(),
    ("POST", "lab/test"): lambda s, m, q, b: LAB.test(b, SV.db.conf("vn")),
    ("POST", "lab/save"): lambda s, m, q, b: {"saved": LAB.save(b)},
    ("POST", "lab/drop"): lambda s, m, q, b: {"saved": LAB.drop(b.get("name"))},
    # điện thoại, thông báo, sao lưu
    ("GET", "phone"): lambda s, m, q, b: {"door": DOOR.public(), "push": PUSH.public()},
    ("POST", "phone/on"): lambda s, m, q, b: DOOR.set(b.get("on")),
    ("POST", "phone/drop"): lambda s, m, q, b: DOOR.drop(b.get("id")),
    ("POST", "push/set"): lambda s, m, q, b: PUSH.set(b),
    ("POST", "push/test"): lambda s, m, q, b: PUSH.put("Sổ giao dịch", "Báo thử thành công. Từ giờ cảnh báo giá, dừng lỗ và tin quan trọng sẽ tới đây.") or {},
    ("GET", "vault"): lambda s, m, q, b: vault.about(SV.db),
    ("POST", "vault/on"): lambda s, m, q, b: SV.db.put("vault", {**(SV.db.get("vault") or {}), "on": bool(b.get("on"))}) or vault.about(SV.db),
    ("POST", "vault/save"): lambda s, m, q, b: DAILY.save(),
    ("GET", "tidy"): lambda s, m, q, b: tidy.about(SV.db),
    ("POST", "tidy"): lambda s, m, q, b: tidy.sweep(SV.db, SV.mk, 0 if b.get("all") else tidy.DAYS),
}
# việc làm đổi danh sách phải canh giá
TOUCHES = {"tx", "tx/delete", "plan", "watch", "watch/list", "alert", "alert/delete", "demo", "demo/clear", "paper/start", "paper/cancel"}
# việc dài, trả lời dần từng dòng
STREAMS = {
    "council": lambda s, m, q, b, emit, stop: AI.council(s, m, b.get("symbol"), emit, stop),
    "brief": lambda s, m, q, b, emit, stop: AI.brief(s, m, book(q), emit, stop),
    "outlook": lambda s, m, q, b, emit, stop: AI.outlook_note(s, m, emit, stop),
    "forum": lambda s, m, q, b, emit, stop: AI.forum.meet(SV, emit, stop),
    "chat": lambda s, m, q, b, emit, stop: AI.chat(s, m, book(q), str(b.get("text") or ""), emit, stop, b.get("lesson")),
}


def events(sv, m):
    """Lịch sự kiện của mã đang giữ và theo dõi đứng trước, kèm phần bạn nhận nếu đang giữ."""
    if m != "vn":
        return {"rows": []}
    txs, today, rows = sv.db.txs(m), now_vn().date().isoformat(), []
    holding = lambda txs: {s: p["qty"] for s, p in ledger.build(txs, m)["positions"].items()}
    held, watch = holding(txs), set(sv.watched(m))
    for e in AI.info.events():
        if e["day"] >= today:
            rows.append({**e, "text": said(e, held.get(e["s"], 0)), "mine": 2 if e["s"] in held else 1 if e["s"] in watch else 0, "qty": held.get(e["s"], 0)})
        elif e["k"] == "cash" and e.get("cash") and (e.get("pay") or "") >= today:      # đã chốt quyền, đang chờ tiền: tính theo số cổ phiếu có trước ngày chốt
            had = holding([t for t in txs if t["ts"][:10] < e["day"]]).get(e["s"], 0)
            if had:
                rows.append({**e, "k": "pay", "day": e["pay"], "text": f"tiền cổ tức về, khoảng {fmt.money(m, e['cash'] * had * 0.95)} sau thuế cho {fmt.qty(had)} cổ phiếu.", "mine": 2, "qty": had})
    return {"today": today, "rows": sorted(rows, key=lambda e: e["day"])}


def book(q):
    return "paper" if q.get("book") == "paper" else "real"


def spoken(e):
    """(mã HTTP, câu báo lỗi) cho người dùng, hoặc None nếu là lỗi của phần mềm."""
    if isinstance(e, (Bad, LedgerError, llm.LLMError)):
        return 400, str(e)
    if isinstance(e, NotFound):
        return 404, "Không tìm thấy mã này."
    if isinstance(e, Offline):
        return 502, "Không lấy được giá. Kiểm tra kết nối mạng rồi thử lại."
    traceback.print_exc()
    return 500, "Phần mềm gặp lỗi. Thử lại, nếu vẫn bị thì khởi động lại phần mềm."


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "SoGiaoDich"

    def log_message(self, *a):
        pass

    def reply(self, code, body, kind="application/json; charset=utf-8", extra=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def trusted(self):
        """Chỉ nhận yêu cầu từ chính trang này, chặn trang web khác gọi vào sổ của bạn."""
        port, host = self.server.server_address[1], self.headers.get("Host") or ""
        if getattr(self.server, "outside", False):
            if not host.endswith(f":{port}") or not phone.private(host):
                return False
            hosts = {host}
        else:
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if host not in hosts:
                return False
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc not in hosts:
            return False
        return self.command == "GET" or self.headers.get("X-App") == "so-giao-dich"

    def guest(self):
        """Điện thoại đang hỏi, đã ghép thì trả về máy đó."""
        jar = dict(x.strip().partition("=")[::2] for x in (self.headers.get("Cookie") or "").split(";") if "=" in x)
        return DOOR.known(jar.get("sgd")) if DOOR else None

    def outside(self, path, raw):
        """Lối vào của điện thoại. Trả True nếu đã trả lời xong, False nếu được đi tiếp như máy tính."""
        if path == "/api/pair" and self.command == "POST":
            try:
                x = json.loads(raw)
            except ValueError:
                x = {}
            key = DOOR.pair(x.get("code"), phone_name(self.headers.get("User-Agent"))) if isinstance(x, dict) else None
            if not key:
                self.reply(403, {"error": "Mã không đúng hoặc đã hết hạn. Xem mã mới trên máy tính."})
            else:
                self.reply(200, {}, extra={"Set-Cookie": f"sgd={key}; Path=/; Max-Age=15552000; HttpOnly; SameSite=Strict"})
            return True
        if path in ("/ghep.js", "/style.css", "/theme.js", "/icon.svg", "/icon.png", "/app.webmanifest") or path.startswith("/fonts/"):
            return False
        if self.guest():
            if path.startswith("/api/") and path[5:].startswith(HOME_ONLY):
                self.reply(403, {"error": "Phần này chỉ mở được trên máy tính."})
                return True
            return False
        if path.startswith("/api/"):
            self.reply(401, {"error": "Điện thoại này chưa được ghép với máy tính.", "kind": "pair"})
        else:
            self.reply(200, (WEB / "ghep.html").read_bytes(), TYPES[".html"])
        return True

    def do_GET(self):
        self.handle_request()

    def do_POST(self):
        self.handle_request()

    def handle_request(self):
        size = int(self.headers.get("Content-Length") or 0)
        if size > MAX_BODY:
            self.close_connection = True
            return self.reply(413, {"error": "File quá lớn."})
        raw = self.rfile.read(size) if size else b""
        if not self.trusted():
            return self.reply(403, {"error": "Yêu cầu không đến từ Sổ giao dịch."})
        url = urlsplit(self.path)
        path, q = unquote(url.path), {k: v[-1] for k, v in parse_qs(url.query).items()}
        try:
            if getattr(self.server, "outside", False) and self.outside(path, raw):
                return
            if path.startswith("/api/"):
                return self.api(path[5:], q, raw)
            if self.command == "GET":
                return self.static(path)
            self.reply(404, {"error": "Không có trang này."})
        except (BrokenPipeError, ConnectionError):
            pass
        except Exception as e:
            code, text = spoken(e)
            self.reply(code, {"error": text, "kind": getattr(e, "kind", None)})

    def api(self, name, q, raw):
        if name == "ping":
            return self.reply(200, {"app": "so-giao-dich", "version": VERSION})
        m = q.get("market")
        if m not in MARKETS:
            return self.reply(400, {"error": "Thiếu thị trường."})
        sv = PR if book(q) == "paper" else SV
        stamp = now_vn().strftime("%Y-%m-%d")
        if name == "export" and self.command == "GET":
            kind = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            return self.reply(200, sheet.write(sv.db.txs(m)), kind, {"Content-Disposition": f'attachment; filename="so-lenh-{m}-{stamp}.xlsx"'})
        if name == "backup" and self.command == "GET":
            return self.reply(200, vault.copy(SV.db), "application/octet-stream", {"Content-Disposition": f'attachment; filename="so-giao-dich-{stamp}.db"'})
        if name == "restore" and self.command == "POST":
            try:
                n = vault.restore(SV.db, raw)
            except ValueError as e:
                raise Bad(str(e))
            prepare()
            return self.reply(200, {"count": n})
        if name == "live" and self.command == "GET":
            return self.live(sv, m, q)
        if name == "import" and self.command == "POST":
            return self.reply(200, sv.load(m, raw if q.get("name") else raw.decode("utf-8"), q.get("name") or "", q.get("commit") == "1"))
        try:
            body = json.loads(raw) if raw else {}
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return self.reply(400, {"error": "Dữ liệu gửi lên chưa đúng."})
        if self.command == "POST" and name in STREAMS:
            return self.stream(lambda emit, stop: STREAMS[name](sv, m, q, body, emit, stop))
        f = ROUTES.get((self.command, name))
        if not f:
            return self.reply(404, {"error": "Không có chức năng này."})
        out = f(sv, m, q, body)
        if self.command == "POST" and name in TOUCHES and GUARD:
            GUARD.changed()
            LIVE.fresh()
        self.reply(200, out)

    def live(self, sv, m, q):
        """Đẩy giá, chỉ số và chuyện vừa xảy ra về trang ngay khi có. Trang đóng thì vòng này tự dứt."""
        want = {clean(m, s) for s in (q.get("s") or "").split(",") if s}
        focus = clean(m, q.get("focus") or "") or None
        sub = LIVE.join(Sub(m, q.get("all") == "1", want | ({focus} if focus else set()), focus))
        head = {"n": BUS.n, "v": VERSION}      # để trang biết phần mềm vừa được nâng cấp, và lấy lại chuyện đã lỡ lúc đứt kết nối
        if q.get("n", "").isdigit():
            sub.notes.extend(r for r in list(BUS.rows) if r["id"] > int(q["n"]) and r["level"])
        ROOM.seen_by, AI.info.last_market = time.time(), m
        self.close_connection = True
        self.send_response(200)
        for k, v in (("Content-Type", "text/event-stream; charset=utf-8"), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("X-Accel-Buffering", "no"), ("Connection", "close")):
            self.send_header(k, v)
        self.end_headers()
        try:
            while True:
                out, head = {**LIVE.next(sub), **head}, {}
                ROOM.seen_by = time.time()
                self.wfile.write(b"data: " + json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n\n")
        except (OSError, ValueError):
            pass
        finally:
            LIVE.leave(sub)

    def stream(self, work):
        """Đẩy từng sự kiện về trang, mỗi dòng một JSON. Trang ngắt kết nối thì dừng luôn việc đang làm."""
        events, stop = queue.Queue(), llm.Stop()

        def run():
            try:
                work(events.put, stop)
            except llm.Stopped:
                pass
            except Exception as e:
                events.put({"k": "error", "t": spoken(e)[1], "kind": getattr(e, "kind", None)})
            finally:
                events.put(None)
        self.close_connection = True
        self.send_response(200)
        for k, v in (("Content-Type", "application/x-ndjson; charset=utf-8"), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("Connection", "close")):
            self.send_header(k, v)
        self.end_headers()
        threading.Thread(target=run, daemon=True).start()
        try:
            while True:
                try:
                    e = events.get(timeout=2)
                except queue.Empty:
                    self.wfile.write(b"\n")   # nhịp giữ kết nối, nhờ đó biết trang còn mở không
                    continue
                if e is None:
                    return
                self.wfile.write(json.dumps(e, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
        finally:
            stop.set()

    def static(self, path):
        f = (WEB / (path.lstrip("/") or "index.html")).resolve()
        if WEB not in f.parents or not f.is_file():
            return self.reply(404, {"error": "Không có trang này."})
        self.reply(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"), {"Cache-Control": "no-cache"})


def phone_name(agent):
    a = agent or ""
    kind = "iPhone" if "iPhone" in a else "iPad" if "iPad" in a else "Android" if "Android" in a else "Máy khác"
    return kind + (", Chrome" if "Chrome" in a or "CriOS" in a else ", Safari" if "Safari" in a else "")


def running(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1.5) as r:
            return json.loads(r.read()).get("app") == "so-giao-dich"
    except Exception:
        return False


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"   # trên Windows cờ này cho hai bản chạy chung một cổng


def setup(db):
    """Dựng mọi phần, chưa chạy việc nền."""
    global SV, PR, AI, BUS, GUARD, LIVE, ROOM, ARENA, DAILY, LAB, TODAY, PLAY
    market, BUS = Market(db), Bus(db)
    SV, PR, AI = Service(db, market, BUS), Practice(PaperDB(db), market, BUS), Bots(db, market)
    GUARD = SV.watcher = PR.watcher = Guard(SV, PR, BUS)
    LIVE = Live(market, AI.board, GUARD)
    LIVE.hooks.append(GUARD.tick)
    BUS.ears.append(LIVE.hear)
    big = set(AI.ml.profile["core"]) if AI.ml.profile else set()
    ROOM = AI.info.room = Newsroom(db, AI.info, BUS, GUARD, lambda m: {r["s"] for r in market.symbols(m)}, lambda m: big | GUARD.symbols("vn") if m == "vn" else set(COINS))
    ARENA = Arena(db, market, AI.board, AI.ml, AI, BUS)
    PLAY = Play(db)
    DAILY, LAB, TODAY = Daily(SV, PR, AI, ARENA, BUS), Lab(db, market, AI.board), Today(market, AI.press, AI.board)
    prepare()


def prepare():
    """Sổ có từ bản cũ hoặc vừa khôi phục thì dựng nhật ký cho đủ, và ghi nhận các mã đã xem."""
    tidy.start(SV.db)
    for s in (SV, PR):
        for m in MARKETS:
            try:
                s.seed(m)
            except LedgerError:
                pass


def start():
    """Chạy các việc nền: giá trực tiếp, canh giá, đọc tin, việc hằng ngày, cửa cho điện thoại."""
    global PUSH, DOOR
    PUSH, DOOR = phone.Push(SV.db, BUS), phone.Door(SV.db, door)
    for x in (LIVE, GUARD, ROOM, DAILY):
        x.start()


def door(port):
    s = Server(("0.0.0.0", port), Handler)
    s.outside = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def follow_parent():
    """Cửa sổ phần mềm giữ đầu kia của stdin. Cửa sổ đóng hoặc hỏng thì máy chủ cũng thoát, không chạy ngầm mồ côi."""
    try:
        while sys.stdin.buffer.read(1):
            pass
    except (OSError, ValueError):
        pass
    os._exit(0)


def main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Sổ giao dịch")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--desktop", action="store_true", help="chạy bên trong cửa sổ phần mềm")
    a = ap.parse_args()
    a.no_browser = a.no_browser or a.desktop
    show = lambda p: None if a.no_browser else webbrowser.open(f"http://127.0.0.1:{p}/")
    server = None
    for port in range(a.port, a.port + 20):
        try:
            server = Server(("127.0.0.1", port), Handler)
            break
        except OSError:
            if not a.desktop and running(port):
                print(f"Sổ giao dịch đang chạy sẵn ở http://127.0.0.1:{port}/")
                return show(port)
    if not server:
        sys.exit("Không mở được cổng nào để chạy.")
    db = DB()
    setup(db)
    start()
    if a.desktop:
        threading.Thread(target=follow_parent, daemon=True).start()
    print(f"Sổ giao dịch: http://127.0.0.1:{port}/\nDữ liệu: {db.path}\nGiữ cửa sổ này mở khi dùng, đóng lại để thoát.", flush=True)
    threading.Timer(0.4, show, [port]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
