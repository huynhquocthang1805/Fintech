// Phiên hôm nay: đường chỉ số và đường danh mục, độ rộng thị trường, và còn bao lâu nữa thì mở, đóng cửa. Crypto chạy cả ngày nên vẽ 24 giờ vừa qua.
import { $, S, api, base, dir, dm, html, num, price, slot, spct, tone, weekday } from './lib.js'
import { feed } from './live.js'
import { rail } from './glyph.js'

const AM = [540, 690], PM = [780, 900], GAP = .02
const share = (AM[1] - AM[0]) / (AM[1] - AM[0] + PM[1] - PM[0])
/** Vị trí ngang của một phút trong phiên, giờ nghỉ trưa thu lại còn một khe hẹp. */
export const place = m => m <= AM[1] ? Math.max(0, m - AM[0]) / (AM[1] - AM[0]) * (share - GAP / 2) : m < PM[0] ? share : Math.min(1, share + GAP / 2 + (m - PM[0]) / (PM[1] - PM[0]) * (1 - share - GAP / 2))
export const minute = iso => +iso.slice(11, 13) * 60 + +iso.slice(14, 16)

export const Session = {
  d: null, at: 0,
  async load() {
    const m = S.m, b = S.book, d = await api('today').catch(() => null)
    if (S.m !== m || S.book !== b) return
    this.d = d?.day ? d : null
    this.at = Date.now()
    this.paint()
  },
  /** Giá vừa đổi: nối thêm một điểm vào cuối đường. */
  tick() {
    this.step()
    if (Date.now() - this.at > 70_000 && !document.hidden) { this.at = Date.now(); this.load() }
    this.paint()
  },
  step() {
    const d = this.d, st = S.st, ix = d?.roll ? st?.index && [st.index.price, st.index.ref] : feed.ix.VNINDEX
    if (d && ix?.[1] && st && (d.roll || st.session !== 'closed' && d.day === st.now.slice(0, 10))) {
      const now = new Date(feed.at * 1000), m = Math.max(d.m.at(-1), Math.min(885, now.getHours() * 60 + now.getMinutes())), eq = st.summary.equity - st.summary.day
      const live = [ix[0] / ix[1] - 1, d.mine && eq > 0 ? st.summary.day / eq : null]
      if (d.live) { d.ix.pop(); d.m.pop(); d.mine?.pop() }
      d.ix.push(live[0]); d.m.push(d.m.at(-1) ?? m); d.mine?.push(live[1])
      d.live = true
    }
  },
  paint() {
    const el = $('[data-day]')
    if (!el) return
    const st = S.st, vn = S.m === 'vn', ix = vn ? feed.ix.VNINDEX : this.d?.crowd && [, , , , ...this.d.crowd], d = this.d, q = st.index
    if (!q?.ref || d && !vn !== !!d.roll) return slot(el, '')
    const w = Math.max(220, el.clientWidth - 2 * parseFloat(getComputedStyle(el).paddingLeft)), h = 158, ch = q.price / q.ref - 1
    slot(el, html`<div class="bar"><h2>${!vn ? '24 giờ qua' : st.session === 'closed' && d ? `Phiên ${d.day === st.now.slice(0, 10) ? 'hôm nay' : dm(d.day)}` : 'Phiên hôm nay'}</h2>${vn ? html`<span class="end sub">${clock(st)}</span>` : ''}</div>
      <p class="ixline"><b class="${dir(ch)}" data-px="hero-ix">${num(q.price, 2)}</b> <span class="${dir(ch)}">${spct(ch, 2)}</span> <span class="sub">${vn ? 'VN-Index' : 'Bitcoin'}</span>${d?.mine ? html`<span class="end"><span class="key" style="color:var(--mine)"></span><span class="sub">Danh mục</span> <b class="${dir(d.mine.at(-1))}">${spct(d.mine.at(-1), 2)}</b></span>` : ''}</p>
      ${d ? draw(d, w, h) : html`<p class="sub session-empty ${this.at ? '' : 'busy'}">${this.at ? 'Chưa có dữ liệu trong phiên.' : 'Đang lấy diễn biến trong phiên'}</p>`}
      ${ix?.[4] + ix?.[5] ? crowd(ix) : ''}
      ${d?.hot?.length ? html`<h3 class="hot">${vn ? 'Biến động mạnh trong phiên' : 'Biến động mạnh nhất'}</h3><ul class="movers ${vn ? '' : 'coin'}">${d.hot.map(r => { const x = { ...r, ...st.quotes[r.s] }; return html`<li><a class="sym" href="#phan-tich/${r.s}">${base(r.s)}</a>${rail(x, 150, 18)}<span class="${tone(x)}" data-px="hot-${r.s}">${price(x.price)}</span><span class="${tone(x)}">${spct(x.price / x.ref - 1, 2)}</span></li>` })}</ul>` : ''}`)
  },
}
/** Câu nói phiên đang ở đâu: còn bao lâu nữa đóng, mở. */
function clock(st) {
  const m = minute(st.now) + Math.floor((Date.now() - (S.got ?? Date.now())) / 60000), left = t => { const k = t - m; return k >= 60 ? `${Math.floor(k / 60)} giờ ${k % 60 ? `${k % 60} phút` : ''}` : `${k} phút` }
  if (st.session === 'open') return m < 690 ? `nghỉ trưa sau ${left(690)}` : m < 870 ? `ATC sau ${left(870)}` : m < 885 ? 'đang khớp ATC' : 'sắp đóng cửa'
  if (st.session === 'break') return `mở lại sau ${left(780)}`
  return st.next ? `mở cửa 9:00 ${st.next === st.now.slice(0, 10) ? 'hôm nay' : `${weekday(st.next)} ${dm(st.next)}`}` : ''
}
/** Đường chỉ số trong phiên. bare: chỉ có đường, không chữ, cho chỗ hẹp. */
export function draw(d, w, h, bare = false) {
  const all = [...d.ix, ...(d.mine ?? []), 0], pad = Math.max(.0012, (Math.max(...all) - Math.min(...all)) * .12), hi = Math.max(...all) + pad, lo = Math.min(...all) - pad
  const right = bare ? 8 : 46, W = w - right, foot = bare ? 2 : 18, H = h - foot, x = m => ((d.roll ? m / 1440 : place(m)) * W).toFixed(1), y = v => ((hi - v) / (hi - lo) * H).toFixed(1), zero = y(0)
  const path = a => 'M' + a.map((v, i) => `${x(d.m[i])} ${y(v)}`).join('L'), end = d.ix.length - 1, lx = x(d.m[end])
  const marks = d.roll ? quarters(d.start) : [[540, '9:00', 'start'], [690, '11:30', 'end'], [780, '13:00', 'start'], [885, '14:45', 'end']]
  return html`<svg class="day" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${d.roll ? 'Bitcoin' : 'VN-Index'} ${spct(d.ix[end], 2)} so với ${d.roll ? 'hôm qua' : 'tham chiếu'}">
    <defs><clipPath id="tren"><rect x="0" y="0" width="${w}" height="${zero}"/></clipPath><clipPath id="duoi"><rect x="0" y="${zero}" width="${w}" height="${(H - zero).toFixed(1)}"/></clipPath></defs>
    ${d.roll ? '' : html`<rect class="noon" x="${x(690)}" y="0" width="${(x(780) - x(690)).toFixed(1)}" height="${H}"/>`}
    <g clip-path="url(#tren)" class="up"><path class="fill" d="${path(d.ix)}L${lx} ${zero}L${x(d.m[0])} ${zero}Z"/><path class="ln" d="${path(d.ix)}"/></g>
    <g clip-path="url(#duoi)" class="down"><path class="fill" d="${path(d.ix)}L${lx} ${zero}L${x(d.m[0])} ${zero}Z"/><path class="ln" d="${path(d.ix)}"/></g>
    <path class="zero" d="M0 ${zero}H${W}"/>${bare ? '' : html`<text x="${W + 6}" y="${+zero + 4}">0%</text>`}
    ${d.mine ? html`<path class="me" d="${path(d.mine)}"/>` : ''}
    ${d.orders?.map(o => html`<path class="mark" d="M${x(o.m)} ${o.kind === 'buy' ? H : 0}l-5 ${o.kind === 'buy' ? 8 : -8}h10z"/>`)}
    <circle class="ping ${dir(d.ix[end])}" cx="${lx}" cy="${y(d.ix[end])}" r="4"/><circle class="head ${dir(d.ix[end])}" cx="${lx}" cy="${y(d.ix[end])}" r="4"/>
    ${d.mine ? html`<circle class="head mine" cx="${lx}" cy="${y(d.mine[end])}" r="3.500"/>` : ''}
    ${bare ? '' : marks.map(([m, t, a]) => html`<text x="${x(m)}" y="${h - 3}" text-anchor="${a}">${t}</text>`)}</svg>`
}
/** Mốc 0, 6, 12, 18 giờ rơi vào đâu trong 24 giờ vừa qua. */
function quarters(start) {
  const t = new Date(start * 1000), out = []
  t.setMinutes(0, 0, 0)
  for (t.setHours(Math.ceil((t.getHours() + 1) / 6) * 6); t / 1000 < start + 86400; t.setHours(t.getHours() + 6)) { const m = (t / 1000 - start) / 60; if (m > 40 && m < 1400) out.push([m, `${t.getHours()}:00`, 'middle']) }
  return out
}
/** Bao nhiêu mã tăng, bao nhiêu mã giảm, vẽ thành một thanh kéo co. */
const crowd = ix => html`<div class="crowd"><span class="up" style="flex:${ix[4]}"><b>${num(ix[4])}</b> tăng</span><span class="down" style="flex:${ix[5]}"><b>${num(ix[5])}</b> giảm</span></div>`
