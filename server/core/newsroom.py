"""Phòng tin: cứ khoảng một phút đọc các nguồn một lượt, tin nào mới thì cất vào sổ, gắn mã và báo ngay.

Báo chí: RSS của CafeF, Vietstock, Vietnambiz, VnEconomy, Người Quan Sát, VnExpress. Công bố của doanh nghiệp trên HOSE, HNX, UPCoM, VSDC: qua VNDirect.
"""
from __future__ import annotations

import hashlib
import re
import threading
import time
import traceback
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from xml.etree import ElementTree as ET

from . import market as mk
from . import news
from .info import FEEDS, FINFO, about, clean, rss

KEEP_DAYS = 21
SKIP = {"etf", "bond", "other_rights", "prospectus"}       # hoán đổi quỹ, trái phiếu, chứng quyền: nhiều mà không dính tới cổ phiếu
KINDS = {"resolutions": "Nghị quyết", "meeting": "Họp cổ đông", "dividend": "Cổ tức", "issue": "Phát hành thêm", "personnel": "Nhân sự", "investor_transaction": "Giao dịch nội bộ", "investor_trans_register": "Đăng ký giao dịch",
         "financialstatement": "Báo cáo tài chính", "legal": "Pháp lý", "auditor": "Kiểm toán", "listed": "Niêm yết", "charter": "Điều lệ", "contact": "Công bố", "os": "Công bố"}
HEAVY = {"dividend", "issue", "legal", "financialstatement", "investor_transaction", "investor_trans_register"}


def mark(title):
    return hashlib.md5(re.sub(r"\W", "", title.lower())[:80].encode()).hexdigest()[:16]


class Newsroom:
    def __init__(self, db, info, patrol, everyone, core):
        """everyone(): mọi mã đang niêm yết. core: nhóm mã lớn, nhắc tên trống không cũng nhận."""
        self.db, self.info, self.patrol, self.everyone, self.core = db, info, patrol, everyone, core
        self.pool, self.tags, self.at, self.bad, self.turn, self.born = ThreadPoolExecutor(6), {}, {"vn": 0.0, "crypto": 0.0}, {}, threading.Lock(), time.time()
        self.seen_by, self.beat = 0.0, 0.0        # lần cuối có người mở phần mềm, lần cuối vòng đọc tin còn chạy

    # ----- đọc nguồn -----

    def _get(self, url):
        """Chỉ tải lại khi nguồn có thay đổi. Trả None nếu chưa có gì mới."""
        etag, since = self.tags.get(url, (None, None))
        head = {**mk.HEADERS, "Accept": "application/rss+xml, application/xml, text/xml, */*"}
        if etag:
            head["If-None-Match"] = etag
        if since:
            head["If-Modified-Since"] = since
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=15, context=mk._CTX) as r:
                data = mk.unpack(r, 3_000_000)
                self.tags[url] = (r.headers.get("ETag"), r.headers.get("Last-Modified"))
                return data
        except urllib.error.HTTPError as e:
            if e.code == 304:
                return None
            raise mk.Offline(f"HTTP {e.code}")
        except (OSError, ValueError, mk.zlib.error, mk.http.client.HTTPException) as e:
            raise mk.Offline(str(e))

    def _press(self, f):
        name, group, url = f
        try:
            data = self._get(url)
            self.bad.pop(url, None)
            return [{**x, "grp": group, "kind": "", "syms": None} for x in rss(data, name)] if data else []
        except (mk.Offline, ET.ParseError, ValueError) as e:
            self.bad[url] = str(e)[:80]
            return []

    def _filings(self):
        """Công bố thông tin của doanh nghiệp trong hai ngày gần nhất."""
        since = (mk.now_vn() - timedelta(days=2)).date().isoformat()
        try:
            j = mk.fetch(f"{FINFO}/news?q=newsDate:gte:{since}~locale:VN&sort=newsId:desc&size=260&fields=newsId,newsTitle,newsAbstract,newsDate,newsTime,newsSource,newsUrl,tagCodes,newsGroup,newsType", 20)
        except (mk.Offline, mk.NotFound):
            return []
        out = []
        for r in j["data"]:
            codes = [c for c in str(r.get("tagCodes") or "").replace(" ", "").split(",") if len(c) == 3]
            kind, group = r.get("newsType") or "", r.get("newsGroup") or ""
            if not r.get("newsTitle") or kind in SKIP or "disclosure" not in group or not codes:
                continue
            out.append({"at": f"{r['newsDate']}T{(r.get('newsTime') or '00:00')[:5]}", "source": {"VSD": "VSDC", "UPCOM": "UPCoM"}.get(r.get("newsSource"), r.get("newsSource") or "VNDirect"), "title": clean(r["newsTitle"], 220), "text": clean(r.get("newsAbstract")),
                        "url": r.get("newsUrl") or "", "grp": "Công bố", "kind": kind, "syms": codes[:6]})
        return out

    # ----- cất và báo -----

    def pull(self, m):
        with self.turn:
            jobs = [self.pool.submit(self._press, f) for f in FEEDS[m]] + ([self.pool.submit(self._filings)] if m == "vn" else [])
            rows = [x for j in jobs for x in j.result()]
            first = not self.db.all("SELECT 1 FROM news WHERE market=? LIMIT 1", m)
            new, oldest = [], (mk.now_vn() - timedelta(days=KEEP_DAYS)).isoformat()[:16]
            have = {r["id"] for r in self.db.all("SELECT id FROM news WHERE market=?", m)}
            codes = self.everyone(m) if rows else ()
            top = mk.now_vn().isoformat()[:16]
            for x in rows:
                k = m[0] + mark(x["title"])
                if k in have or not x["at"] or x["at"] < oldest:
                    continue
                have.add(k)
                x["at"] = min(x["at"], top)          # nguồn hẹn giờ đăng trước thì coi như vừa ra
                x["syms"] = x["syms"] if x["syms"] is not None else self.tag(m, x["title"] + " " + x["text"], codes)
                x["score"] = round(news.score(x["title"], x["text"]), 2)
                new.append({**x, "id": k})
            if new:
                with self.db.lock:
                    self.db.run("BEGIN")
                    for x in new:
                        self.db.run("INSERT OR IGNORE INTO news VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", x["id"], m, x["at"], time.time(), x["source"], x["grp"], x["title"], x["text"], x["url"], "," + ",".join(x["syms"]) + ",", x["kind"], x["score"])
                    self.db.run("DELETE FROM news WHERE market=? AND at<?", m, oldest)
                    self.db.run("COMMIT")
            self.at[m] = time.time()
        if new and not first:
            new.sort(key=lambda x: x["at"])
            self.patrol.each(lambda g: self._tell(g, m, new))
        return len(new)

    def tag(self, m, text, codes):
        if m == "crypto":
            return [c for c in self.core(m) if re.search(rf"(?<!\w){c}(?!\w)", text)][:6]
        core, out = self.core(m), about(text, [c for c in self.core(m) if c in text])
        for c in re.findall(r"(?:cổ phiếu|mã|\(|HOSE:|HNX:|UPCoM:)\s*([A-Z][A-Z0-9]{2})(?!\w)", text):
            if c in codes and c not in core:
                out.add(c)
        return sorted(out)[:6]

    @staticmethod
    def _tell(guard, m, new):
        """Báo cho một người những tin nhắc tới mã của họ."""
        guard.bus.say(str(len(new)), "", 0, None, "news")
        near = (mk.now_vn() - timedelta(minutes=90)).isoformat()[:16]
        held = {s for s, r in guard.rules(m).items() if r[1]}
        watch = guard.symbols(m)
        plain = lambda s: s.replace("USDT", "")
        held, watch = {plain(s) for s in held}, {plain(s) for s in watch}
        said = 0
        for x in new:
            hit = [s for s in x["syms"] if s in watch]
            if not hit or x["at"] < near or said >= 4:
                continue
            mine = [s for s in hit if s in held]
            loud = 2 if mine and (abs(x["score"]) >= 0.4 or x["kind"] in HEAVY) else 1
            tone = " Tin xấu." if x["score"] <= -0.4 else " Tin tốt." if x["score"] >= 0.4 else ""
            title = x["title"] if any(s in x["title"] for s in hit) else f"{', '.join(hit)}: {x['title']}"
            said += bool(guard.bus.say(f"{title.rstrip('.')}.{tone if mine else ''} ({x['source']})", f"{m}/tin-tuc", loud, f"tin.{x['id']}", "story", "Tin mới"))

    # ----- cho trang Tin tức -----

    def page(self, guard, m, scope="all", find="", size=60, before=""):
        """guard: người canh giá của người đang xem, để lọc tin về mã của họ."""
        plain = lambda s: s.replace("USDT", "")
        mine = sorted({plain(s) for s in guard.symbols(m)})
        held = {plain(s) for s, r in guard.rules(m).items() if r[1]}
        sql, args = "SELECT * FROM news WHERE market=?", [m]
        if before:
            sql, args = sql + " AND at<?", args + [before]
        if find:
            sql, args = sql + " AND (syms LIKE ? OR title LIKE ?)", args + [f"%,{find.upper()},%", f"%{find}%"]
        if scope == "mine":
            sql += " AND (" + " OR ".join(["syms LIKE ?"] * len(mine)) + ")" if mine else " AND 0"
            args += [f"%,{s},%" for s in mine]
        elif scope == "press":
            sql += " AND grp<>'Công bố'"
        elif scope != "all":
            sql, args = sql + " AND grp=?", args + [scope]
        rows = self.db.all(sql + " ORDER BY at DESC, got DESC LIMIT ?", *args, size)
        out = [{"id": r["id"], "at": r["at"], "source": r["source"], "group": r["grp"], "title": r["title"], "text": r["text"], "url": r["url"], "syms": [s for s in r["syms"].split(",") if s], "kind": KINDS.get(r["kind"], ""), "label": news.label(r["score"] or 0), "fresh": time.time() - (r["got"] or 0) < 900 and r["got"] - self.born > 60} for r in rows]
        return {"rows": out, "at": round(self.at[m]), "bad": len(self.bad), "sources": len(FEEDS[m]) + (m == "vn"), "held": sorted(held), "groups": [r["grp"] for r in self.db.all("SELECT grp, COUNT(*) n FROM news WHERE market=? GROUP BY grp ORDER BY n DESC", m)]}

    def loop(self):
        while True:
            self.beat = time.time()
            for m in ("vn", "crypto"):
                h = mk.now_vn().hour
                gap = 60 if time.time() - self.seen_by < 180 else 150 if 6 <= h < 23 else 900
                if m == "crypto" and not self.patrol.vital("crypto") and self.info.last_market != "crypto":
                    gap = max(gap, 1800)
                if time.time() - self.at[m] >= gap:
                    try:
                        self.pull(m)
                    except (mk.Offline, mk.NotFound, KeyError, TypeError, ValueError):
                        self.at[m] = time.time() - gap + 30
                    except Exception:
                        traceback.print_exc()
                        self.at[m] = time.time()
            time.sleep(5)

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()
