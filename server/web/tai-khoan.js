// Trang tài khoản của bản web: đăng nhập, đăng ký, chờ duyệt, tài khoản của tôi và quản trị. Bản trên máy cá nhân không dùng trang này.
import { $, $$, clock, copy, dmy, html, icon, num, slot, toast } from './lib.js'

const root = $('#tk'), dlg = $('#dlg'), KEPT = ['theme', 'calm', 'sound', 'phien']
const LAI = new URLSearchParams(location.search).has('lai')      // vừa thử vào sổ mà máy chủ vẫn đưa trang này
let me = { in: false }, sets = {}, say = '', mail = '', find = '', trusted = 0, timer = 0

const when = t => t ? `${clock(t)} ngày ${dmy(t)}` : 'chưa có'
const size = n => n < 1e5 ? `${num(n / 1e3)} KB` : `${num(n / 1e6, 1)} MB`

// ---------- gọi máy chủ ----------
async function call(name, body, raw) {
  const r = await fetch(`/api/${name}`, body === undefined && !raw ? {} : {
    method: 'POST', headers: { 'X-App': 'so-giao-dich', 'Content-Type': raw ? 'application/octet-stream' : 'application/json' }, body: raw ?? JSON.stringify(body),
  }).catch(() => null)
  if (!r) throw new Error('Không nối được tới máy chủ. Kiểm tra mạng rồi thử lại.')
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw Object.assign(new Error(j.error || 'Có lỗi xảy ra.'), { kind: j.kind })
  return j
}
/** Đổi người dùng trên cùng trình duyệt: quên những gì trang nhớ về người trước. tell: báo cho các thẻ khác tải lại. */
function forget(tell = true) {
  try {
    for (const k of Object.keys(localStorage)) if (!KEPT.includes(k)) localStorage.removeItem(k)
    if (tell) localStorage.setItem('phien', Date.now())
  } catch {}
}
function bye(text) {
  forget()
  me = { in: false }
  sets = {}
  trusted = 0
  say = text
  if (dlg.open) dlg.close()
  go('#dang-nhap')
}
const go = hash => location.hash === hash ? draw() : location.hash = hash
/** Vào sổ. Địa chỉ phải khác địa chỉ đang mở thì trình duyệt mới thật sự đi, và mới gửi kèm phiên đăng nhập. */
const enter = () => location.replace(`/?lai=${Date.now()}${/^#(dang-|quen-|quan-tri|tai-khoan)/.test(location.hash) ? '' : location.hash}`)
/** Làm một việc. Phiên đã hết thì về trang đăng nhập, lỗi khác thì hiện bằng lời của máy chủ. */
async function attempt(f) {
  try { return await f() } catch (e) { if (!lost(e)) toast(e.message) }
}
const lost = e => e.kind === 'signin' && (bye('Phiên đăng nhập đã hết hạn. Đăng nhập lại để làm tiếp.'), true)

// ---------- ô nhập và hộp hỏi ----------
const field = (name, label, more, hint) => html`<div class="tk-field"><label for="o-${name}">${label}</label><input id="o-${name}" name="${name}" ${more}>${hint ? html`<small class="sub">${hint}</small>` : ''}</div>`
const secret = (name, label, auto, hint) => html`<div class="tk-field"><label for="o-${name}">${label}</label><div class="tk-pass"><input id="o-${name}" name="${name}" type="password" autocomplete="${auto}" autocapitalize="none" spellcheck="false" maxlength="200"><button type="button" class="quiet slim" data-peek aria-label="Hiện ${label.toLowerCase()}" aria-pressed="false">Hiện</button></div>${hint ? html`<small class="sub">${hint}</small>` : ''}</div>`
const email = () => field('email', 'Email', html`type="email" inputmode="email" autocomplete="username" autocapitalize="none" spellcheck="false" maxlength="254" value="${mail}"`)
const LEAST = 'Ít nhất 10 ký tự. Dễ nhớ nhất là một câu ngắn vài từ.'

/** Hỏi trước khi làm. sure: việc quan trọng, máy chủ đòi vừa nhập lại mật khẩu trong mười phút. Trả về true nếu đã làm xong. */
function ask({ title, text, fields = '', go: label, sure, send }) {
  return new Promise(end => {
    let again = sure && Date.now() > trusted, done = false
    const paint = (error = '') => {
      dlg.innerHTML = html`<form novalidate><header><h2>${title}</h2><button type="button" class="icon" data-close aria-label="Đóng">${icon('close')}</button></header>${[text].flat().map(t => html`<p>${t}</p>`)}${fields}${again ? secret('again', 'Nhập lại mật khẩu của bạn', 'current-password') : ''}<p class="err" role="alert">${error}</p><footer><button type="button" class="quiet" data-close>Hủy</button><button class="primary">${label}</button></footer></form>`
      const f = $('form', dlg)
      f.onsubmit = e => {
        e.preventDefault()
        run(f, async v => {
          try {
            if (again) { await call('me/confirm', { password: v.again }); trusted = Date.now() + 540_000; again = false }
            await send(v)
            done = true
            dlg.close()
          } catch (x) {
            if (x.kind !== 'confirm') throw x
            trusted = 0
            again = true
            paint('Nhập lại mật khẩu để làm tiếp.')
          }
        })
      }
      $('input', f)?.focus()
    }
    paint()
    if (!dlg.open) dlg.showModal()
    dlg.onclose = () => { dlg.onclose = null; end(done) }
  })
}
function show(title, body) {
  dlg.innerHTML = html`<form novalidate><header><h2>${title}</h2><button type="button" class="icon" data-close aria-label="Đóng">${icon('close')}</button></header>${body}<footer><button type="button" class="primary" data-close>Xong</button></footer></form>`
  if (!dlg.open) dlg.showModal()
}
/** Gửi một mẫu: khóa nút trong lúc chờ, lỗi hiện ngay dưới các ô. */
async function run(f, send) {
  const b = $('button:not([type=button])', f), err = $('.err', f)
  if (b.disabled) return
  b.disabled = true
  err.textContent = ''
  try { await send(Object.fromEntries(new FormData(f)), f) } catch (e) { if (!lost(e)) err.textContent = e.message } finally { b.disabled = false }
}

// ---------- chưa đăng nhập ----------
function lone(title, lead, send, fields, label, foot) {
  root.className = 'tk-lone'
  document.title = `${title} | T - Trading`
  slot(root, html`<section class="tk-box"><h1>${title}</h1>${lead ? html`<p>${lead}</p>` : ''}${say ? html`<p class="tk-say" role="status">${say}</p>` : ''}
    <form class="tk-form" data-send="${send}" novalidate>${fields}<p class="err" role="alert"></p><button class="primary">${label}</button></form><p class="tk-foot">${foot}</p></section>`)
  say = ''
  const empty = $$('input', root).find(x => !x.value)
  if (empty && matchMedia('(pointer:fine)').matches) empty.focus()      // trên điện thoại thì đừng bật bàn phím khi người dùng chưa chạm vào ô nào
}
const OUT = {
  '#dang-nhap': () => lone('Đăng nhập', '', 'enter', html`${email()}${secret('password', 'Mật khẩu', 'current-password')}`, 'Đăng nhập', html`<a href="#dang-ky">Đăng ký tài khoản</a><a href="#quen-mat-khau">Quên mật khẩu</a>`),
  '#dang-ky': () => lone('Đăng ký tài khoản', 'Tài khoản mới dùng được sau khi quản trị viên duyệt.', 'join',
    html`${field('name', 'Tên của bạn', html`autocomplete="name" maxlength="60"`)}${email()}${secret('password', 'Mật khẩu', 'new-password', LEAST)}`, 'Gửi đăng ký', html`<a href="#dang-nhap">Đã có tài khoản, đăng nhập</a>`),
  '#quen-mat-khau': () => lone('Đặt lại mật khẩu', 'Nhắn quản trị viên để xin mã đặt lại. Mỗi mã dùng một lần và hết hạn sau 24 giờ.', 'reset',
    html`${email()}${field('code', 'Mã đặt lại', html`autocomplete="one-time-code" autocapitalize="characters" spellcheck="false" maxlength="40" placeholder="XXXX-XXXX-XXXX-XXXX"`)}${secret('password', 'Mật khẩu mới', 'new-password', LEAST)}`, 'Đổi mật khẩu', html`<a href="#dang-nhap">Về trang đăng nhập</a>`),
}
const SEND = {
  async enter(v) {
    if (!v.email.trim() || !v.password) throw new Error('Nhập email và mật khẩu.')
    mail = v.email
    const r = await call('me/enter', { email: v.email, password: v.password })
    forget()
    if (r.state === 'on' && location.pathname !== '/tai-khoan') return enter()
    await start()
  },
  async join(v) {
    await call('me/join', { name: v.name, email: v.email, password: v.password })
    mail = v.email.trim()
    say = `Đã gửi đơn đăng ký cho ${mail}. Quản trị viên duyệt xong thì bạn vào được sổ, đăng nhập để xem đã duyệt chưa. Nếu email này đã có tài khoản từ trước thì tài khoản đó vẫn giữ nguyên mật khẩu cũ.`
    go('#dang-nhap')
  },
  async reset(v) {
    await call('me/reset', { email: v.email, code: v.code, password: v.password })
    mail = v.email.trim()
    say = 'Đã đổi mật khẩu. Đăng nhập bằng mật khẩu mới.'
    go('#dang-nhap')
  },
  async password(v, f) {
    await call('me/password', { old: v.old, new: v.new })
    f.reset()
    trusted = 0
    await again()
    toast('Đã đổi mật khẩu. Mọi máy khác đã bị đăng xuất.')
  },
}

// ---------- đơn đang chờ ----------
function waiting() {
  root.className = 'tk-lone'
  document.title = 'Chờ duyệt | T - Trading'
  slot(root, html`<section class="tk-box"><h1>Đang chờ duyệt</h1><p>Chào ${me.name}. Đơn đăng ký bằng ${me.email} đã tới nơi, gửi lúc ${when(me.made)}. Quản trị viên duyệt xong thì sổ tự mở ở trang này.</p>
    <div class="tk-row"><button type="button" class="primary" data-act="check">Kiểm tra lại</button><button type="button" class="quiet" data-act="remove">Rút đơn đăng ký</button></div></section>`)
  timer = setInterval(() => !document.hidden && start().catch(() => {}), 60_000)
}

// ---------- tài khoản của tôi ----------
/** Việc trong nhật ký, đúng những tên mà server/cloud và quan_tri.py ghi. Câu đầu cho trang của chính người đó, câu sau cho trang quản trị. */
const ACTS = {
  join: ['Gửi đơn đăng ký', r => `${r.who} gửi đơn đăng ký`],
  rejoin: ['Có người gửi đơn đăng ký bằng email của bạn', r => `Có đơn đăng ký trùng email của ${r.who}`],
  approve: ['Được duyệt', r => `${r.by} duyệt ${r.who}`],
  reject: ['Đơn bị từ chối', r => `${r.by} từ chối ${r.who}`],
  lock: ['Bị khóa', r => `${r.by} khóa ${r.who}`],
  unlock: ['Được mở khóa', r => `${r.by} mở khóa ${r.who}`],
  role: [r => r.note === 'admin' ? 'Trở thành quản trị viên' : 'Trở về người dùng thường', r => `${r.by} đổi ${r.who} thành ${r.note === 'admin' ? 'quản trị viên' : 'người dùng thường'}`],
  code: ['Quản trị viên tạo mã đặt lại mật khẩu', r => `${r.by} tạo mã đặt lại mật khẩu cho ${r.who}`],
  reset: ['Đổi mật khẩu bằng mã đặt lại', r => `${r.who} đổi mật khẩu bằng mã đặt lại`],
  'drop-code': ['Hủy mã đặt lại mật khẩu', r => `${r.who} hủy mã đặt lại mật khẩu`],
  password: ['Đổi mật khẩu', r => `${r.who} đổi mật khẩu`],
  'leave-all': ['Đăng xuất mọi máy', r => `${r.who} đăng xuất mọi máy`],
  delete: ['Xóa tài khoản', r => `${r.who} xóa tài khoản`],
  admin: ['Được cấp quyền quản trị từ máy chủ', r => `${r.who} được cấp quyền quản trị từ ${r.by}`],
  restore: [r => `Sổ được khôi phục từ bản ngày ${dmy(r.note)}`, r => `${r.by} khôi phục sổ của ${r.who} từ bản ngày ${dmy(r.note)}`],
  'restore-all': ['', r => `${r.by} khôi phục toàn bộ máy chủ từ bản ngày ${dmy(r.note)}`],
  'arena/on': ['', r => `${r.by} ${r.note} cuộc đấu của các bot`],
  'arena/reset': ['', r => `${r.by} cho các bot đấu lại từ đầu`],
  'forum/on': ['', r => `${r.by} ${r.note} phòng họp thị trường`],
  'lab/fetch': ['', r => `${r.by} tải lịch sử giá cho phần Thử chiến lược`],
}
const told = (r, i) => { const x = ACTS[r.act]?.[i]; return typeof x === 'function' ? x(r) : x || r.act }
const log = (rows, i, most) => {
  const line = r => html`<li><time>${clock(r.at)} ${dmy(r.at)}</time><span>${told(r, i)}</span></li>`
  return rows.length ? html`<ul class="tk-log">${rows.slice(0, most).map(line)}</ul>${rows.length > most ? html`<details><summary>Xem thêm ${num(rows.length - most)} việc trước đó</summary><ul class="tk-log">${rows.slice(most).map(line)}</ul></details>` : ''}` : html`<p class="sub">Chưa có gì.</p>`
}

function mine() {
  const b = sets.backups
  root.className = ''
  document.title = 'Tài khoản | T - Trading'
  slot(root, html`${me.code ? html`<section class="tk-box tk-alarm" role="alert"><h2>Có mã đặt lại mật khẩu đang chờ dùng</h2><p>Quản trị viên tạo mã này lúc ${when(me.code.made)}, dùng được tới ${when(me.code.till)}. Ai có mã thì đổi được mật khẩu của bạn, nên nếu không phải bạn xin thì hủy ngay.</p><div class="tk-row"><button type="button" class="primary" data-act="drop">Hủy mã này</button></div></section>` : ''}
    <section class="tk-box"><div class="tk-head"><h1>${me.name}</h1>${me.role === 'admin' ? html`<span class="tk-tag on">Quản trị viên</span>` : ''}</div><p class="sub">${me.email}, tham gia từ ngày ${dmy(me.made)}</p>
      <details><summary>Ai xem được dữ liệu của bạn</summary><p class="sub">Quản trị viên thấy tên, email, ngày tham gia và ngày bạn vào gần nhất. Không trang nào cho họ xem lệnh, số tiền hay cuộc trò chuyện của bạn. Riêng người giữ máy chủ vẫn mở được file sổ trên đó, nên chỉ dùng máy chủ của người bạn tin.</p></details></section>
    <div class="tk-pair"><div>
      <section class="tk-box"><h2>Đổi mật khẩu</h2><p class="sub">Đổi xong thì mọi máy khác bị đăng xuất. Lần đổi gần nhất ${when(me.changed)}.</p>
        <form class="tk-form" data-send="password" novalidate><span class="hide"><input type="text" name="email" autocomplete="username" value="${me.email}" tabindex="-1" aria-hidden="true" readonly></span>${secret('old', 'Mật khẩu hiện tại', 'current-password')}${secret('new', 'Mật khẩu mới', 'new-password', LEAST)}<p class="err" role="alert"></p><div><button class="primary">Đổi mật khẩu</button></div></form></section>
      <section class="tk-box"><h2>Máy đang đăng nhập</h2><ul class="tk-list">${me.sessions.map(s => html`<li><span>${s.agent}<small class="sub">${s.here ? '' : `Dùng gần nhất ${when(s.seen)}. `}Đăng nhập ${when(s.made)}</small></span>${s.here ? html`<span class="tk-tag on">Máy này</span>` : ''}</li>`)}</ul>
        <p class="sub" style="margin-top:6px">Thấy máy lạ thì đổi mật khẩu ngay.</p><div class="tk-row"><button type="button" data-act="leaveAll">Đăng xuất mọi máy</button></div></section>
    </div><div>
      <section class="tk-box"><h2>Tải sổ về máy</h2><p class="sub">File sổ có mọi lệnh, nhật ký, cảnh báo và chiến lược của cả cổ phiếu lẫn crypto, dùng để khôi phục. Bảng lệnh mở bằng Excel.</p>
        <div class="tk-row"><a class="button" href="/api/backup?market=vn" download>File sổ</a><a class="button" href="/api/export?market=vn&amp;book=real" download>Bảng lệnh cổ phiếu</a><a class="button" href="/api/export?market=crypto&amp;book=real" download>Bảng lệnh crypto</a></div></section>
      <section class="tk-box"><h2>Khôi phục sổ</h2><p class="sub">Máy chủ tự sao lưu sổ của bạn mỗi ngày, giữ 30 bản gần nhất và mỗi tháng trước đó một bản.</p>
        ${!b ? html`<p class="sub busy">Đang tải danh sách</p>` : b.length ? html`<ul class="tk-list">${b.slice(0, 5).map(copyRow)}</ul>${b.length > 5 ? html`<details><summary>Xem thêm ${num(b.length - 5)} bản cũ hơn</summary><ul class="tk-list">${b.slice(5).map(copyRow)}</ul></details>` : ''}` : html`<p class="sub" style="margin-top:8px">Chưa có bản nào.</p>`}
        <div class="tk-row"><label class="button file"><input type="file" accept=".db,.gz" data-file><span>Khôi phục từ file sổ trên máy bạn</span></label></div></section>
    </div></div>
    <section class="tk-box"><h2>Nhật ký tài khoản</h2>${log(me.log, 0, 8)}</section>
    <section class="tk-box"><h2>Xóa tài khoản</h2><p class="sub">Xóa sổ, nhật ký, cảnh báo, khóa AI và mọi bản sao lưu của bạn trên máy chủ. Xóa rồi thì không ai lấy lại được.</p><div class="tk-row"><button type="button" data-act="remove">Xóa tài khoản</button></div></section>`)
  if (!b) attempt(async () => { sets.backups = (await call('me/backups')).rows; if (shown() === mine) mine() })
}
const copyRow = r => html`<li><span>${r.before ? `Sổ trước lần khôi phục ngày ${dmy(r.day)}` : `Ngày ${dmy(r.day)}`}<small class="sub">${size(r.size)}</small></span><span class="end"><a class="button slim" href="/api/me/backup?id=${r.id}" download>Tải về</a><button type="button" class="slim" data-act="back" data-id="${r.id}">Khôi phục</button></span></li>`
const SAFE = 'Trước khi thay, máy chủ cất một bản của sổ đang có, nên bạn vẫn quay lại được.'
async function restored(ok) {
  if (!ok) return
  sets.backups = null
  mine()
}
async function upload(input) {
  const file = input.files[0]
  input.value = ''
  if (!file) return
  if (file.size > 25e6) return toast('File này lớn hơn 25 MB nên không phải file sổ.')
  restored(await ask({ title: 'Khôi phục từ file sổ', text: [`Mọi lệnh, nhật ký và cảnh báo đang có sẽ được thay bằng nội dung của ${file.name}.`, SAFE], go: 'Khôi phục', sure: true, send: async () => toast(`Đã khôi phục ${num((await call('restore?market=vn', undefined, file)).count)} lệnh.`) }))
}

// ---------- quản trị ----------
const STATE = { wait: ['Chờ duyệt', ''], on: ['Đang dùng', 'on'], off: ['Bị khóa', 'off'] }
const person = id => sets.people.rows.find(p => p.id === id) ?? { name: 'tài khoản này' }
function admin() {
  const all = sets.people?.rows, wait = all?.filter(p => p.state === 'wait') ?? [], rest = all?.filter(p => p.state !== 'wait') ?? []
  const k = find.trim().toLowerCase(), seen = k ? rest.filter(p => `${p.name} ${p.email}`.toLowerCase().includes(k)) : rest, h = sets.health
  root.className = ''
  document.title = 'Quản trị | T - Trading'
  slot(root, html`<h1 class="hide">Quản trị</h1>
    <section class="tk-box"><h2>Đơn chờ duyệt</h2>${!all ? html`<p class="sub busy">Đang tải</p>` : wait.length ? html`<ul class="tk-people">${wait.map(p => html`<li><span><b>${p.name}</b><small class="sub">${p.email}</small></span><span class="tk-tag">Chờ duyệt</span><small class="sub">Gửi ${when(p.made)}</small><span class="acts"><button type="button" class="primary slim" data-act="approve" data-id="${p.id}">Duyệt</button><button type="button" class="slim" data-act="reject" data-id="${p.id}">Từ chối</button></span></li>`)}</ul>` : html`<p class="sub">Không có đơn nào đang chờ.</p>`}</section>
    <section class="tk-box"><div class="tk-head"><h2>Tài khoản</h2>${all ? html`<span class="sub">${num(rest.filter(p => p.state === 'on').length)} đang dùng, ${num(rest.filter(p => p.state === 'off').length)} bị khóa</span>` : ''}${rest.length > 8 ? html`<input class="tk-find" type="search" data-find placeholder="Tìm tên hoặc email" aria-label="Tìm tài khoản" autocomplete="off">` : ''}</div>
      <p class="sub" style="margin-top:4px">Ở đây chỉ có thông tin tài khoản. Không trang nào cho quản trị viên xem sổ của người khác.</p>${seen.length ? html`<ul class="tk-people">${seen.map(row)}</ul>` : all ? html`<p class="sub" style="margin-top:10px">${k ? 'Không có ai khớp.' : 'Chưa có ai.'}</p>` : ''}</section>
    <section class="tk-box"><div class="tk-head"><h2>Tình trạng máy chủ</h2><button type="button" class="slim quiet end" data-act="look">Xem lại</button></div>
      ${!h ? html`<p class="sub busy">Đang xem</p>` : html`<div class="tk-health">${h.groups.map(([title, rows]) => html`<div><h3>${title}</h3><ul class="tk-state">${rows.map(([name, how, text]) => html`<li class="${how}"><i role="img" aria-label="${{ ok: 'Ổn', warn: 'Cần xem', bad: 'Lỗi', off: 'Tắt' }[how] ?? how}"></i><div><b>${name}</b><p>${text}</p></div></li>`)}</ul></div>`)}</div>
        ${h.errors.length ? html`<details><summary>${num(h.errors.length)} loại lỗi đã ghi lại từ lúc mở máy chủ</summary><ul class="tk-log">${h.errors.map(e => html`<li><time>${clock(e.last)} ${dmy(e.last)}</time><span>${e.kind}, ${e.where}${e.n > 1 ? `, ${num(e.n)} lần từ ${when(e.first)}` : ''}</span></li>`)}</ul></details>` : ''}
        <h3 style="margin-top:20px">Việc chung của cả máy chủ</h3>${flip('arena', h.switch.arena, 'Cho các bot đấu bằng tiền ảo mỗi ngày')}${flip('forum', h.switch.forum, 'Phòng họp thị trường tự họp mỗi chiều')}<p class="sub" style="margin-top:8px">Hai việc này chạy một lần cho mọi người và không bao giờ dùng khóa AI của ai.</p>`}</section>
    <section class="tk-box"><h2>Nhật ký quản trị</h2>${sets.log ? log(sets.log.rows, 1, 12) : html`<p class="sub busy">Đang tải</p>`}</section>`)
  if (!all) for (const k of ['people', 'health', 'log']) load(k)
  clearInterval(timer)
  timer = setInterval(() => !document.hidden && load('health'), 30_000)
}
const flip = (what, on, label) => html`<label class="switch"><input type="checkbox" data-switch="${what}" ${on ? html`checked` : ''}><span>${label}</span></label>`
const row = p => html`<li><span><b>${p.name}</b>${p.id === sets.people.me ? ' (bạn)' : ''}<small class="sub">${p.email}</small></span><span><span class="tk-tag ${STATE[p.state][1]}">${STATE[p.state][0]}</span>${p.role === 'admin' ? html`<small class="sub">Quản trị viên</small>` : ''}</span>
  <small class="sub">Tham gia ${dmy(p.made)}. ${p.seen ? `Vào gần nhất ${dmy(p.seen)}.` : 'Chưa vào lần nào.'}${p.code ? ' Đang có mã đặt lại mật khẩu.' : ''}</small>
  <span class="acts">${p.id === sets.people.me ? '' : p.state === 'off' ? html`<button type="button" class="slim" data-act="unlock" data-id="${p.id}">Mở khóa</button>` : html`<button type="button" class="slim" data-act="code" data-id="${p.id}">Mã đặt lại</button><button type="button" class="slim" data-act="role" data-id="${p.id}">${p.role === 'admin' ? 'Bỏ quyền quản trị' : 'Cấp quyền quản trị'}</button><button type="button" class="slim" data-act="lock" data-id="${p.id}">Khóa</button>`}</span></li>`
const load = k => attempt(async () => { sets[k] = await call(`admin/${k}`); if (k === 'people') { me.waiting = sets.people.rows.filter(p => p.state === 'wait').length; nav() } if (shown() === admin) admin() })
/** Vừa đổi một tài khoản: lấy lại danh sách và nhật ký. */
const changed = text => { toast(text); return Promise.all([load('people'), load('log')]) }

// ---------- nút bấm ----------
const ACT = {
  check: async () => { await start(); if (me.in && me.state === 'wait') toast('Đơn của bạn vẫn đang chờ duyệt.') },
  leave: async () => { await call('me/leave', {}); bye('Đã đăng xuất.') },
  leaveAll: () => ask({ title: 'Đăng xuất mọi máy', text: 'Mọi trình duyệt đang mở sổ này, kể cả máy bạn đang dùng, sẽ phải đăng nhập lại.', go: 'Đăng xuất mọi máy', send: async () => { await call('me/leave-all', {}); bye('Đã đăng xuất ở mọi máy.') } }),
  drop: async () => { await call('me/reset/cancel', {}); await again(); toast('Đã hủy mã. Không ai dùng được mã đó nữa.') },
  remove: () => ask({ title: me.state === 'on' ? 'Xóa tài khoản' : 'Rút đơn đăng ký', text: me.state === 'on' ? ['Sổ, nhật ký, cảnh báo, khóa AI và mọi bản sao lưu của bạn trên máy chủ sẽ bị xóa ngay, không lấy lại được.', 'Muốn giữ lại lệnh thì bấm Hủy rồi tải file sổ về trước.'] : 'Đơn và tài khoản này sẽ bị xóa. Muốn dùng sau này thì đăng ký lại.', fields: secret('password', 'Mật khẩu', 'current-password'), go: me.state === 'on' ? 'Xóa hẳn' : 'Rút đơn',
    send: async v => { const was = me.state; await call('me/delete', { password: v.password }); bye(was === 'on' ? 'Đã xóa tài khoản và mọi dữ liệu của nó trên máy chủ.' : 'Đã rút đơn đăng ký.') } }),
  back: async id => { const r = sets.backups.find(x => x.id === id); restored(await ask({ title: `Khôi phục sổ từ bản ngày ${dmy(r.day)}`, text: ['Mọi lệnh, nhật ký và cảnh báo đang có sẽ được thay bằng bản này.', SAFE], go: 'Khôi phục', sure: true, send: async () => toast(`Đã khôi phục ${num((await call('me/restore', { id })).count)} lệnh.`) })) },
  look: () => load('health'),
  approve: async id => { const { name } = person(id); await call('admin/approve', { id }); await changed(`Đã duyệt ${name}.`) },
  reject: id => ask({ title: `Từ chối ${person(id).name}`, text: 'Đơn này sẽ bị xóa. Người đó vẫn gửi lại đơn khác được.', go: 'Từ chối', send: async () => { await call('admin/reject', { id }); await changed('Đã từ chối đơn.') } }),
  lock: id => ask({ title: `Khóa ${person(id).name}`, text: ['Người này bị đăng xuất khỏi mọi máy và không vào lại được cho tới khi bạn mở khóa.', 'Sổ vẫn giữ nguyên, nhưng cảnh báo giá, dừng lỗ và lệnh luyện tập của họ ngừng chạy.'], go: 'Khóa', send: async () => { await call('admin/lock', { id }); await changed('Đã khóa.') } }),
  unlock: async id => { const { name } = person(id); await call('admin/unlock', { id }); await changed(`Đã mở khóa ${name}.`) },
  role: id => { const p = person(id), up = p.role !== 'admin'; return ask({ title: up ? `Cấp quyền quản trị cho ${p.name}` : `Bỏ quyền quản trị của ${p.name}`, text: up ? 'Người này sẽ duyệt, khóa và tạo mã đặt lại mật khẩu cho mọi tài khoản được, kể cả tài khoản của bạn.' : 'Người này trở về người dùng thường, sổ của họ giữ nguyên.', go: up ? 'Cấp quyền' : 'Bỏ quyền', sure: true, send: async () => { await call('admin/role', { id, role: up ? 'admin' : 'user' }); await changed('Đã đổi quyền.') } }) },
  code: async id => {
    const p = person(id)
    let r = null
    await ask({ title: `Mã đặt lại mật khẩu cho ${p.name}`, text: ['Chỉ tạo khi chính người này xin, và bạn chắc đúng là họ. Ai có mã thì đổi được mật khẩu của tài khoản này.', 'Họ được báo ngay là có mã, và hủy được.'], go: 'Tạo mã', sure: true, send: async () => { r = await call('admin/code', { id }); await changed('Đã tạo mã.') } })
    if (r?.code) { show(`Mã của ${p.name}`, html`<p class="code">${r.code}</p><p>Mã chỉ hiện một lần này. Dùng được một lần, trong 24 giờ.</p><p class="sub">Đưa mã trực tiếp hoặc qua số điện thoại bạn biết chắc là của họ. Họ mở trang đăng nhập, bấm Quên mật khẩu rồi nhập mã.</p><div><button type="button" data-copy="${r.code}">Chép mã</button></div>`) }
  },
}
document.addEventListener('click', e => {
  const b = e.target.closest('button'), d = b?.dataset
  if (!b) return
  if ('close' in d) return dlg.close()
  if (d.copy) return copy(d.copy)
  if ('peek' in d) {
    const on = b.getAttribute('aria-pressed') !== 'true'
    b.previousElementSibling.type = on ? 'text' : 'password'
    b.setAttribute('aria-pressed', on)
    b.textContent = on ? 'Ẩn' : 'Hiện'
  }
  if (d.act && !b.disabled) { b.disabled = true; attempt(() => ACT[d.act](d.id)).finally(() => { b.disabled = false }) }
})
document.addEventListener('submit', e => { const send = SEND[e.target.dataset.send]; if (send) { e.preventDefault(); run(e.target, send) } })
document.addEventListener('input', e => { if ('find' in e.target.dataset) { find = e.target.value; admin() } })
document.addEventListener('change', e => {
  const t = e.target, what = t.dataset.switch
  if ('file' in t.dataset) upload(t)
  if (what) attempt(() => call('admin/switch', { what, on: t.checked })).finally(() => { load('health'); load('log') })
})
dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close() })

// ---------- đầu trang, chọn trang ----------
function nav() {
  const on = me.in && me.state === 'on', here = shown()
  slot($('[data-nav]'), on && me.role === 'admin' ? html`<a href="#tai-khoan" ${here === mine ? html`aria-current="page"` : ''}>Tài khoản</a><a href="#quan-tri" ${here === admin ? html`aria-current="page"` : ''}>Quản trị${me.waiting ? html`<span class="tk-count" title="Đơn chờ duyệt">${num(me.waiting)}</span>` : ''}</a>` : '')
  slot($('[data-tools]'), me.in ? html`${on ? html`<a class="button" href="/">Mở sổ</a>` : ''}<button type="button" class="quiet" data-act="leave">Đăng xuất</button>` : '')
}
/** Đã đăng nhập mà máy chủ vẫn đưa trang này thay cho sổ: để người dùng tự bấm, đừng tự chuyển qua lại mãi. */
function stuck() {
  root.className = 'tk-lone'
  slot(root, html`<section class="tk-box"><h1>Chào ${me.name}</h1><p>Bạn đã đăng nhập.</p><div class="tk-row"><a class="button primary" href="/?lai=${Date.now()}">Mở sổ</a><a class="button" href="/tai-khoan">Trang tài khoản</a></div></section>`)
}
const shown = () => !me.in ? OUT[location.hash] ?? OUT['#dang-nhap'] : me.state !== 'on' ? waiting : location.pathname !== '/tai-khoan' ? stuck : me.role === 'admin' && location.hash === '#quan-tri' ? admin : mine
function draw() {
  clearInterval(timer)
  nav()
  shown()()
}
const again = async () => { me = await call('me'); draw() }
async function start() {
  const was = me
  me = await call('me')
  if (!me.in) forget(false)      // trang sổ vừa bị đăng xuất từ nơi khác thì vẫn để lại chỗ đang xem
  if (was.in && !me.in && was.state === 'wait') say = 'Đơn đăng ký này không còn nữa. Quản trị viên đã từ chối, hoặc bạn đã đăng xuất ở nơi khác.'
  else if (me.ended && !say) say = 'Lần đăng nhập trước đã hết hạn hoặc đã bị đóng từ nơi khác. Đăng nhập lại để làm tiếp.'
  if (me.in && me.state === 'on' && location.pathname !== '/tai-khoan' && !LAI) return enter()
  if (!me.in && LAI && !say) say = 'Nếu bạn vừa đăng nhập xong mà vẫn thấy trang này thì trình duyệt đang chặn cookie. Hãy cho phép cookie của trang này.'
  draw()
}
addEventListener('hashchange', () => { if (dlg.open) dlg.close(); scrollTo(0, 0); draw() })
addEventListener('storage', e => { if (e.key === 'phien') location.reload() })
addEventListener('pageshow', e => { if (e.persisted) location.reload() })
start().catch(e => { root.className = 'tk-lone'; slot(root, html`<section class="tk-box"><h1>Chưa mở được trang</h1><p>${e.message}</p><div class="tk-row"><button type="button" class="primary" data-reload>Thử lại</button></div></section>`); $('[data-reload]').onclick = () => location.reload() })
