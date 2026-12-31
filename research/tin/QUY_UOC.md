# Quy ước gán nhãn tiêu đề của T - Trading

Chốt trước khi đọc bộ quy tắc và trước khi gán nhãn. Chỉ đọc tiêu đề, không dùng diễn biến giá về sau, mô tả, nội dung bài hoặc điểm của ứng dụng.

- **+** có kết quả hoặc tín hiệu thuận lợi rõ cho doanh nghiệp, nhà đầu tư hoặc thị trường được nhắc đến. Giảm lỗ, thoát lỗ, vượt kế hoạch và đà tăng giá thuộc nhóm này.
- **−** có diễn biến bất lợi rõ, kể cả lãi giảm, hụt kế hoạch, bị phạt, bán ròng và cảnh báo rủi ro cụ thể.
- **0** là thông tin thủ tục, số tuyệt đối thiếu mốc đánh giá, dự định chưa có kết quả, câu hỏi mở hoặc hai chiều ngang nhau. Nếu một vế là kết quả chính và vế kia chỉ giải thích, lấy kết quả chính. Với câu hỏi chứa sự kiện đã xảy ra, chấm sự kiện. Phủ định chỉ đảo ý trong phạm vi của nó. Không tự suy diễn tác động của lãi suất, tỷ giá, giá hàng hóa lên cổ phiếu khác.
- Ghi riêng các mã cổ phiếu Việt Nam được nêu trực tiếp hoặc nhận ra chắc chắn từ tên doanh nghiệp. Không suy từ ngành hoặc tên người. Chỉ đo trong tập mã có đối chiếu, không chấm mã chỉ số, tiền tệ hay chữ viết tắt chung. Đánh giá theo từng cặp tiêu đề và mã.

Lấy ít nhất 600 tiêu đề khác nhau từ các nguồn ứng dụng đọc, sắp theo thời gian. Gán lần thứ hai cho 100 tiêu đề xáo thứ tự, không hiện nhãn trước. Dùng nhãn lần đầu, báo tỷ lệ trùng và kappa. Cả hai lượt do cùng một trợ lý AI thực hiện, không đo đồng thuận giữa hai người độc lập.

Dành 60% cũ để xem lỗi và phát triển, 40% mới nhất chỉ đánh giá một lần sau khi cố định ứng viên. So sánh accuracy và macro F1 ba lớp, chọn bằng macro F1. Tính khoảng 95% cho chênh lệch bằng bootstrap ghép cặp theo ngày. Nếu không tách được khỏi 0, ưu tiên giải pháp đơn giản hơn. Chỉ đưa liên kết, ngày, nhãn và mã tái lập lên Git, không đưa tiêu đề hay nội dung bài.
