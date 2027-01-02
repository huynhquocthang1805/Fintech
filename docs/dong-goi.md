# Bộ cài Windows 2.5.0 được đóng gói ra sao

Ghi lại từ chính bộ cài, bằng cách giải nén mà không chạy. Bộ cài không chứa file `.nsi` gốc, script đóng gói và mã huấn luyện mô hình, nên muốn ra bản mới từ repo này thì phải viết lại phần đóng gói. Hai script cài và gỡ đọc ngược được nằm ở `desktop/bo-cai/`, chỉ để tra cứu.

## Các thành phần

| Thành phần | Phiên bản | Ghi chú |
| --- | --- | --- |
| Electron | 45.8.2 (Chromium 156.0.8078.159, Node 24.24.0) | `electron.exe` đổi tên thành `SoGiaoDich.exe`, thay icon và thông tin phiên bản. Chỉ giữ ngôn ngữ `en-US` và `vi` |
| Python | 3.12.13, 64-bit | Bản do `uv` tải về (python-build-standalone), đã lược bớt |
| Gói Python | numpy 2.5.5, certifi 2026.11.20 | Đúng như `requirements.txt` |
| Bộ cài | NSIS 3 Unicode, nén LZMA | Khoảng 120 MB, cài xong khoảng 376 MB |

Không dùng `asar`, không tự cập nhật. File chạy và bộ cài đều chưa ký số.

## Thư mục sau khi cài

Cài riêng cho từng người dùng, vào `%LOCALAPPDATA%\Programs\SoGiaoDich`:

```text
SoGiaoDich.exe, *.dll, *.pak, locales\    Electron
Go cai dat.exe                            trình gỡ cài đặt
resources\app\                            thư mục desktop\ của repo
resources\server\                         thư mục server\ của repo
resources\python\                         Python đi kèm, khoảng 62 MB
```

`resources\python` có `python.exe`, `pythonw.exe`, `python312.dll`, `DLLs\` và `Lib\`. numpy và certifi nằm trong `Lib\site-packages`. Các phần đã bỏ gồm `test`, `idlelib`, `tkinter`, `turtledemo`, `ensurepip`, `venv`, `lib2to3`, `pydoc_data`, `unittest`, `distutils`, cùng phần test và file header của numpy. Vì thiếu `unittest` nên `tests/` phải chạy bằng Python cài riêng.

## `desktop/main.js` khởi động máy chủ ra sao

1. Chạy `resources\python\python.exe -X utf8 -E -s -u resources\server\app.py --desktop --port 8791`, không hiện cửa sổ dòng lệnh. Cổng 8791 bận thì máy chủ thử lần lượt tới 8810.
2. Chờ máy chủ in ra địa chỉ `http://127.0.0.1:<cổng>/` rồi mở địa chỉ đó trong cửa sổ. Trong lúc chờ thì hiện `cho.html`, khởi động hỏng thì hiện `loi.html`.
3. Máy chủ chết giữa chừng thì chạy lại sau 0,6 giây, tối đa 3 lần trong một phút.
4. Khi thoát, đóng stdin để máy chủ tự dừng, sau 0,8 giây chưa dừng thì tắt hẳn. `--desktop` làm máy chủ tự thoát khi stdin đóng, nên không có máy chủ nào chạy ngầm sau khi cửa sổ đã mất.

Cài đặt cửa sổ và nhật ký lỗi nằm ở `%APPDATA%\SoGiaoDich` (`cua-so.json`, `nhat-ky.txt`). Sổ giao dịch nằm riêng ở `SoGiaoDich` trong thư mục người dùng.

| Biến môi trường | Tác dụng |
| --- | --- |
| `SO_GIAO_DICH_DATA` | Thư mục chứa sổ |
| `SO_GIAO_DICH_SAO_LUU` | Thư mục chứa bản sao lưu |
| `SO_GIAO_DICH_PYTHON` | Đường dẫn `python.exe` khác |
| `SO_GIAO_DICH_SHELL` | Thư mục khác cho cài đặt cửa sổ và nhật ký lỗi |
| `SO_GIAO_DICH_DEV` | Cho mở công cụ của Chromium bằng Ctrl+Shift+I |

Khi chạy Electron từ mã nguồn, `main.js` tìm `python\python.exe` và `server\app.py` trong `stage\resources`, đặt cạnh `desktop`. Repo chưa có bước tạo thư mục `stage` và cách chạy này chưa được thử. Khi thử phải đặt `SO_GIAO_DICH_DATA`, `SO_GIAO_DICH_SAO_LUU` và `SO_GIAO_DICH_SHELL` sang thư mục tạm, nếu không cửa sổ sẽ mở sổ thật.

## Bộ cài làm gì

1. Kiểm tra Windows 10 hoặc 11 bản 64-bit.
2. Phần mềm đang mở thì hỏi, rồi tắt bằng `taskkill /F /T /IM SoGiaoDich.exe`. Cài im lặng thì tắt luôn, không hỏi.
3. Xóa `resources` của bản cũ rồi chép bản mới. Không đụng tới sổ giao dịch.
4. Tạo `Go cai dat.exe`, lối tắt "Sổ giao dịch" ở Start Menu và màn hình chính, và mục trong danh sách ứng dụng của Windows (`HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\SoGiaoDich`).

Trình gỡ xóa phần mềm, `%APPDATA%\SoGiaoDich`, lối tắt và mục tự chạy cùng Windows. Sổ giao dịch được giữ lại.

## Lịch nghỉ giao dịch, mỗi năm thêm một lần

`server/core/lich-nghi.json` ghi ngày HOSE và HNX nghỉ lễ, đang có năm 2026 và 2027. Ngày tiền và cổ phiếu về, giờ mở cửa và bản tin tự động đều tính theo đây. Tháng 12 hằng năm hai sở công bố lịch năm sau: thêm năm đó vào file, kèm link thông báo, rồi chạy kiểm tra và ra bản mới. Năm nào thiếu thì trước hai tuần phần mềm báo ở mục Cần xử lý, trong bản tin và bằng một thông báo, và chỉ tính được các ngày lễ dương lịch cố định.

## Muốn đóng gói lại

1. Tăng số phiên bản ở `VERSION` trong `server/app.py`, `version` trong `desktop/package.json` và trong script bộ cài.
2. Ghép Electron, `desktop/`, `server/` và Python đã lược theo đúng cây thư mục ở trên, trong `stage/`. Bỏ ra `desktop/bo-cai/`, và các phần chỉ dành cho bản web: `server/cloud/`, `server/quan_tri.py`, `server/web/tai-khoan*`.
3. Viết lại script NSIS theo các bước ở trên. Giữ nguyên khóa `SoGiaoDich`, thư mục cài và tên file chạy để bản mới cài đè được lên bản cũ. Mã nhận dạng `SoGiaoDich.App` trong `main.js` cũng phải giữ, Windows cần nó để hiện thông báo.
