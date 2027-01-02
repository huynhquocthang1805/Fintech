// Khởi động, chuyển trang, nối giá trực tiếp vào trang đang mở.
import { $, $$, AWAY, S, api, attempt, html, icon, save, slot, toast } from './lib.js'
import { VIEWS, act, importForm, txForm } from './views.js'
import { onSaved, paperForm, tick as dealTick } from './forms.js'
import { begin, feed, strip, tune, visit, wire } from './live.js'
import { sign } from './glyph.js'
import * as find from './find.js'
import * as card from './card.js'
import * as words from './words.js'
import { keep, ringFor, sound, stop as hush, wake } from './voice.js'
import * as place from './place.js'
import * as zone from './zone.js'

const main = $('#main')
place.begin()
for (const a of $$('nav [data-view]')) a.insertAdjacentHTML('afterbegin', sign(a.dataset.view))
for (const a of $$('[data-sign]')) a.insertAdjacentHTML('afterbegin', sign(a.dataset.sign))
$('#open-book').insertAdjacentHTML('afterbegin', sign('luyen-tap'))
$('[data-add]').innerHTML = icon('plus')
let timer = 0, turn = 0, asked = 0

/** Lấy lại toàn bộ sổ: tiền, vị thế, việc cần làm, nhật ký. Giá thì đường trực tiếp lo. */
async function refresh() {
  const m = S.m, b = S.book, mine = ++asked
  const st = await api('state', { q: S.view === 'phan-tich' ? { symbol: S.sym[m] } : {} })
  if (S.m !== m || S.book !== b || mine !== asked) return
  S.st = st
  S.got = Date.now()
  frame()
  VIEWS[S.view].paint?.()
}

/** Phần khung quanh trang: dải chỉ số, sổ đang mở, dòng thông báo. */
function frame() {
  const st = S.st, paper = S.book === 'paper'
  document.documentElement.dataset.book = S.book
  $('.brand span').textContent = paper ? 'Luyện tập' : 'T - Trading'
  $('#open-book span').textContent = paper ? 'Về sổ thật' : 'Luyện tập'
  $('#open-book').setAttribute('aria-pressed', paper)
  slot($('#notice'), html`${paper ? html`<div class="paper">
      <span>Tiền ảo, giá thật<span>. Không ảnh hưởng tới sổ thật.</span></span>
      ${st.count ? html`<button class="slim" data-paper-again>Đặt lại tiền ảo</button>` : ''}
      <button class="slim" data-book-go>Về sổ thật</button></div>` : ''}
    ${st.demo ? html`<div class="sample">${sign('info')}<span><b>Dữ liệu mẫu</b> · Giá thật, lệnh giả. Xóa mẫu sẽ xóa cả lệnh vừa ghi.</span><button class="slim" data-demo-clear aria-label="Xóa dữ liệu mẫu">Xóa mẫu</button></div>` : ''}
    ${st.error ? html`<div class="offline">${sign('warn')}Không lấy được giá mới, đang dùng dữ liệu lưu gần nhất. Kiểm tra kết nối mạng.</div>` : ''}`)
  document.documentElement.style.setProperty('--notice', $('#notice').offsetHeight + 'px')
  strip()
}

/** Trang này cần giá của những mã nào: mọi mã, hay chỉ mã đang giữ, đang theo dõi và mã đang xem. */
const listen = arg => tune({ all: S.view === 'bang-gia' || S.view === 'bang-dien' || S.view === 'danh-muc' && !S.st.positions.length, focus: S.view === 'phan-tich' ? arg || S.sym[S.m] : '' })
const TITLES = { 'cai-dat': 'Cài đặt', 'bang-dien': 'Bảng điện', 'nhin-lai': 'Nhìn lại' }
async function go() {
  const [view, arg] = decodeURIComponent(location.hash.slice(1)).split('/')
  const next = VIEWS[view] ? view : 'danh-muc', mine = ++turn
  place.leave()
  VIEWS[S.view]?.hide?.()
  S.view = next
  document.documentElement.toggleAttribute('data-wall', next === 'bang-dien')
  hush()
  for (const d of $$('#find[open], #more[open]')) d.close()
  for (const a of $$('nav a, .tools a')) (a.dataset.view ?? a.getAttribute('href').slice(1)) === next ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')
  for (const b of $$('[data-market]')) b.setAttribute('aria-pressed', b.dataset.market === S.m)
  $('[data-more]').toggleAttribute('data-current', !$('.dock a[aria-current]'))
  document.title = `${TITLES[next] ?? $(`nav [data-view=${next}]`)?.textContent.trim() ?? ''} | T - Trading`
  try {
    if (S.st?.market !== S.m || S.st.book !== S.book) { const st = await api('state'); if (mine !== turn) return; S.st = st; frame() }
    scrollTo(0, 0)
    listen(arg)
    const spot = place.enter(next, arg), done = VIEWS[next].show(main, arg)
    place.settle(spot)
    await done
    if (mine === turn && spot) zone.back()
  } catch (e) {
    if (mine !== turn) return
    main.innerHTML = html`<div class="empty page-error" role="alert">${icon('warn')}<h2>Chưa mở được trang</h2><p>${e.message}</p><button class="primary">Thử lại</button></div>`
    $('.page-error button', main).onclick = go
  }
  plan()
}

/** Giá đã chạy trực tiếp nên chỉ cần lấy lại cả sổ thưa thớt. Mất đường trực tiếp thì hỏi dày hơn. */
function plan() {
  clearTimeout(timer)
  timer = setTimeout(async () => { await refresh().catch(() => {}); plan() }, document.hidden ? 120_000 : feed.lost ? 10_000 : S.st?.session === 'open' ? 45_000 : 90_000)
}

async function after() {
  await attempt(refresh)
  if (S.view === 'danh-muc') listen()
  const v = VIEWS[S.view]
  await attempt(() => v.saved ? v.saved() : v.show(main))
}
onSaved(after)
document.addEventListener('saved', after)

wire({
  tick: d => { if (S.st?.market === S.m) { VIEWS[S.view].tick?.(d); card.tick(); dealTick() } },
  news: () => VIEWS[S.view].fresh?.(),
  turn: () => { refresh().catch(() => {}); plan() },
  // khớp lệnh, chạm giá, tiền về: sổ vừa đổi nên lấy lại ngay
  note: x => { ringFor(x); if (x.kind !== 'story' && x.kind !== 'brief') refresh().then(() => VIEWS[S.view].noted?.(x)).catch(() => {}); else VIEWS[S.view].fresh?.(x) },
})

addEventListener('hashchange', () => { here = location.hash; $('#dlg').close(); go() })
// Nút Quay lại (điện thoại, chuột có nút bên) đóng hộp đang mở chứ không rời trang: mở hộp thì ghi thêm một mốc trong lịch sử, lùi về là đóng.
let here = location.hash, boxed = !!history.state?.box
const shown = new MutationObserver(l => { if (l.some(x => x.target.open)) { if (!history.state?.box) history.pushState({ ...history.state, box: 1 }, ''); boxed = true } })
for (const d of $$('dialog')) shown.observe(d, { attributeFilter: ['open'] })
addEventListener('popstate', () => {
  const was = boxed
  boxed = !!history.state?.box
  if (!was || boxed || location.hash !== here) return
  const open = $$('dialog[open]')
  open.length ? (open.findLast(d => d.id !== 'zone') ?? open[0]).close() : history.back()      // hộp đã đóng bằng nút X thì mốc thừa này lùi luôn cho người dùng
})
document.addEventListener('visibilitychange', () => { if (!document.hidden) { refresh().catch(() => {}); plan() } })
document.addEventListener('click', async e => {
  const t = e.target.closest('button')
  if (!t) return
  if (t.dataset.do) return t.dataset.do === 'watch' ? find.watch(t.dataset.symbol, !!t.dataset.on) : act({ ...t.dataset })
  if ('bookGo' in t.dataset) return switchBook(S.book === 'paper' ? 'real' : 'paper')
  if (t.dataset.market) { if (S.m !== t.dataset.market) { S.m = t.dataset.market; save('market', S.m); if (location.hash.startsWith('#phan-tich/')) history.replaceState(history.state, '', '#phan-tich'); place.again(); go() } return }
  if ('import' in t.dataset) return importForm()
  if ('linkAi' in t.dataset) return import('./ai.js').then(m => m.aiForm())
  if ('paperOpen' in t.dataset || 'paperNew' in t.dataset || 'paperAgain' in t.dataset) return paperForm('paperAgain' in t.dataset)
  if ('demo' in t.dataset) { t.disabled = true; t.textContent = 'Đang lấy giá…'; const r = await attempt(() => api('demo', { body: {} })); if (r) { S.st = null; go() } else { t.disabled = false; t.textContent = 'Thử với dữ liệu mẫu' } return }
  if ('demoClear' in t.dataset) { if (await attempt(() => api('demo/clear', { body: {} }))) { S.st = null; toast('Đã xóa dữ liệu mẫu.'); go() } return }
  VIEWS[S.view].click?.(e)
})
function switchBook(b, newRound = false) {
  ++asked      // bỏ qua phản hồi cũ, kể cả khi chỉ đổi lượt trong cùng sổ
  S.book = b
  save('book', b)
  S.st = null
  VIEWS['nhat-ky'].of = ''      // vừa chủ động đổi sổ thì trang Lịch sử cũng mở đúng sổ đó
  if (!newRound) toast(b === 'paper' ? 'Đang ở tài khoản luyện tập.' : 'Đã về sổ thật.')
  place.again()
  if (newRound && S.view !== 'danh-muc') location.hash = 'danh-muc'
  else go()
}
document.addEventListener('round', () => switchBook('paper', true))
$('#open-book').onclick = () => switchBook(S.book === 'paper' ? 'real' : 'paper')
window.desktop?.onGo(visit)
$('#open-tx').onclick = $('[data-add]').onclick = () => S.st && txForm(S.view === 'phan-tich' ? { symbol: S.sym[S.m] } : {})

// ---------- tiếng báo, cửa sổ mini, bảng mọi trang trên điện thoại ----------
function speaker() {
  const b = $('#mute')
  b.innerHTML = sign(sound.on ? 'tieng' : 'tat')
  b.setAttribute('aria-pressed', sound.on)
  b.title = sound.on ? 'Đang bật tiếng báo' : 'Đang tắt tiếng báo'
}
const mute = () => { keep({ on: !sound.on }); speaker(); ringFor({ kind: 'story' }); toast(sound.on ? 'Đã bật tiếng báo.' : 'Đã tắt tiếng báo.') }
$('#mute').onclick = mute
document.addEventListener('sound', speaker)
speaker()
wake()
if (window.desktop?.mini) { $('#open-mini').hidden = false; $('#open-mini').onclick = () => window.desktop.mini() }
const more = $('#more')
function sheet() {
  more.innerHTML = html`<div class="sheet"><div class="bar"><h2>Mọi trang</h2><button type="button" class="icon end" data-shut aria-label="Đóng">${icon('close')}</button></div>
    <div class="grid">${$$('.side nav a').map(a => html`<a href="${a.getAttribute('href')}" ${a.getAttribute('aria-current') ? html`aria-current="page"` : ''}>${sign(a.dataset.view)}<span>${a.textContent.trim()}</span></a>`)}
    <a href="#nhin-lai">${sign('nhin-lai')}<span>Nhìn lại</span></a><a href="#cai-dat">${sign('cai-dat')}<span>Cài đặt</span></a><button type="button" data-swap>${sign('luyen-tap')}<span>${S.book === 'paper' ? 'Về sổ thật' : 'Luyện tập'}</span></button></div></div>`
  more.showModal()
}
$('[data-more]').onclick = sheet
more.onclick = e => { if (e.target === more || e.target.closest('a,[data-shut]')) more.close(); if (e.target.closest('[data-swap]')) { more.close(); switchBook(S.book === 'paper' ? 'real' : 'paper') } }

const swapMarket = m => () => { S.m = m; save('market', m); place.again(); go() }
const jobs = () => [['Ghi lệnh mua', 'mua', () => txForm({ kind: 'buy' }), 'phan-tich'], ['Ghi lệnh bán', 'ban', () => txForm({ kind: 'sell' }), 'phan-tich'], ['Nạp tiền vào sổ', 'nap tien von', () => txForm({ kind: 'deposit' }), 'nhat-ky'],
  [S.m === 'vn' ? 'Chuyển sang crypto' : 'Chuyển sang cổ phiếu', 'crypto co phieu doi thi truong', swapMarket(S.m === 'vn' ? 'crypto' : 'vn'), 'bang-gia'],
  [S.book === 'paper' ? 'Về sổ thật' : 'Vào tài khoản luyện tập', 'luyen tap trai nghiem tien ao', () => switchBook(S.book === 'paper' ? 'real' : 'paper'), 'luyen-tap'],
  [sound.on ? 'Tắt tiếng báo' : 'Bật tiếng báo', 'am thanh tieng', mute, sound.on ? 'tat' : 'tieng'], ...(window.desktop?.mini ? [['Mở cửa sổ mini', 'mini noi nho', () => window.desktop.mini(), 'mini']] : []), ['Nhập lệnh từ file', 'nhap excel csv', () => importForm(), 'nhat-ky']]
document.addEventListener('find', () => find.offer(jobs()))
find.begin()
zone.begin()
card.begin()
words.begin()
addEventListener('resize', () => { clearTimeout(resized); resized = setTimeout(() => S.st && VIEWS[S.view].resize?.(), 120) })
let resized = 0
matchMedia('(prefers-color-scheme:dark)').addEventListener('change', () => { if (!document.documentElement.dataset.theme) go() })
if (AWAY) document.documentElement.dataset.away = ''
begin()
go()
