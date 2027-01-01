// Từ điển tại chỗ: rê chuột (hoặc chạm trên điện thoại) vào một nhãn có gạch chấm là hiện giải thích.
import { $, $$, html } from './lib.js'

/** [mẫu nhận ra từ trong nhãn, tên, giải thích]. Xét từ trên xuống, từ cụ thể đứng trước. */
export const WORDS = [
  [/^chạm (dừng lỗ|mục tiêu)/i, 'Khả năng chạm mốc', 'Khả năng giá chạm mốc này ít nhất một lần trong 20 phiên tới, tính từ mức dao động của chính mã. Đối chiếu trên 95 nghìn trường hợp thật từ 2015: nói 47% thì thật là 48%.'],
  [/trong khoảng đã nói|khoảng dự báo/i, 'Khoảng dự báo', 'Khoảng giá mà 8 trên 10 lần sẽ rơi vào. Vạch đứng là giá lúc họp, chấm là giá bây giờ. Chấm vàng là đã ra ngoài khoảng.'],
  [/khả năng VN-Index/i, 'Khả năng cao hơn', 'Trong quá khứ, cứ 10 lần thì khoảng 6 lần VN-Index cao hơn sau 20 phiên. Con số này chỉ đáng để ý khi lệch hẳn khỏi 60%.'],
  [/điểm đoán/i, 'Điểm đoán', 'Đo xác suất đã nói cách điều xảy ra bao xa. Nói 70% mà tăng thật thì được 0,09, nói 70% mà giảm thì bị 0,49. Càng thấp càng tốt, ai luôn nói 50% thì được 0,25.'],
  [/xếp đúng/i, 'Xếp đúng', 'Thứ hạng mô hình chấm khớp với thứ hạng thật sau 20 phiên tới đâu, từ −1 đến 1. 0 là đoán bừa. Trong chứng khoán, giữ được 0,05 qua nhiều năm đã là khá.'],
  [/\bRSI\b/, 'RSI', 'Đo đà tăng giảm của 14 phiên, từ 0 tới 100. Trên 70 là vừa tăng nhanh, dưới 30 là vừa giảm nhanh. Không có nghĩa là giá sẽ đảo chiều ngay.'],
  [/\bMACD\b/, 'MACD', 'So đường trung bình ngắn với đường trung bình dài để thấy đà đang mạnh lên hay yếu đi.'],
  [/MA ?(20|50|200)\b|đường trung bình/i, 'MA20, MA50, MA200', 'Giá đóng cửa trung bình của 20, 50 hoặc 200 phiên gần nhất. Giá nằm trên MA200 thường được coi là đang trong xu hướng tăng dài hạn.'],
  [/dao động\/phiên|\bATR\b/i, 'Dao động mỗi phiên', 'Trung bình một phiên giá đi bao nhiêu phần trăm từ đáy tới đỉnh. Dùng để đặt dừng lỗ đủ xa cho khỏi bị quét oan.'],
  [/dòng tiền|\bCMF\b/i, 'Dòng tiền', 'Đoán tiền vào hay ra dựa trên việc giá đóng cửa gần đỉnh hay gần đáy phiên, có tính khối lượng. Trên 0 là nghiêng về mua.'],
  [/\bTB20\b/, 'So với TB20', 'So với khối lượng trung bình 20 phiên trước. 2 lần là hôm nay giao dịch gấp đôi thường ngày.'],
  [/sàn đến trần|trần sàn/i, 'Sàn đến trần', 'Hai đầu là giá sàn và giá trần hôm nay, vạch giữa là tham chiếu. Thanh đậm đi từ giá mở cửa tới giá hiện tại, sợi mảnh là vùng giá đã khớp.'],
  [/\bATO\b/, 'ATO', 'Đợt khớp lệnh chung lúc mở cửa trên HOSE, 9:00 đến 9:15. Mọi lệnh gom lại rồi khớp ở một giá duy nhất.'],
  [/\bATC\b/, 'ATC', 'Đợt khớp lệnh chung lúc đóng cửa, 14:30 đến 14:45. Giá khớp là giá đóng cửa của phiên.'],
  [/^trần\b|giá trần/i, 'Giá trần', 'Giá cao nhất được khớp trong phiên: hơn tham chiếu 7% ở HOSE, 10% ở HNX, 15% ở UPCoM.'],
  [/^sàn$|giá sàn/i, 'Giá sàn', 'Giá thấp nhất được khớp trong phiên: kém tham chiếu 7% ở HOSE, 10% ở HNX, 15% ở UPCoM.'],
  [/tham chiếu/i, 'Giá tham chiếu', 'Giá làm mốc để tính tăng giảm trong phiên. HOSE và HNX lấy giá đóng cửa phiên trước, UPCoM lấy giá bình quân phiên trước.'],
  [/T\+2|bán được từ|chưa về/i, 'T+2', 'Mua hôm nay thì trưa ngày làm việc thứ hai sau đó cổ phiếu mới về, bán được từ phiên chiều. Tiền bán cũng về lúc đó.'],
  [/khối ngoại|nước ngoài/i, 'Khối ngoại', 'Nhà đầu tư nước ngoài. Mua ròng là mua nhiều hơn bán.'],
  [/tự doanh/i, 'Tự doanh', 'Công ty chứng khoán mua bán bằng tiền của chính họ.'],
  [/chủ động/i, 'Mua, bán chủ động', 'Mua chủ động là chấp nhận ngay giá đang chào bán để khớp liền, cho thấy bên mua sốt ruột hơn. Bán chủ động thì ngược lại.'],
  [/chờ mua|chờ bán|sổ lệnh/i, 'Sổ lệnh', 'Các lệnh đang chờ ở ba mức giá tốt nhất mỗi bên. Lệnh chờ có thể bị rút bất cứ lúc nào nên đừng tin quá.'],
  [/\bP\/E\b/, 'P/E', 'Giá chia cho lợi nhuận một năm của mỗi cổ phiếu. P/E 10 nghĩa là trả 10 đồng cho mỗi đồng lãi một năm.'],
  [/\bP\/B\b/, 'P/B', 'Giá chia cho giá trị sổ sách của mỗi cổ phiếu. Hay dùng cho ngân hàng.'],
  [/\bROE\b/, 'ROE', 'Lợi nhuận một năm chia cho vốn của cổ đông. 15% trở lên, giữ được nhiều năm, là tốt.'],
  [/\bEPS\b/, 'EPS', 'Lợi nhuận một năm chia cho số cổ phiếu.'],
  [/vốn hóa/i, 'Vốn hóa', 'Giá một cổ phiếu nhân với số cổ phiếu đang lưu hành, tức là giá cả công ty.'],
  [/biên lãi/i, 'Biên lãi ròng', 'Trong 100 đồng doanh thu, công ty giữ lại được bao nhiêu đồng lãi.'],
  [/dừng lỗ/i, 'Dừng lỗ', 'Mức giá mà chạm tới là bán, dù lỗ. Đặt trước khi mua thì biết ngay sai sẽ mất bao nhiêu.'],
  [/mục tiêu/i, 'Mục tiêu', 'Mức giá bạn định chốt lãi. Nên xa hơn dừng lỗ ít nhất hai lần.'],
  [/so với rủi ro|theo rủi ro/i, 'Lãi so với rủi ro', 'Lãi chia cho số tiền chấp nhận mất lúc đặt dừng lỗ. 2 lần nghĩa là đúng thì được gấp đôi số có thể mất.'],
  [/rủi ro \(%|mỗi lệnh \(%/i, 'Rủi ro mỗi lệnh', 'Phần trăm tổng tài sản bạn chịu mất nếu một lệnh chạm dừng lỗ. 1% là mức hay dùng: sai 10 lần liền mới mất khoảng 10%.'],
  [/tỷ trọng/i, 'Tỷ trọng', 'Một mã chiếm bao nhiêu phần trăm tổng tài sản của bạn.'],
  [/giá vốn/i, 'Giá vốn', 'Giá mua trung bình, đã cộng phí.'],
  [/chưa chốt/i, 'Chưa chốt', 'Lãi hoặc lỗ trên giấy của các mã đang giữ. Bán rồi mới thành thật.'],
  [/đã chốt/i, 'Đã chốt', 'Lãi hoặc lỗ của các mã đã bán, sau phí và thuế.'],
  [/\bbeta\b/i, 'Beta', 'VN-Index đi 1% thì mã này hoặc danh mục thường đi bao nhiêu. Beta 1,3 là đi 1,3%, cả lúc lên lẫn lúc xuống.'],
  [/sụt giảm|sụt sâu/i, 'Đợt sụt sâu nhất', 'Từ đỉnh tới đáy, tài sản đã có lúc giảm nhiều nhất bao nhiêu phần trăm.'],
  [/phiên xấu|tháng xấu/i, 'Một phiên xấu', 'Mức lỗ mà 20 phiên mới có một phiên tệ hơn, tính từ giá trong quá khứ. Tương lai có thể tệ hơn nữa.'],
  [/tỷ lệ thắng|^thắng$/i, 'Tỷ lệ thắng', 'Bao nhiêu phần trăm lệnh có lãi. Thắng ít mà lãi to vẫn hơn thắng nhiều mà lãi nhỏ.'],
  [/hạng học máy/i, 'Hạng học máy', 'Bot học máy xếp mọi mã từ nhiều triển vọng tới ít triển vọng cho 20 phiên tới. Hạng 1 là đứng đầu.'],
  [/^điểm$|điểm quy tắc/i, 'Điểm quy tắc', 'Từ −100 tới 100, cộng các dấu hiệu xu hướng, đà và khối lượng. Từ 50 là nghiêng mua, từ −20 trở xuống là nghiêng bán.'],
  [/điểm nến/i, 'Điểm nến', 'Từ 0 tới 100, học từ các phiên có nến giống hôm nay trong quá khứ. Tác dụng nhỏ, đừng dùng một mình.'],
  [/\bVN30\b/, 'VN30', '30 cổ phiếu lớn và giao dịch nhiều nhất trên HOSE.'],
  [/\bUPCoM\b/i, 'UPCoM', 'Sàn cho công ty chưa niêm yết trên HOSE hay HNX. Biên độ rộng 15%, nhiều mã giao dịch thưa.'],
  [/VN-Index/i, 'VN-Index', 'Chỉ số chung của mọi cổ phiếu trên HOSE, công ty càng lớn càng ảnh hưởng nhiều.'],
  [/\bVIX\b/, 'VIX', 'Mức lo ngại của chứng khoán Mỹ, tính từ giá quyền chọn. Trên 30 là đang rất sợ.'],
  [/lợi suất/i, 'Lợi suất trái phiếu Mỹ', 'Lãi suất Chính phủ Mỹ phải trả. Tăng nhanh thì tiền có xu hướng rời các thị trường mới nổi như Việt Nam.'],
  [/cổ tức/i, 'Cổ tức', 'Tiền hoặc cổ phiếu công ty chia cho cổ đông. Ngày không hưởng quyền, giá tham chiếu bị trừ đúng phần chia.'],
  [/thanh khoản|giá trị, tỷ|giá trị khớp/i, 'Giá trị giao dịch', 'Bao nhiêu tiền đã đổi tay trong phiên. Quá thấp thì mua dễ mà bán khó.'],
  [/tăng trên mã giảm|^tăng \/ giảm|độ rộng/i, 'Độ rộng', 'Số mã tăng chia cho số mã giảm. Chỉ số tăng mà độ rộng dưới 1 nghĩa là chỉ vài mã lớn kéo.'],
  [/hơn bấm bừa/i, 'Hơn bấm bừa', 'Máy bấm mua bán ngẫu nhiên 2.000 lần với cùng số lần bấm như bạn. Đây là phần trăm số lần mà bạn hơn máy.'],
]
const WHERE = 'th,dt,.lab,label>span,.hint'
/** Gắn dấu cho các nhãn có trong từ điển. Trang vẽ lại liên tục nên chạy sau mỗi lần có phần mới, gom lại cho nhẹ. */
let wait = 0
export function mark() {
  if (wait) return
  wait = setTimeout(() => {
    wait = 0
    for (const el of $$(WHERE)) {
      if (el.closest('.kinds,.providers,.switch,.empty,nav')) continue
      const text = el.textContent.trim()
      if (el.dataset.word === text) continue
      el.dataset.word = text
      const k = text.length < 60 ? WORDS.findIndex(w => w[0].test(text)) : -1
      k < 0 ? el.removeAttribute('data-term') : el.dataset.term = k
    }
  }, 160)
}

let tip = null, timer = 0, next = null
function show(el) {
  const w = WORDS[el.dataset.term]
  if (!w || !el.isConnected) return
  hide()
  tip = document.createElement('div')
  tip.className = 'tip'
  tip.setAttribute('role', 'tooltip')
  tip.innerHTML = html`<b>${w[1]}</b>${w[2]}`
  ;(el.closest('dialog[open]') ?? document.body).append(tip)
  const r = el.getBoundingClientRect(), t = tip.getBoundingClientRect(), up = r.bottom + t.height + 12 > innerHeight
  tip.style.left = Math.max(8, Math.min(innerWidth - t.width - 8, r.left)) + 'px'
  tip.style.top = (up ? r.top - t.height - 6 : r.bottom + 6) + 'px'
}
export function hide() { clearTimeout(timer); tip?.remove(); tip = next = null }
const aim = el => { clearTimeout(timer); next = el; timer = setTimeout(() => show(el), 260) }
export function begin() {
  new MutationObserver(mark).observe(document.body, { childList: true, subtree: true })
  mark()
  document.addEventListener('pointerover', e => {
    if (e.pointerType !== 'mouse') return
    const el = e.target.closest?.('[data-term]')
    el ? aim(el) : (tip || next) && hide()
  })
  document.addEventListener('pointerdown', e => {
    const el = e.pointerType !== 'mouse' && !e.target.closest('button,input,select,textarea,a') && e.target.closest('[data-term]')
    el ? show(el) : hide()
  })
  document.addEventListener('scroll', () => tip ? hide() : next && aim(next), { capture: true, passive: true })
}
