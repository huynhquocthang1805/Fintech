"""Tài khoản của bản web: đăng ký, đăng nhập, phiên, mã đặt lại mật khẩu và nhật ký quản trị.

Mật khẩu băm bằng scrypt. Mã phiên và mã đặt lại chỉ cất dấu SHA-256, nên có đọc được file này cũng không đăng nhập thay ai được.
Email lạ và mật khẩu sai trả lời giống hệt nhau và tốn thời gian như nhau.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from contextlib import contextmanager
from datetime import datetime

from core.db import stamp
from core.market import VN_TZ

from .limits import Limits, nearby, region
from .post import ByHand

SCHEMA = """
CREATE TABLE IF NOT EXISTS person(
  id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, name TEXT NOT NULL, pass TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('wait','on','off')), role TEXT NOT NULL CHECK(role IN ('user','admin')), made TEXT NOT NULL, seen TEXT, changed TEXT);
CREATE TABLE IF NOT EXISTS session(mark TEXT PRIMARY KEY, person TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE, made REAL NOT NULL, seen REAL NOT NULL, agent TEXT);
CREATE INDEX IF NOT EXISTS session_person ON session(person);
CREATE TABLE IF NOT EXISTS code(mark TEXT PRIMARY KEY, person TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE, made REAL NOT NULL, till REAL NOT NULL);
CREATE TABLE IF NOT EXISTS known(person TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE, net TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(person, net));
CREATE TABLE IF NOT EXISTS erase(person TEXT PRIMARY KEY, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at TEXT NOT NULL, by TEXT, act TEXT NOT NULL, who TEXT, note TEXT);
"""
COST = (15, 8, 3)                       # scrypt: 2^15 vòng, 8, 3. Mỗi lần băm cần 32 MB bộ nhớ
LEAST = 10                              # số ký tự ít nhất của mật khẩu
IDLE, LONG = 14 * 86400, 30 * 86400     # phiên bỏ không 14 ngày hoặc mở quá 30 ngày thì hết hạn
CODE = 24 * 3600                        # mã đặt lại dùng được trong một ngày
WAITING = 500                           # nhiều đơn chờ hơn mức này thì tạm ngừng nhận đăng ký
LETTERS = "ABCDEFGHJKMNPQRSTVWXYZ23456789"      # bỏ các chữ dễ đọc nhầm: I, L, O, U, 0, 1
MAIL = re.compile(r"[a-z0-9._%+-]{1,64}@(?=.{4,190}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}")
WORDS = set("""password passwords passwort matkhau matkhaumoi anhyeuem emyeuanh yeuem yeuanh yeuemnhieu yeuanhnhieu iloveyou iloveu vietnam vietnamvodich hanoi saigon hochiminh
 qwerty qwertyuiop asdfgh asdfghjkl zxcvbnm abc abcd abcdef admin administrator quantri welcome letmein trading ttrading sogiaodich giaodich chungkhoan cophieu bitcoin crypto
 superman batman dragon monkey football baseball sunshine princess master shadow michael jordan khongbiet khongnho concac deptrai xinhgai congchua hoangtu facebook google gmail zalo changeme default secret""".split())
LOOKS = str.maketrans("013457@$!", "oieastasi")      # số và dấu hay được gõ thay chữ
ROWS = ("0123456789" * 3, "abcdefghijklmnopqrstuvwxyz", "qwertyuiopasdfghjklzxcvbnm", "1q2w3e4r5t6y7u8i9o0p", "1qaz2wsx3edc4rfv5tgb6yhn7ujm", "qazwsxedcrfvtgbyhnujm")


class Refused(Exception):
    """Từ chối, hiện nguyên văn cho người dùng. code: mã HTTP."""

    def __init__(self, text, code=400):
        super().__init__(text)
        self.code = code


class Busy(Refused):
    """Máy chủ quá tải nên chưa thử mật khẩu nào. Không tính là một lần nhập sai."""


def fold(text):
    """Chữ thường không dấu."""
    t = unicodedata.normalize("NFD", text.replace("Đ", "D").replace("đ", "d"))
    return "".join(c for c in t if not unicodedata.combining(c)).casefold()


def mail(text):
    """Email viết thường, hoặc None nếu không giống một địa chỉ email."""
    t = str(text or "").strip().lower()
    return t if len(t) <= 254 and MAIL.fullmatch(t) and ".." not in t else None


def called(text):
    """Tên hiển thị: bỏ ký tự điều khiển và khoảng trắng thừa, không quá 60 ký tự."""
    t = " ".join("".join(" " if c.isspace() else c for c in unicodedata.normalize("NFC", str(text or "")) if c.isspace() or unicodedata.category(c)[0] != "C").split())
    if not 1 <= len(t) <= 60 or not any(c.isalpha() for c in t):
        raise Refused("Nhập tên của bạn, dài nhất 60 ký tự.")
    return t


def weak(password, email="", name=""):
    """Vì sao mật khẩu này không dùng được, None nếu ổn."""
    if len(password) < LEAST:
        return f"Mật khẩu cần ít nhất {LEAST} ký tự. Dễ nhớ nhất là một câu ngắn vài từ."
    if len(password) > 200:
        return "Mật khẩu dài quá 200 ký tự."
    p = fold(password)
    bare = re.sub(r"[\W_]+", "", p)
    core = re.sub(r"^[\W\d_]+|[\W\d_]+$", "", p).translate(LOOKS)      # M@tkhau2027! vẫn là matkhau
    core = re.sub(r"^(.+?)\1+$", r"\1", re.sub(r"[\W\d_]+", "", core))
    if len(set(p)) < 5 or not core or core in WORDS or any(bare in x or bare in x[::-1] for x in ROWS):
        return "Mật khẩu này quá dễ đoán. Dùng một câu ngắn vài từ không liên quan tới nhau."
    for own in {fold(email).split("@")[0], re.sub(r"\W", "", fold(name))}:
        if len(own) >= 4 and own in bare and len(bare) - len(own) < 6:
            return "Đừng lấy tên hoặc email làm mật khẩu."
    return None


def device(agent):
    """Tên máy đủ để người dùng nhận ra, không cất cả chuỗi trình duyệt gửi lên."""
    a = agent or ""
    kind = next((v for k, v in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"), ("Mac OS", "Mac"), ("CrOS", "Chromebook"), ("Linux", "Linux")) if k in a), "Máy khác")
    app = next((v for k, v in (("Electron", "ứng dụng"), ("Edg", "Edge"), ("OPR", "Opera"), ("coc_coc", "Cốc Cốc"), ("Firefox", "Firefox"), ("FxiOS", "Firefox"), ("CriOS", "Chrome"), ("Chrome", "Chrome"), ("Safari", "Safari")) if k in a), "")
    return f"{kind}, {app}" if app else kind


def mark(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Accounts:
    def __init__(self, path, safe, clock=time.time, cost=COST, post=None):
        self.safe, self.clock, self.cost, self.post, self.pace = safe, clock, cost, post or ByHand(), Limits(clock)
        self.lock, self.heavy = threading.RLock(), threading.BoundedSemaphore(2)      # băm mật khẩu tốn bộ nhớ nên mỗi lúc chỉ làm hai lần
        self.con = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None, timeout=15)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript(SCHEMA)
        self.wrong = []                 # lúc nào có người nhập sai, để trang quản trị đếm
        self.gone = lambda pid, mark=None: None      # gọi khi một phiên, hoặc mọi phiên của một người, vừa hết hiệu lực. Xem gate.py
        self.blank = self.hash(secrets.token_urlsafe(16))      # băm thử với email lạ để tốn thời gian như thật

    # ----- cơ sở dữ liệu -----

    def all(self, sql, *args):
        with self.lock:
            return [dict(r) for r in self.con.execute(sql, args).fetchall()]

    def one(self, sql, *args):
        return next(iter(self.all(sql, *args)), None)

    @contextmanager
    def write(self):
        with self.lock:
            self.con.execute("BEGIN IMMEDIATE")
            try:
                yield self.con
                self.con.execute("COMMIT")
            except BaseException:
                self.con.execute("ROLLBACK")
                raise

    def note(self, act, who=None, by=None, note=None):
        """Một dòng nhật ký quản trị. Chỉ ghi mã tài khoản, tên thì lúc xem mới tra."""
        self.con.execute("INSERT INTO audit(at,by,act,who,note) VALUES(?,?,?,?,?)", (stamp(), by, act, who, note))
        self.con.execute("DELETE FROM audit WHERE id <= (SELECT MAX(id) FROM audit) - 20000")

    def get(self, pid):
        return self.one("SELECT * FROM person WHERE id=?", pid)

    def active(self, pid):
        return bool(self.one("SELECT 1 FROM person WHERE id=? AND state='on'", pid))

    def actives(self):
        """Mã của mọi tài khoản đang được dùng."""
        return [r["id"] for r in self.all("SELECT id FROM person WHERE state='on' ORDER BY made")]

    # ----- mật khẩu -----

    @staticmethod
    def _plain(password):
        """Cùng một mật khẩu gõ bằng bộ gõ khác nhau có thể ra chuỗi khác nhau, nên đưa về một dạng."""
        return unicodedata.normalize("NFKC", str(password or ""))

    def _scrypt(self, password, salt, n, r, p):
        if not self.heavy.acquire(timeout=10):
            raise Busy("Máy chủ đang bận. Thử lại sau ít giây.", 503)
        try:
            return hashlib.scrypt(self._plain(password)[:1000].encode("utf-8", "replace"), salt=salt, n=1 << n, r=r, p=p, maxmem=256 * r << n, dklen=32)
        except (ValueError, MemoryError) as e:      # OpenSSL báo hết bộ nhớ bằng ValueError
            raise Busy("Máy chủ đang thiếu bộ nhớ. Thử lại sau ít phút.", 503) from e
        finally:
            self.heavy.release()

    def hash(self, password):
        salt, (n, r, p) = secrets.token_bytes(16), self.cost
        return "$".join(("scrypt", str(n), str(r), str(p), base64.b64encode(salt).decode(), base64.b64encode(self._scrypt(password, salt, n, r, p)).decode()))

    def verify(self, stored, password):
        _, n, r, p, salt, want = stored.split("$")
        return hmac.compare_digest(self._scrypt(password, base64.b64decode(salt), int(n), int(r), int(p)), base64.b64decode(want))

    def _right(self, stored, password, back):
        """Mật khẩu có đúng không. Máy chủ bận thì trả lại lượt thử."""
        try:
            return self.verify(stored, password)
        except Busy:
            back()
            raise

    def _take(self, *limits):
        """Giữ một lượt ở mọi bộ đếm. Bộ nào hết lượt thì từ chối luôn, trước khi băm mật khẩu."""
        for i, (key, many, span) in enumerate(limits):
            wait = self.pace.take(key, many, span)
            if wait:
                for k, *_ in limits[:i]:
                    self.pace.give(k)
                raise Refused(f"Bạn đã thử quá nhiều lần. Chờ {max(1, round(wait / 60 + 0.49))} phút rồi thử lại.", 429)
        return lambda: [self.pace.give(k) for k, *_ in limits]

    # ----- đăng ký, đăng nhập -----

    def join(self, email, name, password, ip=""):
        """Gửi đơn đăng ký. Email đã có tài khoản thì trả lời y hệt, để không ai dò được ai đang dùng."""
        to, name, password = mail(email), called(name), self._plain(password)
        if not to:
            raise Refused("Email chưa đúng.")
        bad = weak(password, to, name)
        if bad:
            raise Refused(bad)
        self._take((("join", nearby(ip)), 5, 3600), (("join-all",), 200, 3600))
        if self.waiting() >= WAITING:
            raise Refused("Đang có quá nhiều đơn chờ duyệt. Hãy đăng ký lại sau.", 503)
        hashed = self.hash(password)
        with self.write():
            old = self.one("SELECT id FROM person WHERE email=?", to)
            if old:
                self.note("rejoin", old["id"])
            else:
                pid = secrets.token_hex(8)
                self.con.execute("INSERT INTO person(id,email,name,pass,state,role,made,changed) VALUES(?,?,?,?,'wait','user',?,?)", (pid, to, name, hashed, stamp(), stamp()))
                self.note("join", pid)

    def enter(self, email, password, ip="", agent="", old=None):
        """Đăng nhập. Trả về (tài khoản, mã phiên). Tài khoản chưa duyệt vẫn vào được nhưng chỉ thấy trang chờ. old: mã phiên trình duyệt đang giữ, được thay bằng mã mới."""
        to, net = mail(email) or "?" + str(email or "")[:80].lower(), self.safe.net(region(ip))
        p = self.one("SELECT * FROM person WHERE email=?", to)
        limits = [(("enter", nearby(ip)), 30, 900), (("enter", to, net), 5, 900)]
        if not (p and self.one("SELECT 1 FROM known WHERE person=? AND net=?", p["id"], net)):      # kẻ lạ thử từ nhiều nơi cũng không khóa được chủ tài khoản ở mạng quen
            limits.append((("enter", to), 30, 3600))
        back = self._take(*limits)
        if not self._right(p["pass"] if p else self.blank, password, back) or not p:
            self.wrong = [t for t in self.wrong[-5000:] if t > self.clock() - 86400] + [self.clock()]
            raise Refused("Email hoặc mật khẩu chưa đúng.", 401)
        back()
        if p["state"] == "off":
            raise Refused("Tài khoản này đang bị khóa. Hãy liên hệ quản trị viên.", 403)
        fresh = None if p["pass"].split("$")[1:4] == [str(x) for x in self.cost] else self.hash(password)
        with self.write():
            if fresh:
                self.con.execute("UPDATE person SET pass=? WHERE id=? AND pass=?", (fresh, p["id"], p["pass"]))
            self.con.execute("INSERT INTO known VALUES(?,?,?) ON CONFLICT(person,net) DO UPDATE SET at=excluded.at", (p["id"], net, self.clock()))
            self.con.execute("DELETE FROM known WHERE person=? AND net NOT IN (SELECT net FROM known WHERE person=? ORDER BY at DESC LIMIT 12)", (p["id"], p["id"]))
            if old:
                self.con.execute("DELETE FROM session WHERE mark=?", (mark(old),))
            return p, self._open(p["id"], agent)

    def _open(self, pid, agent):
        token, now = secrets.token_urlsafe(32), self.clock()
        done = self.con.execute("INSERT INTO session SELECT ?,id,?,?,? FROM person WHERE id=? AND state<>'off'", (mark(token), now, now, device(agent), pid)).rowcount
        if not done:      # vừa bị khóa hoặc bị xóa đúng lúc đang đăng nhập
            raise Refused("Email hoặc mật khẩu chưa đúng.", 401)
        self.con.execute("DELETE FROM session WHERE person=? AND mark NOT IN (SELECT mark FROM session WHERE person=? ORDER BY seen DESC LIMIT 30)", (pid, pid))
        self.con.execute("UPDATE person SET seen=? WHERE id=?", (stamp(), pid))
        return token

    def who(self, token):
        """Người đang giữ mã phiên này, kèm "mark" của phiên. Hết hạn, bị khóa hay không có thì None."""
        if not token or len(token) > 100:
            return None
        s = self.one("SELECT p.*, s.mark, s.made AS opened, s.seen AS last FROM session s JOIN person p ON p.id=s.person WHERE s.mark=?", mark(token))
        if not s or s["state"] == "off":
            return None
        now = self.clock()
        if now - s["last"] > IDLE or now - s["opened"] > LONG:
            with self.write():
                self.con.execute("DELETE FROM session WHERE mark=?", (s["mark"],))
            return None
        if now - s["last"] > 600:
            with self.write():
                self.con.execute("UPDATE session SET seen=? WHERE mark=?", (now, s["mark"]))
                self.con.execute("UPDATE person SET seen=? WHERE id=?", (stamp(), s["id"]))
        return s

    def leave(self, me):
        with self.write():
            self.con.execute("DELETE FROM session WHERE mark=?", (me["mark"],))
        self.gone(me["id"], me["mark"])

    def leave_all(self, me):
        with self.write():
            self.con.execute("DELETE FROM session WHERE person=?", (me["id"],))
            self.note("leave-all", me["id"], me["id"])
        self.gone(me["id"])

    # ----- tài khoản của tôi -----

    def confirm(self, me, password):
        """Hỏi lại mật khẩu trước việc quan trọng, phòng khi máy đang mở mà người ngồi trước không phải chủ."""
        back = self._take((("confirm", me["id"]), 5, 900))
        p = self.get(me["id"])
        if not p or not self._right(p["pass"], password, back):
            raise Refused("Mật khẩu hiện tại chưa đúng.")
        back()
        return p

    def password(self, me, old, new, agent=""):
        """Đổi mật khẩu: mọi máy khác bị đăng xuất, máy này nhận mã phiên mới."""
        p, new = self.confirm(me, old), self._plain(new)
        bad = weak(new, p["email"], p["name"]) or ("Mật khẩu mới phải khác mật khẩu đang dùng." if new == self._plain(old) else None)
        if bad:
            raise Refused(bad)
        hashed = self.hash(new)
        with self.write():
            if not self.con.execute("UPDATE person SET pass=?, changed=? WHERE id=? AND pass=?", (hashed, stamp(), p["id"], p["pass"])).rowcount:
                raise Refused("Mật khẩu vừa được đổi ở nơi khác. Đăng nhập lại rồi thử.")
            self.con.execute("DELETE FROM session WHERE person=?", (p["id"],))
            self.con.execute("DELETE FROM code WHERE person=?", (p["id"],))
            self.note("password", p["id"], p["id"])
            token = self._open(p["id"], agent)
        self.gone(p["id"])
        return token

    def mine(self, me):
        """Trang Tài khoản của tôi: thông tin, các máy đang đăng nhập, mã đặt lại đang chờ và chuyện đã xảy ra với tài khoản."""
        at = lambda t: stamp_of(t) if t else None
        return {**{k: me[k] for k in ("email", "name", "state", "role", "made", "changed")},
                "sessions": [{"agent": s["agent"], "made": at(s["made"]), "seen": at(s["seen"]), "here": s["mark"] == me["mark"]} for s in self.all("SELECT * FROM session WHERE person=? ORDER BY seen DESC", me["id"])],
                "code": next(({"made": at(c["made"]), "till": at(c["till"])} for c in self.all("SELECT * FROM code WHERE person=? AND till>?", me["id"], self.clock())), None),
                "log": [{**r, "self": r.pop("by") == me["id"]} for r in self.all("SELECT at, act, by, note FROM audit WHERE who=? ORDER BY id DESC LIMIT 30", me["id"])]}

    def delete(self, me, password):
        """Xóa hẳn tài khoản. Sổ và bản sao lưu do house.py xóa ngay sau đó, máy chủ có tắt giữa chừng thì lần mở sau xóa nốt."""
        p = self.confirm(me, password)
        with self.write():
            self.con.execute("DELETE FROM person WHERE id=?", (p["id"],))
            self._someone()
            self.con.execute("INSERT OR REPLACE INTO erase VALUES(?,?)", (p["id"], stamp()))
            self.note("delete", p["id"], p["id"])
        self.gone(p["id"])

    def erasing(self):
        """Tài khoản đã xóa mà sổ chưa xóa xong."""
        return [r["person"] for r in self.all("SELECT person FROM erase")]

    def erased(self, pid):
        with self.write():
            self.con.execute("DELETE FROM erase WHERE person=?", (pid,))

    # ----- mã đặt lại mật khẩu -----

    def reset(self, email, code, password, ip=""):
        """Đổi mật khẩu bằng mã dùng một lần. Email lạ, mã sai và mã hết hạn trả lời như nhau."""
        to, password = mail(email) or "?", self._plain(password)
        bad = weak(password, to)
        if bad:
            raise Refused(bad)
        self._take((("reset", nearby(ip)), 10, 900))      # mã dài 78 bit không dò được, nên không đếm theo email, kẻo ai cũng chặn được người khác đặt lại
        m = mark(re.sub(r"[^A-Z0-9]", "", str(code or "").upper())[:40])
        p, no = self.one("SELECT p.id FROM person p JOIN code c ON c.person=p.id WHERE p.email=? AND c.mark=? AND c.till>?", to, m, self.clock()), Refused("Mã không đúng hoặc đã hết hạn.")
        if not p:
            raise no
        hashed = self.hash(password)
        with self.write():
            if not self.con.execute("DELETE FROM code WHERE mark=? AND person=?", (m, p["id"])).rowcount:      # hai nơi cùng gửi một mã thì chỉ một nơi được
                raise no
            self.con.execute("UPDATE person SET pass=?, changed=? WHERE id=?", (hashed, stamp(), p["id"]))
            self.con.execute("DELETE FROM session WHERE person=?", (p["id"],))
            self.note("reset", p["id"])
        self.gone(p["id"])

    def drop_code(self, me):
        """Chủ tài khoản hủy mã mà mình không hề xin."""
        with self.write():
            if self.con.execute("DELETE FROM code WHERE person=?", (me["id"],)).rowcount:
                self.note("drop-code", me["id"], me["id"])

    # ----- việc của quản trị viên -----

    def _someone(self):
        """Lúc nào cũng phải còn ít nhất một quản trị viên vào được. Gọi bên trong write(), sai thì mọi thay đổi được trả lại."""
        if not self.con.execute("SELECT 1 FROM person WHERE role='admin' AND state='on' LIMIT 1").fetchone():
            raise Refused("Đây là quản trị viên cuối cùng. Cấp quyền quản trị cho một người khác trước đã.")

    def _set(self, by, pid, act, was, *steps, note=None):
        """Một thay đổi của quản trị viên lên tài khoản pid, chỉ khi tài khoản đang ở trạng thái was. steps: câu SQL, hoặc (câu SQL, tham số đứng trước mã tài khoản)."""
        with self.write():
            p = self.get(str(pid or ""))
            if not p or p["state"] != was:
                raise Refused("Tài khoản này không còn ở trạng thái đó. Tải lại danh sách rồi thử lại.")
            for step in steps:
                sql, *args = (step,) if isinstance(step, str) else step
                self.con.execute(sql, (*args, p["id"]))
            self._someone()
            self.note(act, p["id"], by, note)

    def approve(self, by, pid):
        self._set(by, pid, "approve", "wait", "UPDATE person SET state='on' WHERE id=?")

    def reject(self, by, pid):
        """Bỏ một đơn chưa duyệt. Tài khoản đã dùng thì chỉ chính chủ mới xóa được."""
        self._set(by, pid, "reject", "wait", "DELETE FROM person WHERE id=?")
        self.gone(pid)

    def bar(self, by, pid):
        self._set(by, pid, "lock", "on", "UPDATE person SET state='off' WHERE id=?", "DELETE FROM session WHERE person=?", "DELETE FROM code WHERE person=?")
        self.gone(pid)

    def unbar(self, by, pid):
        self._set(by, pid, "unlock", "off", "UPDATE person SET state='on' WHERE id=?")

    def role(self, by, pid, role):
        if role not in ("user", "admin"):
            raise Refused("Chọn vai trò người dùng hoặc quản trị viên.")
        self._set(by, pid, "role", "on", ("UPDATE person SET role=? WHERE id=?", role), note=role)

    def code(self, by, pid):
        """Tạo mã đặt lại mật khẩu, mã cũ của người này hết hiệu lực. Trả về những gì post.py cho hiện."""
        raw = "".join(secrets.choice(LETTERS) for _ in range(16))
        with self.write():
            p = self.get(str(pid or ""))
            if not p or p["state"] == "off":
                raise Refused("Tài khoản này đang bị khóa hoặc không còn nữa.")
            self.con.execute("DELETE FROM code WHERE person=?", (p["id"],))
            self.con.execute("INSERT INTO code VALUES(?,?,?,?)", (mark(raw), p["id"], self.clock(), self.clock() + CODE))
            self.note("code", p["id"], by)
        return self.post.send(p, "-".join(raw[i:i + 4] for i in range(0, 16, 4)))

    def waiting(self):
        """Số đơn đang chờ duyệt."""
        return self.one("SELECT COUNT(*) n FROM person WHERE state='wait'")["n"]

    def people(self):
        """Danh sách cho trang quản trị: chỉ thông tin tài khoản, không có gì về sổ."""
        order = "CASE state WHEN 'wait' THEN 0 WHEN 'on' THEN 1 ELSE 2 END, made DESC"
        return self.all(f"SELECT p.id, email, name, state, role, made, substr(p.seen, 1, 10) AS seen, EXISTS(SELECT 1 FROM code c WHERE c.person=p.id AND c.till>?) AS code FROM person p ORDER BY {order}", self.clock())

    def log(self, limit=200):
        names = {p["id"]: f"{p['name']} ({p['email']})" for p in self.all("SELECT id, name, email FROM person")}
        tell = lambda x: None if x is None else "dòng lệnh trên máy chủ" if x == "server" else names.get(x, f"tài khoản đã xóa {x[:4]}")
        return [{**r, "by": tell(r["by"]), "who": tell(r["who"])} for r in self.all("SELECT at, by, act, who, note FROM audit ORDER BY id DESC LIMIT ?", limit)]

    def told(self, act, by=None, who=None, note=None):
        """Ghi một việc quản trị không đổi tài khoản nào, như bật tắt bot đấu."""
        with self.write():
            self.note(act, who, by, note)

    def make_admin(self, email, name, password):
        """Chỉ gọi từ dòng lệnh trên máy chủ. Không có mật khẩu mặc định nào."""
        to, name, password = mail(email), called(name), self._plain(password)
        bad = "Email chưa đúng." if not to else weak(password, to, name)
        if bad:
            raise Refused(bad)
        hashed = self.hash(password)
        with self.write():
            if self.one("SELECT 1 FROM person WHERE email=?", to):
                raise Refused("Email này đã có tài khoản. Cấp quyền cho tài khoản đó bằng: python server/quan_tri.py cap-quyen")
            pid = secrets.token_hex(8)
            self.con.execute("INSERT INTO person(id,email,name,pass,state,role,made,changed) VALUES(?,?,?,?,'on','admin',?,?)", (pid, to, name, hashed, stamp(), stamp()))
            self.note("admin", pid, "server")
        return pid

    def raise_up(self, email):
        """Cho một tài khoản đang có làm quản trị viên, cũng chỉ từ dòng lệnh."""
        with self.write():
            p = self.one("SELECT id FROM person WHERE email=?", mail(email) or "?")
            if not p:
                raise Refused("Không có tài khoản nào dùng email này.")
            self.con.execute("UPDATE person SET role='admin', state='on' WHERE id=?", (p["id"],))
            self.note("admin", p["id"], "server")
        return p["id"]

    def sweep(self):
        """Mỗi ngày: bỏ phiên và mã hết hạn, bỏ đơn đăng ký chờ quá 60 ngày."""
        now = self.clock()
        with self.write():
            self.con.execute("DELETE FROM session WHERE seen<? OR made<?", (now - IDLE, now - LONG))
            self.con.execute("DELETE FROM code WHERE till<?", (now,))
            self.con.execute("DELETE FROM person WHERE state='wait' AND made<?", (stamp_of(now - 60 * 86400),))


def stamp_of(t):
    """Như core.db.stamp nhưng cho một lúc bất kỳ."""
    return datetime.fromtimestamp(t, VN_TZ).strftime("%Y-%m-%dT%H:%M:%S")
