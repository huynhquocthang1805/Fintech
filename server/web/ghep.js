// Trang ghép điện thoại: đổi mã dùng một lần lấy chìa khóa, xong thì vào thẳng sổ.
const f = document.getElementById('f'), err = f.querySelector('.err'), say = document.getElementById('say'), button = f.querySelector('button')
async function pair(code) {
  button.disabled = true
  err.textContent = ''
  const r = await fetch('/api/pair', { method: 'POST', headers: { 'X-App': 'so-giao-dich', 'Content-Type': 'application/json' }, body: JSON.stringify({ code }) }).catch(() => null)
  button.disabled = false
  if (r?.ok) { say.textContent = 'Đã ghép. Đang mở sổ…'; f.hidden = true; return location.replace('/') }
  err.textContent = r ? (await r.json().catch(() => ({}))).error || 'Chưa ghép được.' : 'Không nối được tới máy tính. Kiểm tra hai máy có cùng Wi-Fi không.'
}
f.onsubmit = e => { e.preventDefault(); const c = f.code.value.replace(/\D/g, ''); c.length === 8 ? pair(c) : err.textContent = 'Mã gồm 8 chữ số.' }
function start() {
  const m = location.hash.match(/^#ghep=([\w-]{10,60})$/)
  if (!m) return f.code.focus()
  history.replaceState(null, '', '/')
  pair(m[1])
}
addEventListener('hashchange', start)
start()
