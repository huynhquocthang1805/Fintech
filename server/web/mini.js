// Cửa sổ mini luôn nổi: chỉ số, mã đang giữ và lãi lỗ hôm nay, để ở góc màn hình khi làm việc khác.
import { $, S, api, base, dir, gain, html, icon, num, price, slot, spct, tone } from './lib.js'
import { rail, sign } from './glyph.js'
import { begin, feed, manner, tune, wire } from './live.js'
import { Session, draw as ridge } from './session.js'

manner.quiet = true
const box = $('[data-mini]')
let tall = 0, stale = false
const tools = () => { const to = S.m === 'vn' ? 'Xem crypto' : 'Xem cổ phiếu'; return html`<button class="icon slim" data-swap title="${to}" aria-label="${to}">${sign(S.m === 'vn' ? 'xu-huong' : 'bang-gia')}</button><button class="icon slim" data-open title="Mở phần mềm" aria-label="Mở phần mềm">${sign('full')}</button><button class="icon slim" data-shut title="Đóng" aria-label="Đóng cửa sổ mini">${icon('close')}</button>` }
function draw() {
  const st = S.st
  if (!st) return
  const vn = S.m === 'vn', ix = st.index, c = ix?.ref ? ix.price / ix.ref - 1 : 0, mine = st.positions.map(p => p.symbol), list = [...new Set([...mine, ...st.watch])].slice(0, Math.max(6, Math.min(9, mine.length))), s = st.summary, eq = s.equity - s.day
  slot(box, html`<header><div class="mini-benchmark"><span class="sub">${vn ? 'VN-Index' : 'Bitcoin'}</span><span class="${dir(c)}"><b data-px="ix">${num(ix?.price, 2)}</b> ${spct(c, 2)}</span></div>
      ${tools()}</header>
    ${Session.d && !Session.d.roll === vn ? ridge(Session.d, 276, 54, true) : ''}
    <ul aria-label="Mã đang giữ và theo dõi">${list.map(k => { const q = st.quotes[k]; return q?.price ? html`<li><button type="button" data-go="phan-tich/${k}" class="${mine.includes(k) ? 'mine' : ''}"><b>${base(k)}${mine.includes(k) ? html`<span class="hide"> đang giữ</span>` : ''}</b>${rail(q, 84, 14)}<span class="${tone(q)}" data-px="m-${k}">${price(q.price)}</span><span class="${tone(q)}">${q.ref ? spct(q.price / q.ref - 1, 2) : ''}</span></button></li>` : '' })}</ul>
    ${mine.length ? html`<footer><span class="sub">${st.session === 'closed' ? 'Phiên gần nhất' : 'Hôm nay'}</span><b class="${dir(s.day)}">${gain(s.day)}</b><span class="${dir(s.day)}">${eq > 0 ? spct(s.day / eq, 2) : ''}</span></footer>` : ''}${stale ? html`<p class="sub" data-error role="status">Đang hiện giá cũ. <button data-retry>Thử lại</button></p>` : ''}${feed.lost ? html`<p class="sub" style="padding:0 12px 8px">Mất kết nối, đang nối lại</p>` : ''}`)
  fit()
}
function fit() {
  const h = Math.ceil(box.getBoundingClientRect().height)
  if (h !== tall) { tall = h; window.desktop?.fit?.(h) }
}
box.onclick = e => {
  const b = e.target.closest('button')
  if (!b) return
  if ('retry' in b.dataset) return load()
  if ('swap' in b.dataset) { S.m = S.m === 'vn' ? 'crypto' : 'vn'; S.st = null; load() }
  if ('open' in b.dataset) window.desktop?.front?.('')
  if ('shut' in b.dataset) window.desktop ? window.desktop.mini() : close()
  if (b.dataset.go) window.desktop?.front?.(`${S.m}/${b.dataset.go}`)
}
async function load() {
  const m = S.m, st = await api('state').catch(() => null)
  if (m !== S.m) return
  if (!st) {
    if (!S.st) slot(box, html`<header><b class="mini-benchmark">${S.m === 'vn' ? 'Cổ phiếu' : 'Crypto'}</b>${tools()}</header><div class="cell" role="alert"><p>Chưa lấy được giá.</p><button data-retry>Thử lại</button></div>`)
    else { stale = true; draw() }
    fit()
    return
  }
  stale = false
  S.st = st
  S.got = Date.now()
  tune({})
  await Session.load()
  draw()
}
wire({ tick: () => { Session.step(); draw() }, turn: load })
addEventListener('storage', e => { if (e.key === 'theme') location.reload(); if (e.key === 'book') { S.book = JSON.parse(e.newValue ?? '"real"'); load() } })
begin()
load()
setInterval(load, 60_000)
