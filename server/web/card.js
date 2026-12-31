// Thẻ mã: rê chuột vào một mã ở bất kỳ đâu là hiện giá, nến đang chạy, đường 60 phiên và nút mua bán.
import { $, S, api, base, dir, gain, html, price, qty, short, slot, spct, tone } from './lib.js'
import { board } from './board.js'
import { candle, line } from './glyph.js'

const kept = new Map()
/** Giá và đường giá của vài mã. Nhớ 60 giây, thiếu mới hỏi máy chủ. */
export async function peek(list, m = S.m) {
  const now = Date.now(), miss = list.filter(s => !(now - (kept.get(m + s)?.at ?? 0) < 60_000))
  if (miss.length) {
    const got = await api('peek', { m, q: { s: miss.join(',') } }).catch(() => ({}))
    for (const s in got) kept.set(m + s, { at: now, ...got[s] })
  }
  return Object.fromEntries(list.filter(s => kept.has(m + s)).map(s => [s, kept.get(m + s)]))
}
/** Trang đang mở có bảng giá mọi mã chạy trực tiếp thì lấy ngay ở đó, khỏi đợi máy chủ. */
function near(s, m = S.m) {
  const r = board.live() && board.m === m && board.at.get(s)
  return r && r.price ? { name: r.name, ex: r.ex === 'UPCOM' ? 'UPCoM' : r.ex, group: r.group, quote: { price: r.price, ref: r.ref, ceil: r.ceil, floor: r.floor, o: r.o, h: r.h, l: r.l, vol: r.vol, val: r.val, traded: !!r.vol } } : null
}
export const quoteOf = (s, m = S.m) => S.st?.market === m && S.st.quotes[s]?.price ? { ...kept.get(m + s)?.quote, ...S.st.quotes[s] } : near(s, m)?.quote ?? kept.get(m + s)?.quote

let el = null, who = '', open = 0, shut = 0, from = null, next = null, pinned = false, spot = [0, 0]
const symbolOf = t => {
  const a = t.closest?.('a.sym,a.tile,a[data-tile],[data-peek]')
  if (!a || a.closest('.quote')) return null
  const s = a.dataset.peek || a.dataset.tile || decodeURIComponent(a.getAttribute('href') ?? '').split('/')[1]
  return s ? [a, s] : null
}
/** Đường giá kết thúc ở nửa dưới thì chữ 60 phiên đứng phía trên, để không che chỗ giá đang đứng. */
const low = c => c.at(-1) < (Math.max(...c) + Math.min(...c)) / 2
/** glance: đang rê trên bản đồ, thẻ chỉ để xem nên thay các nút bằng một dòng chỉ cách mở nút. */
function body(s, d, glance) {
  const q = quoteOf(s), p = S.st?.positions.find(x => x.symbol === s), watched = S.st?.watch.includes(s), c = q?.ref ? q.price / q.ref - 1 : null
  return html`<div class="card-top">${candle(q, 92, 24)}<div><p class="card-id"><b>${base(s)}</b> <span class="sub">${[d?.ex, d?.group].filter(Boolean).join(', ')}</span></p><p class="sub name">${d?.name}</p>
      <p class="card-px ${tone(q)}"><b data-px="card-${s}">${price(q?.price)}</b> ${c == null ? '' : spct(c, 2)}</p></div></div>
    ${!d?.spark ? html`<div class="card-line"></div>` : d.spark.length > 1 ? html`<div class="card-line">${line(d.spark, 252, 54)}<span class="sub ${low(d.spark) ? 'over' : ''}">60 phiên</span></div>` : ''}
    ${p ? html`<p>Đang giữ ${qty(p.qty)}, <b class="${dir(p.pnl)}">${gain(p.pnl)} (${spct(p.ret)})</b></p>` : q?.vol ? html`<p class="sub">${S.m === 'crypto' && q.val ? `Giá trị 24 giờ ${short(q.val)} USDT` : `Khối lượng hôm nay ${short(q.vol)}`}</p>` : ''}
    ${glance ? html`<p class="sub">Bấm để phân tích. Chuột phải để mua, bán, đặt cảnh báo.</p>` : html`<div class="bar"><button class="slim buy" data-do="buy" data-symbol="${s}">Mua</button>${p ? html`<button class="slim sell" data-do="sell" data-symbol="${s}">Bán</button>` : ''}<button class="slim" data-do="alert" data-symbol="${s}" data-price="${q?.price}">Cảnh báo</button><button class="slim" data-do="watch" data-symbol="${s}" data-on="${watched ? '' : 1}">${watched ? 'Bỏ theo dõi' : 'Theo dõi'}</button></div>`}`
}
/** Trên bản đồ thẻ đi theo con trỏ. Trong bảng thì nằm bên cạnh mã, không che mã ở các dòng dưới. Trong danh sách ngành thì nằm ngoài danh sách. */
function place(a, tile) {
  const t = el.getBoundingClientRect(), W = innerWidth, H = innerHeight
  let x, y
  if (tile) { const [px, py] = spot; x = px + 20 + t.width < W - 8 ? px + 20 : px - 20 - t.width; y = py + 18 + t.height < H - 8 ? py + 18 : Math.max(8, py - 18 - t.height) } else {
    const r = a.getBoundingClientRect(), list = a.closest('#zone')?.getBoundingClientRect(), own = a.classList.contains('tile'), wide = own && r.width > 160
    x = list ? list.left - t.width - 10 : wide ? Math.min(r.right - 20, W - t.width - 10) : r.right + 12 + t.width < W - 8 ? r.right + 12 : r.left - t.width - 12
    y = wide ? r.top + 12 : r.top - 16
    if (x < 8 || (own && !wide)) { x = Math.min(r.left, W - t.width - 10); y = r.bottom + t.height + 10 < H ? r.bottom + 6 : r.top - t.height - 6 }      // hai bên đều chật thì nằm dưới hoặc trên
  }
  el.style.left = Math.max(8, x) + 'px'
  el.style.top = Math.max(8, Math.min(y, H - t.height - 8)) + 'px'
}
function put(a, s, d, pin) {
  hide()
  const glance = !!a.dataset.tile && !pin
  from = a; who = s; pinned = !!pin
  el = document.createElement('aside')
  el.className = `card${glance ? ' glance' : ''}`
  slot(el, body(s, d, glance))
  document.body.append(el)
  place(a, !!a.dataset.tile)
  if (pin) return $('button', el)?.focus({ preventScroll: true })
  el.onpointerenter = () => clearTimeout(shut)
  el.onpointerleave = later
}
async function show(a, s, pin) {
  const old = kept.get(S.m + s), quick = Date.now() - (old?.at ?? 0) < 60_000 ? old : near(s), glance = !!a.dataset.tile && !pin
  if (quick?.quote && a.isConnected) put(a, s, quick, pin)      // có giá sẵn thì hiện liền, đường 60 phiên tới sau
  if (glance && quick && !quick.spark) { await new Promise(f => setTimeout(f, 110)); if (from !== a) return }      // lướt qua hàng chục ô thì khỏi hỏi máy chủ từng ô
  const d = (await peek([s]))[s]
  if (from !== a) return
  if (el && who === s) return void (d?.quote && slot(el, body(s, d, glance)))
  if (!a.isConnected || !d?.quote) return from = null
  put(a, s, d, pin)
}
export function hide() { clearTimeout(open); clearTimeout(shut); el?.remove(); el = from = next = null; who = ''; pinned = false }
/** Hẹn mở thẻ sau một nhịp, để lướt chuột ngang qua thì thẻ không bật lên. */
function aim(got, ms) { clearTimeout(open); next = got; from = got[0]; open = setTimeout(() => { next = null; show(...got) }, ms) }
const later = () => { if (pinned) return; clearTimeout(shut); shut = setTimeout(hide, 220) }
/** Giá vừa đổi thì thẻ đang mở cũng chạy theo. */
export function tick() { if (el && who) slot(el, body(who, kept.get(S.m + who) ?? near(who), el.classList.contains('glance'))) }
export function begin() {
  if (!matchMedia('(hover:hover) and (pointer:fine)').matches) return
  document.addEventListener('pointerover', e => {
    if (e.pointerType !== 'mouse' || pinned || el?.contains(e.target)) return
    const got = symbolOf(e.target)
    spot = [e.clientX, e.clientY]
    if (!got) { clearTimeout(open); next = null; if (!el) from = null; return el && later() }
    if (got[0] === from) return clearTimeout(shut)
    clearTimeout(shut)
    aim(got, got[0].dataset.tile ? el ? 0 : 90 : el ? 120 : 380)      // trên bản đồ thì rê tới đâu thẻ đổi tới đó
  })
  document.addEventListener('pointermove', e => { if (from?.dataset.tile && !pinned) { spot = [e.clientX, e.clientY]; if (el) place(from, true) } }, { passive: true })
  document.addEventListener('contextmenu', e => {
    const got = symbolOf(e.target)
    if (!got?.[0].dataset.tile) return
    e.preventDefault()
    spot = [e.clientX - 10, e.clientY - 10]
    hide()
    from = got[0]
    show(...got, true)
  })
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && pinned) { e.preventDefault(); e.stopImmediatePropagation(); hide() } }, true)
  document.addEventListener('click', e => { if (el && !el.contains(e.target)) { if (pinned && e.target.closest?.('a[data-tile]')) { e.preventDefault(); e.stopPropagation() } hide() } else if (el && e.target.closest('button')) setTimeout(hide) }, true)
  document.addEventListener('scroll', () => el ? hide() : next && aim(next, 380), { capture: true, passive: true })
  document.documentElement.addEventListener('pointerleave', () => el && later())
  addEventListener('hashchange', hide)
}
