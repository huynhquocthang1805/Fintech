# Hai script bộ cài đã khôi phục

File `.nsi` gốc của bộ cài Windows 2.5.0 không còn. Hai file ở đây được đọc ngược từ chính bộ cài, không chạy nó:

| File | Làm gì |
| --- | --- |
| `nsis-cai-dat.nsi` | Cài vào `%LOCALAPPDATA%\Programs\SoGiaoDich`, thay `resources`, tạo lối tắt và khóa gỡ cài đặt |
| `nsis-go-cai-dat.nsi` | Gỡ phần mềm, cài đặt cửa sổ ở `%APPDATA%\SoGiaoDich`, lối tắt và mục tự chạy. Không đụng tới sổ |

Dùng để xem lại từng bước khi viết script mới. Đừng biên dịch thẳng: tên hàm là tên đặt lại, các dòng có `!!!!` là chỗ không đọc ra đúng lệnh, và danh sách file dài là nội dung của bản 2.5.0. Các bước viết gọn có trong [docs/dong-goi.md](../../docs/dong-goi.md).
