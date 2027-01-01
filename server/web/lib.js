// Dùng chung: trạng thái, định dạng số kiểu Việt Nam, khuôn HTML tự thoát ký tự, gọi máy chủ.

export const $ = (s, r = document) => r.querySelector(s)
export const $$ = (s, r = document) => [...r.querySelectorAll(s)]

export const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d } catch { return d } }
export const save = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)) } catch {} }

export const S = {
  m: load('market', 'vn'), book: load('book', 'real'), view: 'danh-muc', st: null, ai: null, names: { vn: null, crypto: null },
  sym: load('sym', { vn: 'FPT', crypto: 'BTCUSDT' }), tf: load('tf', { vn: '1d', crypto: '1d' }), osc: load('osc', 'rsi'), marks: load('marks', true), zone: load('zone', true), cone: load('cone', true),
}
export const unit = (m = S.m) => m === 'vn' ? 1000 : 1
/** Bản web cho nhiều người: trang mở từ máy chủ, server/cloud/gate.py đánh dấu vào thẻ html. */
export const SITE = document.documentElement.dataset.noi === 'may-chu'
/** Trang không mở trên chính máy giữ sổ: điện thoại qua Wi-Fi, hoặc bản web. */
export const AWAY = SITE || !['127.0.0.1', 'localhost'].includes(location.hostname)

// ---------- số ----------
const memo = {}
const nf = d => memo[d] ??= new Intl.NumberFormat('vi-VN', { minimumFractionDigits: d, maximumFractionDigits: d })
export function num(x, d = 0) {
  if (x == null || !Number.isFinite(x)) return '–'
  const s = nf(d).format(x)
  return /[1-9]/.test(s) ? s.replace('-', '−') : s.replace('-', '')
}
export const signed = (x, d = 0) => { const s = num(x, d); return x > 0 && /[1-9]/.test(s) ? '+' + s : s }
export function price(x, m = S.m) {
  if (x == null || !Number.isFinite(x)) return '–'
  if (m === 'vn') return num(x, 2)
  const a = Math.abs(x), s = num(x, a >= 100 ? 2 : a >= 10 ? 3 : a >= 1 ? 4 : a >= .01 ? 5 : 8)
  return a < 1 ? s.replace(/,?0+$/, '') : s
}
export const money = (x, m = S.m) => x == null ? '–' : m === 'vn' ? `${num(x)} đ` : `${num(x, 2)} USDT`
export const gain = (x, m = S.m) => x == null ? '–' : m === 'vn' ? `${signed(x)} đ` : `${signed(x, 2)} USDT`
export const pct = (x, d = 1) => x == null ? '–' : num(x * 100, d) + '%'
export const spct = (x, d = 1) => x == null ? '–' : signed(x * 100, d) + '%'
const plainFmt = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 8 })
export const qty = x => x == null ? '–' : plainFmt.format(x)
export const units = (m = S.m) => m === 'vn' ? 'cp' : ''
export function short(x) {
  const a = Math.abs(x)
  return a >= 1e9 ? num(x / 1e9, a >= 1e10 ? 0 : 1) + ' tỷ' : a >= 1e6 ? num(x / 1e6, a >= 1e7 ? 0 : 1) + ' tr' : a >= 1e4 ? num(x / 1e3) + ' nghìn' : num(x)
}
export const dmy = s => s ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : '–'
export const dm = s => s ? `${s.slice(8, 10)}/${s.slice(5, 7)}` : '–'
export const clock = s => s.length > 10 ? s.slice(11, 16) : ''
export const weekday = d => ['Chủ nhật', 'thứ Hai', 'thứ Ba', 'thứ Tư', 'thứ Năm', 'thứ Sáu', 'thứ Bảy'][new Date(d.slice(0, 10) + 'T00:00').getDay()]
/** Ngày viết gọn: hôm nay, hôm qua, còn lại là thứ và ngày. */
export function dayName(d) {
  const now = (S.st?.now ?? new Date().toISOString()).slice(0, 10), gap = Math.round((new Date(now) - new Date(d.slice(0, 10))) / 864e5)
  if (gap === 0) return 'Hôm nay'
  if (gap === 1) return 'Hôm qua'
  if (gap === -1) return 'Ngày mai'
  const w = weekday(d)
  return `${w[0].toUpperCase()}${w.slice(1)} ${dm(d)}${d.slice(0, 4) === now.slice(0, 4) || Math.abs(gap) < 60 ? '' : '/' + d.slice(0, 4)}`
}
export const dir = x => x > 1e-9 ? 'up' : x < -1e-9 ? 'down' : ''
export const base = s => s.replace(/USDT$/, '')
/** Chữ thường không dấu, để tìm không cần gõ dấu. */
export const fold = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()

/** Bỏ phần đầu tên công ty mà mã nào cũng có, để chỗ hẹp vẫn đọc được phần khác nhau. */
export const brief = n => n.replace(/^(Tổng\s+)?Công ty (Cổ phần|CP)?\s*(-\s*)?(Tổng Công ty\s*)?|^CTCP\s+/i, '').replace(/^Ngân hàng (Thương mại |TM)?(Cổ phần|CP)\s+/i, 'Ngân hàng ') || n

/** Màu giá theo quy ước bảng điện. */
export function tone(q) {
  if (!q || q.price == null) return ''
  if (q.ceil && q.price >= q.ceil - 1e-6) return 'ceil'
  if (q.floor && q.price <= q.floor + 1e-6) return 'floor'
  if (Math.abs(q.price - q.ref) < 1e-9) return S.m === 'vn' ? 'ref' : ''
  return q.price > q.ref ? 'up' : 'down'
}

/** Hiểu cả 1.234.567,8 lẫn 1,234,567.8. whole: 1.000 là một nghìn. */
export function parse(text, whole) {
  let s = String(text ?? '').replace(/[^\d.,-]/g, '')
  const neg = s.startsWith('-')
  s = s.replace(/-/g, '')
  if (!/\d/.test(s)) return null
  const dots = s.split('.').length - 1, commas = s.split(',').length - 1
  if (dots && commas) {
    const dec = s.lastIndexOf('.') > s.lastIndexOf(',') ? '.' : ','
    s = s.split(dec === '.' ? ',' : '.').join('').replace(dec, '.')
  } else if (dots + commas) {
    const sep = dots ? '.' : ',', k = s.lastIndexOf(sep), head = s.slice(0, k), tail = s.slice(k + 1)
    const grouped = tail.length === 3 && head.split(sep).join('').replace(/^0+/, '') !== ''
    s = dots + commas > 1 || (whole && grouped) ? s.split(sep).join('') : head + '.' + tail
  }
  const v = parseFloat(s)
  return Number.isFinite(v) ? (neg ? -v : v) : null
}
/** Giá cổ phiếu lưu theo nghìn đồng, gõ 47100 cũng hiểu là 47,1. */
export function asPrice(text, near, m = S.m) {
  const x = parse(text)
  if (m !== 'vn' || !x) return x
  if (near) return Math.abs(Math.log(x / near)) <= Math.abs(Math.log(x / 1000 / near)) ? x : x / 1000
  return x >= 1000 ? x / 1000 : x
}
export const wholeQty = (text, m = S.m) => parse(text, m === 'vn')
/** Số tiền, gõ tắt 50tr hay 1,5 tỷ cũng được. */
export const amount = (text, m = S.m) => { const v = parse(text, m === 'vn'); return v == null ? null : v * (/t[ỷyỉi]/i.test(text) ? 1e9 : /tr/i.test(text) ? 1e6 : /k|ngh/i.test(text) ? 1e3 : 1) }
export const plainNum = (x, d = 8) => x == null ? '' : String(+x.toFixed(d)).replace('.', ',')

// ---------- khuôn HTML ----------
class Raw { constructor(s) { this.s = s } toString() { return this.s } }
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }
const out = v => v == null || v === false ? '' : v instanceof Raw ? v.s : Array.isArray(v) ? v.map(out).join('') : String(v).replace(/[&<>"']/g, c => ESC[c])
export const html = (s, ...v) => new Raw(s.reduce((a, x, i) => a + x + (i < v.length ? out(v[i]) : ''), ''))
const seen = new WeakMap()
/** Chỉ chạm vào trang khi nội dung thật sự đổi, và chỉ sửa đúng chỗ đổi: nút đang bấm, chỗ đang cuộn, ô đang gõ không bị thay mất. */
export function slot(el, h) {
  const s = out(h)
  if (!el || seen.get(el) === s) return false
  seen.set(el, s)
  if (!el.firstChild) { el.innerHTML = s; return true }
  const t = document.createElement('template')
  t.innerHTML = s
  sync(el, t.content)
  return true
}
const still = matchMedia('(prefers-reduced-motion:reduce)')
const KEEP = new Set(['open', 'list', 'data-term', 'data-word'])     // người dùng hoặc mã khác đặt, khuôn không nhắc tới thì để yên
function patch(a, b) {
  const px = a.dataset?.px, digit = a.nodeName === 'I' && a.parentNode?.className === 'roll', was = digit || (px && px === b.dataset.px) ? a.textContent : null
  for (const { name, value } of b.attributes) if (a.getAttribute(name) !== value) {
    a.setAttribute(name, value)
    if (name === 'value' && a !== document.activeElement) a.value = value
    if (name === 'checked') a.checked = true
  }
  if (a.attributes.length > b.attributes.length) for (const { name } of [...a.attributes]) if (!b.hasAttribute(name) && !KEEP.has(name)) { a.removeAttribute(name); if (name === 'checked') a.checked = false }
  if (b.firstChild || !seen.has(a)) sync(a, b)      // khuôn để trống mà bên trong đã có phần khác vẽ thì không đụng vào
  if (was != null && was !== a.textContent) digit ? spin(a, was) : blink(a, was)
}
function sync(a, b) {
  let x = a.firstChild
  for (let y = b.firstChild, next; y; y = next) {
    next = y.nextSibling
    if (!x) { a.append(y); continue }
    const after = x.nextSibling
    if (x.nodeType !== y.nodeType || x.nodeName !== y.nodeName || (x.nodeType === 1 && x.id !== y.id)) x.replaceWith(y)
    else if (x.nodeType === 1) patch(x, y)
    else if (x.data !== y.data) x.data = y.data
    x = after
  }
  while (x) { const n = x.nextSibling; x.remove(); x = n }
}
/** Giá vừa đổi thì ô nháy nhẹ: xanh là vừa lên, đỏ là vừa xuống. */
function blink(el, was) {
  if (calm() || document.hidden || !el.animate) return
  const a = parse(was.match(/[\d.,]+/)?.[0]), b = parse(el.textContent.match(/[\d.,]+/)?.[0])
  if (a == null || b == null || a === b) return
  el.animate([{ backgroundColor: `color-mix(in srgb,var(--${b > a ? 'up' : 'down'}) 26%,transparent)` }, { backgroundColor: 'transparent' }], { duration: 650, easing: 'ease-out' })
}
/** Số lớn đổi thì từng chữ số lăn: số lên thì lăn từ dưới, số xuống thì lăn từ trên. */
function spin(el, was) {
  if (calm() || document.hidden || !el.animate) return
  el.animate([{ transform: `translateY(${el.textContent > was ? '.55em' : '-.55em'})`, opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: 380, easing: 'cubic-bezier(.2,.9,.3,1)' })
}
export const roll = text => html`<span class="roll" role="img" aria-label="${text}">${[...String(text)].map(c => html`<i>${c === ' ' ? '\u00a0' : c}</i>`)}</span>`
const ICONS = {
  edit: 'M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4', trash: 'M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13M10 11v5M14 11v5', close: 'M6 6l12 12M18 6L6 18', plus: 'M12 5v14M5 12h14',
  copy: 'M9 9h11v11H9zM5 15H4V4h11v1', next: 'M9 6l6 6-6 6', prev: 'M15 6l-6 6 6 6',
  grip: 'M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01', swap: 'M4 8h13M13.500 4.500L17 8l-3.500 3.500M20 16H7M10.500 12.500L7 16l3.500 3.500',
  good: 'M4 12.5l5 5L20 6.5', bad: 'M12 4v10M12 19v.5', warn: 'M12 4v10M12 19v.5',
}
export const calm = () => still.matches || document.documentElement.dataset.calm === ''
export const icon = k => html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[k]}"/></svg>`
export const link = s => html`<a class="sym" href="#phan-tich/${s}">${base(s)}</a>`

// ---------- máy chủ ----------
export const GONE = SITE ? 'Không nối được tới máy chủ. Kiểm tra mạng rồi thử lại.' : AWAY ? 'Không nối được tới máy tính. Kiểm tra máy tính còn mở phần mềm và cùng mạng Wi-Fi.' : 'Phần mềm đã tắt. Mở lại phần mềm rồi thử lại.'
export async function api(name, { q = {}, body, raw, m = S.m } = {}) {
  const post = body !== undefined || raw !== undefined
  const r = await fetch(`/api/${name}?${new URLSearchParams({ market: m, book: S.book, ...q })}`, post ? {
    method: 'POST', headers: { 'X-App': 'so-giao-dich', 'Content-Type': raw !== undefined ? 'application/octet-stream' : 'application/json' },
    body: raw ?? JSON.stringify(body),
  } : {}).catch(() => null)
  if (!r) throw new Error(GONE)
  const j = await r.json().catch(() => ({}))
  if (r.status === 401) location.reload()      // điện thoại vừa bị bỏ ghép
  if (!r.ok) throw Object.assign(new Error(j.error || 'Có lỗi xảy ra.'), { kind: j.kind })
  return j
}
/** Việc dài: máy chủ trả về dần từng dòng JSON. */
export async function* flow(name, body, signal) {
  const r = await fetch(`/api/${name}?${new URLSearchParams({ market: S.m, book: S.book })}`, { method: 'POST', signal, headers: { 'X-App': 'so-giao-dich', 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    .catch(e => { if (e.name === 'AbortError') throw e; throw new Error(GONE) })
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'Có lỗi xảy ra.')
  const rd = r.body.getReader(), dec = new TextDecoder()
  let buf = ''
  for (;;) {
    const { done, value } = await rd.read()
    if (done) return
    buf += dec.decode(value, { stream: true })
    for (let k; (k = buf.indexOf('\n')) >= 0; buf = buf.slice(k + 1)) {
      const line = buf.slice(0, k).trim()
      if (!line) continue
      const e = JSON.parse(line)
      if (e.k === 'error') throw Object.assign(new Error(e.t), { kind: e.kind })
      yield e
    }
  }
}

export function toast(text, label, act, sec = label ? 9 : 5) {
  const el = document.createElement('div')
  const p = document.createElement('span')
  p.textContent = text
  el.append(p)
  if (label) {
    const b = document.createElement('button')
    b.textContent = label
    b.onclick = () => { el.remove(); act() }
    el.append(b)
  }
  const box = $('#toasts')
  while (box.children.length > 2) box.firstElementChild.remove()
  box.append(el)
  setTimeout(() => el.remove(), sec * 1000)
}
export const attempt = async f => { try { return await f() } catch (e) { toast(e.message); return null } }

// ---------- chữ do AI viết ----------
const mark = (s, odd) => odd?.length ? s.split(new RegExp(`(?<![\\d.,])(${odd.map(x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})(?!\\d)`)).map((x, i) => i % 2 ? html`<span class="odd" title="Con số này không có trong dữ liệu bot được xem">${x}</span>` : x) : s
export const inline = (s, odd) => String(s).split(/\*\*(.+?)\*\*/g).map((x, i) => i % 2 ? html`<b>${mark(x, odd)}</b>` : mark(x.replace(/\*\*|__|`/g, ''), odd))
/** Đoạn văn, gạch đầu dòng và chữ đậm. Mọi thứ khác hiện nguyên văn, không nhận liên kết hay ảnh. */
export function rich(text, odd) {
  const out = []
  let list = null
  for (const line of String(text).split('\n')) {
    const m = line.match(/^\s*(?:[-•*+–]|\d+[.)])\s+(.+)$/)
    if (m) { if (!list) out.push(list = { items: [] }); list.items.push(m[1]); continue }
    list = null
    if (line.trim()) out.push(line.trim().replace(/^#{1,6}\s*(.+?)\s*#*$/, '**$1**'))
  }
  return out.map(x => x.items ? html`<ul class="dots">${x.items.map(i => html`<li>${inline(i, odd)}</li>`)}</ul>` : html`<p>${inline(x, odd)}</p>`)
}
/** Thanh lệch trái phải quanh mốc 0. */
export const lean = (v, max = 1) => html`<span class="div ${dir(v)}"><i style="${v >= 0 ? 'left:50%' : 'right:50%'};width:${Math.min(1, Math.abs(v) / max) * 50}%"></i></span>`
export const seg = (name, now, items, label) => html`<div class="seg" role="group" ${label ? html`aria-label="${label}"` : ''}>${items.map(([k, v]) => html`<button type="button" data-${name}="${k}" aria-pressed="${k === now ? 'true' : 'false'}">${v}</button>`)}</div>`
export async function copy(text) {
  try { await navigator.clipboard.writeText(text) } catch {
    const t = document.createElement('textarea')
    t.value = text
    document.body.append(t)
    t.select()
    document.execCommand('copy')
    t.remove()
  }
  toast('Đã chép.')
}
/** Khung có đầu và thân vẽ riêng: thân đổi liên tục khi bot đang viết mà nút ở đầu vẫn đứng yên để bấm được. */
export function pane(el, top, body) {
  if (!el) return
  if (!el.firstElementChild?.matches('[data-top]')) el.innerHTML = '<div data-top></div><div data-flow></div>'
  slot(el.firstElementChild, top)
  slot(el.lastElementChild, body)
}
