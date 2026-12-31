// Quạt dự báo: phía sau là giá đã đi, phía trước là khoảng giá có thể tới. Càng đậm càng dễ xảy ra. Màu trung tính vì quạt không nói lên hay xuống.
import { html, num, pct, price, slot, spct } from './lib.js'

const BANDS = [[0, 6, .13], [1, 5, .2], [2, 4, .3]]      // 9 trên 10, 8 trên 10, 5 trên 10 lần

/** Giá ở phiên thứ h tới, mức phân vị thứ k: nối giữa các mốc theo căn bậc hai của thời gian. */
export function at(f, now, h, k) {
  if (h <= 0) return now
  let i = f.h.findIndex(x => x >= h)
  if (i < 0) i = f.h.length - 1
  const b = Math.sqrt(f.h[i]), a = i ? Math.sqrt(f.h[i - 1]) : 0, pa = i ? f.q[i - 1][k] : now, w = Math.min(1, (Math.sqrt(h) - a) / (b - a))
  return Math.exp(Math.log(pa) * (1 - w) + Math.log(f.q[i][k]) * w)
}

const P = [.0005, .05, .1, .25, .5, .75, .9, .95, .9995]
/** Khả năng giá chạm mốc v ít nhất một lần trong 20 phiên: gấp đôi khả năng đóng cửa ở phía bên kia mốc (nguyên lý phản xạ).
    Đối chiếu trên 95 nghìn trường hợp thật từ 2015: nói 47% thì thật là 48%, nói 27% thì thật là 28%. */
export function touch(f, now, v) {
  const row = f?.q[f.h.indexOf(20)]
  if (!row || !(v > 0) || !(now > 0)) return null
  const q = row.map(a => Math.log(a / now)), x = [q[0] * 3.7, ...q, q[6] * 3.4], y = Math.log(v / now)
  let i = x.findIndex(a => a >= y), p = i < 0 ? P[8] : i === 0 ? P[0] : P[i - 1] + (P[i] - P[i - 1]) * (y - x[i - 1]) / (x[i] - x[i - 1])
  return Math.min(1, 2 * (v < now ? p : 1 - p))
}

/** hist: giá đóng cửa các phiên đã qua, cũ trước. f: {h, q}. o: {ahead, height, fmt, name, real: giá thật từ lúc dự báo}. */
export function fan(el, hist, f, o = {}) {
  if (!el || !f || hist.length < 2) return
  const ahead = o.ahead ?? 20, H = o.height ?? 250, fmt = o.fmt ?? (x => price(x)), now = hist.at(-1), n = hist.length
  let hover = null
  const draw = () => {
    if (!el.isConnected) return
    const W = Math.max(280, el.clientWidth), right = 74, top = 14, foot = 24, w = W - right, h = H - top - foot, real = o.real ?? []
    const all = [...hist, ...real, at(f, now, ahead, 0), at(f, now, ahead, 6)], lo = Math.min(...all), hi = Math.max(...all), pad = (hi - lo) * .06 || now * .01
    const X = i => i / (n - 1 + ahead) * w, Y = v => top + (hi + pad - v) / (hi - lo + 2 * pad) * h, P = (i, v) => `${X(i).toFixed(1)} ${Y(v).toFixed(1)}`
    const steps = Array.from({ length: 25 }, (_, i) => (i / 24) ** 1.6 * ahead)
    const band = (a, b) => `M${steps.map(s => P(n - 1 + s, at(f, now, s, b))).join('L')}L${steps.toReversed().map(s => P(n - 1 + s, at(f, now, s, a))).join('L')}Z`
    const ends = [[5, 'cao'], [3, 'giữa'], [1, 'thấp']].map(([k, t]) => ({ y: Y(at(f, now, ahead, k)), v: at(f, now, ahead, k), t }))
    for (let i = 1; i < 3; i++) ends[i].y = Math.max(ends[i].y, ends[i - 1].y + 28)      // khoảng hẹp thì nhãn không đè nhau
    const over = Math.max(0, ends[2].y - (H - foot - 4))
    const s = hover == null ? null : Math.max(-(n - 1), Math.min(ahead, Math.round(hover / w * (n - 1 + ahead) - (n - 1))))
    const past = s != null && s <= 0
    slot(el, html`<svg class="fan" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${o.name ?? 'Dự báo'}: sau ${ahead} phiên, 8 trên 10 lần giá nằm trong ${fmt(ends[2].v)} đến ${fmt(ends[0].v)}">
      ${BANDS.map(([a, b, q]) => html`<path class="band" style="opacity:${q}" d="${band(a, b)}"/>`)}
      <path class="mid" d="M${steps.map(s => P(n - 1 + s, at(f, now, s, 3))).join('L')}"/><path class="now" d="M${X(n - 1).toFixed(1)} ${top}V${H - foot}"/>
      <path class="went" d="M${hist.map((v, i) => P(i, v)).join('L')}"/>${real.length > 1 ? html`<path class="went real" d="M${real.map((v, i) => P(n - 1 + i, v)).join('L')}"/>` : ''}
      <circle cx="${X(n - 1).toFixed(1)}" cy="${Y(now).toFixed(1)}" r="3.5"/>
      ${ends.map(e => html`<text x="${w + 8}" y="${(e.y - over + 4).toFixed(1)}"><tspan class="v">${fmt(e.v)}</tspan><tspan x="${w + 8}" dy="13">${e.t}</tspan></text>`)}
      <text x="${(X(n - 1) + (w - X(n - 1) < 110 ? 2 : 0)).toFixed(1)}" y="${H - 6}" text-anchor="${w - X(n - 1) < 110 ? 'end' : 'middle'}">${o.today ?? 'hôm nay'}</text><text x="0" y="${H - 6}">${n - 1} phiên trước</text><text x="${w}" y="${H - 6}" text-anchor="end">${ahead} phiên tới</text>
      ${s == null ? '' : html`<path class="hair" d="M${X(n - 1 + s).toFixed(1)} ${top}V${H - foot}"/>`}</svg>
      <p class="fan-say">${s == null ? html`Vùng đậm nhất chứa một nửa số lần, cả quạt chứa 9 trên 10 lần.` : past ? html`${s ? `${-s} phiên trước` : 'Hôm nay'}: <b>${fmt(hist[n - 1 + s])}</b>`
        : html`Sau ${s} phiên, 8 trên 10 lần giá nằm trong <b>${fmt(at(f, now, s, 1))}</b> đến <b>${fmt(at(f, now, s, 5))}</b> (${spct(at(f, now, s, 1) / now - 1)} đến ${spct(at(f, now, s, 5) / now - 1)}).`}</p>`)
  }
  const move = e => { const r = el.getBoundingClientRect(); hover = e.clientX - r.left; draw() }
  el.onpointermove = move
  el.onpointerdown = move
  el.onpointerleave = () => { hover = null; draw() }
  el.watch?.disconnect()
  el.watch = new ResizeObserver(() => draw())
  el.watch.observe(el)
  draw()
}

/** Thanh nhỏ của một lần dự báo cũ: khoảng đã nói và giá thật đang ở đâu trong khoảng đó. */
export function spot(low, high, from, now) {
  if (low == null || now == null) return ''
  const a = Math.min(low, now, from), b = Math.max(high, now, from), x = v => ((v - a) / (b - a || 1) * 116 + 2).toFixed(1), out = now < low || now > high
  return html`<svg class="spot ${out ? 'out' : ''}" viewBox="0 0 120 16" width="120" height="16" role="img" aria-label="${out ? 'Ra ngoài khoảng dự báo' : 'Trong khoảng dự báo'}"><path class="way" d="M${x(low)} 8H${x(high)}"/><path class="from" d="M${x(from)} 3v10"/><circle cx="${x(now)}" cy="8" r="4"/></svg>`
}
export const chance = p => pct(p, 0)
export const points = x => num(x, 0)
