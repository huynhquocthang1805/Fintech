// Trang Danh mục: tiền đang có, phiên đang chạy, bản đồ những gì bạn giữ, việc cần làm.
import { $, $$, S, api, base, clock, dayName, dir, dm, gain, html, icon, link, money, num, pct, price, qty, roll, seg, signed, slot, spct, tone, weekday } from './lib.js'
import { lineChart } from './charts.js'
import { paperForm } from './forms.js'
import { danger } from './risk.js'
import { candle, depth, line, rail, squarify } from './glyph.js'
import { Session } from './session.js'
import { habit, tiny } from './streak.js'
import { cancel } from './views.js'
import { Field } from './field.js'

const KEY = { buy: 'up', sell: 'down', wait: '', none: '', keep: '' }
const change = q => q?.ref ? html`<span class="${tone(q)}">${spct(q.price / q.ref - 1, 2)}</span>` : '–'

const map = new Field({ spot: () => $('[data-map]'), on: () => S.view === 'danh-muc' && !S.st?.positions.length, least: innerWidth < 700 ? 800 : 1100 })
export const home = {
  range: 'all', eq: null, chart: null, risk: null, sparks: {}, rolled: 0,
  async show(el) {
    el.innerHTML = html`<h1 class="hide">Danh mục</h1><div data-body></div>`
    this.eq = this.risk = this.kept = null
    this.paint()
    await this.saved()
  },
  hide() { map.stop(); this.drop() },
  drop() { this.chart?.destroy(); this.chart = null },
  tick(d) { if (d.q || d.ix) { this.paint(true); this.move(); if ($('[data-map]')) map.tick(d) } },
  noted() { return this.saved() },
  async saved() { await Promise.all([this.curve(), this.measure(), Session.load(), this.lines(), habit().then(h => { this.kept = h; this.paint() })]) },
  resize() { this.paint(); if ($('[data-map]')) map.draw() },
  /** Chưa giữ mã nào thì chỗ của danh mục là bản đồ cả thị trường đang chạy. */
  whole() {
    const el = $('[data-own]')
    if ($('[data-map]', el)) return
    el.innerHTML = html`<div class="field"><div class="bar"><h2>${S.m === 'vn' ? 'Cả thị trường lúc này' : 'Các coin lúc này'}</h2><span class="sub">Ô to là chỗ tiền chảy vào nhiều. Bấm một ô để xem mã đó, bấm tên ngành để xem cả ngành</span><a class="end sub" href="#bang-dien">Xem toàn màn hình</a></div><div data-map><p class="sub busy">Đang lấy giá mọi mã</p></div></div>`
    map.open()
  },
  paint(live) {
    const st = S.st, body = $('[data-body]')
    if (!body) return
    if (!st.count) {
      this.drop()
      if (!$('.fresh', body)) body.innerHTML = html`<div class="home fresh"><section class="panel cell wealth" data-first></section><section class="panel cell today" data-day></section><section class="panel own" data-own></section></div>`
      slot($('[data-first]'), first())
      live ? Session.tick() : Session.paint()
      return this.whole()
    }
    if (!$('.home', body) || $('.fresh', body)) {
      map.stop()
      body.innerHTML = ''
      slot(body, html`<div class="home">
        <section class="panel cell wealth" data-sum></section><section class="panel cell today" data-day></section>
        <section class="panel own" data-own></section><section class="panel cell jobs" data-jobs></section>
        <section class="panel held"><div data-queue></div><div class="scroll" data-held></div></section>
        <section class="panel cell perf"><div class="bar"><h2>Hiệu suất so với ${S.m === 'vn' ? 'VN-Index' : 'Bitcoin'}</h2><div class="end" data-range></div></div>
          <div class="legend" data-legend style="margin:6px 0 4px;min-height:20px"></div><div class="chart" data-chart></div></section>
        <section class="panel cell past" data-log></section></div><section class="panel portfolio-risk" data-risk></section>`)
      this.ranges()
    }
    // giá dồn dập thì tổng tài sản lăn mỗi giây một lần là vừa mắt
    if (!live || Date.now() - this.rolled > 950) { this.rolled = Date.now(); slot($('[data-sum]'), summary(st, this.kept)) }
    live ? Session.tick() : Session.paint()
    if (st.positions.length) { if ($('[data-map]')) { map.stop(); $('[data-own]').innerHTML = '' } slot($('[data-own]'), own(st, this.sparks)) } else this.whole()
    slot($('[data-jobs]'), html`<h2 class="section-title">${icon('list')} Cần xử lý</h2><ul class="todo">${tasks(st)}</ul>`)
    slot($('[data-log]'), recent(st.log ?? []))
    slot($('[data-held]'), positions(st.positions, this.sparks))
    slot($('[data-queue]'), waiting(st.queue))
    danger($('[data-risk]'), this.risk)
  },
  ranges() {
    slot($('[data-range]'), seg('span', this.range, [['90', '3 tháng'], ['365', '1 năm'], ['all', 'Tất cả']]))
    for (const b of $$('[data-span]')) b.onclick = () => { this.range = b.dataset.span; this.ranges(); this.draw() }
  },
  click(e) {
    const c = e.target.closest('[data-cancel]')
    if (e.target.closest('[data-paper]')) paperForm()
    if (c) cancel(c.dataset.cancel)
  },
  async lines() {
    const m = S.m, r = await api('scan').catch(() => null)
    if (r && S.m === m) { for (const x of r.rows) if (x.spark) this.sparks[x.symbol] = x.spark; this.paint() }
  },
  async curve() {
    if (!S.st.count) return
    const e = await api('equity').catch(() => null)
    if (S.view !== 'danh-muc') return
    this.eq = e && { ...e, at: S.st.summary.equity, px: S.st.index?.price, twr0: e.twr.at(-1), ix0: e.index.at(-1) }
    this.draw()
  },
  async measure() {
    if (!S.st.positions.length) { this.risk = null; return danger($('[data-risk]'), null) }
    const m = S.m, r = await api('risk').catch(() => null)
    if (S.m === m && S.view === 'danh-muc') { this.risk = r; danger($('[data-risk]'), r) }
  },
  cut(a, v) { const k = this.from; return v == null || a[k] == null ? null : (1 + v) / (k ? 1 + a[k] : 1) - 1 },
  draw() {
    const el = $('[data-chart]'), e = this.eq
    if (!el || !e) return
    this.drop()
    this.from = 0
    if (this.range !== 'all') {
      const from = new Date(Date.now() - this.range * 864e5).toISOString().slice(0, 10)
      this.from = Math.max(0, e.d.findIndex(d => d >= from))
    }
    if (e.d.length - this.from < 2) { el.textContent = 'Biểu đồ sẽ hiện từ phiên thứ hai.'; return }
    el.textContent = ''
    const part = a => a.slice(this.from).map(v => this.cut(a, v))
    this.chart = lineChart(el, $('[data-legend]'), e.d.slice(this.from), [{ name: e.name, color: 'rest', data: part(e.index) }, { name: 'Danh mục', color: 'mine', data: part(e.twr) }], { format: v => spct(v) })
  },
  /** Trong phiên, điểm cuối của đường hiệu suất chạy theo giá. */
  move() {
    const e = this.eq, st = S.st, n = e?.d.length - 1
    if (!e || !this.chart || !(e.at > 0) || st.session === 'closed' || e.d[n] !== st.now.slice(0, 10)) return
    e.twr[n] = (1 + e.twr0) * st.summary.equity / e.at - 1
    if (e.px && st.index?.price && e.ix0 != null) e.index[n] = (1 + e.ix0) * st.index.price / e.px - 1
    this.chart.last([this.cut(e.index, e.index[n]), this.cut(e.twr, e.twr[n])])
  },
}

const step = (title, text, act, mark) => html`<li>${mark ? icon(mark) : ''}<div><h3>${title}</h3><p>${text}</p></div>${act}</li>`
const first = () => S.book === 'paper' ? html`<div class="begin practice"><div><h2>Mở tài khoản luyện tập</h2><p>Mua bán bằng tiền ảo trên giá thật. Tập ít nhất 20 lệnh rồi hãy dùng tiền thật.</p>
  <div class="bar"><button class="primary" data-paper>${icon('luyen-tap')}Mở tài khoản</button></div></div>
  <ul class="start">${step('Khớp theo giá đang chạy', S.m === 'vn' ? 'Trong phiên khớp ngay, ngoài giờ chờ phiên sau.' : 'Đặt lúc nào khớp lúc đó, cả ngày lẫn đêm.', null, 'bang-gia')}${step('Phí, thuế như thật', S.m === 'vn' ? 'Cổ phiếu mua xong chờ T+2 mới bán được.' : 'Mỗi lệnh trừ phí sàn như giao dịch thật.', null, 'nhat-ky')}${step('Phải đặt dừng lỗ trước', 'Thói quen quan trọng nhất cần tập.', null, 'warn')}</ul></div>`
  : html`<div class="begin"><div><h2>Sổ chưa có giao dịch nào</h2><p>Ghi số vốn trước, rồi ghi từng lệnh hoặc nhập file lịch sử từ ${S.m === 'vn' ? 'công ty chứng khoán' : 'sàn'}. Muốn xem trước các màn hình thì nạp dữ liệu mẫu, xóa lúc nào cũng được.</p>
  <div class="bar"><button class="primary" data-do="deposit">Ghi vốn ban đầu</button><button data-import>Nhập từ file</button><button data-demo>Thử với dữ liệu mẫu</button></div></div>
  <ul class="start">${step('Tập bằng tiền ảo trước', 'Giá thật, phí thật, không mất đồng nào.', html`<button class="slim" data-paper-open>Mở tài khoản luyện tập</button>`)}
    ${S.m === 'vn' ? step('Mã nào bot học máy xếp đầu', 'Không cần AI, kèm kiểm chứng từ 2015.', html`<a class="button slim" href="#bot">Xem bảng xếp hạng</a>`) : ''}
    ${step('Chơi 5 phút với giá đang chạy', 'Bấm mua bán bằng tiền ảo rồi so với bấm bừa.', html`<a class="button slim" href="#choi">Vào chơi</a>`)}
    ${S.ai?.ready ? '' : step('Kết nối AI', 'Để hội đồng bot, trợ lý và bản tin làm việc.', html`<button class="slim" data-link-ai>Kết nối AI</button>`)}</ul></div>`

/** Một câu kể hôm nay ra sao, để không phải tự so các con số. */
function story(st) {
  const s = st.summary, hour = +st.now.slice(11, 13), when = hour < 11 ? 'Sáng' : hour < 13 ? 'Trưa' : hour < 18 ? 'Chiều' : 'Tối', day = weekday(st.now)
  const base = s.equity - s.day, mine = base > 0 ? s.day / base : 0, ix = st.index?.ref ? st.index.price / st.index.ref - 1 : null
  if (!st.positions.length || ix == null) return `${when} ${day}`
  const gap = mine - ix, name = S.m === 'vn' ? 'VN-Index' : 'Bitcoin'
  return html`${when} ${day}, danh mục <b class="${dir(s.day)}">${spct(mine, 2)}</b>${Math.abs(gap) < .0005 ? `, đi ngang với ${name}` : html`, ${gap > 0 ? 'hơn' : 'kém'} ${name} ${num(Math.abs(gap) * 100, 2)} điểm phần trăm`}`
}
function summary(st, kept) {
  const s = st.summary, g = s.equity - s.invested, now = st.session === 'closed' ? 'Phiên gần nhất' : S.m === 'vn' ? 'Hôm nay' : '24 giờ qua'
  const w = s.equity > 0 ? s.stock / s.equity : 0
  return html`<div class="bar"><h2>Tổng tài sản</h2><a class="end recap-link" href="#nhin-lai/${st.now.slice(0, 7)}">${icon('nhin-lai')} Nhìn lại tháng ${+st.now.slice(5, 7)} ${icon('next')}</a></div>
    <p class="hero">${roll(money(s.equity))}</p>
    <div class="chg"><span><span class="sub">${now}</span> <b class="${dir(s.day)}">${gain(s.day)}</b></span><span><span class="sub">Từ lúc nạp vốn</span> <b class="${dir(g)}">${gain(g)}${s.invested > 0 ? ` (${spct(g / s.invested)})` : ''}</b></span></div>
    <div class="mix" role="img" aria-label="Đang đầu tư ${pct(w, 0)}, tiền mặt ${pct(1 - w, 0)}"><i style="flex:${w}"></i><i class="cash" style="flex:${Math.max(0, 1 - w)}"></i></div>
    <dl class="kpis"><div><dt>Đang đầu tư ${pct(w, 0)}</dt><dd>${money(s.stock)}</dd></div>
    <div><dt>Tiền dùng được</dt><dd class="${s.free < -1 ? 'down' : ''}">${money(s.free)}${s.hold > 0 ? html`<small>giữ ${money(s.hold)} cho lệnh chờ</small>` : ''}${s.due?.map(([d, v]) => html`<small>${money(v)} về trưa ${dm(d)}</small>`)}</dd>
      ${S.book === 'paper' ? html`<dd><button class="slim" data-paper-again>Đặt lại tiền ảo</button></dd>` : ''}</div>
    <div><dt>Chưa chốt</dt><dd class="${dir(s.unreal)}">${gain(s.unreal)}</dd></div>
    <div><dt>Đã chốt</dt><dd class="${dir(s.realized)}">${gain(s.realized)}</dd></div>
    <div><dt>Nếu tất cả chạm dừng lỗ</dt><dd>${s.at_risk ? gain(-s.at_risk) : money(0)}</dd></div></dl>
    <div class="summary-foot"><p class="story">${story(st)}</p>${tiny(kept)}</div>`
}

/** Ít mã thì tách biến động phiên khỏi lãi lỗ lũy kế. */
function holdings(rows, sparks) {
  return html`<div class="bar"><h2>Đang nắm giữ</h2><span class="sub end basis">Tỷ trọng trên tổng tài sản</span><span class="sub end return-label">Lãi/lỗ từ lúc mua</span></div>
    <div class="holdings">${rows.map(r => html`<a class="holding" href="#phan-tich/${r.symbol}" data-peek="${r.symbol}">
      <div class="asset"><b>${base(r.symbol)}</b><small>${pct(r.weight, 1)}</small></div>
      <div class="last ${tone(r.quote)}"><b data-px="t-${r.symbol}">${price(r.price)}</b> ${change(r.quote)}</div>
      <div class="spark ${tone(r.quote)}">${line(sparks[r.symbol], 180, 40) || rail(r.quote)}</div>
      <div class="returns"><small>Từ lúc mua</small><b class="${dir(r.pnl)}">${gain(r.pnl)}</b><span class="${dir(r.ret)}">${spct(r.ret)}</span></div>
    </a>`)}</div>`
}

/** Bản đồ những mã đang giữ: ô to theo số tiền, màu theo giá hôm nay, trong ô là cây nến đang chạy. */
function own(st, sparks) {
  const el = $('[data-own]'), W = el.clientWidth, H = innerWidth < 760 ? 344 : 280, rows = st.positions
  if (rows.length <= 4) return holdings(rows, sparks)
  return html`<div class="tiles" style="height:${H}px">${squarify([...rows].sort((a, b) => b.value - a.value), r => r.value, 0, 0, W, H).map(([r, x, y, w, h]) => {
    const q = r.quote, ch = q?.ref ? q.price / q.ref - 1 : 0, big = w > 170 && h > 158, side = !big && w > 250 && h > 96, mid = w > 96 && h > 62
    return html`<a class="tile ${tone(q) || 'none'}" aria-label="${r.symbol}, ${price(r.price)}, ${spct(ch, 2)}" href="#phan-tich/${r.symbol}" style="left:${x.toFixed(1)}px;top:${y.toFixed(1)}px;width:${(w - 2).toFixed(1)}px;height:${(h - 2).toFixed(1)}px;--k:${ch ? depth(ch) : 0}%">
      ${(big || side) && sparks[r.symbol] ? area(sparks[r.symbol], w - 2, (h - 2) * .5) : ''}
      <span class="who"><b>${r.symbol}</b>${mid ? html`<span>${pct(r.weight, 0)} tài sản</span>` : ''}</span>
      ${mid ? html`<span class="val"><b data-px="t-${r.symbol}">${price(r.price)}</b><span>${spct(ch, 2)}</span></span>` : ''}
      ${big || side ? html`<span class="pl ${side ? 'beside' : ''}">${gain(r.pnl)}<span>${spct(r.ret)} từ lúc mua</span></span>${candle(q, h - 28, 30)}` : ''}</a>`
  })}</div>`
}
const area = (c, w, h) => {
  const a = c.slice(-40), lo = Math.min(...a), hi = Math.max(...a), p = a.map((v, i) => `${(i / (a.length - 1) * w).toFixed(1)} ${(hi === lo ? h / 2 : (hi - v) / (hi - lo) * (h - 8) + 4).toFixed(1)}`).join('L')
  return html`<svg class="hill" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true"><path d="M${p}L${w} ${h}L0 ${h}Z"/></svg>`
}

function tasks(st) {
  const list = st.todo
  if (!list.length) return html`<li class="sub">Không có gì cần làm. Mọi vị thế đều nằm trong giới hạn bạn đặt.</li>`
  const by = new Map()
  for (const t of list) by.set(t.symbol ?? t.text, [...(by.get(t.symbol ?? t.text) ?? []), t])
  return html`${[...by.values()].map(g => html`<li class="${g[0].level === 3 ? 'urgent' : ''}">${g[0].symbol ? candle(st.quotes[g[0].symbol], 32, 14) : html`<span></span>`}<div>${g.map((t, i) => html`<p>${i === 0 && t.symbol ? html`${link(t.symbol)} ` : ''}${i ? t.text[0].toUpperCase() + t.text.slice(1) : t.text} </p>`)}</div>
    <div class="bar">${uniq(g.filter(t => t.action)).map(t => html`<button class="slim" data-do="${t.action.do}" data-symbol="${t.symbol}" data-price="${t.action.price}">${t.action.label}</button>`)}</div></li>`)}`
}
const uniq = l => l.filter((t, i) => l.findIndex(x => x.action.label === t.action.label) === i)

function positions(rows, sparks) {
  if (!rows.length) return ''
  return html`<table><thead><tr><th>Đang giữ</th><th class="l">Sàn đến trần hôm nay</th><th>Giá</th><th class="spark-col">60 phiên</th><th>Khối lượng</th><th>Giá vốn</th><th>Lãi/lỗ</th><th>Giá trị</th><th>Dừng lỗ</th><th>Mục tiêu</th><th>Tín hiệu</th><th><span class="hide">Thao tác</span></th></tr></thead>
  <tbody>${rows.map(r => html`<tr><td>${link(r.symbol)}<small class="name">${r.name}</small></td>
    <td class="l">${rail(r.quote)}</td>
    <td data-px="${r.symbol}"><span class="${tone(r.quote)}">${price(r.price)}</span><small>${change(r.quote.price ? r.quote : null)}</small></td>
    <td class="spark-col">${line(sparks[r.symbol], 84, 28)}</td>
    <td>${qty(r.qty)}${r.pending ? html`<small>${qty(r.pending)} chưa về</small>` : ''}</td><td>${price(r.avg)}</td>
    <td><span class="${dir(r.pnl)}">${gain(r.pnl)}<small class="${dir(r.pnl)}">${spct(r.ret)}</small></span></td>
    <td>${money(r.value)}</td>
    <td><button class="edit" data-do="plan" data-symbol="${r.symbol}">${r.stop ? price(r.stop) : 'Đặt'}</button>${r.stop && r.price ? html`<small>${spct(r.stop / r.price - 1)}</small>` : ''}</td>
    <td><button class="edit" data-do="plan" data-symbol="${r.symbol}">${r.target ? price(r.target) : 'Đặt'}</button>${r.target && r.price ? html`<small>${spct(r.target / r.price - 1)}</small>` : ''}</td>
    <td>${r.label ? html`<span class="${KEY[r.key]}">${r.label}</span><small>${signed(r.score)} điểm</small>` : '–'}</td>
    <td><span class="acts"><button class="slim" data-do="buy" data-symbol="${r.symbol}">Mua</button><button class="slim" data-do="sell" data-symbol="${r.symbol}">Bán</button></span></td></tr>`)}</tbody></table>`
}
const waiting = list => list?.length ? html`<div class="cell row"><h2>Lệnh đang chờ khớp</h2><ul class="list" style="max-width:820px">${list.map(o => html`<li><span>${o.kind === 'buy' ? 'Mua' : 'Bán'} ${qty(o.qty)} ${link(o.symbol)}, khớp ${o.noon ? 'khi phiên chiều mở cửa' : `ở giá mở cửa ${dayName(o.day).toLowerCase()}`}<small style="display:block">Đặt lúc ${clock(o.made)}${o.day.slice(0, 10) === o.made.slice(0, 10) ? '' : ` ngày ${dm(o.made)}`}${o.hold ? `. Tạm giữ ${money(o.hold)}` : ''}</small></span><button class="icon slim" data-cancel="${o.id}" aria-label="Hủy lệnh ${o.symbol}" title="Hủy lệnh">${icon('close')}</button></li>`)}</ul></div>` : ''

/** Vài dòng nhật ký mới nhất: vừa làm gì, tiền thay đổi bao nhiêu, còn dùng được bao nhiêu. */
function recent(log) {
  if (!log.length) return ''
  return html`<div class="bar"><h2>Vừa xảy ra</h2><a class="end sub" href="#nhat-ky">Xem lịch sử</a></div><ul class="lines">${log.slice(0, 5).map(x => html`<li><time>${x.at.slice(0, 10) === S.st.now.slice(0, 10) ? clock(x.at) : dm(x.at)}</time><div><p>${x.text}</p>${x.change != null ? html`<small><span class="${dir(x.change)}">${gain(x.change)}</span>${x.free != null ? `, còn dùng được ${money(x.free)}` : ''}</small>` : ''}</div></li>`)}</ul>`
}
