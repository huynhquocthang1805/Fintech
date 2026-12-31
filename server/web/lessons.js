// Nội dung chín bài cơ bản. Con số về phí lấy từ cài đặt của người dùng.
import { html, num, pct } from './lib.js'

export const READY = {
  'quy-du-phong': 'Có quỹ dự phòng đủ sống 3 đến 6 tháng, để riêng',
  'het-no': 'Không còn nợ lãi cao như thẻ tín dụng, vay tiêu dùng',
  'tien-nhan-roi': 'Tiền đầu tư là tiền chưa cần tới trong 3 năm',
  'khong-vay': 'Không vay, không dùng margin để mua',
}
const out = (href, text) => html`<a href="${href}" target="_blank" rel="noopener">${text}</a>`

export const lessons = conf => {
  const round = (conf.fee_buy + conf.fee_sell + conf.tax_sell) / 100, slip = .002, year = (round + slip) * 50
  return [
    ['Tiền lãi trong đầu tư đến từ đâu', html`<p>Có hai nguồn. Nguồn thứ nhất là <b>doanh nghiệp lớn lên</b>: công ty bán nhiều hơn, lãi nhiều hơn, trả cổ tức, và người giữ cổ phiếu cùng hưởng. Mọi người cầm cổ phiếu tốt đủ lâu đều có thể cùng lãi.</p>
      <p>Nguồn thứ hai là <b>chênh lệch với người khác</b>: bạn mua rẻ vì có người bán hớ, bạn bán đắt vì có người mua đuổi. Phần này có người lãi thì phải có người lỗ, rồi cả hai cùng trả phí và thuế.</p>
      <p>Vì thế con đường chính là để dành đều và cầm phần lớn cổ phiếu tốt trong nhiều năm. Lướt sóng là con đường phụ, chỉ đi khi đã có bằng chứng mình giỏi hơn người bên kia lệnh.</p>`],
    ['Vì sao đa số người lướt sóng thua', html`<p>Một nghiên cứu theo dõi những người mới lướt sóng hợp đồng chỉ số ở Brazil: trong nhóm trụ được hơn 300 ngày, <b>97% lỗ</b>, chỉ 1,1% kiếm hơn mức lương tối thiểu (${out('https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3423101', 'Chague, De-Losso và Giovannetti')}).</p>
      <p>Lý do đầu tiên là phí. Với mức phí bạn đang đặt, một vòng mua bán tốn ${pct(round, 2)}, cộng trượt giá khoảng ${pct(slip, 1)}. Mỗi tuần một vòng thì một năm mất chừng <b>${pct(year, 0)} vốn</b> trước khi tính lãi lỗ.</p>
      <p>Lý do thứ hai là tâm lý: chốt lãi sớm, gồng lỗ lâu, mua đuổi khi giá đã chạy. Trang Đánh giá soi đúng các thói quen này từ chính lệnh của bạn.</p>`],
    ['Mỗi lệnh chỉ được mất 1%', html`<p>Trước khi hỏi mua mã nào, hãy hỏi nếu sai thì mất bao nhiêu. Quy ước an toàn là mỗi lệnh sai chỉ mất <b>1% tổng tài sản</b>.</p>
      <p>Có 50 triệu thì mỗi lệnh được mất 500 nghìn. Mua giá 20.000, dừng lỗ 18.500 thì mỗi cổ phiếu có thể mất 1.500 đồng cộng phí, vậy mua khoảng 300 cổ phiếu, tức 6 triệu. Dừng lỗ càng xa thì mua càng ít.</p>
      <p>Sai mười lần liên tiếp bạn vẫn còn hơn 90% vốn để làm lại. Cột bên phải trang Phân tích tính sẵn khối lượng này cho từng mã.</p>`],
    ['Tỷ lệ thắng không quan trọng bằng kỳ vọng', html`<p>Thắng 70% số lệnh vẫn có thể lỗ, nếu mỗi lần thua mất gấp ba lần thắng. Thắng 40% vẫn có thể lãi, nếu lệnh thắng được gấp đôi lệnh thua.</p>
      <p>Kỳ vọng mỗi lệnh = tỷ lệ thắng × lãi trung bình − tỷ lệ thua × lỗ trung bình. Số này dương thì làm nhiều mới có tiền, số này âm thì làm càng nhiều càng mất.</p>
      <p>Công cụ mô phỏng cuối trang cho bạn thử: đổi tỷ lệ thắng, đổi mức cược, rồi xem hai nghìn kịch bản khác nhau.</p>`],
    ['Dừng lỗ, T+2 và phiên sàn', html`<p>Dừng lỗ là giá bạn định trước để bán khi mình sai. Đặt <b>trước khi mua</b>, vì lúc đang lỗ rất khó tỉnh táo. Phần mềm gợi ý mức cách giá vào 2,5 lần mức dao động trung bình một phiên, để giá rung lắc bình thường không quét mất lệnh.</p>
      <p>Cổ phiếu Việt Nam có hai cái bẫy. Mua xong phải chờ T+2 mới bán được, và giá có thể nằm sàn không ai mua. Hai phiên sàn liên tiếp trên HOSE là mất 13,5%, sâu hơn dừng lỗ bạn đặt.</p>
      <p>Vì vậy đừng dồn vốn vào một mã, kể cả khi đã đặt dừng lỗ.</p>`],
    ['Dùng bot thế nào cho đúng', html`<p><b>Bot học máy</b> xếp hạng mọi cổ phiếu giao dịch từ 1 tỷ đồng mỗi phiên. Lợi thế của nó nhỏ và chỉ hiện ra khi mua đều nhiều mã, lặp lại nhiều lần. Chọn một mã nó khen rồi dồn tiền vào thì kết quả chủ yếu là may rủi.</p>
      <p>Cách làm sát với lúc kiểm chứng: chia đều cho 10 mã đứng đầu, giữ 20 phiên, xếp lại, lặp lại. Tập bằng tài khoản luyện tập ít nhất ba vòng trước khi dùng tiền thật.</p>
      <p>Nó có ích nhất khi VN-Index nằm trên MA200 và quy tắc kỹ thuật cũng nghiêng mua: từ 2018, những mã đầu bảng như vậy lãi trung bình 2,1% sau 20 phiên, có lãi 53% số lần. Khi VN-Index dưới MA200 thì cũng những mã đó chỉ lãi 0,8% và chưa đủ chắc, nên mua nửa quy mô hoặc đứng ngoài.</p>
      <p><b>Phòng họp thị trường</b> ở trang Xu hướng bàn về VN-Index 20 phiên tới. Đừng đọc nó để đoán lên hay xuống, vì phần đó gần như không ai đoán được. Hãy đọc để biết lúc này nên mua đủ hay nửa mức, và giá có thể đi xa tới đâu.</p>
      <p><b>Hội đồng bot ngôn ngữ</b> giỏi đọc tin, giải thích và bắt lỗi lập luận, nhưng hay nói nghe hợp lý hơn mức nó biết. Hãy nhìn phần Sai khi và bảng chấm điểm của nó, đừng chỉ nhìn kết luận.</p>`],
    ['Ghi nhật ký để biết mình giỏi hay may', html`<p>Năm lệnh thắng liền có thể chỉ là may. Từ khoảng <b>30 lệnh đã đóng</b> trở lên mới bắt đầu nói được điều gì.</p>
      <p>Mỗi lệnh ghi lý do vào, mức dừng lỗ, và cảm xúc lúc đó. Sau vài tháng, bảng Theo lý do vào lệnh sẽ cho thấy kiểu vào lệnh nào kiếm ra tiền, kiểu nào nên bỏ.</p>
      <p>So với VN-Index mỗi tháng. Nếu sau nửa năm vẫn kém chỉ số, chuyển phần lớn tiền sang quỹ ETF là quyết định của người khôn ngoan, không phải của người thua cuộc.</p>`],
    ['Nhận ra lừa đảo trước khi mất tiền', html`<p>Gặp một trong các dấu hiệu sau thì dừng lại ngay:</p>
      <ul class="dots"><li>Cam kết lãi, hoặc khoe robot và AI luôn thắng. Không ai cam kết được lãi chứng khoán.</li><li>Người lạ kéo vào nhóm Zalo, Telegram, có "chuyên gia" phím mã và nhiều người khoe lãi.</li><li>Cho lãi nhỏ và rút được lần đầu, rồi mời nạp số lớn.</li><li>App lạ, chuyển tiền vào tài khoản cá nhân, hoặc phải nộp thêm phí thì mới rút được.</li></ul>
      <p>Đây là thủ đoạn thật đã được báo chí và công an cảnh báo: ${out('https://tuoitre.vn/no-ro-lua-dao-dau-tu-chung-khoan-theo-robot-20250813234736688.htm', 'robot đầu tư cam kết lãi')}, ${out('https://vneconomy.vn/san-chung-khoan-ao-du-do-nha-dau-tu-voi-lai-suat-len-toi-777.htm', 'sàn ảo hứa lãi 777%')}. Chỉ mở tài khoản ở công ty chứng khoán có giấy phép, tự tải app từ trang chính thức, và không đưa mật khẩu hay mã OTP cho ai.</p>
      <p>Phần mềm này cũng vậy: ai nói nó bảo đảm lãi là nói sai.</p>`],
    ['Đọc nến và sức mua bán', html`<p>Một cây nến kể lại cuộc giằng co trong phiên. Thân nến đi từ giá mở cửa tới giá đóng cửa, hai bóng là giá cao nhất và thấp nhất. Đóng cửa gần đỉnh là bên mua giữ được tới cuối, đóng cửa gần đáy là bên bán thắng.</p>
      <p><b>Mua chủ động</b> là người mua chấp nhận giá đang chào bán để có hàng ngay, bán chủ động thì ngược lại. Ngày thường bên bán chủ động vẫn nhỉnh hơn, nên thấy 45% mua là bình thường, không phải tin xấu.</p>
      <p>Điều sách hay bỏ qua: tên mẫu nến gần như không đoán được gì. Đo hơn 40 nghìn lần các mẫu báo tăng xuất hiện ở Việt Nam từ 2008, 20 phiên sau <b>kém</b> trung bình thị trường 0,1%. Riêng Búa sau nhịp giảm kém 0,5%. Thấy bên mua áp đảo rồi đuổi theo cũng kém 0,2% sau 5 phiên.</p>
      <p>Thứ có ích hơn là ghép hình nến, khối lượng, dòng tiền và vị trí giá lại với nhau, như <b>Điểm nến</b> ở trang Phân tích. Nhóm 10% điểm cao nhất hơn thị trường 0,6% sau 5 phiên. Nhưng mua bán liên tục theo nó thì sau phí còn kém hơn mua rồi giữ, nên hãy dùng nó để chọn ngày vào cho mã bạn đã định mua.</p>`],
  ].map(([title, body], i) => ({ id: `bai-${i + 1}`, n: num(i + 1), title, body }))
}
