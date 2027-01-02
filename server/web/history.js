// Trang Lịch sử: mọi lệnh, sổ tiền theo thời gian và nhật ký thao tác, cho cả sổ thật lẫn tài khoản luyện tập.
import { $, $$, S, api, attempt, clock, dayName, dir, dm, dmy, gain, html, icon, link, money, num, price, qty, seg, slot, unit } from './lib.js'
import { lineChart } from './charts.js'
import { deleteTx, txForm } from './forms.js'

const KINDS = { buy: 'Mua', sell: 'Bán', div: 'Cổ tức tiền', bonus: 'Cổ phiếu thưởng', deposit: 'Nạp tiền', withdraw: 'Rút tiền' }
const WHAT = { ...KINDS, order: 'Đặt lệnh', cancel: 'Hủy lệnh', settle: 'Tiền, hàng về', edit: 'Sửa', delete: 'Xóa', plan: 'Dừng lỗ, mục tiêu', stop: 'Chạm dừng lỗ', target: 'Tới mục tiêu', alert: 'Cảnh báo giá', import: 'Nhập file', round: 'Lượt mới' }
const GROUPS = { money: ['Tiền thay đổi', ['buy', 'sell', 'div', 'bonus', 'deposit', 'withdraw', 'settle']], order: ['Đặt và hủy lệnh', ['order', 'cancel', 'buy', 'sell']], price: ['Chạm giá', ['stop', 'target', 'alert']], fix: ['Sửa, xóa, nhập', ['edit', 'delete', 'plan', 'import']] }
const change = t => ({ buy: -(t.qty * t.price * unit() + (t.fee || 0)), sell: t.qty * t.price * unit() - (t.fee || 0) - (t.tax || 0), div: t.amount - (t.tax || 0), bonus: 0, deposit: t.amount, withdraw: -t.amount })[t.kind]
const fees = t => (t.fee || 0) + (t.tax || 0)

export const history = {
  tab: 'lenh', book: null, round: '', find: '', kind: '', max: 150, d: null, chart: null,
  async show(el, arg) {
    const of = `${S.m}.${S.book}`, want = arg === 'luyen-tap' ? 'paper' : arg === 'so-that' ? 'real' : this.of === of ? this.book : S.book
    if (this.of !== of || want !== this.book) Object.assign(this, { round: '', kind: '', find: '', max: 150 })
    this.book = want
    this.of = of
    el.innerHTML = html`<h1 class="hide">Lịch sử</h1><div class="workspace history"><section class="cell panel" data-sum><p class="sub busy" role="status">Đang mở sổ</p><div class="loading-lines" aria-hidden="true"></div></section><section class="panel"><div class="cell screener" data-tools></div><div data-body></div></section></div>`
    await this.load()
  },
  hide() { this.chart?.destroy(); this.chart = null },
  saved() { return this.load() },
  noted() { return this.load() },
  async load() {
    const m = S.m, b = this.book, r = this.round, d = await api('history', { q: { book: b, ...(r ? { round: r } : {}) } })
    if (S.m !== m || S.view !== 'nhat-ky' || this.book !== b || this.round !== r) return
    this.d = d
    this.draw()
  },
  draw() { this.head(); this.tools(); this.body() },
  head() {
    const d = this.d, paper = this.book === 'paper', past = !!this.round
    slot($('[data-sum]'), html`<div class="bar"><h2 class="section-title">${icon('nhat-ky')}${paper ? past ? 'Một lượt luyện tập đã xong' : 'Tài khoản luyện tập' : 'Sổ thật'}</h2><span class="end bar">${seg('of', this.book, [['real', 'Sổ thật'], ['paper', 'Luyện tập']], 'Sổ đang xem')}
        ${paper && d.rounds?.length ? html`<select name="round" aria-label="Lượt luyện tập"><option value="">Lượt đang chơi</option>${d.rounds.toReversed().map(x => html`<option value="${x.n}" ${String(x.n) === this.round ? html`selected` : ''}>Lượt ${x.n}, ${dm(x.from)} đến ${dm(x.to)}, ${x.end >= x.start ? 'lãi' : 'lỗ'} ${money(Math.abs(x.end - x.start))}</option>`)}</select>` : ''}</span></div>
      ${d.tx.length ? html`<dl class="kpis"><div><dt>Tiền dùng được</dt><dd>${money(d.free)}</dd></div>
        ${d.hold ? html`<div><dt>Giữ cho lệnh chờ</dt><dd>${money(d.hold)}</dd></div>` : ''}
        ${d.due.map(([day, v]) => html`<div><dt>Về trưa ${dayName(day).toLowerCase()}</dt><dd>${money(v)}</dd></div>`)}
        <div><dt>Lãi/lỗ đã chốt</dt><dd class="${dir(d.realized)}">${gain(d.realized)}</dd></div>
        <div><dt>Phí và thuế đã trả</dt><dd>${money(d.fees)}</dd></div><div><dt>Vốn đã nạp</dt><dd>${money(d.invested)}</dd></div></dl>${d.invested <= 0 && d.free < 0 ? html`<p class="note" style="margin-top:12px">Sổ chưa ghi vốn ban đầu nên tiền đang bị âm. Ghi vốn một lần thì mọi số ở đây sẽ đúng. <button class="edit" data-do="deposit">Ghi vốn ban đầu</button></p>` : ''}` : ''}`)
    for (const b of $$('[data-of]')) b.onclick = () => { this.book = b.dataset.of; this.round = ''; attempt(() => this.load()) }
    const r = $('[name=round]')
    if (r) r.onchange = () => { this.round = r.value; attempt(() => this.load()) }
  },
  tools() {
    const el = $('[data-tools]'), log = this.tab === 'nhat-ky', cash = this.tab === 'tien'
    if (!el.firstElementChild) {
      el.innerHTML = html`<div class="bar"><span data-tabs></span><input name="find" type="search" placeholder="Tìm trong sổ" aria-label="Tìm mã, lý do hoặc ghi chú trong lịch sử" value="${this.find}" autocomplete="off" spellcheck="false"><span data-kinds></span><span class="sub" data-count></span><span class="end bar" data-files></span></div>`
      $('[name=find]', el).oninput = e => { this.find = e.target.value; this.body() }
    }
    slot($('[data-tabs]', el), seg('tab', this.tab, [['lenh', 'Lệnh'], ['tien', 'Sổ tiền'], ['nhat-ky', 'Nhật ký']], 'Kiểu xem'))
    for (const b of $$('[data-tab]', el)) b.onclick = () => { this.tab = b.dataset.tab; this.kind = ''; this.max = 150; this.draw() }
    const kinds = log ? Object.entries(GROUPS).map(([k, [v]]) => [k, v]) : Object.entries(KINDS).filter(([k]) => (cash || this.book === 'real' || ['buy', 'sell', 'deposit'].includes(k)) && (S.m === 'vn' || !['div', 'bonus'].includes(k)))
    slot($('[data-kinds]', el), html`<select name="kind" aria-label="Loại"><option value="">Tất cả loại</option>${kinds.map(([k, v]) => html`<option value="${k}" ${this.kind === k ? html`selected` : ''}>${v}</option>`)}</select>`)
    const k = $('[name=kind]', el)
    k.value = this.kind
    k.onchange = () => { this.kind = k.value; this.body() }
    slot($('[data-files]', el), html`${this.book === 'real' ? html`<button class="slim" data-import>Nhập từ file</button>` : ''}${this.d.tx.length && !this.round ? html`<a class="button slim" href="/api/export?market=${S.m}&book=${this.book}" download>Xuất Excel</a>` : ''}`)
  },
  hit(...text) { const k = this.find.trim().toLowerCase(); return !k || text.some(x => x?.toLowerCase().includes(k)) },
  count(n, all) { slot($('[data-count]'), all ? `${num(n)} dòng` : '') },
  body() {
    const el = $('[data-body]')
    if (this.tab !== 'tien') { this.chart?.destroy(); this.chart = null }
    if (!this.d.tx.length && !this.d.log.length) {
      this.count(0, 0)
      return void slot(el, html`<div class="empty">${icon('nhat-ky')}<h2>Chưa có giao dịch</h2><p>${this.book === 'paper' ? 'Chưa mở tài khoản luyện tập. Mở xong, mọi lần đặt, khớp, hủy lệnh và tiền thay đổi đều hiện ở đây.' : 'Sổ chưa có gì. Ghi lệnh đầu tiên là lịch sử bắt đầu chạy, tiền được cộng trừ theo từng lệnh.'}</p>${this.book === 'paper' ? html`<button class="primary" data-paper-open>Mở tài khoản luyện tập</button>` : S.book === 'paper' ? html`<button class="primary" data-book-go>Về sổ thật</button>` : html`<button class="primary" data-do="deposit">Ghi vốn ban đầu</button>`}</div>`)
    }
    this[{ lenh: 'orders', tien: 'cash', 'nhat-ky': 'log' }[this.tab]](el)
  },

  // ----- mọi lệnh -----
  orders(el) {
    const d = this.d, paper = this.book === 'paper', left = new Map(d.cash.filter(r => r.kind !== 'settle').map(r => [r.id, r.free])), byTx = new Map(d.tx.map(t => [t.id, t]))
    let rows = d.tx.map(t => ({ ...t, at: t.ts, money: change(t), free: left.get(t.id), state: 'done' }))
    if (paper) {
      const from = new Map(d.orders.filter(o => o.tx).map(o => [o.tx, o]))
      rows = rows.map(t => { const o = from.get(t.id); return o ? { ...t, made: o.made, at: o.done ?? t.ts } : t }).concat(d.orders.filter(o => !o.tx).map(o => ({ ...o, at: o.state === 'wait' ? o.made : o.done ?? o.made, price: null, money: o.state === 'wait' ? -(o.hold || 0) : null })))
        .sort((a, b) => (b.state === 'wait') - (a.state === 'wait') || (a.at < b.at ? 1 : a.at > b.at ? -1 : 0))
    }
    rows = rows.filter(t => (!this.kind || t.kind === this.kind) && this.hit(t.symbol, t.tag, t.note, t.why))
    this.count(rows.length, d.tx.length + d.orders.length)
    const state = t => t.state === 'wait' ? html`Đang chờ<small>${t.noon ? 'khớp khi mở phiên chiều' : `khớp giá mở cửa ${dm(t.day)}`}</small>` : t.state === 'done' ? html`${t.made && ['buy', 'sell'].includes(t.kind) ? 'Đã khớp' : 'Đã ghi'}${t.made && t.made.slice(0, 16) !== t.at.slice(0, 16) ? html`<small>đặt lúc ${clock(t.made)}${t.made.slice(0, 10) === t.at.slice(0, 10) ? '' : ` ngày ${dm(t.made)}`}</small>` : ''}` : html`${t.state === 'cancel' ? 'Đã hủy' : 'Không khớp'}<small class="wrap">${t.state === 'cancel' ? '' : t.why}</small>`
    slot(el, html`<div class="scroll"><table class="ledger orders"><thead><tr><th>Lúc</th><th class="l">Loại</th><th class="l">Mã</th><th>Khối lượng</th><th>Giá</th><th>Tiền vào/ra</th><th>Phí, thuế</th><th>Dùng được sau đó</th>${paper ? html`<th class="l">Trạng thái</th>` : ''}<th class="l">Lý do, ghi chú</th><th><span class="hide">Thao tác</span></th></tr></thead>
      <tbody>${rows.slice(0, this.max).map(t => html`<tr class="${t.state === 'cancel' || t.state === 'fail' ? 'idle' : ''}"><td>${dmy(t.at)} <small>${clock(t.at)}</small></td><td class="l"><span class="kind" data-kind="${t.kind}">${KINDS[t.kind]}</span></td><td class="l">${t.symbol ? link(t.symbol) : ''}</td><td data-label="KL">${t.qty ? qty(t.qty) : ''}</td><td data-label="Giá">${t.price ? price(t.price) : ''}</td>
        <td>${t.money == null ? '' : t.state === 'wait' ? t.money ? html`<small>tạm giữ</small>${money(-t.money)}` : '' : html`<span class="${t.kind === 'deposit' || t.kind === 'withdraw' ? '' : dir(t.money)}">${gain(t.money)}</span>`}</td><td data-label="Phí, thuế">${fees(t) ? money(fees(t)) : ''}</td><td data-label="Còn">${t.free == null ? '' : money(t.free)}</td>
        ${paper ? html`<td class="l order-status">${state(t)}</td>` : ''}<td class="l wrap">${t.tag}${t.note ? html`<small>${t.note}</small>` : ''}</td>
        <td>${!paper ? html`<span class="acts"><button class="icon slim" data-edit="${t.id}" aria-label="Sửa lệnh ${t.symbol || KINDS[t.kind]} ngày ${dmy(t.at)}" title="Sửa">${icon('edit')}</button><button class="icon slim" data-del="${t.id}" aria-label="Xóa lệnh ${t.symbol || KINDS[t.kind]} ngày ${dmy(t.at)}" title="Xóa">${icon('trash')}</button></span>` : t.state === 'wait' ? html`<button class="slim" data-cancel="${t.id}">Hủy</button>` : ''}</td></tr>`)}</tbody></table></div>${this.more(rows)}`)
  },
  more(rows) { return rows.length > this.max ? html`<p class="cell"><button data-more>Hiện thêm</button></p>` : rows.length ? '' : html`<p class="cell sub" role="status">Không có dòng nào khớp. Hãy đổi loại giao dịch hoặc từ khóa.</p>` },

  // ----- sổ tiền -----
  cash(el) {
    const d = this.d, all = d.cash, now = all.filter(r => !r.ahead), rows = all.filter(r => (!this.kind || r.kind === this.kind || (this.kind === 'sell' && r.kind === 'settle')) && this.hit(r.symbol))
    this.count(rows.length, all.length)
    if (!$('[data-line]', el)) { this.chart?.destroy(); this.chart = null; this.sig = ''; slot(el, html`<section class="cell row" data-line><h3>Tiền dùng được theo thời gian</h3><div class="legend" data-line-legend style="margin:4px 0;min-height:20px"></div><div class="chart short" data-line-chart></div></section><div data-rows></div>`) }
    // mỗi lần tiền đổi là một bậc, theo đúng giờ xảy ra
    const T = [], V = []
    for (const r of now.toReversed()) {
      const t = Date.parse(r.at.slice(0, 16) + ':00Z') / 1000
      if (V.length && Math.abs(V.at(-1) - r.free) < .5) continue
      T.push(Math.max(t, (T.at(-1) ?? 0) + 1))
      V.push(r.free)
    }
    if (T.length) { const t = Date.parse(S.st.now.slice(0, 16) + ':00Z') / 1000; if (t > T.at(-1)) { T.push(t); V.push(V.at(-1)) } }
    $('[data-line]', el).hidden = T.length < 3
    const sig = T.join() + V.join(), wide = Math.max(...V) - Math.min(...V)
    if (T.length > 2 && sig !== this.sig) { this.sig = sig; this.chart?.destroy(); this.chart = lineChart($('[data-line-chart]', el), $('[data-line-legend]', el), T, [{ name: 'Tiền dùng được', color: 'mine', data: V }], { format: v => money(v), axis: v => S.m === 'vn' ? `${num(v / 1e6, wide < 2e7 ? 1 : 0)} tr` : num(v), steps: true, zero: false }) }
    const word = r => r.kind === 'settle' ? html`Tiền bán ${qty(r.qty)} ${link(r.symbol)} về` : r.kind === 'buy' || r.kind === 'sell' ? html`${KINDS[r.kind]} ${qty(r.qty)} ${link(r.symbol)} giá ${price(r.price)}` : html`${KINDS[r.kind]}${r.symbol ? html` ${link(r.symbol)}` : ''}`
    slot($('[data-rows]', el), html`<div class="scroll"><table class="ledger"><thead><tr><th>Lúc</th><th class="l">Việc</th><th>Tiền vào</th><th>Tiền ra</th><th>Trong đó phí, thuế</th><th>Chờ về</th><th>Dùng được</th></tr></thead>
      <tbody>${rows.slice(0, this.max).map(r => html`<tr class="${r.ahead ? 'idle' : ''}"><td>${dmy(r.at)}<small>${clock(r.at)}</small></td><td class="l">${word(r)}${r.ahead ? html`<small>sắp tới</small>` : r.kind === 'sell' && r.coming ? html`<small>${money(r.coming)} chờ về trưa ${dm(r.due)}</small>` : ''}</td><td>${r.change > 0 ? money(r.change) : ''}</td><td>${r.change < 0 ? money(-r.change) : ''}</td><td>${r.kind !== 'settle' && fees(r) ? money(fees(r)) : ''}</td><td>${r.wait > .5 ? money(r.wait) : ''}</td><td><b>${money(r.free)}</b></td></tr>`)}</tbody></table></div>${this.more(rows)}
      <p class="cell sub">Tiền mua trừ ngay lúc khớp. ${S.m === 'vn' ? 'Tiền bán tới trưa T+2 mới dùng được, nên lúc bán nằm ở cột Chờ về rồi mới chuyển sang cột Dùng được.' : 'Tiền bán dùng được ngay.'}${d.hold ? ` Ngoài ra đang giữ ${money(d.hold)} cho lệnh chờ khớp, chưa trừ ở bảng này.` : ''}</p>`)
  },

  // ----- nhật ký thao tác -----
  log(el) {
    const pick = GROUPS[this.kind]?.[1], rows = this.d.log.filter(x => (!pick || pick.includes(x.kind)) && this.hit(x.text, x.symbol)), days = []
    this.count(rows.length, this.d.log.length)
    for (const x of rows.slice(0, this.max)) { const k = x.at.slice(0, 10); if (days.at(-1)?.[0] !== k) days.push([k, []]); days.at(-1)[1].push(x) }
    slot(el, html`<div class="cell diary">${days.map(([k, list]) => html`<section><h3>${dayName(k)}</h3><ul class="lines">${list.map(x => html`<li><time>${clock(x.at)}</time><div><p>${x.text}</p><small>${WHAT[x.kind] ?? ''}${x.change != null ? html`, <span class="${dir(x.change)}">${gain(x.change)}</span>` : ''}${x.change != null && x.free != null ? `, còn dùng được ${money(x.free)}` : ''}</small></div></li>`)}</ul></section>`)}</div>${this.more(rows)}`)
  },

  click(e) {
    const at = k => e.target.closest(`[data-${k}]`)?.dataset[k], id = at('edit') ?? at('del')
    if (at('edit')) txForm(this.d.tx.find(t => t.id === +id))
    if (at('del')) deleteTx(this.d.tx.find(t => t.id === +id))
    if (at('cancel')) attempt(async () => { await api('paper/cancel', { body: { id: +at('cancel') }, q: { book: 'paper' } }); document.dispatchEvent(new Event('saved')) })
    if (e.target.closest('[data-more]')) { this.max += 300; this.body() }
  },
}
