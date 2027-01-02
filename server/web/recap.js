// Nhìn lại một tháng hay một năm: bộ thẻ lật, mỗi thẻ một ý. Màu thẻ là màu bảng điện theo nội dung của thẻ.
import { $, $$, S, api, base, calm, dayName, gain, html, icon, money, num, pct, slot, spct } from './lib.js'
import { flame } from './streak.js'

/** Hai đường danh mục và chỉ số, cùng xuất phát từ 0. */
function race(line, w = 440, h = 200) {
  const v = line.flatMap(x => [x[1], x[2]]), hi = Math.max(...v, .002), lo = Math.min(...v, -.002), x = i => (i / (line.length - 1) * (w - 6) + 3).toFixed(1), y = z => ((hi - z) / (hi - lo) * (h - 12) + 6).toFixed(1), path = k => 'M' + line.map((p, i) => `${x(i)} ${y(p[k])}`).join('L'), n = line.length - 1
  return html`<svg class="race" viewBox="0 0 ${w} ${h}" role="img" aria-label="Danh mục ${spct(line[n][1])}, chỉ số ${spct(line[n][2])}"><path class="z" d="M0 ${y(0)}H${w}"/><path class="ixl" d="${path(2)}"/><path class="mel" pathLength="1" d="${path(1)}"/><circle cx="${x(n)}" cy="${y(line[n][1])}" r="5"/></svg>`
}
const bars = (list, top) => html`<ul class="r-bars">${list.map(x => html`<li><b>${base(x.s)}</b><i style="width:${Math.max(4, Math.abs(x.pnl) / top * 100).toFixed(1)}%"></i><span>${gain(x.pnl)}</span></li>`)}</ul>`

function cards(r) {
  const out = [], gap = r.ret - r.index, n = r.buys + r.sells, top = Math.max(1, ...[...r.up, ...r.down].map(x => Math.abs(x.pnl)))
  out.push({ c: 'ink', h: html`<p class="r-kick">${r.book === 'paper' ? 'Tài khoản luyện tập' : 'Sổ của bạn'}</p><p class="r-title">${r.title}</p>${race(r.line)}<div class="race-key"><span>Danh mục</span><span>${r.index_name}</span></div><p>${num(r.sessions)} phiên${r.over ? '' : ' tới lúc này'}, ${n ? `${num(r.buys)} lệnh mua, ${num(r.sells)} lệnh bán` : 'không đặt lệnh nào'}.</p>` })
  out.push({ c: r.ret > 0 ? 'up' : r.ret < 0 ? 'down' : 'ref', h: html`<p class="r-kick">Kết quả</p><p class="r-big">${spct(r.ret, 2)}</p><p class="r-mid">${gain(r.pnl)}</p><p>${r.index_name} ${spct(r.index, 2)}. ${Math.abs(gap) < .0005 ? 'Hai bên đi ngang nhau.' : `Bạn ${gap > 0 ? 'hơn' : 'kém'} ${num(Math.abs(gap) * 100, 1)} điểm phần trăm.`}${r.sessions < 60 ? ' Vài tuần thì may rủi vẫn chiếm phần lớn.' : ''}</p>` })
  if (r.best && r.worst && r.best.d !== r.worst.d) out.push({ c: 'ink', h: html`<p class="r-kick">Ngày vui nhất</p><p class="r-big up">${gain(r.best.pnl)}</p><p>${dayName(r.best.d)}, ${spct(r.best.ret, 2)}</p><p class="r-kick" style="margin-top:34px">Ngày khó nhất</p><p class="r-big down">${gain(r.worst.pnl)}</p><p>${dayName(r.worst.d)}, ${spct(r.worst.ret, 2)}</p><p style="margin-top:26px">${num(r.green)} ngày lãi, ${num(r.red)} ngày lỗ.</p>` })
  if (r.up.length) out.push({ c: 'up', h: html`<p class="r-kick">Kéo lên nhiều nhất</p><p class="r-title">${base(r.up[0].s)}</p>${bars(r.up, top)}` })
  if (r.down.length) out.push({ c: 'down', h: html`<p class="r-kick">Kéo xuống nhiều nhất</p><p class="r-title">${base(r.down[0].s)}</p>${bars(r.down, top)}` })
  const x = r.closed
  if (x.n) out.push({ c: 'floor', h: html`<p class="r-kick">Đã bán hết ${num(x.n)} vị thế</p><p class="r-big">${num(x.win)} lãi, ${num(x.n - x.win)} lỗ</p><p>Giữ trung bình ${num(x.days)} ngày.</p>
    <p class="r-kick" style="margin-top:28px">${x.worst ? 'Tốt nhất' : 'Vị thế đó'}</p><p class="r-mid">${base(x.best.symbol)} ${gain(x.best.pnl)}</p><p>${spct(x.best.ret)} sau ${num(x.best.days)} ngày${x.best.tag ? `, lý do: ${x.best.tag.toLowerCase()}` : ''}</p>${x.worst ? html`<p class="r-kick" style="margin-top:22px">Tệ nhất</p><p class="r-mid">${base(x.worst.symbol)} ${gain(x.worst.pnl)}</p><p>${spct(x.worst.ret)} sau ${num(x.worst.days)} ngày${x.worst.stop ? '' : ', không đặt dừng lỗ'}</p>` : ''}` })
  if (n) out.push({ c: 'ceil', h: html`<p class="r-kick">Thói quen</p><p class="r-title">${r.week ? `Hay đặt lệnh ${r.week[0]}` : 'Mua bán'}</p>${r.slot ? html`<p>Nhiều nhất vào ${r.slot[0]}, ${num(r.slot[1])} trong ${num(n)} lệnh.</p>` : ''}<p class="r-kick" style="margin-top:32px">Phí và thuế đã trả</p><p class="r-mid">${money(r.fees)}</p><p>Bằng ${pct(r.fee_share, 2)} tài sản trung bình. Mua bán ít hơn là cách bớt khoản này chắc chắn nhất.</p>` })
  if (r.habit.all) out.push({ c: r.habit.kept === r.habit.all ? 'up' : 'ref', h: html`<p class="r-kick">Kỷ luật</p><div class="r-wax">${flame(r.habit.kept, r.habit.all, 170, 56)}<p class="r-big">${num(r.habit.kept)}/${num(r.habit.all)}</p></div><p>phiên giữ đủ quy tắc bạn tự đặt.</p>${r.habit.broke.length ? html`<ul class="dots">${r.habit.broke.map(b => html`<li>${b.name}: phá ${num(b.n)} lần</li>`)}</ul>` : ''}` })
  out.push({ c: 'ink', h: html`<p class="r-kick">${r.over ? 'Cho kỳ sau' : 'Từ giờ tới cuối kỳ'}</p><p class="r-tip">${r.tip}</p><div class="r-more"><a class="button" href="#danh-gia">Xem lịch lãi lỗ</a><button data-first>Xem lại từ đầu</button></div>` })
  return out
}

export const recap = {
  at: 0, r: null, p: '',
  async show(el, arg) {
    this.p = arg && /^\d{4}(-\d\d)?$/.test(arg) ? arg : ''
    el.innerHTML = html`<h1 class="hide">Nhìn lại</h1><div data-body><p class="cell sub busy" role="status">Đang tổng hợp kết quả</p></div>`
    const m = S.m, r = await api('recap', { q: this.p ? { p: this.p } : {} })
    if (S.m !== m || S.view !== 'nhin-lai') return
    this.r = r
    const of = `${m}.${S.book}.${r.p}`, at = this.of === of ? this.at : 0      // quay lại đúng kỳ đang xem thì vẫn ở thẻ cũ
    this.of = of
    if (!r.p) return slot($('[data-body]'), html`<div class="empty"><h2>Chưa có gì để nhìn lại</h2><p>Ghi vốn và lệnh đầu tiên, vài phiên sau quay lại đây là có bộ thẻ kể lại tháng của bạn.</p><a class="button" href="#danh-muc">Về Danh mục</a></div>`)
    this.list = cards(r)
    this.at = Math.min(at, this.list.length - 1)
    this.draw()
    this.keys ??= e => { if (S.view !== 'nhin-lai' || e.target.closest('input,select,dialog')) return; if (e.key === 'ArrowRight' || (e.key === ' ' && !e.target.closest('button,a'))) { e.preventDefault(); this.go(this.at + 1) } if (e.key === 'ArrowLeft') this.go(this.at - 1) }
    document.addEventListener('keydown', this.keys)
  },
  hide() { document.removeEventListener('keydown', this.keys) },
  paint() {},
  go(k) {
    if (k < 0 || k >= this.list.length || k === this.at) return
    const back = k < this.at
    this.at = k
    this.draw()
    const c = $('.r-card.on')
    if (!calm()) c?.animate([{ transform: `translateX(${back ? -60 : 60}px) rotate(${back ? -1.5 : 1.5}deg)`, opacity: .2 }, { transform: 'none', opacity: 1 }], { duration: 340, easing: 'cubic-bezier(.2,.9,.3,1)' })
  },
  draw() {
    const r = this.r, n = this.list.length
    slot($('[data-body]'), html`<div class="recap"><div class="bar r-top"><h2 class="section-title">${icon('nhin-lai')}Nhìn lại</h2><div class="r-steps" role="group" aria-label="Chọn thẻ">${this.list.map((_, i) => html`<button type="button" data-k="${i}" class="${i <= this.at ? 'on' : ''}" aria-label="Thẻ ${i + 1} trong ${n}" ${i === this.at ? html`aria-current="true"` : ''}></button>`)}</div>
      <label class="end"><span class="hide">Chọn kỳ</span><select data-period>${r.years.map(y => html`<option value="${y}" ${y === r.p ? html`selected` : ''}>Năm ${y}</option>`)}${[...r.months].reverse().map(m => html`<option value="${m}" ${m === r.p ? html`selected` : ''}>Tháng ${+m.slice(5)}/${m.slice(0, 4)}</option>`)}</select></label></div>
      <div class="r-stage"><button type="button" class="icon r-nav" data-go-card="-1" ${this.at ? '' : html`disabled`} aria-label="Thẻ trước">${icon('prev')}</button>
        <article class="r-card on t-${this.list[this.at].c}" data-card="${this.at}" aria-live="polite">${this.list[this.at].h}</article>
        <button type="button" class="icon r-nav" data-go-card="1" ${this.at < n - 1 ? '' : html`disabled`} aria-label="Thẻ sau">${icon('next')}</button></div></div>`)
    for (const b of $$('[data-go-card]')) b.onclick = () => this.go(this.at + +b.dataset.goCard)
    for (const b of $$('[data-k]')) b.onclick = () => this.go(+b.dataset.k)
    $('.r-card').onclick = e => { if (!e.target.closest('a,button')) this.go(this.at + 1) }
    const f = $('[data-first]')
    if (f) f.onclick = () => this.go(0)
    $('[data-period]').onchange = e => { location.hash = `nhin-lai/${e.target.value}` }
  },
}
