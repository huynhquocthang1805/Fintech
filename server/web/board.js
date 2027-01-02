// Trang Bảng giá: mọi mã đang niêm yết, lọc và sắp xếp theo giá, sức mua bán, nến. Chỉ vẽ những dòng đang nhìn thấy.
import { $, S, api, attempt, base, brief, dir, dmy, fold, html, icon, load, num, pct, price, save, signed, slot, spct, toast } from './lib.js'
import { feed } from './live.js'
import { rail } from './glyph.js'
import { alive, arrange, heat } from './heat.js'
import { suggest } from './forms.js'
import * as tabs from './tabs.js'
import * as zone from './zone.js'

const ROW = 44
const VIEWS = [['gia', 'Giá'], ['suc', 'Sức mua bán'], ['nen', 'Nến và tín hiệu'], ['ban-do', 'Bản đồ']]
const STATES = [['ceil', 'Trần'], ['up', 'Tăng'], ['ref', 'Đứng giá'], ['down', 'Giảm'], ['floor', 'Sàn'], ['none', 'Chưa khớp']]
const LIQ = [[0, 'Mọi thanh khoản'], [1, 'Từ 1 tỷ mỗi phiên'], [5, 'Từ 5 tỷ mỗi phiên'], [20, 'Từ 20 tỷ mỗi phiên']]
const old = load('board', {})
/** Chỗ đang xem ở mỗi thị trường: tab, sàn, ngành, cách sắp xếp. Đổi thị trường rồi đổi lại vẫn còn, tắt phần mềm cũng còn (trừ ô tìm và trạng thái giá). */
const START = { filter: 'all', state: '', floor: '', group: '', find: '', sort: null }, spot = { vn: { ...START, ...old.vn }, crypto: { ...START, ...old.crypto } }

/** Mười hai cây nến thu nhỏ. Mỗi cây bốn chữ: mở, cao, thấp, đóng trên thang 0 đến 88. */
export function minis(s, h = 26, step = 8) {
  if (!s) return ''
  const n = s.length / 4, Y = i => (1 + (88 - (s.charCodeAt(i) - 35)) / 88 * (h - 2)), out = []
  for (let k = 0; k < n; k++) {
    const [o, hi, lo, c] = [0, 1, 2, 3].map(j => Y(k * 4 + j)), up = c <= o, x = k * step + step / 2, top = Math.min(o, c), tall = Math.max(1, Math.abs(o - c))
    out.push(`<g class="${up ? 'up' : 'down'}"><path d="M${x} ${hi.toFixed(1)}V${top.toFixed(1)}M${x} ${(top + tall).toFixed(1)}V${lo.toFixed(1)}"/><rect x="${x - step * .3}" y="${top.toFixed(1)}" width="${step * .6}" height="${tall.toFixed(1)}"/></g>`)
  }
  return out.join('')
}
const candle = r => r.mini ? html([`<svg class="minis" viewBox="0 0 96 26" width="96" height="26" aria-hidden="true">${minis(r.mini)}</svg>`]) : ''
const duel = net => net == null ? '' : html`<span class="duel" aria-hidden="true"><i class="up" style="width:${(1 + net) * 50}%"></i><i class="down" style="width:${(1 - net) * 50}%"></i></span>${pct((1 + net) / 2, 0)}`
const ty = x => x == null ? '' : num(x, Math.abs(x) >= 100 ? 0 : 1)
const sty = x => x == null ? '' : html`<span class="${dir(x)}">${signed(x, Math.abs(x) >= 100 ? 0 : 1)}</span>`
const ret = x => x == null ? '' : html`<span class="${dir(x)}">${spct(x)}</span>`
const vol = x => !x ? '' : x >= 1e6 ? num(x / 1e6, 2) + ' tr' : x >= 1e3 ? num(x / 1e3, 0) + ' ng' : num(x)
const cap = (v, hi, lo = -hi) => Math.max(lo, Math.min(hi, v))

// khóa: [nhãn, rộng tối thiểu, cách vẽ, giá trị để sắp xếp, lề trái, chú thích]
const COL = {
  s: ['Mã', 74, r => html`<a class="sym" href="#phan-tich/${r.s}">${base(r.s)}</a>`, r => r.s, 1],
  ray: ['Sàn đến trần', 116, r => r.vol ? rail(r, 96) : '', r => r.vol ? r.ch : null, 1],
  name: ['Tên', 0, r => html`<span class="sub" title="${r.name}">${brief(r.name)}</span>`, r => r.name, 1],
  price: ['Giá', 78, r => html`<span class="${r.st}">${price(r.price)}</span>`, r => r.price],
  ch: ['Thay đổi', 78, r => r.vol ? html`<span class="${r.st}">${r.st === 'ceil' ? '↑' : r.st === 'floor' ? '↓' : ''}${spct(r.ch, 2)}</span>` : '', r => r.vol ? r.ch : null],
  high: ['Cao', 70, r => r.vol ? price(r.h) : '', r => r.h],
  low: ['Thấp', 70, r => r.vol ? price(r.l) : '', r => r.l],
  vol: ['Khối lượng', 88, r => vol(r.vol), r => r.vol],
  val: ['Giá trị, tỷ', 80, r => r.val ? ty(r.val) : '', r => r.val],
  vr: ['So với TB20', 86, r => r.vr ? `${num(r.vr, 1)} lần` : '', r => r.vr, 0, 'Khối lượng phiên này so với trung bình 20 phiên'],
  r5: ['5 phiên', 74, r => ret(r.r5), r => r.r5],
  r20: ['20 phiên', 76, r => ret(r.r20), r => r.r20],
  r60: ['60 phiên', 76, r => ret(r.r60), r => r.r60],
  r250: ['1 năm', 76, r => ret(r.r250), r => r.r250],
  top: ['Cách đỉnh năm', 100, r => r.hi ? pct(1 - r.price / r.hi, 0) : '', r => r.hi ? r.price / r.hi : null, 0, 'Giá đang thấp hơn đỉnh một năm bao nhiêu'],
  net: ['Mua chủ động', 130, r => duel(r.net), r => r.net, 0, 'Phần khối lượng do bên mua chủ động khớp vào giá bán. Thường ngày khoảng 36% đến 54%'],
  wait: ['Chờ mua / chờ bán', 122, r => r.bid && r.ask ? `${num(cap(r.bid / r.ask, 99), r.bid / r.ask < 10 ? 1 : 0)} lần` : r.bid ? 'không ai bán' : r.ask ? 'không ai mua' : '', r => r.bid || r.ask ? (r.bid || .01) / (r.ask || .01) : null, 0, 'Tổng khối lượng đang chờ ở ba giá tốt nhất mỗi bên'],
  foreign: ['Khối ngoại, tỷ', 100, r => r.foreign ? sty(r.foreign) : '', r => r.foreign, 0, 'Khối ngoại mua trừ bán trong phiên này'],
  f20: ['Ngoại 20 phiên', 104, r => r.f20 ? sty(r.f20) : '', r => r.f20, 0, 'Khối ngoại mua trừ bán trong 20 phiên, tỷ đồng'],
  cmf: ['CMF 20', 70, r => r.cmf == null ? '' : signed(r.cmf, 2), r => r.cmf, 0, 'Trên 0: hay đóng cửa gần giá cao khi khối lượng lớn. Dưới 0: ngược lại'],
  mfi: ['MFI', 54, r => r.mfi == null ? '' : num(r.mfi * 100), r => r.mfi, 0, 'Phần giá trị giao dịch rơi vào những phiên giá đi lên, trong 14 phiên'],
  acc: ['Gom / xả', 74, r => r.gom == null ? '' : `${r.gom} / ${r.xa}`, r => r.gom == null ? null : r.gom - r.xa, 0, 'Số phiên tăng và số phiên giảm có khối lượng lớn hơn hôm trước, trong 25 phiên'],
  vwap: ['So giá vốn 20', 98, r => r.vwap ? ret(r.price / r.vwap - 1) : '', r => r.vwap ? r.price / r.vwap : null, 0, 'Giá so với giá vốn trung bình của người mua trong 20 phiên'],
  mini: ['12 phiên', 112, candle, r => r.r5],
  found: ['Mẫu nến phiên vừa đóng', 0, r => r.found?.length ? html`<span title="${r.found.map(k => names[k]?.[0]).join(', ')}">${r.found.map(k => names[k]?.[0]).join(', ')}</span>` : '', r => r.found?.length ? r.side || .5 : null, 1],
  nen: ['Điểm nến', 96, r => r.nen ? html`<span class="gauge"><i style="width:${r.nen}%"></i></span><span class="two-digit">${r.nen}</span>` : '', r => r.nen, 0, 'Thang 1 đến 100: hình 5 cây nến, khối lượng, dòng tiền và vị trí giá so với mọi mã'],
  ml: ['Học máy', 84, r => r.ml ? `${num(r.ml)}/${num(r.mln)}` : '', r => r.ml ? -r.ml : null, 0, 'Thứ hạng của bot học máy cho 20 phiên tới'],
  rule: ['Quy tắc', 74, r => r.rule == null ? '' : signed(r.rule), r => r.rule, 0, 'Điểm của quy tắc kỹ thuật, từ 50 là nghiêng mua, từ −20 trở xuống là nghiêng bán'],
  rsi: ['RSI', 52, r => r.rsi == null ? '' : num(r.rsi), r => r.rsi],
  cprice: ['Giá', 120, r => html`<span class="${r.st}">${price(r.price)}</span>`, r => r.price],
  chigh: ['Cao 24 giờ', 120, r => price(r.h), r => r.h],
  clow: ['Thấp 24 giờ', 120, r => price(r.l), r => r.l],
  usdt: ['Giá trị 24 giờ', 120, r => `${num(r.val / 1e6, 1)} triệu`, r => r.val, 0, 'USDT'],
}
// cột theo từng kiểu xem, cột đứng sau bị bỏ trước khi màn hình hẹp
const SETS = {
  gia: ['s', 'name', 'price', 'ch', 'ray', 'val', 'vr', 'r5', 'r20', 'r60', 'vol', 'r250', 'top', 'high', 'low'],
  suc: ['s', 'price', 'ch', 'net', 'val', 'vr', 'foreign', 'f20', 'vwap', 'wait', 'cmf', 'mfi', 'acc', 'name'],
  nen: ['s', 'price', 'ch', 'mini', 'found', 'nen', 'ml', 'rule', 'val', 'r20', 'rsi', 'vr'],
  crypto: ['s', 'name', 'cprice', 'ch', 'usdt', 'chigh', 'clow'],
}
const PLACE = { gia: ['s', 'name', 'ray', 'price', 'ch', 'high', 'low', 'vol', 'val', 'vr', 'r5', 'r20', 'r60', 'r250', 'top'], suc: ['s', 'name', 'price', 'ch', 'val', 'vr', 'net', 'wait', 'foreign', 'f20', 'vwap', 'cmf', 'mfi', 'acc'], nen: ['s', 'price', 'ch', 'val', 'vr', 'mini', 'found', 'nen', 'ml', 'rule', 'rsi', 'r20'], crypto: SETS.crypto }
let names = {}

export const board = {
  rows: [], list: [], stat: null, v: '', view: old.view ?? 'gia', ...START, liq: old.liq ?? 0, timer: 0, d: null, m: null, at: new Map(), due: 0, ranked: 0,
  /** Đổi thị trường thì bỏ hết số liệu cũ, còn chỗ đang xem thì cất lại rồi lấy của thị trường mới. */
  reset() {
    if (this.m === S.m) return
    if (this.m) this.stash()
    this.m = S.m
    this.stat = null; this.v = ''; this.rows = []; this.list = []; this.at = new Map()
    Object.assign(this, spot[S.m])
    if (this.sort && !COL[this.sort[0]]) this.sort = null
  },
  stash() { for (const k in START) spot[this.m][k] = this[k] },
  /** Các dòng đang có giá chạy trực tiếp, trang khác lấy dùng được ngay. */
  live() { return this.m === S.m && this.rows.length > 0 && (S.view === 'bang-gia' || S.view === 'bang-dien' || (S.view === 'danh-muc' && !S.st?.positions.length)) },
  /** Danh sách theo dõi vừa đổi: đánh dấu lại các dòng. */
  marks() { const mine = new Set([...S.st.watch, ...S.st.positions.map(p => p.symbol)]); for (const r of this.rows) r.mine = mine.has(r.s) },
  /** Mở bảng ở đúng một ngành, từ danh sách ngành. */
  only(group) { Object.assign(this, START, { group, view: 'gia' }); this.save() },
  async show(el) {
    this.reset()
    el.innerHTML = html`<h1 class="hide">Bảng giá</h1><section class="cell row board-summary" data-sum><p class="sub busy">Đang lấy giá mọi mã</p></section><section class="cell row screener board-tools" data-tools></section><div data-body></div>`
    this.onscroll = () => this.window()
    addEventListener('scroll', this.onscroll, { passive: true })
    this.watcher = new ResizeObserver(() => { if (this.wide !== $('#main').clientWidth) this.paintBody(true) })
    this.watcher.observe($('#main'))
    if (this.rows.length && this.d) { this.marks(); this.draw() }      // vừa rời đi rồi quay lại thì có ngay, số mới tới sau
    await Promise.all([this.load(), tabs.pull().then(() => { if (S.view === 'bang-gia' && this.rows.length) this.again() })])
  },
  hide() { this.save(); clearTimeout(this.timer); clearTimeout(this.due); this.due = 0; removeEventListener('scroll', this.onscroll); this.watcher?.disconnect() },
  /** Mua, bán, theo dõi từ thẻ mã hay danh sách ngành: chỉ sửa chỗ đổi, không vẽ lại cả trang. */
  saved() { this.marks(); this.tools(); if (tabs.members(this.tab())) this.pick(); this.from = -1; this.shown() === 'ban-do' ? this.paintBody() : this.window(); zone.again() },
  paint() {},
  async load() {
    clearTimeout(this.timer)
    const m = S.m, d = await api('board', { q: { v: this.v } })
    if (S.m !== m || S.view !== 'bang-gia') return
    this.take(d)
    this.draw()
    zone.again()
    const wait = d.busy ? 2500 : !Object.keys(d.live).length ? 20_000 : feed.on === 'live' ? 120_000 : m === 'crypto' || d.session === 'open' ? 20_000 : 180_000
    this.timer = setTimeout(() => this.load().catch(() => { this.timer = setTimeout(() => this.load().catch(() => {}), 20_000) }), document.hidden ? 60_000 : wait)
  },
  take(d) {
    this.d = d
    if (d.static) { this.stat = d.static; names = d.static.names ?? names; this.v = d.v }
    this.merge()
  },
  /** Ghép phần tĩnh (lịch sử, điểm) với giá mới. */
  merge() {
    const d = this.d, st = this.stat, mine = new Set([...S.st.watch, ...S.st.positions.map(p => p.symbol)]), L = d.live
    if (this.m === 'crypto') this.rows = Object.entries(L).map(([s, v]) => { const r = this.fill({ s, name: d.names[s] ?? '' }, v); r.key_ = fold(s + ' ' + r.name); r.mine = mine.has(s); return r })
    else {
      const ml = st.ml ?? {}, cols = st.cols.map(k => k === 'floor' ? 'ex' : k)
      this.rows = Object.keys({ ...st.rows, ...L }).map(s => {
        const r = { s, name: '', ex: '', group: '' }, v = st.rows[s]
        if (v) for (let i = 0; i < cols.length; i++) r[cols[i]] = v[i]
        if (!L[s]) { r.price = r.ref = r.last; r.vol = 0; r.val = 0 }
        this.fill(r, L[s])
        r.side = (r.found ?? []).reduce((a, k) => a + (names[k]?.[1] ?? 0), 0)
        r.ml = ml[s]
        r.mln = st.mln
        r.mine = mine.has(s)
        r.key_ = fold(`${s} ${r.name}`)
        return r
      }).filter(r => r.price)
    }
    this.at = new Map(this.rows.map(r => [r.s, r]))
  },
  /** Đặt giá mới vào một dòng rồi tính lại các số suy ra từ giá. */
  fill(r, v) {
    const cols = this.d.cols
    if (v) for (let i = 0; i < cols.length; i++) r[cols[i]] = v[i]
    r.ch = r.ref ? r.price / r.ref - 1 : 0
    if (this.m === 'crypto') { r.st = dir(r.ch); return r }
    const both = (r.buy ?? 0) + (r.sell ?? 0)
    r.net = both > 0 ? (r.buy - r.sell) / both : null
    r.vr = r.vol20 > 0 && r.vol ? r.vol / r.vol20 : null
    r.st = !r.vol ? 'none' : r.ceil && r.price >= r.ceil - 1e-6 ? 'ceil' : r.floor && r.price <= r.floor + 1e-6 ? 'floor' : Math.abs(r.price - r.ref) < 1e-9 ? 'ref' : r.price > r.ref ? 'up' : 'down'
    return r
  },
  /** Giá trực tiếp: sửa số ngay trên dòng đang thấy, còn thứ tự và dải tóm tắt thì tính lại thưa hơn để dòng khỏi nhảy lung tung. */
  tick(d) {
    if (!d.q || !this.d || !this.rows.length) return
    for (const s in d.q) { const r = this.at.get(s); if (r) this.fill(r, d.q[s]) }
    if (S.st.session === 'open') this.d.live_day = S.st.now.slice(0, 10)      // ngoài giờ vẫn có lúc nhận lại giá phiên trước, không được gọi đó là phiên hôm nay
    zone.tick()
    if (this.shown() !== 'ban-do') { this.from = -1; this.window() }
    this.due ||= setTimeout(() => {
      this.due = 0
      if (S.view !== 'bang-gia') return
      this.summary()
      this.tools()
      if (Date.now() - this.ranked > 6000 && !$('.board')?.matches(':active')) { this.pick(); if (this.shown() === 'ban-do') this.paintBody(); else { this.from = -1; this.window() } }
    }, 1500)
  },
  /** Ô tìm và trạng thái giá chỉ nhớ khi phần mềm còn mở, hôm sau mở lại mà bảng thiếu mã thì dễ tưởng nhầm. */
  save() { if (!this.m) return; this.stash(); const keep = m => ({ ...spot[m], find: '', state: '' }); save('board', { view: this.view, liq: this.liq, vn: keep('vn'), crypto: keep('crypto') }) },
  tab() { return tabs.find(this.filter) },
  draw() {
    this.summary()
    this.tools()
    this.pick()
    this.paintBody()
  },
  // ----- dải tóm tắt -----
  summary() {
    const el = $('[data-sum]'), d = this.d, rows = this.rows.filter(r => !this.floor || r.ex === this.floor)
    if (this.m === 'crypto') {
      const up = rows.filter(r => r.ch > 0).length
      return void slot(el, d.error ? html`<p class="err">${d.error}</p>` : html`<div class="bar"><h2>${num(rows.length)} cặp USDT trên Binance</h2><span class="sub">${num(up)} cặp tăng, ${num(rows.length - up)} cặp giảm trong 24 giờ qua</span></div>`)
    }
    const n = Object.fromEntries(STATES.map(([k]) => [k, rows.filter(r => r.st === k).length])), total = rows.length - n.none, val = rows.reduce((a, r) => a + (r.val || 0), 0)
    const buy = rows.reduce((a, r) => a + (r.buy || 0) * r.price, 0), sell = rows.reduce((a, r) => a + (r.sell || 0) * r.price, 0), f = rows.reduce((a, r) => a + (r.foreign || 0), 0), share = buy + sell > 0 ? buy / (buy + sell) : null
    if (!rows.length && !this.floor) return void slot(el, html`<div class="bar"><h2>Bảng giá</h2><span class="sub ${d.busy ? 'busy' : ''}">${d.busy ? d.step : d.error ?? 'Đang lấy giá mọi mã'}</span></div>`)
    slot(el, html`<div class="bar"><h2>Bảng giá <span class="sub">${num(rows.length)} mã${this.floor ? ` trên ${this.floor === 'UPCOM' ? 'UPCoM' : this.floor}` : ''}</span></h2>${d.busy ? html`<span class="sub busy">${d.step}</span>` : d.error ? html`<span class="sub">${d.error}</span>` : ''}
        <span class="sub end">${d.source ? `Giá ${S.st.session === 'open' ? feed.on === 'live' ? 'trực tiếp' : 'đang cập nhật' : `phiên ${dmy(d.live_day)}`}, nguồn ${S.st.session === 'open' && feed.on === 'live' ? 'VPS' : d.source}` : 'Chưa lấy được giá'}</span></div>
      <div class="breadth" role="group" aria-label="Lọc theo trạng thái giá">${STATES.map(([k, v]) => html`<button type="button" class="${k}" style="flex-grow:${Math.max(n[k], 1)}" data-state="${k}" aria-pressed="${this.state === k ? 'true' : 'false'}" ${n[k] ? '' : html`disabled`}><b>${num(n[k])}</b> ${v}</button>`)}</div>
      <dl class="kpis"><div><dt>Giá trị khớp lệnh</dt><dd>${num(val)} tỷ</dd></div>
        <div><dt>Tăng / giảm</dt><dd>${num((n.ceil + n.up) / Math.max(1, n.floor + n.down), 2)}</dd></div>
        ${share != null ? html`<div><dt>Mua chủ động</dt><dd>${pct(share, 0)}</dd></div>` : ''}
        <div><dt>Khối ngoại</dt><dd class="${dir(f)}">${signed(f, Math.abs(f) >= 100 ? 0 : 1)} tỷ</dd></div>
        <div><dt>Có giao dịch</dt><dd>${num(total)} mã</dd></div></dl>`)
  },
  // ----- thanh lọc -----
  tools() {
    const el = $('[data-tools]'), vn = this.m === 'vn'
    if (!el.firstElementChild) {
      el.innerHTML = html`<div class="bar" data-bar></div><div class="tab-strip"><div class="tags chips" data-chips role="group" aria-label="Tab bảng giá"></div><button type="button" class="quiet" data-tabs title="Thêm, sửa, ẩn, đổi chỗ các tab">${icon('edit')} Sửa tab</button></div><div class="bar own-list" data-own hidden></div><p class="note" data-note hidden></p>`
      const bar = $('[data-bar]', el)
      bar.innerHTML = html`<span data-views></span><input name="sym" type="search" placeholder="${vn ? 'Tìm mã hoặc tên công ty' : 'Tìm đồng'}" aria-label="${vn ? 'Tìm mã hoặc tên công ty' : 'Tìm đồng'}" value="${this.find}" spellcheck="false" autocomplete="off">
        ${vn ? html`<button type="button" class="filters-toggle" aria-controls="price-filters" aria-expanded="${this.filtersOpen ? 'true' : 'false'}">${icon('filter')} Bộ lọc <span></span></button><div class="bar" id="price-filters"><span data-ex></span><select name="group" aria-label="Ngành"></select><select name="liq" aria-label="Mức giao dịch">${LIQ.map(([k, v]) => html`<option value="${k}" ${this.liq === k ? html`selected` : ''}>${v}</option>`)}</select></div>` : ''}`
      $('[name=sym]', bar).oninput = e => { this.find = e.target.value; this.again() }
      if (vn) {
        const toggle = $('.filters-toggle', bar)
        toggle.onclick = () => {
          this.filtersOpen = !this.filtersOpen
          toggle.setAttribute('aria-expanded', this.filtersOpen)
        }
        $('[name=group]', bar).onchange = e => { this.group = e.target.value; this.again() }
        $('[name=liq]', bar).onchange = e => { this.liq = +e.target.value; this.save(); this.again() }
      }
    }
    if (vn) {
      const count = [this.group, this.floor, this.liq].filter(Boolean).length
      $('.filters-toggle span', el).textContent = count ? `(${count})` : ''
      const groups = [...new Set(this.rows.map(r => r.group).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'vi')), pick = $('[name=group]', el)
      slot(pick, html`<option value="">Mọi ngành</option>${groups.map(g => html`<option value="${g}">${g}</option>`)}`)
      if (pick.value !== this.group && (!this.group || groups.includes(this.group))) pick.value = this.group
      const ex = [...new Set(this.rows.map(r => r.ex).filter(Boolean))].sort()
      slot($('[data-ex]', el), ex.length > 1 ? html`<div class="seg" role="group" aria-label="Sàn">${[['', 'Mọi sàn'], ...ex.map(x => [x, x === 'UPCOM' ? 'UPCoM' : x])].map(([k, v]) => html`<button type="button" data-ex="${k}" aria-pressed="${this.floor === k ? 'true' : 'false'}">${v}</button>`)}</div>` : '')
    }
    const views = vn ? VIEWS : [['gia', 'Giá'], ['ban-do', 'Bản đồ']]
    slot($('[data-views]', el), html`<div class="seg" role="group" aria-label="Kiểu xem">${views.map(([k, v]) => html`<button type="button" data-view-as="${k}" aria-pressed="${this.shown() === k ? 'true' : 'false'}">${v}</button>`)}</div>`)
    const pool = this.pool(), t = this.tab(), list = tabs.members(t)
    if (tabs.ready()) this.filter = t.id      // tab đang nhớ đã bị xóa hoặc ẩn thì về Tất cả
    slot($('[data-chips]', el), html`${tabs.shown().map(x => { const n = x.id === 'all' ? pool.length : pool.filter(tabs.rule(x)).length, empty = !n && t.id !== x.id && !tabs.members(x); return html`<button type="button" data-filter="${x.id}" aria-pressed="${t.id === x.id ? 'true' : 'false'}" ${empty ? html`disabled` : ''}>${x.name} <span class="sub">${num(n)}</span></button>` })}`)
    // Hiện tab đã lưu trên màn hình hẹp, không làm dịch chuyển trang khi giá cập nhật.
    const chips = $('[data-chips]', el), active = $('[aria-pressed=true]', chips)
    if (active && chips.dataset.selected !== t.id) {
      chips.dataset.selected = t.id
      chips.scrollLeft = active.offsetLeft - (chips.clientWidth - active.offsetWidth) / 2
    }
    const own = $('[data-own]', el), mine = t.kind === 'mine' || t.kind === 'list'
    own.hidden = !list
    if (list && own.dataset.of !== t.id) { own.dataset.of = t.id; own.innerHTML = mine ? html`<form class="adder"><input name="s" placeholder="Thêm mã" aria-label="Thêm mã vào tab này" spellcheck="false"><button class="slim">Thêm</button></form><button type="button" class="slim" data-edit-list>Sửa danh sách</button><span class="sub" data-said></span>` : html`<span class="sub" data-said></span>`; const f = $('.adder', own); if (f) { suggest(f.s); f.onsubmit = e => { e.preventDefault(); this.add(f) } } }
    if (list) slot($('[data-said]', own), t.kind === 'seen' ? list.length ? 'Các mã bạn đã mở xem trong 14 ngày qua, mới xem đứng trước. Quá 14 ngày không mở lại thì tự xóa khỏi máy, trừ mã đã mua bán hoặc đang theo dõi.' : 'Mã nào bạn mở ở trang Phân tích sẽ hiện ở đây trong 14 ngày.' : list.length ? '' : 'Tab này chưa có mã nào.')
    const note = $('[data-note]', el), text = t.edited || t.own || t.kind ? '' : this.stat?.notes?.[t.note ?? t.id] ?? ''
    note.hidden = !text
    slot(note, text)
  },
  /** Thêm nhanh vào tab đang mở, không cần mở hộp sửa. */
  add(f) {
    return attempt(async () => {
      const t = this.tab(), list = t.kind === 'mine' ? S.st.watch : t.list, [got, bad, hit] = await tabs.read(f.s.value.trim()), more = got.filter(s => !list.includes(s))
      if (!got.length && !bad.length) return
      if (more.length) { await tabs.fill(t, [...list, ...more]); this.changed() }
      f.s.value = hit.length ? f.s.value : bad.join(', ')
      toast(bad.length ? tabs.lost(bad, hit) : more.length ? `Đã thêm ${more.map(base).join(', ')} vào ${t.name}.` : `${got.map(base).join(', ')} đã có trong ${t.name}.`)
    })
  },
  /** Tab hoặc danh sách vừa đổi. */
  changed() { if (S.view !== 'bang-gia') return; this.mapped = ''; this.marks(); this.again(); zone.again() },
  option() { return { rows: this.rows, look: s => this.at.get(s), after: () => this.changed(), open: id => { this.filter = id; this.sort = null; this.changed() } } },
  shown() { return this.m === 'crypto' && this.view !== 'ban-do' ? 'gia' : this.view },
  /** Các mã còn lại sau khi tìm, chọn sàn, ngành, mức giao dịch và trạng thái giá. */
  pool() {
    const k = fold(this.find.trim())
    return this.rows.filter(r => (!k || r.s.toLowerCase().startsWith(k) || (k.length > 1 && r.key_.includes(k))) && (this.m === 'crypto' || ((!this.floor || r.ex === this.floor) && (!this.group || r.group === this.group) && (!this.liq || r.val20 >= this.liq) && (!this.state || r.st === this.state))))
  },
  pick() {
    const t = this.tab(), own = tabs.members(t), by = this.sort ?? tabs.order(t), k = this.find.trim().toLowerCase()
    // tab theo danh sách thì đứng đúng thứ tự người dùng xếp, bấm vào tên cột thì mới xếp theo cột
    const place = !by && new Map(own.map((s, i) => [s, i])), [key, way] = by ?? ['', 1], val = by ? COL[key][3] : r => place.get(r.s)
    this.now = [key, way]
    this.ranked = Date.now()
    this.list = this.pool().filter(tabs.rule(t)).map(r => [k && r.s.toLowerCase().startsWith(k) ? 0 : 1, val(r), r]).sort((a, b) => {
      if (k && a[0] !== b[0]) return a[0] - b[0]
      const x = a[1], y = b[1]
      return x == null ? (y == null ? 0 : 1) : y == null ? -1 : typeof x === 'string' ? x.localeCompare(y, 'vi') * way : (x - y) * way || b[2].val - a[2].val
    }).map(x => x[2])
  },
  again() { this.save(); this.tools(); this.pick(); this.paintBody(true) },
  // ----- bảng -----
  columns() {
    const set = this.m === 'crypto' ? 'crypto' : this.shown(), long = this.list.some(r => base(r.s).length > 5) ? 28 : 0, room = $('#main').clientWidth - 24 - long - 44, flex = { name: 150, found: 190 }, out = []
    // Giữ mã, giá, biến động và nút theo dõi trong cùng một hàng trên điện thoại.
    if ($('#main').clientWidth < 570) {
      this.long = 0
      const extra = { gia: 'val', suc: 'net', nen: 'mini' }[set]
      return set === 'crypto' ? ['s', 'cprice', 'ch'] : ['s', 'price', 'ch', ...(room >= 278 ? [extra] : [])]
    }
    let used = 0
    this.long = long
    for (const k of SETS[set]) {
      const w = COL[k][1] || flex[k]
      if (used + w > room && out.length > 3) break
      used += w
      out.push(k)
    }
    return PLACE[set].filter(k => out.includes(k))
  },
  paintBody(fresh = false) {
    const el = $('[data-body]')
    if (!el || !this.d) return
    this.wide = $('#main').clientWidth
    if (this.shown() === 'ban-do') return this.map(el)
    this.cols = this.columns()
    if (!this.list.length) { slot(el, html`<p class="empty sub" role="status">${this.rows.length ? 'Không có mã nào khớp với bộ lọc.' : this.d.error ?? 'Chưa có dữ liệu.'}</p>`); return }
    const flexible = this.flexible = this.wide < 570 || this.cols.some(k => !COL[k][1])
    slot(el, html`<table class="board" aria-label="Bảng giá theo mã" style="--row-height:${ROW}px"><colgroup>${this.cols.map((k, i) => html`<col data-column="${k}" style="${COL[k][1] ? `width:${COL[k][1] + (i ? 0 : 12 + this.long)}px` : ''}">`)}${flexible ? '' : html`<col>`}<col style="width:44px"></colgroup>
      <thead><tr>${this.cols.map(k => html`<th class="${COL[k][4] ? 'l' : ''}" ${this.now[0] === k ? html`aria-sort="${this.now[1] > 0 ? 'ascending' : 'descending'}"` : ''} ${COL[k][5] ? html`title="${COL[k][5]}"` : ''}><button type="button" data-sort="${k}">${COL[k][0]}</button></th>`)}${flexible ? '' : html`<th></th>`}<th><span class="hide">Theo dõi</span></th></tr></thead><tbody></tbody></table>`)
    this.from = -1
    if (fresh) this.back()
    this.window()
  },
  /** Đổi bộ lọc khi đang ở giữa bảng thì quay về đầu bảng. */
  back() { const t = $('.board'); if (t && t.getBoundingClientRect().top < 0) scrollTo(0, scrollY + t.getBoundingClientRect().top - $('#tick').offsetHeight) },
  window() {
    const t = $('.board')
    if (!t) return
    const head = t.tHead.offsetHeight, top = t.getBoundingClientRect().top + head, n = this.list.length, show = Math.ceil(innerHeight / ROW) + 12, from = Math.max(0, Math.min(n - show, Math.floor(-top / ROW) - 6)) & ~1
    if (from === this.from) return
    this.from = from
    const free = this.flexible, to = Math.min(n, from + show + 1), pad = h => h > 0 ? html`<tr class="pad" aria-hidden="true"><td colspan="${this.cols.length + (free ? 0 : 1) + 1}" style="height:${h}px"></td></tr>` : ''
    slot(t.tBodies[0], html`${pad(from * ROW)}${this.list.slice(from, to).map(r => html`<tr data-go="${r.s}" class="${r.vol ? '' : 'idle'}">${this.cols.map(k => html`<td class="${COL[k][4] ? 'l' : ''}" ${k.endsWith('price') ? html`data-px="${r.s}"` : ''}>${COL[k][2](r)}</td>`)}${free ? '' : html`<td></td>`}<td><button type="button" class="icon slim" data-star="${r.s}" aria-pressed="${r.mine ? 'true' : 'false'}" aria-label="${r.mine ? 'Bỏ theo dõi' : 'Theo dõi'} ${base(r.s)}" title="${r.mine ? 'Bỏ theo dõi' : 'Thêm vào Của tôi'}">${icon('theo-doi')}</button></td></tr>`)}${pad((n - to) * ROW)}`)
  },
  // ----- bản đồ -----
  map(el) {
    const vn = this.m === 'vn', rows = this.list.filter(r => alive(r, vn)), W = Math.max(300, $('#main').clientWidth - 2 * (parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--pad')) || 24)), H = Math.max(420, Math.min(900, innerHeight - 190))
    if (!rows.length) return void slot(el, html`<p class="cell sub">Chưa có mã nào khớp lệnh để vẽ.</p>`)
    // đầu phiên cứ vài giây lại có mã vừa khớp lệnh đầu tiên: để dành rồi xếp một lượt, kẻo ô nhảy chỗ ngay dưới con chuột. Danh sách tự chọn thì thêm bớt là xếp lại liền
    const key = [this.m, W, H, this.filter, this.group, this.floor, this.liq, this.state, this.find, tabs.members(this.tab())?.join('|')].join(), age = Date.now() - this.mapAt
    if (this.mapped !== key || age > 60_000 || (this.mapN !== rows.length && age > 20_000)) { this.plan = arrange(rows, W, H, vn, W < 600 ? 760 : 900); this.mapped = key; this.mapN = rows.length; this.mapAt = Date.now() } else { const at = this.at; for (const t of this.plan.tiles) t[0] = at.get(t[0].s) ?? t[0] }
    slot(el, html`<div class="cell"><div class="bar" style="margin-bottom:10px"><p class="sub">Mỗi ô là một mã, to theo giá trị giao dịch, đậm theo mức đổi giá. Rê chuột để xem, chuột phải để mua, bán, đặt cảnh báo. ${vn ? 'Bấm tên ngành để xem mọi mã của ngành đó.' : 'Bấm ô có dấu cộng để xem mọi coin.'}</p><a class="button slim end" href="#bang-dien">Mở toàn màn hình</a></div>${heat(this.plan, true, s => this.at.get(s))}</div>`)
  },
  click(e) {
    const t = e.target.closest('button'), x = t?.dataset
    if (!t) return
    if (x.sort) { const [k, way] = this.now; this.sort = [x.sort, k === x.sort ? -way : ['s', 'name'].includes(x.sort) ? 1 : -1]; this.save(); this.pick(); this.paintBody(true) }
    if (x.filter) { this.filter = this.filter === x.filter ? 'all' : x.filter; this.sort = null; this.again() }
    if (x.state) { this.state = this.state === x.state ? '' : x.state; this.summary(); this.again() }
    if (x.ex !== undefined) { this.floor = x.ex; this.state = ''; this.summary(); this.again() }
    if (x.viewAs) { this.view = x.viewAs; this.sort = null; this.save(); this.again() }
    if ('tabs' in x) tabs.manage(this.option())
    if ('editList' in x) tabs.editList(this.tab(), this.option())
    if (x.star) attempt(async () => {
      const on = !S.st.watch.includes(x.star)
      await api('watch', { body: { symbol: x.star, on } })
      S.st.watch = on ? [...S.st.watch, x.star] : S.st.watch.filter(s => s !== x.star)
      this.saved()
      toast(on ? `Đã thêm ${base(x.star)} vào Của tôi.` : `Đã bỏ ${base(x.star)} khỏi Của tôi.`)
    })
  },
}
document.addEventListener('click', e => { const r = e.target.closest?.('tr[data-go]'); if (r && !e.target.closest('a,button') && !getSelection().toString()) location.hash = `phan-tich/${r.dataset.go}` })
