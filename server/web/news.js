// Trang Tin tức: tin mới hiện ngay khi nguồn đăng, bên cạnh là lịch sự kiện của doanh nghiệp.
import { $, $$, S, api, attempt, clock, dayName, html, link, num, seg, slot, spct, tone } from './lib.js'
import { peek, quoteOf } from './card.js'
import { sign } from './glyph.js'
import { isReading, read } from './voice.js'

const SCOPES = [['all', 'Tất cả'], ['mine', 'Mã của tôi'], ['press', 'Báo chí']]
const KIND = { cash: 'Cổ tức', pay: 'Tiền về', stock: 'Cổ phiếu thưởng', issue: 'Phát hành', meet: 'Đại hội', more: 'Niêm yết', off: 'Hủy niêm yết' }

export const news = {
  scope: 'all', find: '', size: 60, d: null, events: null, whose: null, timer: 0, turn: 0,
  async show(el, arg) {
    if (arg && /^[A-Z0-9]{2,8}$/.test(arg)) this.find = arg
    const vn = S.m === 'vn'
    if (this.of !== S.m) { this.whose = null; this.size = 60; if (!arg) this.find = '' }      // cùng thị trường thì giữ nguyên bộ lọc và số tin đã mở thêm
    this.of = S.m
    this.d = this.events = null
    el.innerHTML = html`<h1 class="hide">Tin tức</h1><div class="workspace newsroom"><div class="${vn ? 'split newsy' : ''}"><section class="panel"><div class="cell bar feed-head"><h2 class="section-title">${sign('tin-tuc')}Tin tức</h2><span class="sub" data-state></span><span class="end" data-listen></span>${vn ? html`<button class="slim" data-see-events>Lịch sự kiện</button>` : ''}</div><div class="cell bar feed-filters"><span data-scope></span><input name="find" type="search" placeholder="Tìm mã hoặc chữ" aria-label="Tìm trong tin" value="${this.find}" autocomplete="off" spellcheck="false"></div><div class="cell" style="padding-top:0" data-feed><p class="sub busy">Đang đọc các nguồn</p></div></section>
      ${vn ? html`<section class="panel cell" tabindex="-1" data-events><h2>Lịch sự kiện</h2><p class="sub busy" style="margin-top:6px">Đang lấy lịch</p></section>` : ''}</div></div>`
    const f = $('[name=find]', el)
    f.oninput = () => { this.find = f.value; clearTimeout(f.wait); f.wait = setTimeout(() => { this.size = 60; this.load().catch(() => {}) }, 250) }
    await Promise.all([this.load(), vn ? this.dates() : null])
    this.tickle()
  },
  hide() { clearTimeout(this.timer) },
  /** Máy chủ báo có tin mới thì lấy ngay. */
  fresh() { this.load().catch(() => {}) },
  tickle() { clearTimeout(this.timer); this.timer = setTimeout(() => { this.load().catch(() => {}); this.tickle() }, 60_000) },
  async load() {
    const m = S.m, turn = ++this.turn, d = await api('newsfeed', { q: { scope: this.scope, find: this.find.trim(), size: this.size } })
    if (S.m !== m || S.view !== 'tin-tuc' || turn !== this.turn) return
    this.d = d
    this.draw()
    const need = [...new Set(d.rows.flatMap(x => x.syms))].slice(0, 40)       // giá của các mã được nhắc, để thấy ngay thị trường phản ứng ra sao
    for (let i = 0; i < need.length; i += 8) await peek(need.slice(i, i + 8), m)
    if (S.m === m && S.view === 'tin-tuc' && turn === this.turn) this.draw()
  },
  tick(d) { if (d.q && this.d) { clearTimeout(this.soon); this.soon = setTimeout(() => S.view === 'tin-tuc' && this.draw(), 400) } },
  /** Đọc to các tiêu đề mới nhất đang hiện. */
  listen() {
    const on = isReading('tin')
    slot($('[data-listen]'), html`<button class="slim" data-hear>${sign(on ? 'dung' : 'nghe')}${on ? 'Dừng đọc' : 'Nghe tin'}</button>`)
    $('[data-hear]').onclick = () => read('tin', this.d.rows.slice(0, 12).map(x => `${x.title}.`), k => { this.saying = k < 0 ? null : this.d.rows[k]?.id; if (S.view === 'tin-tuc') this.draw() })
  },
  draw() {
    const d = this.d, groups = d.groups ?? [], held = new Set(d.held)
    if (d.rows.length) this.listen()
    slot($('[data-scope]'), html`<span class="bar">${seg('scope', SCOPES.some(x => x[0] === this.scope) ? this.scope : '', SCOPES, 'Lọc tin')}<select name="group" aria-label="Chủ đề"><option value="">Mọi chủ đề</option>${groups.map(g => html`<option value="${g}" ${this.scope === g ? html`selected` : ''}>${g}</option>`)}</select></span>`)
    for (const b of $$('[data-scope] button')) b.onclick = () => { this.scope = b.dataset.scope; this.size = 60; attempt(() => this.load()) }
    const g = $('[name=group]')
    g.onchange = () => { this.scope = g.value || 'all'; this.size = 60; attempt(() => this.load()) }
    slot($('[data-state]'), d.at ? html`Đọc ${num(d.sources)} nguồn mỗi phút, lần gần nhất ${new Date(d.at * 1000).toLocaleTimeString('vi-VN', { hour12: false, hour: '2-digit', minute: '2-digit' })}${d.bad ? `. ${num(d.bad)} nguồn đang không trả lời` : ''}` : html`<span class="busy">Đang đọc các nguồn lần đầu</span>`)
    const days = []
    for (const x of d.rows) { const k = x.at.slice(0, 10); if (days.at(-1)?.[0] !== k) days.push([k, []]); days.at(-1)[1].push(x) }
    slot($('[data-feed]'), !d.rows.length ? html`<p class="sub" style="margin-top:8px">${this.find ? 'Không có tin nào khớp.' : this.scope === 'mine' ? 'Ba tuần qua chưa thấy tin nào nhắc tới mã bạn giữ hoặc theo dõi.' : 'Chưa có tin.'}</p>` : html`${days.map(([k, list]) => html`<h3 class="day">${dayName(k)}</h3><ul class="feed">${list.map(x => html`<li class="${x.fresh ? 'fresh' : ''} ${x.label === 'good' ? 'good' : x.label === 'bad' ? 'bad' : ''} ${this.saying === x.id ? 'saying' : ''}"><time>${clock(x.at)}</time><div><p>${/^https?:\/\//.test(x.url) ? html`<a href="${x.url.replace(/^http:/, 'https:')}" target="_blank" rel="noopener">${x.title}</a>` : x.title}</p>
        <small>${x.source}${x.kind ? `, ${x.kind.toLowerCase()}` : ''}${x.label === 'good' ? html`, <span class="up">tin tốt</span>` : x.label === 'bad' ? html`, <span class="down">tin xấu</span>` : ''}</small></div>${x.syms.length ? html`<span class="hits">${x.syms.slice(0, 5).map(s => tag(s, held.has(s)))}</span>` : html`<span></span>`}</li>`)}</ul>`)}${d.rows.length >= this.size ? html`<p style="margin-top:14px"><button data-older>Xem tin cũ hơn</button></p>` : ''}
      <p class="sub" style="margin-top:14px">Nhãn tin tốt, tin xấu do phần mềm đoán từ chữ trong tiêu đề, có thể sai. Bấm vào tiêu đề để đọc bài gốc.</p>`)
  },
  async dates() {
    const m = S.m, d = await api('events').catch(() => null)
    if (S.m !== m || S.view !== 'tin-tuc') return
    this.events = d
    this.whose ??= d?.rows.some(x => x.mine) ? 'mine' : 'all'
    this.plot()
  },
  plot() {
    const el = $('[data-events]'), d = this.events
    if (!el) return
    if (!d?.rows) return void slot(el, html`<h2>Lịch sự kiện</h2><p class="sub" style="margin-top:6px">Chưa lấy được lịch.</p>`)
    const rows = d.rows.filter(x => this.whose === 'all' || x.mine).slice(0, 120), days = []
    for (const x of rows) { if (days.at(-1)?.[0] !== x.day) days.push([x.day, []]); days.at(-1)[1].push(x) }
    slot(el, html`<div class="bar"><h2>Lịch sự kiện</h2><span class="end">${seg('whose', this.whose, [['mine', 'Mã của tôi'], ['all', 'Mọi mã']], 'Lọc sự kiện')}</span></div>
      ${days.length ? days.map(([k, list]) => html`<h3 class="day">${dayName(k)}</h3><ul class="feed dates">${list.map(x => html`<li><span>${link(x.s)}</span><div><p>${x.text[0].toUpperCase() + x.text.slice(1)}</p><small>${KIND[x.k] ?? ''}${x.mine === 2 ? `, bạn giữ ${num(x.qty)} cp` : ''}</small></div></li>`)}</ul>`) : html`<p class="sub" style="margin-top:8px">${this.whose === 'mine' ? 'Các mã bạn giữ và theo dõi chưa có sự kiện nào sắp tới.' : 'Chưa có sự kiện nào.'}</p>`}
      <p class="sub" style="margin-top:14px">Ngày ghi ở đây là ngày giao dịch không hưởng quyền: muốn nhận quyền phải có cổ phiếu từ hôm trước. Giá tham chiếu ngày đó bị trừ đúng phần quyền nên nhìn như giảm.</p>`)
    for (const b of $$('[data-whose]', el)) b.onclick = () => { this.whose = b.dataset.whose; this.plot() }
  },
  click(e) {
    if (e.target.closest('[data-see-events]')) $('[data-events]').focus()
    if (e.target.closest('[data-older]')) { this.size = Math.min(200, this.size + 70); attempt(() => this.load()) }
  },
}
const tag = (s, mine) => { const q = quoteOf(s), c = q?.ref ? q.price / q.ref - 1 : null; return html`<a class="sym ${mine ? 'mine' : ''}" href="#phan-tich/${s}">${s}${c == null ? '' : html`<i class="${tone(q)}">${spct(c, 1)}</i>`}</a>` }
