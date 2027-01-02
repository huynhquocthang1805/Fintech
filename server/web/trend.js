// Trang Xu hướng: thị trường chung, vĩ mô, khối ngoại, ngành và tin tức.
import { $, S, api, dir, dmy, flow, html, icon, lean, link, num, pane, pct, rich, signed, slot, spct } from './lib.js'
import { lineChart } from './charts.js'
import { aiForm, aiIssue, loadAi, story, when } from './ai.js'
import { forum } from './forum.js'
import { line } from './glyph.js'

const STATES = [['down', 'Giảm, dao động mạnh'], ['', 'Trầm lắng'], ['up', 'Tăng, lan tỏa rộng']]

export const trend = {
  d: null, note: null, chart: null, run: null, timer: 0,
  async show(el) {
    el.innerHTML = html`<h1 class="hide">Xu hướng</h1><div class="workspace trends">${S.m === 'vn' ? html`<section class="cell panel forum" data-forum><p class="sub busy">Đang mời các bot vào phòng họp</p></section>` : ''}<div class="stack" data-body><p class="cell sub busy">Đang gom vĩ mô, khối ngoại, ngành và tin tức</p></div></div>`
    if (S.m === 'vn') forum.show($('[data-forum]', el))
    await loadAi().catch(() => {})
    this.note = await api('outlook').catch(() => null)
    await this.load()
  },
  hide() { forum.hide(); clearTimeout(this.timer); this.chart?.destroy(); this.chart = null },
  paint() {},
  async load() {
    const m = S.m, d = await api('trend')
    if (S.m !== m || S.view !== 'xu-huong') return
    this.d = d
    this.draw()
    if (d.busy) this.timer = setTimeout(() => this.load().catch(() => {}), 1500)
  },
  draw() {
    const d = this.d, vn = d.market === 'vn'
    this.chart?.destroy(); this.chart = null
    slot($('[data-body]'), html`<div class="split ${vn ? 'two' : ''}"><section class="cell panel">${vn ? general(d) : coins(d)}</section>${vn ? html`<section class="cell panel">${foreign(d.flows)}</section>` : ''}</div>
      <section class="cell panel" data-note></section>
      <section class="panel"><div class="cell" style="padding-bottom:4px"><h2>Vĩ mô thế giới${vn ? ' và tỷ giá' : ''}</h2></div><div class="scroll">${world(d)}</div></section>
      ${vn && d.sectors?.length ? html`<section class="panel"><div class="cell" style="padding-bottom:4px"><h2>Ngành nào đang khỏe</h2><p class="sub">Xếp theo điểm trung bình của bot học máy.${sectorPast(d.sector_past)}</p></div><div class="scroll">${sectors(d)}</div></section>` : ''}
      ${press(d.news)}
      ${d.trend ? html`<section class="panel"><div class="cell" style="padding-bottom:4px"><h2>Từng thuật toán đang đọc gì</h2><p class="sub">Hai cột cuối là độ liên hệ đo trên giá thật từ 2013 tới nay, từ 0 (không liên quan) tới 1 (báo trước hoàn hảo). Gần như không thước đo nào đoán được chiều của cả thị trường, nhưng nhiều thước đo báo trước được lúc nào sóng gió.</p></div><div class="scroll">${engines(d)}</div></section>` : ''}`)
    this.drawNote()
    if (d.trend) {
      const t = d.trend, el = $('[data-breadth]')
      this.chart = lineChart(el, $('[data-breadth-legend]'), t.days, [{ name: 'Tỷ lệ mã trên MA50', color: 'mine', data: t.breadth_path }], { format: v => pct(v, 0) })
      requestAnimationFrame(() => requestAnimationFrame(() => { const x = $('.strip'); if (x && this.chart) x.style.marginInlineEnd = this.chart.axis() + 'px' }))
    }
  },
  drawNote() {
    const el = $('[data-note]'), n = this.note, run = this.run
    if (!el) return
    pane(el, html`<div class="bar"><h2 class="section-title">${icon('bot')}Bot xu hướng tổng hợp</h2>${run ? html`<span class="sub busy" role="status">${run.step}</span><button class="slim end" data-stop>Dừng</button>` : html`<button class="slim end" data-write>${!S.ai?.ready ? 'Kết nối AI' : n ? 'Viết lại' : 'Nhờ bot viết'}</button>`}</div>`,
      html`${run?.text ? html`<div class="prose">${rich(run.text)}</div>` : this.error ? aiIssue(this.error, this.errorKind) : n && !run ? html`<div class="prose ${n.parts.length ? 'quad' : ''}">${n.parts.length ? n.parts.map(([k, v]) => html`<div><h3>${k}</h3>${rich(v, n.odd)}</div>`) : rich(n.text, n.odd)}</div><p class="sub">${n.model}, ${when(n.at)}.${n.odd.length ? ' Số gạch chân chấm không có trong dữ liệu, đừng dựa vào.' : ''}</p>`
      : run ? '' : html`<p class="sub" style="margin-top:6px;max-width:85ch">Bot đọc mọi số liệu ở trang này cùng các tin đang được nhắc nhiều, rồi ghép thành một bức tranh dễ hiểu kèm điều cần theo dõi.</p>`}`)
    const w = $('[data-write]', el), s = $('[data-stop]', el)
    if (w) w.onclick = () => this.write()
    if (s) s.onclick = () => run.ctl.abort()
  },
  async write() {
    if (!S.ai?.ready) return aiForm(async () => { await loadAi(true); this.drawNote(); if (S.ai.ready) this.write() })
    const run = this.run = { ctl: new AbortController(), step: 'Đang đọc số liệu', text: '' }
    this.error = ''
    this.drawNote()
    try {
      for await (const e of flow('outlook', {}, run.ctl.signal)) {
        if (e.k === 'step') run.step = e.t
        if (e.k === 'wait') run.step = `Đợi ${e.s} giây vì dịch vụ AI giới hạn`
        if (e.k === 'text') { run.text += e.t; run.step = 'Đang viết' }
        if (e.k === 'done') this.note = e
        this.drawNote()
      }
    } catch (e) { this.errorKind = e.kind; this.error = e.name === 'AbortError' ? 'Đã dừng.' : e.message }
    this.run = null
    this.drawNote()
  },
}

/** Bốn ngành đứng đầu từng hơn các ngành khác bao nhiêu, và hai năm gần nhất còn được vậy không. */
function sectorPast(k) {
  if (!k) return ''
  const y = Object.entries(k.years), late = y.slice(-2), now = late.reduce((a, [, v]) => a + v, 0) / late.length
  return ` Thử trên ${y[0][0]} đến ${y.at(-1)[0]}, bốn ngành đứng đầu hơn mức trung bình các ngành khoảng ${pct(k.year, 0)} mỗi năm trước phí${now < k.year / 3 ? `, nhưng riêng ${late.map(x => x[0]).join(' và ')} ${now > .01 ? `chỉ hơn ${pct(now, 0)}` : 'thì không hơn'}` : ''}.`
}

function general(d) {
  const v = d.verdict, t = d.trend
  if (!v) return html`<h2>Thị trường chung</h2><p class="sub ${d.busy ? 'busy' : ''}" style="margin-top:6px">${d.step || d.error || 'Chưa có số liệu.'}</p>`
  const name = ['Bất lợi', 'Bất lợi', 'Chưa rõ hướng', 'Thuận lợi', 'Thuận lợi'][v.step], tone = v.step < 2 ? 'down' : v.step > 2 ? 'up' : '', risk = d.cal.vol[v.risk], top = t.states.indexOf(Math.max(...t.states))
  return html`<div class="verdict ${tone || 'flat'}"><p>Bối cảnh cho 20 phiên tới</p><p class="big-v">${name}</p></div>
    <div class="steps" role="img" aria-label="Mức ${v.step + 1} trên ${v.steps}">${Array.from({ length: v.steps }, (_, i) => html`<i class="${i === v.step ? 'on' : ''}"></i>`)}</div><div class="ends"><span>Xấu nhất</span><span>Tốt nhất</span></div>
    <p style="margin-top:12px;max-width:70ch">Những lần điểm ở mức này từ 2018, 20 phiên sau ${d.index} tăng <b>${pct(v.up, 0)}</b> số lần, trung bình <b class="${dir(v.mean)}">${spct(v.mean)}</b>. Liên hệ này yếu, nên dùng để chỉnh quy mô lệnh, đừng dùng để đoán đỉnh đáy.${v.macro ? '' : ' Đang thiếu số liệu vĩ mô nên điểm chỉ tính từ thị trường trong nước.'}</p>
    <dl class="kpis"><div><dt>Rủi ro 20 phiên tới</dt><dd>${['Thấp', 'Vừa', 'Cao'][v.risk]}<small>thường có lúc giảm ${pct(-risk.mean)}, 1 trong 10 lần quá ${pct(-risk.bad, 0)}</small></dd></div>
      <div><dt>Trạng thái thị trường</dt><dd class="${STATES[top][0]}">${STATES[top][1]}<small>xác suất ${pct(t.states[top], 0)}</small></dd></div>
      <div><dt>Mã nằm trên MA50</dt><dd>${pct(t.breadth, 0)}<small>${spct(t.dbreadth, 0)} so với 10 phiên trước</small></dd></div></dl>
    <div class="legend" data-breadth-legend style="margin-top:18px;min-height:20px"></div><div class="chart short" data-breadth></div>
    <div class="strip" role="img" aria-label="Trạng thái thị trường 120 phiên qua">${t.path.map((p, i) => { const k = p.indexOf(Math.max(...p)); return html`<i class="${STATES[k][0]}" title="${dmy(t.days[i])}: ${STATES[k][1]}"></i>` })}</div>
    <p class="sub">Dải dưới biểu đồ là trạng thái từng phiên: xanh là tăng, đỏ là giảm và dao động mạnh, xám là trầm lắng.</p>`
}
function coins(d) {
  const m = d.mood, s = d.side
  return html`<p class="lab">Tâm lý thị trường crypto</p><p class="hero">${m ? `${num(m.value)}, ${m.label}` : 'Chưa lấy được'}</p>
    ${m ? html`<div class="meter"><i style="left:${m.value}%"></i></div><div class="ends"><span>Sợ hãi</span><span>Tham lam</span></div><p style="margin-top:10px">Khoảng một tuần trước là ${num(m.week)}.</p>` : ''}
    ${s ? html`<p style="margin-top:6px">Bitcoin đang ${s[0] ? 'trên' : 'dưới'} MA50 và ${s[1] ? 'trên' : 'dưới'} MA200.</p>` : ''}
    <p class="sub" style="margin-top:10px">Phần học máy và xếp hạng ngành hiện chỉ có cho cổ phiếu Việt Nam, vì chưa đủ dữ liệu crypto để kiểm chứng.</p>`
}

const COIN = { DGS10: 'Lợi suất Mỹ tăng thì tiền rời tài sản rủi ro như crypto.', DTWEXBGS: 'USD mạnh thường là lúc crypto khó tăng.', DCOILBRENTEU: 'Dầu tăng mạnh dễ đẩy lạm phát và lãi suất lên.', GOLD: 'Vàng tăng nhanh thường là lúc nhà đầu tư tìm chỗ trú.' }
function world(d) {
  const vn = S.m === 'vn', board = vn ? d.board : d.board.filter(x => x.id !== 'USDVND')
  const unit = x => x.id === 'USDVND' || x.id === 'GOLD' || x.id === 'SP500' ? num(x.value) : num(x.value, 2)
  return html`<table><thead><tr><th>Chỉ số</th><th>Hiện tại</th><th>Thay đổi</th><th>Một năm</th><th class="l">${vn ? 'Tác động lên cổ phiếu Việt Nam' : 'Ý nghĩa với crypto'}</th></tr></thead><tbody>${board.map(x => x.error ? html`<tr><td>${x.name}</td><td colspan="4" class="l sub">Chưa lấy được</td></tr>` : html`<tr><td>${x.name}<small>${dmy(x.at)}</small></td>
    <td>${unit(x)}${x.unit === '%' ? '%' : ''}</td><td>${x.level ? signed(x.change, 2) : spct(x.change)}<small>${x.span} phiên</small></td><td>${line(x.path, 96, 28)}</td>
    <td class="l wrap">${vn && x.push != null ? html`<span class="score" style="grid-template-columns:72px auto">${lean(x.push, 2)}<span>${x.push > .35 ? 'Đang đỡ' : x.push < -.35 ? 'Đang cản' : 'Không đáng kể'}</span></span>` : ''}<small>${vn ? x.why : COIN[x.id] ?? x.why}</small></td></tr>`)}</tbody></table>
    ${vn && d.wind != null ? html`<p class="cell sub" style="padding-top:8px">Gộp năm lực trên: ${signed(d.wind, 2)}. ${(k => `Từ 2018, lúc điểm vĩ mô thuộc nhóm ${['thấp', 'giữa', 'cao'][k]}, VN-Index 20 phiên sau tăng ${pct(d.cal.macro.bins[k].up, 0)} số lần.`)(d.cal.macro.edges.filter(e => d.wind > e).length)}</p>` : ''}`
}

const bn = v => `${signed(v)} tỷ`
function foreign(f) {
  if (!f) return html`<h2>Khối ngoại</h2><p class="sub" style="margin-top:6px">Chưa lấy được số liệu.</p>`
  const v = f.path, w = 440, h = 120, top = Math.max(...v.map(x => Math.abs(x[1])), 1), b = w / v.length
  return html`<h2>Khối ngoại trên HOSE</h2><p style="margin-top:4px">${f.run > 0 ? 'Mua' : 'Bán'} ròng <b>${Math.abs(f.run)} phiên</b> liên tiếp, phiên ${dmy(f.day)} <b class="${dir(f.last)}">${bn(f.last)}</b>.</p>
    <dl class="kpis" style="margin-top:10px">${[['5 phiên', f.d5], ['20 phiên', f.d20], ['60 phiên', f.d60]].map(([k, x]) => html`<div><dt>${k}</dt><dd class="${dir(x)}">${bn(x)}</dd></div>`)}</dl>
    <svg class="plot" viewBox="0 0 ${w} ${h}" role="img" aria-label="Mua bán ròng 60 phiên qua" style="margin-top:12px"><line class="zero" x1="0" x2="${w}" y1="${h / 2}" y2="${h / 2}"/>${v.map(([d, x], i) => { const z = Math.abs(x) / top * (h / 2 - 4); return html`<rect x="${(i * b + 1).toFixed(1)}" width="${(b - 2).toFixed(1)}" y="${(x > 0 ? h / 2 - z : h / 2).toFixed(1)}" height="${Math.max(1, z).toFixed(1)}" fill="var(--${x > 0 ? 'up' : 'down'})"><title>${dmy(d)}: ${bn(x)}</title></rect>` })}</svg>
    ${f.buy.length ? html`<p style="margin-top:12px"><span class="sub">${f.span} phiên qua mua nhiều nhất</span><br>${f.buy.map(([s, x], i) => html`${i ? ', ' : ''}${link(s)} <span class="up">${num(x)}</span>`)} tỷ</p>` : ''}
    ${f.sell.length ? html`<p style="margin-top:6px"><span class="sub">Bán nhiều nhất</span><br>${f.sell.map(([s, x], i) => html`${i ? ', ' : ''}${link(s)} <span class="down">${num(-x)}</span>`)} tỷ</p>` : ''}`
}

function sectors(d) {
  const all = d.sectors, has = all.some(s => s.foreign != null)
  return html`<table><thead><tr><th>Ngành</th><th>Điểm học máy</th><th>20 phiên</th><th>60 phiên</th><th>120 phiên</th><th>Trên MA50</th>${has ? html`<th>Khối ngoại 5 phiên</th>` : ''}<th class="l">Mã đứng đầu ngành</th></tr></thead>
    <tbody>${all.map(s => html`<tr><td>${s.name}<small>${s.n} mã</small></td><td><span class="score">${lean(s.score - .5, .4)}<span>${num(s.score * 100)}</span></span></td>${['r20', 'r60', 'r120'].map(k => html`<td class="${dir(s[k])}">${spct(s[k])}</td>`)}<td>${pct(s.above, 0)}</td>
    ${has ? html`<td class="${dir(s.foreign)}">${s.foreign == null ? '–' : bn(s.foreign)}</td>` : ''}<td class="l">${s.top.map((x, i) => html`${i ? ', ' : ''}${link(x)}`)}</td></tr>`)}</tbody></table>
    <p class="cell sub" style="padding-top:8px">Cột 20, 60, 120 phiên là phần hơn kém so với trung bình cả thị trường.</p>`
}

function press(n) {
  if (!n) return html`<section class="cell panel"><h2>Tin tức 7 ngày</h2><p class="sub" style="margin-top:6px">Chưa lấy được tin.</p></section>`
  const feel = v => v > .12 ? ['up', 'nghiêng tốt'] : v < -.12 ? ['down', 'nghiêng xấu'] : ['', 'cân bằng'], line = x => { const [c, t] = feel(x.index); return html`<tr><td>${x.name}</td><td>${num(x.n)}</td><td class="up">${num(x.good)}</td><td class="down">${num(x.bad)}</td><td><span class="score">${lean(x.index, .5)}<span>${signed(x.index, 2)}</span></span></td><td class="l ${c}">${t}</td></tr>` }
  return html`<div class="split two"><section class="panel"><div class="cell" style="padding-bottom:4px"><h2>Tin tức 7 ngày: ${feel(n.all.index)[1]}</h2><p class="sub">${num(n.all.n)} tin từ CafeF, VnExpress${S.m === 'crypto' ? ', Cointelegraph' : ''}, máy chấm từng tin theo cụm từ tài chính, tin mới nặng ký hơn. Thử trên 1.500 tin có người gán nhãn: khi máy nói tốt hay xấu cho một tin có chiều thì đúng khoảng 9 trên 10, nhưng còn bỏ sót nhiều.</p></div>
      <div class="scroll"><table><thead><tr><th>Nhóm và chủ đề</th><th>Tin</th><th>Tốt</th><th>Xấu</th><th>Sắc thái</th><th class="l"><span class="hide">Nhận định</span></th></tr></thead><tbody>${n.groups.map(line)}${n.topics.map(line)}</tbody></table></div>
      ${n.tags.length ? html`<div class="cell"><p class="sub" style="margin-bottom:6px">Mã lên báo nhiều</p><div class="tags">${n.tags.map(t => html`<a href="#phan-tich/${S.m === 'crypto' ? t.symbol + 'USDT' : t.symbol}">${t.symbol} <span class="${dir(Math.abs(t.index) < .12 ? 0 : t.index)}">${num(t.n)} tin</span></a>`)}</div></div>` : ''}</section>
    <section class="cell panel"><h2>Chuyện đang được nhắc nhiều</h2><ul class="news" style="margin-top:4px">${n.stories.slice(0, 9).map(story)}</ul></section></div>`
}

function engines(d) {
  const t = d.trend, r = d.rel, top = t.states.indexOf(Math.max(...t.states)), k = (key, i) => r[key] ? num(Math.abs(r[key][i]), 2) : ''
  const rows = [
    ['Mô hình Markov ẩn', 'Đoán thị trường đang ở trạng thái nào từ lãi/lỗ, biến động và độ lan tỏa', STATES[top][1], 'hmm'],
    ['Bộ lọc Kalman', 'Tách xu hướng khỏi nhiễu, đo độ dốc', t.kalman > 1 ? `Dốc lên rõ (${num(t.kalman, 1)})` : t.kalman < -1 ? `Dốc xuống rõ (${num(t.kalman, 1)})` : `Dốc chưa rõ (${num(t.kalman, 1)})`, 'kalman'],
    ['Dò điểm đổi chế độ Bayes', 'Tìm lúc nhịp thị trường đổi hẳn', `Nhịp hiện tại kéo dài khoảng ${num(t.run)} phiên`, 'run'],
    ['Hồi quy HAR', 'Dự báo biến động 20 phiên tới', `Cao hơn ${pct(t.vol_pct, 0)} thời gian trong quá khứ`, 'vol'],
    ['Tỷ lệ hấp thụ (PCA)', 'Các mã có đang cùng chạy một hướng không, càng cao càng dễ rơi dây chuyền', `${pct(t.absorb, 0)}, cao hơn ${pct(t.absorb_pct, 0)} thời gian`, 'absorb'],
    ['Độ phân tán', 'Khoảng cách giữa mã mạnh và mã yếu, càng rộng thì chọn mã càng quan trọng', pct(t.disp), 'disp'],
    ['Độ lan tỏa', 'Bao nhiêu mã nằm trên MA50', pct(t.breadth, 0), 'breadth'],
    ['Tỷ số phương sai', 'Trên 1 là giá có đà, dưới 1 là giá hay đảo chiều', `${num(t.vr, 2)}, ${t.vr > 1.08 ? 'đang có đà' : t.vr < .92 ? 'hay đảo chiều' : 'gần ngẫu nhiên'}`, ''],
    ['Điểm vĩ mô', 'Gộp USD, lợi suất Mỹ, S&P 500, VIX và tỷ giá', d.wind == null ? 'Thiếu số liệu' : signed(d.wind, 2), 'macro'],
    ['Điểm nội tại', 'Gộp đà 120 phiên, vị trí so với MA200, độ lan tỏa và Kalman', signed(t.inner, 2), 'inner'],
  ]
  return html`<table><thead><tr><th>Thuật toán</th><th class="l">Số đọc hiện tại</th><th>Báo trước chiều giá</th><th>Báo trước biến động</th></tr></thead><tbody>${rows.map(([n, why, now, key]) => html`<tr><td class="wrap">${n}<small>${why}</small></td><td class="l wrap">${now}</td><td>${key ? k(key, 0) : ''}</td><td>${key ? k(key, 1) : ''}</td></tr>`)}</tbody></table>`
}

