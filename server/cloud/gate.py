"""Cửa vào của bản web. Mọi yêu cầu đi qua đây theo đúng thứ tự này, sai ở bước nào thì dừng ở bước đó:

1. Dạng yêu cầu, độ dài, tên miền, HTTPS.
2. Có đúng là trang này gọi không, hay một trang khác lén gọi.
3. Phiên đăng nhập, trạng thái và vai trò của tài khoản.
4. Số lần gọi và số việc làm cùng lúc.
5. Đọc thân yêu cầu, xét từng ô, rồi mới giao cho app.py làm trên sổ của đúng người đó.

Đường nào không có tên trong các bảng dưới đây thì không ai gọi được, kể cả khi app.py vừa có thêm đường mới.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import math
import re
import select
import socket
import socketserver
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from http import HTTPStatus
from types import SimpleNamespace
from urllib.parse import parse_qs, unquote, urlsplit

import app
from core.market import clean
from core.service import MARKETS, Bad

from . import accounts as acc
from . import health, net, quiet
from .house import Gone
from .limits import Limits, nearby


class No(Exception):
    """Từ chối một yêu cầu, hiện nguyên văn cho người dùng."""

    def __init__(self, code, text, kind=None):
        super().__init__(text)
        self.code, self.kind = code, kind


# ---------- đường nào dành cho ai ----------

def ways(get="", post=""):
    return frozenset([("GET", x) for x in get.split()] + [("POST", x) for x in post.split()])


MINE = ways(      # người dùng đang hoạt động, luôn chỉ trên sổ của chính mình
    "state equity analyze scan board pressure review tx symbols about tabs ai ai/detect ai/models council ideas brief chat ml ml/one trend outlook forum news record learn learn/monthly history newsfeed "
    "events world today peek calendar day habit recap play daily arena risk peers lab export backup live",
    "tx tx/delete plan conf watch watch/list tabs alert alert/delete demo demo/clear ai/connect ai/forget ai/critic chat/clear learn/mark paper/start paper/cancel play/save play/clear daily/on daily/write "
    "lab/test lab/save lab/drop import restore")
ASKS = {("POST", "ai/connect"): 90, ("GET", "ai/models"): 60, ("POST", "daily/write"): 300}      # cũng gọi AI của người hỏi nhưng chỉ trả lời một lần: số giây tối đa
WHOLE = 1200                                                                            # số giây tối đa cho cả một cuộc hỏi bot, kể cả lúc chờ vì dịch vụ giới hạn lượt
LONG = frozenset("council brief outlook chat".split())                                  # POST, AI của chính người hỏi trả lời dần
ADMIN = ways("", "arena/on arena/reset lab/fetch")                                      # việc chung của cả máy chủ
OFF = ways("phone vault tidy", "phone/on phone/drop push/set push/test vault/on vault/save tidy forum")      # chỉ có trên máy cá nhân
OPEN = ways("me", "me/join me/enter me/reset")                                          # chưa đăng nhập cũng gọi được
SELF = ways("me/backups me/backup", "me/leave me/leave-all me/password me/confirm me/reset/cancel me/delete me/restore")
KEEPERS = ways("admin/people admin/log admin/health", "admin/approve admin/reject admin/lock admin/unlock admin/role admin/code admin/switch")      # quản trị viên
WAITING = ways("", "me/leave me/leave-all me/password me/delete me/reset/cancel")       # tài khoản chờ duyệt chỉ được làm chừng này
SURE = ways("", "restore me/restore admin/code admin/role")                             # phải nhập lại mật khẩu trong mười phút gần nhất

# ---------- giới hạn ----------

SIZES = {"import": 5_000_000, "restore": 25_000_000, "tabs": 300_000, "play/save": 400_000, "chat": 65_536}      # thân yêu cầu lớn nhất, các đường khác 32 KB, tài khoản 4 KB
RATES = {      # (số lần, trong bao nhiêu giây) cho mỗi người
    **dict.fromkeys(("analyze", "pressure", "peers", "news", "ml/one"), (60, 60)), "peek": (120, 60), "import": (10, 300), "restore": (5, 600), "me/restore": (5, 600), "backup": (6, 300), "me/backup": (12, 300), "export": (12, 300),
    "lab/test": (10, 60), "ai/connect": (10, 60), "ai/models": (20, 60), "demo": (5, 60), "daily/write": (6, 300)}
TALKING = (20, 60)                  # việc AI, tính chung mọi loại
PAGES, TALKS, TASKS = 12, 2, 6      # mỗi người: số trang nhận giá trực tiếp, số việc AI, số yêu cầu khác chạy cùng lúc
ROOM = {"watch": 300, "alert": 300, "tx": 20_000, "round": 1000}      # số dòng nhiều nhất mỗi sổ
PATIENCE = {"import": 120, "restore": 120}      # số giây chờ gửi xong thân yêu cầu, các đường khác 30
AGAIN = 600                         # nhập lại mật khẩu xong thì được làm việc quan trọng trong mười phút
TEXTS = {"symbol": 40, "kind": 20, "ts": 30, "tag": 300, "note": 4000, "text": 20_000, "lesson": 20_000, "provider": 30, "base": 300, "key": 1000, "model": 200, "name": 200, "slot": 20, "made": 40, "pick": 20,
         "email": 254, "password": 1000, "old": 1000, "new": 1000, "code": 60, "role": 20, "what": 20}
NUMBERS = ("price", "stop", "target", "qty", "amount", "fee", "tax", "rank", "mins")
WRONG = "Dữ liệu gửi lên chưa đúng."

HEADS = {
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin", "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=(), serial=(), hid=(), midi=(), display-capture=()"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; style-src-elem 'self'{extra}; style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
       "manifest-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'")


def sane(v, deep=7):
    """Số không quá lớn, chữ cất được vào sổ, không lồng quá sâu."""
    if v is None or isinstance(v, bool):
        return True
    if isinstance(v, (int, float)):
        return -1e18 <= v <= 1e18
    if isinstance(v, str):
        try:
            return "\0" not in v and v.encode("utf-8") is not None
        except UnicodeEncodeError:
            return False
    return deep > 0 and (not isinstance(v, dict) or all(len(k) <= 100 and sane(k) for k in v)) and all(sane(x, deep - 1) for x in (v.values() if isinstance(v, dict) else v))


def _never(x):
    raise ValueError(x)


def parse(raw):
    """Thân JSON của một yêu cầu, None nếu có ô nào không đúng kiểu. Các hàm phía sau nhờ vậy không gặp thứ chúng không lường trước."""
    try:
        x = json.loads(raw.decode("utf-8"), parse_constant=_never) if raw else {}
    except (ValueError, RecursionError):
        return None
    if not isinstance(x, dict) or not sane(x):
        return None
    for k, v in x.items():
        if v is None:
            continue
        if k in TEXTS and not (isinstance(v, str) and len(v) <= TEXTS[k]):
            return None
        if k == "id" and not (isinstance(v, str) and len(v) <= 64 or isinstance(v, int) and not isinstance(v, bool) and 0 < v < 2 ** 53):
            return None
        if k in NUMBERS and (isinstance(v, bool) or not isinstance(v, (int, float, str)) or isinstance(v, str) and len(v) > 40):
            return None
    return x


# ---------- phần dùng chung của mọi kết nối ----------

class Turns:
    """Số việc đang làm cùng lúc, đếm riêng từng khóa."""

    def __init__(self):
        self.turn, self.n = threading.Condition(), {}

    @contextmanager
    def take(self, key, most, wait=0.0, say="Bạn đang mở quá nhiều thứ cùng lúc. Đóng bớt rồi thử lại."):
        end = time.monotonic() + wait
        with self.turn:
            while self.n.get(key, 0) >= most:
                left = end - time.monotonic()
                if left <= 0:
                    raise No(429, say)
                self.turn.wait(left)
            self.n[key] = self.n.get(key, 0) + 1
        try:
            yield
        finally:
            with self.turn:
                self.n[key] -= 1
                if not self.n[key]:
                    del self.n[key]
                self.turn.notify_all()

    def count(self, kind):
        with self.turn:
            return sum(n for (k, *_), n in self.n.items() if k == kind)


def closed(line):
    """Bên kia đã đóng kết nối này chưa. Chỉ nhìn chứ không lấy gì ra, và không chờ."""
    try:
        if hasattr(select, "poll"):      # select chỉ nhận số file dưới 1024, máy chủ đông người thì vượt
            p = select.poll()
            p.register(line, select.POLLIN)
            ready = p.poll(0)
        else:
            ready = select.select([line], [], [], 0)[0]
        return bool(ready) and not line.recv(1, socket.MSG_PEEK)
    except (OSError, ValueError):
        return True


def pages(plain):
    """Mọi file của giao diện, đọc sẵn vào bộ nhớ. Trang ghép điện thoại chỉ có trên máy cá nhân nên không có ở đây."""
    out = {}
    for f in sorted(app.WEB.rglob("*")):
        if f.is_file() and not f.name.startswith("ghep."):
            out["/" + f.relative_to(app.WEB).as_posix()] = [f.read_bytes(), app.TYPES.get(f.suffix, "application/octet-stream")]
    index = out["/index.html"][0].decode("utf-8")
    for a, b in (('<html lang="vi">', '<html lang="vi" data-noi="may-chu">'), ("</head>", '<link rel="stylesheet" href="tai-khoan-moc.css">\n</head>'), ("</body>", '<script type="module" src="tai-khoan-moc.js"></script>\n</body>')):
        if index.count(a) != 1:
            raise RuntimeError(f"index.html không còn đúng một chỗ {a}, bản web không biết gắn phần tài khoản vào đâu.")
        index = index.replace(a, b)
    out["/index.html"][0] = index.encode("utf-8")
    logo = re.search(rb'innerText="(a#tv-attr-logo\{[^"]*)"', out["/vendor/lightweight-charts.js"][0])      # thư viện biểu đồ tự chèn một đoạn kiểu cố định cho dòng ghi nguồn
    extra = " 'sha256-" + base64.b64encode(hashlib.sha256(logo[1]).digest()).decode() + "'" if logo else ""
    files = {name: SimpleNamespace(body=body, kind=kind, mark=hashlib.sha256(body).hexdigest()[:20]) for name, (body, kind) in out.items()}
    return files, {**HEADS, "Content-Security-Policy": CSP.format(extra=extra), **({} if plain else {"Strict-Transport-Security": "max-age=31536000"})}


class Site:
    """Tài khoản, sổ, giới hạn và các kết nối đang mở. Một bản cho cả máy chủ."""

    def __init__(self, conf, accounts, house, keep):
        self.conf, self.accounts, self.house, self.keep = conf, accounts, house, keep
        self.files, self.heads = pages(conf.plain)
        self.cookie = "phien" if conf.plain else "__Host-phien"
        self.pace, self.turns, self.sure = Limits(), Turns(), {}
        self.streams, self.lock, self.born, self.jobs = {}, threading.Lock(), time.time(), None
        accounts.gone = self.gone

    def gone(self, pid, mark=None):
        """Một phiên, hoặc mọi phiên của một người, vừa hết hiệu lực: cắt ngay các trang đang nhận giá và các câu AI đang viết."""
        self.cut(lambda s: s.pid == pid and mark in (None, s.mark))
        if mark:
            with self.lock:
                self.sure.pop(mark, None)
        elif not self.accounts.active(pid):
            if pid in self.accounts.erasing():      # ghi dấu xong mới trả lời, còn dọn file thì làm phía sau
                self.house.forget(pid)
            threading.Thread(target=self.shut, args=(pid,), daemon=True).start()

    def shut(self, pid):
        """Đóng sổ của người vừa bị khóa, xóa sổ của người vừa xóa tài khoản. Chưa xóa được thì jobs.py làm lại."""
        try:
            self.house.destroy(pid) if pid in self.accounts.erasing() else self.house.drop(pid)
        except Exception as e:
            quiet.note(type(e), e.__traceback__)

    def warn(self, pid):
        """Báo ngay cho chủ tài khoản khi có mã đặt lại mật khẩu, để họ kịp hủy nếu không phải mình xin."""
        try:
            with self.house.use(pid) as p:
                p.bus.say("Quản trị viên vừa tạo mã đặt lại mật khẩu cho tài khoản của bạn. Nếu không phải bạn xin thì mở trang Tài khoản và hủy mã đó ngay.", level=2, title="Tài khoản")
        except Gone:      # tài khoản chưa duyệt, chưa có sổ
            pass

    def cut(self, match):
        with self.lock:
            rows = [s for s in self.streams.values() if match(s)]
        for s in rows:
            s.cut()
        return len(rows)

    def leave(self):
        """Trang nào vừa đóng thì thả chỗ ngay. Nếu đợi tới lúc ghi không được mới biết thì ngoài giờ giao dịch mất tới 16 giây, xem lướt qua vài mã là hết chỗ."""
        self.cut(lambda s: closed(s.line))

    def trust(self, mark):
        """Phiên này vừa nhập lại đúng mật khẩu."""
        now = time.monotonic()
        with self.lock:
            self.sure = {k: v for k, v in self.sure.items() if v > now} | {mark: now + AGAIN}

    def confirmed(self, mark):
        return self.sure.get(mark, 0) > time.monotonic()

    def healthy(self):
        """Câu trả lời cho phần canh máy chủ: đọc được file tài khoản và vòng canh giá còn chạy."""
        self.accounts.one("SELECT 1 FROM person LIMIT 1")
        beat = max(self.house.hub.patrol.beat, self.born)
        return time.time() - beat < 900


class Server(app.Server):
    request_queue_size = 128

    def __init__(self, address, site, most=800):
        self.site, self.most, self.seats = site, most, threading.BoundedSemaphore(most)
        if ":" in address[0]:
            self.address_family = socket.AF_INET6
        super().__init__(address, Gate)

    def server_bind(self):
        """Như HTTPServer nhưng không tra tên máy, vì máy chủ thuê không có DNS nội bộ thì phải chờ nhiều giây."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def busy(self):
        """Số kết nối đang mở."""
        return self.most - self.seats._value

    def process_request(self, request, client_address):
        if not self.seats.acquire(blocking=False):      # quá đông: thà cắt kết nối mới còn hơn để cả máy chủ đứng
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.seats.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.seats.release()

    def handle_error(self, request, client_address):
        kind, _, tb = sys.exc_info()
        if not issubclass(kind, (ConnectionError, TimeoutError)):
            quiet.note(kind, tb)


# ---------- từng yêu cầu ----------

class Gate(app.Handler):
    timeout = 75                    # lâu hơn nhịp giữ kết nối của Caddy
    me = person = given = None
    unread, sent, later, wait, begun = 0, (), set(), None, False

    def version_string(self):
        return "T-Trading"

    def parse_request(self):
        self.me = self.person = self.given = self.wait = None
        self.unread, self.sent, self.begun = 0, set(), False
        return super().parse_request()

    def handle_expect_100(self):
        self.send_error(HTTPStatus.EXPECTATION_FAILED)
        return False

    def send_error(self, code, message=None, explain=None):
        """Yêu cầu hỏng tới mức Python từ chối ngay: trả lời ngắn, không kèm chi tiết."""
        self.close_connection = True
        self.sent, self.request_version = set(), "HTTP/1.1"
        self.reply(int(code), {"error": "Yêu cầu không hợp lệ."}, extra={"Connection": "close"})

    def send_header(self, name, value):
        if name.lower() in self.later:      # app.py có giá trị sẵn cho dòng này, reply() sắp gửi giá trị khác
            return self.later.discard(name.lower())
        if name == "Content-Security-Policy":
            value = self.server.site.heads[name]
        self.sent = {*self.sent, name.lower()}
        super().send_header(name, value)

    def end_headers(self):
        for k, v in self.server.site.heads.items():
            if k.lower() not in self.sent:
                self.send_header(k, v)
        self.begun = True
        super().end_headers()

    def reply(self, code, body, kind="application/json; charset=utf-8", extra=None):
        if self.unread:      # từ chối khi chưa đọc thân: đọc bỏ nếu ngắn, dài thì đóng kết nối
            if self.unread <= 65_536:
                try:
                    self._read(self.unread, 5)
                except (No, OSError):
                    self.close_connection = True
            else:
                self.close_connection = True
        extra = {**(extra or {}), **({"Connection": "close"} if self.close_connection else {}), **({"Retry-After": str(math.ceil(self.wait))} if self.wait else {})}
        self.later = {"cache-control"} & {k.lower() for k in extra}
        super().reply(code, body, kind, extra)

    # ----- từng bước -----

    def handle_request(self):
        try:
            self._enter()
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            code, text = self._told(e)
            if self.begun:      # trả lời được nửa chừng rồi mới hỏng: chỉ còn cách đóng kết nối
                self.close_connection = True
                return
            try:
                self.reply(code, {"error": text, "kind": getattr(e, "kind", None)})
            except (OSError, ValueError):
                self.close_connection = True

    def _told(self, e):
        if isinstance(e, (No, acc.Refused)):
            return e.code, str(e)
        if isinstance(e, Gone):
            return 401, "Tài khoản này không còn dùng được. Đăng nhập lại để xem lý do."
        if isinstance(e, sqlite3.OperationalError) and getattr(e, "sqlite_errorcode", 0) == sqlite3.SQLITE_FULL:
            return 507, "Sổ của bạn đã đầy nên chưa ghi thêm được. Xóa bớt ván chơi, cuộc trò chuyện cũ, hoặc báo quản trị viên."
        if isinstance(e, sqlite3.DatabaseError) and self.me and self.me["id"] in self.server.site.house.bad:
            return 503, "Sổ của bạn đang bị hỏng nên chưa mở được. Máy chủ vẫn giữ các bản sao lưu, hãy báo quản trị viên khôi phục."
        code, text = app.spoken(e)
        return code, text if code != 500 else "Máy chủ gặp lỗi khi làm việc này. Thử lại, nếu vẫn bị thì báo quản trị viên."

    def _enter(self):
        site, h = self.server.site, self.headers
        self.unread = self._length()
        if len(self.path) > 8192 or not self.path.startswith("/") or self.path.startswith("//"):
            raise No(400, "Địa chỉ không hợp lệ.")
        url = urlsplit(self.path)
        path = unquote(url.path)
        peer = ipaddress.ip_address(self.client_address[0])
        peer = getattr(peer, "ipv4_mapped", None) or peer
        front = any(peer in net for net in site.conf.proxies)
        if path == "/healthz" and self.command == "GET" and (front or peer.is_loopback):
            return self.reply(200, {"ok": True}) if site.healthy() else self.reply(503, {"ok": False})
        host = self._host()
        if not site.conf.plain and not (front and h.get_all("X-Forwarded-Proto") == ["https"]):
            raise No(403, "Trang này chỉ mở được qua HTTPS.")
        self.ip = self._client(peer) if front else str(peer)
        api = path.startswith("/api/")
        self._same_page(host, api)
        self.token = self._cookie()
        self.me = site.accounts.who(self.token) if self.token else None
        if not api:
            if self.command != "GET":
                raise No(404, "Không có trang này.")
            return self._page(path)
        try:
            q = {k: v[-1] for k, v in parse_qs(url.query, max_num_fields=30).items()}
        except ValueError:
            raise No(400, WRONG)
        if any(len(v) > 4000 or "\0" in v for v in q.values()):
            raise No(400, WRONG)
        self._api(path[5:], q)

    def _length(self):
        """Độ dài thân yêu cầu. Ghi mập mờ thì đóng kết nối, để không ai giấu được một yêu cầu khác ở phía sau."""
        h = self.headers
        got = h.get_all("Content-Length") or []
        if h.get("Transfer-Encoding") is not None or len(got) > 1 or got and not re.fullmatch(r"[0-9]{1,12}", got[0].strip()) or got and self.command == "GET" and int(got[0]):
            self.close_connection = True
            raise No(400, "Yêu cầu không hợp lệ.")
        return int(got[0]) if got else 0

    def _host(self):
        got, conf = self.headers.get_all("Host") or [], self.server.site.conf
        host = got[0].strip().lower() if len(got) == 1 else ""
        bare = re.sub(r":\d{1,5}$", "", host)
        if host in conf.hosts or bare in conf.hosts and (conf.plain or host.endswith(":443")):
            return host if conf.plain else re.sub(r":443$", "", host)
        raise No(421, "Máy chủ này không phục vụ tên miền đó.")

    def _client(self, peer):
        """Địa chỉ thật của khách: cái gần nhất trong X-Forwarded-For mà không phải máy đứng trước. Những cái khách tự ghi thêm nằm xa hơn nên không được tin."""
        for text in reversed(",".join(self.headers.get_all("X-Forwarded-For") or []).split(",")):
            try:
                ip = ipaddress.ip_address(text.strip())
            except ValueError:
                break
            if not any(ip in net for net in self.server.site.conf.proxies):
                return str(ip)
        return str(peer)

    def _same_page(self, host, api):
        """Chỉ nhận lời gọi từ chính trang này. Mở trang từ một liên kết ở nơi khác thì được, gọi dữ liệu thì không."""
        h, site = self.headers, self.headers.get("Sec-Fetch-Site")
        origin = h.get("Origin")
        mine = f"{'http' if self.server.site.conf.plain else 'https'}://{host}"
        post = self.command == "POST"
        if origin is not None and origin.lower() != mine or api and site not in (None, "same-origin", *(() if post else ("none",))) or post and h.get("X-App") != "so-giao-dich":
            raise No(403, "Yêu cầu không đến từ trang này.")

    def _cookie(self):
        """Mã phiên. Có hai cookie cùng tên là có kẻ chèn thêm, coi như chưa đăng nhập."""
        name = self.server.site.cookie
        got = [v.strip() for line in self.headers.get_all("Cookie") or [] for x in line.split(";") for k, _, v in [x.strip().partition("=")] if k == name]
        return got[0] if len(got) == 1 and re.fullmatch(r"[A-Za-z0-9_-]{20,100}", got[0]) else None

    def _bake(self, token):
        """Cookie giữ mã phiên. token rỗng là xóa."""
        plain = self.server.site.conf.plain
        return {"Set-Cookie": f"{self.server.site.cookie}={token or ''}; Path=/; Max-Age={int(acc.LONG) if token else 0}; HttpOnly; SameSite=Strict" + ("" if plain else "; Secure")}

    def _page(self, path):
        site, on = self.server.site, bool(self.me and self.me["state"] == "on")
        path = "/index.html" if path == "/" else path
        who = path in ("/index.html", "/mini.html")      # trang có số liệu của người dùng: chưa vào thì thấy trang đăng nhập
        name = "/tai-khoan.html" if path == "/tai-khoan" or who and not on else path
        f = site.files.get(name)
        if not f:
            raise No(404, "Không có trang này.")
        extra = {"Cache-Control": "no-cache", "ETag": f'"{f.mark}"', **({"Vary": "Cookie"} if who else {})}
        if f.mark in (self.headers.get("If-None-Match") or ""):      # máy đứng trước có nén thì thêm đuôi vào dấu này
            self.send_response(304)
            for k, v in extra.items():
                self.send_header(k, v)
            return self.end_headers()
        self.reply(200, f.body, f.kind, extra)

    def _read(self, size, seconds):
        """Đọc đúng size byte, quá giờ thì thôi, để người gửi nhỏ giọt không giữ được chỗ của người khác."""
        end, parts = time.monotonic() + seconds, []
        try:
            while size:
                left = end - time.monotonic()
                if left <= 0:
                    raise TimeoutError
                self.connection.settimeout(left)
                part = self.rfile.read1(min(size, 65_536))
                if not part:
                    raise ConnectionAbortedError
                parts.append(part)
                size -= len(part)
                self.unread -= len(part)
            return b"".join(parts)
        except TimeoutError:
            self.close_connection, self.unread = True, 0
            raise No(408, "Gửi dữ liệu lên chậm quá. Thử lại khi mạng ổn hơn.")
        finally:
            self.connection.settimeout(self.timeout)

    def _slow(self, key, many, span):
        wait = self.server.site.pace.take(key, many, span)
        if wait:
            self.wait = wait
            raise No(429, f"Bạn thao tác nhanh quá. Chờ {math.ceil(wait)} giây rồi thử lại.")

    # ----- dữ liệu -----

    def _api(self, name, q):
        site, way, me = self.server.site, (self.command, name), self.me
        if way == ("GET", "ping"):
            return super().api("ping", q, b"")
        if way in OFF:
            raise No(404, "Phần này chỉ có trên phần mềm cài ở máy cá nhân.", "off")
        if way not in MINE | ADMIN | OPEN | SELF | KEEPERS and not (self.command == "POST" and name in LONG):
            raise No(404, "Không có chức năng này.")
        if way in OPEN:
            self._slow(("open", me["id"] if me else nearby(self.ip)), 120, 60)
            return self.reply(200, self._me()) if name == "me" else self._open(name, self._fields())
        if not me:
            raise No(401, "Bạn chưa đăng nhập hoặc phiên đã hết hạn.", "signin")
        if me["state"] != "on" and way not in WAITING:
            raise No(403, "Tài khoản của bạn đang chờ quản trị viên duyệt.", "wait")
        if way in ADMIN | KEEPERS and me["role"] != "admin":
            raise No(403, "Chỉ quản trị viên mới làm được việc này.", "admin")
        pid = me["id"]
        self._slow(("all", pid), 300, 10)
        if self.command == "POST" and name not in LONG:
            self._slow(("write", pid), 90, 60)
        elif self.command == "POST":
            self._slow(("talk", pid), *TALKING)
        if name in RATES:
            self._slow((name, pid), *RATES[name])
        if way in SURE and not site.confirmed(me["mark"]):
            raise No(403, "Nhập lại mật khẩu để làm tiếp.", "confirm")
        if way in SELF:
            return self._self(name, q)
        if way in KEEPERS:
            return self._admin(name)
        if way == ("GET", "live"):
            slot = site.turns.take(("live", pid), PAGES)
        elif way in ASKS or self.command == "POST" and name in LONG:
            slot = site.turns.take(("talk", pid), TALKS, say="Bạn đang có hai việc AI chạy dở. Chờ xong một việc rồi làm tiếp.")
        else:
            slot = site.turns.take(("task", pid), TASKS, 30)
        with slot, net.within(ASKS.get(way, WHOLE)), site.house.use(pid) as self.person:
            if self.command == "GET":
                return self._ledger(name, self._query(name, q), b"")
            if name in ("import", "restore"):      # hai việc này cần nhiều bộ nhớ nên cả máy chủ làm từng cái một
                with site.turns.take(("big",), 1, 60, "Máy chủ đang bận đọc file của người khác. Thử lại sau ít phút."):
                    return self._ledger(name, self._query(name, q), self._body(name))
            self._ledger(name, self._query(name, q), self._body(name))

    def _body(self, name=None):
        """Thân yêu cầu của một đường, không tên là các đường tài khoản."""
        if self.unread > (SIZES.get(name, 32_768) if name else 4096):
            raise No(413, "Dữ liệu gửi lên quá lớn.")
        return self._read(self.unread, PATIENCE.get(name, 30))

    def _fields(self):
        return self.body("", self._body())

    def body(self, name, raw):
        """Thân yêu cầu đã xét từng ô. app.py hỏi lại thì đưa đúng cái đã xét."""
        if self.given is None:
            self.given = parse(raw)
            if self.given is None:
                raise No(400, WRONG)
        return self.given

    def who(self):
        return self.person

    def _query(self, name, q):
        """Chỉ giữ những tham số đã biết, ở đúng dạng của chúng."""
        m, out = q.get("market"), {}
        if m not in MARKETS:
            raise No(400, "Thiếu thị trường.")
        for k, v in q.items():
            if k == "symbol":
                v = clean(m, v)
            elif k in ("round", "n", "size"):
                if not re.fullmatch(r"[0-9]{1,9}", v):
                    continue
                v = str(min(200, max(1, int(v)))) if k == "size" else v
            elif k == "find":
                v = re.sub(r"[%_]", " ", v)[:40]
            elif k in ("monthly", "rate", "start"):
                if not re.fullmatch(r"[0-9]{0,15}(\.[0-9]{0,8})?", v):
                    raise No(400, "Có ô số chưa đúng.")
            elif k == "s":
                v = ",".join(self.person.hub.market.known(m, [clean(m, s) for s in v.split(",")[:300]]))
            elif k == "focus":
                v = next(iter(self.person.hub.market.known(m, [clean(m, v)])), "")
            else:
                v = v[-300:] if k == "name" else v[:200]      # tên file dài thì giữ phần đuôi
            out[k] = v
        return out

    def _ledger(self, name, q, raw):
        """Việc trên sổ của chính người hỏi: bản web làm khác máy cá nhân ở vài đường, còn lại giao cho app.py."""
        p, m, site = self.person, q["market"], self.server.site
        if name == "about":
            return self.reply(200, {"version": app.VERSION})
        if name == "ai/detect":
            return self.reply(200, {"ok": False, "error": "Bản web không dùng Ollama.", "kind": "off"})
        if name in ("news", "pressure", "peers", "ml/one") and not p.hub.market.known(m, [q.get("symbol")]):      # mã không có thật thì đừng đem đi hỏi các nguồn
            return self.reply(200, []) if name == "news" else self.reply(404, {"error": "Không tìm thấy mã này."})
        if name == "restore":
            return self.reply(200, {"count": site.keep.restore(p, raw)})
        if name == "import":
            self._room("tx", m)
            if not q.get("name"):
                try:
                    raw.decode("utf-8")
                except UnicodeDecodeError:
                    raise No(400, WRONG)
        elif self.command == "POST":
            b = self.body(name, raw)
            if name == "tx" and not b.get("id") or name == "alert" or name == "watch" and b.get("on"):
                self._room(name, m)
            if name == "play/save":      # nhật ký chơi chỉ giữ những ván gần nhất
                p.db.run("DELETE FROM round WHERE id NOT IN (SELECT id FROM round ORDER BY id DESC LIMIT ?)", ROOM["round"] - 1)
            if ("POST", name) in ADMIN:      # ghi trước khi làm, để việc nào cũng có dấu
                site.accounts.told(name, self.me["id"], note=None if name != "arena/on" else "bật" if b.get("on") else "tắt")
        if name == "lab/test":
            with site.turns.take(("lab",), 1, 60, "Đang có người khác chạy thử chiến lược. Thử lại sau ít giây."):
                return self.api(name, q, raw)
        self.api(name, q, raw)

    def _room(self, table, m):
        """Còn chỗ cho một dòng nữa không. Lệnh thì đếm cả sổ, theo dõi và cảnh báo thì đếm riêng từng thị trường."""
        n = self.person.db.all(f"SELECT COUNT(*) AS n FROM {table} WHERE market=? OR ?='tx'", m, table)[0]["n"]
        if n >= ROOM[table]:
            raise Bad({"watch": "Danh sách theo dõi đã đủ 300 mã. Bỏ bớt mã rồi thêm.", "alert": "Sổ đã có 300 cảnh báo giá. Xóa bớt rồi đặt thêm.", "tx": "Sổ đã đủ 20.000 lệnh nên chưa ghi thêm được. Hãy báo quản trị viên."}[table])

    @contextmanager
    def hold(self, cut):
        """Nhớ kết nối đẩy dài này, để cắt ngay khi người đó đăng xuất, bị khóa hoặc xóa tài khoản."""
        site, s = self.server.site, SimpleNamespace(pid=self.me["id"], mark=self.me["mark"], cut=cut, at=time.monotonic(), line=self.connection)
        with site.lock:
            site.streams[id(s)] = s
        try:
            if not site.accounts.who(self.token):      # phiên vừa hết hiệu lực đúng lúc đang mở
                cut()
            yield
        finally:
            with site.lock:
                site.streams.pop(id(s), None)

    # ----- tài khoản -----

    def _me(self):
        a, me = self.server.site.accounts, self.me
        if not me:      # ended: trình duyệt còn giữ một phiên đã hết, để trang đăng nhập nói rõ vì sao phải vào lại
            return {"in": False, **({"ended": True} if self.token else {})}
        boss = me["state"] == "on" and me["role"] == "admin"
        return {"in": True, **a.mine(me), **({"waiting": a.waiting()} if boss else {})}

    def _open(self, name, b):
        """Đăng ký, đăng nhập, đặt lại mật khẩu: các việc làm được khi chưa vào."""
        a, agent = self.server.site.accounts, self.headers.get("User-Agent") or ""
        if name == "me/join":
            a.join(b.get("email"), b.get("name"), b.get("password"), self.ip)
            return self.reply(200, {})
        if name == "me/reset":
            a.reset(b.get("email"), b.get("code"), b.get("password"), self.ip)
            return self.reply(200, {})
        was = self.me
        p, token = a.enter(b.get("email"), b.get("password"), self.ip, agent, self.token)
        if was:
            self.server.site.gone(was["id"], was["mark"])
        self.reply(200, {"state": p["state"]}, extra=self._bake(token))

    def _self(self, name, q):
        site, me = self.server.site, self.me
        a = site.accounts
        if name == "me/backups":
            return self.reply(200, {"rows": site.keep.mine(me["id"])})
        if name == "me/backup":
            day = str(q.get("id") or "")
            return self.reply(200, site.keep.read(me["id"], day), "application/gzip", {"Content-Disposition": f'attachment; filename="so-giao-dich-{day}.db.gz"'})
        b = self._fields()
        if name == "me/leave":
            a.leave(me)
            return self.reply(200, {}, extra=self._bake(None))
        if name == "me/leave-all":
            a.leave_all(me)
            return self.reply(200, {}, extra=self._bake(None))
        if name == "me/password":
            return self.reply(200, {}, extra=self._bake(a.password(me, b.get("old"), b.get("new"), self.headers.get("User-Agent") or "")))
        if name == "me/confirm":
            a.confirm(me, b.get("password"))
            site.trust(me["mark"])
        elif name == "me/reset/cancel":
            a.drop_code(me)
        elif name == "me/delete":
            a.delete(me, b.get("password"))
            return self.reply(200, {}, extra=self._bake(None))
        elif name == "me/restore":
            with site.turns.take(("big",), 1, 60, "Máy chủ đang bận đọc file của người khác. Thử lại sau ít phút."), site.house.use(me["id"]) as p:
                return self.reply(200, {"count": site.keep.restore(p, site.keep.read(me["id"], b.get("id")))})
        self.reply(200, {})

    def _admin(self, name):
        """Việc của quản trị viên. Không đường nào ở đây đọc sổ của ai."""
        site, me = self.server.site, self.me["id"]
        a, hub = site.accounts, site.house.hub
        if name == "admin/people":
            return self.reply(200, {"rows": a.people(), "me": me})
        if name == "admin/log":
            return self.reply(200, {"rows": a.log()})
        if name == "admin/health":
            return self.reply(200, health.report(site, self.server))
        b = self._fields()
        pid = b.get("id")
        if name == "admin/switch":
            on = bool(b.get("on"))
            if b.get("what") == "arena":
                hub.arena.keep(on=on)
            elif b.get("what") == "forum":
                hub.db.put("forum.conf", {"on": on})
            else:
                raise No(400, WRONG)
            a.told(b["what"] + "/on", me, note="bật" if on else "tắt")
            return self.reply(200, {})
        if name == "admin/code":
            out = a.code(me, pid)
            site.warn(pid)
            return self.reply(200, out)
        if name == "admin/role":
            a.role(me, pid, b.get("role"))
        else:
            {"admin/approve": a.approve, "admin/reject": a.reject, "admin/lock": a.bar, "admin/unlock": a.unbar}[name](me, pid)
        self.reply(200, {})
