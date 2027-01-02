// Bản đồ thị trường: mỗi mã một ô, to theo giá trị giao dịch, màu theo giá. Vị trí giữ nguyên giữa hai lần xếp để ô khỏi nhảy khi giá chạy.
// Tên ngành và ô đếm "+38" là nút: bấm vào là mở danh sách mọi mã của ngành đó (zone.js).
import { S, base, html, icon, num, price, spct } from './lib.js'
import { depth, squarify } from './glyph.js'

/** Mã có khớp lệnh trong phiên. Mã khớp vài trăm cổ phiếu giá rẻ thì giá trị làm tròn về 0 nhưng vẫn là có giao dịch. */
export const alive = (r, vn = S.m === 'vn') => vn ? r.vol > 0 : r.val > 1e5
const size = r => Math.max(r.val, 5e-4) ** .6, sum = l => l.reduce((a, r) => a + size(r), 0)
/** Ô rộng chừng này mới viết vừa tên mã. */
const roomy = (r, w, h) => { const n = r.rest ? Math.max(3, `+${r.rest.length}`.length) : base(r.s).length; return w - (r.rest ? 1 : 7) > n * (r.rest ? 8.8 : n > 4 ? 6.4 : 7.4) + 3 && h - 1 > 14 }
/** Giữ những mã còn đủ chỗ để đọc, các mã nhỏ hơn gom vào một ô đếm ở cuối ngành. Trả về [phần tử, phần diện tích]. */
function fit(list, area, least, group) {
  // ô đếm chỉ to ngang một ô nhỏ: đủ để bấm, không lấy chỗ của các mã
  const cell = (head, tail) => (area - (tail ? Math.min(area * .4, least * 1.5) : 0)) / head
  let k = list.length, head = sum(list), tail = 0
  while (k > 1 && size(list[k - 1]) * cell(head, tail) < least) { const s = size(list[--k]); head -= s; tail += s }
  if (list.length - k < 2) return list.map(r => [r, size(r)])
  const u = cell(head, tail)
  return [...list.slice(0, k).map(r => [r, size(r)]), [{ rest: list.slice(k).map(r => r.s), group }, (area - head * u) / u]]
}
/** Xếp chỗ: ngành lớn đứng trước, trong ngành mã lớn đứng trước. least: ô nhỏ nhất còn đọc được, tính bằng điểm ảnh vuông. */
export function arrange(rows, W, H, vn = S.m === 'vn', least = 900) {
  const by = new Map(), all = sum(rows), tiles = [], heads = []
  for (const r of rows) { const k = vn ? r.group || 'Khác' : ''; by.has(k) ? by.get(k).push(r) : by.set(k, [r]) }
  // ngành quá nhỏ sẽ thành những vạch mỏng không đọc được, nên gộp vào Khác
  const other = by.get('Khác') ?? [], of = other.length ? [''] : [], small = all * Math.max(.012, 3600 / (W * H))
  if (vn) for (const [k, l] of [...by]) if (k !== 'Khác' && sum(l) < small) { other.push(...l); of.push(k); by.delete(k) }
  if (other.length) by.set('Khác', other)
  const groups = [...by].map(([name, list]) => ({ name, list: list.sort((a, b) => b.val - a.val), size: sum(list), of: name === 'Khác' ? of.join('|') : name })).sort((a, b) => b.size - a.size)
  for (const [g, x, y, w, h] of squarify(groups, g => g.size, 0, 0, W, H)) {
    const top = vn && w > 60 && h > 48 ? 28 : 0
    if (top) heads.push({ name: g.name, of: g.of, n: g.list.length, x: x + 1, y, w: w - 4 })
    // còn ô nào quá hẹp để viết tên thì gom thêm mã nhỏ, cho tới khi ô nào cũng đọc được
    let put, need = least
    do { put = squarify(fit(g.list, (w - 2) * (h - top - 1), need, g), i => i[1], x + 1, y + top, w - 2, h - top - 1); need *= 1.12 } while (need < least * 6 && put.length > 2 && put.some(([[r], , , c, d]) => !roomy(r, c, d)))
    for (const [[r], a, b, c, d] of put) tiles.push([r, a, b, c, d])
  }
  return { W, H, tiles, heads }
}
const at = (x, y, w, h) => `left:${x.toFixed(1)}px;top:${y.toFixed(1)}px;width:${Math.max(0, w).toFixed(1)}px${h == null ? '' : `;height:${Math.max(0, h).toFixed(1)}px`}`
/** Ô đếm: bao nhiêu mã nhỏ nữa, kèm vạch cho biết trong đó mấy phần tăng, đứng, giảm. */
function more(r, a, b, c, d, look) {
  const n = [0, 0, 0]
  for (const s of r.rest) { const q = look?.(s); if (q) n[q.ch > 1e-9 ? 0 : q.ch < -1e-9 ? 2 : 1]++ }
  const say = `${num(r.rest.length)} mã nhỏ hơn: ${num(n[0])} tăng, ${num(n[1])} đứng, ${num(n[2])} giảm. Bấm để xem cả ngành`
  return html`<button type="button" class="more" data-nganh="${r.group.name}" data-of="${r.group.of}" title="${say}" aria-label="${r.group.name || 'Mọi coin'}, ${say}" style="${at(a, b, c - 1, d - 1)}"><b>+${num(r.rest.length)}</b>${c > 62 && d > 44 ? html`<small>mã nữa</small>` : ''}<span class="split3" aria-hidden="true">${n.map((v, i) => v ? html`<i class="${['up', 'ref', 'down'][i]}" style="flex:${v}"></i>` : '')}</span></button>`
}
/** look: tra dòng giá đang chạy của một mã, để đếm tăng giảm trong ô gộp. */
export function heat({ W, H, tiles, heads }, flash, look) {
  return html`<div class="heat" style="width:${W}px;height:${H}px">${heads.map(z => html`<button type="button" class="zone" data-nganh="${z.name}" data-of="${z.of}" title="Xem mọi mã của ngành này" style="${at(z.x, z.y, z.w)}"><span>${z.name}</span><i>${num(z.n)}</i>${icon('next')}</button>`)}${tiles.map(([r, a, b, c, d]) => {
    if (r.rest) return more(r, a, b, c, d, look)
    const n = base(r.s).length, fs = Math.max(n > 4 ? 10 : 11, Math.min(40, Math.sqrt(c * d) / 5.2, c / (n * .73 + 1.55))), show = roomy(r, c, d), big = show && d > fs * 2.5 && c > 46, full = big && fs > 19 && d > fs * 3.9 && c > 74
    return html`<a href="#phan-tich/${r.s}" aria-label="${base(r.s)}, ${price(r.price)}, ${spct(r.ch, 2)}" data-tile="${r.s}" class="${r.st ?? 'none'}" style="${at(a, b, c - 1, d - 1)};--k:${r.ch ? depth(r.ch) : 0}%">${show ? html`<b style="font-size:${fs.toFixed(0)}px">${base(r.s)}${big ? '' : r.ch > 0 ? '+' : r.ch < 0 ? '−' : '='}</b>` : ''}${full ? html`<span ${flash ? html`data-px="h-${r.s}"` : ''} style="font-size:${(fs * .56).toFixed(0)}px">${price(r.price)}</span>` : ''}${big ? html`<small style="font-size:${Math.max(11, fs * .5).toFixed(0)}px">${spct(r.ch, 2)}</small>` : ''}</a>` })}</div>`
}
