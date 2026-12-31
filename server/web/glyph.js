// Hình nhỏ dùng khắp nơi: cây nến của từng mã, đường giá thu nhỏ, biểu tượng trang, chia ô theo độ lớn.
import { S, html, icon, price, tone } from './lib.js'

/** Khoảng giá để vẽ: cổ phiếu từ sàn tới trần, crypto thì lấy quanh giá 24 giờ trước. */
function span(q) {
  if (q.ceil && q.floor) return [q.floor, q.ceil]
  const far = Math.max(.03, ...[q.h, q.l, q.price].filter(Boolean).map(v => Math.abs(v / q.ref - 1))) * 1.15
  return [q.ref * (1 - far), q.ref * (1 + far)]
}
const say = q => q.ceil ? `Sàn ${price(q.floor)}, tham chiếu ${price(q.ref)}, trần ${price(q.ceil)}. Hôm nay từ ${price(q.l || q.price)} đến ${price(q.h || q.price)}` : ''
function parts(q) {
  const [lo, hi] = span(q), at = v => Math.max(0, Math.min(1, (v - lo) / (hi - lo))), c = q.price, o = q.o || q.ref
  return { o: at(o), c: at(c), h: at(Math.max(q.h || c, c, o)), l: at(Math.min(q.l || c, c, o)), r: at(q.ref) }
}
/** Nến đứng: đỉnh khung là giá trần, đáy khung là giá sàn, vạch ngang là tham chiếu. */
export function candle(q, h = 34, w = 14) {
  if (!q?.price || !q.ref) return ''
  const p = parts(q), y = v => ((1 - v) * (h - 2) + 1).toFixed(1), m = w / 2, b = w * .56, top = Math.max(p.o, p.c), low = Math.min(p.o, p.c)
  return html`<svg class="nen ${tone(q)}" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${say(q)}"><path class="ref" d="M0 ${y(p.r)}H${w}"/><path class="tail" d="M${m} ${y(p.h)}V${y(p.l)}"/><rect x="${(m - b / 2).toFixed(1)}" y="${y(top)}" width="${b.toFixed(1)}" height="${Math.max(2, (top - low) * (h - 2)).toFixed(1)}"/></svg>`
}
/** Nến nằm trên đường ray sàn tới trần: trong bảng có nhiều chỗ ngang nên bước giá nhìn rõ hơn nến đứng. */
export function rail(q, w = 92, h = 16) {
  if (!q?.price || !q.ref) return ''
  const p = parts(q), x = v => (v * (w - 4) + 2).toFixed(1), left = Math.min(p.o, p.c), right = Math.max(p.o, p.c), m = h / 2
  return html`<svg class="ray ${tone(q)}" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${say(q)}"><title>${say(q)}</title><path class="way" d="M2 ${m}H${w - 2}"/><path class="ends" d="M2 ${m - 3}v6M${w - 2} ${m - 3}v6"/><path class="tail" d="M${x(p.l)} ${m}H${x(p.h)}"/><rect x="${x(left)}" y="${m - 4}" width="${Math.max(2, (right - left) * (w - 4)).toFixed(1)}" height="8"/><path class="ref" d="M${x(p.r)} ${m - 7}v14"/></svg>`
}
/** Đường giá nhỏ, chấm cuối là giá đang chạy. */
export function line(c, w = 96, h = 28, cls = '') {
  if (!c || c.length < 2) return ''
  const lo = Math.min(...c), hi = Math.max(...c), y = v => (hi === lo ? h / 2 : (hi - v) / (hi - lo) * (h - 6) + 3).toFixed(1), x = i => (i / (c.length - 1) * (w - 5) + 1).toFixed(1)
  return html`<svg class="line ${cls}" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true"><path d="M${c.map((v, i) => `${x(i)} ${y(v)}`).join('L')}"/><circle cx="${x(c.length - 1)}" cy="${y(c.at(-1))}" r="2.4"/></svg>`
}

export const sign = k => icon(k, 'sign')

/** Chia một khung thành các ô gần vuông theo độ lớn (Bruls, Huizing, van Wijk). Trả về [phần tử, x, y, rộng, cao]. */
export function squarify(items, size, x, y, w, h) {
  const out = [], list = items.filter(i => size(i) > 0)
  let left = list.reduce((a, i) => a + size(i), 0), k = 0
  while (k < list.length && w > .5 && h > .5) {
    const side = Math.min(w, h), area = w * h / left
    let row = 0, n = 0, worst = Infinity
    while (k + n < list.length) {
      const s = size(list[k + n]) * area, sum = row + s, max = size(list[k]) * area, min = s, bad = Math.max(side * side * max / (sum * sum), sum * sum / (side * side * min))
      if (n && bad > worst) break
      row = sum
      worst = bad
      n++
    }
    const thick = row / side
    let at = 0
    for (let i = k; i < k + n; i++) {
      const len = size(list[i]) * area / thick
      out.push(w >= h ? [list[i], x, y + at, thick, len] : [list[i], x + at, y, len, thick])
      at += len
    }
    left -= list.slice(k, k + n).reduce((a, i) => a + size(i), 0)
    if (w >= h) { x += thick; w -= thick } else { y += thick; h -= thick }
    k += n
  }
  return out
}
/** Độ đậm của ô theo mức đổi giá: đổi 5% trở lên là đậm hết cỡ. */
export const depth = (ch, m = S.m) => Math.round(34 + Math.min(Math.abs(ch) / (m === 'vn' ? .045 : .09), 1) * 66)
