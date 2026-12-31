// Bảng điện toàn màn hình: chỉ số thật to, bản đồ cả thị trường, lệnh lớn vừa khớp. Để ở màn hình phụ và nhìn từ xa.
import { $, S, base, dir, dm, html, icon, load, num, price, roll, save, slot, spct, weekday } from './lib.js'
import { board } from './board.js'
import { Field } from './field.js'
import { rail, sign } from './glyph.js'
import { feed } from './live.js'
import { Session, draw as ridge } from './session.js'
import * as place from './place.js'
import * as zone from './zone.js'

const NAMES = { VNINDEX: 'VN-Index', VN30: 'VN30', HNX: 'HNX', UPCOM: 'UPCoM' }, STATES = [['ceil', 'trần'], ['up', 'tăng'], ['ref', 'đứng'], ['down', 'giảm'], ['floor', 'sàn']]
const root = document.documentElement
const map = new Field({ spot: () => $('[data-map]'), on: () => S.view === 'bang-dien', least: 1500, pad: () => innerWidth > 900 ? 20 : 24, after: () => { wall.right(); wall.crowd() } })
const mouse = matchMedia('(hover:hover) and (pointer:fine)')
export const wall = {
  clock: 0, on: false,
  async show(el) {
    if (!this.on) this.theme = root.dataset.theme
    this.on = true
    root.dataset.theme = 'dark'
    el.innerHTML = html`<h1 class="hide">Bảng điện</h1><div class="wall"><header data-top></header><div class="wall-map" data-map><p class="sub busy" style="padding:30px">Đang lấy giá mọi mã</p></div><aside data-right></aside><footer data-crowd></footer></div>`
    navigator.wakeLock?.request('screen').then(l => { this.lock = l }).catch(() => {})
    document.addEventListener('keydown', this.keys)
    document.addEventListener('fullscreenchange', this.left)
    // nút nào mở vào đây cũng ghi là toàn màn hình nên phủ kín màn hình luôn, trừ khi lần trước người dùng chọn xem trong cửa sổ
    if (mouse.matches && navigator.userActivation?.isActive && !document.fullscreenElement && load('bang-dien', true)) this.fill()
    clearInterval(this.clock)
    this.clock = setInterval(() => this.top(), 1000)
    this.top()
    Session.load()
    await map.open()
  },
  hide() {
    this.on = false
    map.stop()
    clearInterval(this.clock)
    document.removeEventListener('keydown', this.keys)
    document.removeEventListener('fullscreenchange', this.left)
    this.lock?.release().catch(() => {})
    this.theme ? root.dataset.theme = this.theme : delete root.dataset.theme
    navigator.keyboard?.unlock?.()
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
  },
  saved() { board.marks(); zone.again() },
  /** Phủ kín màn hình. Xin giữ phím Esc để Esc đóng danh sách ngành trước, bấm lần nữa mới rời bảng điện. */
  fill() { return root.requestFullscreen?.().then(() => { this.stay = false; return navigator.keyboard?.lock?.(['Escape']) }).catch(() => {}) },
  /** Nút góc phải và phím F: qua lại giữa phủ kín màn hình và nằm trong cửa sổ, vẫn ở bảng điện. */
  full() {
    const out = !!document.fullscreenElement
    save('bang-dien', !out)
    if (!out) return this.fill()
    this.stay = true
    document.exitFullscreen()
  },
  keys: e => {
    if (e.target.closest('input,select,dialog[open]:not(#zone)') || document.querySelector('dialog[open]:not(#zone)')) return
    if (e.key.toLowerCase() === 'f' && !e.ctrlKey) wall.full()
    if (e.key === 'Escape') { e.preventDefault(); wall.close() }
  },
  /** Vừa thoát toàn màn hình. Không phải do nút góc phải thì là muốn thôi xem, về lại trang trước. */
  left: () => {
    if (S.view !== 'bang-dien' || document.fullscreenElement) return
    if (wall.stay) return void (wall.stay = false)
    zone.isOpen() ? zone.shut() : wall.close()
  },
  close() { zone.forget(); place.home() },
  paint() { this.top() },
  resize() { map.draw() },
  tick(d) {
    map.tick(d)
    Session.step()
    if (d.big) this.right()
    if (d.ix) this.top()
  },
  top() {
    const el = $('[data-top]'), st = S.st
    if (!el || !st) return
    const vn = S.m === 'vn', now = new Date(), t = now.toLocaleTimeString('vi-VN', { hour12: false })
    const list = vn ? Object.keys(NAMES).filter(k => feed.ix[k]).map(k => [NAMES[k], feed.ix[k][0], feed.ix[k][1], feed.ix[k][3]]) : ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT'].map(s => { const r = board.at.get(s) ?? st.quotes[s]; return r && [base(s), r.price, r.ref, null] }).filter(Boolean)
    const ss = feed.ss ?? st.session, say = !vn ? 'Chạy cả ngày' : ss === 'open' ? feed.lost ? 'Đang nối lại' : 'Đang giao dịch' : ss === 'break' ? 'Nghỉ trưa' : st.next ? `Mở cửa ${weekday(st.next)} ${dm(st.next)}` : 'Ngoài giờ'
    slot(el, html`<div class="wall-ix">${list.map(([n, p, r, v], i) => html`<div class="${dir(p - r)} ${i ? '' : 'first'}"><small>${n}</small><b>${roll(vn ? num(p, 2) : price(p))}</b><span>${r ? spct(p / r - 1, 2) : ''}${v ? html`<i>${num(v)} tỷ</i>` : ''}</span></div>`)}</div>
      ${Session.d && !Session.d.roll === vn ? html`<div class="wall-day">${ridge(Session.d, 330, 92, true)}</div>` : ''}
      <div class="wall-now"><b>${roll(t)}</b><span class="sub">${say}</span></div>
      <div class="wall-tools"><button class="icon" data-full title="${document.fullscreenElement ? 'Thu về trong cửa sổ (phím F)' : 'Phủ kín màn hình (phím F)'}" aria-label="${document.fullscreenElement ? 'Thu về trong cửa sổ' : 'Phủ kín màn hình'}">${sign(document.fullscreenElement ? 'less' : 'full')}</button><button class="icon" data-leave title="Về ${place.from() || 'trang vừa xem'} (phím Esc)" aria-label="Đóng bảng điện, về ${place.from() || 'trang vừa xem'}">${icon('close')}</button></div>`)
    $('[data-full]', el).onclick = () => this.full()
    $('[data-leave]', el).onclick = () => this.close()
  },
  right() {
    const el = $('[data-right]')
    if (!el) return
    const vn = S.m === 'vn', floor = vn ? 10 : 2e7, rows = board.rows.filter(r => r.val >= floor && r.ch).sort((a, b) => b.ch - a.ch), n = Math.max(3, Math.floor((el.clientHeight - (feed.big.length ? 330 : 40)) / 2 / 31) - 1), row = r => html`<li><a class="sym" href="#phan-tich/${r.s}">${base(r.s)}</a>${rail(r, 110, 14)}<span class="${r.st}">${price(r.price)}</span><span class="${r.st}">${spct(r.ch, 2)}</span></li>`
    slot(el, html`${feed.big.length ? html`<h2>Lệnh lớn vừa khớp</h2><ul class="big-tape">${feed.big.slice(0, 9).map(([t, s, side, px, q, v]) => html`<li id="b-${t}-${s}-${q}"><time>${t}</time><a class="sym" href="#phan-tich/${s}">${s}</a><span class="${side === 'B' ? 'up' : side === 'S' ? 'down' : ''}">${side === 'B' ? 'mua' : side === 'S' ? 'bán' : 'khớp'} ${price(px)}</span><b>${num(v, 1)} tỷ</b></li>`)}</ul>` : ''}
      <h2>Tăng mạnh nhất</h2><ul class="movers ${vn ? '' : 'coin'}">${rows.filter(r => r.ch > 0).slice(0, n).map(row)}</ul><h2>Giảm mạnh nhất</h2><ul class="movers ${vn ? '' : 'coin'}">${rows.filter(r => r.ch < 0).slice(-n).reverse().map(row)}</ul>`)
  },
  crowd() {
    const el = $('[data-crowd]')
    if (!el) return
    const rows = board.rows, vn = S.m === 'vn', n = STATES.map(([k, v]) => [k, v, rows.filter(r => r.st === k).length]).filter(x => x[2] && (vn || x[0] === 'up' || x[0] === 'down')), buy = rows.reduce((a, r) => a + (r.buy || 0) * r.price, 0), sell = rows.reduce((a, r) => a + (r.sell || 0) * r.price, 0)
    slot(el, html`<div class="crowd">${n.map(([k, v, c]) => html`<span class="${k}" style="flex:${c}"><b>${num(c)}</b> ${v}</span>`)}</div>${buy + sell > 0 ? html`<span>Bên mua chủ động <b>${num(buy / (buy + sell) * 100)}%</b></span>` : ''}`)
  },
}
