"""Tải giá từ các nguồn công khai phần mềm đang dùng, cất ở thư mục ngoài repo. Chạy lại thì chỉ tải phần còn thiếu.

    python research/fetch.py ds          danh sách mã, kể cả mã đã hủy niêm yết
    python research/fetch.py vnd         giá gốc, giá điều chỉnh, tham chiếu, trần, sàn, giá trị khớp từ 2013
    python research/fetch.py vps         chuỗi dài từ 2006, dùng để huấn luyện và đối chiếu
    python research/fetch.py dnse        chuỗi phần mềm dùng trước tiên khi chạy thật
    python research/fetch.py ngoai       khối ngoại từng mã
    python research/fetch.py chung       VN-Index, crypto, vĩ mô, khối ngoại toàn sàn
    python research/fetch.py nasdaq      Nasdaq từ 1971, để thử quy tắc quy mô trên nhiều đợt sụt hơn

Mỗi máy chủ chỉ bị hỏi với số luồng nhỏ và có nghỉ giữa hai lần hỏi.
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

HOME = Path(os.environ.get("SO_NGHIEN_CUU") or Path.home() / ".cache" / "so-giao-dich-mo-hinh")
HEAD = {"User-Agent": "Mozilla/5.0 (compatible; market-research/1.0)", "Accept": "application/json, */*;q=0.8", "Accept-Encoding": "gzip"}
FINFO = "https://api-finfo.vndirect.com.vn/v4"
VN = timezone(timedelta(hours=7))
THREADS, REST = 4, 0.25      # số luồng và số giây nghỉ sau mỗi lần hỏi, tính cho từng máy chủ
PX = ("basicPrice", "ceilingPrice", "floorPrice", "open", "high", "low", "close", "adOpen", "adHigh", "adLow", "adClose", "nmVolume", "nmValue", "ptValue")
COINS = ("BTC", "ETH", "BNB", "SOL", "XRP", "DOGE", "ADA", "TRX", "LINK", "AVAX", "TON", "SUI", "DOT", "LTC", "BCH", "NEAR", "APT", "UNI", "AAVE", "ARB", "OP", "ATOM", "FIL", "ICP", "ETC", "XLM", "HBAR", "INJ", "PEPE", "SHIB")
FRED = ("VIXCLS", "DGS10", "DTWEXBGS", "SP500", "NASDAQCOM", "DCOILBRENTEU")


def get(url, tries=5, text=False):
    """Hỏi một địa chỉ. Lỗi mạng thì đợi lâu dần rồi thử lại, máy chủ nói không có thì trả về None."""
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEAD), timeout=45) as r:
                b = r.read()
                b = gzip.decompress(b) if (r.headers.get("Content-Encoding") or "") == "gzip" else b
            time.sleep(REST)
            return b.decode("utf-8") if text else json.loads(b)
        except urllib.error.HTTPError as e:
            if e.code in (400, 404, 422):
                return None
            time.sleep(3 * (k + 1))
        except (OSError, ValueError):
            time.sleep(2 * (k + 1))
    raise RuntimeError(f"không tải được {url.split('?')[0]}")


def symbols():
    return json.loads((HOME / "gia" / "danh-sach.json").read_text(encoding="utf-8"))


def fetch_list():
    out = []
    for st in ("LISTED", "DELISTED"):
        for r in get(f"{FINFO}/stocks?q=type:STOCK~status:{st}&size=5000&fields=code,floor,listedDate,delistedDate,status")["data"]:
            out.append({"s": r["code"], "floor": r.get("floor"), "from": r.get("listedDate"), "to": r.get("delistedDate"), "alive": st == "LISTED"})
    alive = {r["s"] for r in out if r["alive"]}
    out = [r for r in out if r["alive"] or r["s"] not in alive]      # mã được dùng lại cho công ty khác thì giữ bản đang niêm yết
    (HOME / "gia" / "danh-sach.json").write_text(json.dumps(sorted(out, key=lambda r: r["s"])), encoding="utf-8")
    print(len(out), "mã,", sum(not r["alive"] for r in out), "mã đã hủy niêm yết")


def day(t):
    return int(datetime.fromtimestamp(t, VN).strftime("%Y%m%d"))


def udf(j):
    if not j or not j.get("t"):
        return None
    return {"d": np.array([day(t) for t in j["t"]], np.int32), **{k: np.array(j[k], np.float64) for k in "ohlcv"}}


def one_vnd(s):
    j = get(f"{FINFO}/stock_prices?q=code:{s}&sort=date:asc&size=6000&fields=date,floor,{','.join(PX)}")
    if not j or not j["data"]:
        return None
    if j["totalElements"] > len(j["data"]):
        raise RuntimeError(f"{s}: nguồn trả thiếu dòng")
    d = j["data"]
    return {"d": np.array([int(r["date"].replace("-", "")) for r in d], np.int32), "floor": np.array([{"HOSE": 0, "HNX": 1, "UPCOM": 2}.get(r.get("floor"), 3) for r in d], np.int8),
            **{k: np.array([r.get(k) if r.get(k) is not None else np.nan for r in d], np.float64) for k in PX}}


def one_vps(s):
    return udf(get(f"https://histdatafeed.vps.com.vn/tradingview/history?symbol={s}&resolution=1D&from=946684800&to={int(time.time())}"))


def one_dnse(s, kind="stock"):
    return udf(get(f"https://services.entrade.com.vn/chart-api/v2/ohlcs/{kind}?from=946684800&to={int(time.time()) + 86400}&symbol={s}&resolution=1D"))


def one_foreign(s):
    j = get(f"{FINFO}/foreigns?q=code:{s}&sort=tradingDate:asc&size=6000&fields=tradingDate,buyVal,sellVal")
    if not j or not j["data"]:
        return None
    return {"d": np.array([int(r["tradingDate"].replace("-", "")) for r in j["data"]], np.int32), **{k: np.array([r.get(k) or 0.0 for r in j["data"]], np.float64) for k in ("buyVal", "sellVal")}}


def every(name, f):
    """Tải mọi mã, mỗi mã một file. Mã nguồn không có thì ghi vào danh sách riêng để khỏi hỏi lại."""
    box = HOME / "gia" / name
    box.mkdir(parents=True, exist_ok=True)
    void = box / "khong-co.json"
    none = set(json.loads(void.read_text())) if void.exists() else set()
    todo = [r["s"] for r in symbols() if r["s"] not in none and not (box / f"{r['s']}.npz").exists()]
    lock, done, bad, began = threading.Lock(), [0], [], time.time()

    def go(s):
        try:
            x = f(s)
            if x is None:
                with lock:
                    none.add(s)
            else:
                np.savez_compressed(box / f"{s}.npz", **x)
        except Exception as e:
            bad.append((s, str(e)))
        with lock:
            done[0] += 1
            if done[0] % 200 == 0:
                print(f"{name}: {done[0]}/{len(todo)} mã, {time.time() - began:.0f} giây", flush=True)
    with ThreadPoolExecutor(THREADS) as pool:
        list(pool.map(go, todo))
    void.write_text(json.dumps(sorted(none)))
    print(f"{name}: xong {len(todo)} mã trong {time.time() - began:.0f} giây, nguồn không có {len(none)}, lỗi {len(bad)} {bad[:3]}", flush=True)


def fetch_common():
    box = HOME / "gia" / "chung"
    box.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(box / "vnindex-vps.npz", **one_vps("VNINDEX"))
    np.savez_compressed(box / "vnindex-dnse.npz", **one_dnse("VNINDEX", "index"))
    j = get(f"{FINFO}/foreigns?q=code:STOCK_HOSE&sort=tradingDate:asc&size=6000&fields=tradingDate,buyVal,sellVal")["data"]
    np.savez_compressed(box / "ngoai-hose.npz", d=np.array([int(r["tradingDate"].replace("-", "")) for r in j], np.int32), buy=np.array([r["buyVal"] for r in j]), sell=np.array([r["sellVal"] for r in j]))
    for c in FRED:
        rows = [r for r in csv.reader(io.StringIO(get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={c}&cosd=2005-01-01", text=True)))][1:]
        rows = [(int(d.replace("-", "")), float(v)) for d, v in rows if v not in ("", ".")]
        np.savez_compressed(box / f"fred-{c}.npz", d=np.array([r[0] for r in rows], np.int32), v=np.array([r[1] for r in rows]))
        print(c, len(rows), rows[0][0], rows[-1][0])

    def coin(c):
        rows, at = [], 0
        while True:
            part = get(f"https://data-api.binance.vision/api/v3/klines?symbol={c}USDT&interval=1d&limit=1000&startTime={at}")
            if not part:
                break
            rows += part
            if len(part) < 1000:
                break
            at = part[-1][0] + 1
        if not rows:
            return c, 0
        rows = [r for r in rows if r[6] / 1000 < time.time()]      # bỏ cây nến của ngày chưa đóng
        d = np.array([int(datetime.fromtimestamp(r[0] / 1000, timezone.utc).strftime("%Y%m%d")) for r in rows], np.int32)
        np.savez_compressed(box / f"coin-{c}.npz", d=d, **{k: np.array([float(r[i]) for r in rows]) for k, i in zip("ohlcvq", (1, 2, 3, 4, 5, 7))})
        return c, len(rows), int(d[0])
    with ThreadPoolExecutor(3) as pool:
        print(list(pool.map(coin, COINS)))


def fetch_nasdaq():
    rows = [r for r in csv.reader(io.StringIO(get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=1971-02-05", text=True)))][1:]
    rows = [(int(d.replace("-", "")), float(v)) for d, v in rows if v not in ("", ".")]
    np.savez_compressed(HOME / "gia" / "chung" / "fred-NASDAQCOM-dai.npz", d=np.array([r[0] for r in rows], np.int32), v=np.array([r[1] for r in rows]))
    print("Nasdaq", len(rows), rows[0][0], rows[-1][0])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    (HOME / "gia").mkdir(parents=True, exist_ok=True)
    for what in sys.argv[1:]:
        {"ds": fetch_list, "vnd": lambda: every("vnd", one_vnd), "vps": lambda: every("vps", one_vps), "dnse": lambda: every("dnse", one_dnse),
         "ngoai": lambda: every("ngoai", one_foreign), "chung": fetch_common, "nasdaq": fetch_nasdaq}[what]()
