// Danh sách mọi mã của một ngành: bấm tên ngành hoặc ô đếm trên bản đồ là mở. Ô trên bản đồ nhỏ mấy thì ở đây cũng đọc được đủ, giá chạy ngay trong danh sách.
import { $, $$, S, base, brief, html, icon, num, price, seg, slot, spct } from './lib.js'
import { board } from './board.js'
import { rail } from './glyph.js'
import { alive } from './heat.js'

const box = $('#zone'), WAYS = [['val', 'Giá trị'], ['up', 'Tăng'], ['down', 'Giảm'], ['az', 'A đến Z']]
const STATES = [['ceil', 'trần'], ['up', 'tăng'], ['ref', 'đứng'], ['down', 'giảm'], ['floor', 'sàn']]
let now = null, was = null, due = 0, by = 'val'      // now: ngành đang mở. was: ngành đang mở lúc rời trang bằng cách bấm vào một mã

const vn = () => S.m === 'vn'
const name = z => z.name || 'Mọi coin'
/** Mọi ngành đang có, để chuyển sang ngành khác ngay trong danh sách. */
const groups = () => [...new Set(board.rows.map(r => r.group).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'vi'))
function rows() {
  const of = new Set(now.of), all = vn() ? board.rows.filter(r => of.has(r.group || '')) : board.rows.slice(), some = r => alive(r)
  const val = r => r.val || r.val20 / 1e6 || 0, way = { val: (a, b) => val(b) - val(a), up: (a, b) => b.ch - a.ch, down: (a, b) => a.ch - b.ch, az: (a, b) => a.s < b.s ? -1 : 1 }[by]
  return all.sort((a, b) => by === 'az' ? way(a, b) : some(b) - some(a) || way(a, b) || val(b) - val(a))      // mã chưa khớp lệnh nào thì xuống cuối
}
/** Trong ngành ngân hàng thì mã nào cũng bắt đầu bằng chữ Ngân hàng, bỏ đi để còn đọc được phần khác nhau. */
const short = r => brief(r.name).replace(now.of.length === 1 && now.of[0] === 'Ngân hàng' ? /^Ngân hàng (?=.{4})/ : /^$/, '')
const worth = r => !r.val ? '' : vn() ? `${num(r.val, r.val >= 100 ? 0 : 1)} tỷ` : `${num(r.val / 1e6, r.val >= 1e8 ? 0 : 1)} tr`
function draw() {
  if (!now || !box.open) return
  const list = rows(), live = list.filter(r => r.vol || !vn()), sum = l => l.reduce((a, r) => a + (r.val || 0), 0), total = sum(board.rows), mine = sum(list), many = new Set(list.map(r => r.group)).size > 1
  slot($('[data-top]', box), html`${vn() ? html`<select name="zone" aria-label="Ngành đang xem">${now.of.length > 1 || !now.of[0] ? html`<option value="" selected>${name(now)}</option>` : ''}${groups().map(g => html`<option value="${g}" ${now.of.length === 1 && now.of[0] === g ? html`selected` : ''}>${g}</option>`)}</select>` : html`<h2>${name(now)}</h2>`}
    <button type="button" class="icon" data-shut aria-label="Đóng danh sách" title="Đóng">${icon('close')}</button>`)
  const pick = $('[name=zone]', box)
  if (pick) pick.value = now.of.length === 1 ? now.of[0] : ''
  slot($('[data-sum]', box), html`<p class="sub">${num(live.length)} mã có giao dịch${list.length > live.length ? `, ${num(list.length - live.length)} mã chưa khớp` : ''}.${mine > 0 && vn() ? ` Giá trị ${num(mine)} tỷ, bằng ${num(mine / total * 100)}% cả thị trường.` : ''}</p>
    <div class="crowd">${STATES.map(([k, v]) => { const n = live.filter(r => r.st === k).length; return n ? html`<span class="${k}" style="flex:${n}" title="${num(n)} mã ${v}"><b>${num(n)}</b>${n > live.length * .13 ? ` ${v}` : ''}</span>` : '' })}</div>
    ${seg('by', by, WAYS, 'Xếp theo')}`)
  slot($('[data-rows]', box), list.length ? html`${list.map(r => html`<li class="${r.vol || !vn() ? '' : 'idle'}"><a class="sym" href="#phan-tich/${r.s}">${base(r.s)}</a><span class="name" title="${r.name}">${short(r)}${many && r.group ? html`<small>${r.group}</small>` : ''}</span>${r.vol || !vn() ? rail(r, 60, 14) : html`<span></span>`}<span class="${r.st}" data-px="z-${r.s}">${price(r.price)}</span><span class="${r.st}">${r.vol || !vn() ? spct(r.ch, 2) : ''}</span><span class="sub">${worth(r)}</span>
    <button type="button" class="icon slim" data-do="watch" data-symbol="${r.s}" data-on="${r.mine ? '' : 1}" aria-label="${r.mine ? 'Bỏ theo dõi' : 'Theo dõi'} ${base(r.s)}" title="${r.mine ? 'Bỏ theo dõi' : 'Thêm vào Của tôi'}">${icon(r.mine ? 'good' : 'plus')}</button></li>`)}` : html`<li class="sub">Chưa có mã nào.</li>`)
}
export function open(zone, of) {
  now = { name: zone, of: String(of ?? zone).split('|') }
  if (!box.open) {
    box.innerHTML = html`<header data-top></header><div data-sum></div><ul class="zone-rows" data-rows tabindex="-1"></ul>${vn() ? html`<footer><button type="button" class="slim" data-table>Mở ở dạng bảng</button></footer>` : ''}`
    box.show()
  }
  box.classList.toggle('coin', !vn())
  draw()
  const l = $('[data-rows]', box)
  l.scrollTop = 0
  l.focus({ preventScroll: true })
}
export const shut = () => { if (box.open) box.close() }
export const isOpen = () => box.open
/** Giá vừa đổi thì danh sách đang mở đổi theo, mỗi giây một lần là vừa mắt. */
export function tick() { if (box.open) due ||= setTimeout(() => { due = 0; draw() }, 1000) }
export const again = () => draw()

export function begin() {
  document.addEventListener('click', e => {
    const z = e.target.closest?.('[data-nganh]')
    if (z) { e.preventDefault(); return box.open && now?.name === z.dataset.nganh && now.of.join('|') === z.dataset.of ? shut() : open(z.dataset.nganh, z.dataset.of) }
    if (!box.contains(e.target)) return
    const b = e.target.closest('[data-by]')
    if (b) { by = b.dataset.by; draw(); $('[data-rows]', box).scrollTop = 0 }
    if (e.target.closest('[data-shut]')) shut()
    if (e.target.closest('a[href^="#phan-tich/"]')) was = { view: S.view, m: S.m, name: now.name, of: now.of.join('|'), top: $('[data-rows]', box).scrollTop }      // xem một mã rồi lùi lại thì danh sách vẫn mở đúng chỗ
    if (e.target.closest('[data-table]')) { const g = now.of.length === 1 ? now.of[0] : ''; shut(); board.only(g); location.hash === '#bang-gia' ? board.again() : location.hash = 'bang-gia' }
  })
  box.addEventListener('change', e => { if (e.target.name === 'zone' && e.target.value) open(e.target.value) })
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && box.open && !$$('dialog[open]').some(d => d !== box)) { e.preventDefault(); e.stopImmediatePropagation(); shut() } }, true)
  box.addEventListener('close', () => { now = null; clearTimeout(due); due = 0 })
  addEventListener('hashchange', shut)
}
/** Lùi về trang có bản đồ thì mở lại danh sách đang xem dở. */
export function back() {
  const w = was
  was = null
  if (!w || w.view !== S.view || w.m !== S.m || !board.rows.length) return
  open(w.name, w.of)
  $('[data-rows]', box).scrollTop = w.top
}
export const forget = () => { was = null }
