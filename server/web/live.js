// Đường giá trực tiếp: máy chủ đẩy giá, chỉ số và chuyện vừa xảy ra, trang chỉ sửa đúng những số vừa đổi.
import { $, AWAY, S, SITE, api, dir, dm, html, num, price, save, slot, spct, toast, unit, weekday } from './lib.js'

export const feed = { on: 'off', at: 0, ss: null, ix: {}, world: [], book: null, tape: [], big: [], heard: 0, lost: false }
/** Cửa sổ mini chỉ xem giá, chuyện vừa xảy ra để cửa sổ chính báo. */
export const manner = { quiet: false }
let es = null, key = '', last = 0, version = null, need = { all: false, focus: '' }, act = {}, due = 0

/** Nối các phần của trang vào đường giá: tick khi số đổi, note khi có chuyện, news khi có tin mới, turn khi phiên đổi. */
export const wire = f => { act = f }

/** Trang nói mình cần gì: cả thị trường, hay soi kỹ một mã. Không đổi thì giữ nguyên kết nối. */
export function tune(want = need, force = false) {
  need = { all: !!want.all, focus: want.focus ?? '' }
  const q = new URLSearchParams({ market: S.m, book: S.book, all: need.all && !document.hidden ? 1 : 0, focus: need.focus })
  if (!force && es && key === String(q) && es.readyState !== 2) return
  if (es && key.split('&')[0] !== String(q).split('&')[0]) Object.assign(feed, { ix: S.m === 'vn' ? feed.ix : {}, ss: null })
  key = String(q)
  es?.close()
  Object.assign(feed, { book: null, tape: [], big: [] })
  const m = S.m, my = es = new EventSource(`/api/live?${key}${last ? `&n=${last}` : ''}`)
  my.onmessage = e => { if (es === my && S.m === m) hear(JSON.parse(e.data)) }
  my.onerror = () => { if (es === my && my.readyState === 2) setTimeout(() => es === my && tune(need, true), 3000) }
}

function hear(d) {
  const back = feed.lost
  Object.assign(feed, { heard: Date.now(), lost: false, on: d.on, at: d.at })
  if (d.v) {
    if (version && version !== d.v) return location.reload()      // máy tính vừa nâng cấp phần mềm
    version = d.v
    last = Math.min(last || d.n, d.n)
  }
  const was = feed.ss
  feed.ss = d.ss
  if (d.ix) feed.ix = { ...feed.ix, ...d.ix }
  if (d.book !== undefined) feed.book = d.book
  if (d.big) feed.big = [...d.big.reverse(), ...feed.big].slice(0, 60)
  if (d.tape) feed.tape = [...feed.tape, ...d.tape].slice(-200)
  const st = S.st?.market === S.m ? S.st : null
  if (st) {
    st.session = d.ss
    if (d.q) { for (const s in d.q) st.quotes[s] = { ...st.quotes[s], ...quote(d.q[s]) }; weigh(st) }
    const main = feed.ix.VNINDEX
    if (S.m === 'vn' && main) st.index = { ...st.index, name: 'VN-Index', price: main[0], ref: main[1] }
    else if (S.m === 'crypto' && st.quotes.BTCUSDT && st.index) st.index = { ...st.index, price: st.quotes.BTCUSDT.price, ref: st.quotes.BTCUSDT.ref }
  }
  for (const x of d.notes ?? []) if (x.id > last) { last = x.id; x.level && !manner.quiet ? shout(x) : act.news?.() }
  strip()
  if (d.q || d.book || d.tape || d.ix || d.big) act.tick?.(d)
  if (back || (was && was !== d.ss)) act.turn?.()
}

export const quote = r => S.m === 'vn' ? { price: r[0], ref: r[1], ceil: r[2], floor: r[3], o: r[4] || 0, h: r[5] || 0, l: r[6] || 0, vol: r[7] || 0, traded: !!r[7] } : { price: r[0], ref: r[1], vol: r[7] || 0 }

/** Tính lại giá trị, lãi/lỗ, tỷ trọng của mọi vị thế theo giá đang có. Cùng công thức với máy chủ. */
export function weigh(st) {
  const u = unit(st.market), c = st.conf, sum = { stock: 0, unreal: 0, day: 0, at_risk: 0 }
  for (const p of st.positions) {
    const q = st.quotes[p.symbol]
    if (q?.price) {
      const [n, paid] = p.new ?? [0, 0]
      Object.assign(p, { price: q.price, quote: { ...p.quote, ...q }, value: p.qty * q.price * u })
      p.pnl = p.value - p.cost
      p.ret = p.cost > 0 ? p.pnl / p.cost : 0
      p.day = q.ref ? ((p.qty - n) * (q.price - q.ref) + n * (q.price - paid)) * u : 0
      if (p.stop) { const out = Math.min(p.stop, q.price); p.at_risk = Math.max(0, (q.price - out + out * (c.fee_sell + c.tax_sell) / 100) * p.qty * u) }
    }
    sum.stock += p.value; sum.unreal += p.pnl; sum.day += p.day; sum.at_risk += p.at_risk || 0
  }
  Object.assign(st.summary, sum, { equity: st.summary.cash + sum.stock })
  for (const p of st.positions) p.weight = st.summary.equity > 0 ? p.value / st.summary.equity : 0
}

// ---------- chuyện vừa xảy ra ----------
function shout(x) {
  toast(x.text, x.to && 'Xem', () => visit(x.to), x.level > 1 ? 12 : 7)
  if (window.desktop && x.level > 1) window.desktop.notify(x.text, x.to)
  act.note?.(x)
}
/** Tới đúng thị trường và trang mà thông báo nói tới. */
export function visit(to) {
  const [m, ...page] = to.split('/')
  if (S.m !== m) { S.m = m; save('market', m) }
  location.hash === `#${page.join('/')}` ? dispatchEvent(new HashChangeEvent('hashchange')) : location.hash = page.join('/')
}

// ---------- dải chỉ số trên cùng ----------
const NAMES = { VNINDEX: 'VN-Index', VN30: 'VN30', UPCOM: 'UPCoM', HNX: 'HNX' }
const item = (name, px, ref, d, more, title) => html`<span class="ix" ${title ? html`title="${title}"` : ''}><b>${name}</b> <span class="fig ${dir(px - ref)}" data-px="${name}">${num(px, d)}</span> <span class="fig ${dir(px - ref)}">${ref ? spct(px / ref - 1, 2) : ''}</span>${more ?? ''}</span>`
export function strip() {
  const el = $('#tick')
  if (!el) return
  const st = S.st?.market === S.m ? S.st : null, vn = S.m === 'vn', q = st?.index
  const home = vn ? Object.keys(NAMES).filter(k => feed.ix[k]).map(k => { const x = feed.ix[k]; return item(NAMES[k], x[0], x[1], 2, k === 'VNINDEX' && x[4] + x[5] ? html` <span class="sub"><span class="up">${num(x[4])} tăng</span> <span class="down">${num(x[5])} giảm</span></span>` : '', k === 'VNINDEX' ? `Giá trị khớp lệnh ${num(x[3])} tỷ đồng` : `Giá trị ${num(x[3])} tỷ đồng`) }) : []
  if (!home.length && q) home.push(item(q.name, q.price, q.ref, 2))
  if (!vn && st?.quotes.ETHUSDT) home.push(item('Ethereum', st.quotes.ETHUSDT.price, st.quotes.ETHUSDT.ref, 2))
  slot($('[data-ix]', el), html`${home}<span class="rest">${feed.world.filter(x => x.ref && (vn || x.id !== 'BTC-USD')).map(x => item(x.name, x.price, x.ref, x.d, '', 'Trễ khoảng 10 đến 15 phút'))}</span>`)
  slot($('[data-now]', el), pulse(st))
}
/** Câu nói rõ giá trên màn hình đang mới tới đâu. */
export function pulse(st) {
  const at = feed.at ? new Date(feed.at * 1000).toLocaleTimeString('vi-VN', { hour12: false }) : '', live = t => html`<i class="dot on"></i>${t}`, idle = t => html`<i class="dot"></i>${t}`
  if (feed.lost) return idle(html`<b>${SITE ? 'Mất kết nối với máy chủ' : AWAY ? 'Mất kết nối với máy tính' : 'Mất kết nối với phần mềm'}, đang nối lại</b>`)
  if (S.m === 'crypto') return feed.on === 'live' ? live(`Trực tiếp ${at}`) : feed.on === 'poll' ? live(`Cập nhật vài giây một lần, ${at}`) : idle('Đang nối giá trực tiếp')
  const ss = feed.ss ?? st?.session, next = st?.next
  if (ss === 'break') return idle('Nghỉ trưa, mở lại 13:00')
  if (ss === 'closed') return idle(next ? `Ngoài giờ, mở cửa 9:00 ${next === st.now.slice(0, 10) ? 'hôm nay' : `${weekday(next)} ${dm(next)}`}` : 'Ngoài giờ giao dịch')
  return feed.on === 'live' ? live(`Trực tiếp ${at}`) : live(`Cập nhật mỗi 3 giây${at ? `, ${at}` : ''}`)
}

/** Chỉ số thế giới lấy mỗi phút, chỉ khi có người đang nhìn. */
async function world() {
  if (!document.hidden) { const w = await api('world').catch(() => null); if (w?.length) { feed.world = w; strip() } }
  setTimeout(world, feed.world.length ? 60_000 : 20_000)
}
/** Canh nhịp: quá lâu không nghe gì thì nói rõ là mất kết nối và nối lại. */
function watch() {
  const gone = feed.heard && Date.now() - feed.heard > 20_000
  if (gone && !feed.lost) { feed.lost = true; strip() }
  if (gone && Date.now() - due > 8000) { due = Date.now(); tune(need, true) }
}
export function begin() {
  setInterval(watch, 2500)
  world()
  document.addEventListener('visibilitychange', () => { if (document.hidden) return need.all && tune(); tune(need, Date.now() - feed.heard > 12_000) })
}
