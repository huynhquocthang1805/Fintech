// Ô tìm nhanh (Ctrl K): gõ mã, tên công ty, tên trang, thuật ngữ, hoặc cả câu lệnh như "mua 500 HPG 19,5".
import { $, $$, S, amount, api, asPrice, attempt, base, html, icon, parse, price, qty, slot, spct, toast, tone, unit } from './lib.js'
import { rail, sign } from './glyph.js'
import { alertForm, names, txForm } from './forms.js'
import { peek, quoteOf } from './card.js'
import { WORDS } from './words.js'

export const bare = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase()
const box = $('#find')
let list = [], at = 0, all = [], turn = 0, jobs = []
/** Trang khác thêm việc của mình vào danh sách: [nhãn, từ khóa, hàm chạy, biểu tượng]. */
export const offer = more => { jobs = more }

const go = hash => () => { location.hash = hash }
const PAGES = [['danh-muc', 'Danh mục', 'tai san tien trang chu'], ['bang-gia', 'Bảng giá', 'tat ca ma ban do nhiet'], ['phan-tich', 'Phân tích', 'bieu do nen'], ['theo-doi', 'Theo dõi', 'danh sach canh bao'], ['xu-huong', 'Xu hướng', 'vi mo khoi ngoai the gioi'], ['tin-tuc', 'Tin tức', 'lich su kien co tuc'],
  ['bot', 'Bot AI', 'tro ly hoi dap hoc may ban tin dau'], ['choi', 'Chơi trực tiếp', 'game van choi tien ao'], ['nhat-ky', 'Lịch sử', 'nhat ky so tien lenh'], ['danh-gia', 'Đánh giá', 'lich lai lo thang ky luat'], ['nhin-lai', 'Nhìn lại tháng, năm', 'tong ket'], ['thu-chien-luoc', 'Thử chiến lược', 'backtest'], ['hoc', 'Học', 'bai lo trinh'], ['bang-dien', 'Bảng điện toàn màn hình', 'man hinh phu ban do'], ['cai-dat', 'Cài đặt', 'phi giao dien am thanh dien thoai sao luu']]

/** Đọc một câu lệnh gõ tắt. Số đầu là khối lượng, số sau (hoặc số đi sau chữ giá) là giá, số có chữ tr là số tiền. */
export function command(text, known, m = S.m) {
  const w = bare(text).trim().split(/\s+/), verb = { mua: 'buy', buy: 'buy', ban: 'sell', sell: 'sell' }[w[0]] ?? (w[0] === 'canh' && w[1] === 'bao' ? 'alert' : w[0] === 'nap' ? 'deposit' : w[0] === 'rut' ? 'withdraw' : w[0] === 'theo' && w[1] === 'doi' ? 'watch' : null)
  if (!verb) return null
  const out = { do: verb }, rest = text.trim().split(/\s+/).slice(verb === 'alert' || verb === 'watch' ? 2 : 1), nums = []
  for (let i = 0; i < rest.length; i++) {
    const t = rest[i], up = t.toUpperCase(), full = m === 'crypto' && !/USDT$/.test(up) ? up + 'USDT' : up
    if (/^(gia|cp|co|phieu|dong|d|usdt|@)$/i.test(bare(t))) { if (/^(gia|@)$/.test(bare(t)) && rest[i + 1]) { out.price = rest[++i].replace(/^@/, '') } continue }
    if (/^@?[\d.,]+(tr|trieu|ty|k|nghin)?$/i.test(bare(t))) {
      const word = bare(rest[i + 1] ?? '')
      if (/(tr|trieu|ty|k|nghin)$/i.test(bare(t)) || /^(tr|trieu|ty|nghin)$/.test(word)) { out.money = amount(`${t} ${/^(tr|trieu|ty|nghin)$/.test(word) ? rest[++i] : ''}`, m) } else nums.push(t.replace(/^@/, ''))
      continue
    }
    if (known.has(full)) out.symbol = full
    else if (/^[A-Z0-9]{1,6}$/.test(up)) out.start = up
  }
  if (verb === 'deposit' || verb === 'withdraw') { out.amount = out.money ?? (nums[0] ? parse(nums[0], true) : null); return out }
  if (!out.symbol && !out.start) return null
  if (verb === 'alert') out.price ??= nums[0]
  else { if (nums[0]) out.qty = parse(nums[0], m === 'vn'); out.price ??= nums[1] }
  return out
}
const SAY = { buy: 'Mua', sell: 'Bán' }
function commandRow(c) {
  const q = c.symbol && quoteOf(c.symbol), px = c.price ? asPrice(c.price, q?.price) : null
  if (c.money && c.symbol && (px ?? q?.price)) c.qty = Math.floor(c.money / ((px ?? q.price) * unit()) / (S.m === 'vn' ? 100 : 1e-4) + 1e-9) * (S.m === 'vn' ? 100 : 1e-4)
  if (c.do === 'alert') return px ? { icon: 'theo-doi', title: `Cảnh báo khi ${base(c.symbol)} chạm ${price(px)}`, run: () => attempt(async () => { const r = await api('alert', { body: { symbol: c.symbol, price: px } }); toast(`Sẽ báo khi ${base(c.symbol)} ${r.op === '>=' ? 'lên tới' : 'xuống tới'} ${price(px)}.`); document.dispatchEvent(new Event('saved')) }) } : { icon: 'theo-doi', title: `Đặt cảnh báo giá ${base(c.symbol)}`, run: () => alertForm(c.symbol, q?.price) }
  if (c.do === 'watch') return { icon: 'theo-doi', title: `Theo dõi ${base(c.symbol)}`, run: () => watch(c.symbol, true) }
  if (c.do === 'deposit' || c.do === 'withdraw') return { icon: 'nhat-ky', title: `${c.do === 'deposit' ? 'Nạp' : 'Rút'} ${c.amount ? qty(c.amount) + (S.m === 'vn' ? ' đ' : ' USDT') : 'tiền'}`, run: () => txForm({ kind: c.do, amount: c.amount }) }
  return { icon: 'phan-tich', title: `${SAY[c.do]} ${c.qty ? qty(c.qty) + ' ' : ''}${base(c.symbol)}${px ? ` giá ${price(px)}` : ''}`, sub: 'Mở hộp ghi lệnh đã điền sẵn', run: () => txForm({ kind: c.do, symbol: c.symbol, qty: c.qty, price: px ?? undefined }) }
}
export const watch = (symbol, on) => attempt(async () => {
  await api('watch', { body: { symbol, on } })
  S.st.watch = on ? [...new Set([...S.st.watch, symbol])] : S.st.watch.filter(s => s !== symbol)
  toast(on ? `Đã thêm ${base(symbol)} vào Theo dõi.` : `Đã bỏ theo dõi ${base(symbol)}.`)
  document.dispatchEvent(new Event('saved'))
})

function build(text) {
  const k = bare(text).trim(), up = text.trim().toUpperCase(), out = []
  if (!k) {
    const mine = [...new Set([...(S.st?.positions.map(p => p.symbol) ?? []), S.sym[S.m], ...(S.st?.watch ?? [])])].slice(0, 6)
    out.push(...mine.map(s => ({ sym: s, group: 'Mã của bạn' })), ...jobs.slice(0, 6).map(j => ({ group: 'Việc hay dùng', icon: j[3], title: j[0], run: j[2] })))
    return out
  }
  const c = command(text, new Set(all.map(r => r.s)))
  if (c?.symbol || c && !('start' in c)) out.push({ group: 'Lệnh', ...commandRow(c) })
  else if (c) out.push(...all.filter(r => base(r.s).startsWith(c.start)).sort((a, b) => a.s.length - b.s.length).slice(0, 5).map(r => ({ group: 'Lệnh', ...commandRow({ ...c, symbol: r.s }) })))
  const hit = all.filter(r => base(r.s).startsWith(up)), named = k.length > 2 ? all.filter(r => !base(r.s).startsWith(up) && (r.k2 ??= bare(r.n)).includes(k)) : []
  hit.sort((a, b) => (base(b.s) === up) - (base(a.s) === up) || a.s.length - b.s.length)
  out.push(...hit.concat(named).slice(0, 6).map(r => ({ sym: r.s, name: r.n, group: 'Mã' })))
  out.push(...PAGES.filter(p => `${bare(p[1])} ${p[2]}`.includes(k)).slice(0, 4).map(p => ({ group: 'Trang', icon: p[0], title: p[1], run: go(p[0]) })))
  out.push(...jobs.filter(j => `${bare(j[0])} ${j[1]}`.includes(k)).slice(0, 5).map(j => ({ group: 'Việc', icon: j[3], title: j[0], run: j[2] })))
  if (k.length > 1) out.push(...WORDS.filter(w => bare(w[1]).includes(k)).slice(0, 2).map(w => ({ group: 'Thuật ngữ', icon: 'hoc', title: w[1], sub: w[2] })))
  return out
}
function paint() {
  let group = ''
  slot($('[data-hits]', box), list.length ? html`${list.map((x, i) => {
    const top = x.group !== group ? html`<h3>${group = x.group}</h3>` : '', q = x.sym && quoteOf(x.sym)
    return html`${top}<div class="hit" role="option" id="hit-${i}" data-i="${i}" aria-selected="${i === at ? 'true' : 'false'}">${x.sym ? html`<b>${base(x.sym)}</b><span class="name">${x.name ?? all.find(r => r.s === x.sym)?.n ?? ''}</span>${q ? html`${rail(q, 92, 16)}<span class="fig ${tone(q)}">${price(q.price)}</span><span class="fig ${tone(q)}">${q.ref ? spct(q.price / q.ref - 1, 2) : ''}</span>` : html`<span></span><span></span><span></span>`}<span class="acts"><button type="button" class="slim buy" data-quick="buy">Mua</button>${S.st?.positions.some(p => p.symbol === x.sym) ? html`<button type="button" class="slim sell" data-quick="sell">Bán</button>` : ''}</span>`
      : html`${x.icon ? sign(x.icon) : html`<span></span>`}<span class="wide">${x.title}${x.sub ? html`<small>${x.sub}</small>` : ''}</span>`}</div>` })}` : html`<p class="sub" style="padding:14px 18px">Không thấy gì khớp. Thử gõ mã như HPG, tên trang như lịch sử, hoặc mua 500 HPG 19,5.</p>`)
  $('input', box).setAttribute('aria-activedescendant', list.length ? `hit-${at}` : '')
  $(`#hit-${at}`, box)?.scrollIntoView({ block: 'nearest' })
}
async function type() {
  const mine = ++turn, text = $('input', box).value
  list = build(text)
  at = 0
  paint()
  const need = list.filter(x => x.sym).map(x => x.sym)
  if (need.length) { await peek(need); if (mine === turn && box.open) { if (command(text, new Set(all.map(r => r.s)))) list = build(text); paint() } }
}
function run(i, what) {
  const x = list[i]
  if (!x) return
  if (!x.sym && !x.run) return
  box.close()
  if (x.sym) return what ? txForm({ kind: what, symbol: x.sym }) : (location.hash = `phan-tich/${x.sym}`)
  x.run()
}
export async function open(text = '') {
  if (!S.st || $('#dlg').open) return
  document.dispatchEvent(new Event('find'))
  box.innerHTML = html`<div class="find-in">${sign('find')}<input type="text" role="combobox" aria-expanded="true" aria-controls="hits" aria-label="Tìm nhanh" placeholder="Gõ mã, trang, hoặc mua 500 HPG 19,5" autocomplete="off" spellcheck="false" value="${text}"><button type="button" class="icon slim" data-shut aria-label="Đóng">${icon('close')}</button></div><div data-hits id="hits" role="listbox"></div>`
  box.showModal()
  const i = $('input', box)
  i.focus()
  i.setSelectionRange(i.value.length, i.value.length)
  all = S.names[S.m] ?? []
  type()
  if (!all.length) { all = await names(); type() }
}
export function begin() {
  $('[data-find]').onclick = () => open()
  document.addEventListener('keydown', e => {
    const typing = e.target.closest?.('input,textarea,select,dialog')
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); box.open ? box.close() : open() }
    else if (e.key === '/' && !typing) { e.preventDefault(); open() }
  })
  box.addEventListener('input', type)
  box.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at = (at + (e.key === 'ArrowDown' ? 1 : list.length - 1)) % Math.max(1, list.length); paint() }
    if (e.key === 'Enter') { e.preventDefault(); run(at) }
  })
  box.addEventListener('click', e => {
    if (e.target === box || e.target.closest('[data-shut]')) return box.close()
    const hit = e.target.closest('[data-i]')
    if (hit) run(+hit.dataset.i, e.target.closest('[data-quick]')?.dataset.quick)
  })
  box.addEventListener('pointermove', e => { const hit = e.target.closest('[data-i]'); if (hit && +hit.dataset.i !== at) { at = +hit.dataset.i; for (const x of $$('.hit', box)) x.setAttribute('aria-selected', x === hit) } })
}
