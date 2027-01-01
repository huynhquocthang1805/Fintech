"""Tải lại tiêu đề vào bộ nhớ đệm bên ngoài Git. Chỉ nhận bản khớp dấu kiểm."""
import argparse
import csv
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path
import sys
import time
import urllib.request
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from server.core.info import FEEDS, FINFO, clean, rss


def manifest():
    with (HERE / "labels.tsv").open(encoding="utf8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def digest(title):
    return hashlib.sha256(title.encode()).hexdigest()[:16]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (T-Trading research)"})
    with urllib.request.urlopen(req, timeout=15) as f:
        return f.read(3_000_000)


class Titles(HTMLParser):
    def __init__(self):
        super().__init__()
        self.names, self.field = [], ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("title", "h1"):
            self.field = tag
            self.names.append("")
        if tag == "meta" and (attrs.get("property") or attrs.get("name")) in ("og:title", "twitter:title"):
            self.names.append(attrs.get("content", ""))

    def handle_endtag(self, tag):
        if tag == self.field:
            self.field = ""

    def handle_data(self, data):
        if self.field:
            self.names[-1] += data


def fetch(path):
    if path.is_relative_to(ROOT):
        raise ValueError("Chọn tệp ở thư mục tạm ngoài repo.")
    rows = manifest()
    cache = json.loads(path.read_text(encoding="utf8")) if path.exists() else {}
    todo = {r["digest"]: r for r in rows if digest(cache.get(r["digest"], "")) != r["digest"]}

    def record(title):
        title = clean(title, 200)
        key = digest(title)
        if key in todo:
            cache[key] = title
            del todo[key]

    def save():
        path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf8")

    ids = [r["id"] for r in todo.values() if r["id"].isdigit()]
    for i in range(0, len(ids), 50):
        url = FINFO + "/news?q=newsId:" + ",".join(ids[i:i+50]) + "&size=100&fields=newsId,newsTitle"
        try:
            for item in json.loads(get(url))["data"]:
                record(item["newsTitle"])
        except (ValueError, KeyError, OSError) as e:
            print("VNDirect", e)
        save()
        time.sleep(.25)

    allowed = set()
    for name, _, url in FEEDS["vn"]:
        allowed.add(urlsplit(url).hostname)
        if not todo:
            break
        try:
            data = get(url).replace(b'encoding="utf-16"', b'encoding="utf-8"', 1)
            for item in rss(data, name):
                record(item["title"])
        except (OSError, ValueError, SyntaxError) as e:
            print(name, e)
        save()
    print(f"Còn {len(todo)} mục sau VNDirect và RSS", flush=True)
    for row in list(todo.values()):
        link = urlsplit(row["url"])
        if link.scheme != "https" or link.hostname not in allowed:
            continue
        try:
            reader = Titles()
            reader.feed(get(row["url"]).decode("utf8", "replace"))
            for title in reader.names:
                record(title)
        except (OSError, ValueError) as e:
            print(link.hostname, e)
        save()
        time.sleep(.5)
    if todo:
        raise SystemExit(f"Còn {len(todo)} tiêu đề đã đổi hoặc không tải được. Không chấm tập thiếu.")
    print(f"Khớp đủ {len(rows)} tiêu đề.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    fetch(parser.parse_args().cache.resolve())
