# Sắc thái tiêu đề trong T - Trading

Giữ **luật mới** cho sắc thái, giữ **cách gắn mã cũ** trong ứng dụng. Trên 240 tiêu đề mới nhất, luật mới chấm đúng 170, luật cũ đúng 151. Mô hình kết hợp đúng 167, chênh lệch với luật mới chưa rõ. Phần mềm không phải nạp thêm trọng số hay thư viện.

## Cách làm

Đã chốt [quy ước](QUY_UOC.md) ở `ff556e6` trước khi xem bộ chấm. Đọc và gán nhãn theo nghĩa từng tiêu đề. Không dùng bộ chấm làm nhãn, không dùng nội dung bài. Một trợ lý AI gán lại 100 tiêu đề lấy mẫu ngẫu nhiên và xáo thứ tự (seed 330), không hiện nhãn lần đầu. Trùng 98/100, Cohen κ = 0,9687. Cùng một trợ lý và ngữ cảnh hội thoại có thể làm mức trùng cao hơn thực tế. Chưa có hai người Việt chấm độc lập.

Mỗi tháng từ 11/2025 đến 06/2026 lấy 52 tin chứng khoán VnEconomy từ kho VNDirect và 8 công bố HOSE, HNX, UPCoM. Chọn ngẫu nhiên trong tối đa 500 bản ghi mới nhất mỗi nhóm và tháng, bỏ các loại công bố mà phòng tin bỏ qua. Bổ sung 120 tin RSS cuối tháng 12/2026 và đầu 01/2027 gồm 50 CafeF, 15 mỗi nguồn VnExpress, Vietstock, Vietnambiz, VnEconomy và 10 Người Quan Sát. Dùng các nguồn đã có trong `core/info.py` và `core/newsroom.py`. Kho VNDirect cho phép xem lại tin đã rời RSS. Có 600 liên kết và 600 tiêu đề khác nhau.

- Phát triển trên 360 tin tới 29/04/2026. Trong số này, 240 tin đầu huấn luyện, 120 tin sau kiểm tra khi phát triển. Các lần xem lỗi trên nhóm này khiến điểm phát triển không phải ước lượng ngoài mẫu.
- Chốt ứng viên ở `19d058e`. Đánh giá **một lần** trên 240 tin từ 19/05/2026 tới 01/01/2027, thuộc 32 ngày có tin. Chỉ dùng nhãn đợt đầu. 65 tiêu cực, 120 trung tính và 55 tích cực.
- Mô hình NumPy dùng TF-IDF đơn từ và cặp liền nhau, nhị phân, chuẩn hóa L2, bỏ đặc trưng chỉ xuất hiện một lần. Học từ vựng, IDF và hồi quy logistic đa lớp chỉ từ 360 tin cũ. Bản phối cho luật trọng số 65% khi điểm tuyệt đối từ 0,30, còn lại 25%. Không huấn luyện bằng tiêu đề mới.
- Bootstrap 10.000 lần theo ngày, lấy có hoàn lại cùng các ngày cho mọi ứng viên. Khoảng dưới đây là phân vị 2,5% và 97,5%. Dữ liệu lệch về một báo, một nửa tập cuối tập trung trong vài ngày RSS và có thay đổi nguồn. Khoảng chỉ phản ánh biến thiên giữa các ngày đã lấy mẫu, không bao gồm sai số nhãn hay rủi ro đổi nguồn. Đây là sắc thái của tiêu đề, không đo lợi suất. Ứng dụng có thể dùng thêm mô tả RSS với trọng số 0,4.

## Kết quả trên 240 tin mới

| Cách chấm | Đúng | Accuracy và khoảng 95% | Macro F1 và khoảng 95% |
|---|---:|---:|---:|
| Luật cũ tại `513af2c` | 151 | 0,629 [0,569–0,674] | 0,583 [0,524–0,622] |
| Luật mới | 170 | 0,708 [0,642–0,760] | 0,685 [0,616–0,737] |
| TF-IDF và logistic | 143 | 0,596 [0,533–0,672] | 0,537 [0,465–0,626] |
| Kết hợp | 167 | 0,696 [0,626–0,752] | 0,674 [0,607–0,728] |

Luật mới hơn luật cũ 7,92 điểm phần trăm accuracy [4,35–12,20] và 0,103 macro F1 [0,061–0,151]. Khoảng cho macro F1 của bản phối trừ luật mới là [−0,030 tới 0,012]. Giữ luật đơn giản hơn. Trong 70 lỗi còn lại của luật mới, 25 tin xấu và 20 tin tốt bị chấm trung tính. Số câu hỏi đúng giảm từ 12 xuống 11 trên 15, số câu phủ định đúng giữ nguyên 13/15. Không đủ dữ liệu để khẳng định hai nhóm này tiến bộ.

Không có nguyên cụm “giảm lỗ”, “thoát lỗ”, “lãi giảm” trong tập cuối. Trong 10 ví dụ tự đặt ở `compare.py`, luật cũ đúng 6 và luật mới đúng 10. Hai cụm đầu đã đúng trước đó, “lãi giảm” chuyển từ trung tính sang tiêu cực. Luật cũ bỏ sót “không còn lỗ”, hiểu ngược “lợi nhuận không tăng” và coi câu hỏi giả định về tăng giá là tin tốt. Ví dụ tự đặt không cộng vào kết quả 600 tin.

## Mã cổ phiếu

Đánh giá từng cặp tiêu đề và mã, giả định cùng danh sách theo dõi gồm hợp các mã có nhãn và nhóm dễ trùng từ thường trong `info.TWIN`. Đây là phép thử nhận dạng khi đã biết tập mã, không phải kiểm tra tải danh sách niêm yết hay mã do sở giao dịch gửi kèm. Khi xuất nhãn đã khôi phục chữ số bị cắt của C47, TV2, F88, TV3 theo ghi chép gốc trước lúc chấm tập cuối.

| Cách gắn | Đúng | Gắn nhầm | Bỏ sót | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| Hiện tại | 42 | 0 | 21 | 1,000 | 0,667 | 0,800 |
| Thử thêm tên doanh nghiệp và ngữ cảnh | 50 | 1 | 13 | 0,980 | 0,794 | 0,877 |

Khoảng chênh F1 [−0,021 tới 0,207] còn chứa 0. Bản thử dễ nhận tên doanh nghiệp hơn nhưng phát sinh một cặp sai. Để riêng trong `tag_trial.py`, không đổi cảnh báo của người dùng.

## Chạy lại trên Windows

Cần Git có lịch sử đến `513af2c`, Python 3.12, NumPy và mạng khi tải. Từ gốc repo chạy

```powershell
$cache = Join-Path $env:TEMP "tt-news-titles.json"
python -X utf8 research/tin/fetch.py $cache
python -X utf8 research/tin/compare.py $cache
python -X utf8 research/tin/compare.py $cache --final
```

Lệnh cuối tái lập bảng đánh giá. Không dùng tập này để chỉnh thêm luật rồi báo điểm như lần đầu. Tệp `labels.tsv` lưu ngày, mã tin nếu có, URL, 16 ký tự đầu SHA-256 của tiêu đề đã chuẩn hóa, nhãn chính, mã cổ phiếu và nhãn lặp (`.` nếu không có). Đã tải lại và khớp 600/600 ngày 01/01/2027. Nếu báo sửa hoặc rút bài, chương trình báo thiếu thay vì chấm trên mẫu khác. Không đưa tệp bộ nhớ đệm lên Git.
