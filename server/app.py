"""T - Trading: máy chủ nhỏ chạy trên máy bạn. Mặc định chỉ máy này vào được, bật thêm thì điện thoại đã ghép mới vào được.

Chạy: python app.py            Tùy chọn: --port 8765  --no-browser
Bản web cho nhiều người: python app.py --server, xem docs/trien-khai.md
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
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

if sys.version_info < (3, 8):
    sys.exit("Can Python 3.8 tro len.")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import diary, fmt, learn, ledger, llm, peers, phone, risk, sheet, tidy, vault
from core.daily import said
from core.db import DB, PastDB
from core.ledger import LedgerError
from core.live import Sub
from core.market import NotFound, Offline, clean, now_vn
from core.people import Person, Shared
from core.practice import START
from core.service import MARKETS, Bad, Service

VERSION = "2.5"
WEB = Path(__file__).resolve().parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json", ".txt": "text/plain; charset=utf-8"}
MAX_BODY = 15_000_000
HUB: Shared = None      # phần chung, gán trong setup()
ME: Person = None       # chủ máy

# điện thoại chỉ xem và ghi lệnh, không đụng tới khóa AI, sao lưu và việc ghép máy
HOME_ONLY = ("ai/", "phone", "push", "vault", "restore", "backup", "about", "tidy")

# (phương thức, đường dẫn) → hàm(người đang hỏi, sổ đang mở, market, tham số, thân yêu cầu). u: people.Person, u.hub: people.Shared
ROUTES = {
    ("GET", "state"): lambda u, s, m, q, b: (u.hub.minds.board.tick() if m == "vn" else None, s.state(m, [q["symbol"]] if q.get("symbol") else ()))[1],
    ("GET", "equity"): lambda u, s, m, q, b: s.equity(m),
    ("GET", "analyze"): lambda u, s, m, q, b: s.look(m, q.get("symbol"), q.get("tf") or "1d"),
    ("GET", "scan"): lambda u, s, m, q, b: s.scan(m),
    ("GET", "board"): lambda u, s, m, q, b: u.hub.minds.board.table(m, q.get("v") or ""),
    ("GET", "pressure"): lambda u, s, m, q, b: u.hub.minds.press.read(s, m, clean(m, q.get("symbol"))),
    ("GET", "review"): lambda u, s, m, q, b: s.review(m),
    ("GET", "tx"): lambda u, s, m, q, b: s.db.txs(m)[::-1],
    ("GET", "symbols"): lambda u, s, m, q, b: s.mk.symbols(m),
    ("GET", "about"): lambda u, s, m, q, b: {"path": str(s.db.path), "version": VERSION},
    ("POST", "tx"): lambda u, s, m, q, b: s.save_tx(m, b, b.get("id")),
    ("POST", "tx/delete"): lambda u, s, m, q, b: s.delete_tx(m, b.get("id")),
    ("POST", "plan"): lambda u, s, m, q, b: s.set_plan(m, b.get("symbol"), b.get("stop"), b.get("target")),
    ("POST", "conf"): lambda u, s, m, q, b: s.set_conf(m, b),
    ("POST", "watch"): lambda u, s, m, q, b: s.watch(m, b.get("symbol"), b.get("on")),
    ("POST", "watch/list"): lambda u, s, m, q, b: s.watch_list(m, b.get("symbols")),
    ("GET", "tabs"): lambda u, s, m, q, b: s.tabs(m),
    ("POST", "tabs"): lambda u, s, m, q, b: s.set_tabs(m, b.get("tabs")),
    ("POST", "alert"): lambda u, s, m, q, b: s.add_alert(m, b.get("symbol"), b.get("price")),
    ("POST", "alert/delete"): lambda u, s, m, q, b: s.db.run("DELETE FROM alert WHERE id=?", b.get("id")) and {},
    ("POST", "demo"): lambda u, s, m, q, b: s.demo(m),
    ("POST", "demo/clear"): lambda u, s, m, q, b: s.clear_demo(m),
    # AI
    ("GET", "ai"): lambda u, s, m, q, b: u.ai.conf.public(),
    ("GET", "ai/detect"): lambda u, s, m, q, b: llm.detect(),
    ("GET", "ai/models"): lambda u, s, m, q, b: {"models": llm.models(u.ai.conf.load())[0]} if u.ai.conf.load() else {"models": []},
    ("POST", "ai/connect"): lambda u, s, m, q, b: llm.connect(u.ai.conf, b),
    ("POST", "ai/forget"): lambda u, s, m, q, b: u.ai.conf.forget(b.get("provider")) or {},
    ("POST", "ai/critic"): lambda u, s, m, q, b: u.ai.conf.critic(b.get("provider")) or {},
    ("GET", "council"): lambda u, s, m, q, b: u.ai.last(m, q.get("symbol") or ""),
    ("GET", "ideas"): lambda u, s, m, q, b: u.ai.ideas(s, m, q.get("wide") == "1"),
    ("GET", "brief"): lambda u, s, m, q, b: s.db.get(f"brief.{m}.{book(q)}"),
    ("GET", "chat"): lambda u, s, m, q, b: u.ai.history(m, book(q)),
    ("POST", "chat/clear"): lambda u, s, m, q, b: u.ai.forget_chat(m, book(q)) or {},
    ("GET", "ml"): lambda u, s, m, q, b: u.hub.minds.ml.overview() if m == "vn" else {"ready": False},
    ("GET", "ml/one"): lambda u, s, m, q, b: u.ai.reading(s, q.get("symbol") or "") if m == "vn" else {"ready": False},
    ("GET", "trend"): lambda u, s, m, q, b: u.hub.minds.view.build(m, book(q)),
    ("GET", "outlook"): lambda u, s, m, q, b: s.db.get(f"outlook.{m}"),
    ("GET", "forum"): lambda u, s, m, q, b: u.hub.minds.forum.page() if m == "vn" else {"last": None, "ready": False},
    ("GET", "news"): lambda u, s, m, q, b: u.hub.minds.info.news(m, q.get("symbol") or "", s.mk.info(m, q.get("symbol") or "")["n"], 12),
    ("GET", "record"): lambda u, s, m, q, b: u.ai.record(m),
    # học và luyện tập
    ("GET", "learn"): lambda u, s, m, q, b: {**learn.overview(u.sv, u.pr, m), "start": START[m]},
    ("POST", "learn/mark"): lambda u, s, m, q, b: {"done": learn.progress(u.sv.db, b.get("key"), b.get("on"))},
    ("GET", "learn/monthly"): lambda u, s, m, q, b: learn.monthly_plan(u.sv.mk, m, u.sv.db.conf(m), q.get("symbol"), q.get("monthly"), q.get("rate"), q.get("start")),
    ("POST", "paper/start"): lambda u, s, m, q, b: u.pr.start(m, b.get("amount")),
    ("POST", "paper/cancel"): lambda u, s, m, q, b: u.pr.cancel(m, b.get("id"), b.get("made"), b.get("symbol")),
    # lịch sử, tin tức, sự kiện
    ("GET", "history"): lambda u, s, m, q, b: (Service(PastDB(u.sv.db, q["round"]), u.sv.mk) if q.get("round", "").isdigit() else s).history(m) | {"rounds": u.pr.db.rounds(m)},
    ("GET", "newsfeed"): lambda u, s, m, q, b: u.hub.room.page(u.guard, m, q.get("scope") or "all", (q.get("find") or "")[:40], min(int(q.get("size") or 60), 200), q.get("before") or ""),
    ("GET", "events"): lambda u, s, m, q, b: events(u, s, m),
    ("GET", "world"): lambda u, s, m, q, b: u.hub.minds.info.world(),
    ("GET", "today"): lambda u, s, m, q, b: u.hub.today.read(s, m),
    ("GET", "peek"): lambda u, s, m, q, b: u.hub.today.peek(s, m, [clean(m, x) for x in (q.get("s") or "").split(",")[:8] if x.strip()]),
    # nhìn lại
    ("GET", "calendar"): lambda u, s, m, q, b: diary.calendar(s, m),
    ("GET", "day"): lambda u, s, m, q, b: diary.one(s, m, q.get("d")),
    ("GET", "habit"): lambda u, s, m, q, b: diary.habit(s, m),
    ("GET", "recap"): lambda u, s, m, q, b: diary.recap(s, m, q.get("p") or ""),
    # chơi theo giá trực tiếp
    ("GET", "play"): lambda u, s, m, q, b: u.play.page(m),
    ("POST", "play/save"): lambda u, s, m, q, b: u.play.save(m, b),
    ("POST", "play/clear"): lambda u, s, m, q, b: u.play.clear(m),
    # việc hằng ngày, bot đấu, rủi ro, định giá, thử chiến lược
    ("GET", "daily"): lambda u, s, m, q, b: u.daily.page(),
    ("POST", "daily/on"): lambda u, s, m, q, b: u.sv.db.put("daily.conf", {"on": bool(b.get("on"))}) or u.daily.page(),
    ("POST", "daily/write"): lambda u, s, m, q, b: u.daily.write("chieu" if b.get("slot") == "chieu" else "sang") and u.daily.page(),
    ("GET", "arena"): lambda u, s, m, q, b: u.hub.arena.table(),
    ("POST", "arena/on"): lambda u, s, m, q, b: u.hub.arena.keep(on=bool(b.get("on"))) or u.hub.arena.table(),
    ("POST", "arena/reset"): lambda u, s, m, q, b: u.hub.arena.reset() or u.hub.arena.table(),
    ("GET", "risk"): lambda u, s, m, q, b: risk.measure(s, m, u.hub.minds.board.groups() if m == "vn" else None),
    ("GET", "peers"): lambda u, s, m, q, b: peers.compare(s, u.ai.info, u.ai.board, clean(m, q.get("symbol"))) if m == "vn" else {"group": None},
    ("GET", "lab"): lambda u, s, m, q, b: u.lab.page(),
    ("POST", "lab/fetch"): lambda u, s, m, q, b: u.lab.fetch(),
    ("POST", "lab/test"): lambda u, s, m, q, b: u.lab.test(b, u.sv.db.conf("vn")),
    ("POST", "lab/save"): lambda u, s, m, q, b: {"saved": u.lab.save(b)},
    ("POST", "lab/drop"): lambda u, s, m, q, b: {"saved": u.lab.drop(b.get("name"))},
    # điện thoại, thông báo, sao lưu
    ("GET", "phone"): lambda u, s, m, q, b: {"door": u.door.public(), "push": u.push.public()},
    ("POST", "phone/on"): lambda u, s, m, q, b: u.door.set(b.get("on")),
    ("POST", "phone/drop"): lambda u, s, m, q, b: u.door.drop(b.get("id")),
    ("POST", "push/set"): lambda u, s, m, q, b: u.push.set(b),
    ("POST", "push/test"): lambda u, s, m, q, b: u.push.put(fmt.APP, "Báo thử thành công. Từ giờ cảnh báo giá, dừng lỗ và tin quan trọng sẽ tới đây.") or {},
    ("GET", "vault"): lambda u, s, m, q, b: vault.about(u.sv.db),
    ("POST", "vault/on"): lambda u, s, m, q, b: u.sv.db.put("vault", {**(u.sv.db.get("vault") or {}), "on": bool(b.get("on"))}) or vault.about(u.sv.db),
    ("POST", "vault/save"): lambda u, s, m, q, b: u.daily.save(),
    ("GET", "tidy"): lambda u, s, m, q, b: tidy.about(u.sv.db),
    ("POST", "tidy"): lambda u, s, m, q, b: tidy.sweep(u.sv.db, u.sv.mk, 0 if b.get("all") else tidy.DAYS),
}
# việc làm đổi danh sách phải canh giá
TOUCHES = {"tx", "tx/delete", "plan", "watch", "watch/list", "alert", "alert/delete", "demo", "demo/clear", "paper/start", "paper/cancel"}
# việc dài, trả lời dần từng dòng
STREAMS = {
    "council": lambda u, s, m, q, b, emit, stop: u.ai.council(s, m, b.get("symbol"), emit, stop),
    "brief": lambda u, s, m, q, b, emit, stop: u.ai.brief(s, m, book(q), emit, stop),
    "outlook": lambda u, s, m, q, b, emit, stop: u.ai.outlook_note(s, m, emit, stop),
    "forum": lambda u, s, m, q, b, emit, stop: u.hub.minds.forum.meet(emit, stop),
    "chat": lambda u, s, m, q, b, emit, stop: u.ai.chat(s, m, book(q), str(b.get("text") or ""), emit, stop, b.get("lesson")),
}


def events(u, sv, m):
    """Lịch sự kiện của mã đang giữ và theo dõi đứng trước, kèm phần bạn nhận nếu đang giữ."""
    if m != "vn":
        return {"rows": []}
    txs, today, rows = sv.db.txs(m), now_vn().date().isoformat(), []
    holding = lambda txs: {s: p["qty"] for s, p in ledger.build(txs, m)["positions"].items()}
    held, watch = holding(txs), set(sv.watched(m))
    for e in u.hub.minds.info.events():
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
        return ME.door.known(jar.get("sgd")) if ME.door else None

    def outside(self, path, raw):
        """Lối vào của điện thoại. Trả True nếu đã trả lời xong, False nếu được đi tiếp như máy tính."""
        if path == "/api/pair" and self.command == "POST":
            try:
                x = json.loads(raw)
            except ValueError:
                x = {}
            key = ME.door.pair(x.get("code"), phone_name(self.headers.get("User-Agent"))) if isinstance(x, dict) else None
            if not key:
                self.reply(403, {"error": "Mã không đúng hoặc đã hết hạn. Xem mã mới trên máy tính."})
            else:
                self.reply(200, {}, extra={"Set-Cookie": f"sgd={key}; Path=/; Max-Age=15552000; HttpOnly; SameSite=Strict"})
            return True
        if path in ("/ghep.js", "/style.css", "/theme.js", "/icon.svg", "/icon.png", "/icon-192.png", "/icon-maskable.png", "/app.webmanifest") or path.startswith("/fonts/"):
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

    def who(self):
        """Người đang hỏi (people.Person). Trên máy cá nhân, máy tính và điện thoại đã ghép đều là chủ máy."""
        return ME

    def hold(self, cut):
        """Bao quanh một kết nối đẩy dài. Bản web nhớ hàm cut để cắt ngay khi người đó đăng xuất hoặc bị khóa, xem cloud/gate.py."""
        return nullcontext()

    def body(self, name, raw):
        """Thân yêu cầu dạng JSON, None nếu không đúng dạng."""
        try:
            x = json.loads(raw) if raw else {}
        except ValueError:
            return None
        return x if isinstance(x, dict) else None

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
            return self.reply(403, {"error": f"Yêu cầu không đến từ {fmt.APP}."})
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
        u = self.who()
        sv = u.pr if book(q) == "paper" else u.sv
        stamp = now_vn().strftime("%Y-%m-%d")
        if name == "export" and self.command == "GET":
            kind = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            return self.reply(200, sheet.write(sv.db.txs(m)), kind, {"Content-Disposition": f'attachment; filename="so-lenh-{m}-{stamp}.xlsx"'})
        if name == "backup" and self.command == "GET":
            return self.reply(200, vault.copy(u.db), "application/octet-stream", {"Content-Disposition": f'attachment; filename="so-giao-dich-{stamp}.db"'})
        if name == "restore" and self.command == "POST":
            try:
                n = vault.restore(u.db, raw)
            except ValueError as e:
                raise Bad(str(e))
            u.prepare()
            return self.reply(200, {"count": n})
        if name == "live" and self.command == "GET":
            return self.live(u, m, q)
        if name == "import" and self.command == "POST":
            return self.reply(200, sv.load(m, raw if q.get("name") else raw.decode("utf-8"), q.get("name") or "", q.get("commit") == "1"))
        body = self.body(name, raw)
        if body is None:
            return self.reply(400, {"error": "Dữ liệu gửi lên chưa đúng."})
        if self.command == "POST" and name in STREAMS:
            return self.stream(lambda emit, stop: STREAMS[name](u, sv, m, q, body, emit, stop))
        f = ROUTES.get((self.command, name))
        if not f:
            return self.reply(404, {"error": "Không có chức năng này."})
        out = f(u, sv, m, q, body)
        if self.command == "POST" and name in TOUCHES:
            u.guard.changed()
            u.hub.live.fresh()
        self.reply(200, out)

    def live(self, u, m, q):
        """Đẩy giá, chỉ số và chuyện vừa xảy ra về trang ngay khi có. Trang đóng thì vòng này tự dứt."""
        live, room = u.hub.live, u.hub.room
        want = {clean(m, s) for s in (q.get("s") or "").split(",") if s}
        focus = clean(m, q.get("focus") or "") or None
        sub = live.join(Sub(u.guard, m, q.get("all") == "1", want | ({focus} if focus else set()), focus))
        head = {"n": u.bus.n, "v": VERSION}      # để trang biết phần mềm vừa được nâng cấp, và lấy lại chuyện đã lỡ lúc đứt kết nối
        if q.get("n", "").isdigit():
            sub.notes.extend(r for r in list(u.bus.rows) if r["id"] > int(q["n"]) and r["level"])
        room.seen_by, u.hub.minds.info.last_market = time.time(), m
        self.close_connection = True
        self.send_response(200)
        for k, v in (("Content-Type", "text/event-stream; charset=utf-8"), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("X-Accel-Buffering", "no"), ("Connection", "close")):
            self.send_header(k, v)
        self.end_headers()
        try:
            with self.hold(sub.cut):
                while not sub.gone:
                    out, head = {**live.next(sub), **head}, {}
                    room.seen_by = time.time()
                    self.wfile.write(b"data: " + json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n\n")
        except (OSError, ValueError):
            pass
        finally:
            live.leave(sub)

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
            with self.hold(lambda: (stop.set(), events.put(None))):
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
    """Dựng mọi phần, chưa chạy việc nền. Máy cá nhân chỉ có một người, nên phần chung và phần riêng dùng một sổ."""
    global HUB, ME
    HUB = Shared(db, llm.Settings(db))
    ME = Person(db, HUB)
    HUB.join(ME)


def start():
    """Mở cửa cho điện thoại rồi chạy các việc nền."""
    ME.push, ME.door = phone.Push(ME.db, ME.bus), phone.Door(ME.db, door)
    HUB.start()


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
    ap = argparse.ArgumentParser(description=fmt.APP)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--desktop", action="store_true", help="chạy bên trong cửa sổ phần mềm, stdin đóng thì tự thoát")
    ap.add_argument("--server", action="store_true", help="bản web cho nhiều người, xem docs/trien-khai.md")
    a = ap.parse_args()
    if a.server:
        from cloud import serve
        if a.desktop:
            threading.Thread(target=follow_parent, daemon=True).start()
        return serve.main()
    a.no_browser = a.no_browser or a.desktop
    show = lambda p: None if a.no_browser else webbrowser.open(f"http://127.0.0.1:{p}/")
    server = None
    for port in range(a.port, a.port + 20):
        try:
            server = Server(("127.0.0.1", port), Handler)
            break
        except OSError:
            if not a.desktop and running(port):
                print(f"{fmt.APP} đang chạy sẵn ở http://127.0.0.1:{port}/")
                return show(port)
    if not server:
        sys.exit("Không mở được cổng nào để chạy.")
    db = DB()
    setup(db)
    start()
    if a.desktop:
        threading.Thread(target=follow_parent, daemon=True).start()
    print(f"{fmt.APP}: http://127.0.0.1:{port}/\nDữ liệu: {db.path}\nGiữ cửa sổ này mở khi dùng, đóng lại để thoát.", flush=True)
    threading.Timer(0.4, show, [port]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
