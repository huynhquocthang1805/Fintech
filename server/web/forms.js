// Các hộp thoại: ghi lệnh, tài khoản luyện tập, nhập từ file, cảnh báo giá, dừng lỗ.
import { $, $$, S, amount, api, asPrice, attempt, base, dayName, dir, dm, dmy, gain, html, icon, money, num, parse, pct, plainNum, price, qty, slot, spct, toast, tone, unit, wholeQty } from './lib.js'
import { candle } from './glyph.js'
import { size } from './views.js'
import { ring } from './voice.js'

const dlg = $('#dlg')
let after = () => {}, live = null
/** Giá vừa đổi: hộp ghi lệnh đang mở cũng chạy theo. */
export const tick = () => { if (dlg.open) live?.() }
export const onSaved = f => { after = f }

export function dialog(content, wide = false) {
  live = null
  dlg.className = wide ? 'wide' : ''
  dlg.innerHTML = content
  const title = $('h2', dlg)
  if (title) dlg.setAttribute('aria-label', title.textContent)
  else dlg.removeAttribute('aria-label')
  dlg.scrollTop = 0
  if (!dlg.open) dlg.showModal()
  for (const b of $$('[data-close]', dlg)) b.onclick = () => dlg.close()
  return $('form', dlg)
}
export const head = title => html`<header><h2>${title}</h2><button type="button" class="icon" data-close aria-label="Đóng">${icon('close')}</button></header>`
export const fail = (form, text) => { $('.err', form).textContent = text }
/** Giờ của máy tính đang chạy sổ, vì điện thoại có thể lệch giờ hoặc khác múi giờ. */
const localNow = () => S.st?.now?.slice(0, 16) ?? new Date(Date.now() - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 16)

export async function names(m = S.m) {
  if (!S.names[m]) S.names[m] = await api('symbols', { m }).catch(() => [])
  return S.names[m]
}
/** Gợi ý mã khi gõ, không đổ cả nghìn mã vào trang. */
export function suggest(input) {
  const list = document.createElement('datalist')
  list.id = 'ds-' + Math.random().toString(36).slice(2)
  input.after(list)
  input.setAttribute('list', list.id)
  input.autocomplete = 'off'
  const fill = async () => {
    const k = input.value.trim().toUpperCase(), all = await names()
    const hit = all.filter(r => r.s.startsWith(k)).concat(k.length > 2 ? all.filter(r => !r.s.startsWith(k) && r.n.toUpperCase().includes(k)) : [])
    list.innerHTML = html`${hit.slice(0, 12).map(r => html`<option value="${base(r.s)}">${r.n}</option>`)}`
  }
  input.addEventListener('input', fill)
  input.addEventListener('focus', fill, { once: true })
}

// ---------- ghi lệnh ----------
const PAPER_KINDS = { buy: 'Mua', sell: 'Bán' }
const KINDS = { buy: 'Mua', sell: 'Bán', div: 'Cổ tức tiền', bonus: 'Cổ phiếu thưởng', deposit: 'Nạp tiền', withdraw: 'Rút tiền' }
const CRYPTO_KINDS = { buy: 'Mua', sell: 'Bán', deposit: 'Nạp tiền', withdraw: 'Rút tiền' }

export function txForm(seed = {}) {
  const vn = S.m === 'vn', paper = S.book === 'paper', kinds = paper ? PAPER_KINDS : vn ? KINDS : CRYPTO_KINDS, old = seed.id ? seed : null
  if (paper && !S.st.count) return paperForm()
  if (paper && !(seed.kind in PAPER_KINDS)) seed = { ...seed, kind: 'buy' }
  const t = { kind: 'buy', ts: localNow(), ...seed }
  const conf = S.st.conf, auto = { fee: !old, tax: !old }
  const form = dialog(html`<form novalidate class="order-form">${head(old ? 'Sửa giao dịch' : 'Ghi giao dịch')}
    <p class="book-name">${icon(paper ? 'luyen-tap' : 'danh-muc')} ${paper ? 'Luyện tập · Tiền ảo' : S.st.demo ? 'Dữ liệu mẫu · Lệnh giả' : 'Sổ thật'} · ${vn ? 'Cổ phiếu' : 'Crypto'}</p>
    <div class="kinds" role="radiogroup" aria-label="Loại giao dịch">${Object.entries(kinds).map(([k, v]) => html`<label><input type="radio" name="kind" value="${k}" ${t.kind === k ? html`checked` : ''}><span>${v}</span></label>`)}</div>
    ${paper ? html`<p class="note">${S.st.session === 'open' ? 'Lệnh khớp ngay theo giá thị trường, thêm 0,1% trượt giá, tiền trừ cộng ngay lúc khớp.' : S.st.session === 'break' ? 'Đang nghỉ trưa. Lệnh được ghi và giữ tiền ngay, khớp khi phiên chiều mở cửa.' : `Ngoài giờ giao dịch. Lệnh được ghi và giữ tiền ngay, khớp ở giá mở cửa ${dayName(S.st.next ?? S.st.now).toLowerCase()}.`} Dừng lỗ và lý do là bắt buộc khi mua.</p>` : ''}
    <div class="tx"><div class="fields order-fields">
      <label data-for="buy sell div bonus"><span>Mã</span><input name="symbol" placeholder="Nhập mã" value="${t.symbol ? base(t.symbol) : ''}" style="text-transform:uppercase"></label>
      <label class="date-field" data-real><span>Ngày giờ</span><input name="ts" type="datetime-local" value="${t.ts.slice(0, 16)}"></label>
      <label data-for="buy sell bonus"><span>Khối lượng</span><input name="qty" inputmode="decimal" value="${t.qty ? qty(t.qty) : ''}" autocomplete="off"></label>
      <label data-for="buy sell" data-real><span>Giá ${vn ? '(nghìn đồng)' : '(USDT)'}</span><input name="price" inputmode="decimal" value="${t.price ? plainNum(t.price) : ''}" autocomplete="off"></label>
      <div class="full quick" data-for="buy sell" data-quick></div>
      <label data-for="buy"><span>Dừng lỗ</span><input name="stop" inputmode="decimal" value="${plainNum(t.stop)}" autocomplete="off"></label>
      <label data-for="buy"><span>Mục tiêu</span><input name="target" inputmode="decimal" value="${plainNum(t.target)}" autocomplete="off"></label>
      <label data-for="deposit withdraw div"><span>Số tiền ${vn ? '(đồng)' : '(USDT)'}</span><input name="amount" inputmode="decimal" value="${t.amount ? qty(t.amount) : ''}" autocomplete="off"></label>
      <div data-for="buy sell" data-real class="fee-field"><label><span>Phí ${vn ? '(đồng)' : '(USDT)'}</span><input name="fee" inputmode="decimal" value="${old ? qty(t.fee) : ''}" autocomplete="off"></label>
        ${old ? html`<button class="edit" type="button" data-recalc-fee hidden title="Dùng biểu phí hiện tại cho lệnh này">Tính lại phí</button>` : ''}</div>
      <label data-for="sell div" data-real><span>Thuế ${vn ? '(đồng)' : '(USDT)'}</span><input name="tax" inputmode="decimal" value="${old ? qty(t.tax) : ''}" autocomplete="off"></label>
      <label data-for="buy" class="full"><span>Lý do vào lệnh</span><input name="tag" value="${t.tag || ''}" list="tags" placeholder="Ví dụ: vượt đỉnh, theo xu hướng"></label>
      <label class="full"><span>Ghi chú</span><textarea name="note" rows="2">${t.note || ''}</textarea></label>
    </div><aside class="order-summary">
      <h3>Tóm tắt giao dịch</h3>
      <div class="deal" data-deal></div>
      <dl class="sum" aria-live="polite"></dl>
      <p class="sub order-hint"></p>
      <div data-share></div>
    </aside></div>
    <datalist id="tags">${['Theo xu hướng', 'Vượt đỉnh', 'Bắt đáy', 'Theo tin', 'Tích lũy dài hạn'].map(x => html`<option value="${x}">`)}</datalist>
    <footer><p class="err" role="alert"></p><div class="order-total" data-total></div>
      <button type="button" class="quiet" data-close>Hủy</button><button class="primary" data-go>${old ? 'Lưu thay đổi' : 'Ghi vào sổ'}</button></footer></form>`, true)
  const f = form.elements, kind = () => f.kind.value, recalc = $('[data-recalc-fee]', form)
  suggest(f.symbol)
  // Mức giá do kế hoạch điền chỉ áp dụng cho mã ban đầu. Nhập tay từng ô sẽ giữ riêng ô đó.
  const planFields = new Set(!old && t.symbol ? [f.stop, f.target].filter(el => el.value) : [])
  for (const el of planFields) el.addEventListener('input', () => planFields.delete(el), { once: true })
  let quote = null, asked = '', filledPrice = !old && t.symbol ? f.price.value : '', filledFee = null
  const symbol = () => { const s = f.symbol.value.trim().toUpperCase().replace(/[^A-Z0-9]/g, ''); return !s || vn ? s : /USD[TC]$/.test(s) ? s : s + 'USDT' }
  const held = () => S.st.positions.find(p => p.symbol === symbol())

  async function look() {
    const s = symbol()
    if (s === asked) return
    if (asked) {
      for (const el of planFields) el.value = ''
      planFields.clear()
    }
    if (asked && (paper || filledPrice)) {
      if (paper || f.price.value === filledPrice) f.price.value = ''
      filledPrice = ''
    }
    asked = s
    quote = null
    draw()
    if (s.length < (vn ? 3 : 5)) return
    const st = await api('state', { q: { symbol: s } }).catch(() => null)
    if (asked !== s) return
    quote = st?.quotes[s] ?? null
    if (quote && !f.price.value && !old && new Date(localNow()) - new Date(f.ts.value) < 864e5) f.price.value = filledPrice = plainNum(quote.price)
    draw()
  }
  function values() {
    const near = quote?.price
    return { kind: kind(), id: old?.id, symbol: symbol(), ts: f.ts.value, qty: wholeQty(f.qty.value), price: asPrice(f.price.value, near), stop: asPrice(f.stop.value, near),
      target: asPrice(f.target.value, near), amount: amount(f.amount.value), fee: f.fee.value.trim() === '' ? null : parse(f.fee.value, vn), tax: f.tax.value.trim() === '' ? null : parse(f.tax.value, vn), tag: f.tag.value, note: f.note.value }
  }
  function draw() {
    const k = kind()
    form.dataset.kind = k
    for (const el of $$('[data-for]', form)) el.hidden = !el.dataset.for.split(' ').includes(k)
    if (paper) { for (const el of $$('[data-real]', form)) el.hidden = true; if (quote) f.price.value = plainNum(quote.price) }
    const v = values(), value = (k === 'buy' || k === 'sell') && v.qty && v.price ? v.qty * v.price * unit() : 0, r = vn ? Math.round : x => +x.toFixed(4), p = held()
    const suggestedFee = value ? qty(r(value * conf[k === 'buy' ? 'fee_buy' : 'fee_sell'] / 100)) : ''
    if (auto.fee) f.fee.value = suggestedFee
    if (recalc) {
      // Chỉ tính lại lần này khi người dùng chọn, không bật tự tính hoặc sửa thuế.
      // Khối lượng và giá về như cũ thì phí do nút này tính cũng về như cũ, phí tự gõ thì giữ.
      const same = v.qty === old.qty && v.price === old.price
      if (same && filledFee !== null) { if (f.fee.value === filledFee) f.fee.value = qty(old.fee); filledFee = null }
      recalc.hidden = !(value > 0 && !same)
      recalc.disabled = f.fee.value === suggestedFee
      recalc.onclick = () => { f.fee.value = filledFee = suggestedFee; draw() }
    }
    if (auto.tax) f.tax.value = k === 'sell' && value ? qty(r(value * conf.tax_sell / 100)) : k === 'div' && v.amount && vn ? qty(Math.round(v.amount * .05)) : ''
    const fee = parse(f.fee.value, vn) || 0, tax = parse(f.tax.value, vn) || 0
    const q = quote && { ...quote, ...S.st.quotes[v.symbol] }
    slot($('[data-deal]', form), q && ['buy', 'sell'].includes(k) ? html`${candle(q, 52, 18)}<div><p><b>${base(v.symbol)}</b> <span class="sub">${S.names[S.m]?.find(r => r.s === v.symbol)?.n ?? ''}</span></p><p class="fig ${tone(q)}"><b data-px="deal">${price(q.price)}</b> ${q.ref ? spct(q.price / q.ref - 1, 2) : ''}</p></div>${q.ceil ? html`<dl><dt>Trần</dt><dd class="ceil">${price(q.ceil)}</dd><dt>Tham chiếu</dt><dd class="ref">${price(q.ref)}</dd><dt>Sàn</dt><dd class="floor">${price(q.floor)}</dd></dl>` : ''}` : '')
    slot($('[data-quick]', form), k === 'sell' ? p ? html`<span class="sub available">Đang giữ ${qty(p.qty)}${p.pending ? `, ${qty(p.pending)} chưa về` : ''}</span>${[.25, .5, 1].map(x => html`<button type="button" class="slim" data-part="${x}">${x === 1 ? 'Bán hết' : pct(x, 0)}</button>`)}` : ''
      : html`<span class="sub">Dùng</span>${[.25, .5, 1].map(x => html`<button type="button" class="slim" data-part="${x}">${pct(x, 0)} tiền</button>`)}<button type="button" class="slim" data-part="risk" ${v.stop && v.stop < v.price ? '' : html`disabled`} title="Khối lượng để chạm dừng lỗ thì chỉ mất ${num(conf.risk, 1)}% tài sản">Theo rủi ro ${num(conf.risk, 1)}%</button>`)
    const rows = []
    if (value) rows.push(['Giá trị', money(value)])
    const free = S.st.summary.free
    if (k === 'buy' && value) {
      rows.push(['Tổng tiền trả', money(value + fee)])
      if (!old && (paper || S.st.summary.invested > 0)) rows.push(['Còn dùng được', html`<span class="${free - value - fee < 0 ? 'down' : ''}">${money(free - value - fee)}</span>`])
      if (v.stop && v.stop < v.price) {
        const lose = (v.price - v.stop) * v.qty * unit() + fee + v.stop * v.qty * unit() * (conf.fee_sell + conf.tax_sell) / 100, eq = S.st.summary.equity
        rows.push(['Mất nếu chạm dừng lỗ', html`<span class="down">${money(lose)}</span>${eq > 0 ? ` (${pct(lose / eq)} tài sản)` : ''}`])
      }
    }
    if (k === 'sell' && value) {
      rows.push(['Tiền nhận về', html`${money(value - fee - tax)}${vn && due(f.ts.value, paper) ? ` vào trưa ${dm(due(f.ts.value, paper))}` : ''}`])
      if (p && !old) { const g = value - fee - tax - p.avg * unit() * v.qty; rows.push(['Lãi/lỗ so với giá vốn', html`<b class="${dir(g)}">${gain(g)}</b>`]) }
    }
    if ((k === 'deposit' || k === 'withdraw') && v.amount) rows.push([KINDS[k], money(v.amount)])
    if (k === 'div' && v.amount) rows.push(['Thực nhận sau thuế', money(v.amount - tax)])
    if (k === 'bonus' && p && v.qty && !old) rows.push(['Giá vốn sau khi nhận', price(p.cost / (p.qty + v.qty) / unit())])
    slot($('.sum', form), html`${rows.map(([a, b]) => html`<dt>${a}</dt><dd>${b}</dd>`)}`)
    const total = rows[value ? 1 : 0]
    slot($('[data-total]', form), total ? html`<small>${total[0]}</small><b>${total[1]}</b>` : '')
    slot($('.order-hint', form), rows.length ? '' : k === 'buy' || k === 'sell' ? 'Nhập mã và khối lượng để xem tổng tiền.' : k === 'bonus' ? 'Chọn mã đang giữ và nhập số cổ phiếu thưởng để xem giá vốn mới.' : 'Nhập số tiền để xem tóm tắt.')
    slot($('[data-share]', form), share(k, v, value, p, old))
    const go = $('[data-go]', form)
    go.className = `primary ${k === 'buy' ? 'buy' : k === 'sell' ? 'sell' : ''}`
    if (!old) go.textContent = k === 'buy' || k === 'sell' ? `${paper ? 'Đặt' : 'Ghi'} lệnh ${k === 'buy' ? 'mua' : 'bán'}` : 'Ghi vào sổ'
  }
  /** Chọn nhanh khối lượng: một phần tiền, một phần hàng, hoặc vừa đủ để dừng lỗ chạm thì chỉ mất đúng mức đã đặt. */
  form.addEventListener('click', e => {
    const x = e.target.closest('[data-part]')?.dataset.part
    if (!x) return
    const v = values(), k = kind(), p = held(), lot = vn ? 100 : 0, px = v.price || quote?.price, s = S.st.summary
    let n = 0
    if (k === 'sell') { const have = Math.max(0, p.qty - p.pending) || p.qty; n = x === '1' ? have : have * x } else if (x === 'risk') n = size({ entry: px, stop: v.stop, risk: conf.risk }, { equity: s.equity, cash: s.free, held: p?.value ?? 0, conf })?.qty ?? 0
    else n = Math.max(0, s.free) * x / (px * unit() * (1 + conf.fee_buy / 100) * (paper ? 1.001 : 1))
    if (!px && k === 'buy') return fail(form, 'Nhập mã để lấy giá trước đã.')
    if (lot && !(k === 'sell' && x === '1')) n = Math.floor(n / lot + 1e-9) * lot
    if (!vn) n = +n.toPrecision(6)
    fail(form, n > 0 ? '' : k === 'buy' ? x === 'risk' ? 'Tỷ trọng tối đa hoặc tiền còn lại không đủ cho một lô 100 cổ phiếu.' : 'Số tiền này chưa đủ một lô 100 cổ phiếu.' : 'Chưa đủ một lô 100 cổ phiếu, bấm Bán hết để bán lẻ.')
    if (n > 0) f.qty.value = qty(n)
    draw()
  })
  live = () => { if (S.st.quotes[symbol()]) draw() }
  form.addEventListener('input', e => { if (e.target.name in auto) auto[e.target.name] = false; fail(form, ''); draw(); if (e.target.name === 'symbol') look() })
  f.price.addEventListener('input', () => { filledPrice = '' })
  f.symbol.addEventListener('change', look)
  form.onsubmit = async e => {
    e.preventDefault()
    const btn = $('footer .primary', form)
    btn.disabled = true
    try {
      const v = values()
      const done = await api('tx', { body: v })
      dlg.close()
      if (!old && !done.queued) ring(v.kind === 'buy' || v.kind === 'sell' ? v.kind : 'cash')
      await after()
      const name = `${KINDS[v.kind].toLowerCase()} ${v.qty ? qty(v.qty) + ' ' : ''}${v.symbol ? base(v.symbol) : ''}`.trim(), left = S.st?.summary.free, rest = left != null && (paper || S.st.summary.invested > 0) ? ` Còn dùng được ${money(left)}.` : ''
      toast(done.queued ? `Đã đặt lệnh ${name}, khớp ${done.noon ? 'khi phiên chiều mở cửa' : `ở giá mở cửa ${dayName(done.day).toLowerCase()}`}.${done.hold ? ` Tạm giữ ${money(done.hold)}.` : ''}${rest}`
        : old ? 'Đã lưu thay đổi.' : ['deposit', 'withdraw'].includes(v.kind) ? `Đã ghi ${KINDS[v.kind].toLowerCase()} ${money(v.amount)}.${rest}`
        : paper ? `Đã khớp ${name} ở ${price(done.price)}, ${done.change < 0 ? 'trừ' : 'nhận'} ${money(Math.abs(done.change))}.${rest}` : `Đã ghi ${name}.${rest}`, 'Xem lịch sử', () => { location.hash = 'nhat-ky' })
    } catch (x) { fail(form, x.message); btn.disabled = false }
  }
  look()
  draw()
  const first = !t.symbol && !['deposit', 'withdraw'].includes(t.kind) ? f.symbol : ['deposit', 'withdraw', 'div'].includes(t.kind) ? f.amount : f.qty
  first.focus()
}

/** Sau lệnh này tài sản chia ra sao: mã này, các mã khác, tiền mặt. Vạch đứng là tỷ trọng tối đa bạn đặt cho một mã. */
function share(k, v, value, p, old) {
  const s = S.st.summary, cap = S.st.conf.max_weight / 100
  if (old || !value || !(s.equity > 0) || !['buy', 'sell'].includes(k)) return ''
  const was = (p?.value ?? 0) / s.equity, now = Math.max(0, was + (k === 'buy' ? 1 : -1) * value / s.equity), rest = (s.stock - (p?.value ?? 0)) / s.equity, cash = Math.max(0, 1 - now - rest), over = k === 'buy' && now > cap + .005
  return html`<div class="share"><div class="share-bar"><i class="this" style="flex:${now.toFixed(4)}"></i><i class="rest" style="flex:${rest.toFixed(4)}"></i><i class="cash" style="flex:${cash.toFixed(4)}"></i>${k === 'buy' ? html`<u style="left:${(cap * 100).toFixed(1)}%" title="Tỷ trọng tối đa bạn đặt cho một mã"></u>` : ''}</div>
    <p class="sub"><b class="${over ? 'down' : ''}">${base(v.symbol)} ${pct(was, 0)} thành ${pct(now, 0)}</b>, mã khác ${pct(rest, 0)}, tiền ${pct(cash, 0)}${over ? `. Vượt mức tối đa ${num(S.st.conf.max_weight)}% bạn đặt cho một mã` : ''}</p></div>`
}

/** Ngày tiền bán về, máy chủ tính sẵn cho phiên hiện tại vì phải trừ cả ngày lễ. Lệnh ghi lùi ngày thì thôi không đoán. */
const due = (ts, paper) => paper || ts.slice(0, 10) === S.st.now.slice(0, 10) ? S.st.settle : null

// ---------- tài khoản luyện tập ----------
export async function paperForm(again = false) {
  const m = S.m, vn = m === 'vn'
  const form = dialog(html`<form class="paper-form" novalidate>${head(again ? 'Đặt lại tiền ảo' : 'Mở tài khoản luyện tập')}
    <p class="book-name">${icon('luyen-tap')} Tiền ảo · ${vn ? 'Cổ phiếu' : 'Crypto'}</p>
    ${again ? html`<p>Chỉ đặt lại tiền ảo cho <b>${vn ? 'cổ phiếu' : 'crypto'}</b>. Sổ thật và tài khoản luyện tập ${vn ? 'crypto' : 'cổ phiếu'} không thay đổi.</p>
      <p>Các lệnh đang chờ sẽ bị hủy. Lượt hiện tại được lưu lại để bạn xem trong <b>Lịch sử</b>.</p>`
      : html`<p>Đặt đúng số vốn thật bạn định dùng. Tập với một tỷ rồi chơi thật với hai mươi triệu thì bài học không còn giống nhau.</p>`}
    <label><span>${again ? 'Vốn cho lượt mới' : 'Số tiền ảo'} ${vn ? '(đồng)' : '(USDT)'}</span><input name="amount" inputmode="decimal" autocomplete="off" autofocus></label>
    <p class="err" role="alert"></p>
    <footer><button type="button" class="quiet" data-close>Hủy</button><button class="primary">${again ? 'Đặt lại tiền ảo' : 'Mở tài khoản'}</button></footer></form>`)
  const field = form.elements.amount, submit = $('button.primary', form)
  form.onsubmit = async e => {
    e.preventDefault()
    if (submit.disabled) return
    submit.disabled = true
    try {
      const v = amount(field.value, m)
      await api('paper/start', { m, body: { amount: v } })
      if (!form.isConnected || m !== S.m) return
      dlg.close()
      toast(again ? `Đã bắt đầu lượt mới với ${money(v)}.` : `Đã nạp ${money(v)} tiền ảo.`)
      document.dispatchEvent(new Event('round'))
    } catch (x) { submit.disabled = false; fail(form, x.message) }
  }
  if (again) {
    // Trang Học cũng mở được từ sổ thật. Vốn đầu lượt là khoản nạp duy nhất, không phải tiền còn lại.
    let st = S.st
    if (st?.book !== 'paper' || st.market !== m) {
      field.placeholder = 'Đang lấy vốn đầu lượt…'
      field.disabled = submit.disabled = true
      try { st = await api('state', { m, q: { book: 'paper' } }) }
      catch (x) { field.placeholder = ''; return fail(form, x.message) }
      if (!form.isConnected || !dlg.open) return
      field.disabled = submit.disabled = false
    }
    field.value = vn ? num(st.summary.invested) : plainNum(st.summary.invested)
  } else {
    field.value = vn ? '50.000.000' : '2000'
  }
  field.select()
}

// ---------- nhập từ file ----------
export function importForm() {
  let data = null, name = '', revision = 0
  const form = dialog(html`<form novalidate class="import-form">${head('Nhập lệnh từ file')}
    <p>Chọn lịch sử khớp lệnh từ công ty chứng khoán hoặc sàn. Bảng cần có ngày, mã, mua hay bán, khối lượng và giá.</p>
    <label class="choose-file"><input type="file" name="file" accept=".xlsx,.csv,.txt,.tsv" aria-label="Chọn file lịch sử khớp lệnh">
      ${icon('nhat-ky')}<b>Chọn file</b><span data-file-name>.xlsx, .csv, .txt, .tsv</span></label>
    <label><span>Hoặc dán các ô đã chép từ Excel</span><textarea name="text" rows="5" placeholder="Ngày	Mã	Loại	Khối lượng	Giá	Phí	Thuế"></textarea></label>
    <div data-out role="status"></div><p class="err" role="alert"></p>
    <footer><button type="button" class="quiet" data-close>Hủy</button><button class="primary" disabled>Nhập vào sổ</button></footer></form>`, true)
  const f = form.elements, btn = $('footer .primary', form), box = $('[data-out]', form)
  async function check() {
    const current = ++revision
    $('[data-file-name]', form).textContent = name || '.xlsx, .csv, .txt, .tsv'
    fail(form, '')
    btn.disabled = true
    if (!data) { box.innerHTML = ''; btn.textContent = 'Nhập vào sổ'; return }
    box.innerHTML = html`<p class="sub busy">Đang kiểm tra lệnh và tìm dòng trùng</p>`
    try {
      const r = await api('import', { q: name ? { name } : {}, raw: data })
      if (current !== revision) return
      box.innerHTML = html`<p><b>${num(r.count)} lệnh mới</b>${r.dup ? `, bỏ qua ${num(r.dup)} lệnh đã có trong sổ` : ''}${r.errors.length ? `, ${num(r.errors.length)} dòng không đọc được` : ''}.</p>
        ${r.count ? html`<div class="preview"><table><thead><tr><th>Ngày</th><th class="l">Loại</th><th class="l">Mã</th><th>Khối lượng</th><th>Giá</th><th>Phí và thuế</th></tr></thead>
        <tbody>${r.rows.map(t => html`<tr><td>${dmy(t.ts)}</td><td class="l">${KINDS[t.kind]}</td><td class="l">${t.symbol ? base(t.symbol) : ''}</td><td>${t.qty ? qty(t.qty) : ''}</td><td>${t.price ? price(t.price) : money(t.amount)}</td><td>${money((t.fee || 0) + (t.tax || 0))}</td></tr>`)}</tbody></table></div>` : ''}
        ${r.errors.length ? html`<ul class="sub">${r.errors.map(x => html`<li>${x}</li>`)}</ul>` : ''}`
      if (r.problem) fail(form, r.problem)
      btn.disabled = !r.count || !!r.problem
      btn.textContent = r.count ? `Nhập ${num(r.count)} lệnh` : 'Nhập vào sổ'
    } catch (x) { if (current === revision) { box.innerHTML = ''; fail(form, x.message) } }
  }
  f.file.onchange = () => { clearTimeout(f.text.wait); data = f.file.files[0]; name = data?.name ?? ''; f.text.value = ''; check() }
  f.text.oninput = () => {
    revision++
    btn.disabled = true
    box.textContent = ''
    $('[data-file-name]', form).textContent = '.xlsx, .csv, .txt, .tsv'
    data = f.text.value.trim() ? f.text.value : null
    name = f.file.value = ''
    clearTimeout(f.text.wait)
    f.text.wait = setTimeout(check, 350)
  }
  form.onsubmit = async e => {
    e.preventDefault()
    if (!data || btn.disabled) return
    btn.disabled = true
    try {
      const r = await api('import', { q: { commit: 1, ...(name ? { name } : {}) }, raw: data })
      dlg.close()
      toast(`Đã nhập ${num(r.count)} lệnh.`)
      after()
    } catch (x) { fail(form, x.message); btn.disabled = false }
  }
}

// ---------- cảnh báo giá ----------
export function alertForm(symbol, near) {
  const form = dialog(html`<form class="alert-form" novalidate>${head(`Cảnh báo giá ${base(symbol)}`)}
    <label><span>Báo khi giá chạm ${S.m === 'vn' ? '(nghìn đồng)' : '(USDT)'}, hiện tại ${price(near)}</span><input name="price" inputmode="decimal" autocomplete="off"></label>
    <p class="err" role="alert"></p>
    <footer><button type="button" class="quiet" data-close>Hủy</button><button class="primary">Đặt cảnh báo</button></footer></form>`)
  form.onsubmit = async e => {
    e.preventDefault()
    try {
      const v = asPrice(form.elements.price.value, near)
      const r = await api('alert', { body: { symbol, price: v } })
      dlg.close()
      toast(`Sẽ báo khi ${base(symbol)} ${r.op === '>=' ? 'lên tới' : 'xuống tới'} ${price(v)}, miễn là phần mềm đang chạy trên máy tính.`)
      after()
    } catch (x) { fail(form, x.message) }
  }
  form.elements.price.focus()
}

// ---------- dừng lỗ, mục tiêu của vị thế ----------
export function planForm(p) {
  const form = dialog(html`<form class="plan-form" novalidate>${head(`Dừng lỗ và mục tiêu ${base(p.symbol)}`)}
    <p class="sub">Giá hiện tại ${price(p.price)}, giá vốn ${price(p.avg)}.${p.trail && p.trail < p.price ? ` Mức dừng lỗ theo biến động: ${price(p.trail)}.` : ''}</p>
    <div class="fields"><label><span>Dừng lỗ</span><input name="stop" inputmode="decimal" autocomplete="off" value="${plainNum(p.stop)}"></label>
    <label><span>Mục tiêu</span><input name="target" inputmode="decimal" autocomplete="off" value="${plainNum(p.target)}"></label></div>
    <p class="err" role="alert"></p>
    <footer><button type="button" class="quiet" data-close>Hủy</button><button class="primary">Lưu</button></footer></form>`)
  form.onsubmit = async e => {
    e.preventDefault()
    try {
      const v = k => asPrice(form.elements[k].value, p.price)
      await api('plan', { body: { symbol: p.symbol, stop: v('stop'), target: v('target') } })
      dlg.close()
      toast(`Đã lưu dừng lỗ và mục tiêu ${base(p.symbol)}.`)
      after()
    } catch (x) { fail(form, x.message) }
  }
  form.elements.stop.focus()
}

export const setStop = (symbol, stop) => attempt(async () => {
  const p = S.st.positions.find(x => x.symbol === symbol)
  await api('plan', { body: { symbol, stop, target: p?.target } })
  toast(`Đã đặt dừng lỗ ${base(symbol)} ở ${price(stop)}.`)
  after()
})
export const deleteTx = t => attempt(async () => {
  await api('tx/delete', { body: { id: t.id } })
  after()
  toast('Đã xóa khỏi sổ.', 'Hoàn tác', () => attempt(async () => { await api('tx', { body: { ...t, id: undefined } }); after() }))
})
