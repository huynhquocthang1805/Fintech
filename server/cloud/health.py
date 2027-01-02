"""Trang quản trị xem máy chủ có khỏe không: nguồn giá, mô hình, việc nền và máy chủ. Chỉ có số đếm và giờ giấc, không có gì riêng của ai."""
from __future__ import annotations

import shutil
import time

import app
from core import market as mk
from core.fmt import day, num

from . import quiet
from .accounts import stamp_of

NAMES = {"vn": "Cổ phiếu", "crypto": "Crypto"}


def ago(at):
    """Cách đây bao lâu, viết bằng chữ."""
    s = time.time() - at
    return "vừa xong" if s < 5 else f"{s:.0f} giây trước" if s < 90 else f"{s / 60:.0f} phút trước" if s < 5400 else f"{s / 3600:.0f} giờ trước" if s < 172800 else f"{s / 86400:.0f} ngày trước"


def size(n):
    return f"{num(n / 1e9, 1)} GB" if n >= 1e9 else f"{num(n / 1e6)} MB"


def memory():
    """Bộ nhớ máy chủ đang dùng, tính bằng byte. None nếu hệ điều hành không cho hỏi."""
    try:
        with open("/proc/self/status", encoding="ascii") as f:
            return next(int(x.split()[1]) * 1024 for x in f if x.startswith("VmRSS:"))
    except (OSError, StopIteration, ValueError):
        return None


def _seen(name, did, at, late, born):
    """Một việc lặp đi lặp lại: làm trong vòng late giây gần đây thì ổn. Máy chủ vừa mở thì chưa tính là trễ."""
    return [name, "bad" if time.time() - max(at, born) > late else "ok" if at else "warn", f"{did} {ago(at)}" if at else f"chưa {did} lần nào"]


def report(site, server):
    hub, now = site.house.hub, time.time()
    live, market, room, ml, board, jobs, keep, a = hub.live, hub.market, hub.room, hub.minds.ml, hub.minds.board, site.jobs, site.keep, site.accounts
    seen = lambda name, did, at, late: _seen(name, did, at, late, site.born)
    prices = []
    for m, name in NAMES.items():
        on = live.mode[m]
        prices.append([f"{name}, giá trực tiếp", {"live": "ok", "off": "off"}.get(on, "warn"),
                       {"live": f"đang nhận, tin mới nhất {ago(live.last[m])}", "off": "đang nghỉ, không trang nào cần"}.get(on, f"đang hỏi theo nhịp, lần gần nhất {ago(live.last[m])}" if live.last[m] else "chưa nối được") + (f". {live.why[m]}" if live.why[m] and on != "live" else "")])
        prices.append([f"{name}, lịch sử giá", "bad" if market.status[m] else "ok", market.status[m] or "lấy được"])
        prices.append(seen(f"{name}, tin tức", "đọc", room.at[m], 1800 if m == "vn" else 7200))
    down = [h for h, t in list(mk._DOWN.items()) if t > now]
    if down:
        prices.append(["Nguồn vừa lỗi, đang tạm bỏ qua", "warn", ", ".join(sorted(map(str, down)))])
    if room.bad:
        prices.append(["Trang tin không đọc được", "warn", str(len(room.bad))])

    table = ml.kept()
    models = [["Bảng học máy", "off" if not ml.profile else "bad" if ml.error and not ml.busy else "ok" if table.get("day") else "warn",
               "không có mô hình" if not ml.profile else ml.step if ml.busy else ml.error or (f"chấm {num(table.get('n') or 0)} mã, phiên {day(table['day'])}, mô hình huấn luyện {day(ml.profile['trained'])}" if table.get("day") else "chưa chấm lần nào")],
              ["Kho giá cả thị trường", "bad" if board.error and not board.busy else "ok" if board.day else "warn", board.step if board.busy else board.error or (f"tới phiên {day(board.day)}" if board.day else "chưa có")]]

    arena, forum = hub.arena.conf()["on"], hub.minds.forum.on()
    work = [seen("Canh giá, cảnh báo và dừng lỗ", "chạy", hub.patrol.beat, 120), seen("Đọc tin", "chạy", room.beat, 600), seen("Việc hằng ngày của từng người", "chạy", jobs.beat, 300),
            seen("Bot đấu và phòng họp", "chạy", hub.rounds.beat, 900),
            ["Sao lưu mỗi ngày", "bad" if keep.error else "ok" if keep.last else "warn", keep.error or (f"xong lúc {keep.last[11:16]} ngày {day(keep.last[:10])}, {num(keep.count)} sổ" if keep.last else "chưa chạy từ lúc mở máy chủ")]]
    if arena and hub.arena.error:
        work.append(["Bot đấu", "warn", hub.arena.error])

    disk, used = shutil.disk_usage(site.conf.data), memory()
    shared = sum(f.stat().st_size for f in hub.db.path.parent.iterdir() if f.is_file())
    with site.lock:
        pages = len(site.streams)
    wrong = len([t for t in list(a.wrong) if t > a.clock() - 86400])
    host = [["Phiên bản", "ok", f"{app.VERSION}, mở từ {stamp_of(site.born)[11:16]} ngày {day(stamp_of(site.born)[:10])}"],
            ["Ổ đĩa còn trống", "bad" if disk.free < 2e9 else "warn" if disk.free < 5e9 else "ok", f"{size(disk.free)} trên {size(disk.total)}"],
            *([["Bộ nhớ đang dùng", "ok", size(used)]] if used else []),
            ["Dữ liệu dùng chung", "ok", size(shared)],
            ["Sổ đang mở", "bad" if site.house.bad else "ok", num(len(site.house.seats)) + (f", {len(site.house.bad)} sổ bị hỏng không mở được, khôi phục bằng quan_tri.py" if site.house.bad else "")],
            ["Kết nối đang mở", "warn" if server.busy() > server.most * .8 else "ok", f"{num(server.busy())} trên {num(server.most)}, trong đó {num(pages)} trang đang nhận giá hoặc chờ AI"],
            ["Nhập sai mật khẩu trong 24 giờ", "warn" if wrong > 100 else "ok", num(wrong)]]
    return {"groups": [["Giá và tin tức", prices], ["Mô hình", models], ["Việc nền", work], ["Máy chủ", host]], "errors": quiet.rows()[:20], "switch": {"arena": bool(arena), "forum": bool(forum)}}
