// Nhớ chỗ đang xem. Quay lại trang nào cũng về đúng tab, đúng chỗ đã cuộn tới, đúng phần đang mở. Tắt phần mềm mở lại cũng vào trang vừa rời.
import { $, $$, S, base, icon, load, save } from './lib.js'

const WALL = 'bang-dien', spots = new Map(), kept = []
let way = 'link', seq = history.state?.k ?? 0, here = null, last = 0, stop = null, before = '', name = ''

const keyOf = (view, arg) => `${S.m}.${view}.${view === 'phan-tich' ? arg || S.sym[S.m] : ''}`
/** Một phần gập nhận ra bằng dòng tiêu đề của nó, bỏ các con số vì số đổi theo giá. */
const label = d => d.querySelector('summary')?.textContent.replace(/[\d.,%+−-]+/g, '').replace(/\s+/g, ' ').trim() ?? ''

/** Rời trang: cất chỗ đang cuộn và những phần đang mở. */
export function leave() {
  stop?.()
  if (here) spots.set(here, { y: last, open: $$('main details[open]').map(label) })
  flush()
}
/** Vào trang. Bấm vào một mã hay một liên kết thì xem từ đầu; đi bằng thanh bên, nút lùi, hoặc đóng bảng điện thì về chỗ cũ. */
export function enter(view, arg) {
  const how = way, key = keyOf(view, arg), same = key === here
  way = 'link'
  here = key
  last = 0
  if (!history.state?.k) history.replaceState({ ...history.state, k: ++seq, from: name }, '')
  else seq = Math.max(seq, history.state.k)
  name = view === 'phan-tich' ? `Phân tích ${base(arg || S.sym[S.m])}` : document.title.split(' | ')[0]
  mark()
  if (view !== WALL) { before = location.hash || '#danh-muc'; save('last', before) }
  return how === 'top' || (how === 'link' && !same) ? null : spots.get(key) ?? null
}
/** Trang tải dần từng phần nên giữ chỗ cũ tới khi mọi phần đã hiện đủ. Người dùng cuộn hay bấm thì thôi ngay. */
export function settle(spot) {
  if (!spot || (!spot.y && !spot.open.length)) return
  const { y } = spot, want = [...spot.open], until = performance.now() + 9000, off = ['wheel', 'touchstart', 'pointerdown', 'keydown']
  let raf = 0, still = 0, tall = 0, same = 0
  const end = () => { cancelAnimationFrame(raf); for (const k of off) removeEventListener(k, end, true); if (stop === end) stop = null }
  for (const k of off) addEventListener(k, end, { capture: true, passive: true })
  stop = end
  const step = () => {
    if (want.length) for (const d of $$('main details:not([open])')) { const i = want.indexOf(label(d)); if (i >= 0) { want.splice(i, 1); d.open = true; still = 0 } }
    const room = document.documentElement.scrollHeight - innerHeight
    same = room === tall ? same + 1 : 0
    tall = room
    // trang giờ ngắn hơn lần trước một ít thì về cuối trang, còn đang tải dở thì đợi
    const to = room >= y - 1 ? y : room > y * .6 && same > 45 ? room : null
    if (to == null) still = 0
    else if (Math.abs(scrollY - to) > 1) { scrollTo(0, to); still = 0 } else still++
    last = y
    if (still > 70 || performance.now() > until) return end()
    raf = requestAnimationFrame(step)
  }
  step()
}

/** Trang đứng ngay trước trang này, để nút lùi nói rõ sẽ về đâu. Trang đầu tiên thì không có. */
export const from = () => history.state?.from || ''
function mark() {
  const b = $('[data-back]'), to = from()
  b.disabled = !to
  b.title = to ? `Quay lại ${to}${window.desktop ? ' (Alt và mũi tên trái)' : ''}` : 'Chưa có trang nào trước đó'
  b.setAttribute('aria-label', b.title)
}
/** Đóng bảng điện: lùi về trang vừa rời, còn mở thẳng vào bảng điện thì về trang xem lần trước. */
export function home() {
  way = 'back'
  if ((history.state?.k ?? 2) > 1) history.back()
  else location.replace(before || load('last', '#bang-gia'))
}
/** Vẽ lại chính trang này (đổi sổ, đổi thị trường, đổi màu) thì không coi là sang trang mới. */
export const again = () => { way = 'tab' }

// ----- lựa chọn của từng trang được giữ cả khi tắt phần mềm -----
/** fields: những trường của trang cần giữ. Bản lưu có kiểu khác với giá trị gốc thì bỏ. */
export function stays(page, name, fields) {
  const old = load(`trang.${name}`, {})
  for (const f of fields) if (f in old && typeof old[f] === typeof page[f] && Array.isArray(old[f]) === Array.isArray(page[f]) && old[f] !== null) page[f] = old[f]
  kept.push(() => save(`trang.${name}`, Object.fromEntries(fields.map(f => [f, page[f]]))))
}
export const flush = () => { for (const f of kept) f() }

export function begin() {
  history.scrollRestoration = 'manual'
  $('[data-back]').innerHTML = icon('prev')
  $('[data-back]').onclick = () => history.back()
  // trình duyệt có sẵn phím lùi, cửa sổ phần mềm thì không
  if (window.desktop) addEventListener('keydown', e => { if (e.altKey && !e.ctrlKey && e.key === 'ArrowLeft') { e.preventDefault(); if (from()) history.back() } if (e.altKey && !e.ctrlKey && e.key === 'ArrowRight') { e.preventDefault(); history.forward() } })
  if (!location.hash) { const h = load('last', ''); if (h && h !== '#' + WALL) history.replaceState(history.state, '', h) }
  addEventListener('scroll', () => { if (!stop) last = scrollY }, { passive: true })
  // mỗi mốc lịch sử đã ghé có số thứ tự riêng, nên gặp mốc có số là đang đi lùi hoặc tiến
  addEventListener('popstate', e => { if (e.state) way = 'back' })
  document.addEventListener('click', e => {
    const a = e.target.closest?.('a[href^="#"]')
    if (!a) return
    const tab = a.closest('nav,.dock,#more,.tools'), to = a.getAttribute('href').slice(1).split('/')[0]
    way = !tab ? 'link' : to === S.view ? 'top' : 'tab'
    if (way === 'top' && (location.hash || '#danh-muc') === a.getAttribute('href')) scrollTo({ top: 0, behavior: 'smooth' })
  }, true)
  addEventListener('pagehide', flush)
  document.addEventListener('visibilitychange', () => { if (document.hidden) flush() })
}
