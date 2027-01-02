// Trang Học: lộ trình, bài cơ bản, tài khoản luyện tập và ba công cụ tính.
import { $, $$, S, amount, api, attempt, dir, dmy, html, icon, money, num, parse, pct, short, slot, spct } from './lib.js'
import { lineChart } from './charts.js'
import { lessons, READY } from './lessons.js'

const plain = t => { const d = document.createElement('div'); d.innerHTML = t; return d.textContent.replace(/\s+/g, ' ').trim() }
const field = (name, label, value) => html`<label><span>${label}</span><input name="${name}" inputmode="decimal" autocomplete="off" value="${value}"></label>`
let chart = null

export const learn = {
  d: null, turn: 0, typed: {},
  async show(el) {
    el.innerHTML = html`<p class="cell sub busy" role="status">Đang tải lộ trình học</p>`
    const d = this.d = await api('learn')
    if (S.view !== 'hoc') return
    const vn = S.m === 'vn', mine = d.mine
    el.innerHTML = html`<h1 class="hide">Học</h1><div class="workspace learning"><section class="panel"><div class="cell"><h2 class="section-title">${icon('hoc')}Lộ trình kiếm tiền từ đầu tư mà không cháy vốn</h2><p class="sub" style="max-width:85ch">Mỗi chặng có điều kiện đo được, lấy thẳng từ sổ của bạn. Chưa qua chặng trước thì đừng vội tăng tiền ở chặng sau.</p></div><ol class="path" data-path style="margin:0;padding:0;list-style:none"></ol></section>
      <div class="split two"><section class="panel cell"><h2 class="section-title">${icon('list')}Chín bài cơ bản</h2><ul class="lessons" data-lessons style="margin-top:6px"></ul></section>
        <section class="panel cell"><h2 class="section-title">${icon('luyen-tap')}Tài khoản luyện tập</h2><div data-paper-box></div>
        <h2 style="margin-top:28px">Cần bao nhiêu vốn để sống bằng đầu tư</h2><form class="calc" data-need>${field('want', `Muốn có mỗi tháng ${vn ? '(đồng)' : '(USDT)'}`, vn ? '10.000.000' : '500')}${field('rate', 'Lãi mỗi năm (%)', '12')}${field('add', `Để dành được mỗi tháng ${vn ? '(đồng)' : '(USDT)'}`, vn ? '3.000.000' : '150')}${field('have', `Đang có ${vn ? '(đồng)' : '(USDT)'}`, vn ? '20.000.000' : '1.000')}</form><div data-need-out></div></section></div>
      <div class="split half"><section class="panel cell"><h2>Mua đều ${vn ? 'quỹ ETF' : 'Bitcoin'} mỗi tháng</h2><p class="sub">Tính trên giá thật từ ngày ${vn ? 'quỹ lên sàn' : 'có dữ liệu'}, mua ở phiên đầu mỗi tháng, đã trừ phí mua.</p>
        <form class="calc" data-month><label><span>${vn ? 'Quỹ' : 'Đồng'}</span><select name="symbol">${d.funds.map(f => html`<option value="${f}">${f.replace('USDT', '')}</option>`)}</select></label>${field('monthly', `Mỗi tháng góp ${vn ? '(đồng)' : '(USDT)'}`, vn ? '2.000.000' : '100')}${field('start', 'Góp thêm lúc đầu', '0')}${field('rate', 'Lãi tiết kiệm để so (%/năm)', vn ? '6' : '4')}</form>
        <div data-month-out><p class="sub busy">Đang lấy giá</p></div><div class="legend" data-month-legend style="margin-top:10px;min-height:20px"></div><div class="chart short" data-month-chart></div></section>
      <section class="panel cell"><h2>Mức cược quyết định sống còn</h2><p class="sub">${mine ? `Điền sẵn tỷ lệ thắng và lãi so với lỗ của bạn, từ ${num(mine.n)} vị thế ${mine.real ? 'thật' : 'luyện tập'} đã đóng.` : 'Hai nghìn kịch bản ngẫu nhiên với cùng một lợi thế.'}</p>
        <form class="calc" data-sim>${field('win', 'Tỷ lệ thắng (%)', num(mine ? mine.win * 100 : 45))}${field('pay', 'Lãi TB gấp mấy lần lỗ TB', num(mine ? mine.payoff : 1.6, 1))}${field('risk', 'Mỗi lệnh cược (% tài sản)', '1')}${field('n', 'Số lệnh', '200')}</form><div data-sim-out></div></section></div></div>`
    for (const f of $$('form.calc', el)) { const old = this.typed[S.m + Object.keys(f.dataset)[0]] ?? {}; for (const x of f.elements) if (x.name in old && (x.tagName !== 'SELECT' || [...x.options].some(o => o.value === old[x.name]))) x.value = old[x.name] }      // số đã gõ ở ba công cụ tính vẫn còn khi quay lại
    this.path()
    this.read()
    this.practice()
    const bind = (k, f) => { const x = $(`[data-${k}]`, el); x.oninput = () => { clearTimeout(x.wait); x.wait = setTimeout(f, 250) }; x.onsubmit = e => { e.preventDefault(); f() }; f() }
    bind('need', () => this.need())
    bind('sim', () => this.sim())
    bind('month', () => this.month())
  },
  hide() { for (const f of $$('#main form.calc')) this.typed[S.m + Object.keys(f.dataset)[0]] = Object.fromEntries([...f.elements].filter(x => x.name).map(x => [x.name, x.value])); chart?.destroy(); chart = null },
  paint() {},

  path() {
    const d = this.d
    slot($('[data-path]'), d.stages.map((s, i) => html`<li class="${s.id === d.now ? 'now' : ''} ${s.ok ? 'done' : ''}"><span class="stage-bar"><i style="width:${(s.items.filter(x => x.ok).length / s.items.length * 100).toFixed(0)}%"></i></span><h3>${i + 1}. ${s.title}</h3>${s.id === d.now ? html`<p class="current-step" aria-current="step">Đang học</p>` : ''}${s.items.map(x => x.id
      ? html`<label class="check"><input type="checkbox" data-mark="${x.id}" ${x.ok ? html`checked` : ''}><span style="margin:0;color:inherit;font-size:inherit">${READY[x.id]}</span></label>`
      : html`<div class="check"><span class="${x.ok ? 'up' : 'sub'}">${x.ok ? icon('good') : '·'}</span><span>${x.text}</span>${x.now ? html`<small>${x.now}</small>` : ''}</div>`)}</li>`))
    for (const c of $$('[data-mark]')) c.onchange = () => this.mark(c.dataset.mark, c.checked)
  },
  async mark(key, on) {
    await attempt(async () => { await api('learn/mark', { body: { key, on } }); const d = await api('learn'); Object.assign(this.d, { stages: d.stages, now: d.now, done: d.done }) })
    this.path()
    this.read()
  },
  read() {
    const l = lessons(this.d.conf), done = new Set(this.d.done), open = new Set($$('[data-lessons] details[open]').map(x => x.dataset.id))
    const el = $('[data-lessons]')
    slot(el, l.map(x => html`<li><details data-id="${x.id}" ${open.has(x.id) ? html`open` : ''}><summary>${x.title}${done.has(x.id) ? html` <span class="sub" style="font-weight:400">đã hiểu</span>` : ''}</summary><div class="prose">${x.body}
      <div class="bar" style="margin-top:10px"><button class="slim" data-done="${x.id}">${done.has(x.id) ? 'Đánh dấu chưa hiểu' : 'Tôi hiểu rồi'}</button><button class="slim" data-tutor="${x.id}">Hỏi trợ lý về bài này</button></div></div></details></li>`))
    for (const b of $$('[data-done]', el)) b.onclick = () => this.mark(b.dataset.done, !done.has(b.dataset.done))
    for (const b of $$('[data-tutor]', el)) b.onclick = () => { const x = l.find(y => y.id === b.dataset.tutor); S.lesson = `${x.title}. ${plain(String(x.body))}`; S.draft = `Giải thích thêm bài "${x.title}" bằng một ví dụ hợp với danh mục của tôi.`; location.hash = 'bot' }
  },
  practice() {
    const d = this.d, t = d.stages.find(s => s.id === 'tap')
    slot($('[data-paper-box]'), d.paper ? html`<p style="margin-top:6px">${t.items[0].now} vị thế đã đóng${t.items[1].now ? `, ${t.items[1].now} có dừng lỗ` : ''}. Mua bán như thật trên giá thật, xem lại ở trang Đánh giá của tài khoản luyện tập.</p><div class="bar" style="margin-top:10px"><button class="primary" data-book-go>${S.book === 'paper' ? 'Về sổ thật' : 'Vào luyện tập'}</button><button data-paper-again>Mở lượt mới</button></div>`
      : html`<p style="margin-top:6px">Tiền ảo, giá thật, phí và T+2 y như thật. Đây là cách rẻ nhất để biết mình có hợp với giao dịch không.</p><div style="margin-top:10px"><button class="primary" data-paper-new>Mở tài khoản luyện tập</button></div>`)
    const open = again => import('./forms.js').then(m => m.paperForm(again))
    for (const [k, v] of [['new', false], ['again', true]]) { const b = $(`[data-paper-${k}]`); if (b) b.onclick = () => open(v) }
  },

  need() {
    const f = $('[data-need]'), v = k => amount(f[k].value) ?? 0, want = v('want'), add = v('add'), have = v('have'), r = (parse(f.rate.value) ?? 0) / 100, el = $('[data-need-out]')
    if (!(want > 0) || !(r > 0)) return slot(el, html`<p class="err">Nhập số tiền mong muốn và mức lãi lớn hơn 0.</p>`)
    const goal = want * 12 / r, g = (1 + r) ** (1 / 12) - 1
    let x = have, m = 0
    while (x < goal && m < 1200) { x = x * (1 + g) + add; m++ }
    const now = have * r / 12
    slot(el, html`<p class="outcome">Cần ${big(goal)}</p><p style="margin-top:4px">Với số đang có, lãi ${pct(r, 0)} mỗi năm chỉ là khoảng <b>${money(now)}</b> mỗi tháng. ${m >= 1200 ? 'Để dành ở mức này thì không tới được mục tiêu.' : m === 0 ? 'Bạn đã đủ vốn cho mục tiêu này.' : `Để dành đều và lãi như trên thì mất khoảng <b>${num(m / 12, m < 120 ? 1 : 0)} năm</b>.`.split(/<\/?b>/).map((t, i) => i % 2 ? html`<b>${t}</b>` : t)}</p>
      <p class="sub" style="margin-top:6px">${r > .2 ? `Lãi trên 20% mỗi năm trong nhiều năm liền thì rất ít người làm được. ` : ''}Khi vốn còn nhỏ, mỗi tháng để dành thêm ${money(add > 0 ? add / 3 : want / 20)} thường có ích hơn chọn mã giỏi. Kỹ năng giúp tăng thu nhập là khoản đầu tư lãi nhất lúc này.</p>`)
  },

  sim() {
    const f = $('[data-sim]'), win = (parse(f.win.value) ?? 0) / 100, pay = parse(f.pay.value) ?? 0, risk = (parse(f.risk.value) ?? 0) / 100, n = Math.min(1000, Math.round(parse(f.n.value) ?? 0)), el = $('[data-sim-out]')
    if (!(win > 0 && win < 1 && pay > 0 && risk > 0 && risk < 1 && n >= 10)) return slot(el, html`<p class="err">Tỷ lệ thắng và mức cược phải nằm giữa 0 và 100%, ít nhất 10 lệnh.</p>`)
    const N = 2000, cuts = 50, at = Array.from({ length: cuts + 1 }, (_, i) => Math.round(i * n / cuts)), grid = at.map(() => new Float64Array(N))
    let ruin = 0, seed = 12345
    const rnd = () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296 }
    for (let k = 0; k < N; k++) {
      let x = 1, low = 1, j = 1
      grid[0][k] = 1
      for (let i = 1; i <= n; i++) { x *= rnd() < win ? 1 + risk * pay : 1 - risk; if (x < low) low = x; while (j <= cuts && at[j] === i) grid[j++][k] = x }
      if (low < .5) ruin++
    }
    const q = grid.map(a => { const s = a.sort(); return [.1, .5, .9].map(p => s[Math.floor(p * (N - 1))]) }), end = q[cuts], e = win * pay - (1 - win)
    slot(el, html`<p class="outcome ${dir(end[1] - 1)}">${end[1] >= 1 ? 'Lãi' : 'Lỗ'} ${pct(Math.abs(end[1] - 1), 0)}</p><p style="margin-top:4px">là kết quả ở giữa sau ${num(n)} lệnh. Một phần mười xui nhất còn <b class="${dir(end[0] - 1)}">${pct(end[0], 0)}</b> vốn, một phần mười may nhất có <b class="${dir(end[2] - 1)}">${pct(end[2], 0)}</b>.</p>
      <p style="margin-top:4px">Khả năng có lúc mất hơn nửa vốn: <b class="${ruin / N > .05 ? 'down' : ''}">${pct(ruin / N, ruin / N < .1 ? 1 : 0)}</b>.</p>${fan(at, q)}
      <p class="sub">Mỗi lệnh kỳ vọng ${e >= 0 ? 'lãi' : 'lỗ'} ${num(Math.abs(e), 2)} lần số tiền cược${e <= 0 ? '. Kỳ vọng âm thì cược nhỏ chỉ làm mất chậm hơn, không thể có lãi về lâu dài.' : '. Thử tăng mức cược lên 5% rồi 10% để thấy lợi thế tốt vẫn có thể cháy vốn.'}</p>`)
  },

  async month() {
    const f = $('[data-month]'), turn = ++this.turn, el = $('[data-month-out]'), v = k => amount(f[k].value) ?? 0
    try {
      const d = await api('learn/monthly', { q: { symbol: f.symbol.value, monthly: v('monthly'), start: v('start'), rate: parse(f.rate.value) ?? 0 } })
      if (turn !== this.turn || S.view !== 'hoc') return
      const w = d.windows, gain = d.value - d.put
      slot(el, html`<p class="outcome ${dir(gain)}">${big(d.value)}</p><p style="margin-top:4px">từ ${big(d.put)} đã góp trong ${num(d.months)} tháng, ${gain >= 0 ? 'lãi' : 'lỗ'} ${big(Math.abs(gain))}${d.irr != null ? `, tương đương ${spct(d.irr)} mỗi năm` : ''}. Gửi tiết kiệm cùng số tiền thì có ${big(d.saved)}.</p>
        <p style="margin-top:4px">Lúc tệ nhất, tài khoản thấp hơn số đã góp ${pct(-d.low, 0)}.${w ? ` Góp đều ${num(w.months / 12)} năm thì ${w.lost > 0 ? `${pct(w.lost, 0)} số lần vẫn lỗ` : 'chưa lần nào lỗ'}: xui nhất ${spct(w.worst, 0)}, ở giữa ${spct(w.mid, 0)}, may nhất ${spct(w.best, 0)}.` : ''}</p><p class="sub" style="margin-top:4px">${d.name || d.symbol}, ${dmy(d.from)} đến ${dmy(d.to)}. Quá khứ không bảo đảm cho tương lai.</p>`)
      chart?.destroy()
      chart = lineChart($('[data-month-chart]'), $('[data-month-legend]'), d.curve.d, [{ name: 'Đã góp', color: 'rest', data: d.curve.put }, { name: 'Gửi tiết kiệm', color: 'ma200', data: d.curve.saved }, { name: 'Giá trị quỹ', color: 'mine', data: d.curve.fund }], { format: v => short(v), log: false })
    } catch (e) { if (turn === this.turn) { slot(el, html`<p class="err">${e.message}</p>`); chart?.destroy(); chart = null } }
  },
}
const big = x => S.m === 'vn' ? Math.abs(x) >= 1e6 ? `${short(x).replace(' tr', ' triệu')} đồng` : money(x) : `${num(x)} USDT`

/** Dải từ xui nhất tới may nhất của hai nghìn kịch bản, thang log. */
function fan(at, q) {
  const W = 520, H = 190, L = 44, B = 22, n = at.at(-1), lo = Math.max(.02, Math.min(...q.map(r => r[0]), .8)), hi = Math.max(...q.map(r => r[2]), 1.25), X = i => L + at[i] / n * (W - L - 6), Y = v => 8 + (Math.log(hi) - Math.log(Math.max(v, lo))) / (Math.log(hi) - Math.log(lo)) * (H - B - 8)
  const line = k => q.map((r, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)} ${Y(r[k]).toFixed(1)}`).join(''), ticks = [.05, .1, .25, .5, 1, 2, 4, 10, 25, 100, 1000].filter(v => v >= lo && v <= hi)
  return html`<svg class="plot" viewBox="0 0 ${W} ${H}" role="img" aria-label="Vốn còn lại theo số lệnh, từ một phần mười xui nhất tới một phần mười may nhất" style="margin:10px 0 4px">
    ${ticks.map(v => html`<line class="${v === 1 ? 'zero' : 'grid'}" x1="${L}" x2="${W - 6}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}"/><text x="${L - 6}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">×${num(v, v < 1 ? 2 : 0)}</text>`)}
    <path d="${line(2)}${q.map((r, i) => [i, r[0]]).reverse().map(([i, v]) => `L${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join('')}Z" fill="var(--mine)" opacity=".16"/><path d="${line(1)}" fill="none" stroke="var(--mine)" stroke-width="2"/>
    <text x="${L}" y="${H - 4}">0</text><text x="${W - 6}" y="${H - 4}" text-anchor="end">${num(n)} lệnh</text></svg>`
}

