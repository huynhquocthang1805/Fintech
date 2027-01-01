// Trang Cài đặt: điện thoại, thông báo, sao lưu, phí và giới hạn rủi ro, AI, giao diện.
import { $, $$, AWAY, S, api, attempt, clock, copy, dayName, html, icon, num, parse, plainNum, seg, slot, toast } from './lib.js'
import { keep, read, ring, sound, voices } from './voice.js'

const field = (k, label) => html`<label><span>${label}</span><input name="${k}" inputmode="decimal" autocomplete="off" value="${plainNum(S.st.conf[k])}"></label>`
const flip = (name, on, label, sub) => html`<label class="switch"><input type="checkbox" role="switch" data-flip="${name}" ${on ? html`checked` : ''}><span><b>${label}</b>${sub ? html`<small>${sub}</small>` : ''}</span></label>`
const when = t => t ? `${clock(t)} ${dayName(t).toLowerCase()}` : 'chưa lần nào'

/** Mã QR vẽ bằng một đường duy nhất, nền trắng ở cả giao diện tối để máy ảnh đọc được. */
export async function qr(text) {
  const { default: make } = await import('./vendor/qrcode.js'), q = make(0, 'M')
  q.addData(text)
  q.make()
  const n = q.getModuleCount()
  let d = ''
  for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (q.isDark(r, c)) { let w = 1; while (c + w < n && q.isDark(r, c + w)) w++; d += `M${c} ${r}h${w}v1h-${w}z`; c += w - 1 }
  return html`<svg class="qr" viewBox="-4 -4 ${n + 8} ${n + 8}" role="img" aria-label="Mã QR"><rect x="-4" y="-4" width="${n + 8}" height="${n + 8}" fill="#fff"/><path d="${d}" fill="#000"/></svg>`
}

export const settings = {
  p: null, v: null, desk: null, about: null, timer: 0,
  async show(el) {
    const links = AWAY ? [['phone', 'Điện thoại'], ['sound', 'Âm thanh'], ['conf', 'Phí và rủi ro'], ['look', 'Giao diện']]
      : [['phone', 'Điện thoại'], ['push', 'Thông báo'], ['vault', 'Sao lưu'], ['conf', 'Phí và rủi ro'], ['ai', 'AI'], ['look', 'Giao diện']]
    el.innerHTML = html`<div class="workspace preferences">
      <div class="bar jump-bar"><h1 class="section-title">${icon('cai-dat')}Cài đặt</h1>
        <nav aria-label="Các mục cài đặt">${links.map(([k, label]) => html`<button data-jump="${k}">${label}</button>`)}</nav></div>
      <div class="split half setup">
        <div class="stack"><section class="panel cell" data-phone></section><section class="panel cell" data-push></section>
          <section class="panel cell" data-vault></section><section class="panel cell" data-room></section></div>
        <div class="stack"><section class="panel cell" data-conf></section><section class="panel cell" data-ai></section>
          <section class="panel cell" data-look></section><section class="panel cell" data-sound></section></div>
      </div></div>`
    for (const b of $$('[data-jump]', el)) b.onclick = () => {
      const target = $(`[data-${b.dataset.jump}]`, el)
      target.tabIndex = -1
      target.scrollIntoView({ block: 'start' })
      target.focus({ preventScroll: true })
    }
    this.conf()
    this.look()
    this.noise()
    if (AWAY) {
      $('[data-phone]').innerHTML = html`<h2 class="section-title">${icon('phone')} Đang mở trên điện thoại</h2><p style="margin-top:6px;max-width:60ch">Mọi số ở đây lấy thẳng từ máy tính của bạn. Ghi lệnh trên điện thoại là máy tính có ngay. Muốn gọn thì bấm Chia sẻ rồi chọn Thêm vào màn hình chính.</p><p class="sub" style="margin-top:8px">Ghép máy, thông báo, sao lưu và kết nối AI chỉnh ở phần Cài đặt trên máy tính.</p>`
      for (const k of ['push', 'vault', 'room', 'ai']) $(`[data-${k}]`).hidden = true
      return
    }
    for (const k of ['phone', 'push', 'vault', 'room', 'ai']) {
      slot($(`[data-${k}]`, el), html`<p class="sub busy" role="status">Đang tải cài đặt</p>`)
    }
    const [about, ai, desk] = await Promise.all([api('about').catch(() => ({})), api('ai').catch(() => null), window.desktop?.get().catch(() => ({})), this.phone(), this.vault(), this.room()])
    if (S.view !== 'cai-dat') return
    S.ai = ai ?? S.ai
    this.about = about
    this.desk = desk
    if (ai) this.ai()
    else this.unavailable('ai', 'AI cho các bot', async () => {
      S.ai = await api('ai')
      this.ai()
      if (S.ai.upgradeNotice) import('./ai.js').then(m => m.upgradeNotice(S.ai))
    })
    if (ai?.upgradeNotice) import('./ai.js').then(m => m.upgradeNotice(ai))
    this.look()
  },
  hide() { clearTimeout(this.timer) },
  saved() { this.conf(); this.ai() },

  unavailable(k, title, retry) {
    const el = $(`[data-${k}]`)
    if (!el || S.view !== 'cai-dat') return
    slot(el, html`<h2 class="section-title">${icon('warn')}${title}</h2><div class="bar"><p class="sub" role="status">Chưa tải được cài đặt.</p><button class="slim" data-retry>Thử lại</button></div>`)
    $('[data-retry]', el).onclick = () => attempt(retry)
  },

  // ----- điện thoại -----
  async phone() {
    clearTimeout(this.timer)
    const d = await api('phone').catch(() => null)
    if (S.view !== 'cai-dat') return
    if (!d) {
      this.unavailable('phone', 'Mở trên điện thoại', () => this.phone())
      this.unavailable('push', 'Báo về điện thoại', () => this.phone())
      return
    }
    const had = this.p?.door.phones.length
    this.p = d
    await this.drawPhone()
    this.drawPush()
    if (had != null && d.door.phones.length > had) toast(`Đã ghép ${d.door.phones.at(-1).name}.`)
    if (d.door.on) this.timer = setTimeout(() => this.phone(), 4000)      // chờ điện thoại quét mã, mã hết hạn thì tự đổi mã mới
  },
  async drawPhone() {
    const d = this.p.door, code = d.link && await qr(d.link)
    slot($('[data-phone]'), html`<h2 class="section-title">${icon('phone')} Mở trên điện thoại</h2><p class="sub" style="max-width:62ch;margin-top:4px">Điện thoại cùng Wi-Fi với máy tính mở được đúng sổ này: xem giá trực tiếp, ghi lệnh, đặt cảnh báo. Máy tính phải đang mở phần mềm. Dữ liệu chỉ đi trong mạng nhà bạn.</p>
      ${flip('door', d.on, 'Cho điện thoại vào sổ')}
      ${d.on && d.address ? html`<div class="pairing">${code}<div><p><b>Quét mã này bằng máy ảnh của điện thoại.</b></p><p class="sub" style="margin-top:6px">Không quét được thì mở <b class="where">${d.address}</b> trên điện thoại rồi nhập mã</p><p class="code">${d.code.slice(0, 4)} ${d.code.slice(4)}</p><p class="sub">Mã dùng một lần, tự đổi sau 10 phút.</p></div></div>
        <details class="fold"><summary>Điện thoại không mở được</summary><ul class="dots"><li>Lần đầu bật, Windows hỏi có cho phần mềm qua tường lửa không. Bấm Cho phép (Allow access), nhớ chọn mạng riêng (Private).</li><li>Điện thoại phải dùng chung Wi-Fi với máy tính, tắt 4G và VPN. Wi-Fi khách, quán cà phê, ký túc xá thường chặn các máy thấy nhau.</li><li>Lỡ bấm Chặn thì mở Windows Security, Firewall, Allow an app, rồi đánh dấu Private cho Python của T - Trading.</li></ul></details>` : ''}
      ${d.on && !d.address ? html`<p class="err" style="margin-top:8px">Máy tính chưa nối mạng Wi-Fi nên điện thoại chưa vào được.</p>` : ''}${!d.on && d.error ? html`<p class="err" style="margin-top:8px">Chưa mở được cổng cho điện thoại: ${d.error}</p>` : ''}
      ${d.phones.length ? html`<h3 style="margin-top:16px">Máy đã ghép</h3><ul class="list">${d.phones.map(p => html`<li><span>${p.name}<small style="display:block">ghép ${when(p.at)}, dùng lần cuối ${when(p.seen)}</small></span><button class="slim end" data-unpair="${p.id}">Bỏ ghép</button></li>`)}</ul>` : ''}`)
    this.bind()
  },
  // ----- thông báo -----
  async drawPush() {
    const d = this.p.push, code = d.on && await qr(d.url)
    slot($('[data-push]'), html`<h2 class="section-title">${icon('bell')} Báo về điện thoại</h2><p class="sub" style="max-width:62ch;margin-top:4px">Chạm dừng lỗ, chạm cảnh báo giá, lệnh luyện tập khớp, tin lớn về mã bạn giữ và bản tin mỗi ngày sẽ hiện thành thông báo, kể cả khi bạn ở ngoài đường. Dùng app ntfy miễn phí, không cần tài khoản.</p>
      ${flip('push', d.on, 'Gửi thông báo về điện thoại')}
      ${d.on ? html`<div class="pairing">${code}<div><ol class="dots" style="list-style:decimal"><li>Cài app <b>ntfy</b> từ App Store hoặc Google Play.</li><li>Bấm dấu cộng, dán tên kênh dưới đây.</li><li>Quay lại đây bấm Gửi thử.</li></ol><p class="code small">${d.topic}</p><div class="bar"><button class="slim" data-copy="${d.topic}">Chép tên kênh</button><button class="slim" data-try>Gửi thử</button><button class="slim quiet" data-renew>Đổi kênh</button></div></div></div>
        ${flip('night', d.night, 'Im lặng từ 22 giờ đến 7 giờ', 'Riêng thủng dừng lỗ thì vẫn báo')}<p class="sub" style="margin-top:8px;max-width:62ch">Ai biết tên kênh thì đọc được thông báo, nên thông báo chỉ có mã và giá, không có số tiền của bạn. Lỡ lộ thì bấm Đổi kênh.</p>${d.error ? html`<p class="err">Lần gửi gần nhất bị lỗi: ${d.error}</p>` : ''}` : ''}`)
    this.bind()
  },
  // ----- sao lưu -----
  async vault() {
    const v = this.v = await api('vault').catch(() => null)
    if (S.view !== 'cai-dat') return
    if (v) this.drawVault()
    else this.unavailable('vault', 'Sao lưu', () => this.vault())
  },
  drawVault() {
    const v = this.v
    slot($('[data-vault]'), html`<h2 class="section-title">${icon('vault')} Sao lưu</h2>${flip('vault', v.on !== false, 'Tự sao lưu mỗi ngày', 'Một bản khi mở phần mềm, một bản sau khi thị trường đóng cửa, giữ 30 ngày')}
      <p class="sub" style="margin-top:8px">Lần gần nhất ${when(v.last)}${v.count ? `, đang có ${num(v.count)} bản` : ''}. Nơi cất: <span class="where">${v.folder}</span></p>${v.error ? html`<p class="err">Lần gần nhất chưa lưu được: ${v.error}</p>` : ''}
      <div class="bar" style="margin-top:10px"><button class="slim" data-save-now>Sao lưu ngay</button><a class="button slim" href="/api/backup?market=${S.m}" download>Tải một bản về</a><label class="button slim file"><input type="file" accept=".db" data-restore><span>Khôi phục từ bản sao lưu</span></label></div>
      <p class="sub" style="margin-top:8px;max-width:62ch">Bản sao lưu có mọi lệnh, nhật ký, cảnh báo và chiến lược đã lưu. Khóa AI và các máy đã ghép không nằm trong đó.</p>`)
    this.bind()
  },
  // ----- dọn dữ liệu -----
  async room() {
    const r = await api('tidy').catch(() => null)
    if (S.view !== 'cai-dat') return
    if (r) this.drawRoom(r)
    else this.unavailable('room', 'Dữ liệu trên máy', () => this.room())
  },
  drawRoom(r) {
    const mb = x => x < 1e5 ? `${num(x / 1e3)} KB` : `${num(x / 1e6, x < 1e7 ? 1 : 0)} MB`
    slot($('[data-room]'), html`<h2 class="section-title">${icon('disk')} Dữ liệu trên máy</h2><p style="margin-top:6px">Đang dùng <b>${mb(r.size)}</b>${r.waiting ? `, trong đó có ${num(r.waiting)} mã bạn chỉ ghé xem` : ''}.</p>
      <p class="sub" style="margin-top:4px;max-width:62ch">Mã chỉ ghé xem mà ${r.days} ngày không mở lại thì tự xóa khỏi máy: lịch sử giá, tin riêng, kết luận của hội đồng bot. Mã đã từng mua hoặc bán (sổ thật, luyện tập, bot đấu), đang theo dõi, có cảnh báo hoặc nằm trong tab của bạn thì giữ nguyên. Lệnh, tiền và nhật ký không bao giờ bị xóa.</p>
      <p class="sub" style="margin-top:8px">Lần dọn gần nhất ${when(r.last)}${r.last ? r.n ? `, bỏ ${num(r.n)} mã, bớt ${mb(r.freed)}` : ', chưa có gì phải bỏ' : ''}.</p>
      ${r.waiting ? html`<div class="bar" style="margin-top:10px"><button class="slim" data-wipe-seen>Xóa ngay các mã chỉ ghé xem</button></div>` : ''}`)
  },
  // ----- phí, rủi ro -----
  conf() {
    slot($('[data-conf]'), html`<form novalidate data-money><h2 class="section-title">${icon('fees')} Phí, thuế và giới hạn rủi ro ${S.m === 'vn' ? 'cổ phiếu' : 'crypto'}</h2><div class="fields" style="margin-top:12px">${field('fee_buy', 'Phí mua (%)')}${field('fee_sell', 'Phí bán (%)')}${field('tax_sell', 'Thuế khi bán (%)')}${field('risk', 'Mất tối đa mỗi lệnh (% tài sản)')}${field('max_weight', 'Tỷ trọng tối đa mỗi mã (%)')}${field('max_risk', 'Tổng rủi ro đang mở tối đa (%)')}</div>
      <p class="err" role="alert" style="margin-top:10px"></p><div class="bar" style="margin-top:12px"><button class="primary">Lưu</button><span class="sub">${S.book === 'paper' ? 'Đang chỉnh cho tài khoản luyện tập.' : 'Áp dụng cho lệnh ghi từ bây giờ, lệnh cũ giữ nguyên phí đã ghi.'}</span></div></form>`)
    const f = $('[data-money]')
    f.onsubmit = async e => {
      e.preventDefault()
      $('.err', f).textContent = ''
      const save = $('button.primary', f)
      save.disabled = true
      save.textContent = 'Đang lưu…'
      try {
        S.st.conf = await api('conf', { body: Object.fromEntries(Object.keys(S.st.conf).map(k => [k, parse(f.elements[k].value)])) })
        toast('Đã lưu cài đặt.')
      } catch (x) { $('.err', f).textContent = x.message }
      finally { save.disabled = false; save.textContent = 'Lưu' }
    }
  },
  ai() {
    const a = S.ai
    slot($('[data-ai]'), html`<h2 class="section-title">${icon('bot')} AI cho các bot</h2><p class="ai-plan">${a?.ready ? `${a.name}. ${a.summary}.${a.used ? ` Hôm nay ${num(a.used.in + a.used.out)} token trong ${num(a.used.calls)} lần gọi.` : ''}` : 'Chưa kết nối. Có lựa chọn miễn phí.'}</p>
      <p class="sub" style="margin-top:4px;max-width:62ch">Khi đã kết nối, mỗi ngày phần mềm tự gọi AI ba lần: hai bản tin và một lần cho bot AI trong cuộc đấu tiền ảo. Tắt được ở trang Bot AI.</p><div style="margin-top:10px"><button class="slim" data-ai-open>${a?.ready ? 'Đổi hoặc ngắt' : 'Kết nối AI'}</button></div>`)
    const b = $('[data-ai-open]')
    if (b) b.onclick = () => import('./ai.js').then(m => m.aiForm(() => this.ai()))
  },
  /** Tiếng báo và giọng đọc, mỗi máy một kiểu nên lưu ngay trên máy đang mở. */
  async noise(list) {
    const el = $('[data-sound]')
    if (!el?.isConnected) return
    if (!list) voices().then(got => this.noise(got))      // hỏi máy có giọng nào mất tới hơn một giây, phần còn lại hiện trước
    slot(el, html`<h2 class="section-title">${icon('tieng')} Âm thanh và giọng đọc</h2>${flip('sound', sound.on, 'Tiếng báo', 'Khớp mua, khớp bán, chạm cảnh báo, chạm dừng lỗ, tin lớn, mỗi loại một tiếng')}
      <label style="max-width:300px;margin-top:12px;display:block"><span>Âm lượng</span><input type="range" min="0.05" max="1" step="0.05" value="${sound.vol}" data-vol></label>
      <div class="tags" style="margin-top:8px">${[['buy', 'Khớp mua'], ['sell', 'Khớp bán'], ['alert', 'Cảnh báo giá'], ['stop', 'Chạm dừng lỗ'], ['news', 'Tin lớn']].map(([k, v]) => html`<button type="button" class="slim" data-ring="${k}">${v}</button>`)}</div>
      <h3 style="margin-top:18px">Giọng đọc bản tin</h3>${!list ? html`<p class="sub" style="margin-top:4px">Đang tìm giọng đọc có trên máy.</p>` : list.length ? html`<div class="bar" style="margin-top:6px"><select data-voice aria-label="Giọng đọc">${list.map(v => html`<option value="${v.name}" ${v.name === sound.voice ? html`selected` : ''}>${v.name.replace(/^Microsoft | - Vietnamese.*$/g, '')}</option>`)}</select><select data-rate aria-label="Tốc độ đọc">${[[.85, 'Chậm'], [1.05, 'Vừa'], [1.3, 'Nhanh']].map(([k, v]) => html`<option value="${k}" ${k === sound.rate ? html`selected` : ''}>${v}</option>`)}</select><button type="button" data-say>Nghe thử</button></div>` : html`<p class="sub" style="margin-top:4px;max-width:62ch">Máy này chưa có giọng tiếng Việt nên chưa đọc được bản tin.</p><button type="button" style="margin-top:8px" data-say>Xem cách thêm giọng Việt</button>`}`)
    $('[data-vol]', el).oninput = e => keep({ vol: +e.target.value })
    $('[data-vol]', el).onchange = () => ring('news')
    for (const b of $$('[data-ring]', el)) b.onclick = () => { const was = sound.on; sound.on = true; ring(b.dataset.ring); sound.on = was }
    const say = $('[data-say]', el), v = $('[data-voice]', el), r = $('[data-rate]', el)
    if (say) say.onclick = () => read('thu', ['Danh mục hôm nay +0,42%, hơn VN-Index 0,3 điểm phần trăm. HPG và FPT tăng mạnh nhất.'])
    if (v) v.onchange = () => keep({ voice: v.value })
    if (r) r.onchange = () => keep({ rate: +r.value })
    this.bind()
  },
  look() {
    const calmNow = document.documentElement.dataset.calm === ''
    const theme = document.documentElement.dataset.theme || '', d = this.desk
    slot($('[data-look]'), html`<h2 class="section-title">${icon('bang-dien')} Giao diện và phần mềm</h2><div style="margin-top:12px">${seg('look', theme, [['', 'Theo máy'], ['light', 'Sáng'], ['dark', 'Tối']], 'Giao diện')}</div>${flip('motion', !calmNow, 'Hiệu ứng chuyển động', 'Số lăn, giá nháy, bot bước đi. Tắt đi thì mọi thứ đổi ngay lập tức')}
      ${window.desktop && d ? html`${flip('login', d.login, 'Tự mở cùng Windows', 'Nằm ở khay hệ thống, sẵn sàng canh giá')}${flip('tray', d.tray, 'Bấm nút đóng thì thu xuống khay', 'Tắt hẳn thì không canh giá, không báo, không cho điện thoại vào được')}${flip('auto', d.auto, 'Thu nhỏ phần mềm thì hiện cửa sổ mini', 'Mở lại phần mềm thì cửa sổ mini tự cất')}` : ''}
      ${this.about?.version ? html`<p class="sub" style="margin-top:12px">Phiên bản ${this.about.version}. Sổ nằm trên máy bạn tại <span class="where">${this.about.path}</span></p>` : ''}`)
    for (const b of $$('[data-look] button')) b.onclick = () => {
      const t = b.dataset.look
      try { t ? localStorage.setItem('theme', t) : localStorage.removeItem('theme') } catch {}
      t ? document.documentElement.dataset.theme = t : delete document.documentElement.dataset.theme
      window.desktop?.set({ theme: t || 'system' })
      this.look()
    }
    this.bind()
  },

  bind() {
    for (const c of $$('[data-flip]')) c.onchange = () => attempt(async () => {
      const k = c.dataset.flip, on = c.checked
      c.disabled = true
      try {
        if (k === 'sound') { keep({ on }); document.dispatchEvent(new Event('sound')); if (on) ring('news'); return }
        if (k === 'motion') { document.documentElement.toggleAttribute('data-calm', !on); try { on ? localStorage.removeItem('calm') : localStorage.setItem('calm', '1') } catch {} return }
        if (k === 'door') { this.p.door = await api('phone/on', { body: { on } }); await this.drawPhone(); on ? this.phone() : clearTimeout(this.timer) }
        if (k === 'push' || k === 'night') { this.p.push = await api('push/set', { body: { [k === 'push' ? 'on' : 'night']: on } }); await this.drawPush() }
        if (on && (k === 'door' || k === 'push') && this.desk && !this.desk.tray) toast('Bấm đóng cửa sổ là phần mềm tắt hẳn, điện thoại sẽ mất kết nối và không còn báo giá.', 'Cho thu xuống khay', () => attempt(async () => { this.desk.tray = true; await window.desktop.set({ tray: true }); this.look(); toast('Từ giờ bấm đóng thì phần mềm thu xuống khay và vẫn canh giá.') }), 20)
        if (k === 'vault') { this.v = await api('vault/on', { body: { on } }); this.drawVault() }
        if (k === 'login' || k === 'tray' || k === 'auto') { await window.desktop.set({ [k]: on }); this.desk[k] = on }
      } catch (e) { c.checked = !on; throw e }
      finally { c.disabled = false }
    })
    const f = $('[data-restore]')
    if (f) f.onchange = () => f.files[0] && restore(f.files[0], () => { f.value = '' })
  },
  click(e) {
    const t = e.target.closest('button'), d = t?.dataset
    if (!t) return
    if (d.unpair) attempt(async () => { this.p.door = await api('phone/drop', { body: { id: d.unpair } }); await this.drawPhone(); toast('Đã bỏ ghép. Máy đó không vào được nữa.') })
    if (d.copy) copy(d.copy)
    if ('try' in d) attempt(async () => { await api('push/test', { body: {} }); toast('Đã gửi. Điện thoại sẽ kêu trong vài giây.') })
    if ('renew' in d) attempt(async () => { this.p.push = await api('push/set', { body: { renew: true } }); await this.drawPush(); toast('Đã đổi kênh. Vào app ntfy đăng ký tên kênh mới.') })
    if ('wipeSeen' in d) attempt(async () => { t.disabled = true; try { const r = await api('tidy', { body: { all: true } }); this.drawRoom(r); toast(r.n ? `Đã xóa dữ liệu của ${num(r.n)} mã.` : 'Không có gì để xóa.') } finally { t.disabled = false } })
    if ('saveNow' in d) attempt(async () => { t.disabled = true; try { this.v = await api('vault/save', { body: {} }); this.drawVault(); toast(this.v.error ? 'Chưa sao lưu được.' : 'Đã sao lưu.') } finally { t.disabled = false } })
  },
}

function restore(file, done) {
  import('./forms.js').then(({ dialog, head, fail }) => {
    const form = dialog(html`<form novalidate class="restore-form">${head('Khôi phục từ bản sao lưu')}
      <div class="restore-source">${icon('vault')}<b>${file.name}</b></div>
      <p class="note">Mọi lệnh, nhật ký và cảnh báo đang có sẽ được thay bằng nội dung của bản sao lưu này.</p>
      <p class="sub">Trước khi thay, phần mềm tự cất một bản của sổ hiện tại.</p><p class="err" role="alert"></p><footer><button type="button" class="quiet" data-close>Hủy</button><button class="primary">Khôi phục</button></footer></form>`)
    form.closest('dialog').addEventListener('close', done, { once: true })
    form.onsubmit = async e => {
      e.preventDefault()
      const b = $('footer .primary', form)
      b.disabled = true
      b.textContent = 'Đang khôi phục…'
      try {
        const r = await api('restore', { raw: file })
        $('#dlg').close()
        toast(`Đã khôi phục ${num(r.count)} lệnh.`)
        S.st = null
        dispatchEvent(new HashChangeEvent('hashchange'))
      } catch (x) { fail(form, x.message); b.disabled = false; b.textContent = 'Khôi phục' }
    }
  })
}
