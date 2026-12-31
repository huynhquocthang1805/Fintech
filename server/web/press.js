// Phần Sức mua bán và nến ở trang Phân tích: phiên này bên nào chủ động, nhiều phiên qua tiền vào hay ra, nến nói gì.
import { $, S, api, base, dir, dmy, html, lean, num, pct, price, short, signed, slot, spct, tone } from './lib.js'
import { dayChart } from './charts.js'
import { feed } from './live.js'

const beside = x => Math.abs(x) < .0005 ? 'ngang thị trường' : html`<span class="${dir(x)}">${x > 0 ? 'hơn' : 'kém'} ${pct(Math.abs(x))}</span>`
const STATE = { 'Đã xác nhận': 'Đã xác nhận', 'Đã hỏng': 'Đã hỏng', '': 'Đang chờ' }

export class Press {
  constructor(el, symbol, seen) { this.el = el; this.symbol = symbol; this.seen = seen; this.timer = 0; this.chart = null }
  stop() { clearTimeout(this.timer); this.chart?.destroy(); this.chart = null }
  async load() {
    clearTimeout(this.timer)
    if (!this.d) this.el.innerHTML = html`<div class="cell"><h2>Sức mua bán và nến</h2><p class="sub busy" style="margin-top:6px">Đang lấy từng lần khớp lệnh, sổ lệnh và khối ngoại</p></div>`
    const d = await api('pressure', { q: { symbol: this.symbol } }).catch(e => ({ error: e.message }))
    if (!this.el.isConnected) return
    if (d.error) { if (!this.d) slot(this.el, html`<div class="cell"><h2>Sức mua bán và nến</h2><p class="sub" style="margin-top:6px">${d.error}</p></div>`); this.timer = setTimeout(() => this.load(), 30_000); return }
    this.d = d
    this.draw()
    this.seen?.(d.profile)
    const open = S.m === 'crypto' || S.st?.session === 'open'
    if (open) this.timer = setTimeout(() => this.el.isConnected && this.load(), document.hidden ? 120_000 : 15_000)
  }
  /** Sổ lệnh ba giá và các lệnh vừa khớp, chạy theo từng gói giá trực tiếp. */
  flow() {
    const el = $('[data-flow]', this.el), d = this.d
    if (!el || !d) return
    const old = d.ticks?.tape ?? [], fresh = feed.tape.slice().reverse(), top = old[0]?.[0] ?? '', seen = new Set(old.map(String))
    const tape = [...fresh.filter(x => x[0] >= top && !seen.has(String(x))), ...old].slice(0, 9), q = S.st.quotes[this.symbol], book = S.st.session === 'closed' ? null : feed.book, has = book && (book.B?.length || book.S?.length)
    if (d.market !== 'vn' || (!has && !tape.length)) { slot(el, ''); return }
    const color = p => typeof p === 'number' ? tone({ ...q, price: p }) : '', big = has ? Math.max(...[...book.B, ...book.S].map(x => x[1]), 1) : 1, row = (x, side) => x ? html`<span class="lot ${side}"><i style="width:${x[1] / big * 100}%"></i><span>${num(x[1])}</span></span>` : html`<span class="lot"></span>`, px = x => html`<b class="${x ? color(x[0]) : ''}">${x ? typeof x[0] === 'number' ? price(x[0]) : x[0] : ''}</b>`
    slot(el, html`<div class="split half press"><div class="cell"><h3>Sổ lệnh</h3>${has ? html`<div class="depth"><span class="sub">Chờ mua</span><span class="sub">Giá mua</span><span class="sub">Giá bán</span><span class="sub">Chờ bán</span>${[0, 1, 2].map(i => html`${row(book.B[i], 'up')}${px(book.B[i])}${px(book.S[i])}${row(book.S[i], 'down')}`)}</div>`
      : html`<p class="sub" style="margin-top:4px">${S.st.session === 'open' ? 'Đang chờ sổ lệnh từ sàn.' : 'Sổ lệnh chỉ có trong phiên.'}</p>`}</div>
      <div class="cell"><h3>Lệnh vừa khớp</h3>${tape.length ? html`<table class="cmp tight tape"><tbody>${tape.map(x => { const v = x[1] * x[2] / 1e6; return html`<tr><td>${x[0]}</td><td class="${color(x[1])}">${price(x[1])}</td><td>${num(x[2])}</td><td class="${x[3] === 'B' ? 'up' : x[3] === 'S' ? 'down' : ''}">${x[3] === 'B' ? 'mua chủ động' : x[3] === 'S' ? 'bán chủ động' : 'khớp định kỳ'}</td><td>${v >= 1 ? html`<b>${num(v, 1)} tỷ</b>` : ''}</td></tr>` })}</tbody></table>` : html`<p class="sub" style="margin-top:4px">Chưa có lệnh nào khớp.</p>`}</div></div>`)
  }
  draw() {
    const d = this.d, v = d.verdict, vn = d.market === 'vn'
    if (!$('[data-now]', this.el)) this.el.innerHTML = html`<div class="cell" data-head style="padding-bottom:14px"></div><div data-flow></div><div class="split half press"><div class="cell"><div data-now></div><div data-day hidden><div class="legend" data-day-legend style="margin-top:14px"></div><div class="chart short" data-day-chart></div></div><div data-size></div></div><div class="cell" data-candles></div></div><div data-days></div>`
    slot($('[data-head]', this.el), html`<h2>Sức mua bán và nến</h2>${v ? html`<p class="big ${{ buy: 'up', sell: 'down' }[v.key] ?? ''}" style="margin-top:4px">${v.title}</p><p style="margin-top:2px">${v.text} Đây là mô tả lúc này, không phải dự báo.</p>` : html`<p class="sub" style="margin-top:6px">Chưa đủ dữ liệu để đọc sức mua bán của mã này.</p>`}`)
    this.flow()
    slot($('[data-now]', this.el), now(d))
    slot($('[data-size]', this.el), sizes(d))
    slot($('[data-candles]', this.el), candles(d))
    this.zoom()
    slot($('[data-days]', this.el), days(d, vn))
    this.day()
  }
  /** Phóng to các cây nến cuối. Trỏ vào cây nào thì đọc cây đó. */
  zoom() {
    const b = this.d.last, box = $('[data-zoom]', this.el)
    if (!b || !box) return
    const W = box.clientWidth || 420, H = 178, P = 118, n = b.c.length, step = W / n, w = Math.min(22, step * .62), lo = Math.min(...b.l), hi = Math.max(...b.h), top = Math.max(...b.r, 1.5)
    const Y = v => 8 + (hi - v) / (hi - lo || 1) * (P - 16), X = i => i * step + step / 2, f = this.d.candles?.found.find(x => x.side) ?? this.d.candles?.found[0], end = f ? b.d.indexOf(f.day) : -1
    const mark = end >= 0 ? (() => { const a = Math.max(0, end - Math.min(f.n, 5) + 1), y = Y(Math.min(...b.l.slice(a, end + 1))) + 7, left = X(a) - step * .46, right = X(end) + step * .46; return `<path class="hook" d="M${left} ${y - 4}V${y}H${right}V${y - 4}"/>` })() : ''
    box.innerHTML = html`<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="${n} cây nến gần nhất">${b.c.map((c, i) => { const o = b.o[i], up = c >= o, y = Y(Math.max(o, c)), tall = Math.max(1.5, Math.abs(Y(o) - Y(c))), x = X(i), v = b.r[i] / top * 34; return html`<g class="${up ? 'up' : 'down'}"><path d="M${x} ${Y(b.h[i])}V${y}M${x} ${y + tall}V${Y(b.l[i])}"/><rect x="${x - w / 2}" y="${y}" width="${w}" height="${tall}"/><rect class="v" x="${x - w / 2}" y="${H - 18 - v}" width="${w}" height="${v}"/></g>` })}${html([mark])}
      ${[0, Math.floor(n / 2), n - 1].map(i => html`<text x="${X(i)}" y="${H - 3}" text-anchor="${i ? i === n - 1 ? 'end' : 'middle' : 'start'}" dx="${i ? i === n - 1 ? step / 2 : 0 : -step / 2}">${dmy(b.d[i]).slice(0, 5)}</text>`)}</svg><p class="legend" data-read></p>`
    const read = i => { const h = b.h[i], l = b.l[i], c = b.c[i], at = h > l ? (c - l) / (h - l) : .5, was = b.c[i - 1], run = b.open && i === n - 1; slot($('[data-read]', box), html`<span>${dmy(b.d[i]).slice(0, 5)}${run ? ', đang chạy' : ''}</span><span>${run ? 'Giá' : 'Đóng cửa'} <b>${price(c)}</b>${was ? html` <b class="${dir(c - was)}">${spct(c / was - 1)}</b>` : ''}</span><span>${h === l ? 'cả phiên một giá' : `${at >= .67 ? 'gần giá cao nhất' : at <= .33 ? 'gần giá thấp nhất' : 'ở giữa biên độ'}${run ? '' : at >= .67 ? ', bên mua giữ được cuối phiên' : at <= .33 ? ', bên bán giữ được cuối phiên' : ', chưa bên nào giữ được'}`}</span><span>Khối lượng <b>${num(b.r[i], 1)} lần</b> trung bình</span>`) }
    read(n - 1)
    const svg = $('svg', box)
    svg.onpointermove = e => { const r = svg.getBoundingClientRect(); read(Math.max(0, Math.min(n - 1, Math.floor((e.clientX - r.left) / r.width * n)))) }
    svg.onpointerleave = () => read(n - 1)
  }
  day() {
    const t = this.d.ticks, box = $('[data-day]', this.el), key = t && `${t.t.length}.${t.net.at(-1)}.${document.documentElement.dataset.theme}.${matchMedia('(prefers-color-scheme:dark)').matches}`
    box.hidden = !t || t.t.length < 3
    if (box.hidden || key === this.key) return
    this.key = key
    this.chart?.destroy()
    this.chart = dayChart($('[data-day-chart]', box), $('[data-day-legend]', box), t)
  }
}

function now(d) {
  const n = d.now, vn = d.market === 'vn', z = d.profile
  const place = z ? html`<p style="margin-top:12px">Giao dịch nhiều nhất quanh <b class="nowrap">${price(z.poc)}</b>. 70% khối lượng ${z.days} phiên nằm trong <b class="nowrap">${price(z.va[0])} đến ${price(z.va[1])}</b>, giá đang ở ${d.price > z.va[1] ? 'trên' : d.price < z.va[0] ? 'dưới' : 'trong'} vùng này.</p>` : ''
  if (!n) return html`<h3>${vn ? 'Phiên gần nhất' : '24 giờ qua'}</h3><p class="sub" style="margin-top:4px">${vn ? 'Phiên này chưa khớp lệnh nào, hoặc nguồn giá chưa trả lời.' : 'Chưa lấy được số liệu.'}</p>${place}`
  const head = `Mua bán chủ động ${vn ? n.day && S.st?.session === 'open' && n.day === S.st.now.slice(0, 10) ? 'phiên này' : `phiên ${dmy(n.day).slice(0, 5)}` : '24 giờ qua'}`
  if (n.net == null) return html`<h3>${head}</h3><p class="sub" style="margin-top:4px">Nguồn dự phòng không có số mua bán chủ động.</p>${place}`
  const share = (1 + n.net) / 2, [a, , c] = n.band, amount = x => vn ? short(x) : `${num(x, x < 10 ? 2 : 0)} ${base(d.symbol)}`
  return html`<h3>${head}</h3><div class="tug" role="img" aria-label="Mua chủ động ${pct(share, 0)}, bán chủ động ${pct(1 - share, 0)}"><span class="up" style="width:${share * 100}%"></span><span class="down" style="width:${(1 - share) * 100}%"></span><i style="left:${a * 100}%;width:${(c - a) * 100}%"></i></div>
    <div class="ends wide"><span>Mua <b class="up">${pct(share, 0)}</b>, ${amount(n.buy)}</span><span>Bán <b class="down">${pct(1 - share, 0)}</b>, ${amount(n.sell)}</span></div>
    <p style="margin-top:10px">Phần mua ${{ 'trong khoảng': 'nằm trong khoảng', 'cao hơn hẳn': 'cao hơn hẳn mức', 'thấp hơn hẳn': 'thấp hơn hẳn mức' }[n.level] ?? n.level + ' mức'} thường ngày, ${pct(a, 0)} đến ${pct(c, 0)} (vạch dưới thanh).${n.case ? html` ${n.case.text}` : ''}</p>
    <dl class="kpis">${n.bid || n.ask ? html`<div><dt>${vn ? 'Chờ mua, chờ bán ở 3 giá tốt nhất' : 'Chờ mua, chờ bán trong 1% quanh giá'}</dt><dd>${n.bid && n.ask ? `${short(n.bid)} và ${short(n.ask)}` : n.bid ? html`<span class="ceil">Chỉ còn bên mua</span>` : html`<span class="floor">Chỉ còn bên bán</span>`}</dd></div>` : ''}
      ${n.foreign != null ? html`<div><dt>Khối ngoại</dt><dd class="${dir(n.foreign)}">${signed(n.foreign, Math.abs(n.foreign) >= 100 ? 0 : 1)} tỷ</dd></div>` : ''}
      ${d.pace ? html`<div><dt>Khối lượng so với cùng giờ</dt><dd>${num(d.pace.ratio, 1)} lần<small>tới ${d.pace.at}, ${d.pace.days} phiên trước</small></dd></div>` : ''}</dl>${place}`
}

function sizes(d) {
  const s = d.ticks?.size
  if (!s?.some(x => x.nb + x.ns)) return ''
  const top = Math.max(...s.map(x => Math.abs(x.buy - x.sell)), .01)
  return html`<h3 style="margin-top:16px">Theo cỡ lệnh</h3><table class="cmp tight"><thead><tr><th>Mỗi lệnh</th><th>Mua</th><th>Bán</th><th>Mua trừ bán</th></tr></thead><tbody>${s.map(x => html`<tr><td>${x.name}</td><td>${num(x.buy, 1)} tỷ</td><td>${num(x.sell, 1)} tỷ</td><td><span class="score">${lean(x.buy - x.sell, top)}<span class="${dir(x.buy - x.sell)}">${signed(x.buy - x.sell, 1)}</span></span></td></tr>`)}</tbody></table>
    <p class="sub">Các lần khớp cùng giây, cùng bên được gộp thành một lệnh. Quỹ lớn thường chia nhỏ lệnh nên lệnh nhỏ chưa chắc là nhà đầu tư nhỏ.</p>`
}

function candles(d) {
  const c = d.candles
  if (!c) return html`<h3>Nến</h3><p class="sub" style="margin-top:4px">Chưa đủ 30 phiên giá để đọc nến.</p>`
  const s = c.score, wait = s?.timing?.wait, good = s?.timing?.good
  return html`${s ? html`<h3>Điểm nến ${num(s.rank)} trên 100</h3>
      <div class="meter" role="img" aria-label="Cao hơn ${num(s.rank)}% số mã"><i style="left:${s.rank}%"></i></div><div class="ends"><span>Bất lợi</span><span>Thuận lợi</span></div>
      <p style="margin-top:10px">${s.text}</p>${s.timing ? html`<p style="margin-top:6px"><b>${good ? 'Thời điểm thuận.' : wait ? 'Nên chờ thêm.' : 'Xét cả hạng học máy.'}</b> ${s.timing.text}</p>` : ''}
      ${s.why ? html`<details class="fold"><summary>Điều gì kéo điểm lên, xuống</summary><ul class="parts slimmer">${s.why.map(w => html`<li><span>${w.name}</span>${lean(w.value)}</li>`)}</ul>
        <p class="sub">Mô hình cây đọc hình 5 cây nến gần nhất, khối lượng, dòng tiền và vị trí giá, rồi so với các mã khác cùng ngày. Học từ 2008, đo trên từng năm chưa từng thấy. Nếu chỉ mua theo điểm này và bán sau 5 phiên thì trước phí hơn thị trường nhiều, nhưng sau phí lại kém hơn mua rồi giữ. Dùng để chọn lúc vào, đừng dùng để lướt.</p></details>` : ''}` : html`<h3>Điểm nến</h3>`}
    ${c.note ? html`<p class="sub" style="margin-top:4px">${c.note}</p>` : ''}
    <div class="zoom" data-zoom></div>
    <h3 style="margin-top:14px">Mẫu nến trong 5 phiên</h3>
    ${c.found.length ? html`<ul class="shapes">${c.found.map(p => html`<li><div class="bar"><b>${p.name}</b><span class="sub">${dmy(p.day).slice(0, 5)}</span>${p.side ? html`<span class="sub end">${STATE[p.state]}</span>` : ''}</div><p>${p.look} <span class="sub">Sách nói: ${p.book}</span></p>
      ${p.say ? html`<p><b>${p.say}</b></p><p class="sub">${p.stat}</p>` : ''}${p.side && !p.state ? html`<p class="sub">Coi là xác nhận khi ${p.confirm}, coi là hỏng khi ${p.fail}.</p>` : ''}</li>`)}</ul>` : html`<p class="sub" style="margin-top:4px">Không có mẫu nào trong sách khớp với 5 phiên vừa qua.</p>`}`
}

function days(d, vn) {
  if (!d.days.length) return ''
  return html`<div class="cell" style="padding-bottom:4px"><h3>Nhiều phiên qua</h3><p class="sub">Tính tới hết phiên ${dmy(d.day)}. ${vn ? 'Cột cuối là các mã từng ở cùng mức này, 5 phiên sau ra sao so với trung bình thị trường, đo từ 2008.' : ''}</p></div>
    <div class="scroll"><table class="gauges"><thead><tr><th>Thước đo</th><th>Hiện tại</th><th class="l">Nghiêng về</th><th class="l">Nghĩa là gì</th>${vn ? html`<th>5 phiên sau</th>` : ''}</tr></thead><tbody>${d.days.map(r => html`<tr><td>${r.name}<small>${r.sub}</small></td><td>${r.value}</td><td class="l">${lean(r.lean)}</td><td class="l wrap">${r.text}</td>${vn ? html`<td>${r.edge == null ? '' : Math.abs(r.t) >= 2 ? beside(r.edge) : 'không khác rõ'}</td>` : ''}</tr>`)}</tbody></table></div>`
}
