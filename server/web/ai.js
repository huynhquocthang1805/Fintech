// Kết nối AI, khung hội đồng bot và khung bot học máy ở trang Phân tích.
import { $, $$, AWAY, S, api, attempt, clock, dir, dmy, flow, html, icon, inline, lean, link, num, pane, pct, price, signed, slot, spct, toast } from './lib.js'
import { dialog, fail, head } from './forms.js'
import { replay, stage } from './meet.js'

export function upgradeNotice(a) {
  const dlg = $('#dlg')
  if (AWAY || !a?.upgradeNotice || !dlg || dlg.open) return
  dialog(html`<form class="ai-notice">${head('Thay đổi cách dùng AI sau nâng cấp')}
    <p class="ai-plan">T - Trading tự chọn mô hình và có thể dùng dịch vụ thứ hai để phản biện. ${a.sharing}</p>
    <p class="sub">Bạn có thể ngắt dịch vụ trong Cài đặt. Khi dùng Ollama, chỉ khi bạn cho phép thì bot phản biện mới gửi dữ liệu ra ngoài.</p>
    <footer><button type="button" class="primary" data-close>Đã hiểu</button></footer></form>`)
  dlg.addEventListener('close', () => attempt(async () => {
    await api('ai/critic', { body: { provider: 'dismiss-notice' } })
    a.upgradeNotice = false
  }), { once: true })
}

export async function loadAi(force) {
  if (!S.ai || force) S.ai = await api('ai')
  if (!force) upgradeNotice(S.ai)
  return S.ai
}
export const when = at => `${clock(at)} ngày ${dmy(at)}`
const TONE = { good: ['optimistic', 'Tích cực'], bad: ['cautious', 'Tiêu cực'], flat: ['', 'Trung lập'] }
export const CALL = { buy: 'optimistic', add: 'optimistic', avoid: 'cautious', cut: 'cautious', exit: 'cautious', wait: '', keep: '' }

// Giữ nguyên thông báo từ dịch vụ, kể cả thời gian chờ và lý do tạm dừng.
export const aiIssue = (message, kind) => {
  const title = { key: 'Kiểm tra khóa và quyền truy cập', quota: 'Đã hết hạn mức', busy: 'Dịch vụ đang bận', net: 'Mất kết nối' }[kind]
  return html`<div class="ai-issue" role="alert">${icon('warn')}<div>${title ? html`<b>${title}</b>` : ''}${message}</div></div>`
}

// ---------- hộp thoại kết nối ----------
export async function aiForm(done = () => {}) {
  if (AWAY) return toast('Kết nối AI ở trên máy tính. Nối xong thì điện thoại dùng được luôn.')
  const a = await loadAi(true).catch(e => { toast(e.message) })
  if (!a) return
  const local = a.providers.some(p => p.id === 'ollama')
  let found = null, pick = a.ready ? a.provider : a.providers[0]?.id
  if (!pick) return toast('Chưa có dịch vụ AI khả dụng.')
  const form = dialog(html`<form method="dialog" class="ai-connect" novalidate>${head('Kết nối AI cho các bot')}
    <p class="sub">T - Trading tự chọn mô hình theo từng việc. Dịch vụ chính nhận câu hỏi và số liệu danh mục. Khi nối thêm dịch vụ, bot phản biện có thể gửi dữ liệu và ý kiến hội đồng sang hãng khác. ${local ? 'Khi Ollama là dịch vụ chính, phản biện ở trên máy trừ khi bạn bật chia sẻ.' : ''}</p>
    <div class="providers" role="radiogroup" aria-label="Dịch vụ AI" data-list></div>
    <p class="sub" data-provider-note></p><div class="fields" data-fields></div><p class="ai-plan" data-plan></p><div data-sharing></div>
    <div class="err" aria-live="polite"></div>
    <footer><button type="button" class="quiet lead" data-forget>Ngắt kết nối</button><button type="button" class="quiet" data-close>Đóng</button><button class="primary" data-go>Kết nối</button></footer></form>`)
  const f = form.elements
  const spec = () => a.providers.find(p => p.id === pick), joined = id => id in a.conn
  function draw(focus = document.activeElement?.dataset.share) {
    const p = spec()
    slot($('[data-list]', form), html`${a.providers.map(x => html`<label><input type="radio" name="provider" value="${x.id}" ${x.id === pick ? html`checked` : ''}>
      <span><b>${x.name}</b>${a.ready && a.provider === x.id ? html`<small>Dịch vụ chính</small>` : joined(x.id) ? html`<small>Đã kết nối</small>` : ''}</span></label>`)}`)
    $('[data-provider-note]', form).textContent = p.note + (p.id !== 'ollama' ? '' : !found ? ' Đang tìm Ollama…' : found.ok ? ` Đã thấy trên máy bạn: ${found.models.slice(0, 3).map(m => m.name).join(', ')}${found.models.length > 3 ? '…' : ''}.` : found.kind === 'model' ? ' ' + found.error : ' Chưa thấy Ollama đang chạy.')
    $('[data-fields]', form).innerHTML = html`${pick === 'other' ? html`<label class="full"><span>Địa chỉ dịch vụ</span><input name="base" value="${a.provider === 'other' ? a.base : ''}" placeholder="http://127.0.0.1:1234/v1" autocomplete="off" spellcheck="false"></label>` : ''}
      ${p.key ? html`<label class="full"><span>Khóa API${p.link ? html`, <a href="${p.link}" target="_blank" rel="noopener">lấy khóa ở đây</a>` : ''}</span><input name="key" type="password" autocomplete="off" spellcheck="false" placeholder="${p.saved ? 'Đã lưu khóa trên máy' : 'Dán khóa vào đây'}">${p.saved || pick === 'other' ? html`<small>${p.saved ? 'Để trống nếu không đổi khóa.' : 'Để trống nếu dịch vụ không cần khóa.'}</small>` : ''}</label><p class="sub full">Một hội đồng đủ tám bot cần tám câu trả lời. Số token phụ thuộc cả phần suy luận. Số đã dùng trong ngày xem ở Cài đặt.</p>`
        : html`<p class="sub full">${found?.ok ? '' : html`Chưa có Ollama thì <a href="${p.link}" target="_blank" rel="noopener">tải ở đây</a>, cài xong mở lên rồi quay lại.`}</p>`}
      `
    $('[data-plan]', form).textContent = a.summary || ''
    $('[data-sharing]', form).innerHTML = a.provider !== 'ollama' ? '' : html`${a.providers.filter(x => x.id !== 'ollama' && joined(x.id)).map(x => html`
      <label class="switch"><input type="checkbox" data-share="${x.id}" ${a.ollamaShare === x.id ? html`checked` : ''}>
      <span>Cho phép gửi vị thế của mã và ý kiến hội đồng đến ${x.name} để phản biện</span></label>`)}`
    const switches = $$('[data-share]', form)
    switches.find(b => b.dataset.share === focus)?.focus({ preventScroll: true })
    for (const box of switches) box.onchange = async () => {
      for (const b of switches) b.disabled = true
      fail(form, '')
      try {
        await api('ai/critic', { body: { provider: box.checked ? 'allow:' + box.dataset.share : 'local-only' } })
        Object.assign(a, await loadAi(true))
        done()
      } catch (e) { fail(form, e.message) }
      draw(box.dataset.share)
    }
    $('[data-forget]', form).hidden = !p.saved && !joined(pick)
    $('[data-go]', form).textContent = a.ready && pick === a.provider ? 'Lưu' : joined(pick) ? 'Dùng dịch vụ này' : 'Kết nối'
    for (const r of $$('[name=provider]', form)) r.onchange = () => { pick = r.value; fail(form, ''); draw() }
  }
  draw()
  if (local) api('ai/detect').catch(() => ({ ok: false })).then(r => { found = r; if (pick === 'ollama') draw() })
  $('[data-forget]', form).onclick = () => attempt(async () => { await api('ai/forget', { body: { provider: pick } }); Object.assign(a, await loadAi(true)); draw(); toast(`Đã ngắt ${spec().name} và xóa khóa.`); done() })
  form.onsubmit = async e => {
    e.preventDefault()
    const btn = $('[data-go]', form), text = btn.textContent
    const controls = $$('[name=provider],[data-share],[data-forget],[data-go],[name=key],[name=base]', form)
    for (const c of controls) c.disabled = true
    form.setAttribute('aria-busy', 'true')
    btn.textContent = 'Đang kết nối…'
    fail(form, '')
    try {
      const r = await api('ai/connect', { body: { provider: pick, key: f.key?.value, base: f.base?.value } })
      Object.assign(a, await loadAi(true))
      toast(`Đã kết nối ${spec().name}. ${a.summary}.${r.tools ? '' : ' Trợ lý chưa thể tra cứu bằng công cụ.'}`)
      if (form.isConnected) $('#dlg').close()
      done()
    } catch (x) {
      const err = $('.err', form)
      err.innerHTML = aiIssue(x.message, x.kind)
      err.scrollIntoView({ block: 'center' })
    } finally {
      form.removeAttribute('aria-busy')
      for (const c of controls) c.disabled = false
      btn.textContent = text
    }
  }
}

// ---------- hội đồng ----------
const runs = {}   // theo mã, để chuyển trang rồi quay lại vẫn thấy bot đang viết
export const stance = b => { const [c, t] = TONE[b?.stance] ?? ['', 'Không rõ']; return html`<span class="${c}">${t}</span>${b?.sure ? html`<small style="display:block">độ chắc ${b.sure}</small>` : ''}` }

export class Council {
  constructor(el, symbol) { this.el = el; this.symbol = symbol; this.last = null; this.names = null }
  get run() { return runs[`${S.m}.${S.book}.${this.symbol}`] }
  async load() {
    slot(this.el, html`<p class="sub busy" role="status">Đang mở hội đồng bot</p>`)
    await loadAi().catch(() => {})
    const r = await api('council', { q: { symbol: this.symbol } }).catch(e => { this.loadError = e.message })
    if (r) { this.last = r.last; this.names = r.names }
    this.draw()
    if (this.run?.on) this.run.show = () => this.draw()
  }
  async ask() {
    if (!S.ai?.ready) return aiForm(() => { this.draw(); if (S.ai?.ready) this.ask() })
    const key = `${S.m}.${S.book}.${this.symbol}`, ctl = new AbortController()
    const run = runs[key] = { on: true, step: 'Đang chuẩn bị', live: {}, done: {}, note: {}, waiting: {}, ctl, show: () => this.draw() }
    let due = 0
    const show = () => { cancelAnimationFrame(due); due = requestAnimationFrame(() => run.show()) }
    show()
    try {
      for await (const e of flow('council', { symbol: this.symbol }, ctl.signal)) {
        if (e.k === 'step') run.step = e.t
        if (e.k === 'facts') { run.step = 'Các bot đang đọc số liệu'; run.names = e.names }
        if (e.k === 'start') run.live[e.bot] = ''
        if (e.k === 'text') run.live[e.bot] += e.t
        if (e.k === 'wait') run.waiting[e.bot] = run.note[e.bot] = `Dịch vụ AI đang giới hạn, đợi ${e.s} giây rồi gọi lại.`
        else if (e.bot) delete run.waiting[e.bot]
        if (e.k === 'bot') run.done[e.bot] = e
        if (e.k === 'skip') run.note[e.bot] = e.t
        if (e.k === 'fail') run.note[e.bot] = e.t
        if (e.k === 'done') this.last = e
        show()
      }
      delete runs[key]
    } catch (e) {
      run.on = false
      run.error = e.name === 'AbortError' ? 'Đã dừng.' : e.message
      run.kind = e.kind
    }
    show()
  }
  /** Phòng họp: vẽ riêng để bot bước đi mượt, không bị vẽ lại cùng phần chữ. */
  meet(state) {
    const el = $('[data-stage]', this.el)
    if (el && !this.playing && Object.keys(state.names).length) slot(el, stage(state, Math.max(300, el.clientWidth)))
  }
  draw() {
    if (!this.el.isConnected) return
    const run = this.run, last = this.last, names = run?.names ?? this.names ?? {}, on = run?.on, name = S.m === 'crypto' ? this.symbol.replace(/USDT$/, '') : this.symbol
    const bar = html`<div class="bar"><h2 class="section-title">${icon('bot')}Hội đồng bot về ${name}</h2>${on ? html`<span class="sub busy" role="status">${Object.values(run.waiting)[0] || run.step}</span>` : last ? html`<span class="sub">${when(last.at)}, lúc giá ${price(last.price)}</span>` : ''}
      <span class="end bar">${on ? html`<button class="slim" data-stop>Dừng</button>` : html`${last ? html`<button class="slim" data-replay>Chiếu lại cuộc họp</button><button class="slim" data-more>Hỏi thêm trợ lý</button>` : ''}<button class="${last ? 'slim' : 'primary'}" data-ask>${!S.ai?.ready ? 'Kết nối AI' : last ? 'Hỏi lại' : 'Hỏi hội đồng'}</button>`}</span></div>`
    let body
    if (on || run?.error) {
      body = html`<div data-stage></div>${run.error ? aiIssue(run.error, run.kind) : ''}
        <div class="voices">${Object.entries(names).map(([k, v]) => { const b = run.done[k], live = run.live[k]
          return b || live != null || run.note[k] ? html`<div class="voice"><b>${v}${b?.model ? html`<small>${b.model}</small>` : ''}</b><span>${b ? stance(b) : ''}</span>${b ? points(b) : html`<p class="live">${live ? live.replace(/^\W*(LẬP TRƯỜNG|ĐỘ CHẮC).*$/gmi, '').replace(/\*\*/g, '').trim() || '…' : run.note[k] ?? 'Đang đọc…'}</p>`}</div>` : '' })}</div>`
    } else if (last) {
      const f = last.final, lone = last.rule && ((f.call === 'buy' || f.call === 'add') !== (last.rule.key === 'buy')) && ['buy', 'add'].includes(f.call)
      body = html`<div class="council-summary"><p class="big ${CALL[f.call] ?? ''}">${last.call_name ?? 'Chưa chốt được'}${f.sure ? html` <span class="sub" style="font-weight:400">độ chắc ${f.sure}</span>` : ''}</p>
        <p>${inline(f.brief, f.odd)}</p>${last.model ? html`<small class="by-model">${last.model}</small>` : ''}</div>
        ${last.names?.['phan-bien'] && !last.bots['phan-bien'] ? html`<p class="note missing-critic" role="status">Thiếu ý kiến phản biện. Trưởng nhóm đã kết luận dựa trên những bot trả lời được.</p>` : ''}
        ${lone ? html`<p class="note" style="margin-top:10px">Quy tắc của phần mềm chưa cho mua (${last.rule.label.toLowerCase()}, ${signed(last.rule.score)} điểm). Khi hội đồng và quy tắc lệch nhau thì nên đứng ngoài.</p>` : ''}
        <div class="chair">${[['Vì sao', f.why], ['Sai khi', f.wrong], ['Việc nên làm', f.do]].map(([t, l]) => l?.length ? html`<div><h3>${t}</h3><ul class="dots">${l.map(x => html`<li>${inline(x, f.odd)}</li>`)}</ul></div>` : '')}</div>
        <div data-stage></div>${last.vote ? html`<div class="combined"><h3>Ý kiến gộp ${last.vote.score > .25 ? 'nghiêng tích cực' : last.vote.score < -.25 ? 'nghiêng tiêu cực' : 'còn giằng co'}</h3><p class="score" style="grid-template-columns:110px auto;margin-top:4px">${lean(last.vote.score, 1)}<span class="sub">${signed(last.vote.score, 2)} trên thang −1 đến 1. Bot nói đúng nhiều hơn thì ý kiến nặng hơn.</span></p></div>` : ''}
        <div class="voices">${Object.entries(last.bots).sort((a, b) => Object.keys(last.names).indexOf(a[0]) - Object.keys(last.names).indexOf(b[0])).map(([k, b]) => { const t = last.vote?.bots?.[k]; return html`<div class="voice"><div><b>${last.names[k]}</b>${b.model ? html`<small style="display:block">${b.model}</small>` : ''}${t ? html`<small style="display:block">đúng ${pct(t.right, 0)} trong ${num(t.n)} lần, nặng ×${num(t.w, 1)}</small>` : ''}</div><span>${stance(b)}</span>${points(b)}</div>` })}</div>
        <p class="sub" style="margin-top:8px">${[f, ...Object.values(last.bots)].some(b => b.odd?.length) ? 'Số gạch chân chấm không có trong dữ liệu bot được xem, đừng dựa vào. ' : ''}Bot có thể sai. Giá vào, dừng lỗ và khối lượng ở cột bên lấy từ quy tắc, không lấy từ AI.</p>`
    } else {
      body = html`${this.loadError ? aiIssue(this.loadError) : ''}<div data-stage></div><p class="sub" style="margin-top:6px;max-width:80ch">${S.ai?.ready ? 'Sáu bot đọc kỹ thuật, nến và dòng tiền, doanh nghiệp, tin tức, vĩ mô và rủi ro. Một bot chuyên bắt lỗi. Trưởng nhóm nghe hết rồi chốt nên làm gì.' : 'Kết nối một AI để bảy bot phân tích mã này từ bảy góc rồi trưởng nhóm chốt lại. Có lựa chọn miễn phí.'}</p>`
    }
    pane(this.el, bar, body)
    this.meet(on || run?.error ? { names, live: on ? run.live : {}, done: run.done, final: null, title: on ? run.step : 'Cuộc họp bị ngắt giữa chừng.' } : last ? { names: last.names, live: {}, done: last.bots, final: last.final, title: `Trưởng nhóm chốt: ${last.call_name ?? 'chưa rõ'}` } : { names, live: {}, done: {}, final: null, title: S.ai?.ready ? 'Phòng họp đang trống. Bấm Hỏi hội đồng để các bot vào việc.' : 'Các bot đang chờ. Kết nối AI để bắt đầu cuộc họp.' })
    const at = (k, f) => { const b = $(`[data-${k}]`, this.el); if (b) b.onclick = f }
    at('replay', () => { const el = $('[data-stage]', this.el), mine = this.playing = {}; el.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' }); replay(el, this.last, () => this.playing === mine && el.isConnected).finally(() => { if (this.playing === mine) this.playing = null }) })
    at('ask', () => { this.playing = null; this.ask() })
    at('stop', () => run.ctl.abort())
    at('more', () => { S.draft = `Giải thích kỹ hơn kết luận của hội đồng về ${name}, và cho tôi biết nên làm gì tiếp.`; location.hash = 'bot' })
  }
}
const points = b => html`<ul class="dots">${b.points.map(x => html`<li>${inline(x, b.odd)}</li>`)}</ul>`

// ---------- bot học máy ----------
export class Machine {
  constructor(el, symbol, seen) { this.el = el; this.symbol = symbol; this.seen = seen; this.d = null }
  async load() {
    if (S.m !== 'vn') return
    const d = await api('ml/one', { q: { symbol: this.symbol } }).catch(e => ({ ready: true, error: e.message }))
    if (!this.el.isConnected) return
    this.d = d
    this.draw()
    this.seen?.(d.row, d.joint)
    if (d.busy) setTimeout(() => this.el.isConnected && this.load(), 1200)
  }
  draw() {
    const d = this.d, r = d.row, t = d.profile?.tested
    if (!d.ready) return slot(this.el, html`<h2>Bot học máy</h2><p class="sub" style="margin-top:6px">Thiếu file mô hình nên phần này chưa chạy được.</p>`)
    const status = d.busy ? html`<span class="sub busy">${d.step}</span>` : d.error ? html`<span class="sub">${d.error}</span>` : ''
    if (!r) return slot(this.el, html`<div class="bar"><h2 class="section-title">${icon('phan-tich')}Bot học máy</h2>${status}</div><p class="sub" style="margin-top:6px">${d.out ?? (d.busy ? 'Lần đầu trong ngày phải lấy giá hàng trăm mã để so với nhau, mất chừng một phút.' : 'Chưa có điểm cho mã này.')}</p>`)
    const at = 1 - (r.rank - .5) / d.n, best = Math.max(...r.why.map(w => Math.abs(w.value)), .01)
    slot(this.el, html`<div class="bar"><h2 class="section-title">${icon('phan-tich')}Bot học máy</h2>${status}</div>
      <p class="big" style="margin-top:6px">Hạng ${num(r.rank)} trên ${num(d.n)} mã</p>
      <div class="meter" role="img" aria-label="Cao hơn ${pct(at, 0)} số mã"><i style="left:${at * 100}%"></i></div><div class="ends"><span>Yếu nhất</span><span>Mạnh nhất</span></div>
      <p style="margin-top:10px">Các mã từng được xếp ở nhóm này hơn mức trung bình thị trường sau ${d.horizon} phiên trong <b>${pct(r.prob, 0)}</b> số lần, một mã bất kỳ là ${pct(d.profile.base, 0)}. Chênh trung bình <b class="${dir(r.edge)}">${spct(r.edge)}</b>.</p>
      <p style="margin-top:6px">Giá sau ${d.horizon} phiên, cứ 10 lần thì khoảng 8 lần nằm trong <b class="nowrap">${price(r.low)} đến ${price(r.high)}</b>.</p>
      <h3 style="margin-top:16px">Điều gì kéo điểm lên, xuống</h3><ul class="parts" style="margin-top:4px">${r.why.map(w => html`<li><b>${w.name}</b><span class="div factor" aria-label="${w.value >= 0 ? 'Kéo lên' : 'Kéo xuống'}" role="img"><i style="${w.value >= 0 ? 'left:50%' : 'right:50%'};width:${Math.abs(w.value) / best * 50}%"></i></span><span></span><p>${w.text}</p></li>`)}</ul>
      <p class="sub">Gộp transformer đọc nến và nhiều loại cây, học từ giá thật của hơn 6.800 cổ phiếu Trung Quốc và Việt Nam, chấm mọi mã giao dịch từ 1 tỷ đồng mỗi phiên. Thử trên các năm chưa từng thấy (${t.from} đến ${t.to}): mua đều 10 mã đứng đầu lãi ${pct(t.top.year, 0)} mỗi năm sau phí, mua đều mọi mã lãi ${pct(t.all.year, 0)}. Một mã riêng lẻ thì may rủi hơn nhiều. Tính tới hết phiên ${dmy(d.day)}. <a href="#bot">Xem kết quả kiểm chứng</a></p>`)
  }
}

// ---------- so với các mã cùng ngành ----------
const RATIO = [['pe', 'P/E', 'Giá gấp mấy lần lợi nhuận một năm, thấp là rẻ', x => num(x, 1)], ['pb', 'P/B', 'Giá gấp mấy lần tài sản ròng, thấp là rẻ', x => num(x, 1)], ['roe', 'ROE', 'Lợi nhuận một năm trên vốn của cổ đông', x => pct(x)], ['grow', 'Lợi nhuận tăng', '4 quý gần nhất so với cùng kỳ', x => Math.abs(x) >= 9.95 ? signed(x + 1) + ' lần' : spct(x, 0)], ['div', 'Cổ tức tiền', 'Trên giá hiện tại', x => pct(x)]]
export async function peers(el, symbol) {
  el.innerHTML = ''
  const d = await api('peers', { q: { symbol } }).catch(() => null)
  if (!el.isConnected || !d?.group) return
  const me = d.rows.find(r => r.symbol === symbol), at = k => { const x = d.place?.[k]; return x ? `cao hơn ${num(x[0])} trên ${num(x[1] - 1)} mã` : '' }, has = v => v != null
  const fair = [['pe', 'P/E'], ['pb', 'P/B']].filter(([k]) => d.fair?.[k])
  if (!me) return
  slot(el, html`<div class="cell" style="padding-bottom:4px"><h2 class="section-title">${icon('swap')}So với cùng ngành</h2>${d.title ? html`<p class="big" style="margin-top:4px">${d.title}</p>` : ''}
      <p style="margin-top:2px;max-width:85ch">Ngành ${d.group}, so với ${num(d.n - 1)} mã lớn nhất.${fair.length ? ` Nếu được định giá bằng mức giữa của ngành thì ${symbol} vào khoảng ${fair.map(([k, n]) => `${price(d.fair[k])} theo ${n}`).join(', ')}, giá đang là ${price(d.price)}.` : ''} Rẻ hơn ngành thường có lý do, nên đọc cùng ROE và tăng trưởng.</p>
      <table class="cmp" style="margin-top:10px"><thead><tr><th>Chỉ số</th><th>${symbol}</th><th>Mức giữa ngành</th><th class="l">Vị trí</th></tr></thead><tbody>${RATIO.filter(([k]) => has(me[k]) || has(d.mid[k])).map(([k, n, why, f]) => html`<tr><td title="${why}">${n}</td><td><b>${has(me[k]) ? f(me[k]) : '–'}</b></td><td>${has(d.mid[k]) ? f(d.mid[k]) : '–'}</td><td class="l sub">${at(k)}</td></tr>`)}</tbody></table></div>
    <details class="fold cell" style="padding-top:0"><summary>Xem từng mã trong ngành</summary><div class="scroll"><table><thead><tr><th>Mã</th><th>Vốn hóa, tỷ</th>${RATIO.map(([, n, why]) => html`<th title="${why}">${n}</th>`)}<th>60 phiên</th></tr></thead><tbody>${d.rows.map(r => html`<tr><td>${r.symbol === symbol ? html`<b>${r.symbol}</b>` : link(r.symbol)}</td><td>${num(r.cap / 1e9)}</td>${RATIO.map(([k, , , f]) => html`<td>${has(r[k]) ? f(r[k]) : ''}</td>`)}<td class="${dir(r.r60)}">${has(r.r60) ? spct(r.r60, 0) : ''}</td></tr>`)}</tbody></table></div></details>`)
}

export async function newsList(el, symbol) {
  const l = await api('news', { q: { symbol } }).catch(() => null)
  if (!el.isConnected) return
  slot(el, html`<h2 class="section-title">${icon('tin-tuc')}Tin gần đây</h2>${!l ? html`<p class="sub" style="margin-top:6px">Chưa lấy được tin.</p>` : !l.length ? html`<p class="sub" style="margin-top:6px">Không thấy tin nào nhắc tới mã này.</p>`
    : html`<ul class="news" style="margin-top:4px">${l.slice(0, 8).map(story)}</ul>`}`)
}
export const story = x => html`<li>${/^https:\/\//.test(x.url) ? html`<a href="${x.url}" target="_blank" rel="noopener">${x.title}</a>` : x.title}<small>${x.source}, ${dmy(x.at)}${x.count > 1 ? `, ${x.count} bài cùng chuyện` : ''}${x.label && x.label !== 'flat' ? html`, <span class="${x.label === 'good' ? 'optimistic' : 'cautious'}">${x.label === 'good' ? 'tin tốt' : 'tin xấu'}</span>` : ''}</small></li>`

