// Phòng họp thị trường: bảy ghế nói riêng, phe tăng và phe giảm cãi nhau, chủ tọa chốt nên mua đủ hay nửa mức thường ngày.
import { $, S, api, clock, dir, dm, dmy, flow, html, icon, inline, num, pane, pct, slot, spct } from './lib.js'
import { aiForm, aiIssue, loadAi } from './ai.js'
import { fan, spot } from './fan.js'
import { line } from './glyph.js'
import { face, replay, stage } from './meet.js'

const CALL = { full: 'Mua đủ mức thường ngày', half: 'Chỉ mua nửa mức thường ngày' }, POINT = x => num(x, 0)
const run = { on: false }      // giữ ngoài trang để chuyển trang rồi quay lại vẫn thấy cuộc họp đang chạy

export const forum = {
  d: null, playing: null,
  async show(el) {
    this.el = el
    await loadAi().catch(() => {})
    await this.load()
    run.show = () => this.draw()
  },
  hide() { clearTimeout(this.timer); this.playing = null; run.show = () => {} },
  async load() {
    this.d = await api('forum').catch(e => ({ fail: e.message }))
    if (!this.el?.isConnected) return
    this.draw()
    clearTimeout(this.timer)
    if (this.d.busy) this.timer = setTimeout(() => this.load(), 2000)
  },
  async ask() {
    if (!S.ai?.ready) return aiForm(async () => { await loadAi(true); this.draw(); if (S.ai.ready) this.ask() })
    Object.assign(run, { on: true, error: '', step: 'Đang chuẩn bị', live: {}, done: {}, note: {}, names: null, models: {}, talk: null, ctl: new AbortController() })
    this.playing = null
    let due = 0
    const show = () => { cancelAnimationFrame(due); due = requestAnimationFrame(() => run.show?.()) }
    show()
    try {
      for await (const e of flow('forum', {}, run.ctl.signal)) {
        if (e.k === 'step') run.step = e.t
        if (e.k === 'facts') { run.names = e.names; run.models = e.models; run.step = 'Từng ghế đang nói riêng' }
        if (e.k === 'start') run.live[e.bot] = ''
        if (e.k === 'text') run.live[e.bot] += e.t
        if (e.k === 'wait') run.step = run.note[e.bot] = `Dịch vụ AI đang giới hạn, đợi ${e.s} giây rồi gọi lại.`
        if (e.k === 'text' && run.step === run.note[e.bot]) run.step = 'Các bot đang trao đổi'
        if (e.k === 'fail') run.note[e.bot] = e.t
        if (e.k === 'bot') run.done[e.bot] = e
        if (e.k === 'talk') run.talk = e.talk
        if (e.k === 'done') this.d.last = e
        show()
      }
    } catch (e) { run.kind = e.kind; run.error = e.name === 'AbortError' ? 'Đã dừng cuộc họp.' : e.message }
    run.on = false
    if (!run.error) await this.load()
    show()
  },
  seats(names) { return Object.fromEntries(Object.entries(names).filter(([k]) => k !== 'phe-tang' && k !== 'phe-giam')) },
  draw() {
    const el = this.el, d = this.d
    if (!el?.isConnected || !d) return
    const x = d.last, on = run.on
    pane(el, html`<div class="bar"><h2 class="section-title">${icon('xu-huong')}Phòng họp thị trường</h2>${on ? html`<span class="sub busy" role="status">${run.step}</span>` : x ? html`<span class="sub">Phiên ${dmy(x.day)}, ${x.mode === 'ai' ? `họp bằng AI lúc ${clock(x.at)}` : 'họp bằng số liệu'}</span>` : ''}
      <span class="end bar">${on ? html`<button class="slim" data-stop>Dừng</button>` : html`${x ? html`<button class="slim" data-replay>Chiếu lại</button>` : ''}<button class="slim" data-ask title="Bảy ghế, hai phe và chủ tọa, mỗi lần họp gọi AI khoảng 12 lượt">${S.ai?.ready ? 'Cho AI họp' : 'Kết nối AI để họp'}</button>`}</span></div>`,
      on ? this.live() : html`${run.error ? aiIssue(run.error, run.kind) : ''}${x ? this.told(x) : html`<p class="sub ${d.busy ? 'busy' : ''}" style="margin-top:8px;max-width:80ch">${d.fail || d.error || (d.busy ? d.step || 'Đang gom số liệu' : 'Chưa đủ số liệu để họp. Bot học máy phải chấm xong cả thị trường trước.')}</p>`}`)
    const box = $('[data-stage]', el)
    if (box && !this.playing) {
      const camp = on && !run.talk ? ['phe-tang', 'phe-giam'].filter(k => run.live[k] != null) : []      // hai phe đang nói thì hai bên thay nhau lên bục
      const st = on ? { names: this.seats(run.names ?? {}), live: run.live, done: run.done, final: null, title: run.step, sides: { 'phe-tang': 'Phe tăng', 'phe-giam': 'Phe giảm' }, ...(camp.length ? { speak: camp[Math.floor(Date.now() / 2600) % camp.length] } : {}) } : { names: this.seats(x.names), live: {}, done: x.bots, final: this.chair(x), title: `Chủ tọa chốt: ${CALL[x.final.call].toLowerCase()}` }
      if (Object.keys(st.names).length) slot(box, stage(st, Math.max(300, box.clientWidth)))
    }
    if (!on && x?.path?.length > 20) fan($('[data-fan]', el), x.path, x.fan, { ahead: 20, fmt: POINT, name: 'VN-Index', today: dm(x.day), height: 280 })
    const at = (k, f) => { const b = $(`[data-${k}]`, el); if (b) b.onclick = f }
    at('stop', () => run.ctl.abort())
    at('ask', () => this.ask())
    at('replay', () => {
      const mine = this.playing = {}
      box.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })
      replay(box, { names: this.seats(x.names), bots: x.bots, final: { ...this.chair(x), brief: x.final.brief }, call_name: CALL[x.final.call].toLowerCase(), chair: 'Chủ tọa', sides: ['phe-tang', 'phe-giam'].map(k => [k, x.talk[k].say[0]]) }, () => this.playing === mine && box.isConnected).finally(() => { if (this.playing === mine) { this.playing = null; this.draw() } })
    })
  },
  /** Chủ tọa đứng trên thước theo độ nghiêng của cả phòng. */
  chair: x => ({ call: x.final.call === 'half' ? 'avoid' : 'wait', lean: x.mode === 'ai' ? Math.max(-1, Math.min(1, ((x.final.said ?? x.final.p) - x.base) / .2)) : x.lean }),
  live() {
    const names = run.names ?? {}, talk = run.talk
    return html`<div data-stage></div><div class="voices">${Object.entries(names).map(([k, v]) => {
      const b = run.done[k], text = run.live[k]
      if (b || (talk && (k === 'phe-tang' || k === 'phe-giam')) || (text == null && !run.note[k])) return b ? html`<div class="voice"><b>${v}${run.models?.[k] ? html`<small>${run.models[k]}</small>` : ''}</b><span>${this.side(b)}</span><ul class="dots">${b.points.map(p => html`<li>${inline(p, b.odd)}</li>`)}</ul></div>` : ''
      return html`<div class="voice"><b>${v}</b><span></span><p class="live">${text ? text.replace(/^\W*(CHIỀU|XÁC SUẤT|KẾT LUẬN).*$/gmi, '').replace(/<\/?\w*>?/g, '').trim() : run.note[k] ?? 'đang đọc số liệu…'}</p></div>`
    })}</div>${talk ? this.debate(talk, run.models) : ''}`
  },
  side(b) {
    const [c, t] = { good: ['optimistic', 'Nghiêng tăng'], bad: ['cautious', 'Nghiêng giảm'] }[b.stance] ?? ['', 'Đứng giữa']
    return html`<span class="${c}">${t}</span>${b.said != null ? html`<small style="display:block">đoán tăng ${pct(b.said, 0)}</small>` : ''}`
  },
  debate(t, models) {
    const col = (k, name, mood) => html`<div class="camp"><header>${face(k, mood, 42)}<div><h3>${name}</h3>${models?.[k] ? html`<small class="by-model">${models[k]}</small>` : ''}</div></header><ul class="dots">${t[k].say.map(x => html`<li>${inline(x, t[k].odd)}</li>`)}</ul>
      <div class="reply"><h4>Trả lời bên kia</h4>${t[k].back.map(x => html`<p>${inline(x.replace(/^(PHẢN BÁC|NHẮC LẠI|THỪA NHẬN)\s*:\s*/i, (_, w) => `**${w[0].toUpperCase()}${w.slice(1).toLowerCase()}:** `), t[k].odd)}</p>`)}</div></div>`
    return html`<div class="camps">${col('phe-tang', 'Phe tăng', 'good')}${col('phe-giam', 'Phe giảm', 'bad')}</div>`
  },
  told(x) {
    const f = x.final, k = x.fan?.h.indexOf(20), low = x.fan?.q[k][1], high = x.fan?.q[k][5], gap = x.px / x.ma200 - 1, odd = f.odd
    const list = (t, l) => l?.length ? html`<h3>${t}</h3><ul class="dots">${l.map(i => html`<li>${inline(i, odd)}</li>`)}</ul>` : ''
    return html`<div class="ruling"><div><p class="big-h">${CALL[f.call]}</p><p style="max-width:68ch">${inline(f.brief, odd)}</p>${x.models?.['truong-nhom'] ? html`<small class="by-model">${x.models['truong-nhom']}</small>` : ''}
        <dl class="kpis"><div><dt>Khả năng VN-Index cao hơn sau 20 phiên</dt><dd>${pct(f.p, 0)}<small>bình thường ${pct(x.base, 0)}${f.said != null ? `. AI nói ${pct(f.said, 0)}, chưa có thành tích nên chỉ lấy một phần` : ''}</small></dd></div>
          ${low ? html`<div><dt>8 trên 10 lần sẽ nằm trong</dt><dd class="nowrap">${POINT(low)} đến ${POINT(high)}<small>${spct(low / x.px - 1)} đến ${spct(high / x.px - 1)}</small></dd></div>` : ''}
          <div><dt>Mốc phải canh, MA200</dt><dd>${POINT(x.ma200)}<small>chỉ số ${gap >= 0 ? 'cao' : 'thấp'} hơn ${pct(Math.abs(gap))}</small></dd></div></dl>
        ${x.rule && x.rule.call !== f.call ? html`<p class="note" style="margin-top:14px">Quy tắc đã kiểm chứng của phần mềm nói khác: ${CALL[x.rule.call].toLowerCase()}. Khi AI và quy tắc lệch nhau thì nên theo bên thận trọng hơn.</p>` : ''}</div>
        <div class="fan-box" data-fan></div></div>
      <div class="chair">${[['Vì sao', f.why], ['Sai khi', f.wrong], ['Việc nên làm', f.do]].map(([t, l]) => html`<div>${list(t, l)}</div>`)}</div>
      <div data-stage></div>
      <h3 class="part">Hai phe tranh luận</h3>${this.debate(x.talk, x.models)}
      ${this.twins(x)}
      <details class="fold"><summary>Từng ghế đã nói gì</summary><div class="voices">${Object.entries(x.names).filter(([k]) => x.bots[k]).map(([k, v]) => { const b = x.bots[k], c = b.cal, m = x.models?.[k]
        return html`<div class="voice"><b>${v}${m ? html`<small style="display:block;font-weight:400">${m}</small>` : ''}</b><span>${this.side(b)}</span><div><ul class="dots">${b.points.map(p => html`<li>${inline(p, b.odd)}</li>`)}</ul>
          <p class="sub" style="margin-top:4px">${c ? `Thử từ 2015: lúc ghế này nghiêng như hôm nay, VN-Index 20 phiên sau tăng ${pct(c.up, 0)} số lần, trung bình ${spct(c.mean)}. Bình thường là ${pct(x.base, 0)}.` : 'Loại số liệu này chưa đủ lịch sử để đo, nên chỉ có tiếng nói nhỏ.'}</p></div></div>` })}</div></details>
      ${this.log()}
      <p class="sub" style="margin-top:12px;max-width:95ch">Đoán chiều của cả chỉ số rất khó: thử từng năm từ 2015, gộp cả phòng chỉ đúng hơn người luôn nói mức bình thường chừng một phần ba phần trăm. Phần đáng dựa vào là khoảng dao động, mốc MA200 và mức mua. ${x.bots && Object.values(x.bots).some(b => b.odd?.length) || odd?.length ? 'Số gạch chân chấm không có trong dữ liệu bot được xem.' : ''}${x.mode === 'ai' && this.d.crew?.length === 1 ? ' Nối thêm một hãng AI khác ở trang Bot AI thì các ghế chia nhau dùng nhiều hãng, nhờ vậy ít sai giống nhau.' : ''}</p>`
  },
  /** Những phiên quá khứ giống hôm nay nhất và đường đi 20 phiên sau đó. */
  twins(x) {
    const t = x.bots['tien-le']?.twins
    return t?.length ? html`<h3 class="part">Những lần thị trường từng giống hôm nay</h3><ul class="twins">${t.map(r => html`<li><span>${dmy(r.d)}</span>${line(r.path, 104, 34, dir(r.after))}<b class="${dir(r.after)}">${spct(r.after)}</b></li>`)}</ul><p class="sub">Mỗi hình là 20 phiên VN-Index đi sau ngày đó. Giống về đà, độ rộng và biến động, không có nghĩa là sẽ lặp lại.</p>` : ''
  },
  log() {
    const d = this.d, rows = (d.log ?? []).filter(r => r.gone > 0 || r.mode === 'ai'), s = d.score ?? {}, who = Object.entries(s).filter(([, v]) => v.n), name = k => k.replace(/\.ai$/, '') === 'chu-toa' ? 'Chủ tọa' : d.names[k.replace(/\.ai$/, '')]
    return html`<details class="fold"><summary>Các lần họp trước và bảng điểm</summary>
      ${rows.length ? html`<div class="scroll"><table style="width:auto"><thead><tr><th>Phiên</th><th class="l">Họp bằng</th><th class="l">Kết luận</th><th>Đoán tăng</th><th>Từ đó tới nay</th><th class="l">Trong khoảng đã nói</th></tr></thead><tbody>${rows.map(r => html`<tr><td>${dmy(r.day)}</td><td class="l">${r.mode === 'ai' ? 'AI' : 'Số liệu'}</td><td class="l">${CALL[r.call]}</td><td>${pct(r.p, 0)}</td><td class="${dir(r.since)}">${r.since == null ? '–' : html`${spct(r.since)}<small>${r.gone} phiên</small>`}</td><td class="l">${r.low ? spot(r.low, r.high, r.px, r.path?.at(-1)) : ''}</td></tr>`)}</tbody></table></div>`
        : html`<p class="sub" style="margin-top:8px">Mỗi phiên có một lần họp được ghi lại. Từ phiên sau, chỗ này hiện lại từng lần đã nói gì và giá đã đi thế nào.</p>`}
      ${who.length ? html`<h3 style="margin-top:16px">Ai đoán khá hơn, sau 20 phiên</h3><div class="scroll"><table style="width:auto"><thead><tr><th>Ghế</th><th class="l">Bằng</th><th>Số lần</th><th>Điểm đoán</th><th>Luôn nói mức bình thường</th></tr></thead><tbody>${who.map(([k, v]) => html`<tr><td>${name(k)}</td><td class="l">${k.endsWith('.ai') ? 'AI' : 'Số liệu'}</td><td>${num(v.n)}</td><td>${num(v.brier, 3)}</td><td>${num(v.base, 3)}</td></tr>`)}</tbody></table></div><p class="sub">Điểm đoán càng thấp càng tốt. Dưới 20 lần thì chưa nói lên gì.</p>` : ''}</details>`
  },
}
