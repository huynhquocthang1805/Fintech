"""Bản web chạy thật thành một tiến trình riêng, cùng các lệnh quản trị trên máy chủ. Không cần internet: mọi đường ra ngoài đều bị chặn."""
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import ThreadingHTTPServer

import cloud_kit as kit
import run_safe
from cloud import accounts, conf, gate, house, keep, serve
from core import llm, sheet
from core.market import now_vn
from test_smoke import NoInternet

TODAY = now_vn().date().isoformat()
CASH = {"kind": "deposit", "ts": "2026-12-01T09:00", "amount": 100_000_000}


class Alive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        proxy = cls.enterClassContext(ThreadingHTTPServer(("127.0.0.1", 0), NoInternet))
        proxy.handle_error = lambda *a: None      # máy chủ thử tắt giữa chừng thì đường ra bị chặn này không cần than
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        cls.addClassCleanup(proxy.shutdown)
        cls.proxy = f"http://127.0.0.1:{proxy.server_port}"

    def ask(self, s, name, body=None, cookie=None, code=200):
        got, _, raw = run_safe.ask(f"{s.url}/api/{name}{'&' if '?' in name else '?'}market=vn", body, cookie)
        self.assertEqual(got, code, raw.decode("utf-8", "replace")[:300])
        return json.loads(raw)

    def test_a_whole_life_of_a_server(self):
        """Mở máy chủ, tạo người dùng, ghi lệnh, sao lưu, tắt, mở lại."""
        with run_safe.folders() as root:
            with run_safe.running(self.proxy, web=True, root=root) as s:
                self.assertIn("tao-quan-tri", "".join(s.log))      # chưa có ai thì nói cách tạo
                people = run_safe.fill(s)
                self.assertEqual([p[0] for p in people], ["quản trị viên", "người dùng", "người dùng", "đang chờ duyệt"])
                boss, an, binh = (run_safe.enter(s.url, *p[1:]) for p in people[:3])
                self.ask(s, "tx", CASH, an)
                self.assertEqual([len(self.ask(s, "tx", cookie=c)) for c in (boss, an, binh)], [0, 1, 0])
                self.ask(s, "state", code=401)
                self.ask(s, "state", cookie=run_safe.enter(s.url, *people[3][1:]), code=403)

                again = subprocess.run([sys.executable, "-X", "utf8", str(run_safe.APP), "--server"], env=s.env, capture_output=True, encoding="utf-8", timeout=60)
                self.assertEqual((again.returncode, "máy chủ khác" in again.stderr), (1, True))      # hai máy chủ trên một thư mục thì cảnh báo chạy hai lần
                code, text = run_safe.tool(s.env, "khoi-phuc", people[1][1], TODAY)
                self.assertEqual((code, "Dừng nó trước" in text), (1, True))

                self.assertEqual(run_safe.tool(s.env, "sao-luu")[0], 0)      # máy chủ vẫn đang chạy
                code, text = run_safe.tool(s.env, "kiem-tra")
                self.assertEqual((code, "3 sổ đọc được" in text), (0, True), text)
                log = "".join(s.log)
            for secret in ("vidu.vn", "100000000", (root / "bi-mat.txt").read_text(), *(p[2] for p in people)):
                self.assertNotIn(secret, log)
            with run_safe.running(self.proxy, web=True, root=root) as s:      # mở lại: phiên và sổ còn nguyên
                self.assertNotIn("tao-quan-tri", "".join(s.log))
                self.assertEqual(len(self.ask(s, "tx", cookie=an)), 1)

    def test_bad_settings_stop_the_server_with_a_reason(self):
        with run_safe.folders() as root:
            env = run_safe.environment(root)
            for more, say in (({}, "BI_MAT"), ({"SO_GIAO_DICH_BI_MAT": "ngan"}, "không đủ mạnh"), ({"SO_GIAO_DICH_BI_MAT": kit.SECRET, "SO_GIAO_DICH_TEN_MIEN": "so.vidu.vn"}, "PROXY")):
                p = subprocess.run([sys.executable, "-X", "utf8", str(run_safe.APP), "--server"], env={**env, "SO_GIAO_DICH_TEN_MIEN": "127.0.0.1", **more}, capture_output=True, encoding="utf-8", timeout=60)
                self.assertEqual((p.returncode, say in p.stderr), (1, True), p.stderr)
                self.assertNotIn("Traceback", p.stderr)


class Tool(kit.Base):
    """Các lệnh quản trị gọi thẳng, không mở tiến trình."""

    def setUp(self):
        super().setUp()
        import quan_tri
        self.tool = quan_tri

    def test_passwords_are_typed_twice_and_checked(self):
        ask = lambda *typed: kit.mock.patch.object(self.tool, "typed", side_effect=typed)
        with ask("hai@vidu.vn", "Hai", kit.GOOD, kit.GOOD + "x"), self.assertRaises(self.tool.Refused):
            self.tool.make_admin(self.conf, self.accounts, None)
        with ask("hai@vidu.vn", "Hai", "12345678", "12345678"), self.assertRaises(self.tool.Refused):
            self.tool.make_admin(self.conf, self.accounts, None)
        with ask("hai@vidu.vn", "Hai", kit.GOOD, kit.GOOD), kit.mock.patch("builtins.print"):
            self.tool.make_admin(self.conf, self.accounts, None)
        self.assertEqual(self.accounts.one("SELECT role, state FROM person WHERE email='hai@vidu.vn'"), {"role": "admin", "state": "on"})

    def test_checking_finds_what_is_broken(self):
        an = self.member("an")
        self.house.open(an)
        said = []
        with kit.mock.patch("builtins.print", side_effect=lambda *a, **k: said.append(a[0])):
            self.assertEqual(self.tool.check(self.conf, self.accounts, None), 1)      # chưa sao lưu lần nào
            self.tool.backup(self.conf, self.accounts, None)
            self.assertEqual(self.tool.check(self.conf, self.accounts, None), 0, said)
            self.house.drop(an)
            (self.conf.data / "nguoi" / an / "du-lieu.db").write_bytes(b"hong" * 5000)
            copy = next((self.conf.saves / "nguoi" / an).glob("*.gz"))
            copy.write_bytes(copy.read_bytes()[:200])
            said.clear()
            self.assertEqual(self.tool.check(self.conf, self.accounts, None), 1)
        self.assertEqual(len([x for x in said if x.startswith("CẦN XEM")]), 2, said)
        self.assertNotIn("an@vidu.vn", " ".join(said))

    def run_tool(self, *args, say=()):
        """(mã thoát, chữ in ra) của một lệnh, chạy ngay trong tiến trình này."""
        out = io.StringIO()
        with kit.mock.patch.dict(os.environ, kit.settings(self.root)), kit.mock.patch.object(self.tool, "typed", side_effect=say), kit.mock.patch.object(tempfile, "tempdir", None), redirect_stdout(out), redirect_stderr(out):
            return self.tool.main(list(args)) or 0, out.getvalue()

    def stop(self):
        self.house.close()
        self.accounts.con.close()

    def again(self):
        """Mở lại máy chủ trên những gì đang có ở ổ đĩa. Trả về (tài khoản, sổ)."""
        a = accounts.Accounts(self.conf.data / "tai-khoan.db", self.safe, cost=(4, 8, 1))
        self.addCleanup(a.con.close)
        h = house.House(self.conf, a, self.safe)
        self.addCleanup(h.close)
        return a, h

    def test_one_ledger_goes_back_to_an_earlier_day(self):
        an, binh = self.member("an"), self.member("binh")
        for pid in (an, binh):
            self.house.open(pid).person.sv.save_tx("vn", kit.CASH)
        keep.Keep(self.house, self.accounts, self.conf.saves).all()
        for pid in (an, binh):
            self.house.open(pid).person.sv.save_tx("vn", kit.BUY)
        held = serve.only(self.conf.data)
        code, text = self.run_tool("khoi-phuc", "an@vidu.vn", TODAY)
        self.assertEqual((code, "Dừng nó trước" in text), (1, True))      # máy chủ đang chạy thì không đụng vào
        held.close()
        self.stop()
        self.assertEqual(self.run_tool("khoi-phuc", "an@vidu.vn", "2020-01-01")[0], 1)
        code, text = self.run_tool("khoi-phuc", "an@vidu.vn", TODAY)
        self.assertEqual((code, "1 lệnh" in text), (0, True), text)
        a, h = self.again()
        self.assertEqual([len(h.open(pid).person.sv.db.txs("vn")) for pid in (an, binh)], [1, 2])
        self.assertEqual([r["note"] for r in a.all("SELECT note FROM audit WHERE act='restore' AND who=?", an)], [TODAY])      # chủ sổ thấy chuyện này trong nhật ký của mình
        self.assertTrue([f for f in (self.conf.data / "nguoi" / an).iterdir() if ".cu-" in f.name])      # sổ cũ được dời đi chứ không mất

    def test_the_whole_server_comes_back_from_the_copies(self):
        """Ổ đĩa hỏng, chỉ còn thư mục sao lưu. Người đã xóa tài khoản sau ngày sao lưu thì không được sống lại."""
        an, binh = self.member("an"), self.member("binh")
        for pid in (an, binh):
            self.house.open(pid).person.sv.save_tx("vn", kit.CASH)
        self.hub.db.put("arena", {"on": False})
        _, token = self.accounts.enter("an@vidu.vn", kit.GOOD)
        code = self.accounts.code(self.chu, an)["code"]
        keep.Keep(self.house, self.accounts, self.conf.saves).all()
        copies = self.conf.saves / "nguoi" / binh
        kept = {f.name: f.read_bytes() for f in copies.iterdir()}
        p, _ = self.accounts.enter("binh@vidu.vn", kit.GOOD)
        self.accounts.delete(p, kit.GOOD)
        self.house.destroy(binh)
        self.stop()
        shutil.rmtree(self.conf.data)
        copies.mkdir()
        for name, raw in kept.items():      # giả như có người chép lại cả bản sao cũ của thư mục sao lưu
            (copies / name).write_bytes(raw)
        self.assertEqual(self.run_tool("khoi-phuc-het", TODAY, say=("không",))[0], 1)
        self.assertEqual(list(self.conf.data.glob("*.db")), [])
        code_, text = self.run_tool("khoi-phuc-het", TODAY, "--dong-y")
        self.assertEqual((code_, "2 tài khoản" in text), (0, True), text)
        a, h = self.again()
        self.assertEqual({r["email"] for r in a.people()}, {"chu@vidu.vn", "an@vidu.vn"})
        self.assertEqual([t["amount"] for t in h.open(an).person.sv.db.txs("vn")], [1e8])
        self.assertFalse(h.hub.arena.conf()["on"])
        self.assertIsNone(a.who(token))      # mọi phiên và mã đặt lại cũ hết hiệu lực
        with self.assertRaises(accounts.Refused):
            a.reset("an@vidu.vn", code, "Sông dài cá lội biệt tăm")
        a.enter("an@vidu.vn", kit.GOOD)

    def test_stopping_closes_every_file(self):
        (self.root / "so2").mkdir()
        for name in ("outside", "MOST", "UNPACKED"):      # build() đổi các mục này cho cả tiến trình
            where = llm if name == "outside" else sheet
            self.enterContext(kit.mock.patch.object(where, name, getattr(where, name)))
        site = serve.build(conf.read({**kit.settings(self.root), "SO_GIAO_DICH_DATA": str(self.root / "so2"), "SO_GIAO_DICH_SAO_LUU": str(self.root / "luu2")}), cost=(4, 8, 1))
        server = gate.Server(("127.0.0.1", 0), site)
        pid = site.accounts.make_admin("ba@vidu.vn", "Ba", kit.GOOD)
        person = site.house.open(pid).person
        serve.finish(site, server, 2)
        for con in (site.accounts.con, person.db.con, site.house.hub.db.con):
            with self.assertRaises(sqlite3.ProgrammingError):
                con.execute("SELECT 1")
        shutil.rmtree(self.root / "so2")      # Windows không cho xóa file còn mở


if __name__ == "__main__":
    unittest.main()
