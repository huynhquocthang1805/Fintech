"""Bức tường giữa các sổ: Bình và quản trị viên thử mọi đường để đọc hoặc sửa sổ của An, và không đường nào được.

An ghi đủ thứ vào sổ của mình, thứ nào cũng có dấu riêng. Mỗi bài có phần đối chứng: chính An thì phải thấy, để biết bài kiểm tra thật sự nhìn đúng chỗ.
"""
import io
import json
import random
import time
import unittest
import zipfile
from unittest import mock

import cloud_kit as kit
from cloud import gate
from core import llm
from core.market import now_vn

GOOD, MARK, KEY = kit.GOOD, "bi-mat-cua-an", "khoa-rieng-cua-an"
RARE, OTHER = kit.fake_market.RARE      # hai chứng quyền chỉ An giữ hoặc theo dõi, không có trong danh sách mã chung
MARKS = (MARK, RARE, OTHER, "123456789", "123.456.789", "54321000", "54.321.000", "an@vidu.vn", KEY)
DAY = now_vn().date().isoformat()
READS = sorted(n for m, n in gate.MINE if m == "GET" and n not in ("live", "export", "backup"))
WRITES = sorted({n for m, n in gate.MINE if m == "POST"} - {"restore", "import"})


class FakeAI:
    """Dịch vụ AI giả, nhớ mọi lần được gọi: khóa nào và nội dung gì."""

    def __init__(self):
        self.calls = []

    def __call__(self, req, timeout):
        body = (req.data or b"").decode("utf-8")
        key = req.get_header("Authorization") or ""
        self.calls.append((key, body))
        say = {"choices": [{"delta": {"content": "THỊ TRƯỜNG\nỔn.\nDANH MỤC\n" + (f"Ghi chú {MARK}." if KEY in key else "Giữ nguyên.") + "\nKẾT LUẬN: GIỮ"}, "finish_reason": "stop"}]}      # AI thật cũng nhắc lại chuyện trong sổ
        raw = json.dumps({"data": [{"id": "mo-hinh-thu"}]}).encode() if req.get_method() == "GET" else b"data: " + json.dumps(say).encode() + b"\n\ndata: [DONE]\n\n"

        class Reply(io.BytesIO):
            fp, status, headers = None, 200, {}
        return Reply(raw)


class Wall(kit.Web):
    def setUp(self):
        super().setUp()
        self.site.pace.take = lambda *a: 0      # bài này gọi dồn dập, giới hạn số lần có bài riêng
        self.ids = {n: self.member(n) for n in ("an", "binh")}
        self.an, self.binh, self.chu_ = self.sign("an"), self.sign("binh"), self.admin()
        self.others = {"Bình": self.binh, "quản trị viên": self.chu_}
        self.house.past.fetch = lambda: {}
        self.ai = FakeAI()
        self.enterContext(mock.patch.object(llm, "outside", self.ai))
        self.fill()

    def ok(self, a):
        self.assertEqual(a.code, 200, a.text[:300])
        return a.data

    def fill(self):
        """An dùng mọi phần của phần mềm."""
        an, vn = self.an, "vn"
        conn = {"provider": "other", "base": "https://ai.vidu.vn/v1", "key": KEY, "model": "mo-hinh-thu"}
        with mock.patch("cloud.net.check", return_value=("ai.vidu.vn", ["8.8.8.8"])):
            self.ok(an.post("ai/connect", conn))
        self.ok(an.post("tx", {"kind": "deposit", "ts": "2026-11-02T09:00", "amount": 123456789, "note": MARK}))
        self.ok(an.post("tx", {**kit.BUY, "ts": "2026-11-12T10:00", "note": MARK + " mua DGC", "tag": MARK}))
        self.ok(an.post("tx", {"kind": "buy", "symbol": RARE, "ts": "2026-11-16T10:00", "qty": 1000, "price": 2, "stop": 1}))
        self.ok(an.post("tx", {"kind": "sell", "symbol": "DGC", "ts": "2026-11-24T10:00", "qty": 50, "price": 110, "note": MARK}))
        self.ok(an.post("tx", {"kind": "deposit", "ts": "2026-11-02T09:00", "amount": 54321000, "note": MARK}, "crypto"))
        self.ok(an.post("tx", {"kind": "buy", "symbol": "ZZZUSDT", "ts": "2026-11-12T10:00", "qty": 3, "price": 5, "note": MARK}, "crypto"))
        self.ok(an.post("watch", {"symbol": OTHER, "on": True}))
        self.ok(an.post("alert", {"symbol": RARE, "price": 1}))
        self.ok(an.post("tabs", {"tabs": [{"id": "rieng", "name": MARK, "list": ["DGC", RARE]}]}))
        self.ok(an.post("paper/start", {"amount": 54321000}, book="paper"))
        self.ok(an.post("tx", {"kind": "buy", "symbol": "FPT", "ts": "2026-12-31T10:00", "qty": 100, "price": 19, "stop": 18, "tag": "Theo xu hướng", "note": MARK}, book="paper"))
        self.ok(an.post("play/save", {"symbol": RARE, "mins": 5, "fee": .0015, "tax": .001, "path": [[0, 10], [60, 11]], "acts": [[0, 10, 1]]}))
        self.ok(an.post("learn/mark", {"key": "bai-1", "on": True}))
        self.ok(an.post("lab/save", {"name": MARK, "buy": [{"k": "above", "n": 50}], "sell": [{"k": "below", "n": 50}]}))
        for name, q in (("chat", {}), ("brief", {}), ("outlook", {}), ("council", {})):
            out = an.post(name, {"symbol": "DGC", "text": MARK + " có nên giữ DGC không"}, **q)
            self.assertIn('"done"', out.text, f"{name}: {out.text[-400:]}")
        self.ok(an.post("daily/write", {"slot": "chieu"}))
        self.house.seats[self.ids["an"]].person.bus.say(MARK + " vừa khớp lệnh")
        self.ai.calls.clear()

    def leaks(self, text):
        return [m for m in MARKS if m in text]

    def dump(self, pid):
        """Toàn bộ sổ của một người, để so trước và sau."""
        db = self.house.seats[pid].person.db
        return {t: sorted(map(str, db.all(f"SELECT * FROM {t}"))) for t in ("tx", "plan", "watch", "alert", "orders", "round", "chat", "verdict", "log", "setting")}

    # ----- đọc -----

    def test_nobody_reads_my_ledger(self):
        seen, all_of = set(), {"d": "2026-11-12", "round": "1", "p": "2026-11", "scope": "mine", "wide": "1", "s": "DGC,FPT"}
        for name in READS:
            for m, mine in (("vn", "DGC"), ("crypto", "ZZZUSDT")):
                for more in ({}, {"symbol": mine, "d": "2026-11-12", "p": "2026"}, {**all_of, "symbol": mine, "book": "paper"}, {**all_of, "book": "paper", "round": "2"}):
                    for who, b in self.others.items():
                        a = b.get(name, m, **more)
                        self.assertLess(a.code, 500, f"{name} {more}: {a.text[:200]}")
                        self.assertEqual(self.leaks(a.text), [], f"{who} thấy ở {name} {m} {more}")
                    if self.leaks(self.an.get(name, m, **more).text):
                        seen.add(name)
        # đối chứng: An thấy dấu của mình ở những phần này, nên nếu có rò thì bài này bắt được
        self.assertLessEqual({"state", "tx", "history", "calendar", "day", "council", "chat", "tabs", "lab", "play", "daily", "brief", "outlook", "scan", "recap"} - seen, set())

    def test_naming_someone_else_does_not_help(self):
        """Thử mọi cách chỉ đích danh sổ của An: tham số, dòng đầu, cookie, đường dẫn."""
        pid = self.ids["an"]
        for who, b in self.others.items():
            for key in ("id", "pid", "person", "user", "u", "who", "owner", "email", "account", "book", "market", "round"):
                for v in (pid, "an@vidu.vn", "an", f"vn.{pid}", "vn.paper", "../" + pid):
                    a = b.get("tx", **{"market": "vn", key: v})
                    self.assertEqual(self.leaks(a.text), [], f"{who} {key}={v}")
            for head in ({"X-User": pid}, {"X-Forwarded-User": "an@vidu.vn"}, {"Authorization": "Bearer " + pid}, {"Cookie": f"phien={b.jar['phien']}; person={pid}; sgd=x"}):
                self.assertEqual(self.leaks(b.get("tx", head=head).text), [], head)
            for path in (f"/api/state/{pid}?market=vn", f"/nguoi/{pid}/du-lieu.db", f"/../so/nguoi/{pid}/du-lieu.db", f"/%2e%2e/so/nguoi/{pid}/du-lieu.db", "/..%5cso%5ctai-khoan.db", "/../server/app.py", "/app.js/../../app.py"):
                a = b.send("GET", path)
                self.assertEqual((a.code, self.leaks(a.text)), (404, []), path)
            for name in ("../" + pid + "/" + DAY, pid, "..", "", "truoc-khoi-phuc-" + pid):
                self.assertEqual(b.get("me/backup", id=name).code, 400)

    def test_files_to_download_are_only_mine(self):
        def inside(a):
            if a.raw[:2] == b"PK":
                with zipfile.ZipFile(io.BytesIO(a.raw)) as z:
                    return " ".join(z.read(n).decode("utf-8") for n in z.namelist())
            con = kit.keep._open(a.raw)
            try:
                return " ".join(con.iterdump())
            finally:
                con.close()
        for name in ("export", "backup"):
            self.assertIn(MARK, inside(self.an.get(name)))
            for who, b in self.others.items():
                for book in ("real", "paper"):
                    self.assertEqual(self.leaks(inside(b.get(name, book=book))), [], who)
        mine = inside(self.an.get("backup"))
        self.assertNotIn(KEY, mine)
        self.assertNotIn("sealed", mine)      # cả bản mã hóa của khóa AI cũng không đi theo bản sao
        self.keep.all()
        self.assertEqual([len(b.get("me/backups").data["rows"]) for b in (self.an, self.binh)], [1, 1])
        self.assertEqual(self.leaks(inside(self.an.get("backup")) and kit.keep.unpack(self.binh.get("me/backup", id=DAY).raw).decode("latin-1")), [])
        self.assertIn(MARK, kit.keep.unpack(self.an.get("me/backup", id=DAY).raw).decode("latin-1"))

    # ----- sửa -----

    def bodies(self, pid):
        """Thân yêu cầu nhắm vào các dòng của An."""
        db = self.house.seats[pid].person.db
        for t in ("tx", "alert", "orders", "round"):
            for r in db.all(f"SELECT * FROM {t} LIMIT 6"):
                yield {**{k: v for k, v in r.items() if k != "market" and not isinstance(v, bytes) and (not isinstance(v, str) or len(v) < 30)}, "id": r["id"], "amount": 1, "note": "sửa trộm"}
        yield {"symbol": "DGC", "on": False, "stop": 1, "target": 2, "price": 1, "kind": "buy", "qty": 1, "ts": "2026-12-22", "person": pid, "pid": pid, "id": pid}
        yield {"symbol": RARE, "on": True, "provider": "other", "key": "bai-1", "name": MARK, "slot": "sang", "amount": 2_000_000, "pid": pid}
        yield {"symbols": [], "tabs": [], "on": False, "provider": "other", "name": MARK, "market": "vn", "person": "an@vidu.vn"}
        yield {}

    def test_nobody_changes_my_ledger(self):
        pid = self.ids["an"]
        before = self.dump(pid)
        for name in WRITES:
            for m in ("vn", "crypto"):
                for body in list(self.bodies(pid)):
                    for who, b in self.others.items():
                        a = b.post(name, body, m, book="paper" if "price" in body else "real", person=pid)
                        self.assertLess(a.code, 500, f"{name} {body}: {a.text[:200]}")
                        self.assertEqual(self.leaks(a.text.replace(RARE, "")) if MARK not in str(body) else [], [], f"{who} {name}")
        for name, body in (("me/leave-all", {}), ("me/reset/cancel", {}), ("me/restore", {"id": DAY}), ("me/password", {"old": "x", "new": GOOD})):
            self.binh.post(name, {**body, "id": pid, "person": pid})
        after = self.dump(pid)
        self.assertEqual({t for t in before if before[t] != after[t]}, set())
        self.assertEqual(self.an.get("state").code, 200)      # phiên của An còn nguyên
        # đối chứng: chính An thì đổi được
        for name, body in (("tx/delete", {"id": 4}), ("alert/delete", {"id": 1}), ("chat/clear", {}), ("play/clear", {}), ("watch", {"symbol": OTHER, "on": False}), ("lab/drop", {"name": MARK}), ("ai/forget", {"provider": "other"})):
            self.ok(self.an.post(name, body))
        now = self.dump(pid)
        self.assertEqual({t for t in before if before[t] != now[t]}, {"tx", "alert", "chat", "round", "watch", "setting", "log"})

    def test_uploads_stay_in_my_own_ledger(self):
        pid = self.ids["an"]
        before = self.dump(pid)
        for who, b in self.others.items():
            a = b.post("import", raw="2026-12-01,mua,HPG,100,20\n".encode(), commit="1", person=pid)
            self.assertLess(a.code, 500)
            self.ok(b.post("me/confirm", {"password": GOOD}))
            copy = b.get("backup").raw
            self.ok(b.post("restore", raw=copy, person=pid))
        self.assertEqual({t for t, rows in self.dump(pid).items() if rows != before[t]}, set())

    # ----- trang đang mở -----

    def test_open_pages_hear_only_their_own_news(self):
        live, pid = self.hub.live, self.ids["an"]
        pages = [(who, b.watch(m, book=book, **more)) for who, b in self.others.items() for m in ("vn", "crypto") for book in ("real", "paper") for more in ({}, {"all": 1, "n": 0}, {"s": f"DGC,{RARE},{OTHER},FPT", "focus": RARE})][:12 * 2]
        mine = self.an.watch("vn", n=0)
        self.assertEqual({p.code for _, p in pages} | {mine.code}, {200})
        an = self.house.seats[pid].person
        live.merge({s: [3, 2, 2.2, 1.8, 2, 3, 2, 100, 1, 0, 0, 0, 0, 0] for s in (RARE, OTHER, "DGC", "FPT")})
        for px in (2.0, 1.4, .9, .8):
            live._trade({"sym": RARE, "lastPrice": px, "lastVol": 10, "totalVol": 1000 + px, "time": "10:00:00", "side": "B"})
        an.bus.say(MARK + " chạm dừng lỗ", "vn/danh-muc", 3)
        an.sv.jot("vn", "note", MARK)
        self.assertTrue(mine.until("chạm dừng lỗ"))
        self.assertTrue(mine.until(RARE))      # An giữ mã này nên trang của An có giá của nó
        time.sleep(.5)
        for who, p in pages:
            asked = p.text.replace(RARE, "").replace(OTHER, "") if "FPT" in p.text and RARE in p.text else p.text
            self.assertEqual(self.leaks(asked), [], who)
        wide = [p for _, p in pages]
        for p in wide:
            p.close()
        mine.close()

    def test_a_rare_code_held_by_one_person_is_not_shown_to_others(self):
        """Mở cả bảng giá cũng không thấy mã lạ mà chỉ một người đang giữ."""
        live = self.hub.live
        pages = [self.binh.watch("vn", all=1), self.chu_.watch("vn", all=1)]
        live.merge({s: [3, 2, 2.2, 1.8, 2, 3, 2, 100, 1, 0, 0, 0, 0, 0] for s in (RARE, OTHER, "FPT")})
        live._trade({"sym": RARE, "lastPrice": 2.1, "lastVol": 10, "totalVol": 2000, "time": "10:00:00", "side": "B"})
        live._trade({"sym": "FPT", "lastPrice": 3.1, "lastVol": 10, "totalVol": 2000, "time": "10:00:00", "side": "B"})
        for p in pages:
            self.assertTrue(p.until("FPT"))
            time.sleep(.3)
            self.assertEqual(self.leaks(p.text), [])
            p.close()
        for b in self.others.values():
            for name in ("board", "scan", "today", "trend", "state", "symbols", "newsfeed"):
                self.assertEqual(self.leaks(b.get(name).text), [], name)

    # ----- AI -----

    def test_each_question_goes_out_with_the_askers_own_key_and_ledger(self):
        for who, b in self.others.items():
            for name in sorted(gate.LONG):
                a = b.post(name, {"symbol": "DGC", "text": "danh mục của An có gì"})
                self.assertIn("Chưa kết nối AI", a.text, name)
                self.assertEqual(self.leaks(a.text), [])
            self.ok(b.get("ai/models"))
        self.assertEqual(self.ai.calls, [])      # không ai dùng được khóa của An
        with mock.patch("cloud.net.check", return_value=("ai.vidu.vn", ["8.8.8.8"])):
            self.ok(self.binh.post("ai/connect", {"provider": "other", "base": "https://ai.vidu.vn/v1", "key": "khoa-cua-binh", "model": "mo-hinh-thu"}))
            a = self.chu_.post("ai/connect", {"provider": "other", "base": "https://ai.vidu.vn/v1", "key": "", "model": "mo-hinh-thu"})
        self.assertLess(a.code, 500)
        self.ok(self.binh.post("tx", kit.CASH))
        for name in sorted(gate.LONG):
            self.binh.post(name, {"symbol": "DGC", "text": "danh mục của An có gì"})
        keys = {k for k, _ in self.ai.calls}
        self.assertNotIn(f"Bearer {KEY}", keys)
        self.assertIn("Bearer khoa-cua-binh", keys)
        for _, body in self.ai.calls:
            self.assertEqual(self.leaks(body), [])
        self.ai.calls.clear()
        self.an.post("chat", {"text": "xem giúp danh mục"})
        self.assertEqual({k for k, _ in self.ai.calls}, {f"Bearer {KEY}"})
        self.assertIn(RARE, self.ai.calls[0][1])

    def test_work_for_everybody_never_spends_a_key(self):
        self.assertTrue(self.hub.minds.forum.on() and self.hub.arena.conf()["on"])
        self.site.jobs.common()
        self.hub.arena.step()
        self.hub.minds.forum.page()
        for b in (self.an, self.binh, self.chu_):
            for name in ("arena", "forum", "ml", "trend", "world"):
                b.get(name)
        self.assertEqual(self.ai.calls, [])
        self.assertIsNone(self.hub.minds.forum.ai.conf.load())
        self.assertIsNone(self.hub.minds.forum.ai.conf.load("critic"))

    def test_a_key_never_comes_back(self):
        sealed = self.house.seats[self.ids["an"]].person.db.get("ai.key.other")["sealed"]
        for b in (self.an, self.binh, self.chu_):
            for name in (*READS, "me", "admin/people", "admin/log", "admin/health"):
                a = b.get(name, symbol="DGC")
                self.assertNotIn(KEY, a.text, name)
                self.assertNotIn(sealed, a.text, name)
        raw = b"".join(f.read_bytes() for f in self.conf.data.rglob("*") if f.is_file() and f.name != "dang-chay.lock")
        self.assertNotIn(KEY.encode(), raw)      # trên ổ đĩa cũng chỉ có bản mã hóa


class Odd(kit.Web):
    """Tham số kỳ quặc ở mọi đường: có thể bị từ chối, nhưng không bao giờ làm máy chủ vấp."""
    TEXTS = ("", " ", "DGC", "dgc", "KHONGCO", "BTCUSDT", "ZZZUSDT", "../..", "<img src=x onerror=alert(1)>", "'; DROP TABLE tx;--", "%", "_", "🙂", "Ơ̛", "a" * 199, "0", "-1", "1e999", "NaN", "null", "true", "[]", "{}", "2026-02-30", "2026-12-21", "99999999999999999999", "\u202e", "\r\nX: 1")
    JUNK = (None, True, False, 0, -1, 1.5, 1e17, 2 ** 52, "", "x", [], [[]], {}, [None], [1, "2"], {"a": [1]}, ["DGC", 5], [[0, 1, 2]] * 3)

    def setUp(self):
        super().setUp()
        self.site.pace.take = lambda *a: 0
        self.member("an")
        self.an = self.sign("an")
        self.an.post("tx", kit.CASH)
        self.an.post("tx", kit.BUY)
        self.house.past.fetch = lambda: {}
        self.r = random.Random(2027)

    def refused(self, a, what):
        self.assertTrue(a.code < 500 or a.code == 502, f"{what}: {a.code} {a.text[:200]}")
        self.assertRegex(a.head["Content-Type"], "^application/(json|x-ndjson)")      # không bao giờ là một trang web có chữ người dùng gõ

    def test_reading(self):
        keys = ("symbol", "tf", "book", "round", "d", "p", "s", "focus", "find", "scope", "size", "before", "monthly", "rate", "start", "wide", "v", "n", "all", "id")
        for name in READS:
            for _ in range(12):
                q = {k: self.r.choice(self.TEXTS) for k in self.r.sample(keys, 6)}
                self.refused(self.an.get(name, self.r.choice(("vn", "crypto")), **q), (name, q))

    def test_writing(self):
        keys = ("symbol", "kind", "ts", "tag", "note", "text", "lesson", "provider", "base", "key", "model", "name", "slot", "made", "pick", "price", "stop", "target", "qty", "amount", "fee", "tax", "rank", "mins", "id", "on", "symbols", "tabs", "path", "acts", "buy", "sell", "risk", "max_weight")
        for name in (*WRITES, *gate.LONG, "me/leave-all", "me/reset", "me/join", "me/confirm"):
            if name == "me/leave-all":
                continue
            for _ in range(14):
                body = {k: self.r.choice((*self.TEXTS[:-1], *self.JUNK)) for k in self.r.sample(keys, 7)}
                self.refused(self.an.post(name, body, self.r.choice(("vn", "crypto")), book=self.r.choice(("real", "paper"))), (name, body))
        self.assertEqual(self.an.get("state").code, 200)

    def test_files(self):
        self.an.post("me/confirm", {"password": GOOD})
        for raw in (b"", b"PK\x03\x04hong", b"\x00" * 50, b"a,b,c\n" * 50, "ngày,loại\n🙂,\u202e".encode(), b"SQLite format 3\x00" + b"\x01" * 200, b"\x1f\x8b" + b"x" * 50, b"\xff\xfe\x00"):
            for name, q in (("import", {}), ("import", {"name": "x.xlsx"}), ("import", {"name": "x.csv", "commit": "1"}), ("import", {"name": "../../x"}), ("restore", {})):
                a = self.an.post(name, raw=raw, **q)
                self.assertLess(a.code, 500, (raw[:20], name, q))
        self.assertEqual(len(self.an.get("tx").data), 2)


if __name__ == "__main__":
    unittest.main()
