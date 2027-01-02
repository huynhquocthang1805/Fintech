// Lịch lãi lỗ: mỗi phiên một ô màu, đậm theo mức lãi lỗ. Bấm vào một ngày để xem hôm đó làm gì, mã nào kéo lên, kéo xuống.
import { $, $$, S, api, clock, dayName, dir, gain, html, icon, link, money, num, price, qty, slot, spct } from './lib.js'

/** Số tiền viết gọn cho vừa ô: 585k, 1,35tr. */
export function brief(x) {
  const a = Math.abs(x), s = x > 0 ? '+' : x < 0 ? '−' : ''
  if (S.m !== 'vn') return s + num(a, a >= 100 ? 0 : 1)
  return a >= 1e9 ? `${s}${num(a / 1e9, 2)} tỷ` : a >= 9.95e6 ? `${s}${num(a / 1e6, 1)} tr` : a >= 1e6 ? `${s}${num(a / 1e6, 2)} tr` : a >= 1000 ? `${s}${num(a / 1000)}k` : a >= 1 ? `${s}${num(a)}` : '0'
}
const shade = r => r ? Math.round(18 + Math.min(Math.abs(r) / .02, 1) * 82) : 0
const pad = n => String(n).padStart(2, '0')
/** Mỗi tháng thành các tuần, mỗi tuần từ thứ Hai. Cổ phiếu bỏ thứ Bảy, Chủ nhật. */
function weeks(month) {
  const [y, m] = month.split('-').map(Number), n = new Date(y, m, 0).getDate(), cols = S.m === 'vn' ? 5 : 7, out = []
  for (let d = 1; d <= n; d++) {
    const w = (new Date(y, m - 1, d).getDay() + 6) % 7
    if (w >= cols) continue
    if (!out.length || w === 0 || w <= out.at(-1).last) out.push({ days: Array(cols).fill(null), last: -1 })
    out.at(-1).days[w] = `${month}-${pad(d)}`
    out.at(-1).last = w
  }
  return out
}
const step = (month, k) => { const [y, m] = month.split('-').map(Number), d = new Date(y, m - 1 + k, 1); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}` }

export class Calendar {
  constructor(el) { this.el = el; this.d = null; this.year = false; this.pick = null; this.one = null }
  async load() {
    const m = S.m, b = S.book, d = await api('calendar').catch(() => null)
    if (S.m !== m || S.book !== b || !d) return
    this.d = d
    this.at = Object.fromEntries(d.rows.map(r => [r.d, r]))
    this.month ??= (d.rows.at(-1)?.d ?? S.st.now).slice(0, 7)
    this.draw()
    if (!this.pick) { const last = d.rows.findLast(r => r.n || Math.abs(r.pnl) > 1); if (last?.d.startsWith(this.month)) this.choose(last.d) } else this.choose(this.pick)
  }
  async choose(d) {
    this.pick = d
    this.draw()
    this.one = await api('day', { q: { d } }).catch(() => null)
    if (this.pick === d) this.draw()
  }
  sum(rows) {
    let g = 1, i = 1, pnl = 0, up = 0, down = 0
    for (const r of rows) { g *= 1 + r.ret; i *= 1 + (r.ix ?? 0); pnl += r.pnl; if (Math.abs(r.pnl) > 1e-9) r.pnl > 0 ? up++ : down++ }
    return { ret: g - 1, ix: i - 1, pnl, up, down }
  }
  draw() {
    if (!this.el.isConnected) return
    if (!this.d?.rows.length) return slot(this.el, '')
    const y = this.month.slice(0, 4), key = this.year ? y : this.month, rows = this.d.rows.filter(r => r.d.startsWith(key)), t = this.sum(rows), first = this.d.rows[0].d, last = S.st.now
    const can = k => { const to = this.year ? String(+y + k) : step(this.month, k); return to >= first.slice(0, to.length) && to <= last.slice(0, to.length) }
    slot(this.el, html`<div class="split cal"><section class="cell panel"><div class="bar"><h2 class="section-title">${icon('danh-gia')}Lịch lãi lỗ</h2><span class="end bar"><button class="icon slim" data-turn="-1" ${can(-1) ? '' : html`disabled`} aria-label="Lùi">${icon('prev')}</button><b class="cal-name">${this.year ? `Năm ${y}` : `Tháng ${+this.month.slice(5)}/${y}`}</b><button class="icon slim" data-turn="1" ${can(1) ? '' : html`disabled`} aria-label="Tới">${icon('next')}</button>
        <span class="seg"><button data-year="" aria-pressed="${this.year ? 'false' : 'true'}">Tháng</button><button data-year="1" aria-pressed="${this.year ? 'true' : 'false'}">Năm</button></span></span></div>
      <p class="cal-sum"><b class="${dir(t.pnl)}">${gain(t.pnl)} (${spct(t.ret, 2)})</b><span class="sub">${this.d.index} ${spct(t.ix, 2)}. ${num(t.up)} ngày lãi, ${num(t.down)} ngày lỗ</span><a class="end sub" href="#nhin-lai/${key}">Kể lại ${this.year ? 'năm' : 'tháng'} này</a></p>
      ${this.year ? html`<div class="months">${Array.from({ length: 12 }, (_, i) => `${y}-${pad(i + 1)}`).map(m => this.small(m))}</div>` : this.big(this.month)}</section>
      <section class="cell panel cal-day" id="day-summary" aria-live="polite">${this.detail()}</section></div>`)
    for (const b of $$('[data-turn]', this.el)) b.onclick = () => { if (this.year) this.month = `${+y + +b.dataset.turn}-${this.month.slice(5)}`; else this.month = step(this.month, +b.dataset.turn); this.draw() }
    for (const b of $$('[data-year]', this.el)) b.onclick = () => { this.year = !!b.dataset.year; this.draw() }
    for (const b of $$('[data-month]', this.el)) b.onclick = () => { this.month = b.dataset.month; this.year = false; this.draw() }
    for (const b of $$('[data-day]', this.el)) b.onclick = () => this.choose(b.dataset.day)
  }
  big(month) {
    const cols = S.m === 'vn' ? 5 : 7, today = S.st.now.slice(0, 10)
    return html`<div class="cal-grid ${cols === 7 ? 'weekend' : ''}" style="--n:${cols}">${['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật'].slice(0, cols).map(w => html`<span class="sub">${w}</span>`)}<span class="sub wk">Cả tuần</span>
      ${weeks(month).map(w => { const got = w.days.map(d => d && this.at[d]).filter(Boolean), t = this.sum(got)
        return html`${w.days.map(d => { const r = d && this.at[d]
          return !d ? html`<span class="off"></span>` : !r ? html`<span class="none ${d === today ? 'today' : ''}">${+d.slice(8)}</span>`
            : html`<button type="button" aria-controls="day-summary" data-day="${d}" class="${dir(r.pnl)} ${d === today ? 'today' : ''}" aria-pressed="${d === this.pick ? 'true' : 'false'}" style="--k:${shade(r.ret)}%" aria-label="${dayName(d)}: ${gain(r.pnl)}"><span class="no">${+d.slice(8)}${r.n ? html`<i title="${num(r.n)} lệnh">${num(r.n)}</i>` : ''}${this.d.habit[d] ? html`<u title="${this.d.habit[d].join('. ')}">!</u>` : ''}</span><b>${Math.abs(r.pnl) < 1e-9 ? '0' : brief(r.pnl)}</b><small>${spct(r.ret, 2)}</small></button>` })}
          <span class="wk">${got.length ? html`<b class="${dir(t.pnl)}">${brief(t.pnl)}</b><small>${spct(t.ret, 2)}</small>` : ''}</span>` })}</div>
      <p class="sub" style="margin-top:8px">Ô càng đậm thì ngày đó lãi lỗ càng mạnh so với tài sản. Số nhỏ ở góc là số lệnh, dấu chấm than là hôm đó phá quy tắc của bạn.</p>`
  }
  small(m) {
    const rows = this.d.rows.filter(r => r.d.startsWith(m)), t = this.sum(rows)
    return html`<button type="button" data-month="${m}" ${rows.length ? '' : html`disabled`}><span><b>Tháng ${+m.slice(5)}</b> ${rows.length ? html`<span class="${dir(t.pnl)}">${spct(t.ret, 1)}</span>` : ''}</span><span class="dots-grid" style="--n:${S.m === 'vn' ? 5 : 7}">${weeks(m).flatMap(w => w.days).map(d => { const r = d && this.at[d]; return html`<i class="${r ? dir(r.pnl) : ''} ${d ? '' : 'off'}" style="--k:${r ? shade(r.ret) : 0}%"></i>` })}</span></button>`
  }
  detail() {
    if (!this.pick) return html`<h2>Chọn một ngày</h2><p class="sub">Bấm vào ô bất kỳ để xem hôm đó đã làm gì và mã nào kéo lên, kéo xuống.</p>`
    const r = this.at[this.pick], x = this.one?.d === this.pick ? this.one : null, top = x ? Math.max(1e-9, ...x.by.map(b => Math.abs(b.pnl))) : 1
    return html`<h2>${dayName(this.pick)}</h2><p class="big ${dir(r?.pnl)}" style="margin-top:4px">${gain(r?.pnl)}</p><p class="sub">Danh mục ${spct(r?.ret, 2)}, ${this.d.index} ${spct(r?.ix, 2)}</p>
      ${x?.by.length ? html`<h3 style="margin-top:16px">Mã nào kéo lên, kéo xuống</h3><ul class="pulls">${x.by.slice(0, 8).map(b => html`<li>${link(b.s)}<span class="${dir(b.pnl)}"><i style="width:${(Math.abs(b.pnl) / top * 50).toFixed(1)}%"></i></span><b class="${dir(b.pnl)}">${brief(b.pnl)}</b></li>`)}</ul>` : ''}
      ${x?.tx.length ? html`<h3 style="margin-top:16px">Đã làm</h3><ul class="lines">${x.tx.map(t => html`<li><time>${clock(t.ts)}</time><p>${{ buy: 'Mua', sell: 'Bán', div: 'Cổ tức tiền', bonus: 'Cổ phiếu thưởng', deposit: 'Nạp tiền', withdraw: 'Rút tiền' }[t.kind]} ${t.qty ? qty(t.qty) : ''} ${t.symbol ? link(t.symbol) : ''} ${t.price ? `giá ${price(t.price)}` : t.amount ? money(t.amount) : ''}${t.tag ? html`<small style="display:block">${t.tag}</small>` : ''}</p></li>`)}</ul>` : x ? html`<p class="sub" style="margin-top:14px">Hôm đó không đặt lệnh nào.</p>` : ''}
      ${x?.broke.length ? html`<p class="note" style="margin-top:14px">${x.broke.join('. ')}.</p>` : ''}`
  }
}
