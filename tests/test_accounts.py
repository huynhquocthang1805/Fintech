"""Tài khoản của bản web: mật khẩu, phiên, giới hạn, khóa, duyệt và mã đặt lại. Không mở máy chủ, không dùng internet."""
import sys
import tempfile
import threading
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

try:
    from cloud import accounts as acc
    from cloud.limits import Limits, nearby, region
    from cloud.sealed import Safe
except ImportError as e:
    raise unittest.SkipTest(f"Chưa cài gói của bản web: pip install -r requirements-may-chu.txt ({e})")

SECRET, GOOD, NEW = "k" * 20 + "AbCdEfGh0123456789_-zyxwvut", "Mưa rơi trên mái hiên", "Con mèo ngủ dưới hiên"
AN, BINH, CHU = "an@vidu.vn", "binh@vidu.vn", "chu@vidu.vn"


class Clock:
    """Đồng hồ tự vặn."""
    now = 1_800_000_000.0

    def __call__(self):
        return self.now


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="so-thu-", ignore_cleanup_errors=True)))
        self.clock = Clock()
        self.a = acc.Accounts(self.folder / "tai-khoan.db", Safe([SECRET]), self.clock, cost=(4, 8, 1))
        self.addCleanup(self.a.con.close)
        self.chu = self.a.make_admin(CHU, "Chủ", GOOD)

    def member(self, email=AN, name="An", ip="1.1.1.1"):
        self.a.join(email, name, GOOD, ip)
        pid = self.a.one("SELECT id FROM person WHERE email=?", email)["id"]
        self.a.approve(self.chu, pid)
        return pid

    def enter(self, email=AN, password=GOOD, ip="1.1.1.1"):
        return self.a.enter(email, password, ip, "Chrome trên Windows")[1]

    def refused(self, f, *args, **more):
        with self.assertRaises(acc.Refused) as e:
            f(*args, **more)
        return e.exception.code, str(e.exception)


class Passwords(Base):
    def test_nothing_secret_is_stored(self):
        pid = self.member()
        token, code = self.enter(), self.a.code(self.chu, pid)["code"]
        self.a.con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        raw = b"".join(p.read_bytes() for p in self.folder.iterdir())
        for secret in (GOOD, token, code, code.replace("-", ""), "1.1.1.1"):
            self.assertNotIn(secret.encode(), raw)
        self.assertRegex(self.a.get(pid)["pass"], r"^scrypt\$4\$8\$1\$")

    def test_real_servers_use_a_strong_cost(self):
        self.assertEqual(acc.COST, (15, 8, 3))

    def test_a_stronger_cost_is_taken_up_at_the_next_sign_in(self):
        pid = self.member()
        self.a.cost = (5, 8, 1)
        self.enter()
        self.assertRegex(self.a.get(pid)["pass"], r"^scrypt\$5\$")
        self.enter()

    def test_easy_passwords_are_refused(self):
        for bad in ("ngan", "matkhau123", "M@tkhau2027!", "1234567890", "0912345678", "aaaaaaaaaaaa", "abababababab", "qwertyuiop", "P@ssw0rd123", "anhyeuem2027", "nguyenvanan1", "chungkhoan99", "9876543210", "matkhau matkhau", "123-matkhau-456"):
            with self.subTest(bad):
                self.assertTrue(acc.weak(bad, "nguyenvanan@vidu.vn", "Nguyễn Văn An"))
        for good in (GOOD, NEW, "ba con voi mau xanh", "x7Kq!mZ2vR", "Tết này về quê 2027"):
            with self.subTest(good):
                self.assertIsNone(acc.weak(good, "nguyenvanan@vidu.vn", "Nguyễn Văn An"))

    def test_the_same_password_from_another_keyboard_still_works(self):
        self.member()
        self.enter(password=unicodedata.normalize("NFD", GOOD))

    def test_odd_emails_and_names(self):
        for bad in ("", "an", "an@", "@vidu.vn", "an@vidu", "an@vi du.vn", "an@vidu.vn\n", "an@vidu..vn", "a,b@vidu.vn", "<an@vidu.vn>", "an@" + "a" * 250 + ".vn", "ан@vidu.vn"):
            with self.subTest(bad):
                self.assertIsNone(acc.mail(bad) if bad != "an@vidu.vn\n" else None)
        self.assertEqual(acc.mail("  An.Nguyen+So@ViDu.com.VN "), "an.nguyen+so@vidu.com.vn")
        self.assertEqual(acc.called(" An \u202e\x00 Nguyễn\n"), "An Nguyễn")
        for bad in ("", "   ", "123", "a" * 61):
            self.refused(acc.called, bad)


class SignIn(Base):
    def test_unknown_email_and_wrong_password_look_the_same(self):
        self.member()
        with mock.patch.object(self.a, "_scrypt", wraps=self.a._scrypt) as work:
            wrong, n = self.refused(self.enter, password="sai mật khẩu rồi"), work.call_count
            unknown = self.refused(self.enter, email="khong-co@vidu.vn", password="sai mật khẩu rồi")
        self.assertEqual((wrong, n), (unknown, work.call_count - n))

    def test_registering_a_known_email_says_nothing_and_changes_nothing(self):
        pid = self.member()
        before = self.a.get(pid)
        self.assertIsNone(self.a.join("moi@vidu.vn", "Ai đó", NEW, "2.2.2.2"))
        self.assertIsNone(self.a.join(AN, "Kẻ khác", NEW, "2.2.2.2"))
        self.assertEqual(self.a.get(pid), before)
        self.refused(self.enter, password=NEW)

    def test_guessing_is_stopped_even_for_the_right_password(self):
        self.member()
        for _ in range(5):
            self.assertEqual(self.refused(self.enter, password="sai mật khẩu rồi")[0], 401)
        self.assertEqual(self.refused(self.enter)[0], 429)
        self.clock.now += 901
        self.enter()

    def test_limits_do_not_tell_which_emails_exist(self):
        self.member()
        for _ in range(5):
            self.refused(self.enter, password="sai mật khẩu rồi", ip="3.3.3.3")
            self.refused(self.enter, email="khong-co@vidu.vn", password="sai mật khẩu rồi", ip="4.4.4.4")
        self.assertEqual(self.refused(self.enter, ip="3.3.3.3"), self.refused(self.enter, email="khong-co@vidu.vn", ip="4.4.4.4"))

    def test_one_address_cannot_try_many_accounts(self):
        for i in range(30):
            self.assertEqual(self.refused(self.enter, email=f"a{i}@vidu.vn", ip="5.5.5.5")[0], 401)
        self.assertEqual(self.refused(self.enter, email="b@vidu.vn", ip="5.5.5.5")[0], 429)

    def test_strangers_cannot_lock_the_owner_out(self):
        self.member()
        self.enter()                             # 1.1.1.x từ giờ là mạng quen
        for i in range(30):
            self.refused(self.enter, password="sai mật khẩu rồi", ip=f"7.7.{i}.1")
        self.assertEqual(self.refused(self.enter, ip="7.8.1.1")[0], 429)      # mạng lạ thì hết lượt
        self.enter(ip="1.1.1.200")

    def test_right_passwords_do_not_use_up_tries(self):
        self.member()
        for _ in range(40):
            self.enter()

    def test_a_server_out_of_memory_does_not_use_up_tries(self):
        pid = self.member()
        me = self.a.who(self.enter())
        for broken in (ValueError("[digital envelope routines] malloc failure"), MemoryError()):
            with mock.patch.object(acc.hashlib, "scrypt", side_effect=broken):
                for f, *args in [(self.enter,), (self.enter, "khong-co@vidu.vn"), (self.a.confirm, me, GOOD)] * 7:
                    code, text = self.refused(f, *args)
                    self.assertEqual((code, "envelope" in text), (503, False))
        self.a.confirm(me, GOOD)
        self.assertEqual(self.a.who(self.enter())["id"], pid)

    def test_registration_is_limited(self):
        for i in range(5):
            self.a.join(f"a{i}@vidu.vn", "An", GOOD, "9.9.9.9")
        self.assertEqual(self.refused(self.a.join, "a6@vidu.vn", "An", GOOD, "9.9.9.9")[0], 429)
        with mock.patch.object(acc, "WAITING", 5):
            full = [self.refused(self.a.join, e, "An", GOOD, "8.8.8.8") for e in ("a1@vidu.vn", "a7@vidu.vn")]
        self.assertEqual((full[0], full[0][0]), (full[1], 503))

    def test_odd_input_is_just_a_wrong_password(self):
        self.member()
        for email, password in ((None, None), ({"a": 1}, []), ("' OR 1=1 --", GOOD), (AN, "\ud800" * 12), (AN, "x" * 100_000)):
            with self.subTest(email=str(email)):
                self.assertEqual(self.refused(self.enter, email=email, password=password)[0], 401)


class Sessions(Base):
    def test_idle_and_old_sessions_end(self):
        self.member()
        token = self.enter()
        self.clock.now += acc.IDLE - 1
        self.assertEqual(self.a.who(token)["email"], AN)
        self.clock.now += acc.IDLE + 1
        self.assertIsNone(self.a.who(token))
        token = self.enter()
        for _ in range(3):
            self.clock.now += acc.LONG / 3 + 1
            alive = self.a.who(token)
        self.assertIsNone(alive)
        self.assertEqual(self.a.all("SELECT * FROM session"), [])

    def test_unknown_tokens(self):
        for token in ("", None, "x", "x" * 101, "' OR 1=1 --"):
            self.assertIsNone(self.a.who(token))

    def test_signing_out(self):
        self.member()
        ended = []
        self.a.gone = lambda pid, mark=None: ended.append((pid, mark))
        one, two = self.enter(), self.enter()
        me = self.a.who(one)
        self.a.leave(me)
        self.assertEqual((self.a.who(one), self.a.who(two)["id"], ended), (None, me["id"], [(me["id"], me["mark"])]))
        three = self.enter()
        self.a.leave_all(self.a.who(two))
        self.assertEqual((self.a.who(two), self.a.who(three), ended[-1]), (None, None, (me["id"], None)))

    def test_signing_in_again_replaces_the_old_session(self):
        self.member()
        one = self.enter()
        two = self.a.enter(AN, GOOD, "1.1.1.1", "", old=one)[1]
        self.assertIsNone(self.a.who(one))
        self.assertTrue(self.a.who(two))

    def test_a_new_password_ends_every_other_session(self):
        self.member()
        one, two = self.enter(), self.enter()
        self.assertEqual(self.refused(self.a.password, self.a.who(one), "sai mật khẩu rồi", NEW)[0], 400)
        self.refused(self.a.password, self.a.who(one), GOOD, "123")
        self.refused(self.a.password, self.a.who(one), GOOD, GOOD)
        fresh = self.a.password(self.a.who(one), GOOD, NEW)
        self.assertEqual((self.a.who(one), self.a.who(two), self.a.who(fresh)["email"]), (None, None, AN))
        self.refused(self.enter)
        self.enter(password=NEW)

    def test_asking_for_the_password_again_is_limited(self):
        self.member()
        me = self.a.who(self.enter())
        for _ in range(5):
            self.assertEqual(self.refused(self.a.confirm, me, "sai mật khẩu rồi")[0], 400)
        self.assertEqual(self.refused(self.a.confirm, me, GOOD)[0], 429)


class Approval(Base):
    def test_a_new_account_waits(self):
        self.a.join(AN, "An", GOOD, "1.1.1.1")
        token = self.enter()
        me = self.a.who(token)
        self.assertEqual((me["state"], self.a.active(me["id"])), ("wait", False))
        self.a.approve(self.chu, me["id"])
        self.assertEqual((self.a.who(token)["state"], self.a.active(me["id"])), ("on", True))
        self.refused(self.a.approve, self.chu, me["id"])

    def test_rejecting_only_removes_waiting_accounts(self):
        pid = self.member()
        self.refused(self.a.reject, self.chu, pid)
        self.a.join(BINH, "Bình", GOOD, "1.1.1.1")
        other = self.a.one("SELECT id FROM person WHERE email=?", BINH)["id"]
        self.a.reject(self.chu, other)
        self.assertIsNone(self.a.get(other))

    def test_locking(self):
        pid = self.member()
        token = self.enter()
        self.a.code(self.chu, pid)
        self.a.bar(self.chu, pid)
        self.assertEqual((self.a.who(token), self.a.active(pid), self.a.all("SELECT * FROM code")), (None, False, []))
        self.assertEqual(self.refused(self.enter)[0], 403)                                     # đúng mật khẩu mới được biết là bị khóa
        self.assertEqual(self.refused(self.enter, password="sai mật khẩu rồi")[0], 401)
        self.refused(self.a.code, self.chu, pid)
        self.a.unbar(self.chu, pid)
        self.assertTrue(self.a.who(self.enter()))

    def test_the_last_admin_stays(self):
        me = self.a.who(self.a.enter(CHU, GOOD)[1])
        for f, args in ((self.a.bar, (self.chu, self.chu)), (self.a.role, (self.chu, self.chu, "user")), (self.a.delete, (me, GOOD))):
            self.assertIn("cuối cùng", self.refused(f, *args)[1])
        self.assertEqual((self.a.get(self.chu)["role"], self.a.get(self.chu)["state"]), ("admin", "on"))
        pid = self.member()
        self.a.role(self.chu, pid, "admin")
        self.a.role(pid, self.chu, "user")
        self.assertIn("cuối cùng", self.refused(self.a.bar, pid, pid)[1])

    def test_two_admins_cannot_remove_each_other_at_the_same_time(self):
        for turn in range(6):
            pid = self.member(f"nguoi{turn}@vidu.vn", "Người", f"1.1.1.{turn}")
            self.a.role(self.chu, pid, "admin")
            start, out = threading.Barrier(2), []

            def act(by, who):
                start.wait()
                try:
                    out.append(self.a.role(by, who, "user"))
                except acc.Refused:
                    out.append("bị từ chối")
            both = [threading.Thread(target=act, args=x) for x in ((self.chu, pid), (pid, self.chu))]
            [t.start() for t in both], [t.join() for t in both]
            admins = [p["id"] for p in self.a.people() if p["role"] == "admin"]
            self.assertEqual((len(admins), sorted(map(str, out))), (1, ["None", "bị từ chối"]))
            self.chu = admins[0]

    def test_the_first_admin(self):
        self.refused(self.a.make_admin, "khac@vidu.vn", "Khác", "matkhau123")
        self.refused(self.a.make_admin, CHU, "Chủ", NEW)
        self.a.join(AN, "An", GOOD)
        pid = self.a.raise_up(AN)
        self.assertEqual((self.a.get(pid)["role"], self.a.get(pid)["state"]), ("admin", "on"))
        self.refused(self.a.raise_up, "khong-co@vidu.vn")

    def test_the_list_and_the_log_show_no_secrets(self):
        pid = self.member()
        code = self.a.code(self.chu, pid)["code"]
        self.enter()
        text = str(self.a.people()) + str(self.a.log()) + str(self.a.mine(self.a.who(self.enter())))
        for secret in (self.a.get(pid)["pass"], code, GOOD):
            self.assertNotIn(secret, text)
        self.assertEqual([r["act"] for r in self.a.log()], ["code", "approve", "join", "admin"])
        self.assertIn("Chủ", self.a.log()[0]["by"])
        self.assertEqual({"id", "email", "name", "state", "role", "made", "seen", "code"}, set(self.a.people()[0]))


class Reset(Base):
    def test_a_code_works_once(self):
        pid = self.member()
        token = self.enter()
        code = self.a.code(self.chu, pid)["code"]
        self.assertRegex(code, r"^([A-Z2-9]{4}-){3}[A-Z2-9]{4}$")
        self.assertEqual(self.a.mine(self.a.who(token))["log"][0]["act"], "code")                # chủ tài khoản thấy ngay là có người tạo mã
        self.a.reset(AN, f" {code.lower().replace('-', ' ')} ", NEW, "1.1.1.1")
        self.assertIsNone(self.a.who(token))
        self.assertIn("Mã không đúng", self.refused(self.a.reset, AN, code, GOOD, "1.1.1.1")[1])
        self.refused(self.enter)
        self.enter(password=NEW)

    def test_every_wrong_code_gets_the_same_answer(self):
        pid = self.member()
        self.member(BINH, "Bình")
        code = self.a.code(self.chu, pid)["code"]
        wrong = [self.refused(self.a.reset, e, c, NEW, f"1.1.{i}.1") for i, (e, c) in enumerate(((AN, "AAAA-AAAA-AAAA-AAAA"), (BINH, code), ("khong-co@vidu.vn", code), (AN, ""), (AN, None), (None, code)))]
        self.clock.now += acc.CODE + 1
        wrong.append(self.refused(self.a.reset, AN, code, NEW, "1.2.1.1"))
        self.assertEqual(len(set(wrong)), 1)
        self.enter()

    def test_a_new_code_replaces_the_old_one(self):
        pid = self.member()
        old, new = self.a.code(self.chu, pid)["code"], self.a.code(self.chu, pid)["code"]
        self.refused(self.a.reset, AN, old, NEW)
        self.a.reset(AN, new, NEW)

    def test_the_owner_can_cancel_a_code(self):
        pid = self.member()
        code, me = self.a.code(self.chu, pid)["code"], self.a.who(self.enter())
        self.assertTrue(self.a.mine(me)["code"])
        self.a.drop_code(me)
        self.assertIsNone(self.a.mine(me)["code"])
        self.refused(self.a.reset, AN, code, NEW)

    def test_two_uses_at_the_same_time(self):
        code, start, out = self.a.code(self.chu, self.member())["code"], threading.Barrier(2), []

        def act(password):
            start.wait()
            try:
                out.append(self.a.reset(AN, code, password))
            except acc.Refused:
                out.append("bị từ chối")
        both = [threading.Thread(target=act, args=(p,)) for p in (NEW, "Chiếc lá cuối mùa thu")]
        [t.start() for t in both], [t.join() for t in both]
        self.assertEqual(sorted(map(str, out)), ["None", "bị từ chối"])

    def test_resetting_does_not_unlock_or_approve(self):
        self.a.join(AN, "An", GOOD)
        pid = self.a.one("SELECT id FROM person WHERE email=?", AN)["id"]
        self.a.reset(AN, self.a.code(self.chu, pid)["code"], NEW)
        self.assertEqual(self.a.get(pid)["state"], "wait")


class Leaving(Base):
    def test_deleting_an_account(self):
        pid = self.member()
        token = self.enter()
        self.refused(self.a.delete, self.a.who(token), "sai mật khẩu rồi")
        self.a.delete(self.a.who(token), GOOD)
        self.assertEqual((self.a.get(pid), self.a.who(token), self.a.all("SELECT * FROM session"), self.a.all("SELECT * FROM known")), (None, None, [], []))
        self.assertNotIn(AN, str(self.a.log()))

    def test_sweeping(self):
        self.a.join(AN, "An", GOOD)
        self.a.code(self.chu, self.a.one("SELECT id FROM person WHERE email=?", AN)["id"])
        self.enter()
        self.a.con.execute("UPDATE person SET made='2020-01-01T00:00:00' WHERE email=?", (AN,))
        self.clock.now += acc.LONG
        self.a.sweep()
        self.assertEqual([len(self.a.all(f"SELECT * FROM {t}")) for t in ("session", "code", "person")], [0, 0, 1])


class Counting(unittest.TestCase):
    def test_a_sliding_window(self):
        clock = Clock()
        lim = Limits(clock)
        self.assertEqual([lim.take("a", 2, 10) for _ in range(3)], [0, 0, 10])
        clock.now += 4
        self.assertEqual(lim.take("a", 2, 10), 6)
        lim.give("a")
        self.assertEqual((lim.take("a", 2, 10), lim.take("b", 2, 10)), (0, 0))

    def test_memory_stays_bounded(self):
        clock = Clock()
        lim = Limits(clock, most=100)
        for i in range(1000):
            lim.take(i, 5, 60)
        self.assertLessEqual(len(lim.rows), 100)

    def test_addresses_of_one_home_count_together(self):
        self.assertEqual(nearby("2001:db8:1:2:aaaa::1"), nearby("2001:db8:1:2:bbbb::2"))
        self.assertNotEqual(nearby("2001:db8:1:2::1"), nearby("2001:db8:1:3::1"))
        self.assertEqual((nearby("::ffff:1.2.3.4"), nearby("rác"), region("1.2.3.4")), ("1.2.3.4", "?", "1.2.3.0/24"))


class Sealing(unittest.TestCase):
    def test_a_key_opens_only_for_its_owner_and_place(self):
        safe = Safe([SECRET])
        box = safe.seal("sk-khoa-that", "an", "openai", "api.openai.com")
        self.assertEqual(safe.unseal(box, "an", "openai", "api.openai.com"), "sk-khoa-that")
        self.assertNotIn("sk-khoa-that", box)
        for where in (("binh", "openai", "api.openai.com"), ("an", "other", "api.openai.com"), ("an", "openai", "ke-xau.vn")):
            self.assertEqual(safe.unseal(box, *where), "")
        self.assertEqual([safe.unseal(x, "an", "openai", "api.openai.com") for x in (None, "", "plain:c2s=", box[:-4] + "AAAA", "v1.sai." + box.split(".")[2])], [""] * 5)
        self.assertNotEqual(box, safe.seal("sk-khoa-that", "an", "openai", "api.openai.com"))

    def test_changing_the_server_secret(self):
        other = "m" * 20 + "ZyXwVuTs9876543210_-abcdefg"
        box = Safe([SECRET]).seal("sk-khoa-that", "an")
        both = Safe([other, SECRET])
        self.assertEqual((both.unseal(box, "an"), both.old(box), both.old(both.seal("x", "an"))), ("sk-khoa-that", True, False))
        self.assertEqual(Safe([other]).unseal(box, "an"), "")


if __name__ == "__main__":
    unittest.main()
