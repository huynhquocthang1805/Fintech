# Cách đo các mô hình dự báo

Bản này được viết và lưu vào Git trước khi chạy bất kỳ phép so sánh nào. Muốn đổi luật thì ghi thêm vào mục 11, kèm ngày và lý do, không sửa lặng lẽ các mục trên.

## 1. Đã biết gì trước khi viết

- Đã đọc các con số phần mềm tự ghi trong `ho-so.json` và `nen.json`, trong đó có kết quả từng năm tới hết 2026. Vì vậy năm 2026 không còn hoàn toàn mới: đã biết Top 10 năm đó lỗ 3,6%, mọi mã lỗ 22,5%, VN-Index giảm 11,9%.
- Kiến trúc, số cây và trọng số của thiết kế hiện tại do người làm trước chọn khi đã thấy kết quả 2015 đến 2026. Không ai ghi lại họ đã thử bao nhiêu bản, nên số đo lại cho thiết kế hiện tại vẫn có thể đẹp hơn thực tế.
- Trọng số đi kèm phần mềm học tới 29/12/2026. Không dùng chúng để chấm quá khứ, mọi mô hình phải huấn luyện lại theo mục 4.

## 2. Dữ liệu

| Dữ liệu | Nguồn chính | Đối chiếu |
| --- | --- | --- |
| Cổ phiếu từ 2013 | VNDirect: giá gốc, giá điều chỉnh, tham chiếu, trần, sàn, giá trị khớp lệnh và sàn niêm yết của từng ngày | VPS, DNSE |
| Cổ phiếu trước 2013 | VPS, giá đã điều chỉnh. Chỉ dùng để huấn luyện, không dùng để chấm | DNSE từ 2012 |
| VN-Index | VPS, từ năm 2000 | DNSE |
| Crypto | Binance, từ 2017, ngày tính theo giờ UTC | OKX |
| Vĩ mô | Đúng các nguồn phần mềm đang dùng | |

- **Mã đã hủy niêm yết phải có mặt.** Tập mã gồm mọi cổ phiếu VNDirect ghi là đang niêm yết hoặc đã hủy. Quỹ, chứng chỉ và chứng quyền bị loại.
- Lịch phiên lấy từ chính dữ liệu giá, không lấy từ lịch của phần mềm vì lịch đó chưa biết Tết và Giỗ Tổ.
- Trên HOSE và HNX, giá tham chiếu của sở đã trừ quyền. Vì vậy `đóng cửa / tham chiếu` là lãi lỗ thật của phiên và dùng để kiểm tra chuỗi giá điều chỉnh.
- Phải kiểm tra trước khi dùng: chia tách và cổ tức, phiên thiếu, nến trùng, giá đứng yên, độ khớp giữa hai nguồn. Kết quả kiểm tra ghi trong báo cáo.
- Dữ liệu thô nằm ngoài repo và không bao giờ được đưa lên Git.

## 3. Mã nào được chấm

Ở phiên `t`, một mã được xếp hạng khi có đủ cả ba điều kiện, chỉ tính bằng dữ liệu tới hết phiên `t`:

1. Đã có ít nhất 260 phiên giá.
2. Có khớp lệnh trong phiên `t`.
3. Giá trị khớp lệnh thật, trung bình 20 phiên gần nhất, từ 1 tỷ đồng. Phiên không khớp tính là 0.

Danh mục chỉ được mua mã từ 5 tỷ đồng mỗi phiên, đúng điều kiện phần mềm ghi trong `arena.py`. Danh sách `core` trong hồ sơ không được dùng để chọn mã, vì nó gồm các mã còn sống và lớn ở cuối 2026.

## 4. Chia thời gian

- **Năm kiểm tra:** 2015 đến 2025. Mỗi năm một lần huấn luyện lại, chỉ học từ quá khứ của năm đó.
- **Khoảng trống:** với tầm nhìn `h` phiên, tín hiệu học cuối cùng cách phiên đầu của năm kiểm tra ít nhất `2h` phiên. `h` phiên đầu để nhãn không chạm vào năm kiểm tra, `h` phiên sau làm vùng đệm.
- **Kỳ giữ kín cuối cùng:** toàn bộ năm 2026. Bước này không tính bất kỳ kết quả nào có dùng giá năm 2026. Hàm nạp dữ liệu tự cắt ở 31/12/2025. Kỳ này chỉ mở một lần, ở bước 2, cho đúng một bản đã chốt của mỗi phần.
- Tín hiệu cuối 2025 mà nhãn kéo sang 2026 thì bỏ.
- Cần tập kiểm soát để dừng huấn luyện sớm thì lấy phần cuối của đoạn học, cũng chừa khoảng trống `2h`. Không bao giờ lấy từ năm kiểm tra.
- Mọi hệ số, phân vị, mức chuẩn hóa đều tính lại trong đoạn học của từng năm.

## 5. Khớp lệnh và chi phí

| Mục | Quy định |
| --- | --- |
| Quyết định | Sau khi phiên `t` đóng cửa |
| Khớp | Giá mở cửa phiên `t+1` |
| Phí | Mua 0,15%, bán 0,15%, thuế bán 0,1%, đúng mức mặc định của phần mềm |
| Trượt giá | Mỗi chiều lấy số lớn hơn giữa 0,1% và nửa bước giá của sàn lúc đó |
| Không mua được | Phiên đó không khớp lệnh, hoặc mở cửa ở giá trần |
| Không bán được | Phiên đó không khớp lệnh, hoặc mở cửa ở giá sàn. Phiên sau thử lại |
| T+2 | Cổ phiếu mua phiên `d` về trưa `d+2`, nên sớm nhất bán ở giá mở cửa `d+3` |
| Tiền bán | Dùng lại ngay bằng dịch vụ ứng trước, tốn 0,1% số tiền ứng |
| Tiền mặt | Không tính lãi |
| Mã ngừng giao dịch hẳn | Coi như bán được một nửa giá cuối cùng. Thử thêm mức mất trắng |
| Crypto | Phí 0,1% mỗi chiều, thuế bán 0,1%, trượt giá 0,1% mỗi chiều |

Số phần mềm tự ghi dùng một mức gộp 0,6% cho mỗi vòng mua bán và không xét trần sàn. Khi đối chiếu với số đó thì đo thêm một lần đúng theo cách cũ, và ghi rõ cách nào.

## 6. Danh mục mô phỏng

- Đổi danh mục mỗi 20 phiên, chia đều tiền cho các mã được chọn. Mã vẫn còn trong danh sách thì chỉ mua bán phần chênh.
- Ngày bắt đầu làm kết quả lệch nhau nhiều, nên chạy đủ 20 lịch bắt đầu khác nhau. Số báo cáo là trung bình 20 lịch, kèm khoảng dao động giữa các lịch. Không lấy một đường gộp của 20 lịch để tính mức sụt, vì không ai giữ cùng lúc 200 mã.
- Rổ so sánh "mọi mã" chia đều cho mọi mã được phép mua, đổi cùng lịch và cùng cách tính phí.
- VN-Index không gồm cổ tức tiền mặt, còn giá cổ phiếu điều chỉnh thì có. Báo cáo phải nhắc điều này khi so hai bên.

## 7. Số quyết định của từng phần

| Phần | Số quyết định | Số phụ để đối chiếu |
| --- | --- | --- |
| 1. Xếp hạng 20 phiên | Lãi kép mỗi năm sau mọi chi phí của nhóm 10% đứng đầu, trừ đi của rổ mọi mã | Hệ số tương quan hạng (IC) 20 phiên, Top 10, mức sụt sâu nhất, vòng quay |
| 2. Điểm nến 5 phiên | Lãi kép mỗi năm của danh mục xếp hạng khi chỉ mua lúc điểm nến trên 70, trừ đi khi mua ngay. Đây là cách phần mềm khuyên dùng | IC 5 phiên, lãi khi giao dịch riêng theo điểm nến |
| 3. Khoảng giá | Sai số phân vị (pinball) trung bình trên 7 mức và 7 khoảng thời gian, chia cho sai số của mốc biến động 60 phiên | Tỷ lệ nằm trong khoảng 8 trên 10, tính chung và theo ba mức biến động |
| 4. Trạng thái và xác suất VN-Index tăng | Điểm Brier so với người chỉ nói tỷ lệ tăng trung bình đã biết tới lúc đó | Riêng phần trạng thái: sai số dự báo biến động 20 phiên tới |
| 5. Nên giữ bao nhiêu | Trong các quy tắc còn giữ được ít nhất 80% lãi kép của bản mua đủ, chọn mức sụt sâu nhất nhỏ hơn | Sharpe, lãi khi so với giữ cố định cùng lượng cổ phiếu trung bình |

Riêng phần 5, giữ ít cổ phiếu hơn thì lúc nào cũng sụt ít hơn. Vì vậy mỗi quy tắc phải so với việc giữ cố định đúng bằng lượng cổ phiếu trung bình của nó. Không hơn được cách đó thì quy tắc không có ích gì ngoài việc giữ thêm tiền mặt. Quy tắc cũng phải đúng trên VN-Index 2001 đến 2014, là đoạn không ai dùng để chọn tham số.

## 8. Sai số và số lần thử

- Khoảng tin cậy 90% tính bằng cách bốc lại theo khối, 2.000 lần, khối dài trung bình 60 phiên. Phần 5 dùng khối 120 phiên.
- So hai bản thì bốc lại phần chênh lệch theo từng phiên của chính hai bản đó.
- **Mỗi bản được chấm đều tự ghi một dòng vào `research/nhat-ky-thu.jsonl`**, kể cả bản hỏng và bản bị bỏ.
- Khi nói bản nào đó hơn, phải trừ phần may do đã thử nhiều: bốc lại cùng lúc mọi bản đã thử trong phần ấy, rồi so với phân bố của bản tốt nhất khi thật ra không bản nào hơn. Báo cáo cả số gốc và số đã trừ may.
- "Hơn thật" nghĩa là xác suất do may dưới 10% sau khi đã trừ như trên.

## 9. Luật quyết định

1. Bản phức tạp phải hơn thật so với mốc đơn giản tốt nhất, sau chi phí. Không hơn thì bỏ và dùng mốc đơn giản.
2. Bản mới chỉ thay bản cũ khi hơn thật, hoặc khi ngang nhau mà đơn giản hơn.
3. Ngang nhau và cùng độ phức tạp thì giữ bản đang chạy.
4. Chỉ đề nghị huấn luyện nặng khi phép thử rẻ cho thấy có thể hơn nhiều hơn mức sai số.
5. "Không gì hơn được bản đang có" là một kết quả hợp lệ.

## 10. Các mốc đơn giản và ý tưởng rẻ dự định thử

Liệt kê trước để thấy rõ cái gì nghĩ ra sau. Thử thêm thì vẫn được, nhưng phải ghi nhật ký và bị tính vào số lần thử.

| Phần | Mốc đơn giản | Ý tưởng rẻ |
| --- | --- | --- |
| 1 | Đà 12 tháng bỏ tháng cuối, đà 6 tháng, đảo chiều 5 và 20 phiên, dao động thấp, gần đỉnh 52 tuần, cộng đều vài yếu tố, hồi quy tuyến tính | Từng thành phần của bản hiện tại, bớt thành phần, nhãn dài hơn hoặc chia theo dao động, đoạn học ngắn hơn, học cả mã đã hủy niêm yết, chỉ bán khi rớt hẳn khỏi nhóm đầu, thêm dữ liệu khối ngoại |
| 2 | Đảo chiều 1 và 5 phiên, khối lượng đột biến | Hồi quy tuyến tính trên cùng đặc trưng, gộp vào phần 1 |
| 3 | Biến động 60 phiên nhân phân vị quá khứ, trung bình lũy thừa | Thêm biến động của VN-Index, chỉnh phân vị theo mức biến động |
| 4 | Tỷ lệ tăng trung bình, trên hay dưới MA200, đà 60 phiên | Hồi quy logistic ít biến |
| 5 | Mua đủ, giữ cố định 50% và 75%, trên MA200 thì mua đủ còn dưới thì đứng ngoài | Mục tiêu biến động, độ lan tỏa, vùng đệm quanh MA200, số mã nắm giữ, giới hạn mỗi ngành, cắt lỗ theo ATR, chia tiền theo rủi ro |

## 11. Thay đổi sau khi bắt đầu

Tất cả đều trong ngày 1/1/2027, sau khi bản đầu của file này đã vào Git lúc 3:50.

| Phần | Đổi gì | Vì sao | Ảnh hưởng |
| --- | --- | --- | --- |
| Chung | File nhật ký thử bị xóa nhầm một lần lúc khoảng 4:20. Đã ghi lại tám dòng có trước đó, đều của phần 3 trên VN-Index | Lỗi thao tác khi chạy lại phần 3 | Không bản nào đã thử bị bỏ khỏi số đếm |
| 1 | Ngày quyết định đầu tiên dời từ phiên cuối 2014 sang phiên đầu 2015 | Phiên cuối 2014 không có điểm, nên mọi lịch đứng ngoài thị trường tới kỳ đổi đầu tiên | Chấm lại mọi bản, lãi mỗi năm tăng từ 0,1 đến 0,6 điểm |
| 1 | Transformer học lại chỉ bằng cổ phiếu Việt Nam, bốn vòng. Bản đi kèm phần mềm học trước bằng 5.475 cổ phiếu Trung Quốc | Không nguồn nào phần mềm đang dùng có giá cổ phiếu Trung Quốc. Số vòng chọn trong 4, 8 và 16 bằng năm 2013 và 2014 | Bản học lại có thể yếu hơn bản đi kèm |
| 1 | Thử thêm các bản không có ở mục 10: điểm kỹ thuật, cây học từ cổ phiếu Trung Quốc đi kèm phần mềm, trộn cây với mốc đơn giản, bỏ một phần ba mã dao động mạnh nhất | Nghĩ ra sau khi thấy mốc "gần đỉnh và dao động thấp" sụt ít | Đều có trong nhật ký và bị tính vào số lần thử |
| 1 | Thử thêm ba bản cây (lớn gấp bốn, học thẳng thứ tự, nặng về các năm gần), hai bản transformer (bỏ biến chung của thị trường, mạng nhỏ hơn), bản gộp dùng mạng nhỏ, và bản gộp đủ bảy thành phần của phần mềm. Bản bỏ biến chung chỉ học một hạt giống nên chỉ so với mạng thường cùng hạt giống đó | Để biết mạng lớn hay nhỏ hơn có đáng học ở bước 2, và vì sao số đo lại khác số đã ghi | Đều có trong nhật ký và bị tính vào số lần thử |
| 1 | Thử thêm mạng nhỏ cộng nửa nửa với mốc đơn giản | Nghĩ ra sau khi thấy mạng nhỏ đứng riêng ngang với bản gộp sáu thành phần | Thành bản được đề nghị. Có trong nhật ký và bị tính vào số lần thử |
| 2 | Chờ điểm nến trên 70 nhiều nhất 10 phiên, quá hạn thì bỏ lượt mua | Mục 7 chưa ghi chờ bao lâu. Có thử thêm cách chờ tới kỳ đổi sau | Hai cách cho kết quả như nhau |
| 3 | Không dùng giá cao và giá thấp trước 2009 | Nguồn ghi giá cao và thấp bằng giá đóng cửa ở mọi phiên 2000 đến 2002 và 2007, và hơn nửa số phiên 2008 | Mất một lợi thế giả 2,4% của bản dùng giá cao thấp |
| 3 | Sàn của mục tiêu khi ước lượng lấy 0,001 thay vì 0,004 | Đọc nhầm hằng số của phần mềm | Hệ số học lại gần với hệ số đi kèm |
| 4 | Mốc tỷ lệ tăng trung bình tính từ 2008 thay vì 2001 | Các bản đem so chỉ học được từ 2008. Mốc tính từ 2001 dở hơn 2,3% nên làm chúng trông giỏi giả tạo | Không bản nào còn hơn mốc |
| 5 | Thêm quy tắc đọc rổ chia đều thay cho VN-Index, chia tiền ngược với ATR, và nửa tiền theo mốc đơn giản | Nghĩ ra trong lúc làm, sau khi đã thấy kết quả phần 1 | Đều có trong nhật ký |
| 5 | Thêm đoạn 2009 đến 2014 trên danh mục cổ phiếu chọn bằng mốc đơn giản, vốn không cần huấn luyện. Đoạn này thiếu giá trần sàn trước 2013 và thiếu mã hủy niêm yết sớm | VN-Index chỉ là một chỉ số, cần xem quy tắc có đúng trên danh mục cổ phiếu không | Làm đổi kết luận của phần 5: quy tắc MA200 có hại ở đoạn này |
| 5 | Thử các quy tắc quy mô trên cả Nasdaq từ 1972, khớp ở giá đóng cửa phiên sau vì không có giá mở cửa | VN-Index chỉ có vài đợt sụt lớn, không đủ để biết quy tắc nào chắc | Xem phần 5 trong báo cáo |
| 5 | Chấm lại các quy tắc quy mô, chia tiền và dừng lỗ trên bản được đề nghị ở phần 1, và chấm trọn gói với cách chỉ bán khi rớt khỏi 30% đầu bảng | Người dùng sẽ dùng các phần cùng lúc, nên cần biết chúng đi với nhau ra sao | Đều có trong nhật ký |
| 5 | Thêm cách chia tiền "mỗi lệnh rủi ro 1%" nhưng không dừng lỗ | Để tách riêng tác dụng của dừng lỗ khỏi tác dụng của cách chia tiền | Đều có trong nhật ký |
| Chung | Thêm ba phép dò rò rỉ: học với nhãn bị tráo (cả cây lẫn transformer), xếp hạng bừa hoàn toàn, và mua bán chậm thêm vài phiên | Để người kiểm tra có số mà đối chiếu | Ghi ở phần "kiểm tra rò rỉ" của nhật ký, không tính là bản thử |

## 12. Cách đo này không trả lời được gì

- Lệnh lớn tự đẩy giá. Mọi số ở đây chỉ đúng với tài khoản nhỏ so với thanh khoản của mã.
- Cổ phiếu bị cảnh báo, kiểm soát hoặc hạn chế giao dịch trong quá khứ: các nguồn không cho biết trạng thái này theo ngày.
- Mười một năm chỉ có khoảng 135 đoạn 20 phiên không chồng nhau. Phần 4 và phần 5 vì vậy luôn có sai số lớn, dù dữ liệu có hàng nghìn phiên.
