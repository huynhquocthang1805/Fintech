"""Bản web: nhiều người dùng chung một máy chủ, mỗi người một tài khoản và một sổ riêng.

Chỉ chạy khi mở bằng python server/app.py --server, bản trên máy cá nhân không nạp gói này.

conf      đọc cài đặt từ biến môi trường, thiếu là dừng
accounts  tài khoản, phiên đăng nhập, mã đặt lại mật khẩu, nhật ký quản trị
house     phần chung và sổ của từng người đang mở
gate      cửa vào: mọi yêu cầu HTTP đi qua đây, đường nào chưa xếp loại thì không ai vào được
jobs      việc nền chạy cho mọi người
keep      sao lưu mỗi ngày và khôi phục
net       chỉ cho AI nối tới địa chỉ công khai
sealed    mã hóa khóa AI bằng khóa bí mật của máy chủ
limits    đếm số lần để chặn thử mật khẩu và gọi quá nhiều
post      đưa mã đặt lại mật khẩu tới người dùng
quiet     nhật ký lỗi không kèm nội dung sổ
serve     ghép tất cả lại và chạy
health    báo cho quản trị viên biết máy chủ có khỏe không

Việc làm ngay trên máy chủ như tạo quản trị viên đầu tiên và khôi phục thì nằm ở server/quan_tri.py.
"""
