// Các trang chính và danh sách mọi trang. Mỗi trang có show() dựng khung một lần, paint() vẽ lại số của sổ, tick() khi giá vừa đổi.
import { $, $$, S, api, asPrice, attempt, base, clock, dir, dmy, gain, html, icon, link, money, num, parse, pct, plainNum, price, qty, save, seg, short, signed, slot, spct, toast, tone, unit, units, weekday } from './lib.js'
import { lineChart, priceChart } from './charts.js'
import { alertForm, importForm, planForm, setStop, suggest, txForm } from './forms.js'
import { Council, Machine, newsList, peers } from './ai.js'
import { touch } from './fan.js'
import { trend } from './trend.js'
import { bot } from './bots.js'
import { learn } from './learn.js'
import { board } from './board.js'
import { Press } from './press.js'
import { history } from './history.js'
import { news } from './news.js'
import { lab } from './lab.js'
import { settings } from './settings.js'
import { Calendar } from './cal.js'
import { habit, panel } from './streak.js'
import { recap } from './recap.js'
import { play } from './play.js'
import { wall } from './wall.js'
import { home } from './home.js'
import { candle, line, rail } from './glyph.js'
import * as tabs from './tabs.js'
import { stays } from './place.js'

const px = q => q ? html`<span class="${tone(q)}">${price(q.price)}</span>` : '–'
const change = q => q?.ref ? html`<span class="${tone(q)}">${spct(q.price / q.ref - 1, 2)}</span>` : '–'
const KEY = { buy: 'up', sell: 'down', wait: '', none: '', keep: '' }
const bar = (v, max = 100) => { const w = Math.min(1, Math.abs(v) / max) * 50; return html`<span class="div ${dir(v)}"><i style="${v >= 0 ? 'left:50%' : `right:50%`};width:${w}%"></i></span>` }
const score = r => r.score == null ? html`<small>${r.error || '–'}</small>` : html`<span class="score">${bar(r.score)}<span>${signed(r.score)}</span></span>`

/** Hành động chung cho các nút trong bảng và danh sách việc. */
export function act(d) {
  const p = S.st.positions.find(x => x.symbol === d.symbol)
  if (d.do === 'sell') txForm({ kind: 'sell', symbol: d.symbol, qty: p ? p.qty - p.pending : null, price: p?.price })
  if (d.do === 'buy') txForm({ kind: 'buy', symbol: d.symbol })
  if (d.do === 'stop') setStop(d.symbol, +d.price)
  if (d.do === 'plan') planForm(p)
  if (d.do === 'deposit') txForm({ kind: 'deposit' })
  if (d.do === 'alert') alertForm(d.symbol, +d.price)
  if (d.do === 'view') location.hash = `phan-tich/${d.symbol}`
}

export const cancel = id => attempt(async () => { await api('paper/cancel', { body: { id: +id }, q: { book: 'paper' } }); toast('Đã hủy lệnh.'); document.dispatchEvent(new Event('saved')) })

// ======================================================= phân tích
/** Khối lượng nên mua để chỉ mất đúng mức rủi ro đã chọn khi dừng lỗ chạm, đã tính phí và thuế. */
export function size({ entry, stop, risk }, { equity, cash, held = 0, conf, m = S.m }) {
  const u = unit(m), fb = 1 + conf.fee_buy / 100, fs = 1 - (conf.fee_sell + conf.tax_sell) / 100
  const lose = (entry * fb - stop * fs) * u, pay = entry * fb * u
  if (!(entry > 0) || !(stop > 0) || stop >= entry || !(equity > 0)) return null
  const caps = { risk: equity * risk / 100 / lose, weight: Math.max(0, equity * conf.max_weight / 100 - held) / pay, cash: Math.max(0, cash) / pay }
  const why = Object.keys(caps).reduce((a, b) => caps[b] < caps[a] ? b : a)
  const raw = caps[why] * (1 + 1e-9), d = entry >= 1e4 ? 5 : entry >= 100 ? 4 : entry >= 1 ? 2 : 0
  const n = m === 'vn' ? raw >= 100 ? Math.floor(raw / 100) * 100 : Math.floor(raw) : Math.floor(raw * 10 ** d) / 10 ** d
  return { qty: n, why, lose: n * lose, pay: n * pay, one: lose, caps }
}

/** Đọc quạt dự báo thành lời, kèm kết quả thử lại trên chính mã này. */
function cone(d) {
  const q = d.fan.q[d.fan.h.indexOf(20)], k = d.fan.check
  return html`Vùng mờ bên phải nến cuối là giá 20 phiên tới: 8 trên 10 lần nằm trong <b class="nowrap">${price(q[1])} đến ${price(q[5])}</b> (${spct(q[1] / d.price - 1)} đến ${spct(q[5] / d.price - 1)}). ${k ? `Thử lại trên chính mã này ${num(k.n)} phiên qua, khoảng như vậy chứa đúng ${pct(k.in, 0)} số lần.` : ''} Quạt cho biết giá có thể đi xa tới đâu, không nói lên hay xuống.`
}

const study = {
  own: new Map(), d: null, plan: null, chart: null, mini: null, rule: false, turn: 0, at: 0,
  async show(el, arg) {
    if (arg) { S.sym[S.m] = arg; save('sym', S.sym) }
    this.d = null
    el.innerHTML = html`<h1 class="hide">Phân tích mã</h1><div class="lab2">
      <div class="panel stock-chart">
      <section class="cell row quote"><label class="find"><span class="hide">Mã</span>${icon('find')}<input name="sym" value="${base(S.sym[S.m])}" spellcheck="false" aria-label="Mã cần phân tích"></label>
      <div class="who" data-who></div><div class="bar" data-deal></div></section>
      <section class="price-history"><div class="chart-header"><div data-frames></div><div class="ohlc" data-ohlc></div></div><div class="chart tall" data-chart></div>
      <div class="cell bar" data-tools></div></section></div>
      <aside><div class="panel cell plan" data-plan></div></aside>
      <div class="panel stock-detail">
      <section class="row" data-press></section>
      ${S.m === 'vn' ? html`<section class="row" data-joint></section><div class="split why"><section class="cell" data-ml></section><section class="cell" data-why></section></div><section class="row" data-peers></section>` : ''}
      <section class="cell row" data-council></section>
      ${S.m === 'vn' ? html`<div class="split why"><section class="cell" data-test></section><section class="cell" data-news></section></div>` : html`<div class="split why"><section class="cell" data-why></section><section class="cell" data-test></section></div><section class="cell" data-news></section>`}</div>
      </div>`
    const input = $('[name=sym]', el)
    suggest(input)
    input.onfocus = () => input.select()
    input.onchange = () => { const v = input.value.trim(); if (v) location.hash = `phan-tich/${encodeURIComponent(v.toUpperCase())}` }
    input.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); input.onchange(); input.blur() } }
    await this.load()
  },
  hide() { this.chart?.destroy(); this.mini?.destroy(); this.press?.stop(); this.chart = this.mini = this.press = null },
  saved() { return this.load(true) },
  tick(d) {
    if (d.q?.[this.d?.symbol] || d.ix) this.paint()
    if (d.book !== undefined || d.tape) this.press?.flow()
  },
  /** Nến cuối đã đóng mà phiên hoặc giờ mới đã bắt đầu thì phải lấy lại nến. */
  stale(q) {
    const d = this.d, last = d.bars.d.at(-1), t = d.bars.t.at(-1) * 1000
    if (Date.now() - this.at < 20_000) return false
    if (S.m === 'vn') return d.tf === '1d' && S.st.session === 'open' && q?.traded && last < S.st.now.slice(0, 10)
    return Date.now() >= t + { '1h': 36e5, '4h': 144e5, '1d': 864e5, '1w': 6048e5 }[d.tf]
  },
  async load(keep = false) {
    const main = $('#main'), turn = ++this.turn
    main.classList.add('loading')
    this.at = Date.now()
    try {
      const d = await api('analyze', { q: { symbol: S.sym[S.m], tf: S.tf[S.m] } })
      if (S.view !== 'phan-tich' || turn !== this.turn) return
      const same = keep && this.d?.symbol === d.symbol
      this.d = d
      S.sym[S.m] = d.symbol
      save('sym', S.sym)
      if (!keep || !this.council?.el.isConnected) this.extras()
      const mine = this.own.get(`${S.m}.${d.symbol}`)      // kế hoạch bạn đã tự chỉnh cho mã này, còn hợp với giá lúc này thì giữ
      if (!same) this.plan = d.plan && (mine && Math.abs(mine.entry / d.price - 1) < .1 ? mine : { ...d.plan, risk: S.st.conf.risk, own: false })
      this.all()
    } catch (e) {
      if (S.view !== 'phan-tich' || turn !== this.turn) return
      this.hide()
      this.d = null
      this.council = null
      for (const k of ['who', 'deal', 'frames', 'ohlc', 'chart', 'tools', 'plan', 'why', 'test', 'ml', 'joint', 'press', 'council', 'news', 'peers']) { const el = $(`[data-${k}]`); if (el) slot(el, k === 'who' ? html`<p role="alert" class="err">${e.message}</p>` : '') }
    } finally { main.classList.remove('loading') }
  },
  /** Các khung tự tải riêng: học máy, hội đồng, tin tức. Không phụ thuộc khung giờ đang xem. */
  extras() {
    const s = this.d.symbol
    if (this.council?.symbol === s && this.council.el.isConnected) return
    const ml = $('[data-ml]'), co = $('[data-council]'), ne = $('[data-news]')
    if (ml) { ml.innerHTML = html`<h2>Bot học máy</h2><p class="sub busy" style="margin-top:6px">Đang xem bảng xếp hạng</p>`; new Machine(ml, s, (row, j) => { slot($('[data-joint]'), j ? html`<div class="cell"><h2>Gộp hạng học máy, quy tắc và thị trường chung</h2><p class="big ${{ good: 'up', bad: 'down' }[j.call] ?? ''}" style="margin-top:4px">${j.title}</p><p style="max-width:85ch;margin-top:2px">${j.text}</p></div>` : '') }).load() }
    this.zone = null
    this.press?.stop()
    this.press = new Press($('[data-press]'), s, z => { this.zone = z; this.chart?.zone(S.zone ? z : null) })
    this.press.load()
    this.council = new Council(co, s)
    this.council.load()
    newsList(ne, s)
    if (S.m === 'vn') peers($('[data-peers]'), s)
  },
  all() {
    const d = this.d
    $('[name=sym]').value = base(d.symbol)
    slot($('[data-frames]'), seg('tf', d.tf, d.frames.map(k => [k, { '1h': '1 giờ', '4h': '4 giờ', '1d': 'Ngày', '1w': 'Tuần' }[k]])))
    for (const b of $$('[data-tf]')) b.onclick = () => { S.tf[S.m] = b.dataset.tf; save('tf', S.tf); this.load() }
    slot($('[data-tools]'), html`${seg('osc', S.osc, [['rsi', 'RSI'], ['macd', 'MACD'], ['flow', 'Dòng tiền']])}
      <label><input type="checkbox" data-marks ${S.marks ? html`checked` : ''}> Mẫu nến</label><label><input type="checkbox" data-zone ${S.zone ? html`checked` : ''}> Vùng giao dịch nhiều</label>
      ${d.fan ? html`<label><input type="checkbox" data-cone ${S.cone ? html`checked` : ''}> Khoảng dự báo</label>` : ''}
      ${d.test?.n ? html`<label><input type="checkbox" data-rule ${this.rule ? html`checked` : ''}> Điểm mua, bán của quy tắc</label>` : ''}
      <span class="sub end">Kéo đường dừng lỗ, mục tiêu để chỉnh kế hoạch</span>
      ${d.fan && S.cone ? html`<p class="sub wide">${cone(d)}</p>` : ''}`)
    for (const b of $$('[data-osc]')) b.onclick = () => { S.osc = b.dataset.osc; save('osc', S.osc); this.all() }
    const rule = $('[data-rule]'), marks = $('[data-marks]'), zone = $('[data-zone]')
    marks.onchange = () => { S.marks = marks.checked; save('marks', S.marks); this.draw() }
    zone.onchange = () => { S.zone = zone.checked; save('zone', S.zone); this.chart?.zone(S.zone ? this.zone : null) }
    if (rule) rule.onchange = () => { this.rule = rule.checked; this.draw() }
    const fan = $('[data-cone]')
    if (fan) fan.onchange = () => { S.cone = fan.checked; save('cone', S.cone); this.all() }
    this.quote(d.quote.price ? d.quote : { price: d.price, ref: d.bars.c.at(-2) })
    this.draw()
    slot($('[data-why]'), why(d))
    slot($('[data-test]'), tested(d))
    this.proof()
    this.panel()
  },
  quote(q) {
    const d = this.d
    const held = S.st.positions.some(p => p.symbol === d.symbol), watched = S.st.watch.includes(d.symbol)
    slot($('[data-deal]'), html`<button class="buy" data-do="buy" data-symbol="${d.symbol}">Mua</button>${held ? html`<button class="sell" data-do="sell" data-symbol="${d.symbol}">Bán</button>` : ''}<button data-do="watch" data-symbol="${d.symbol}" aria-pressed="${watched ? 'true' : 'false'}" data-on="${watched ? '' : 1}">${icon('theo-doi')} ${watched ? 'Bỏ theo dõi' : 'Theo dõi'}</button>`)
    slot($('[data-who]'), html`<div class="last-quote">${candle(q, 46, 15)}<div><div class="bar"><span class="px ${tone(q)}" data-px="${d.symbol}">${price(q.price)}</span><span class="${tone(q)}">${signed(q.price - q.ref, S.m === 'vn' ? 2 : q.price < 1 ? 5 : 2)} (${spct(q.price / q.ref - 1, 2)})</span></div>
      <p class="sub">${[d.name, d.board === 'UPCOM' ? 'UPCoM' : d.board].filter(Boolean).join(', ')}</p></div></div>
      <div class="quote-stats">${q.ceil ? html`<span class="legend"><span>Trần <b class="ceil">${price(q.ceil)}</b></span><span>Sàn <b class="floor">${price(q.floor)}</b></span><span>Tham chiếu <b class="ref">${price(q.ref)}</b></span></span>` : ''}${q.traded ? html`<span class="legend"><span>Mở <b>${price(q.o)}</b></span><span>Cao <b>${price(q.h)}</b></span><span>Thấp <b>${price(q.l)}</b></span><span>Khối lượng <b>${short(q.vol)}</b></span></span>` : ''}</div>`)
  },
  draw() {
    this.chart?.destroy()
    const el = $('[data-chart]')
    slot(el, '')
    el.innerHTML = ''
    this.chart = priceChart(el, $('[data-ohlc]'), this.d, { plan: this.plan, rule: this.rule, marks: S.marks, zone: S.zone ? this.zone : null, range: S.cone ? this.d.fan : null, onDrag: (k, v) => {
      const t = this.d.tick, x = +(Math.round(v / t) * t).toFixed(8)
      if (k === 'stop' ? x < this.plan.entry : x > this.plan.entry) this.set({ [k]: x }, true)
    } })
  },
  set(part, fields = false) {
    this.plan = { ...this.plan, ...part, own: true }
    this.own.set(`${S.m}.${this.d.symbol}`, this.plan)
    this.chart?.setPlan(this.plan)
    if (fields) for (const k in part) { const f = $(`[data-plan] [name=${k}]`); if (f) f.value = plainNum(part[k]) }
    this.result()
  },
  panel() {
    const d = this.d, p = this.plan, el = $('[data-plan]'), h = S.st.positions.find(x => x.symbol === d.symbol), sig = d.signal
    const caution = !sig ? '' : { sell: 'Tín hiệu đang nghiêng bán nên quy tắc không mua lúc này. Phần dưới chỉ giúp tính khối lượng nếu bạn vẫn muốn vào lệnh.',
      none: 'Chưa đủ điểm để quy tắc mua. Phần dưới chỉ giúp tính khối lượng nếu bạn vẫn muốn vào lệnh.', wait: `Giá đang cao hơn MA20 tới ${num(sig.far, 1)} lần mức dao động một nến, dễ thành mua đuổi. Quy tắc chờ giá về gần MA20.` }[sig.key]
    slot(el, html`${h ? html`<div class="held"><div class="bar"><h2>${icon('danh-muc')} Đang giữ ${qty(h.qty)} ${units()}</h2></div>
        <p style="margin:4px 0 10px">Giá vốn ${price(h.avg)}, <b class="${dir(h.pnl)}">${gain(h.pnl)} (${spct(h.ret)})</b>. ${h.stop ? `Dừng lỗ ${price(h.stop)}` : 'Chưa đặt dừng lỗ'}${h.target ? `, mục tiêu ${price(h.target)}` : ''}.</p>
        <div class="bar"><button class="slim" data-do="sell" data-symbol="${d.symbol}">Ghi lệnh bán</button><button class="slim" data-do="plan" data-symbol="${d.symbol}">Sửa dừng lỗ</button></div></div>` : ''}
      <h2>${icon('luyen-tap')} ${h ? 'Kế hoạch mua thêm' : 'Kế hoạch mua'}</h2>
      ${p ? html`${caution ? html`<p class="note">${caution}</p>` : ''}
      <div data-loss></div>
      <div class="pair">${[['entry', 'Giá vào'], ['stop', 'Dừng lỗ'], ['target', 'Mục tiêu'], ['risk', 'Rủi ro (% tài sản)']].map(([k, v]) => html`<label><span>${v}</span><input name="${k}" inputmode="decimal" autocomplete="off" value="${plainNum(p[k])}"></label>`)}</div>
      <dl data-result></dl><p class="sub" data-why-size></p>
      <div class="bar"><button class="primary" data-record>Ghi lệnh mua này</button><button data-alert>Đặt cảnh báo</button></div>
      <p class="sub">Tính theo quy tắc từ giá và khối lượng. Phần mềm chỉ hỗ trợ, quyết định là của bạn.</p>` : html`<p class="sub">Mã này chưa đủ dữ liệu để tính mức dao động và dừng lỗ.</p><div><button data-alert>Đặt cảnh báo</button></div>`}`)
    for (const f of $$('input', el)) f.oninput = () => { const v = f.name === 'risk' ? parse(f.value) : asPrice(f.value, d.price); this.set({ [f.name]: v || 0 }) }
    const rec = $('[data-record]', el), al = $('[data-alert]', el)
    if (rec) rec.onclick = () => { const r = this.sized(); txForm({ kind: 'buy', symbol: d.symbol, qty: r?.qty || null, price: this.plan.entry, stop: this.plan.stop, target: this.plan.target }) }
    al.onclick = () => alertForm(d.symbol, d.price)
    this.result()
  },
  sized() {
    const s = S.st.summary, h = S.st.positions.find(x => x.symbol === this.d.symbol)
    return size(this.plan, { equity: s.equity, cash: s.cash, held: h?.value ?? 0, conf: S.st.conf })
  },
  result() {
    const box = $('[data-loss]'), p = this.plan, d = this.d
    if (!box || !p) return
    const s = S.st.summary, r = this.sized(), rr = p.stop < p.entry && p.target > p.entry ? (p.target - p.entry) / (p.entry - p.stop) : null
    const text = $('[data-why-size]'), hit = d.fan && p.target > p.entry && p.stop < p.entry ? [touch(d.fan, d.price, p.stop), touch(d.fan, d.price, p.target)] : null
    const odds = html`${rr ? html`<dt>Lãi so với rủi ro</dt><dd>${num(rr, 1)} lần</dd>` : ''}${hit ? html`<dt>Chạm dừng lỗ trong 20 phiên</dt><dd>${pct(hit[0], 0)}</dd><dt>Chạm mục tiêu trong 20 phiên</dt><dd>${pct(hit[1], 0)}</dd>` : ''}`
    if (!(s.equity > 0)) {
      slot(box, html`<p class="note">Ghi số vốn của bạn trước thì mới tính được khối lượng.</p><p style="margin-top:8px"><button class="slim" data-do="deposit">Ghi vốn ban đầu</button></p>`)
      slot($('[data-result]'), odds); slot(text, ''); return
    }
    if (!r) { slot(box, html`<p class="err">Dừng lỗ phải thấp hơn giá vào.</p>`); slot($('[data-result]'), ''); slot(text, ''); return }
    slot(box, r.qty ? html`<p class="lab">Nếu sai, bạn mất</p><p class="hero fig down">${money(r.lose)}</p><p class="sub">${pct(r.lose / s.equity, 2)} tài sản, đã gồm phí và thuế</p>`
      : html`<p class="lab">Theo giới hạn bạn đặt, mua được</p><p class="hero fig">0 ${units()}</p>`)
    const c = S.st.conf, win = r.qty * (p.target * (1 - (c.fee_sell + c.tax_sell) / 100) * unit()) - r.pay
    slot($('[data-result]'), html`${r.qty ? html`<dt>Mua tối đa</dt><dd><b>${qty(r.qty)} ${units()}</b></dd><dt>Tiền cần có</dt><dd>${money(r.pay)}</dd><dt>Tỷ trọng</dt><dd>${pct(r.pay / s.equity)}</dd>` : ''}
      ${rr && r.qty ? html`<dt>Lãi nếu tới mục tiêu</dt><dd class="${dir(win)}">${gain(win)}</dd>` : ''}${odds}
      ${d.settle ? html`<dt>Bán được từ</dt><dd>chiều ${weekday(d.settle)} ${+d.settle.slice(8)}/${+d.settle.slice(5, 7)}</dd>` : ''}`)
    const notes = []
    if (!r.qty) notes.push(r.why === 'cash' ? 'Không còn đủ tiền mặt để mua.' : r.why === 'weight' ? `Đã chạm tỷ trọng tối đa ${num(c.max_weight)}% cho một mã.` : `Mỗi ${S.m === 'vn' ? 'cổ phiếu' : 'đơn vị'} có thể mất ${money(r.one)}, vượt mức rủi ro đã chọn.`)
    else if (r.why === 'weight') notes.push(`Khối lượng bị chặn bởi tỷ trọng tối đa ${num(c.max_weight)}% cho một mã, chưa dùng hết mức rủi ro.`)
    else if (r.why === 'cash') notes.push('Khối lượng bị chặn bởi tiền mặt còn lại.')
    if (S.m === 'vn' && r.qty && r.qty < 100) notes.push('Dưới 100 cổ phiếu là lô lẻ, đặt ở bảng lô lẻ.')
    if (d.avg_vol && r.qty > d.avg_vol * .05) notes.push(`Lớn hơn 5% khối lượng trung bình một nến (${short(d.avg_vol)}), khó khớp hết một lần.`)
    if (d.limit && d.tf === '1d') { const x = 1 - (1 - d.limit) ** 2; if (p.stop > p.entry * (1 - x)) notes.push(`Hàng chưa về thì chưa bán được: hai phiên sàn liên tiếp là lỗ ${pct(x)}, sâu hơn mức dừng lỗ.`) }
    if (hit && hit[0] > .55) notes.push('Dừng lỗ này nằm gọn trong mức giá hay dao động, dễ bị chạm dù nhận định của bạn đúng.')
    if (rr && rr < 1.5) notes.push(`Với tỷ lệ lãi so với rủi ro này, phải thắng trên ${pct(1 / (1 + rr), 0)} số lệnh mới có lời.`)
    slot(text, html`${notes.map(x => html`${x} `)}`)
  },
  proof() {
    const el = $('[data-proof]'), t = this.d.test
    this.mini?.destroy()
    this.mini = null
    if (!el || !t) return
    // khung giờ có nhiều nến một ngày, giữ nến đầu mỗi ngày là đủ cho biểu đồ này
    const day = t.dates.map(x => x.slice(0, 10)), keep = (_, i) => i === 0 || day[i] !== day[i - 1]
    this.mini = lineChart(el, $('[data-proof-legend]'), day.filter(keep),
      [{ name: 'Mua rồi giữ', color: 'rest', data: t.hold_curve.filter(keep) }, { name: 'Theo quy tắc', color: 'mine', data: t.curve.filter(keep) }],
      { format: v => '×' + num(v, 2), axis: v => '×' + num(v, v < 9.95 ? 1 : 0), log: true })
  },
  paint() {
    if (!this.d) return
    const q = S.st.quotes[this.d.symbol]
    if ((Date.now() - this.at > 6e5 || this.stale(q)) && document.activeElement?.closest?.('[data-plan]') == null) return void this.load(true)
    if (q) {
      const moved = q.price !== this.d.price
      this.quote(q)
      if (S.st.session !== 'closed') this.chart?.live(q)
      this.d.price = q.price
      if (moved && this.plan && !this.plan.own && document.activeElement?.closest?.('[data-plan]') == null) {
        const gap = this.plan.entry - this.plan.stop, t = this.d.tick, snap = x => +(Math.round(x / t) * t).toFixed(8)
        this.plan = { ...this.plan, entry: snap(q.price), stop: snap(q.price - gap), target: snap(q.price + 2 * gap) }
        this.chart?.setPlan(this.plan)
        for (const k of ['entry', 'stop', 'target']) { const f = $(`[data-plan] [name=${k}]`); if (f) f.value = plainNum(this.plan[k]) }
      }
    }
    if (document.activeElement?.closest?.('[data-plan]') == null) this.panel()
  },
}

function why(d) {
  const s = d.signal
  if (!s) return html`<h2>Quy tắc kỹ thuật</h2><p class="sub" style="margin-top:6px">Mới có ${num(d.bars_total)} nến, cần ít nhất 211 để tính MA200 và chấm điểm.</p>`
  const when = d.as_of.length > 10 ? `${d.as_of.slice(11)} giờ UTC ngày ${dmy(d.as_of)}` : d.tf === '1w' ? `tuần bắt đầu ${dmy(d.as_of)}` : dmy(d.as_of)
  return html`<h2>Quy tắc kỹ thuật</h2><p class="big ${KEY[s.key]}" style="margin-top:6px">${s.label}</p><p>${signed(s.score)} điểm, trên thang −100 đến 100</p>
    <p class="sub">Tính trên nến đã đóng gần nhất, ${when}.${d.forming ? ' Nến đang chạy chưa tính vào.' : ''} Từ 50 điểm là nghiêng mua, từ −20 trở xuống là nghiêng bán.</p>
    <ul class="parts">${s.parts.map(p => html`<li><b>${p.name}</b>${bar(p.value, p.max)}<span class="fig">${signed(p.value)}</span><p>${p.text}</p></li>`)}</ul>`
}

function tested(d) {
  const t = d.test, name = base(d.symbol)
  if (!t) return html`<h2>Quy tắc này từng chạy ra sao trên ${name}</h2><p class="sub" style="margin-top:6px">Chưa đủ lịch sử giá để thử lại.</p>`
  const r = t.rule, h = t.hold, more = r.cagr > h.cagr, safer = r.dd > h.dd
  const say = t.n < 10 ? `Mới có ${t.n} lệnh, quá ít để kết luận.` : more && safer ? 'Lãi hơn và sụt giảm nhẹ hơn mua rồi giữ.' : more ? 'Lãi hơn mua rồi giữ, nhưng sụt giảm sâu hơn.' : safer ? 'Lãi ít hơn mua rồi giữ, bù lại sụt giảm nhẹ hơn.' : 'Kém mua rồi giữ ở cả lãi lẫn sụt giảm. Đừng dựa vào tín hiệu này cho mã này.'
  const line = (n, a, b, f) => html`<tr><td>${n}</td><td>${f(a)}</td><td>${f(b)}</td></tr>`
  return html`<h2>Quy tắc này từng chạy ra sao trên ${name}</h2><p style="margin-top:4px"><b>${say}</b></p>
    <table class="cmp"><thead><tr><th><span class="hide">Chỉ số</span></th><th>Theo quy tắc</th><th>Mua rồi giữ</th></tr></thead><tbody>
    ${line('Lãi mỗi năm', r.cagr, h.cagr, x => spct(x))}${line('Tổng lãi', r.total, h.total, x => spct(x, 0))}${line('Sụt giảm sâu nhất', r.dd, h.dd, x => pct(x, 0))}</tbody></table>
    <div class="legend" data-proof-legend style="min-height:20px"></div><div class="chart short" data-proof></div>
    <p class="sub" style="margin-top:8px">${num(t.n)} lệnh trong ${num(t.years, 1)} năm, thắng ${pct(t.win, 0)}. Lệnh lãi trung bình ${spct(t.avg_win)}, lệnh lỗ ${spct(t.avg_loss)}. Có hàng ${pct(t.exposure, 0)} thời gian. Biểu đồ cho biết 1 đồng ban đầu thành bao nhiêu, thang log. Đã trừ phí, thuế, trượt giá 0,1%${d.limit && d.tf === '1d' ? ' và thời gian chờ hàng về' : ''}. Kết quả quá khứ không bảo đảm cho tương lai.</p>
    ${t.trades.length ? html`<details style="margin-top:8px"><summary>Xem ${t.n > t.trades.length ? `${t.trades.length} lệnh gần nhất` : 'từng lệnh'}</summary><div class="scroll" style="max-height:280px;overflow:auto"><table><thead><tr><th>Mua</th><th>Giá mua</th><th>Bán</th><th>Giá bán</th><th>Lãi/lỗ</th><th class="l">Vì sao bán</th></tr></thead>
    <tbody>${t.trades.toReversed().map(x => html`<tr><td>${dmy(x.in)}</td><td>${price(x.buy)}</td><td>${dmy(x.out)}</td><td>${price(x.sell)}</td><td class="${dir(x.ret)}">${spct(x.ret)}</td><td class="l">${x.why === 'stop' ? 'Chạm dừng lỗ' : 'Tín hiệu xấu'}</td></tr>`)}</tbody></table></div></details>` : ''}`
}

// ======================================================= theo dõi
const watch = {
  rows: null, sort: ['score', -1], at: 0,
  async show(el) {
    el.innerHTML = html`<h1 class="hide">Theo dõi</h1><div class="workspace"><div class="split watch"><section class="panel"><div class="cell bar"><h2 class="section-title">${icon('theo-doi')}Danh sách theo dõi</h2>
      <span class="end bar"><form class="adder"><input name="s" placeholder="Thêm mã" aria-label="Thêm mã theo dõi"><button class="primary">Thêm</button></form><button type="button" data-edit-list>${icon('edit')}Sửa danh sách</button><button type="button" data-see-alerts>Cảnh báo giá</button></span></div><div class="scroll" data-list tabindex="0" role="region" aria-label="Giá và chỉ báo của các mã đang theo dõi"><p class="cell sub">Đang lấy giá và chấm điểm…</p></div></section>
      <section class="panel cell"><h2 tabindex="-1" class="section-title" data-alert-title>${icon('warn')}Cảnh báo giá</h2><ul class="list" data-alerts></ul></section></div></div>`
    const f = $('.adder', el)
    suggest(f.s)
    f.onsubmit = e => { e.preventDefault(); attempt(async () => { const r = await api('watch', { body: { symbol: f.s.value, on: true } }); f.s.value = ''; if (!S.st.watch.includes(r.symbol)) S.st.watch = [...S.st.watch, r.symbol]; toast(`Đã thêm ${base(r.symbol)}.`); await this.load() }) }
    if (this.of !== S.m) this.rows = null      // cùng thị trường thì hiện ngay bảng lần trước, số mới tới sau
    this.of = S.m
    this.paint()
    await this.load()
  },
  hide() {},
  tick(d) { if (d.q) this.paint() },
  saved() { return this.load() },
  async load() {
    const m = S.m
    this.at = Date.now()
    const [r, t] = await Promise.all([api('scan'), m === 'vn' ? api('ml').catch(() => null) : null])
    if (S.m !== m || S.view !== 'theo-doi') return
    this.rows = r.rows.map(x => ({ ...x, ml: t?.rows?.[x.symbol] ? -t.rows[x.symbol].rank : null }))
    this.all = t?.n
    this.paint()
  },
  paint() {
    if (this.rows && Date.now() - this.at > 3e5) this.load().catch(() => {})
    slot($('[data-alerts]'), S.st.alerts.length ? S.st.alerts.map(a => html`<li><span>${link(a.symbol)} ${a.op === '>=' ? 'lên tới' : 'xuống tới'} ${price(a.price)}${a.hit ? html`<small style="display:block">Đã chạm ${clock(a.hit)} ${dmy(a.hit)}</small>` : ''}</span>
      <button class="icon slim" data-unalert="${a.id}" aria-label="Xóa cảnh báo ${base(a.symbol)}">${icon('close')}</button></li>`) : html`<li class="sub">Chưa có cảnh báo. Mở một mã ở trang Phân tích rồi bấm Đặt cảnh báo.</li>`)
    if (!this.rows) return
    const [k, way] = this.sort, val = r => k === 'symbol' ? r.symbol : k === 'change' ? (q => q ? q.price / q.ref : null)(S.st.quotes[r.symbol] ?? r.quote) : r[k]
    const rows = this.rows.toSorted((a, b) => { const x = val(a), y = val(b); return x == null ? 1 : y == null ? -1 : (x < y ? -1 : x > y ? 1 : 0) * way })
    const th = (key, label, cls = '') => html`<th class="${cls}" ${k === key ? html`aria-sort="${way > 0 ? 'ascending' : 'descending'}"` : ''}><button data-sort="${key}">${label}</button></th>`
    slot($('[data-list]'), rows.length ? html`<table><thead><tr>${th('symbol', 'Mã')}<th>Giá</th>${th('change', 'Thay đổi')}${th('score', 'Điểm')}<th class="spark-col">60 phiên</th><th class="l">Sàn đến trần</th><th class="l">Nhận định</th>${S.m === 'vn' ? th('ml', 'Hạng học máy') : ''}${th('rsi', 'RSI')}${th('vol', 'KL so với TB20')}${th('from50', 'Cách MA50')}${th('atr', 'Dao động/phiên')}<th><span class="hide">Thao tác</span></th></tr></thead>
    <tbody>${rows.map(r => { const q = S.st.quotes[r.symbol] ?? r.quote; return html`<tr><td>${link(r.symbol)}${r.held ? html` <span class="owned">(đang giữ)</span>` : ''}<small class="name">${r.name}</small></td><td data-px="${r.symbol}">${px(q)}</td><td>${change(q)}</td><td>${score(r)}</td>
      <td class="spark-col">${line(r.spark, 96, 30)}</td><td class="l">${rail(q)}</td><td class="l ${KEY[r.key] ?? ''}">${r.label ?? ''}</td>${S.m === 'vn' ? html`<td>${r.ml == null ? '' : `${num(-r.ml)}/${num(this.all)}`}</td>` : ''}<td>${r.rsi == null ? '' : num(r.rsi)}</td><td>${r.vol == null ? '' : num(r.vol, 1) + ' lần'}</td><td>${r.from50 == null ? '' : spct(r.from50)}</td><td>${r.atr == null ? '' : pct(r.atr)}</td>
      <td><button class="icon slim" data-unwatch="${r.symbol}" aria-label="Bỏ theo dõi ${base(r.symbol)}" title="Bỏ theo dõi">${icon('close')}</button></td></tr>` })}</tbody></table>` : html`<p class="cell sub">Chưa theo dõi mã nào.</p>`)
  },
  click(e) {
    const s = e.target.closest('[data-sort]'), u = e.target.closest('[data-unwatch]'), a = e.target.closest('[data-unalert]')
    if (e.target.closest('[data-see-alerts]')) $('[data-alert-title]').focus()
    if (e.target.closest('[data-edit-list]')) tabs.editList(tabs.mine(), { look: x => S.st.quotes[x] ?? this.rows?.find(r => r.symbol === x)?.quote, after: () => S.view === 'theo-doi' && this.load().catch(() => {}) })
    if (s) { const k = s.dataset.sort; this.sort = [k, this.sort[0] === k ? -this.sort[1] : k === 'symbol' ? 1 : -1]; this.paint() }
    if (u) attempt(async () => { const x = u.dataset.unwatch; const was = S.st.watch; await api('watch', { body: { symbol: x, on: false } }); S.st.watch = was.filter(s => s !== x); await this.load(); toast(`Đã bỏ theo dõi ${base(x)}.`, 'Hoàn tác', () => attempt(async () => { await api('watch/list', { body: { symbols: was } }); S.st.watch = was; await this.load() })) })
    if (a) attempt(async () => { await api('alert/delete', { body: { id: +a.dataset.unalert } }); S.st.alerts = S.st.alerts.filter(x => x.id !== +a.dataset.unalert); this.paint() })
  },
}

// ======================================================= đánh giá
const review = {
  async show(el) {
    el.innerHTML = html`<h1 class="hide">Đánh giá</h1><div class="workspace assessment"><div data-cal></div><div class="stack" data-body></div></div>`
    // cùng một sổ thì lịch vẫn ở tháng, ngày đang xem dở
    const of = `${S.m}.${S.book}`, old = this.cal
    this.cal = new Calendar($('[data-cal]'))
    if (old && this.of === of) Object.assign(this.cal, { d: old.d, at: old.at, year: old.year, month: old.month, pick: old.pick, one: old.one })
    this.of = of
    const m = S.m, [, r, h] = await Promise.all([this.cal.load(), api('review'), habit()])
    if (S.m === m && S.view === 'danh-gia') slot($('[data-body]'), judged(r, h))
  },
  hide() {}, paint() {},
  noted() { return this.cal?.load() },
}
function judged(r, h) {
  const s = r.stats
  if (!s.n) return html`<section class="cell panel">${panel(h)}</section><div class="panel empty"><h2>Chưa có vị thế nào đã đóng</h2><p>Trang này rút ra điểm mạnh, điểm yếu từ các lệnh bạn đã mua rồi bán hết. Bán xong vị thế đầu tiên là bắt đầu có số liệu.</p></div>`
  const sure = s.n >= 30 ? '' : ` Mới có ${s.n} vị thế nên khoảng sai số còn rộng, từ 30 trở lên mới đáng tin.`
  const groups = (title, rows) => html`<table><thead><tr><th>${title}</th><th>Vị thế</th><th>Thắng</th><th>Lãi/lỗ TB</th><th>Tổng</th></tr></thead><tbody>${rows.map(x => html`<tr><td>${link(x.name)}</td><td>${num(x.n)}</td><td>${pct(x.win_rate, 0)}</td><td class="${dir(x.ret)}">${spct(x.ret)}</td><td class="${dir(x.total)}">${gain(x.total)}</td></tr>`)}</tbody></table>`
  return html`<div class="split half"><section class="cell panel">${panel(h)}</section><section class="cell panel">${reasons(r.tags)}</section></div>
    <div class="split review"><section class="cell panel"><p class="lab">Trung bình mỗi vị thế đã đóng</p><p class="hero ${dir(s.expect)}">${gain(s.expect)}</p>
      <p>${num(s.n)} vị thế, tổng <b class="${dir(s.total)}">${gain(s.total)}</b> sau phí và thuế</p>
      <h3 style="margin-top:22px">Tỷ lệ thắng ${pct(s.win_rate, 0)}${s.breakeven != null ? `, cần ${pct(s.breakeven, 0)} để hòa vốn` : ''}</h3>
      <div class="rate" role="img" aria-label="Tỷ lệ thắng ${pct(s.win_rate, 0)}, khoảng tin cậy ${pct(s.ci[0], 0)} đến ${pct(s.ci[1], 0)}"><span class="track"></span><span class="ci" style="left:${s.ci[0] * 100}%;width:${(s.ci[1] - s.ci[0]) * 100}%"></span>
      ${s.breakeven != null ? html`<span class="goal" style="left:${s.breakeven * 100}%"></span>` : ''}<span class="dot" style="left:${s.win_rate * 100}%"></span></div>
      <p class="sub">Tỷ lệ thật của bạn nhiều khả năng nằm trong khoảng ${pct(s.ci[0], 0)} đến ${pct(s.ci[1], 0)}, vạch đứt là mức hòa vốn.${sure}</p>
      <dl class="kpis"><div><dt>Lệnh lãi trung bình</dt><dd class="up">${gain(s.avg_win)}</dd></div><div><dt>Lệnh lỗ trung bình</dt><dd class="down">${gain(-s.avg_loss)}</dd></div>
      <div><dt>Lãi/lỗ theo rủi ro đặt trước</dt><dd>${s.avg_r == null ? '–' : signed(s.avg_r, 2) + ' lần'}<small>${s.with_r}/${s.n} vị thế có dừng lỗ</small></dd></div>
      <div><dt>Phí và thuế đã trả</dt><dd>${money(s.fees)}</dd></div>
      <div><dt>Sụt giảm sâu nhất</dt><dd>${pct(r.dd)}<small>${r.index_name} ${pct(r.index_dd)}</small></dd></div></dl></section>
    <section class="cell panel"><h2>Nhận xét từ lệnh của bạn</h2>${r.habits.length ? r.habits.map(h => html`<div class="habit"><span class="${{ good: 'up', bad: 'down', warn: 'ref' }[h.level]}">${icon(h.level)}</span><div><h3>${h.title}</h3><p>${h.text}</p></div></div>`) : html`<p class="sub" style="margin-top:6px">Cần ít nhất 5 vị thế đã đóng để bắt đầu nhận xét.</p>`}</section></div>
    <div class="split review"><section class="panel"><div class="cell" style="padding-bottom:4px"><h2>Theo mã</h2></div><div class="scroll">${groups('Mã', r.symbols)}</div></section>
    <section class="panel"><div class="cell" style="padding-bottom:4px"><h2>Theo tháng</h2></div><div class="scroll"><table><thead><tr><th>Tháng</th><th>Danh mục</th><th>${r.index_name}</th><th>Đã chốt</th></tr></thead>
    <tbody>${r.months.map(x => html`<tr><td>${x.month.split('-').reverse().join('/')}</td><td class="${dir(x.mine)}">${spct(x.mine)}</td><td class="${dir(x.index)}">${spct(x.index)}</td><td class="${dir(x.realized)}">${x.realized ? gain(x.realized) : ''}</td></tr>`)}</tbody></table></div></section></div>
    <section class="panel"><div class="cell" style="padding-bottom:4px"><h2>Các vị thế đã đóng</h2></div><div class="scroll"><table><thead><tr><th>Mã</th><th>Mua</th><th>Bán hết</th><th>Số ngày</th><th>Khối lượng</th><th>Giá vốn</th><th>Giá bán sau phí</th><th>Lãi/lỗ</th><th>So với rủi ro</th><th class="l">Lý do</th></tr></thead>
    <tbody>${r.closed.map(x => html`<tr><td>${link(x.symbol)}</td><td>${dmy(x.opened)}</td><td>${dmy(x.closed)}</td><td>${num(x.days)}</td><td>${qty(x.qty)}</td><td>${price(x.buy)}</td><td>${price(x.sell)}</td><td class="${dir(x.pnl)}">${gain(x.pnl)}<small class="${dir(x.pnl)}">${spct(x.ret)}</small></td><td>${x.r == null ? '' : signed(x.r, 1) + ' lần'}</td><td class="l">${x.tag}</td></tr>`)}</tbody></table></div></section>`
}

/** Lý do vào lệnh nào thật sự kiếm tiền: mỗi lý do một thanh, xanh là lãi, đỏ là lỗ. */
function reasons(tags) {
  const top = Math.max(1, ...tags.map(t => Math.abs(t.total)))
  return html`<h2>Lý do nào kiếm được tiền</h2><ul class="pulls wide">${tags.map(t => { const v = t.total; return html`<li><span class="who">${t.name || 'Không ghi'}<small>${num(t.n)} vị thế, thắng ${pct(t.win_rate, 0)}, trung bình ${spct(t.ret)}</small></span><span class="${dir(v)}"><i style="width:${(Math.abs(v) / top * 50).toFixed(1)}%"></i></span><b class="${dir(v)}">${gain(v)}</b></li>` })}</ul>`
}
stays(home, 'danh-muc', ['range'])
stays(history, 'nhat-ky', ['tab'])
stays(news, 'tin-tuc', ['scope'])
stays(watch, 'theo-doi', ['sort'])
stays(bot, 'bot', ['wide', 'star'])
stays(play, 'choi', ['mins'])
export const VIEWS = { 'danh-muc': home, 'bang-gia': board, 'phan-tich': study, 'xu-huong': trend, 'tin-tuc': news, 'theo-doi': watch, bot, 'nhat-ky': history, 'danh-gia': review, 'thu-chien-luoc': lab, hoc: learn, 'cai-dat': settings, 'nhin-lai': recap, choi: play, 'bang-dien': wall }
export { importForm, txForm }
