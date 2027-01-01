// Trang Bot AI: gợi ý hôm nay, kết quả kiểm chứng, bảng chấm điểm bot và trợ lý hỏi đáp.
import { $, $$, S, api, attempt, base, clock, dayName, dir, dm, dmy, flow, gain, html, icon, link, money, num, pane, pct, price, qty, rich, signed, slot, spct, toast, units } from './lib.js'
import { lineChart } from './charts.js'
import { aiForm, aiIssue, CALL, loadAi, when } from './ai.js'
import { face } from './meet.js'
import { sign } from './glyph.js'
import { isReading, read } from './voice.js'

const chat = { log: [], run: null, error: '' }
const FACE = { 'hoc-may': 'hoc-may', 'hoc-may-nen': 'dong-tien', 'quy-tac': 'quy-tac', 'bot-ai': 'bot-ai', 'quy-vn30': 'mua-giu' }

/** Bảng các mô hình đang chấm cổ phiếu: học bằng gì, xếp đúng tới đâu, góp bao nhiêu vào điểm chung. */
function squad(m) {
  const { models, tried, tested } = m.profile, best = Math.max(...models.map(x => x.ic), tested.ic, .01), by = m.live?.by ?? {}, bar = v => html`<span class="icbar"><i style="--v:${(Math.max(0, v) / best).toFixed(3)}"></i><b>${num(v, 3)}</b></span>`
  const seen = Object.values(by).some(x => x.n)
  return html`<div class="cell" style="padding-bottom:4px"><h2 class="section-title">${icon('phan-tich')}Các mô hình đang chấm cổ phiếu</h2><p class="sub" style="max-width:85ch">Mỗi mô hình tự xếp hạng mọi mã, rồi lấy trung bình. Mô hình học khác nhau thì sai ở chỗ khác nhau, nên gộp lại hơn hẳn từng mô hình. Ban đầu phần góp bằng nhau, về sau bot tự chỉnh theo kết quả thật.</p></div>
    <div class="scroll" tabindex="0" aria-label="Kết quả từng mô hình" role="region"><table class="squad"><thead><tr><th>Mô hình</th><th class="l brief">Xếp đúng, ${tested.from} đến ${tested.to}</th><th class="brief">10 mã đứng đầu, mỗi năm</th><th>Phần góp</th>${seen ? html`<th>Xếp đúng từ ngày cài</th>` : ''}</tr></thead><tbody>
      ${models.map(x => html`<tr><td>${x.name}<small class="how">${x.how}</small></td><td class="l">${bar(x.ic)}</td><td class="${dir(x.top)}">${spct(x.top, 0)}</td><td>${pct(m.weights?.[x.id] ?? x.w, 0)}</td>${seen ? html`<td>${by[x.id]?.n ? num(by[x.id].ic, 3) : '–'}</td>` : ''}</tr>`)}
      <tr class="grand"><td>Gộp tất cả<small class="how">Đây là điểm dùng trong mọi bảng xếp hạng của phần mềm.</small></td><td class="l">${bar(tested.ic)}</td><td class="${dir(tested.top.year)}">${spct(tested.top.year, 0)}</td><td>100%</td>${seen ? html`<td>${m.live.n ? num(m.live.ic, 3) : '–'}</td>` : ''}</tr></tbody></table></div>
    ${tried ? html`<div class="cell" style="padding-top:12px"><h3>Đã cho thi nhưng không đưa vào</h3><p class="sub" style="max-width:85ch;margin-bottom:8px">Ba mô hình dựng sẵn được nhiều người dùng. Cho chúng đoán ${num(tried.n)} lần trên cổ phiếu Việt Nam từ ${tried.from} thì kết quả gần như đoán bừa, còn bộ mô hình ở trên đạt ${num(tried.ours, 3)} trong đúng những lần đó.</p>
      <div class="scroll"><table class="squad" style="width:auto"><thead><tr><th>Mô hình</th><th class="l">Xếp đúng</th></tr></thead><tbody>${tried.rows.map(x => html`<tr><td>${x.name}<small class="how">${x.how}</small></td><td class="l">${bar(x.ic)}</td></tr>`)}</tbody></table></div></div>` : ''}`
}

export const bot = {
  ideas: null, ml: null, brief: null, rec: null, chart: null, timer: 0, wide: false, star: '',
  async show(el) {
    const links = [['chat', 'Trợ lý'], ['brief', 'Nhận định'], ['ideas', 'Gợi ý'], ...(S.m === 'vn' ? [['arena', 'Thi đấu'], ['proof', 'Kiểm chứng']] : []), ['record', 'Bảng điểm']]
    el.innerHTML = html`<div class="workspace bot-page">
      <div class="bar jump-bar"><h1 class="section-title">${icon('bot')}Bot AI</h1>
        <nav aria-label="Các mục Bot AI">${links.map(([k, label]) => html`<button data-jump="${k}">${label}</button>`)}</nav></div>
      <div class="split chatty"><div class="stack">${S.m === 'vn' ? html`<section class="panel cell" data-daily><p class="sub busy">Đang mở bản tin</p></section>` : ''}<section class="panel cell" data-brief><p class="sub busy">Đang mở nhận định</p></section><section class="panel" data-ideas><p class="cell sub busy">Đang quét mã</p></section>${S.m === 'vn' ? html`<section class="panel" data-arena><p class="cell sub busy">Đang tải kết quả thi đấu</p></section>` : ''}<section class="panel" data-proof></section><section class="panel" data-record></section></div>
      <section class="panel chat" data-chat aria-label="Trợ lý"><header><span class="with-face" data-aide></span><span class="bar"><span class="sub" data-model></span><button class="slim" data-setup>Kết nối AI</button></span></header><div class="log" data-log tabindex="0" aria-label="Hội thoại với trợ lý" role="log" aria-live="polite"></div><div class="starters tags" data-starters></div>
      <form class="ask"><textarea rows="1" name="q" aria-label="Câu hỏi cho trợ lý" placeholder="Nhập câu hỏi"></textarea><button class="primary" data-send>Gửi</button></form></section></div></div>`
    for (const b of $$('[data-jump]', el)) b.onclick = () => {
      const section = $(`[data-${b.dataset.jump}]`, el)
      const target = section.matches('[data-chat]') ? $('textarea', section) : section
      if (target === section) section.tabIndex = -1
      section.scrollIntoView({ block: 'start' })
      target.focus({ preventScroll: true })
    }
    const form = $('.ask', el), q = form.q
    const grow = () => { q.style.height = 'auto'; q.style.height = Math.min(160, q.scrollHeight + 2) + 'px' }
    q.oninput = grow
    q.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit() } }
    form.onsubmit = e => { e.preventDefault(); if (chat.run) return chat.run.ctl.abort(); const t = q.value.trim(); if (t) { q.value = ''; grow(); this.say(t) } }
    $('[data-setup]', el).onclick = () => aiForm(() => this.link())
    await loadAi().catch(() => {})
    if (!el.isConnected || S.view !== 'bot') return
    this.link()
    chat.error = ''
    chat.log = await api('chat').catch(e => { chat.error = e.message; chat.kind = e.kind; return [] })
    this.brief = await api('brief').catch(() => null)
    if (!el.isConnected || S.view !== 'bot') return
    this.drawChat(true)
    this.drawBrief()
    if (S.draft) { q.value = S.draft; S.draft = null; grow(); q.focus() } else if (chat.half && !q.value) { q.value = chat.half; grow() }
    this.scan()
    this.proof()
    this.record()
    if (S.m === 'vn') { this.digest(); this.contest() }
  },
  hide() { chat.half = $('.ask textarea')?.value ?? ''; clearTimeout(this.timer); this.chart?.destroy(); this.race?.destroy(); this.chart = this.race = null },
  saved() { return this.scan() },
  fresh(x) { if (x?.kind === 'brief') this.digest() },
  paint() {},
  link() {
    const a = S.ai, u = a?.used
    slot($('[data-model]'), a?.ready ? html`${a.plan?.chat || a.model}` : '')
    const b = $('[data-setup]')
    if (b) { b.textContent = a?.ready ? 'Đổi AI' : 'Kết nối AI'; b.title = u ? `Hôm nay đã dùng ${num(u.in + u.out)} token trong ${num(u.calls)} lần gọi` : '' }
    this.drawChat()
    this.drawBrief()
  },

  // ----- bản tin tự động -----
  async digest() {
    this.news = await api('daily').catch(() => null)
    this.drawDigest()
  },
  drawDigest() {
    const el = $('[data-daily]'), d = this.news
    if (!el) return
    if (!d) return void slot(el, html`<h2>Bản tin tự động</h2><p class="sub" style="margin-top:6px">Chưa mở được bản tin.</p>`)
    const [now, ...old] = d.rows, block = (k, l, n) => html`<div><h3>${k}</h3><ul class="dots">${l.slice(0, n).map(x => html`<li>${x}</li>`)}</ul></div>`
    // chưa có AI thì bản tin là số liệu ghép: đưa phần của riêng người dùng lên trước, phần còn lại gập lại
    const full = r => {
      if (r.parts) return html`<div class="prose quad">${r.parts.map(([k, v]) => html`<div><h3>${k}</h3>${rich(v, r.odd)}</div>`)}</div><p class="sub">${r.model}, viết lúc ${clock(r.at)}.${r.odd?.length ? ' Số gạch chân chấm không có trong dữ liệu, đừng dựa vào.' : ''}</p>`
      const has = r.data.filter(([, l]) => l.length), first = r.slot === 'sang' ? ['Danh mục', 'Qua đêm', 'Lịch sự kiện 7 ngày tới', 'Tin về mã của bạn'] : ['Phiên hôm nay', 'Danh mục', 'Lệnh trong ngày', 'Tin về mã của bạn'], rest = has.filter(([k]) => !first.includes(k))
      return html`<div class="prose quad">${first.map(k => has.find(x => x[0] === k)).filter(Boolean).map(([k, l]) => block(k, l, 4))}</div>${rest.length ? html`<details class="fold"><summary>Xem thêm số liệu</summary><div class="prose quad">${rest.map(([k, l]) => block(k, l, 6))}</div></details>` : ''}`
    }
    const said = now && (now.parts ?? now.data.filter(([, l]) => l.length).map(([k, l]) => [k, l.slice(0, 4).join('. ')])), hear = isReading('ban-tin')
    slot(el, html`<div class="bar">${face('tin-tuc', 'flat', 34, hear)}<h2>${now ? `${now.name}, ${dayName(now.day).toLowerCase()}` : 'Bản tin tự động'}</h2>${now ? html`<button class="slim" data-hear>${sign(hear ? 'dung' : 'nghe')}${hear ? 'Dừng đọc' : 'Nghe bản tin'}</button>` : ''}${this.writing ? html`<span class="sub busy">Đang gom số liệu và viết</span>` : ''}<span class="end bar"><label class="sub"><input type="checkbox" data-daily-on ${d.on ? html`checked` : ''}> Tự viết 8:30 và 15:12</label><button class="slim" data-daily-now ${this.writing ? html`disabled` : ''}>Viết ngay</button></span></div>
      ${now ? full(now) : html`<p class="sub" style="margin-top:6px;max-width:80ch">Mỗi ngày giao dịch có một bản trước giờ mở cửa và một bản sau khi đóng cửa: chuyện qua đêm, danh mục của bạn, tin và sự kiện của mã đang giữ, việc nên làm.${d.ai ? '' : ' Chưa kết nối AI thì bản tin là số liệu ghép sẵn, kết nối rồi thì bot viết thành lời.'}</p>`}
      ${old.length ? html`<details class="fold"><summary>Các bản trước</summary>${old.slice(0, 12).map(r => html`<details class="fold" style="margin-inline-start:14px"><summary>${r.name}, ${dayName(r.day).toLowerCase()}</summary>${full(r)}</details>`)}</details>` : ''}`)
    const h = $('[data-hear]', el)
    if (h) h.onclick = () => read('ban-tin', said.map(([k, v]) => `${k}. ${v}`), () => S.view === 'bot' && this.drawDigest())
    $('[data-daily-on]', el).onchange = e => attempt(async () => { this.news = await api('daily/on', { body: { on: e.target.checked } }); this.drawDigest() })
    $('[data-daily-now]', el).onclick = () => attempt(async () => {
      this.writing = true
      this.drawDigest()
      const h = +S.st.now.slice(11, 13)
      try { this.news = await api('daily/write', { body: { slot: h >= 12 ? 'chieu' : 'sang' } }) } finally { this.writing = false; if (S.view === 'bot') this.drawDigest() }
    })
  },

  // ----- bot đấu bằng tiền ảo -----
  async contest() {
    const a = this.duel = await api('arena').catch(() => null)
    if (S.view !== 'bot') return
    if (a) this.drawContest()
    else slot($('[data-arena]'), html`<div class="cell"><h2>Bot đấu bằng tiền ảo</h2>${aiIssue('Chưa tải được kết quả thi đấu.')}</div>`)
  },
  drawContest() {
    const el = $('[data-arena]'), a = this.duel, idle = b => b.equity == null || (!b.ready && !b.trades), list = a.bots.toSorted((x, y) => idle(x) - idle(y)), on = list.filter(b => b.path && !idle(b)), pick = list.find(b => b.id === this.star) ?? on[0] ?? list[0], base = on.find(b => b.path?.ix), index = base?.path.ix.at(-1)
    const days = [...new Set(on.flatMap(b => b.path.d))].sort(), state = b => !b.ready ? 'Chờ kết nối AI' : b.wait.length ? `${num(b.wait.length)} lệnh chờ mở cửa` : ''
    slot(el, html`<div class="cell" style="padding-bottom:4px"><div class="bar"><h2 class="section-title">${icon('choi')}Bot đấu bằng tiền ảo</h2>${a.since ? html`<span class="sub">từ ${dmy(a.since)}, mỗi bot ${money(a.stake)}</span>` : ''}<span class="end bar"><label class="sub"><input type="checkbox" data-arena-on ${a.on ? html`checked` : ''}> Cho bot tự đấu mỗi ngày</label>${a.since ? html`<button class="slim quiet" data-arena-reset>Đấu lại từ đầu</button>` : ''}</span></div>
        <p class="sub" style="max-width:85ch">Mỗi bot giữ một tài khoản ảo riêng và tự mua bán theo đúng lời khuyên của nó, phí và T+2 như thật. Bot nào không hơn nổi dòng Mua rồi giữ quỹ VN30 thì lời khuyên của nó chưa đáng tiền. Vài tuần đầu gần như chỉ là may rủi, hãy đợi ít nhất ba tháng.</p>${a.error ? html`<p class="err">${a.error}</p>` : ''}</div>
      ${a.since ? html`<div class="scroll"><table><thead><tr><th>Bot</th><th>Lãi/lỗ</th><th>So với VN-Index</th><th>Sụt sâu nhất</th><th>Hôm nay</th><th>Lệnh đã khớp</th><th>Vị thế đã đóng, thắng</th><th>Tiền mặt</th></tr></thead><tbody>${list.map(b => html`<tr data-star="${b.id}" class="${pick.id === b.id ? 'picked' : ''}"><td><span class="with-face">${face(FACE[b.id], idle(b) || !b.ret ? 'flat' : b.ret > 0 ? 'good' : 'bad', 30)}<span><button type="button" class="edit" data-bot="${b.id}" aria-pressed="${pick.id === b.id ? 'true' : 'false'}">${b.name}</button><small>${idle(b) ? '' : state(b)}</small></span></span></td>${idle(b) ? html`<td colspan="7" class="l sub">${b.ready ? 'Chưa có lệnh đầu tiên' : 'Kết nối AI để bot này vào cuộc'}</td>` : html`<td class="${dir(b.ret)}">${spct(b.ret, 2)}<small>${money(b.equity)}</small></td><td class="${dir(b.ret - (b.index ?? 0))}">${b.index == null ? '' : spct(b.ret - b.index, 2)}</td><td>${b.dd ? pct(-b.dd) : ''}</td><td class="${dir(b.day)}">${b.day ? gain(b.day) : ''}</td><td>${num(b.trades)}</td><td>${b.closed ? `${num(b.closed)}, ${pct(b.win, 0)}` : ''}</td><td>${pct(b.cash / b.equity, 0)}</td>`}</tr>`)}</tbody></table></div>
        <div class="cell">${days.length > 1 ? html`<div class="legend" data-race-legend style="min-height:20px"></div><div class="chart short" data-race style="margin-bottom:16px"></div>` : ''}
        <h3>${pick.name}</h3><p style="max-width:85ch">${pick.how}</p>${pick.said ? html`<p class="note" style="margin-top:8px">${pick.said}</p>` : ''}
        ${pick.wait?.length ? html`<p style="margin-top:8px">Lệnh cho phiên tới: ${pick.wait.map((o, i) => html`${i ? ', ' : ''}${o.kind === 'buy' ? 'mua' : 'bán'} ${link(o.symbol)}`)}.</p>` : ''}
        ${pick.held?.length ? html`<p style="margin-top:8px">Đang giữ: ${pick.held.map((h, i) => html`${i ? ', ' : ''}${link(h.symbol)} <span class="${dir(h.ret)}">${spct(h.ret)}</span>`)}.</p>` : ''}
        ${pick.log?.length ? html`<details class="fold"><summary>Nhật ký của bot</summary><ul class="lines">${pick.log.map(x => html`<li><time>${dm(x.at)}</time><div><p>${x.text}</p>${x.change != null ? html`<small class="${dir(x.change)}">${gain(x.change)}</small>` : ''}</div></li>`)}</ul></details>` : ''}</div>` : html`<p class="cell">${a.on ? 'Cuộc đấu bắt đầu sau phiên giao dịch gần nhất, khi bảng học máy tính xong.' : 'Đang tắt.'}</p>`}`)
    this.race?.destroy()
    this.race = null
    const box = $('[data-race]', el)
    if (box) {
      const row = (b, k) => { const at = Object.fromEntries(b.path.d.map((d, i) => [d, b.path[k][i]])); let v = null; return days.map(d => v = at[d] ?? v) }
      this.race = lineChart(box, $('[data-race-legend]', el), days, [{ name: 'VN-Index', color: 'ink2', dash: 1, data: row(base, 'ix') }, ...on.filter(b => b !== pick).map(b => ({ name: b.name, color: 'rest', thin: 1, quiet: 1, data: row(b, 'v') })), ...(pick.path ? [{ name: pick.name, color: 'mine', data: row(pick, 'v') }] : [])], { format: v => spct(v, 2), axis: v => spct(v) })
    }
    for (const b of $$('[data-bot]', el)) b.onclick = () => { this.star = b.dataset.bot; this.drawContest() }
    $('[data-arena-on]', el).onchange = e => attempt(async () => { this.duel = await api('arena/on', { body: { on: e.target.checked } }); this.drawContest() })
    const r = $('[data-arena-reset]', el)
    if (r) r.onclick = () => { if (r.dataset.sure) attempt(async () => { this.duel = await api('arena/reset', { body: {} }); this.drawContest(); toast('Cuộc đấu bắt đầu lại từ phiên tới.') }); else { r.dataset.sure = 1; r.textContent = 'Bấm lần nữa để xóa kết quả' } }
  },

  // ----- nhận định trong ngày -----
  drawBrief() {
    const el = $('[data-brief]'), n = this.brief, run = this.run
    if (!el) return
    pane(el, html`<div class="bar"><h2 class="section-title">${icon('nhin-lai')}Nhận định hôm nay</h2>${run ? html`<span class="sub busy" role="status">${run.step}</span><button class="slim end" data-stop>Dừng</button>` : html`<button class="slim end" data-write>${!S.ai?.ready ? 'Kết nối AI' : n ? 'Viết lại' : 'Nhờ bot viết'}</button>`}</div>`,
      html`${run?.text ? html`<div class="prose">${rich(run.text)}</div>` : this.error ? aiIssue(this.error, this.errorKind)
      : n && !run ? html`<div class="prose ${n.parts.length ? 'quad' : ''}">${n.parts.length ? n.parts.map(([k, v]) => html`<div><h3>${k}</h3>${rich(v, n.odd)}</div>`) : rich(n.text, n.odd)}</div><p class="sub">${n.model}, ${when(n.at)}.${n.odd.length ? ' Số gạch chân chấm không có trong dữ liệu, đừng dựa vào.' : ''}</p>`
      : run ? '' : html`<p class="sub" style="margin-top:6px;max-width:75ch">Bot xem thị trường, danh mục, các mã đang đạt điều kiện và thói quen giao dịch của bạn, rồi viết việc nên làm trong ngày.</p>`}`)
    const w = $('[data-write]', el), s = $('[data-stop]', el)
    if (w) w.onclick = () => S.ai?.ready ? this.write() : aiForm(() => { this.link(); if (S.ai.ready) this.write() })
    if (s) s.onclick = () => run.ctl.abort()
  },
  async write() {
    const run = this.run = { ctl: new AbortController(), step: 'Đang chuẩn bị', text: '' }
    this.error = ''
    this.drawBrief()
    try {
      for await (const e of flow('brief', {}, run.ctl.signal)) {
        if (e.k === 'step') run.step = e.t
        if (e.k === 'wait') run.step = `Đợi ${e.s} giây vì dịch vụ AI giới hạn`
        if (e.k === 'text') { run.text += e.t; run.step = 'Đang viết' }
        if (e.k === 'done') this.brief = e
        this.drawBrief()
      }
    } catch (e) { this.errorKind = e.kind; this.error = e.name === 'AbortError' ? 'Đã dừng.' : e.message }
    this.run = null
    this.drawBrief()
  },

  // ----- gợi ý -----
  async scan() {
    const m = S.m, d = await api('ideas', { q: this.wide ? { wide: 1 } : {} }).catch(e => ({ fail: e.message }))
    if (S.m !== m || S.view !== 'bot') return
    this.ideas = d
    this.drawIdeas()
    if (d.ml?.busy) this.timer = setTimeout(() => { this.scan(); this.proof() }, 2500)
  },
  drawIdeas() {
    const d = this.ideas, el = $('[data-ideas]')
    if (d.fail) return slot(el, html`<p class="cell err">${d.fail}</p>`)
    const cap = d.equity > 0, k = this.ml?.profile
    const cost = x => x.size?.qty ? html`${qty(x.size.qty)} ${units()}<small>${money(x.size.pay)}</small>` : html`<small>${cap ? 'đã chạm giới hạn' : 'chưa ghi vốn'}</small>`
    slot(el, html`${d.best.length || d.ml?.ready ? html`<div class="cell" style="padding-bottom:4px"><div class="bar"><h2 class="section-title">${icon('list')}Mười mã đứng đầu theo bot học máy</h2>${d.ml.busy ? html`<span class="sub busy">${d.ml.step}</span>` : d.ml.error ? html`<span class="sub">${d.ml.error}</span>` : html`<span class="sub">hết phiên ${dmy(d.ml.day)}, ${num(d.ml.n)} mã</span>`}</div>
      ${d.best.length ? html`<p class="sub" style="max-width:85ch">Cách dùng đã kiểm chứng: mua đều cả mười mã, giữ 20 phiên rồi xếp lại. Chọn riêng một hai mã thì may rủi nhiều hơn hẳn${k ? `, vì một mã bất kỳ cũng hơn mức trung bình ${pct(k.base, 0)} số lần` : ''}. Chỉ lấy mã giao dịch từ 5 tỷ đồng mỗi phiên, vì mã mỏng khó mua bán đúng giá. Cột có lãi tính 20 phiên sau, trừ phí, trên những lần từ 2018 có cùng hạng, cùng tín hiệu quy tắc và cùng thị trường chung.</p>${d.below ? html`<p class="note" style="margin-top:8px">${d.below}</p>` : ''}` : ''}</div>
      ${d.best.length ? html`<div class="scroll"><table><thead><tr><th>Mã</th><th>Hạng</th><th class="l">Gộp với quy tắc</th><th>Lần giống vậy có lãi</th><th>Điểm nến</th><th>Giá</th><th>Dừng lỗ</th><th>Mua tối đa</th></tr></thead><tbody>${d.best.map((x, i) => html`<tr><td>${link(x.symbol)}${x.held ? ' (đang giữ)' : ''}<small class="name">${x.name}</small></td><td>${i + 1}<small title="Vị trí trong tất cả ${num(d.ml.n)} mã">${num(x.rank)}/${num(d.ml.n)}</small></td><td class="l"><span class="opinion">${x.joint?.title ?? 'Chưa đủ dữ liệu'}</span>${x.score != null ? html`<small>${x.label.toLowerCase()}, ${signed(x.score)} điểm</small>` : ''}</td><td>${x.joint ? html`${pct(x.joint.win, 0)}<small class="${dir(x.joint.gain)}">trung bình ${spct(x.joint.gain)}</small>` : '–'}</td><td>${x.nen ? num(x.nen) : '–'}${x.nen ? html`<small>${x.nen > 70 ? 'thuận để vào' : x.nen <= 30 ? 'nên chờ' : 'bình thường'}</small>` : ''}</td><td>${price(x.price)}</td><td>${price(x.stop)}</td><td>${cost(x)}</td></tr>`)}</tbody></table></div>` : ''}
      ${d.weak.length ? html`<p class="cell" style="padding-top:12px">Bạn đang giữ ${d.weak.map((x, i) => html`${i ? ', ' : ''}${link(x.symbol)}`)} thuộc nhóm cuối bảng, nên xem lại có còn lý do giữ không.</p>` : ''}` : ''}
      <div class="cell" style="padding-bottom:4px"><div class="bar"><h2>Mã đạt điều kiện mua của quy tắc kỹ thuật</h2><div class="seg end" role="group"><button data-wide="0" aria-pressed="${!this.wide ? 'true' : 'false'}">Danh sách của tôi</button><button data-wide="1" aria-pressed="${this.wide ? 'true' : 'false'}">Cả thị trường</button></div></div>
      <p class="sub" style="max-width:85ch">Đã quét ${num(d.seen)} mã, ${num(d.above)} mã trên MA50.${S.m === 'vn' ? ' Thử từ 2018 trên mọi cổ phiếu đủ thanh khoản: mã quy tắc nghiêng bán kém thị trường khá rõ, còn mã nghiêng mua chỉ hơn chút ít. Ưu tiên mã vừa đạt quy tắc vừa đứng cao ở bảng trên.' : ''}</p></div>
      ${d.buy.length ? html`<div class="scroll"><table><thead><tr><th>Mã</th><th>Điểm</th><th>Giá</th><th>Dừng lỗ</th><th>Mục tiêu</th><th>Mua tối đa</th>${S.m === 'vn' ? html`<th>Hạng học máy</th>` : ''}<th class="l">Quy tắc trên mã này</th></tr></thead><tbody>${d.buy.map(x => html`<tr><td>${link(x.symbol)}${x.held ? ' (đang giữ)' : ''}<small class="name">${x.name}</small></td><td>${signed(x.score)}</td><td>${price(x.price)}</td><td>${price(x.stop)}</td><td>${price(x.target)}</td><td>${cost(x)}</td>${S.m === 'vn' ? html`<td>${x.ml ? num(x.ml) : '–'}</td>` : ''}
        <td class="l">${x.test ? html`<span class="${x.test.rule > x.test.hold ? 'up' : ''}">${spct(x.test.rule)} mỗi năm</span><small>mua rồi giữ ${spct(x.test.hold)}</small>` : '–'}</td></tr>`)}</tbody></table></div>` : html`<p class="cell">Không có mã nào đạt lúc này. Đứng ngoài cũng là một quyết định.</p>`}
      ${d.wait.length ? html`<p class="cell sub" style="padding-top:10px">Đủ điểm nhưng giá đã chạy xa MA20, chờ nhịp chỉnh: ${d.wait.map((x, i) => html`${i ? ', ' : ''}${link(x.symbol)}`)}.</p>` : ''}`)
    for (const b of el.querySelectorAll('[data-wide]')) b.onclick = () => { this.wide = b.dataset.wide === '1'; b.closest('section').classList.add('loading'); this.scan().finally(() => el.classList.remove('loading')) }
  },

  // ----- kiểm chứng học máy -----
  async proof() {
    if (S.m !== 'vn') return slot($('[data-proof]'), '')
    const m = this.ml = await api('ml').catch(() => null), el = $('[data-proof]')
    if (!el) return
    if (!m?.ready) return slot(el, html`<div class="cell"><h2>Kiểm chứng mô hình</h2><p class="sub">${m?.error || 'Chưa có kết quả kiểm chứng để hiển thị.'}</p></div>`)
    const t = m.profile.tested, live = m.live
    slot(el, html`${m.profile.models ? squad(m) : ''}<div class="cell"><h2>Bot học máy đã được thử thế nào</h2><p class="sub" style="max-width:85ch">Mỗi hai năm, mọi mô hình chỉ học từ các năm trước rồi chấm điểm hai năm kế tiếp mà chúng chưa từng thấy. Cứ mỗi phiên lập một phần danh mục gồm 10 mã đứng đầu, giữ 20 phiên, đã trừ ${pct(t.cost, 1)} phí, thuế và trượt giá mỗi vòng. Hai dòng cuối bảng chưa trừ phí.</p>
      <div class="scroll" tabindex="0" aria-label="Kết quả kiểm chứng" role="region" style="margin-top:8px"><table class="proof" style="width:auto"><thead><tr><th>Từ ${t.rule.from} đến ${t.to}</th><th>Lãi mỗi năm</th><th>Đợt sụt sâu nhất</th></tr></thead><tbody>${[['Mua đều 10 mã đứng đầu', t.rule.full], [`Như trên, mua nửa mức khi VN-Index dưới MA200`, t.rule.half], ['Mua đều mọi mã đủ thanh khoản', t.rule.all], ['VN-Index, chưa tính cổ tức', t.rule.index]].map(([n, x]) => html`<tr><td>${n}</td><td class="${dir(x.year)}">${spct(x.year, 0)}</td><td class="down">${spct(x.drop, 0)}</td></tr>`)}</tbody></table></div>
      <p class="sub" style="max-width:85ch;margin-top:10px">Thử trên mọi cổ phiếu còn niêm yết và giao dịch từ 1 tỷ đồng mỗi phiên, trung bình ${num(t.width)} mã. Mã đã hủy niêm yết không có trong dữ liệu nên con số có thể đẹp hơn thật. Quá khứ không bảo đảm cho tương lai.</p>
      <div class="legend" data-proof-legend style="margin-top:10px;min-height:20px"></div><div class="chart" data-proof-chart></div>
      <details class="fold"><summary>Xem từng năm</summary><div class="scroll" tabindex="0" aria-label="Kết quả theo năm" role="region"><table style="width:auto"><thead><tr><th>Năm</th><th>10 mã đứng đầu</th><th>Trung bình mọi mã</th><th>Hơn kém</th><th>VN-Index</th></tr></thead><tbody>${t.years.toReversed().map(y => html`<tr><td>${y.year}</td><td class="${dir(y.top)}">${spct(y.top, 0)}</td><td class="${dir(y.all)}">${spct(y.all, 0)}</td><td class="${dir(y.top - y.all)}">${spct(y.top - y.all, 0)}</td><td class="${dir(y.index)}">${y.index == null ? '–' : spct(y.index, 0)}</td></tr>`)}</tbody></table></div></details>
      <p class="sub" style="margin-top:10px">${live?.n ? `Từ ngày cài, đã đối chiếu ${num(live.n)} phiên có kết quả: xếp hạng đúng hướng ${pct(live.up, 0)} số phiên.` : 'Từ ngày cài, bot tự đối chiếu bảng xếp hạng với giá thật sau 20 phiên và chỉnh trọng số giữa các mô hình. Phiên đối chiếu đầu tiên sẽ có sau khoảng một tháng.'}</p></div>`)
    this.chart?.destroy()
    const c = t.curve
    if (c) this.chart = lineChart($('[data-proof-chart]'), $('[data-proof-legend]'), c.d, [{ name: 'Trung bình mọi mã', color: 'rest', data: c.all }, { name: '10 mã đứng đầu', color: 'mine', data: c.top }], { format: v => '×' + num(v, 2), axis: v => '×' + num(v, v < 9.95 ? 1 : 0), log: true })
  },

  // ----- chấm điểm bot ngôn ngữ -----
  async record() {
    const r = this.rec = await api('record').catch(() => null), el = $('[data-record]')
    if (!el) return
    if (!r) return slot(el, html`<div class="cell"><h2>Bảng điểm hội đồng</h2>${aiIssue('Chưa mở được bảng điểm.')}</div>`)
    const line = x => html`<tr><td>${x.name}</td><td>${x.span} phiên</td><td>${num(x.n)}</td><td class="${dir(x.mine)}">${spct(x.mine)}</td><td class="${dir(x.index)}">${spct(x.index)}</td><td>${x.right == null ? '' : pct(x.right, 0)}</td></tr>`
    slot(el, html`<div class="cell" style="padding-bottom:${r.count ? 4 : 24}px"><h2 class="section-title">${icon('danh-gia')}Hội đồng bot nói đúng bao nhiêu</h2><p class="sub" style="max-width:85ch">${r.count ? `Mỗi kết luận được so với giá sau 5, 20 và 60 phiên. Nói mua mà mã hơn ${r.index}, hoặc nói tránh mà mã kém ${r.index}, là đúng. Dưới 30 lần thì chưa kết luận được gì.` : 'Chưa có kết luận nào để chấm. Mở một mã ở trang Phân tích rồi hỏi hội đồng, phần mềm sẽ tự đối chiếu với giá thật về sau.'}</p></div>
      ${r.calls.length ? html`<div class="scroll" tabindex="0" aria-label="Điểm theo kết luận" role="region"><table style="width:auto"><thead><tr><th>Kết luận</th><th>Sau</th><th>Số lần</th><th>Mã đó</th><th>${r.index}</th><th>Đúng</th></tr></thead><tbody>${r.calls.map(line)}</tbody></table></div>` : ''}
      ${r.bots.length ? html`<div class="cell" style="padding-bottom:4px"><h3>Bot nào đúng nhiều hơn, sau 20 phiên</h3></div><div class="scroll" tabindex="0" aria-label="Điểm từng bot" role="region"><table style="width:auto"><thead><tr><th>Bot</th><th>Sau</th><th>Số lần</th><th>Mã đó</th><th>${r.index}</th><th>Đúng</th></tr></thead><tbody>${r.bots.map(line)}</tbody></table></div>` : ''}
      ${r.rows.length ? html`<div class="cell" style="padding-bottom:4px"><h3>Các kết luận gần đây</h3></div><div class="scroll"><table><thead><tr><th>Mã</th><th class="l">Kết luận</th><th>Lúc</th><th>Giá khi đó</th><th>Từ đó tới nay</th><th>${r.index}</th><th class="l">Mô hình</th></tr></thead><tbody>${r.rows.slice(0, 20).map(x => html`<tr><td>${link(x.symbol)}</td><td class="l ${CALL[x.call] ?? ''}">${x.name}</td><td>${dmy(x.at)}</td><td>${price(x.price)}</td><td class="${dir(x.since?.[0])}">${x.since ? spct(x.since[0]) : 'chờ phiên sau'}</td><td class="${dir(x.since?.[1])}">${x.since ? spct(x.since[1]) : ''}</td><td class="l sub">${x.model}</td></tr>`)}</tbody></table></div>` : ''}${r.tidied ? html`<p class="cell sub" style="padding-top:8px;max-width:95ch">${num(r.tidied)} kết luận về mã bạn chưa từng mua bán và quá 14 ngày không xem lại đã được dọn khỏi danh sách, phần đúng sai của chúng vẫn tính ở bảng trên.</p>` : ''}`)
  },

  // ----- trợ lý -----
  drawChat(follow = false) {
    const el = $('[data-log]')
    if (!el) return
    const near = el.scrollHeight - el.scrollTop - el.clientHeight < 80, run = chat.run
    slot(el, html`${chat.log.map(m => m.role === 'user' ? html`<div class="me">${m.text}</div>` : html`<div class="bot">${rich(m.text, m.odd)}${m.model ? html`<small>${m.model}</small>` : ''}${m.used?.length || m.odd?.length ? html`<small>${m.used?.length ? `Đã xem: ${m.used.map(base).join(', ')}.` : ''}${m.odd?.length ? ' Số gạch chân chấm không có trong dữ liệu, đừng dựa vào.' : ''}</small>` : ''}</div>`)}
      ${run ? html`<div class="bot">${rich(run.text)}<small class="busy" role="status">${run.step}</small></div>` : ''}${chat.error ? aiIssue(chat.error, chat.kind) : ''}
      ${!chat.log.length && !run ? html`<p class="sub">${S.ai?.ready ? 'Trợ lý đọc được danh mục, danh sách theo dõi, bảng học máy, tin tức và vĩ mô. Nó không đặt lệnh và không sửa sổ của bạn.' : 'Kết nối một AI để hỏi đáp về mã, danh mục và cách đầu tư. Có lựa chọn miễn phí.'}</p>` : ''}`)
    if (near || follow) el.scrollTop = el.scrollHeight
    slot($('[data-aide]'), html`${face('truong-nhom', 'flat', 34, !!run)}<h2>Trợ lý</h2>`)
    const asks = S.m === 'vn' ? ['Hôm nay tôi nên làm gì?', 'Mã nào đáng mua nhất và vì sao?', 'Điểm yếu lớn nhất của tôi là gì?', 'Vốn ít thì kiếm tiền từ chứng khoán thế nào?'] : ['Hôm nay tôi nên làm gì?', 'Bitcoin đang ở giai đoạn nào?', 'Điểm yếu lớn nhất của tôi là gì?']
    slot($('[data-starters]'), chat.log.length ? html`<button data-clear ${run ? html`disabled` : ''}>Xóa hội thoại</button>` : S.ai?.ready ? html`${asks.map(x => html`<button data-ask-this>${x}</button>`)}` : '')
    for (const b of document.querySelectorAll('[data-ask-this]')) b.onclick = () => this.say(b.textContent)
    const c = $('[data-clear]')
    if (c) c.onclick = () => attempt(async () => { await api('chat/clear', { body: {} }); chat.log = []; chat.error = ''; this.drawChat() })
    const send = $('[data-send]')
    if (send) send.textContent = run ? 'Dừng' : 'Gửi'
  },
  async say(text, lesson) {
    if (!S.ai?.ready) { S.draft = text; return aiForm(() => { this.link(); if (S.ai.ready) { S.draft = null; this.say(text, lesson) } }) }
    if (chat.run) return
    const run = chat.run = { ctl: new AbortController(), text: '', step: 'Đang xem số liệu' }
    chat.error = ''
    chat.log.push({ role: 'user', text })
    this.drawChat(true)
    let due = 0
    try {
      for await (const e of flow('chat', { text, lesson: lesson ?? S.lesson ?? undefined }, run.ctl.signal)) {
        if (e.k === 'step') run.step = e.t
        if (e.k === 'tool') run.step = `Đang xem ${e.t}`
        if (e.k === 'wait') run.step = `Đợi ${e.s} giây vì dịch vụ AI giới hạn`
        if (e.k === 'text') { run.text += e.t; run.step = 'Đang viết' }
        if (e.k === 'done') chat.log.push({ role: 'assistant', text: e.text, used: e.used, odd: e.odd, model: e.model })
        cancelAnimationFrame(due)
        due = requestAnimationFrame(() => this.drawChat())
      }
    } catch (e) {
      if (e.name !== 'AbortError') { chat.error = e.message; chat.kind = e.kind }
      else if (run.text) chat.log.push({ role: 'assistant', text: run.text + '…' })
    }
    S.lesson = null
    chat.run = null
    cancelAnimationFrame(due)
    this.drawChat()
  },
}
