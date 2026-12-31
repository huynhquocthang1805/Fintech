// Các tab ở Bảng giá: tab có sẵn và tab tự thêm, theo danh sách mã hoặc theo điều kiện. Thêm, xóa, đổi tên, ẩn, đổi chỗ, thay mã, sửa điều kiện đều ở đây.
import { $, $$, S, api, base, brief, fold, html, icon, num, parse, plainNum, price, slot, spct, tone } from './lib.js'
import { dialog, fail, head, names, suggest } from './forms.js'

const YES = [['yes', 'có'], ['no', 'không']], pc = x => x == null ? null : x * 100
/** Số đặt được điều kiện: khóa: [nhãn, đơn vị hoặc các lựa chọn, cách lấy từ một dòng, cột dùng để sắp xếp]. */
export const MEASURES = {
  vn: {
    ch: ['Thay đổi phiên này', '%', r => r.vol ? r.ch * 100 : null, 'ch'],
    price: ['Giá', 'nghìn đồng', r => r.price, 'price'],
    val: ['Giá trị giao dịch phiên này', 'tỷ', r => r.val, 'val'],
    val20: ['Giá trị trung bình 20 phiên', 'tỷ', r => r.val20, 'val'],
    vr: ['Khối lượng so với trung bình 20 phiên', 'lần', r => r.vr, 'vr'],
    net: ['Phần bên mua chủ động', '%', r => r.net == null ? null : (1 + r.net) * 50, 'net'],
    foreign: ['Khối ngoại mua trừ bán phiên này', 'tỷ', r => r.foreign, 'foreign'],
    f20: ['Khối ngoại mua trừ bán 20 phiên', 'tỷ', r => r.f20, 'f20'],
    f20p: ['Khối ngoại 20 phiên so với giá trị giao dịch', '%', r => pc(r.f20p), 'f20'],
    r5: ['Giá đổi sau 5 phiên', '%', r => pc(r.r5), 'r5'],
    r20: ['Giá đổi sau 20 phiên', '%', r => pc(r.r20), 'r20'],
    r60: ['Giá đổi sau 60 phiên', '%', r => pc(r.r60), 'r60'],
    r250: ['Giá đổi sau 1 năm', '%', r => pc(r.r250), 'r250'],
    top: ['Thấp hơn đỉnh một năm', '%', r => r.hi ? (1 - r.price / r.hi) * 100 : null, 'top'],
    vwap: ['Giá so với giá vốn 20 phiên', '%', r => r.vwap ? (r.price / r.vwap - 1) * 100 : null, 'vwap'],
    rsi: ['RSI', '', r => r.rsi, 'rsi'],
    mfi: ['MFI', '', r => pc(r.mfi), 'mfi'],
    nen: ['Điểm nến', '', r => r.nen || null, 'nen'],
    ml: ['Hạng học máy, nằm trong phần đầu bảng', '%', r => r.ml ? r.ml / r.mln * 100 : null, 'ml'],
    rule: ['Điểm quy tắc kỹ thuật', '', r => r.rule, 'rule'],
    key: ['Quy tắc kỹ thuật', [['buy', 'nghiêng mua'], ['wait', 'đủ điểm nhưng giá đã chạy xa'], ['none', 'đứng ngoài'], ['sell', 'nghiêng bán']], r => r.key, 'rule'],
    side: ['Mẫu nến', [['up', 'báo tăng'], ['down', 'báo giảm']], r => r.side > 0 ? 'up' : r.side < 0 ? 'down' : null, 'nen'],
    peak: ['Vượt đỉnh 20 phiên', YES, r => r.found?.includes('break_up') ? 'yes' : 'no', 'val'],
    ex: ['Sàn', [['HOSE', 'HOSE'], ['HNX', 'HNX'], ['UPCOM', 'UPCoM']], r => r.ex, 'val'],
    group: ['Ngành', rows => [...new Set(rows.map(r => r.group).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'vi')).map(g => [g, g]), r => r.group, 'val'],
  },
  crypto: {
    ch: ['Thay đổi 24 giờ', '%', r => r.ch * 100, 'ch'],
    price: ['Giá', 'USDT', r => r.price, 'cprice'],
    val: ['Giá trị giao dịch 24 giờ', 'triệu USDT', r => r.val / 1e6, 'usdt'],
    swing: ['Khoảng dao động 24 giờ', '%', r => r.h && r.l ? (r.h / r.l - 1) * 100 : null, 'ch'],
  },
}
/** Tab có sẵn. Mỗi tab theo điều kiện có một câu nói rõ quá khứ cho thấy gì, lấy từ máy chủ theo khóa note. */
const PRESETS = {
  vn: [
    { id: 'all', name: 'Tất cả', kind: 'all' }, { id: 'mine', name: 'Của tôi', kind: 'mine' }, { id: 'seen', name: 'Đã xem', kind: 'seen' },
    { id: 'volume', name: 'Khối lượng gấp đôi', when: [['vr', '>=', 2], ['val', '>=', 1]], sort: ['vr', -1] },
    { id: 'buyers', name: 'Bên mua áp đảo', when: [['ch', '>=', 1], ['net', '>=', 57.5], ['val', '>=', 1]], sort: ['net', -1] },
    { id: 'sellers', name: 'Bên bán áp đảo', when: [['ch', '<=', -1], ['net', '<=', 35], ['val', '>=', 1]], sort: ['net', 1] },
    { id: 'gather', name: 'Khối ngoại gom', when: [['f20p', '>=', 5], ['val20', '>=', 1]], sort: ['f20', -1], note: 'foreign' },
    { id: 'dump', name: 'Khối ngoại xả', when: [['f20p', '<=', -5], ['val20', '>=', 1]], sort: ['f20', 1], note: 'foreign' },
    { id: 'bull', name: 'Mẫu nến báo tăng', when: [['side', '=', 'up'], ['val20', '>=', 1]], sort: ['nen', -1] },
    { id: 'bear', name: 'Mẫu nến báo giảm', when: [['side', '=', 'down'], ['val20', '>=', 1]], sort: ['nen', 1] },
    { id: 'break', name: 'Vượt đỉnh 20 phiên', when: [['peak', '=', 'yes'], ['val20', '>=', 1]] },
    { id: 'nen', name: 'Điểm nến cao', when: [['nen', '>=', 91]], sort: ['nen', -1] },
    { id: 'ml', name: 'Đầu bảng học máy', when: [['ml', '<=', 10]], sort: ['ml', -1] },
    { id: 'rule', name: 'Quy tắc nghiêng mua', when: [['key', '=', 'buy']], sort: ['rule', -1] },
  ],
  crypto: [
    { id: 'all', name: 'Tất cả', kind: 'all' }, { id: 'mine', name: 'Của tôi', kind: 'mine' }, { id: 'seen', name: 'Đã xem', kind: 'seen' },
    { id: 'up5', name: 'Tăng trên 5%', when: [['ch', '>=', 5]], sort: ['ch', -1] }, { id: 'down5', name: 'Giảm trên 5%', when: [['ch', '<=', -5]], sort: ['ch', 1] }, { id: 'big', name: 'Giao dịch trên 100 triệu', when: [['val', '>=', 100]], sort: ['usdt', -1] },
  ],
}
const held = { vn: { saved: [], seen: [] }, crypto: { saved: [], seen: [] } }

/** Tab có sẵn cộng phần người dùng đã sửa, theo đúng thứ tự người dùng xếp. Bản mới có thêm tab thì tab đó đứng sau tab vẫn đứng trước nó. */
export function tabs(m = S.m) {
  const base = new Map(PRESETS[m].map(t => [t.id, t])), out = [base.get('all')]
  for (const s of held[m].saved) {
    const b = base.get(s.id)
    if (b && b.id !== 'all' && !out.some(t => t.id === b.id)) out.push({ ...b, name: s.name || b.name, off: !!s.off, ...(s.when ? { when: s.when, edited: true } : {}) })
    else if (!b && (s.list || s.when)) out.push({ ...s, own: true, off: !!s.off, kind: s.list ? 'list' : undefined })
  }
  PRESETS[m].forEach((b, i) => { if (!out.some(t => t.id === b.id)) out.splice(out.findIndex(t => t.id === PRESETS[m][i - 1]?.id) + 1, 0, b) })
  return out
}
export const shown = (m = S.m) => tabs(m).filter(t => !t.off)
export const find = (id, m = S.m) => shown(m).find(t => t.id === id) ?? PRESETS[m][0]
/** Mã trong một tab theo danh sách, đúng thứ tự người dùng xếp. Tab theo điều kiện trả về null. */
export const members = t => t.kind === 'mine' ? [...new Set([...S.st.watch, ...S.st.positions.map(p => p.symbol)])] : t.kind === 'seen' ? held[S.m].seen : t.kind === 'list' ? t.list : null
/** Hàm cho biết một dòng có thuộc tab không. */
export function rule(t, m = S.m) {
  if (t.kind === 'all') return () => true
  const list = members(t)
  if (list) { const s = new Set(list); return r => s.has(r.s) }
  const tests = t.when.filter(([k]) => MEASURES[m][k]).map(([k, op, v]) => { const get = MEASURES[m][k][2]; return r => { const x = get(r); return x != null && (op === '>=' ? x >= v - 1e-9 : op === '<=' ? x <= v + 1e-9 : x === v) } })
  return r => tests.every(f => f(r))
}
/** Cột sắp xếp của tab khi người dùng chưa bấm cột nào. null: theo thứ tự danh sách. */
export function order(t, m = S.m) {
  if (t.kind && t.kind !== 'all') return null
  if (t.sort && !t.edited) return t.sort
  const c = t.when?.find(([k]) => MEASURES[m][k]?.[3] && typeof MEASURES[m][k][1] === 'string'), col = c && MEASURES[m][c[0]][3], way = c && (c[1] === '>=' ? -1 : 1)
  return col ? [col, ['top', 'ml'].includes(c[0]) ? -way : way] : ['val', -1]
}
export async function pull(m = S.m) { const d = await api('tabs', { m }).catch(() => null); if (d) held[m] = { saved: d.tabs, seen: d.seen, ready: true } }
export const ready = (m = S.m) => !!held[m].ready
/** Tab Của tôi, kể cả khi đang bị ẩn ở Bảng giá. */
export const mine = () => tabs().find(t => t.id === 'mine')

const plainTab = t => t.own ? { id: t.id, name: t.name, off: !!t.off, ...(t.list ? { list: t.list } : { when: t.when }) } : { id: t.id, off: !!t.off, name: PRESETS[S.m].find(b => b.id === t.id).name === t.name ? '' : t.name, ...(t.edited ? { when: t.when } : {}) }
/** Ghi cả bộ tab lên máy chủ. Máy chủ không nhận thì trả lại như cũ rồi báo. */
async function put(list) {
  const m = S.m, old = held[m].saved
  held[m] = { ...held[m], saved: list.filter(t => t.id !== 'all').map(plainTab) }
  try { held[m] = { ...held[m], saved: (await api('tabs', { body: { tabs: held[m].saved }, m })).tabs } } catch (e) { held[m] = { ...held[m], saved: old }; throw e }
}
const keepTab = t => { const l = tabs(), i = l.findIndex(x => x.id === t.id); i < 0 ? l.push(t) : l[i] = t; return put(l) }

/** Ghi danh sách mã mới cho tab Của tôi hoặc một tab riêng. */
export async function fill(t, list) {
  if (t.kind !== 'mine') return keepTab({ ...t, list })
  await api('watch/list', { body: { symbols: list } })
  S.st.watch = list
}

/** Kéo tay cầm để đổi chỗ. Dùng bàn phím thì chọn tay cầm rồi bấm mũi tên lên, xuống. */
function sortable(ul, after) {
  const items = () => $$(':scope>li[data-id]', ul), ids = () => items().map(li => li.dataset.id)
  ul.onpointerdown = e => {
    const g = e.target.closest('[data-grip]'), li = g?.closest('li')
    if (!li || e.button) return
    e.preventDefault()
    const was = ids().join(), scroller = ul.closest('dialog')
    g.setPointerCapture(e.pointerId)
    li.classList.add('moving')
    g.onpointermove = p => {
      const box = scroller.getBoundingClientRect()
      if (p.clientY > box.bottom - 90) scroller.scrollTop += 10
      if (p.clientY < box.top + 60) scroller.scrollTop -= 10
      const rest = items().filter(x => x !== li), k = rest.filter(x => { const r = x.getBoundingClientRect(); return r.top + r.height / 2 < p.clientY }).length      // đứng sau những dòng có tâm nằm trên con trỏ
      // dời các dòng khác quanh dòng đang kéo: chính nó mà rời khỏi trang một nhịp là trình duyệt thả con trỏ ra
      for (let n = items().indexOf(li); n < k; n++) li.before(li.nextElementSibling)
      for (let n = items().indexOf(li); n > k; n--) li.after(li.previousElementSibling)
    }
    g.onpointerup = g.onpointercancel = () => { g.onpointermove = g.onpointerup = g.onpointercancel = null; li.classList.remove('moving'); if (ids().join() !== was) after(ids()) }
  }
  ul.onkeydown = e => {
    const g = e.target.closest?.('[data-grip]'), li = g?.closest('li'), up = e.key === 'ArrowUp'
    if (!li || !(up || e.key === 'ArrowDown')) return
    e.preventDefault()
    const to = up ? li.previousElementSibling : li.nextElementSibling
    if (!to?.dataset.id) return
    up ? to.before(li) : to.after(li)
    after(ids())
    $(`li[data-id="${li.dataset.id}"] [data-grip]`, ul)?.focus()
  }
}
/** Nút vừa bấm mang nhãn gì. Chép ra vì xử lý xong bước đầu thì chính nút đó có thể đã được vẽ lại thành nút khác. */
const pressed = e => { const b = e.target.closest('button'); return b && { ...b.dataset } }
const grip = text => html`<button type="button" class="icon slim grip" data-grip aria-label="Đổi chỗ ${text}, kéo hoặc bấm mũi tên lên xuống" title="Kéo để đổi chỗ">${icon('grip')}</button>`

// ======================================================= sửa danh sách mã
/** Đổi chữ người dùng gõ thành các mã có thật: một mã, nhiều mã cách nhau bằng dấu phẩy, hoặc tên công ty. Trả về [mã, chữ không hiểu, các mã có tên khớp khi chữ gõ vào khớp nhiều công ty]. */
export async function read(text) {
  const all = await names(), known = new Set(all.map(r => r.s)), parts = text.split(/[\s,;]+/).filter(Boolean), code = t => { const u = t.toUpperCase(); return known.has(u) ? u : known.has(u + 'USDT') ? u + 'USDT' : !all.length && /^[A-Z0-9]{2,12}$/.test(u) ? u : null }
  const got = parts.map(code), bad = parts.filter((_, i) => !got[i])
  if (!bad.length) return [[...new Set(got)], [], []]
  const k = fold(text.trim()), hit = k.length > 2 && !got.some(Boolean) ? all.filter(r => fold(r.n).includes(k)) : [], same = hit.filter(r => fold(brief(r.n)).replace(/^(tap doan|ngan hang|tong cong ty) /, '') === k)
  return hit.length === 1 || same.length === 1 ? [[(same[0] ?? hit[0]).s], [], []] : [[...new Set(got.filter(Boolean))], bad, hit]
}
/** Câu báo khi có chữ không hiểu. */
export const lost = (bad, hit) => hit?.length ? `Nhiều công ty có tên này, gõ mã: ${hit.slice(0, 4).map(r => `${base(r.s)} (${brief(r.n)})`).join(', ')}${hit.length > 4 ? '…' : '.'}` : `Không có mã ${bad.slice(0, 5).map(x => x.toUpperCase()).join(', ')}.`
/** look: tra giá đang chạy của một mã. after: gọi sau mỗi lần đổi. done: gọi khi bấm Xong. */
export function editList(tab, { look, after, done } = {}) {
  const mine = tab.kind === 'mine', own = mine ? S.st.positions.map(p => p.symbol) : []
  let rows = mine ? [...S.st.watch] : [...tab.list], undo = null, swap = null
  const form = dialog(html`<form novalidate class="tabform">${head(mine ? 'Sửa danh sách Của tôi' : tab.fresh ? 'Tab mới theo mã' : 'Sửa tab')}
    ${mine ? '' : html`<label><span>Tên tab</span><input name="title" maxlength="40" autocomplete="off" value="${tab.name}"></label>`}
    <div><div class="adder"><input name="s" placeholder="Gõ mã, hoặc dán nhiều mã cách nhau dấu phẩy" aria-label="Thêm mã" spellcheck="false"><button>Thêm</button></div><p class="err" role="alert"></p></div>
    <ul class="edit-rows" data-rows></ul>${own.length ? html`<p class="sub">Mã đang giữ luôn có trong Của tôi: ${own.map(base).join(', ')}.</p>` : ''}
    <footer><span class="lead sub" data-say></span><button type="button" class="primary" data-done>Xong</button></footer></form>`)
  const say = $('[data-say]', form), ul = $('[data-rows]', form), all = new Map()
  const write = async next => { await fill(tab, next); if (!mine) tab = { ...tab, list: next } }
  const draw = () => {
    slot(ul, rows.length ? html`${rows.map(s => {
      if (swap === s) return html`<li data-id="${s}" class="swap"><span></span><input name="swap" placeholder="Thay ${base(s)} bằng mã" aria-label="Thay ${base(s)} bằng mã" spellcheck="false" autocomplete="off"><button type="button" class="slim" data-swap-ok>Thay</button><button type="button" class="icon slim" data-swap-no aria-label="Thôi">${icon('close')}</button></li>`
      const q = look?.(s), c = q?.ref ? q.price / q.ref - 1 : null
      return html`<li data-id="${s}">${grip(base(s))}<b>${base(s)}</b><span class="name"><span>${all.get(s) ?? ''}</span>${own.includes(s) ? html`<small>đang giữ</small>` : ''}</span><span class="fig ${q ? tone(q) : ''}">${q ? price(q.price) : ''}</span><span class="fig ${q ? tone(q) : ''}">${c == null ? '' : spct(c, 2)}</span>
        <button type="button" class="icon slim" data-swap="${s}" aria-label="Thay ${base(s)} bằng mã khác" title="Thay bằng mã khác">${icon('swap')}</button><button type="button" class="icon slim" data-cut="${s}" aria-label="Xóa ${base(s)}" title="Xóa khỏi danh sách">${icon('trash')}</button></li>` })}` : html`<li class="sub">Chưa có mã nào. Gõ mã ở ô trên rồi bấm Thêm.</li>`)
    slot(say, html`${undo ? html`${undo.say} <button type="button" class="edit" data-undo>Hoàn tác</button>` : `${num(rows.length)} mã`}${rows.length > 1 && !undo ? html` <button type="button" class="edit" data-wipe>Xóa hết</button>` : ''}`)
  }
  const commit = async (next, text) => {
    const old = rows
    rows = next
    undo = text ? { rows: old, say: text } : null
    fail(form, '')
    draw()
    try { await write(next) } catch (e) { rows = old; undo = null; fail(form, e.message); draw() }
    after?.()
  }
  names().then(l => { for (const r of l) all.set(r.s, brief(r.n)); if (form.isConnected) draw() })
  suggest(form.s)
  draw()
  sortable(ul, ids => commit(ids, 'Đã đổi thứ tự.'))
  form.onsubmit = async e => {
    e.preventDefault()
    const text = form.s.value.trim()
    if (!text) return
    const [got, bad, hit] = await read(text), add = got.filter(s => !rows.includes(s))
    if (add.length) await commit([...rows, ...add], `Đã thêm ${add.map(base).join(', ')}.`)
    if (bad.length) fail(form, lost(bad, hit))
    else if (!add.length) fail(form, `${got.map(base).join(', ')} đã có trong danh sách.`)
    form.s.value = hit.length ? text : bad.join(', ')
    form.s.focus()
  }
  const change = async () => {
    const [got, bad, hit] = await read($('[name=swap]', form)?.value ?? '')
    if (bad.length || got.length !== 1) return fail(form, bad.length ? lost(bad, hit) : 'Gõ một mã để thay.')
    const old = swap
    if (got[0] !== old && rows.includes(got[0])) return fail(form, `${base(got[0])} đã có trong danh sách.`)
    swap = null
    got[0] === old ? draw() : await commit(rows.map(s => s === old ? got[0] : s), `Đã thay ${base(old)} bằng ${base(got[0])}.`)
  }
  form.addEventListener('keydown', e => {
    if (!swap) return
    if (e.key === 'Enter' && e.target.name === 'swap') { e.preventDefault(); change() }
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); swap = null; fail(form, ''); draw() }
  })
  form.addEventListener('click', e => {
    const d = pressed(e)
    if (!d) return
    if (d.cut) commit(rows.filter(s => s !== d.cut), `Đã xóa ${base(d.cut)}.`)
    if (d.swap) { swap = d.swap; draw(); const i = $('[name=swap]', form); suggest(i); i.focus() }
    if ('swapOk' in d) change()
    if ('swapNo' in d) { swap = null; fail(form, ''); draw() }
    if ('wipe' in d) commit([], `Đã xóa ${num(rows.length)} mã.`)
    if ('undo' in d) commit(undo.rows, '')
    if ('done' in d) close()
  })
  const title = form.elements.title
  if (title) title.onchange = async () => { tab = { ...tab, name: title.value.trim() || tab.name }; title.value = tab.name; if (!tab.fresh || rows.length) try { await keepTab(tab); after?.() } catch (e) { fail(form, e.message) } }
  if (tab.fresh) title.select()
  else if (matchMedia('(pointer:fine)').matches) form.s.focus()
  const close = async () => {
    if (title && title.value.trim() !== tab.name) await title.onchange()
    done ? done(rows.length ? tab : null) : $('#dlg').close()
  }
}

// ======================================================= sửa điều kiện
export function editRule(tab, { rows = [], after, done } = {}) {
  const m = S.m, C = MEASURES[m], preset = PRESETS[m].find(t => t.id === tab.id), options = k => typeof C[k][1] === 'function' ? C[k][1](rows) : Array.isArray(C[k][1]) ? C[k][1] : null
  let when = structuredClone(tab.when)
  const form = dialog(html`<form novalidate class="tabform">${head(tab.fresh ? 'Tab mới theo điều kiện' : 'Sửa tab')}
    <label><span>Tên tab</span><input name="title" maxlength="40" autocomplete="off" value="${tab.name}"></label>
    <div><h3>Hiện các mã có đủ</h3><ul class="conds" data-conds></ul><button type="button" class="slim" data-add>Thêm điều kiện</button></div>
    <p class="sub" data-match style="min-height:44px"></p><p class="err" role="alert"></p>
    <footer><span class="lead">${tab.own && !tab.fresh ? html`<button type="button" class="quiet" data-drop>Xóa tab này</button>` : preset ? html`<button type="button" class="quiet" data-reset>Về như ban đầu</button>` : ''}</span><button type="button" class="quiet" data-back>Hủy</button><button class="primary">Lưu tab</button></footer></form>`)
  const ul = $('[data-conds]', form), good = () => when.filter(([k, , v]) => options(k) ? v : Number.isFinite(v))
  const match = () => {
    const f = rule({ when: good() }), hit = good().length ? rows.filter(f).sort((a, b) => (b.val || 0) - (a.val || 0)) : []
    slot($('[data-match]', form), rows.length ? hit.length ? html`Lúc này có <b>${num(hit.length)}</b> mã khớp: ${hit.slice(0, 10).map(r => base(r.s)).join(', ')}${hit.length > 10 ? ' và các mã khác' : ''}.` : 'Lúc này chưa có mã nào khớp.' : '')
  }
  const draw = () => {
    slot(ul, when.map(([k, op, v], i) => { const o = options(k); return html`<li class="cond"><select data-k="${i}" aria-label="Điều kiện">${Object.entries(C).map(([x, [n]]) => html`<option value="${x}" ${x === k ? html`selected` : ''}>${n}</option>`)}</select>
      ${o ? html`<select data-v="${i}" aria-label="${C[k][0]}">${o.map(([x, n]) => html`<option value="${x}" ${x === v ? html`selected` : ''}>${n}</option>`)}</select>` : html`<select data-op="${i}" aria-label="So sánh"><option value=">=" ${op === '>=' ? html`selected` : ''}>ít nhất</option><option value="<=" ${op === '<=' ? html`selected` : ''}>nhiều nhất</option></select><span class="unit"><input data-v="${i}" inputmode="decimal" autocomplete="off" aria-label="${C[k][0]}" value="${plainNum(v)}">${C[k][1] ? html`<i>${C[k][1]}</i>` : ''}</span>`}
      <button type="button" class="icon slim" data-less="${i}" aria-label="Bỏ điều kiện" title="Bỏ điều kiện">${icon('close')}</button></li>` }))
    // khuôn chỉ đổi thuộc tính, ô người dùng đã chạm vào thì phải đặt lại giá trị
    for (const s of $$('select', ul)) { const [k, op, v] = when[s.dataset.k ?? s.dataset.op ?? s.dataset.v]; s.value = 'k' in s.dataset ? k : 'op' in s.dataset ? op : v }
    for (const x of $$('input', ul)) x.value = plainNum(when[x.dataset.v][2])
    $('[data-add]', form).hidden = when.length >= 6
    match()
  }
  const first = k => { const o = options(k); return o ? [k, '=', o[0]?.[0] ?? ''] : [k, '>=', { ch: 3, val: 10, val20: 10, vr: 2, net: 55, price: 10, rsi: 50, mfi: 50, nen: 80, ml: 10, rule: 50, top: 20, swing: 5 }[k] ?? 5] }
  const leave = t => done ? done(t) : $('#dlg').close()
  form.oninput = e => { const d = e.target.dataset; if ('v' in d && e.target.tagName === 'INPUT') { when[d.v][2] = parse(e.target.value) ?? NaN; match() } }
  form.onchange = e => { const d = e.target.dataset; if ('k' in d) { when[d.k] = first(e.target.value); draw() } if ('op' in d) { when[d.op][1] = e.target.value; match() } if ('v' in d && e.target.tagName === 'SELECT') { when[d.v][2] = e.target.value; match() } }
  form.addEventListener('click', async e => {
    const d = pressed(e)
    if (!d) return
    if ('add' in d) { when.push(first(Object.keys(C).find(k => !when.some(w => w[0] === k)) ?? 'ch')); draw() }
    if (d.less) { when.splice(+d.less, 1); draw() }
    if ('back' in d) leave(null)
    if ('reset' in d) { when = structuredClone(preset.when); form.elements.title.value = preset.name; draw() }
    if ('drop' in d) try { await put(tabs().filter(t => t.id !== tab.id)); after?.(); leave(null) } catch (x) { fail(form, x.message) }
  })
  form.onsubmit = async e => {
    e.preventDefault()
    const name = form.elements.title.value.trim(), same = preset && JSON.stringify(when) === JSON.stringify(preset.when)
    if (!name) return fail(form, 'Đặt tên cho tab.')
    if (!when.length || good().length < when.length) return fail(form, when.length ? 'Có điều kiện chưa điền số.' : 'Cần ít nhất một điều kiện.')
    const next = { ...tab, name, when, edited: preset ? !same : undefined, fresh: undefined }
    try { await keepTab(next); after?.(); leave(next) } catch (x) { fail(form, x.message) }
  }
  draw()
  if (tab.fresh) form.elements.title.select()
}

// ======================================================= sắp xếp các tab
const blank = () => 'u' + Date.now().toString(36)
/** open: gọi khi vừa thêm một tab, để Bảng giá mở luôn tab đó. */
export function manage(opt) {
  const { rows = [], after, open } = opt, back = t => { if (t?.id && !$('#dlg').open) return; manage(opt); if (t) open?.(t.id) }
  let undo = null
  const form = dialog(html`<form novalidate class="tabform">${head('Sửa các tab ở Bảng giá')}<p class="sub">Kéo để đổi chỗ, bỏ dấu tích để ẩn. Tab Tất cả luôn đứng đầu.</p><ul class="edit-rows tabs-rows" data-rows></ul><p class="err" role="alert"></p>
    <div class="bar"><button type="button" data-new="list">Thêm tab theo mã</button><button type="button" data-new="rule">Thêm tab theo điều kiện</button></div>
    <footer><span class="lead sub" data-say></span><button type="button" class="primary" data-close>Xong</button></footer></form>`), ul = $('[data-rows]', form)
  const kind = t => { const l = members(t); return l ? `${num(l.length)} mã` : `${num(rows.filter(rule(t)).length)} mã khớp${t.edited ? ', đã sửa' : ''}` }
  const draw = () => {
    slot(ul, tabs().filter(t => t.id !== 'all').map(t => html`<li data-id="${t.id}" class="${t.off ? 'idle' : ''}">${grip(t.name)}<label><input type="checkbox" data-show="${t.id}" ${t.off ? '' : html`checked`}><b>${t.name}</b></label><span class="sub">${kind(t)}</span>${t.kind === 'seen' ? html`<span></span>` : html`<button type="button" class="slim" data-open="${t.id}">Sửa</button>`}${t.own ? html`<button type="button" class="icon slim" data-cut="${t.id}" aria-label="Xóa tab ${t.name}" title="Xóa tab">${icon('trash')}</button>` : html`<span></span>`}</li>`))
    for (const c of $$('[data-show]', ul)) c.checked = !tabs().find(t => t.id === c.dataset.show).off
    slot($('[data-say]', form), undo ? html`${undo.say} <button type="button" class="edit" data-undo>Hoàn tác</button>` : held[S.m].saved.length ? html`<button type="button" class="edit" data-default>Về bộ tab ban đầu</button>` : '')
  }
  const commit = async (list, say) => { const old = tabs(); try { await put(list); undo = say ? { list: old, say } : null; fail(form, '') } catch (e) { fail(form, e.message) } draw(); after?.() }
  sortable(ul, ids => { const by = new Map(tabs().map(t => [t.id, t])); commit([by.get('all'), ...ids.map(i => by.get(i))]) })
  form.onsubmit = e => e.preventDefault()
  form.addEventListener('change', e => { const id = e.target.dataset.show; if (id) commit(tabs().map(t => t.id === id ? { ...t, off: !e.target.checked } : t)) })
  form.addEventListener('click', e => {
    const d = pressed(e)
    if (!d) return
    if (d.new) return d.new === 'list' ? editList({ id: blank(), name: 'Tab mới', own: true, kind: 'list', list: [], fresh: true }, { ...opt, done: back }) : editRule({ id: blank(), name: 'Tab mới', own: true, when: [['ch', '>=', 3], ['val', '>=', 10]], fresh: true }, { ...opt, done: back })
    if (d.open) { const t = tabs().find(x => x.id === d.open); return t.kind ? editList(t, { ...opt, done: () => back() }) : editRule(t, { ...opt, done: () => back() }) }
    if (d.cut) { const t = tabs().find(x => x.id === d.cut); commit(tabs().filter(x => x.id !== d.cut), `Đã xóa tab ${t.name}.`) }
    if ('undo' in d) commit(undo.list)
    if ('default' in d) commit([], 'Đã về bộ tab ban đầu.')
  })
  draw()
}
