// Trang Thử chiến lược: ghép điều kiện mua bán của bạn rồi chạy lại trên mười năm giá thật.
import { $, $$, S, api, attempt, dir, dm, dmy, html, icon, link, num, parse, pct, plainNum, slot, spct, toast } from './lib.js'
import { lineChart } from './charts.js'

const EXITS = [['stop', 'Cắt lỗ (%)'], ['take', 'Chốt lời (%)'], ['trail', 'Cắt lỗ kéo theo đỉnh (%)'], ['hold', 'Giữ tối đa (phiên)']]
const PICK = [['strong', 'Mã tăng mạnh nhất 60 phiên'], ['liquid', 'Mã giao dịch nhiều nhất'], ['weak', 'Mã giảm nhiều nhất 20 phiên']]
const fresh = x => structuredClone({ name: '', buy: [], sell: [], stop: 0, take: 0, trail: 0, hold: 0, slots: 10, liq: 5, pick: 'strong', years: 10, ...x })

export const lab = {
  d: null, x: null, r: null, chart: null, timer: 0, busy: false, error: '',
  async show(el) {
    if (S.m !== 'vn') { el.innerHTML = html`<div class="empty"><h2>Thử chiến lược chỉ có cho cổ phiếu</h2><p>Phần này cần lịch sử mười năm của hàng trăm mã để so với chọn bừa. Bấm Cổ phiếu ở cột bên để mở.</p></div>`; return }
    el.innerHTML = html`<h1 class="hide">Thử chiến lược</h1><div class="workspace strategy"><section class="cell panel" data-top><p class="busy sub">Đang tải mẫu chiến lược</p></section><div class="split labby"><section class="cell panel" data-form></section><section class="cell panel" data-out aria-live="polite"></section></div></div>`
    this.d = await api('lab')
    this.x ??= fresh(this.d.samples[0])
    this.head(); this.form(); this.result()
    if (this.d.status.busy) this.poll()
    else if (this.d.status.ready && !this.r) this.run(true)      // vào trang là thấy ngay một kết quả thật của mẫu đầu tiên
  },
  hide() { clearTimeout(this.timer); this.chart?.destroy(); this.chart = null },
  head() {
    const s = this.d.status
    slot($('[data-top]'), html`<h2 class="section-title">${icon('thu-chien-luoc')}Thử chiến lược của bạn</h2><p style="max-width:85ch;margin-top:4px">Chọn lúc nào mua, lúc nào bán. Phần mềm chạy lại từng phiên trên giá thật, mua ở giá mở cửa hôm sau, chờ T+2, trừ phí và thuế, rồi so với cách không làm gì và với chọn mã bừa.</p>
      <div class="bar" style="margin-top:10px">${s.busy ? html`<span class="sub busy">${s.step}</span>` : s.ready ? html`<span class="sub">Lịch sử ${num(s.names)} mã, từ ${dmy(s.from)} đến ${dmy(s.to)}.</span>${s.old ? html`<button class="slim" data-fetch>Cập nhật lịch sử</button>` : ''}` : html`<button class="primary" data-fetch>Tải lịch sử giá</button><span class="sub">Tải một lần, khoảng 350 mã trong vài phút.</span>`}${s.error ? html`<span class="err">${s.error}</span>` : ''}</div>`)
  },
  async poll() {
    clearTimeout(this.timer)
    const d = await api('lab').catch(() => null)
    if (S.view !== 'thu-chien-luoc' || !d) return
    this.d.status = d.status
    this.head(); this.buttons()
    if (d.status.busy) this.timer = setTimeout(() => this.poll(), 1000)
  },

  // ----- khung chọn điều kiện -----
  row(side, c, i) {
    const [, params] = this.d.conds[c.k]
    return html`<li class="cond"><select data-cond="${side}.${i}" aria-label="Điều kiện">${Object.entries(this.d.conds).map(([k, [n]]) => html`<option value="${k}" ${k === c.k ? html`selected` : ''}>${n}</option>`)}</select>
      ${params.map(([p, base, , , u]) => p === 'p' ? html`<select data-param="${side}.${i}.p" aria-label="Mẫu nến">${Object.entries(this.d.patterns).map(([k, n]) => html`<option value="${k}" ${k === c.p ? html`selected` : ''}>${n}</option>`)}</select>` : html`<span class="unit"><input data-param="${side}.${i}.${p}" inputmode="decimal" autocomplete="off" value="${plainNum(c[p] ?? base)}" aria-label="${u || 'mức'}">${u}</span>`)}
      <button type="button" class="icon slim" data-less="${side}.${i}" aria-label="Bỏ điều kiện ${side === 'buy' ? 'mua' : 'bán'} ${i + 1}" title="Bỏ điều kiện">${icon('close')}</button></li>`
  },
  form() {
    const x = this.x, el = $('[data-form]'), saved = this.d.saved
    slot(el, html`<h3>Bắt đầu từ mẫu có sẵn</h3><div class="tags" style="margin-top:8px">${this.d.samples.map((s, i) => html`<button type="button" data-sample="${i}">${s.name}</button>`)}</div>
      ${saved.length ? html`<h3 style="margin-top:14px">Chiến lược đã lưu</h3><ul class="list">${saved.map((s, i) => html`<li><button type="button" class="edit" data-saved="${i}">${s.name}</button><button type="button" class="icon slim" data-drop="${s.name}" aria-label="Xóa ${s.name}" title="Xóa">${icon('close')}</button></li>`)}</ul>` : ''}
      <h3 class="rule-title buy-rule">Mua khi có đủ</h3><ul class="conds">${x.buy.map((c, i) => this.row('buy', c, i))}</ul>${x.buy.length < 6 ? html`<button type="button" class="slim" data-more-cond="buy">${icon('plus')}Thêm điều kiện mua</button>` : ''}
      <h3 class="rule-title sell-rule">Bán khi gặp một trong các điều kiện</h3>${x.sell.length ? html`<ul class="conds">${x.sell.map((c, i) => this.row('sell', c, i))}</ul>` : html`<p class="sub">Chưa chọn, chỉ thoát theo các mức bên dưới.</p>`}${x.sell.length < 4 ? html`<button type="button" class="slim" data-more-cond="sell">${icon('plus')}Thêm điều kiện bán</button>` : ''}
      <div class="fields" style="margin-top:14px">${EXITS.map(([k, n]) => html`<label><span>${n}</span><input data-set="${k}" inputmode="decimal" autocomplete="off" value="${plainNum(x[k])}" placeholder="0 là không dùng"></label>`)}</div>
      <h3 class="rule-title">Danh mục</h3><div class="fields" style="margin-top:8px"><label><span>Giữ tối đa bao nhiêu mã</span><input data-set="slots" inputmode="numeric" autocomplete="off" value="${x.slots}"></label><label><span>Mã giao dịch từ (tỷ đồng mỗi phiên)</span><input data-set="liq" inputmode="decimal" autocomplete="off" value="${plainNum(x.liq)}"></label>
        <label><span>Nhiều mã cùng đạt thì ưu tiên</span><select data-set="pick">${PICK.map(([k, n]) => html`<option value="${k}" ${x.pick === k ? html`selected` : ''}>${n}</option>`)}</select></label><label><span>Thử trong (năm)</span><input data-set="years" inputmode="numeric" autocomplete="off" value="${x.years}"></label></div>
      <p class="err" role="alert" data-fail style="margin-top:12px"></p><div class="bar" style="margin-top:14px" data-go></div>`)
    this.buttons()
    const put = (path, v) => { const [side, i, p] = path.split('.'); this.x[side][+i][p] = v }
    for (const s of $$('[data-cond]', el)) s.onchange = () => { const [side, i] = s.dataset.cond.split('.'); this.x[side][+i] = this.blank(s.value); this.form() }
    for (const s of $$('[data-param]', el)) s.onchange = () => put(s.dataset.param, s.tagName === 'SELECT' ? s.value : parse(s.value) ?? '')
    for (const s of $$('[data-set]', el)) s.onchange = () => { this.x[s.dataset.set] = s.tagName === 'SELECT' ? s.value : parse(s.value) ?? 0 }
  },
  blank(k) { return { k, ...Object.fromEntries(this.d.conds[k][1].map(([p, base]) => [p, base])) } },
  buttons() {
    slot($('[data-go]'), html`<button type="button" class="primary" data-run ${this.busy || !this.d.status.ready ? html`disabled` : ''}>${this.busy ? 'Đang chạy…' : 'Chạy thử'}</button><button type="button" data-keep>Lưu chiến lược</button>${this.d.status.ready ? '' : html`<span class="sub">Tải lịch sử giá trước đã.</span>`}`)
    slot($('[data-fail]'), this.error)
  },

  // ----- kết quả -----
  async run(first) {
    this.busy = true
    this.error = ''
    this.buttons()
    $('[data-out]').classList.add('loading')
    const r = await api('lab/test', { body: this.x }).catch(e => { this.error = e.message })
    this.busy = false
    if (S.view !== 'thu-chien-luoc') return
    $('[data-out]').classList.remove('loading')
    if (r) this.r = r
    this.buttons()
    this.result()
    const at = $('[data-out]').getBoundingClientRect().top
    if (r && first !== true && (at < 0 || at > innerHeight * .6)) $('[data-out]').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })
  },
  result() {
    const r = this.r, el = $('[data-out]')
    this.chart?.destroy()
    this.chart = null
    if (!r) return void slot(el, html`<h3 class="section-title">${icon('danh-gia')}Kết quả</h3><p class="sub" style="margin-top:8px;max-width:60ch">Chọn một mẫu rồi bấm Chạy thử. Sửa từng điều kiện để xem cái gì thật sự có ích. Càng thử nhiều thì càng dễ gặp một cách đẹp nhờ may mắn, nên cách nào chỉ đẹp ở đúng một con số thì đừng tin.</p>`)
    const [tone, title, text] = r.verdict, k = r.luck, line = (n, a, b, c, f, color = true) => html`<tr><td>${n}</td>${[a, b, c].map(v => html`<td class="${color ? dir(v) : ''}">${f(v)}</td>`)}</tr>`
    slot(el, html`<p class="big ${{ good: 'up', bad: 'down' }[tone] ?? ''}">${title}</p><p style="max-width:75ch;margin-top:2px">${text}</p>
      <table class="cmp"><thead><tr><th>${dmy(r.from)} đến ${dmy(r.to)}</th><th>Chiến lược này</th><th>Giữ đều mọi mã</th><th>VN-Index</th></tr></thead><tbody>${line('Lãi mỗi năm', r.mine.cagr, r.all.cagr, r.index.cagr, v => spct(v))}${line('Tổng lãi', r.mine.total, r.all.total, r.index.total, v => spct(v, 0))}${line('Sụt giảm sâu nhất', r.mine.dd, r.all.dd, r.index.dd, v => pct(v, 0))}</tbody></table>
      <div class="legend" data-legend style="margin-top:12px;min-height:20px"></div><div class="chart" data-chart></div>
      <dl class="kpis"><div><dt>Số lệnh</dt><dd>${num(r.n)}${r.hold ? html`<small>giữ trung bình ${num(r.hold)} phiên</small>` : ''}</dd></div>${r.win != null ? html`<div><dt>Thắng</dt><dd>${pct(r.win, 0)}<small>lãi ${spct(r.avg_win)}, lỗ ${spct(r.avg_loss)} mỗi lệnh</small></dd></div>` : ''}
        <div><dt>Nửa đầu và nửa sau</dt><dd><span class="${dir(r.halves[0])}">${spct(r.halves[0], 0)}</span> và <span class="${dir(r.halves[1])}">${spct(r.halves[1], 0)}</span><small>lãi mỗi năm</small></dd></div>
        ${k ? html`<div><dt>So với chọn mã bừa</dt><dd>hơn ${num(k.beat)} trong ${num(k.times)} lần<small>chọn bừa thường được ${spct(k.mid)} mỗi năm</small></dd></div>` : ''}</dl>
      ${r.now ? html`<h3 style="margin-top:20px">Mã đang khớp điều kiện mua</h3><p style="margin-top:4px;max-width:80ch">${r.now.n ? html`Hết phiên ${dm(r.now.day)}: ${r.now.symbols.map((s, i) => html`${i ? ', ' : ''}${link(s)}`)}${r.now.n > r.now.symbols.length ? ` và ${num(r.now.n - r.now.symbols.length)} mã nữa` : ''}.` : `Hết phiên ${dm(r.now.day)} không có mã nào.`}</p>` : ''}
      <details class="fold"><summary>Xem từng năm</summary><div class="scroll"><table class="cmp"><thead><tr><th>Năm</th><th>Chiến lược này</th><th>Giữ đều mọi mã</th><th>VN-Index</th></tr></thead><tbody>${r.years.toReversed().map(([y, a, b, c]) => html`<tr><td>${y}</td><td class="${dir(a)}">${spct(a, 0)}</td><td class="${dir(c)}">${spct(c, 0)}</td><td class="${dir(b)}">${spct(b, 0)}</td></tr>`)}</tbody></table></div></details>
      ${r.trades.length ? html`<details class="fold"><summary>Xem ${num(r.trades.length)} lệnh gần nhất</summary><div class="scroll" style="max-height:320px;overflow:auto"><table class="cmp"><thead><tr><th>Mã</th><th>Mua</th><th>Bán</th><th>Số phiên</th><th>Lãi/lỗ</th></tr></thead><tbody>${r.trades.map(t => html`<tr><td>${link(t.symbol)}</td><td>${dmy(t.buy)}</td><td>${dmy(t.sell)}</td><td>${num(t.n)}</td><td class="${dir(t.ret)}">${spct(t.ret)}</td></tr>`)}</tbody></table></div></details>` : ''}
      <p class="sub" style="margin-top:12px;max-width:85ch">Danh sách thử chỉ gồm mã còn niêm yết hôm nay, nên mọi con số đều đẹp hơn thực tế một chút, kể cả cột giữ đều. Hãy so với cột đó thay vì nhìn riêng số lãi. Trước khi dùng tiền thật thì tập ở tài khoản luyện tập.</p>`)
    this.chart = lineChart($('[data-chart]', el), $('[data-legend]', el), r.d, [{ name: 'VN-Index', color: 'ink2', data: r.ix, thin: 1, dash: 1 }, { name: 'Giữ đều mọi mã', color: 'rest', data: r.flat }, { name: 'Chiến lược này', color: 'mine', data: r.curve }], { format: v => '×' + num(v, 2), axis: v => '×' + num(v, v < 9.95 ? 1 : 0), log: true })
  },
  click(e) {
    const t = e.target.closest('button'), d = t?.dataset
    if (!t) return
    if ('fetch' in d) attempt(async () => { this.d.status = await api('lab/fetch', { body: {} }); this.head(); this.poll() })
    if (d.sample) { this.x = fresh(this.d.samples[+d.sample]); this.error = ''; this.form() }
    if (d.saved) { this.x = fresh(this.d.saved[+d.saved]); this.error = ''; this.form() }
    if (d.less) { const [side, i] = d.less.split('.'); this.x[side].splice(+i, 1); this.form() }
    if (d.moreCond) { this.x[d.moreCond].push(this.blank(d.moreCond === 'buy' ? 'above' : 'below')); this.form() }
    if ('run' in d) this.run()
    if ('keep' in d) this.keep()
    if (d.drop) attempt(async () => { this.d.saved = (await api('lab/drop', { body: { name: d.drop } })).saved; this.form() })
  },
  keep() {
    import('./forms.js').then(({ dialog, head, fail }) => {
      const form = dialog(html`<form novalidate>${head('Lưu chiến lược')}<label><span>Tên</span><input name="name" autocomplete="off" maxlength="60" value="${this.x.name}"></label><p class="err" role="alert"></p><footer><button type="button" class="quiet" data-close>Hủy</button><button class="primary">Lưu</button></footer></form>`)
      form.onsubmit = async e => {
        e.preventDefault()
        try {
          this.x.name = form.elements.name.value
          this.d.saved = (await api('lab/save', { body: this.x })).saved
          $('#dlg').close()
          toast('Đã lưu chiến lược.')
          this.form()
        } catch (x) { fail(form, x.message) }
      }
      form.elements.name.select()
    })
  },
}
