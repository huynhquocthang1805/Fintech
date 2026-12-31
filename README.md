# Sổ giao dịch

Phần mềm Windows để ghi và theo dõi giao dịch cổ phiếu Việt Nam và crypto: danh mục, lịch sử, cảnh báo giá, luyện tập bằng tiền ảo, bot học máy, phòng họp thị trường và tin tức. Phần mềm gồm một máy chủ Python chạy ngay trên máy người dùng và một cửa sổ Electron mở trang của máy chủ đó.

Mã nguồn ở đây lấy nguyên vẹn từ bộ cài bản 2.5.0.

## Các thư mục

| Đường dẫn | Nội dung |
| --- | --- |
| `server/app.py` | Máy chủ: danh sách API, khởi động, việc chạy nền |
| `server/core/` | Sổ lệnh, giá, tin tức, cảnh báo, sao lưu, kết nối AI |
| `server/core/ml/` | Mô hình dự báo đã huấn luyện và phần chạy mô hình. Chưa có mã huấn luyện |
| `server/web/` | Giao diện bằng HTML, CSS, JavaScript, sửa xong tải lại trang là thấy |
| `desktop/` | Cửa sổ Windows bằng Electron |
| `tests/` | Bài kiểm tra và lệnh chạy trên dữ liệu thử |
| `docs/dong-goi.md` | Bộ cài Windows được đóng gói ra sao |

## Chạy trên dữ liệu thử

Cần Python 3.12. Mở PowerShell ở thư mục gốc của repo:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python tests\run_safe.py
```

Lệnh cuối in ra địa chỉ để mở trong trình duyệt. Sổ và bản sao lưu nằm trong một thư mục tạm mới, bấm Ctrl+C là dừng và xóa hết.

> **Đừng chạy thẳng `server/app.py`.** Khi chưa đặt hai biến `SO_GIAO_DICH_DATA` và `SO_GIAO_DICH_SAO_LUU`, máy chủ mở sổ thật trong thư mục `SoGiaoDich` của người dùng và ghi bản sao lưu vào OneDrive. `run_safe.py` đặt sẵn hai biến này và dừng ngay nếu sổ nằm ngoài thư mục tạm.

## Kiểm tra

```powershell
.venv\Scripts\python -m unittest discover -s tests
```

Mất vài giây, không cần internet và không đụng tới sổ thật.
