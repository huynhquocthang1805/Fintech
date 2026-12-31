// Hình nhỏ dùng khắp nơi: cây nến của từng mã, đường giá thu nhỏ, biểu tượng trang, chia ô theo độ lớn.
import { S, html, price, tone } from './lib.js'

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

const NAV = {
  'danh-muc': 'M12 3v9l6.4 6.4A9 9 0 1 1 12 3zM15.500 3.700A9 9 0 0 1 20.900 10H15.500z',
  'bang-gia': 'M4 5h16v14H4zM4 9.700h16M4 14.300h16M10 5v14',
  'phan-tich': 'M7.500 3.500V7M7.500 15v5.500M5 7h5v8H5zM16.500 3.500V9M16.500 14v6.500M14 9h5v5h-5z',
  'xu-huong': 'M3 17l6-6 4 4 8-9M15.500 6H21v5.500',
  'tin-tuc': 'M4 5h12v14H6a2 2 0 0 1-2-2zM16 9h4v8a2 2 0 0 1-2 2h-2M7 9h6M7 12.500h6M7 16h3.500',
  'theo-doi': 'M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12zM12 9.200a2.800 2.800 0 1 0 0 5.600 2.800 2.800 0 0 0 0-5.600z',
  bot: 'M5 9h14v10.500H5zM12 9V5.500M12 5.500a1.200 1.200 0 1 0 0-2.400 1.200 1.200 0 0 0 0 2.400zM9.300 13v2M14.700 13v2M2.500 12.500v3.500M21.500 12.500v3.500',
  'nhat-ky': 'M4.200 13.500A8 8 0 1 0 6 6.600M5.500 3.500V7.500H9.500M12 8v4.500l3 2',
  'danh-gia': 'M4 20V11M9.300 20V4.500M14.700 20v-6.500M20 20V8',
  'thu-chien-luoc': 'M9 3.500h6M10 3.500v6l-5.300 9a1.600 1.600 0 0 0 1.400 2.400h11.800a1.600 1.600 0 0 0 1.400-2.400l-5.300-9v-6M7.700 15h8.600',
  hoc: 'M12 6.500C10 5 7 4.500 3.500 4.500v13c3.500 0 6.500.5 8.500 2 2-1.500 5-2 8.500-2v-13c-3.500 0-6.500.5-8.500 2zM12 6.500v13',
  'luyen-tap': 'M12 3.500a8.500 8.500 0 1 0 0 17 8.500 8.500 0 0 0 0-17zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 11.900v.2',
  'cai-dat': 'M4 7.500h9M17 7.500h3M4 16.500h3M11 16.500h9M15 5.500a2 2 0 1 0 0 4 2 2 0 0 0 0-4zM9 14.500a2 2 0 1 0 0 4 2 2 0 0 0 0-4z',
  choi: 'M6.500 8h11a4 4 0 0 1 4 4.300l-.4 3.900a2.400 2.400 0 0 1-4.300 1.200L15.500 15.500h-7l-1.300 1.900a2.400 2.400 0 0 1-4.300-1.200l-.4-3.900A4 4 0 0 1 6.500 8zM8 10.200v3.200M6.400 11.800h3.200M15.300 11h.1M17.500 12.800h.1',
  'bang-dien': 'M3.500 5h17v11.500h-17zM8.500 20h7M12 16.500V20M7 12.500V9.500M10.300 12.500V8M13.700 12.500v-2M17 12.500V9',
  mini: 'M3.500 5h17v14h-17zM12.500 12h6v5h-6z',
  tieng: 'M4 9.500v5h3.500L12 18.500v-13L7.500 9.500zM15.500 9a4.200 4.200 0 0 1 0 6M18 6.500a8 8 0 0 1 0 11',
  tat: 'M4 9.500v5h3.500L12 18.500v-13L7.500 9.500zM16 9.500l5 5M21 9.500l-5 5',
  full: 'M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5',
  less: 'M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5',
  them: 'M5 12h.01M12 12h.01M19 12h.01',
  nghe: 'M7 5l12 7-12 7z',
  dung: 'M7 6h10v12H7z',
  'nhin-lai': 'M4 5.500h16v14H4zM4 9.500h16M8 3.500v4M16 3.500v4M8 13.500l2.700 2.500 5-4.500',
  find: 'M10.500 4a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13zM15.500 15.500l5 5',
}
export const sign = k => html`<svg class="sign" viewBox="0 0 24 24" aria-hidden="true"><path d="${NAV[k]}"/></svg>`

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
