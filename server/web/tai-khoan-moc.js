// Phần bản web gắn thêm vào trang sổ. server/cloud/gate.py chèn file này vào index.html, bản trên máy cá nhân không dùng tới.
import { $, html } from './lib.js'

if (new URLSearchParams(location.search).has('lai')) history.replaceState(history.state, '', location.pathname + location.hash)      // dấu của trang đăng nhập, xem tai-khoan.js

// Người dùng vừa đổi ở thẻ khác, hoặc bấm Quay lại sau khi đăng xuất: đừng để số liệu của người trước nằm trên màn hình, và đừng ghi lại chỗ người đó đang xem.
const anew = () => { Storage.prototype.setItem = () => {}; location.reload() }
addEventListener('storage', e => { if (e.key === 'phien') anew() })
addEventListener('pagehide', e => { if (e.persisted) document.documentElement.style.visibility = 'hidden' })
addEventListener('pageshow', e => { if (e.persisted) anew() })

// Vài câu trong hộp kết nối AI nói về phần mềm trên máy cá nhân, bản web không có Ollama và chỉ nhận địa chỉ https công khai.
const dlg = $('#dlg'), watch = () => eye.observe(dlg, { childList: true, subtree: true })
function adapt() {
  const list = $('[data-list].providers', dlg), base = $('[name=base]', dlg), key = $('[name=key]', dlg), lead = $('form>.sub', dlg)
  if (!list) return
  if (base) base.placeholder = 'https://api.groq.com/openai/v1'
  if (key?.placeholder.startsWith('Đã lưu')) key.placeholder = 'Đã lưu trên máy chủ. Để trống nếu không đổi.'
  if (lead && !('web' in lead.dataset)) {
    lead.dataset.web = ''
    lead.textContent = `${lead.textContent.replace(/ [^.]*Ollama[^.]*\./g, '').trim()} Khóa của bạn được mã hóa trên máy chủ, không hiện lại và không dùng cho việc của người khác.`
  }
}
const eye = new MutationObserver(() => { eye.disconnect(); adapt(); watch() })      // ngắt trước khi sửa, không thì tự thấy chỗ mình vừa sửa rồi sửa mãi
watch()

const me = await fetch('/api/me').then(r => r.json()).catch(() => null)
if (me?.in) {
  const entry = () => {
    const a = document.createElement('a')
    a.href = '/tai-khoan' + (me.waiting ? '#quan-tri' : '')
    a.className = 'tk-moc'
    a.title = me.waiting ? `Tài khoản, ${me.waiting} đơn chờ duyệt` : `Tài khoản của ${me.name}`
    a.innerHTML = html`<svg class="sign" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4.500 20c.8-3.600 3.800-5.500 7.500-5.500s6.700 1.900 7.500 5.500"/></svg>${me.waiting ? html`<b>${me.waiting}</b>` : ''}`
    return a
  }
  document.documentElement.dataset.vai = me.role      // tai-khoan-moc.css ẩn các nút chỉ dành cho quản trị viên
  const side = entry()
  side.setAttribute('aria-label', side.title)
  $('.tools').prepend(side)
  // bảng Mọi trang trên điện thoại được vẽ lại mỗi lần mở
  $('[data-more]')?.addEventListener('click', () => {
    const a = entry(), text = document.createElement('span')
    text.textContent = 'Tài khoản'
    a.append(text)
    $('#more .grid')?.append(a)
  })
}
