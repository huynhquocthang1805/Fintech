// Chơi theo giá trực tiếp: mỗi ván 5, 15 hoặc 30 phút bằng tiền ảo trên giá đang chạy, xong thì so với ngồi yên và với bấm bừa.
import { $, $$, S, api, attempt, base, clock, dir, dm, gain, html, icon, money, num, pct, price, roll, slot, spct, toast, tone, weekday } from './lib.js'
import { feed, tune } from './live.js'
import { peek, quoteOf } from './card.js'
import { candle, line } from './glyph.js'
import { ring } from './voice.js'

const STAKE = { vn: 100_000_000, crypto: 5000 }, TRIES = 2000
/** Mua hết, bán hết, phí hai đầu; hết giờ còn giữ thì bán ở giá cuối. Cùng công thức với máy chủ. */
export function worth(path, acts, fee, tax, at = path.at(-1)[1]) {
  let cash = 1, q = 0
  for (const [, p, k] of acts) if (k > 0 && !q) { q = cash / (p * (1 + fee)); cash = 0 } else if (k < 0 && q) { cash = q * p * (1 - fee - tax); q = 0 }
  return (q ? q * at * (1 - fee - tax) : cash) - 1
}
/** Bấm ngẫu nhiên đúng số lần như người chơi, rất nhiều ván, để biết riêng may rủi thì ra sao. */
export function dice(path, clicks, fee, tax, tries = TRIES, rnd = Math.random) {
  const end = path.at(-1)[0], out = new Float64Array(tries), px = t => { let a = 0, b = path.length - 1; while (a < b) { const m = (a + b + 1) >> 1; path[m][0] <= t ? a = m : b = m - 1 } return path[a][1] }
  for (let i = 0; i < tries; i++) out[i] = worth(path, Array.from({ length: clicks }, () => rnd() * end).sort((a, b) => a - b).map((t, k) => [t, px(t), k % 2 ? -1 : 1]), fee, tax)
  return out.sort()
}
export const rankOf = (list, x) => { let less = 0, same = 0; for (const v of list) Math.abs(v - x) < 1e-12 ? same++ : v < x && less++; return (less + same / 2) / list.length }

const G = { on: false }     // ván đang chơi
export const play = {
  mins: 5, sym: null, page: null, last: null, timer: 0,
  async show(el) {
    if (this.of !== S.m) { this.last = null; this.sym = S.sym[S.m] }      // ván vừa xong và mã đang chọn vẫn còn khi quay lại
    this.of = S.m
    el.innerHTML = html`<h1 class="hide">Chơi trực tiếp</h1><div class="workspace game" data-body><p class="cell panel busy" role="status">Đang lấy giá cho ván mới</p></div>`
    const m = S.m, page = await api('play')
    if (S.m !== m || S.view !== 'choi') return
    this.page = page
    await this.picks()
    this.draw()
    this.keys ??= e => { if (S.view === 'choi' && G.on && e.code === 'Space' && !e.target.closest('input,select,dialog')) { e.preventDefault(); this.press() } }
    document.addEventListener('keydown', this.keys)
  },
  hide() {
    document.removeEventListener('keydown', this.keys)
    clearInterval(this.timer)
    if (G.on) { G.on = false; toast('Ván đang chơi đã hủy vì bạn rời trang.') }
  },
  paint() {},
  resize() { this.draw() },
  /** Mã để chơi: đang giữ, đang theo dõi, và các mã chạy mạnh nhất phiên. */
  async picks() {
    const st = S.st, hot = S.m === 'vn' ? (await api('today').catch(() => null))?.hot?.map(r => r.s) ?? [] : ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT', 'DOGEUSDT']
    this.list = [...new Set([this.sym, ...hot, ...st.positions.map(p => p.symbol), ...st.watch])].slice(0, 10)
    await peek(this.list)
    if (!quoteOf(this.sym)) this.sym = this.list.find(s => quoteOf(s)) ?? this.sym
    tune({ focus: this.sym })
  },
  tick(d) {
    if (!G.on) { if (!this.last) this.draw(); return }
    const q = S.st.quotes[G.s] ?? (d.q?.[G.s] ? { price: d.q[G.s][0] } : null)
    if (q?.price) this.push(q.price)
  },
  push(p) {
    const t = (Date.now() - G.t0) / 1000
    if (p !== G.px) { G.path.push([Math.min(t, G.len), p]); G.px = p; this.live() }
  },
  start() {
    const q = quoteOf(this.sym)
    if (!q?.price) return toast('Chưa có giá của mã này.')
    const c = S.st.conf
    Object.assign(G, { on: true, m: S.m, s: this.sym, t0: Date.now(), len: this.mins * 60, mins: this.mins, px: q.price, path: [[0, q.price]], acts: [], fee: c.fee_buy / 100, tax: S.m === 'vn' ? c.tax_sell / 100 : 0 })
    this.last = null
    tune({ focus: G.s })
    ring('news')
    this.draw()
    clearInterval(this.timer)
    this.timer = setInterval(() => { if (!G.on) return; (Date.now() - G.t0) / 1000 >= G.len ? this.finish() : this.live() }, 250)
  },
  press() {
    if (!G.on) return
    const t = (Date.now() - G.t0) / 1000, k = this.holding ? -1 : 1
    G.path.push([t, G.px])
    G.acts.push([t, G.px, k])
    ring(k > 0 ? 'buy' : 'sell')
    this.live()
  },
  get holding() { return G.acts.length % 2 === 1 },
  async finish(early) {
    if (!G.on) return
    G.on = false
    clearInterval(this.timer)
    const end = early ? Math.max(1, (Date.now() - G.t0) / 1000) : G.len
    G.path.push([end, G.px])
    const ret = worth(G.path, G.acts, G.fee, G.tax), hold = worth(G.path, [[0, G.path[0][1], 1]], G.fee, G.tax), all = G.acts.length ? dice(G.path, G.acts.length, G.fee, G.tax) : null
    this.last = { ...G, ret, hold, all, rank: all && rankOf(all, ret), early }
    ring('end')
    this.draw()
    if (early || G.m !== S.m) return
    const page = await attempt(() => api('play/save', { body: { symbol: G.s, mins: G.mins, fee: G.fee, tax: G.tax, path: G.path, acts: G.acts, rank: this.last.rank } }))
    if (page) { this.page = page; this.draw() }
  },
  draw() {
    const el = $('[data-body]')
    if (!el || S.view !== 'choi') return
    slot(el, G.on ? html`<div class="play panel" data-live></div>` : html`${this.last ? this.result() : this.setup()}${this.record()}`)
    G.on ? this.live() : this.bind(el)
  },
  bind(el) {
    for (const b of $$('[data-mins]', el)) b.onclick = () => { this.mins = +b.dataset.mins; this.draw() }
    for (const b of $$('[data-pick]', el)) b.onclick = () => { this.sym = b.dataset.pick; tune({ focus: this.sym }); this.draw() }
    const on = (k, f) => { const b = $(`[data-${k}]`, el); if (b) b.onclick = f }
    on('start', () => this.start())
    on('again', () => { this.last = null; this.start() })
    on('other', () => { this.last = null; this.draw() })
    on('wipe', () => attempt(async () => { this.page = await api('play/clear', { body: {} }); this.draw(); toast('Đã xóa các ván cũ.') }))
  },
  setup() {
    const vn = S.m === 'vn', open = !vn || S.st.session === 'open', cost = (S.st.conf.fee_buy + S.st.conf.fee_sell + (vn ? S.st.conf.tax_sell : 0)) / 100
    return html`<section class="play-set"><div class="cell panel"><h2 class="section-title">${icon('choi')}Chơi trực tiếp</h2><p class="big-h">Bạn có hơn bấm bừa không?</p>
        <p>${money(STAKE[S.m])} tiền ảo, giá thật đang chạy. Bấm mua là mua hết, bấm bán là bán hết, bao nhiêu lần cũng được. Hết giờ, máy bấm ngẫu nhiên 2.000 ván với cùng số lần bấm như bạn rồi xem bạn đứng ở đâu.</p>
        <p class="sub" style="margin-top:8px">Mỗi vòng mua rồi bán tốn ${pct(cost, 2)} phí${vn ? ' và thuế' : ''}, như thật. Không ảnh hưởng tới sổ thật hay tài khoản luyện tập.</p>
        ${open ? html`<div class="bar" style="margin-top:20px"><div class="seg" role="group" aria-label="Thời gian một ván">${[5, 15, 30].map(x => html`<button data-mins="${x}" aria-pressed="${x === this.mins ? 'true' : 'false'}">${x} phút</button>`)}</div><button class="primary go" data-start>Bắt đầu với ${base(this.sym)}</button></div>${vn ? html`<p class="sub" style="margin-top:10px">Cổ phiếu nhích giá chậm, nên chọn 15 hoặc 30 phút. Muốn nhanh thì chơi crypto.</p>` : ''}`
          : html`<p class="note" style="margin-top:20px">${S.st.session === 'break' ? 'Sàn đang nghỉ trưa, mở lại 13:00.' : `Sàn đã đóng cửa, giá đứng yên. Mở lại 9:00 ${S.st.next ? `${weekday(S.st.next)} ${dm(S.st.next)}` : 'phiên tới'}.`} Crypto thì chạy cả ngày lẫn đêm.</p><div class="bar" style="margin-top:14px"><button class="primary" data-market="crypto">Chơi với crypto</button></div>`}</div>
      <div class="panel cell"><h2>Chọn mã</h2><div class="pick" role="group" aria-label="Chọn mã">${(this.list ?? []).map(s => { const q = quoteOf(s); return !q?.price ? '' : html`<button type="button" data-pick="${s}" aria-pressed="${s === this.sym ? 'true' : 'false'}">${candle(q, 58, 20)}<span><b>${base(s)}</b><span class="${tone(q)}" data-px="pick-${s}">${price(q.price)}</span><small class="${tone(q)}">${q.ref ? spct(q.price / q.ref - 1, 2) : ''}</small></span></button>` })}</div></div></section>`
  },
  live() {
    const el = $('[data-live]')
    if (!el || !G.on) return
    const t = Math.min(G.len, (Date.now() - G.t0) / 1000), left = Math.max(0, Math.ceil(G.len - t)), ret = worth(G.path, G.acts, G.fee, G.tax), h = this.holding, stake = STAKE[G.m], w = Math.max(300, el.clientWidth - 48), entry = h ? G.acts.at(-1)[1] : null
    slot(el, html`<div class="play-top"><div><p class="lab">${base(G.s)}, ván ${G.mins} phút</p><p class="play-px">${roll(price(G.px))}</p></div>
        <div><p class="lab">${G.acts.length ? 'Lãi/lỗ sau phí nếu dừng lúc này' : 'Bạn đang cầm tiền'}</p><p class="play-px ${dir(ret)}">${roll(gain(G.m === 'vn' ? Math.round(ret * stake / 1000) * 1000 : ret * stake))}</p><p class="${dir(ret)}">${spct(ret, 2)}</p></div>
        <div class="left"><svg viewBox="0 0 60 60" width="60" height="60" aria-hidden="true"><circle cx="30" cy="30" r="26"/><circle class="run" cx="30" cy="30" r="26" pathLength="1" style="stroke-dashoffset:${(t / G.len).toFixed(4)}"/></svg><b>${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}</b></div></div>
      ${this.chart(G, w, Math.max(220, Math.min(430, innerHeight - 400)), entry)}
      <div class="play-act"><button type="button" class="${h ? 'sell' : 'buy'}" data-press>${h ? 'Bán hết' : 'Mua hết'}<small>hoặc bấm phím cách</small></button><button type="button" class="quiet" data-quit>Dừng ván</button></div>
      <p class="sub">${G.acts.length ? `Đã bấm ${num(G.acts.length)} lần. ${h ? `Đang giữ từ giá ${price(entry)}.` : 'Đang cầm tiền.'}` : 'Chờ lúc bạn thấy ưng rồi hãy mua. Không bấm lần nào cũng là một lựa chọn.'}${feed.lost ? ' Đang mất kết nối giá.' : ''}</p>`)
    $('[data-press]', el).onclick = () => this.press()
    $('[data-quit]', el).onclick = () => this.finish(true)
  },
  chart(g, w, h, entry) {
    const pts = g.path, now = g.on ? Math.min(g.len, (Date.now() - g.t0) / 1000) : pts.at(-1)[0], all = [...pts.map(p => p[1]), entry ?? pts[0][1]], mid = (Math.max(...all) + Math.min(...all)) / 2, half = Math.max((Math.max(...all) - Math.min(...all)) * .62, mid * .0012), W = w - 62, x = t => (t / g.len * W).toFixed(1), y = v => ((mid + half - v) / (2 * half) * (h - 24) + 6).toFixed(1)
    const step = pts.map((p, i) => `${i ? `H${x(p[0])}V${y(p[1])}` : `M${x(p[0])} ${y(p[1])}`}`).join('') + `H${x(now)}`, c = dir(g.px - pts[0][1])
    return html`<svg class="run-chart" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="Giá từ lúc bắt đầu ván"><path class="z" d="M0 ${y(pts[0][1])}H${W}"/><text x="${W + 8}" y="${+y(pts[0][1]) + 4}">${price(pts[0][1])}</text>
      ${g.acts.map(([t, p, k], i) => k > 0 ? html`<rect class="own" x="${x(t)}" y="0" width="${Math.max(1, x(g.acts[i + 1]?.[0] ?? now) - x(t)).toFixed(1)}" height="${h - 18}"/>` : '')}
      <path class="ln ${c}" d="${step}"/>${entry ? html`<path class="in" d="M${x(g.acts.at(-1)[0])} ${y(entry)}H${W}"/>` : ''}
      ${g.acts.map(([t, p, k]) => html`<path class="mark ${k > 0 ? 'up' : 'down'}" d="M${x(t)} ${+y(p) + (k > 0 ? 7 : -7)}l-7 ${k > 0 ? 12 : -12}h14z"/>`)}
      ${g.on ? html`<circle class="ping ${c}" cx="${x(now)}" cy="${y(g.px)}" r="5"/>` : ''}<circle class="head ${c}" cx="${x(now)}" cy="${y(g.px)}" r="5"/>${Math.abs(y(g.px) - y(pts[0][1])) > 14 ? html`<text class="${c}" x="${W + 8}" y="${+y(g.px) + 4}">${price(g.px)}</text>` : ''}
      ${Array.from({ length: 6 }, (_, i) => i * g.len / 5).map((t, i) => html`<text x="${x(t)}" y="${h - 2}" text-anchor="${i ? i === 5 ? 'end' : 'middle' : 'start'}">${num(t / 60, g.len % 300 ? 1 : 0)}${i === 5 ? ' phút' : ''}</text>`)}</svg>`
  },
  result() {
    const r = this.last, w = Math.max(300, ($('#main').clientWidth || 900) - 48), stake = STAKE[r.m], say = r.rank == null ? 'Bạn không bấm lần nào nên không lãi không lỗ.' : r.rank >= .5 ? `Hơn ${pct(r.rank, 0)} số ván bấm bừa` : `Kém ${pct(1 - r.rank, 0)} số ván bấm bừa`
    return html`<section class="panel play-end"><div class="split half"><div class="cell"><p class="lab">${base(r.s)}, ván ${r.mins} phút${r.early ? ', dừng sớm nên không tính vào thành tích' : ''}</p><p class="hero ${dir(r.ret)}">${gain(r.m === 'vn' ? Math.round(r.ret * stake) : r.ret * stake)}</p><p>${spct(r.ret, 2)} sau phí, bấm ${num(r.acts.length)} lần.</p>
        <dl class="kpis"><div><dt>Mua từ đầu rồi ngồi yên</dt><dd class="${dir(r.hold)}">${spct(r.hold, 2)}</dd></div><div><dt>Giá đi</dt><dd class="${dir(r.px - r.path[0][1])}">${spct(r.px / r.path[0][1] - 1, 2)}</dd></div><div><dt>Phí đã mất</dt><dd>${money(Math.round(stake * this.paid(r)))}</dd></div></dl>
        <div class="bar" style="margin-top:20px"><button class="primary" data-again>Chơi lại</button><button data-other>Đổi mã, đổi giờ</button></div></div>
      <div class="cell"><h2>${say}</h2>${r.all ? html`${histogram(r.all, r.ret, r.hold, Math.max(280, Math.min(640, w / 2 - 40)))}<p class="sub" style="margin-top:6px">Mỗi cột là số ván máy bấm ngẫu nhiên với đúng ${num(r.acts.length)} lần bấm. Một ván thì may rủi quyết định gần hết, phải nhiều ván mới thấy bạn có giỏi thật không.</p>` : html`<p class="sub">Trong ${r.mins} phút giá đi gần như ngẫu nhiên mà phí thì chắc chắn mất, nên ngồi yên thường không phải lựa chọn tệ.</p>`}</div></div>
      <div class="cell row-top">${this.chart(r, w, 210, null)}</div></section>`
  },
  /** Phần tiền mất vào phí và thuế, tính theo số vốn ban đầu. */
  paid(r) { return worth(r.path, r.acts, 0, 0) - r.ret },
  record() {
    const p = this.page
    if (!p?.rows.length) return ''
    const s = p.sum, said = !s.ranked ? 'Chưa có ván nào bấm mua.' : s.ranked < 8 ? `Mới ${num(s.ranked)} ván, còn quá sớm để nói gì.` : Math.abs(s.z) < 2 ? 'Tới giờ chưa khác bấm bừa. Đa số người lướt sóng cũng vậy.' : s.z > 0 ? 'Đang hơn bấm bừa rõ rệt. Chơi thêm để chắc không phải gặp may.' : 'Đang kém bấm bừa rõ rệt. Có thể bạn hay mua đuổi lúc giá vừa tăng.'
    return html`<section class="cell panel"><div class="bar"><h2>Thành tích của bạn</h2><button class="slim quiet end" data-wipe>Xóa các ván cũ</button></div>
      <dl class="kpis" style="margin-top:8px"><div><dt>Số ván</dt><dd>${num(s.n)}</dd></div><div><dt>Hơn bấm bừa, trung bình</dt><dd>${s.mean == null ? '–' : pct(s.mean, 0)}</dd></div><div><dt>Ván có lãi</dt><dd>${num(s.win)}/${num(s.n)}</dd></div><div><dt>Hơn ngồi yên</dt><dd>${num(s.beat)}/${num(s.n)}</dd></div></dl><p style="margin:8px 0 12px">${said}${s.need && s.ranked >= 8 ? ` Còn ${num(s.need)} ván nữa thì con số đáng tin hơn.` : ''}</p></section>
      <div class="scroll"><table><thead><tr><th>Lúc</th><th class="l">Mã</th><th>Ván</th><th>Đường giá</th><th>Bấm</th><th>Bạn</th><th>Ngồi yên</th><th>Hơn bấm bừa</th></tr></thead><tbody>${p.rows.slice(0, 20).map(r => html`<tr><td>${dm(r.at)} ${clock(r.at)}</td><td class="l">${base(r.symbol)}</td><td>${r.mins} phút</td><td>${line(r.path.map(x => x[1]), 120, 26)}</td><td>${num(r.acts.length)}</td><td class="${dir(r.ret)}">${spct(r.ret, 2)}</td><td class="${dir(r.hold)}">${spct(r.hold, 2)}</td><td>${r.rank == null ? '–' : pct(r.rank, 0)}</td></tr>`)}</tbody></table></div>`
  },
}
/** Phân bố kết quả của máy bấm bừa, và chỗ của bạn trong đó. */
function histogram(all, mine, hold, w, h = 190) {
  const lo = Math.min(all[Math.floor(all.length * .005)], mine, hold), hi = Math.max(all[Math.floor(all.length * .995)], mine, hold), pad = Math.max((hi - lo) * .04, 1e-4), a = lo - pad, b = hi + pad, N = 36, bins = Array(N).fill(0), x = v => (v - a) / (b - a) * w
  for (const v of all) { const k = Math.floor((v - a) / (b - a) * N); if (k >= 0 && k < N) bins[k]++ }
  const top = Math.max(...bins), H = h - 44, bw = w / N, flag = (v, name, cls, row) => { const p = x(v), end = p > w - 90; return html`<path class="pin ${cls}" d="M${p.toFixed(1)} ${row}V${H + 20}"/><text class="${cls}" x="${(p + (end ? -6 : 6)).toFixed(1)}" y="${row + 11}" text-anchor="${end ? 'end' : 'start'}">${name}</text>` }
  return html`<svg class="hist" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="Phân bố kết quả bấm bừa">${bins.map((n, i) => html`<rect class="${a + (i + .5) * (b - a) / N < mine ? 'less' : ''}" x="${(i * bw + .75).toFixed(1)}" y="${(20 + H - n / top * (H - 14)).toFixed(1)}" width="${(bw - 1.5).toFixed(1)}" height="${(n / top * (H - 14)).toFixed(1)}"/>`)}<path class="floor-line" d="M0 ${H + 20}H${w}"/>${flag(hold, 'Ngồi yên', 'still', 14)}${flag(mine, 'Bạn', 'you', 0)}
    ${[a + pad, (a + b) / 2, b - pad].map((v, i) => html`<text x="${x(v).toFixed(1)}" y="${h - 4}" text-anchor="${['start', 'middle', 'end'][i]}">${spct(v, 2)}</text>`)}</svg>`
}
