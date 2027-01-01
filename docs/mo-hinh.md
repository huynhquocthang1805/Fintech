# Các mô hình dự báo: đo lại từ đầu

Đo ngày 1/1/2027 cho phần mềm bản 2.5.0, theo luật viết trước trong [PROTOCOL.md](../research/PROTOCOL.md). Mọi mô hình được học lại từng năm, chỉ bằng dữ liệu của quá khứ, rồi mua bán thử từ 2015 đến 2025. Số lãi đã trừ phí, thuế và trượt giá. Năm 2026 còn để dành nguyên vẹn, dùng đúng một lần ở bước 2.

## Kết luận

| Phần | Phần mềm ghi | Đo lại | Mốc đơn giản tốt nhất | Ý tưởng rẻ tốt nhất | Đề nghị |
| --- | --- | --- | --- | --- | --- |
| 1. Xếp hạng 20 phiên | Top 10 lãi 20,3% mỗi năm, sụt 64%. IC 0,145 | Top 10 lãi 25,3%, sụt 47%. IC 0,154. Nhóm 10% đầu bảng hơn mua đều mọi mã 16,7% mỗi năm [9,9, 23,5] | Gần đỉnh 52 tuần và ít dao động: lãi 14,3%, sụt 32%, IC 0,111 | Bản gọn, là một transformer nhỏ cộng nửa nửa với mốc đơn giản: lãi 22,0%, sụt 38%, IC 0,146 | **Thay** bằng bản gọn |
| 2. Điểm nến 5 phiên | IC 0,086. Giao dịch riêng lãi 7% | IC 0,104 trên cùng nhóm mã. Giao dịch riêng lãi 9,5%. Chờ điểm nến rồi mới mua thì kém mua ngay 1,1% mỗi năm [0,1, 2,0] | Hồi quy tuyến tính: giao dịch riêng lỗ 3,3% | Cộng một ít điểm nến vào bảng xếp hạng: −0,2% [−1,1, +0,7] | **Bỏ** khỏi lời khuyên mua bán |
| 3. Khoảng giá | Không ghi | Sai số ít hơn mốc 1,0% với cổ phiếu, 3,8% với VN-Index, 2,6% với crypto | Biến động 60 phiên | VN-Index chỉ học từ 2009: sai số giảm thêm 2,3% [−1,7, +5,6] | **Giữ** |
| 4a. Xác suất VN-Index tăng | Kỹ năng của từng ghế gần bằng 0 | Hơn người chỉ nói tỷ lệ trung bình 0,3% [−0,7, +1,3] | Tỷ lệ tăng trung bình | Không có | **Bỏ**, hoặc chỉ nói tỷ lệ trung bình |
| 4b. Biến động sắp tới | Không ghi | Sai số ít hơn mốc 12,0% [−0,1, 24,1] | Trung bình lũy thừa: ít hơn 16,2% [5,3, 27,1] | Như bên trái | **Thay** bằng trung bình lũy thừa, bỏ mô hình Markov |
| 5a. VN-Index dưới MA200 thì giữ một nửa | Lãi 16,6%, sụt 45% | Lãi 22,7%, sụt 30% | Lúc nào cũng giữ 82%: lãi 21,7%, sụt 40% | Đợi 5 phiên rồi mới đổi: lãi 23,1%, sụt 30% | **Giữ**, nhưng nói rõ là chưa chứng minh được |
| 5b. Dừng lỗ 2,5 ATR, kéo theo 4 ATR | Không ghi | Lãi 21,2%, sụt 41% | Lúc nào cũng giữ 88%: lãi 23,1%, sụt 43% | Chia tiền ngược với ATR, không dừng lỗ: lãi 21,1%, sụt 35% | **Bỏ** như một cách tăng lãi |

Số phần mềm ghi ở phần 1 đã cắt còn 2015 đến 2025 cho cùng kỳ. Gồm cả 2026 thì là 18,4%. Riêng dòng 5a là số gốc của cả 2015 đến 2026.

- **Bảng xếp hạng có ích thật.** Nó hơn việc mua đều mọi mã ở 10 trên 11 năm. Đây là phần duy nhất trong phần mềm có lợi thế lớn hơn phí.
- **Một quy tắc chỉ có hai yếu tố đã làm được khoảng hai phần ba việc đó** và sụt ít hơn hẳn. Phần hơn của mô hình so với quy tắc này là 5,1% mỗi năm [−0,5, +10,5], tức là có thể có mà chưa chắc.
- **Có một bản gọn hơn nhiều mà lãi ngang và đỡ sụt.** Nó gồm một transformer nhỏ bằng một phần tư và quy tắc hai yếu tố ở trên, mỗi bên một nửa, không cần ba cây. Nhóm 10% đầu bảng lãi chênh −0,9% mỗi năm [−4,5, +2,9] so với thiết kế hiện tại, sụt 40% thay vì 48%.
- **Không bản phức tạp hơn nào thắng thiết kế hiện tại.** Cây lớn gấp bốn cho kết quả kém hơn. Chưa có gì đáng để huấn luyện nặng.
- **Đừng đọc các số lãi như lời hứa.** Bỏ riêng 2020 và 2021 thì Top 10 lãi 15,8% mỗi năm thay vì 25,3%. Với bản gọn là 15,2% thay vì 22,0%.

## Cách đọc các con số

| Chữ | Nghĩa |
| --- | --- |
| Top 10 | Mua đều 10 mã đứng đầu, đổi mỗi 20 phiên. Chạy đủ 20 ngày bắt đầu khác nhau rồi lấy trung bình |
| Nhóm 10% | Như trên nhưng mua 10% số mã đứng đầu, khoảng 17 mã. Ít may rủi hơn Top 10 nên là số dùng để quyết định ở phần 1 |
| Mọi mã | Mua đều mọi mã đủ thanh khoản, khoảng 170 mã mỗi phiên |
| IC | Thứ hạng dự báo khớp thứ hạng thật tới đâu. 0 là đoán bừa, 1 là đúng hết. Với cổ phiếu, 0,05 đã là có ích |
| Sụt | Mức giảm sâu nhất từ đỉnh xuống đáy trong cả kỳ |
| Sharpe | Lãi chia cho mức dao động, càng cao càng êm |
| [a, b] | Khoảng tin cậy 90%. Khoảng có chứa số 0 nghĩa là chưa biết có hơn thật hay không |
| Xác suất do may | Khả năng thấy được kết quả như vậy khi thật ra không hơn gì. "Đã trừ số lần thử" là tính cả việc đã thử nhiều bản rồi chọn bản đẹp nhất |

## 1. Xếp hạng 20 phiên

Thiết kế hiện tại gộp bảy thành phần: ba đầu ra của một transformer, hai cây LightGBM học cổ phiếu Việt Nam, một cây CatBoost học cả hai nước và một cây chỉ học cổ phiếu Trung Quốc. Trọng số đi kèm phần mềm đã học tới 29/12/2026 nên không dùng để chấm quá khứ được. Báo cáo này học lại sáu thành phần đầu cho từng năm, chỉ bằng cổ phiếu Việt Nam, và thử riêng cây Trung Quốc.

| Bản | IC | Nhóm 10% hơn mọi mã, mỗi năm | Top 10 lãi | Sharpe | Sụt |
| --- | --- | --- | --- | --- | --- |
| **Thiết kế hiện tại, học lại** | 0,154 | +16,7% [9,9, 23,5] | 25,3% | 1,13 | −47% |
| Riêng transformer của thiết kế hiện tại | 0,142 | +16,5% [10,1, 22,8] | 23,2% | 0,99 | −49% |
| Riêng ba cây | 0,141 | +13,3% [6,3, 20,5] | 20,7% | 1,03 | −51% |
| Thiết kế hiện tại cộng nửa nửa với mốc đơn giản | 0,141 | +14,8% [6,7, 23,4] | 20,9% | 1,17 | −36% |
| Riêng transformer nhỏ | 0,150 | +17,4% [10,8, 24,0] | 24,3% | 1,05 | −51% |
| Thiết kế hiện tại, thay bằng transformer nhỏ | 0,155 | +16,7% [9,7, 23,6] | 24,4% | 1,11 | −50% |
| **Bản gọn: transformer nhỏ cộng nửa nửa với mốc đơn giản** | 0,146 | +15,8% [7,7, 24,4] | 22,0% | 1,21 | −38% |
| **Mốc đơn giản: gần đỉnh và ít dao động** | 0,111 | +11,6% [2,7, 20,4] | 14,3% | 1,02 | −32% |
| Hồi quy tuyến tính, 66 đặc trưng | 0,120 | +7,8% [0,8, 15,1] | 12,3% | 0,75 | −46% |
| Điểm kỹ thuật của phần mềm | 0,056 | +4,2% [−2,3, 10,3] | 8,1% | 0,44 | −63% |
| Đà 12 tháng | 0,035 | −9,9% [−17,4, −2,5] | −8,7% | −0,19 | −80% |
| Đảo chiều 5 phiên | −0,018 | −29,6% [−35,1, −24,4] | −27,1% | −0,93 | −97% |
| Mua đều mọi mã | 0 | 0 | 3,6% | 0,27 | −64% |

Mốc đơn giản chỉ cộng hai thứ hạng: giá đang gần đỉnh 52 tuần tới đâu, và 60 phiên qua dao động ít tới đâu. Transformer nhỏ có 48.115 tham số thay vì 210.931: bề rộng 32 thay vì 64, một lớp đọc giá thay vì hai. Nó được học đúng như bản thường, cũng lấy trung bình ba hạt giống.

Ngày bắt đầu khác nhau làm lãi của Top 10 theo thiết kế hiện tại chạy từ 17% tới 36% mỗi năm, theo bản gọn từ 18% tới 28%, nên một người chỉ đi theo một lịch có thể gặp con số khác hẳn mức trung bình.

### Lãi từng năm của Top 10, %

| | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Phần mềm ghi | 17 | −3 | 48 | −9 | 8 | 67 | 112 | −30 | 23 | 31 | 16 |
| Đo lại thiết kế hiện tại | 27 | 13 | 47 | 8 | 13 | 54 | 108 | −9 | 13 | 23 | 19 |
| Bản gọn | 29 | 9 | 63 | 0 | 9 | 31 | 92 | 2 | 3 | 18 | 18 |
| Mốc đơn giản | 23 | 10 | 77 | −2 | 10 | 13 | 44 | −11 | −6 | 13 | 11 |
| Mọi mã, phần mềm ghi | −10 | −13 | 30 | −17 | −3 | 36 | 94 | −51 | 26 | 7 | 9 |
| Mọi mã, đo lại | −9 | −8 | 28 | −17 | −2 | 33 | 93 | −54 | 27 | 5 | 8 |

### Vì sao khác số phần mềm ghi

Chấm cùng bản học lại theo nhiều luật khác nhau:

| Luật chấm | Top 10 | Mọi mã |
| --- | --- | --- |
| Theo luật đo của báo cáo này | 25,3% | 3,6% |
| Phí gộp 0,6% mỗi vòng, không xét giá trần sàn | 28,8% | 4,7% |
| Mua cả mã từ 1 tỷ đồng mỗi phiên | 29,8% | 7,0% |
| Cả hai điều trên, trên danh sách mã của phần mềm | 35,0% | 8,6% |
| Trượt giá thêm 0,2% mỗi chiều | 20,9% | 2,8% |
| **Số phần mềm ghi** | 20,3% | 4,1% |

- Rổ mọi mã khớp số đã ghi ở từng năm, tính chung chỉ thấp hơn 0,8% mỗi năm [−0,4, +2,0]. Vậy dữ liệu và cách mô phỏng khớp nhau.
- Số đo lại cao hơn không phải vì luật dễ hơn. Chấm theo luật dễ của phần mềm thì nó còn cao hơn nữa.
- Chênh 4,0% mỗi năm [−1,2, +9,2] giữa hai đường Top 10 vẫn nằm trong khoảng may rủi của hai lần học khác nhau. Hai đường đi cùng chiều, tương quan từng tuần 0,93.
- Bản học lại chọn mã ít dao động hơn: thị trường đổi 1% thì nó đổi 0,81%, còn bản đã ghi đổi 0,93%. Vì vậy nó đỡ lỗ hơn ở 2016, 2018, 2022, tăng ít hơn ở 2020, 2023, 2024, và sụt 47% thay vì 64%.
- Cây học cổ phiếu Trung Quốc không phải là nguyên nhân. Cộng thêm nó vào thì Top 10 lãi 25,8% thay vì 25,3%.
- Còn hai khác biệt không kiểm tra được: transformer của phần mềm học trước bằng cổ phiếu Trung Quốc, và không ai ghi lại nó được học lại bao lâu một lần.

### Chọn bản nào

Luật viết trước có hai điều. Bản phức tạp phải hơn thật so với mốc đơn giản, nếu không thì bỏ. Bản mới được thay bản cũ khi hơn thật, hoặc khi ngang nhau mà đơn giản hơn.

| So với mốc đơn giản | Hơn bao nhiêu mỗi năm | Xác suất do may, xét riêng | Đã trừ số lần thử |
| --- | --- | --- | --- |
| Thiết kế hiện tại, nhóm 10% (số quyết định) | +5,1% [−0,5, +10,5] | 6% | 40% |
| Thiết kế hiện tại, Top 10 | +9,1% [+2,3, +16,1] | 2% | 14% |
| Bản gọn, nhóm 10% (số quyết định) | +4,2% [+0,9, +7,5] | 2% | 16% |
| Bản gọn, Top 10 | +6,5% [+2,5, +10,6] | 1% | 6% |

Ngưỡng để gọi là hơn thật là 10%. Đọc đúng từng chữ thì **chưa bản nào đạt** ở số quyết định, bản gọn chỉ đạt ở Top 10. Về xếp hạng thì cả hai hơn mốc chắc chắn: IC cao hơn 0,043 và 0,035, xác suất do may dưới 0,1% sau khi đã trừ số lần thử.

| So với thiết kế hiện tại | Nhóm 10%, lãi mỗi năm | Top 10, lãi mỗi năm | Nhóm 10% sụt |
| --- | --- | --- | --- |
| Riêng transformer nhỏ | +0,8% [−1,5, +3,0] | −0,8% [−3,5, +1,8] | 50% so với 48% |
| Bản gọn | −0,9% [−4,5, +2,9] | −2,6% [−7,2, +2,0] | 40% so với 48% |
| Mốc đơn giản | −5,1% [−10,5, +0,5] | −9,1% [−16,1, −2,3] | 35% so với 48% |

**Đề nghị dùng bản gọn**, vì ba lẽ:

- Lãi ngang thiết kế hiện tại trong phạm vi sai số, mà sụt nhẹ hơn 8 đến 9 điểm.
- Chỉ cần một mạng nhỏ và một phép cộng hai thứ hạng, không cần LightGBM và CatBoost.
- Phần hơn so với mốc đơn giản ổn định hơn qua các năm. Bỏ 2020 và 2021 thì nó vẫn hơn 2,7% mỗi năm [−0,7, +6,2], thiết kế hiện tại chỉ hơn 1,9% [−3,6, +7,1].

Bằng chứng ngược lại cũng cần nhớ. Bản gọn được nghĩ ra sau khi đã thấy kết quả của các bản khác. Nó hơn mọi mã ở 8 trên 11 năm, thiết kế hiện tại ở 10 trên 11 năm, và ba năm nó thua là 2020, 2021, 2023, lúc hầu hết các mã cùng tăng mạnh. Ai coi lãi quan trọng hơn sụt thì nên dùng riêng transformer nhỏ.

### Những thứ đã thử mà không hơn

| Ý tưởng | Kết quả so với bản hiện tại |
| --- | --- |
| Cây lớn gấp bốn | Kém cả cây thường: IC 0,133 so với 0,141, sụt 58% |
| Cây học thẳng thứ tự | IC còn 0,077, Top 10 kém 4,8% mỗi năm [0,2, 9,6] |
| Học 6 năm gần nhất, hoặc cho năm gần nặng hơn | Sụt sâu hơn hẳn, 63 đến 68% |
| Nhãn 60 phiên, nhãn chia theo dao động | Không hơn |
| Cây bỏ các biến chung của thị trường | IC giảm từ 0,141 xuống 0,131 |
| Chỉ học mã còn niêm yết | Gần như nhau: hơn mọi mã 12,6% so với 13,1% |
| Thêm cây học cổ phiếu Trung Quốc đi kèm | Nhóm 10% +1,2% mỗi năm [+0,1, +2,3], Top 10 +0,3% [−1,1, +1,8]. Cây này đã học tới 2026 nên số có thể đẹp hơn thật |
| Transformer không thấy các biến chung của thị trường, một hạt giống | Y hệt bản thường cùng hạt giống: chênh 0,0% mỗi năm [−0,2, +0,2] khi gộp với cây |
| Gộp nhiều mạng transformer hơn | Hơn mọi mã 14,7% với một mạng, 16,1% với hai, 16,5% với ba. Phần tăng nhỏ dần |
| Khối ngoại mua ròng 5 và 20 phiên | Không thêm được gì |
| Giữ 40 hoặc 60 phiên | Kém 1,4% và 2,7% mỗi năm |
| Đổi danh mục mỗi 10 phiên | +0,5% [−1,1, +2,0], nhưng mua bán nhiều gấp rưỡi |
| Bỏ một phần ba số mã dao động mạnh nhất | +0,6% [−1,1, +2,3], sụt 45% |
| **Chỉ bán khi mã rớt khỏi 30% đầu bảng** | Lãi như nhau, −0,2% [−2,2, +1,8], mà **mua bán ít đi gần một nửa**: 4,8 thay vì 8,5 vòng mỗi năm. Nếu trượt giá thật cao hơn 0,4% mỗi chiều thì hơn 2,8% [+0,8, +4,8]. Với bản gọn: −0,8% [−3,3, +1,6], 3,3 thay vì 7,3 vòng |

**Đề nghị:** dùng bản gọn, học lại chỉ bằng cổ phiếu Việt Nam. Bỏ ba cây, và bỏ cây Trung Quốc vì phần hơn của nó không rõ và không thể kiểm tra lại. Dùng cách "chỉ bán khi rớt khỏi 30% đầu" khi đưa vào phần mềm, vì người dùng đỡ phải mua bán mà kết quả không kém.

## 2. Điểm nến 5 phiên

Điểm nến xếp hạng đúng thật, nhưng lợi thế nhỏ hơn phí nên không dùng để mua bán được.

| | Phần mềm ghi | Đo lại |
| --- | --- | --- |
| IC 5 phiên | 0,086 cho 2013 đến 2026, 0,095 nếu chỉ tính 2015 đến 2025 | 0,104 trên cùng nhóm 204 mã, 0,130 [0,121, 0,138] trên mọi mã từ 1 tỷ đồng mỗi phiên |
| Giao dịch riêng, trước phí | 43,9% mỗi năm | 51,4% |
| Giao dịch riêng, sau phí | 7% | 9,5%, hơn mọi mã 5,5% [−1,2, +12,1] |
| Chờ điểm nến trên 70 rồi mới mua mã đầu bảng | Phần mềm khuyên làm vậy | Kém mua ngay 1,1% mỗi năm [0,1, 2,0] với Top 10, kém 0,7% [−0,2, +1,6] với nhóm 10% |

- Danh mục theo điểm nến phải thay toàn bộ khoảng 36 lần mỗi năm, phí và thuế lấy đi 42 điểm phần trăm lãi.
- Chờ điểm nến vẫn đỡ hơn chờ ngẫu nhiên, vốn kém mua ngay 3,2%. Vậy điểm nến có thông tin, chỉ là không bù được cái giá của việc đứng ngoài.
- Cộng điểm nến vào bảng xếp hạng càng nhiều thì lãi càng giảm.

**Đề nghị:** bỏ câu "chờ điểm nến lên trên 70 thì có lợi hơn" trong `nen.py`. Nếu vẫn hiện điểm nến thì coi nó là con số mô tả.

## 3. Khoảng giá

Số đo là sai số phân vị chia cho sai số của mốc, tức là lấy biến động 60 phiên làm độ rộng. Nhỏ hơn 1 là tốt hơn mốc.

| Nhóm | Bản hiện tại | Ý tưởng rẻ tốt nhất | Khoảng 8 trên 10 trúng thật |
| --- | --- | --- | --- |
| Cổ phiếu | 0,990 [0,987, 0,993] | Giảm sai số thêm 0,3% [−0,1, +0,6] | 81% ở mọi tầm nhìn và mọi mức biến động |
| VN-Index | 0,962 [0,942, 0,984] | Chỉ học từ 2009: giảm thêm 2,3% [−1,7, +5,6] | 88% ở 20 phiên, tức là khoảng hơi rộng |
| Crypto, 2020 đến 2025 | 0,974 [0,953, 0,995] | Không cách nào hơn | 80% |

**Đề nghị: giữ.** Bản hiện tại hơn mốc thật nhưng ít. Khoảng của VN-Index đang rộng hơn mức đã nói, khi học lại nên lấy dữ liệu từ 2009.

## 4. Trạng thái thị trường

### Xác suất VN-Index tăng sau 20 phiên

Từ 2015 đến 2025, VN-Index cao hơn sau 20 phiên ở 62% số phiên. Mốc là người chỉ nói tỷ lệ tăng trung bình từ 2008 tới lúc đó.

| Bản | Hơn mốc theo điểm Brier |
| --- | --- |
| Phòng họp thị trường (bản hiện tại) | +0,3% [−0,7, +1,3] |
| Điểm xu hướng năm bậc (bản hiện tại) | +0,2% [−0,8, +1,2] |
| Hồi quy logistic ít biến | −1,0% [−2,9, +0,9] |
| Đà 60 phiên dương hay âm | −3,2% [−4,9, −1,4] |
| Trên hay dưới MA200 | −3,3% [−6,1, −0,5] |

Không bản nào đoán tốt hơn việc chỉ nói tỷ lệ trung bình. Ghế "tiền lệ" luôn nhận hệ số âm, tức là lịch sử giống nhất lại báo ngược, và phần mềm đang cho nó trọng số 0. Ghế tin tức và ghế dòng tiền không có lịch sử đủ dài nên chưa đo được.

### Mức biến động 20 phiên tới

| Bản | Sai số ít hơn mốc biến động 60 phiên |
| --- | --- |
| Hồi quy HAR và độ phân tán (bản hiện tại) | 12,0% [−0,1, +24,1] |
| Trung bình lũy thừa, chỉ một biến | 16,2% [+5,3, +27,1] |
| Mô hình Markov ẩn một mình | Nhiều hơn 11% |
| Bản hiện tại cộng mô hình Markov ẩn | 11,8%, tức là không thêm được gì |

**Đề nghị:** bỏ các con số xác suất tăng giảm, hoặc chỉ nói tỷ lệ trung bình và nói rõ là không đoán được. Bỏ mô hình Markov ẩn. Dự báo biến động bằng trung bình lũy thừa, vì nó ngang hoặc hơn bản hiện tại mà đơn giản hơn nhiều.

## 5. Nên giữ bao nhiêu

Giữ ít cổ phiếu hơn thì lúc nào cũng sụt ít hơn. Vì vậy mỗi quy tắc được so với việc lúc nào cũng giữ đúng bằng lượng cổ phiếu trung bình của nó. Không hơn được cách đó thì quy tắc chỉ là một cách giữ thêm tiền mặt.

### Trên Top 10 của thiết kế hiện tại, 2015 đến 2025

| Quy tắc | Lãi | Sharpe | Sụt | Giữ bằng đúng lượng đó thì |
| --- | --- | --- | --- | --- |
| Mua đủ | 25,3% | 1,13 | −47% | |
| **VN-Index dưới MA200 còn một nửa (bản hiện tại)** | 22,7% | 1,28 | −30% | 21,7%, sụt 40% |
| Như trên, đợi 5 phiên mới đổi | 23,1% | 1,27 | −30% | 21,7%, sụt 41% |
| VN-Index dưới MA200 thì đứng ngoài | 18,3% | 1,19 | −27% | 17,5%, sụt 33% |
| Rổ mọi mã dưới MA200 của chính nó còn một nửa | 23,9% | 1,33 | −29% | 21,9%, sụt 41% |
| Mục tiêu biến động | 18,9% | 1,07 | −36% | 22,6%, sụt 42% |
| Chia tiền ngược với ATR | 21,1% | 1,19 | −35% | 24,4%, sụt 45% |
| Nửa tiền theo bảng xếp hạng, nửa theo mốc đơn giản | 20,6% | 1,21 | −35% | 25,3%, sụt 47% |
| Chia ngược với ATR, và rổ dưới MA200 còn một nửa | 20,4% | 1,34 | −24% | 21,1%, sụt 39% |
| **Dừng lỗ 2,5 ATR, kéo theo 4 ATR (bản hiện tại)** | 21,2% | 1,09 | −41% | 23,1%, sụt 43% |
| **Mỗi lệnh rủi ro 1%, có dừng lỗ (mặc định của phần mềm)** | 18,4% | 1,12 | −34% | 22,5%, sụt 42% |
| Mỗi lệnh rủi ro 1%, không dừng lỗ | 22,4% | 1,17 | −39% | 24,9%, sụt 46% |
| Tổng rủi ro 6% chia cho 10 mã, có dừng lỗ | 15,6% | 1,15 | −27% | 20,4%, sụt 38% |

So với giữ cố định cùng lượng, quy tắc MA200 sụt nhẹ hơn 7,6 điểm [−1,2, +13,8]. Không quy tắc nào hơn thật sau khi trừ số lần thử.

### Trên Top 10 của bản gọn, 2015 đến 2025

| Quy tắc | Lãi | Sharpe | Sụt | Giữ bằng đúng lượng đó thì |
| --- | --- | --- | --- | --- |
| Mua đủ | 22,0% | 1,21 | −38% | |
| **VN-Index dưới MA200 còn một nửa** | 19,2% | 1,28 | −31% | 18,6%, sụt 33% |
| Như trên, đợi 5 phiên mới đổi | 19,7% | 1,28 | −26% | 18,6%, sụt 33% |
| Rổ mọi mã dưới MA200 của chính nó còn một nửa | 20,3% | 1,34 | −25% | 18,7%, sụt 33% |
| Chia tiền ngược với ATR | 19,5% | 1,18 | −36% | 21,8%, sụt 38% |
| Dừng lỗ 2,5 ATR, kéo theo 4 ATR | 17,2% | 1,11 | −29% | 19,8%, sụt 35% |
| Mỗi lệnh rủi ro 1%, có dừng lỗ | 16,0% | 1,11 | −27% | 19,7%, sụt 34% |

Quy tắc MA200 ở đây chỉ đỡ sụt thêm 2,3 điểm [−4,0, +7,5] so với giữ cố định cùng lượng, tức là lợi ích còn kém rõ hơn. Các kết luận khác vẫn vậy, trừ một điều. Bản gọn đã tự chọn mã ít dao động, nên chia tiền theo ATR không còn cần: nó mất 2,1% mỗi năm [0,8, 3,3] mà sụt gần như nhau.

### Trọn gói cho người dùng

Giữ 10 mã chia đều, xem lại bảng mỗi 20 phiên, chỉ bán khi mã rớt khỏi 30% đầu bảng:

| Quy mô | Theo thiết kế hiện tại | Theo bản gọn |
| --- | --- | --- |
| Luôn mua đủ | Lãi 24,0%, sụt 49%, 4,3 vòng mua bán mỗi năm | Lãi 21,0%, sụt 35%, 2,7 vòng |
| VN-Index dưới MA200 còn một nửa | Lãi 20,9%, sụt 30%, 4,6 vòng | **Lãi 18,7%, sụt 26%, 3,3 vòng** |
| Như trên, đợi 5 phiên mới đổi | Lãi 21,2%, sụt 33%, 4,0 vòng | Lãi 19,1%, sụt 24%, 2,7 vòng |
| Rổ mọi mã dưới MA200 còn một nửa | Lãi 22,3%, sụt 31%, 4,6 vòng | Lãi 19,8%, sụt 23%, 3,3 vòng |

Chênh lệch giữa ba cách giảm quy mô còn nhỏ hơn sai số.

### Ở những giai đoạn khác, quy tắc MA200 có lúc gây hại

| Danh mục và giai đoạn | Dưới MA200 còn một nửa | Giữ cố định cùng lượng |
| --- | --- | --- |
| VN-Index, 2001 đến 2014 | lãi 5,3%, sụt 59% | lãi 4,1%, sụt 68% |
| VN-Index, 2015 đến 2025 | lãi 9,8%, sụt 38% | lãi 9,9%, sụt 41% |
| Top 10 theo mốc đơn giản, 2009 đến 2014 | lãi 7,4%, **sụt 45%** | lãi 13,0%, sụt 31% |
| Top 10 theo mốc đơn giản, 2009 đến 2025 | lãi 11,1%, **sụt 45%** | lãi 12,4%, sụt 32% |
| Nasdaq, 1972 đến 2025 | lãi 9,7%, sụt 66% | lãi 9,6%, sụt 72% |
| Bitcoin, 2018 đến 2025 | lãi 39,6%, sụt 69% | lãi 35,6%, sụt 67% |

Giai đoạn 2009 đến 2014, VN-Index cắt qua MA200 khoảng 10 lần mỗi năm, gần gấp đôi giai đoạn sau. Mỗi lần cắt giả là một lần bán thấp mua lại cao, và lỗ dồn lại thành một đợt sụt sâu hơn.

**Đề nghị:**

- Giữ quy tắc một nửa dưới MA200, không siết chặt thành đứng ngoài, và viết trong phần mềm rằng nó chỉ hơi có lợi và có giai đoạn gây hại. Câu "Nên mua nửa quy mô: đợt sụt sâu nhất khi đó là…" trong `bot.py` hiện nói như thể chắc chắn.
- Bỏ dừng lỗ theo ATR khỏi cách làm theo bảng xếp hạng. Với cỡ lệnh mặc định, không dừng lỗ thì lãi thêm 3,4% mỗi năm [0,7, 5,8] và sụt sâu hơn 5,5 điểm [0,2, 10,7]. Trên 17 năm 2009 đến 2025 với mốc đơn giản thì lãi thêm 2,5% [0,9, 4,2] mà mức sụt như nhau. Với bản gọn, dừng lỗ 2,5 và 4 ATR làm mất 4,1% mỗi năm [1,4, 6,5]. Kết quả này chỉ đúng cho người đổi danh mục mỗi 20 phiên. Người giữ mãi một mã vẫn cần một mức thoát.
- Dùng bản gọn thì chia đều tiền cho các mã. Nếu giữ thiết kế hiện tại thì vẫn nên chia theo ATR, tức là mã dao động mạnh thì mua ít hơn: cách này sụt nhẹ hơn ở mọi giai đoạn đã thử, đổi lại lãi giảm một ít.

## Kiểm tra rò rỉ

Rò rỉ là khi phép đo vô tình nhìn thấy tương lai, làm kết quả đẹp giả.

| Phép dò | Nếu không rò rỉ thì | Kết quả |
| --- | --- | --- |
| Cây học với nhãn bị tráo trong cùng phiên, hai lần | IC quanh 0 | +0,003 [−0,005, +0,011] và +0,004 [−0,003, +0,010] |
| Transformer học với nhãn bị tráo, một hạt giống, 11 năm | IC quanh 0 | 0,000 [−0,009, +0,008] |
| Xếp hạng bừa hoàn toàn, ba lần | IC 0, thua mọi mã đúng bằng tiền phí | IC từ −0,001 tới +0,001, thua 8,0% mỗi năm |
| Mua bán chậm thêm 1, 2, 5 phiên | Giảm từ từ, không sụp | Nhóm 10% hơn mọi mã 16,7%, rồi 15,1%, 13,9%, 11,8%. Bản gọn: 15,8%, rồi 14,6%, 13,8%, 11,9% |
| Cây Trung Quốc đi kèm phần mềm, chấm trên dữ liệu kiểu phần mềm | Giống số đã ghi | IC 0,104, phần mềm ghi 0,100 |

- Các bản học nhãn bị tráo thua mọi mã từ 10 đến 18% mỗi năm. Khoảng 8% là tiền phí, giống xếp hạng bừa. Phần còn lại là vì cây học nhiễu hay đưa mã cực đoan lên cả hai đầu bảng, và cả hai đầu đều kém trước khi tính phí. Đây không phải dấu hiệu rò rỉ.
- `tests/test_nghien_cuu.py` canh các điều sau: mô phỏng đúng với phép tính tay, đặc trưng giống hệt phần mềm, đổi giá tương lai không làm đổi đặc trưng và quy tắc quy mô của quá khứ, khoảng trống trước năm kiểm tra đủ dài, và mạng xuất sang numpy cho đúng kết quả của PyTorch.
- Đường vốn từng tuần của bản đo lại đi sát đường phần mềm đã ghi: tương quan 0,99 với rổ mọi mã và 0,93 với Top 10.
- Hàm nạp dữ liệu tự cắt ở 31/12/2025. Muốn mở 2026 phải gọi riêng hàm `step2_open` trong `data.py` kèm lý do, và mỗi lần gọi để lại một dòng trong `research/mo-ky-giu-kin.txt`. Hiện chưa có file này, tức là chưa ai mở.

## Dữ liệu

Giá lấy từ VNDirect, VPS và DNSE, VN-Index từ VPS, crypto từ Binance, Nasdaq và các số vĩ mô của Mỹ từ FRED. Có 1.976 cổ phiếu, 461 mã đã hủy niêm yết. 1.189 mã đủ điều kiện để chấm, trong đó 145 mã đã hủy.

| Vấn đề | Ảnh hưởng và cách xử lý |
| --- | --- |
| DNSE, nguồn phần mềm hỏi đầu tiên, ghép giá đã điều chỉnh chia tách với khối lượng gốc | Thanh khoản và các đặc trưng khối lượng của mã từng chia tách bị tính thấp. Học và chấm ba cây trên dữ liệu kiểu này thì Top 10 còn 17,6% thay vì 20,7%. **Nên sửa trong phần mềm** |
| DNSE chỉ có 1 trong 461 mã đã hủy niêm yết. VPS có 326, VNDirect có 437 | Dùng VNDirect làm nguồn chính. Số phần mềm tự ghi vì vậy gần như không có mã đã hủy |
| Giá tham chiếu, trần, sàn của VNDirect sai ở 8.869 chỗ, phần lớn năm 2013 | Đã sửa bằng giá đóng cửa phiên trước và biên độ của sàn |
| Chuỗi điều chỉnh của VNDirect bỏ sót 86 lần chia tách hoặc cổ tức | Đã nối lại theo giá tham chiếu của sở |
| VNDirect và VPS lệch nhau trên 1% ở 2.452 trên 2.289.590 phiên | Chấp nhận được |
| VN-Index của DNSE thiếu phiên khớp lệnh đóng cửa ở 78 trên 4.701 phiên | Dùng VPS |
| VN-Index trước 2009 ghi giá cao và giá thấp bằng giá đóng cửa | Không dùng giá cao thấp của đoạn đó |
| Lịch của phần mềm sai 8 ngày trong 2025, là Tết, Giỗ Tổ và các ngày nghỉ bù | Lấy lịch phiên từ giá. Một nhánh khác đang sửa lịch |
| Khối ngoại chỉ có từ 30/8/2018, tỷ giá USD/VND không có lịch sử | Khối ngoại đã thử riêng từ 2019, không giúp gì |

VN-Index không tính cổ tức tiền mặt, còn giá cổ phiếu điều chỉnh thì có, nên so danh mục với VN-Index luôn lợi cho danh mục. Các kết luận ở trên so với rổ mọi mã nên không bị lỗi này.

### Mã đã hủy niêm yết làm đẹp kết quả bao nhiêu

Trong số mã từ 1 tỷ đồng mỗi phiên, 11% của năm 2015 về sau đã hủy niêm yết.

| Nếu chỉ chấm trên | Top 10 | Mọi mã |
| --- | --- | --- |
| Mọi mã lúc đó, gồm mã đã hủy (dùng trong báo cáo này) | 25,3% | 3,6% |
| Các mã còn niêm yết tới nay | 25,7% | 5,4% |
| Danh sách ngành của phần mềm | 26,1% | 4,0% |
| Nhóm 204 mã gốc của phần mềm, chọn lúc đã biết mã nào lớn | 31,6% | 14,7% |
| Mã ngừng giao dịch mất trắng thay vì còn một nửa | 24,7% | 3,4% |

Bỏ sót mã hủy niêm yết làm đẹp tối đa khoảng 2% mỗi năm. Chấm trên nhóm 204 mã gốc thì đẹp hơn thật 6 đến 11% mỗi năm.

## Đã thử bao nhiêu bản

| Phần | Số bản |
| --- | --- |
| 1. Xếp hạng | 53 bản trong bảng chính, là số dùng để trừ phần may. Ngoài ra 12 luật chấm khác nhau, mỗi luật trên hai bản và hai kiểu dữ liệu, 7 cách gộp hạt giống, 7 bản có khối ngoại, 12 phép thử mua bán ít hơn |
| 2. Điểm nến | 23 |
| 3. Khoảng giá | 27 |
| 4. Trạng thái thị trường | 19 |
| 5. Nên giữ bao nhiêu | 50 quy tắc khác nhau, chấm trên 15 danh mục và giai đoạn |
| Dò rò rỉ | 22, không tính là bản thử |

Mỗi bản là một dòng trong `research/nhat-ky-thu.jsonl`, kể cả bản hỏng. File này từng bị xóa nhầm một lần lúc mới có tám dòng và đã được ghi lại, xem mục 11 của PROTOCOL.

## Tốc độ máy

Cùng một transformer 210.931 tham số, cùng cỡ lô:

| Máy | Số mã mỗi giây khi huấn luyện | So với CPU |
| --- | --- | --- |
| CPU laptop, 14 luồng | 3.816 | 1 |
| RTX 3050 Ti 4 GB của laptop | 82.325, dùng 292 MB | 22 |
| T4 miễn phí trên Colab | 87.037 | 23 |

| Việc | Thời gian |
| --- | --- |
| Học lại transformer 11 năm, 3 hạt giống | khoảng 20 phút trên T4 |
| Mở phiên Colab và tải 135 MB dữ liệu lên | 72 giây |
| Học lại một loại cây cho 11 năm | 1 đến 6 phút trên CPU |
| Chấm 53 bản của phần 1 | 1 phút |

Google đã thu hồi phiên Colab miễn phí năm lần, có lần chỉ sau khoảng 10 phút và dù ô lệnh vẫn đang chạy. Vì vậy phải tải từng năm về ngay khi học xong, phiên sau học tiếp phần còn thiếu.

Môi trường nằm ở `%USERPROFILE%\.cache\so-giao-dich-mo-hinh\venv`, tạo bằng `uv`, có PyTorch 2.14.1 cho card đồ họa. Python của hệ thống không bị đổi.

## Bước 2

Không cần huấn luyện nặng. Việc chính là chốt, kiểm tra một lần trên năm 2026, rồi sửa phần mềm.

| Việc | Máy chạy bao lâu |
| --- | --- |
| Chốt một bản duy nhất cho mỗi phần trước khi mở năm 2026 | Không tốn |
| Sửa nguồn giá: giá và khối lượng điều chỉnh cùng một cách, hoặc dùng giá trị khớp lệnh thật của VNDirect | Không tốn |
| Học lại bản gọn bằng dữ liệu tới hết 2025, xuất sang numpy, so từng điểm số với bản gốc | 4 phút T4. Nếu giữ thiết kế hiện tại: 5 phút T4 và 2 phút CPU |
| Chấm đúng một lần trên năm 2026 | 2 phút |
| Học lại gồm cả 2026 để đưa vào phần mềm | 4 đến 7 phút |
| Sửa phần mềm: thay bảng xếp hạng, gỡ ba cây, gỡ lời khuyên theo điểm nến, các con số xác suất tăng giảm, mô hình Markov, lời giới thiệu dừng lỗ, và thay mọi con số tự ghi bằng số đo lại | Không tốn |

Một năm 2026 chỉ đủ để phát hiện mô hình hỏng hẳn. Lãi của Top 10 trong một năm lệch nhau rất xa, nên năm đó không chứng minh được bản nào hơn bản nào.

Các ý tưởng huấn luyện nặng, xếp theo mức đáng làm:

| Ý tưởng | Phép thử rẻ cho thấy | Tốn bao nhiêu | Nên làm không |
| --- | --- | --- | --- |
| 1. Lưu lại tin tức và dòng tiền mỗi ngày từ bây giờ | Hai ghế này chưa đo được vì không có lịch sử | Gần như không tốn, phải đợi 1 đến 2 năm | Nên |
| 2. Tăng số mạng transformer từ 3 lên 10 | Ước thêm được khoảng 0,5% mỗi năm | Đo lại 40 phút T4. Phần mềm chạy chậm hơn ba lần ở phần này | Khi rảnh |
| 3. Transformer lớn hơn | Mạng nhỏ bằng một phần tư đã cho kết quả ngang, nên mạng lớn hơn khó có ích | 1 đến 2 giờ T4 | Không |
| 4. Học trước bằng cổ phiếu Trung Quốc | Cây Trung Quốc chỉ thêm 0,3% mỗi năm ở Top 10 | Phải tìm nguồn giá cho khoảng 5.500 mã, rồi vài giờ T4 | Không |
| 5. Cây lớn hơn | Kém hơn | 6 phút CPU | Không |
| 6. Mô hình nền cho chuỗi thời gian (Chronos, TimesFM, Kronos) | Người làm trước đã thử, IC dưới 0,01 | Vài giờ T4 | Không |

## Chưa kiểm tra được

- **Năm 2026 chưa dùng tới.** Kết quả từng năm phần mềm tự ghi, gồm cả 2026, thì đã đọc trước khi đo.
- **Phần học trước bằng cổ phiếu Trung Quốc chưa dựng lại được**, vì không nguồn nào phần mềm đang dùng có giá cổ phiếu Trung Quốc. Cây Trung Quốc đi kèm đã học tới 2026 nên số của nó có thể đẹp hơn thật.
- Số cây, độ sâu, cỡ mạng do người làm trước chọn khi đã thấy kết quả 2015 đến 2026, nên số đo lại vẫn có thể đẹp hơn thật. Không biết họ đã thử bao nhiêu bản.
- Mốc đơn giản là bản tốt nhất trong 11 mốc, và bản gọn được nghĩ ra sau khi đã thấy kết quả của từng nửa. Số của cả hai vì vậy cũng đẹp hơn thật một ít. Cỡ của transformer nhỏ thì chọn một lần, trước khi thấy kết quả.
- Lệnh lớn tự đẩy giá. Mọi số ở đây chỉ đúng với tài khoản nhỏ so với thanh khoản của mã. Trượt giá thêm 0,2% mỗi chiều thì Top 10 của thiết kế hiện tại còn 20,9%, của bản gọn còn 18,3%, hoặc 19,8% nếu chỉ bán khi mã rớt khỏi 30% đầu bảng.
- Các nguồn không cho biết mã nào từng bị cảnh báo, kiểm soát hoặc hạn chế giao dịch.
- Trước 2013 không có giá trần, giá sàn và thiếu mã hủy niêm yết sớm, nên các kết quả 2009 đến 2014 chỉ để tham khảo.
- Mười một năm không đủ để phân biệt hai cách làm hơn kém nhau dưới 5% mỗi năm.

## Chạy lại

Cần Python 3.12 với numpy, numba, lightgbm, catboost và torch. Dữ liệu nằm ngoài repo, ở `%USERPROFILE%\.cache\so-giao-dich-mo-hinh`, hoặc nơi khác nếu đặt biến `SO_NGHIEN_CUU`.

```powershell
python research/fetch.py ds vnd vps dnse ngoai chung nasdaq     # tải giá, khoảng nửa giờ, chạy lại thì chỉ tải phần thiếu
python research/data.py                                         # ghép và sửa thành một bảng giá
python research/feats.py that                                   # đặc trưng như phần mềm
python research/rank.py cay that viet20 rand20 cat20            # phần 1: học lại các cây
python research/net_train.py goi that                           # phần 1: gói dữ liệu cho transformer
python research/net_train.py hoc 2015 2025 0 1 2                # phần 1: học transformer, chạy trên Colab
python research/net_train.py hoc 2015 2025 0 1 2 mang-nho       # phần 1: học transformer nhỏ của bản gọn, chạy trên Colab
python research/net_train.py cat that                           # phần 1: ghép điểm của transformer đã tải về
python research/rank.py cham that                               # phần 1: chấm mọi bản
python research/rank.py bang that                               # phần 1: in bảng
python research/candle.py hoc that                              # phần 2: học, sau đó chạy lại với cham và cho
python research/fans.py co-phieu                                # phần 3, sau đó chạy lại với chi-so và crypto
python research/odds.py                                         # phần 4
python research/expo.py quy-mo that top10                       # phần 5, sau đó chạy lại với chia-tien, rồi tron-goi that
python -m unittest discover -s tests                            # bài kiểm tra, không cần dữ liệu đã tải
```

Đầu mỗi file trong `research/` có ghi đủ các lệnh của nó. `research/may.py` chờ tới khi máy đủ bộ nhớ rồi mới cho chạy việc nặng.
