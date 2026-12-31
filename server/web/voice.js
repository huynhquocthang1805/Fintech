// Tiếng báo và giọng đọc. Tiếng được tạo ngay trong trang nên không cần file; đọc bản tin thì dùng giọng Việt có sẵn của máy.
import { $, html, save } from './lib.js'
import { dialog, head } from './forms.js'

const old = (() => { try { return JSON.parse(localStorage.getItem('sound')) ?? {} } catch { return {} } })()
export const sound = { on: true, vol: .5, rate: 1.05, voice: '', ...old }
export const keep = more => { Object.assign(sound, more); save('sound', sound) }

// ---------- tiếng báo ----------
/** [tần số, bắt đầu sau, kéo dài]. Đi lên là mua, đi xuống là bán, ba tiếng trầm là chạm dừng lỗ. */
const TUNES = {
  buy: [[659, 0, .16], [988, .1, .3]], sell: [[988, 0, .16], [659, .1, .3]], cash: [[784, 0, .12], [988, .08, .12], [1175, .16, .3]],
  alert: [[880, 0, .16], [880, .18, .16], [1175, .36, .4]], stop: [[440, 0, .22], [370, .22, .22], [294, .44, .5]], news: [[784, 0, .28]], tick: [[1400, 0, .04]], end: [[523, 0, .2], [659, .14, .2], [784, .28, .5]],
}
let ctx = null, lastRing = ['', 0]
export function ring(kind) {
  if (!sound.on || !TUNES[kind] || (lastRing[0] === kind && Date.now() - lastRing[1] < 1500)) return      // cùng một chuyện báo hai đường thì chỉ kêu một lần
  lastRing = [kind, Date.now()]
  try {
    ctx ??= new AudioContext()
    if (ctx.state === 'suspended') ctx.resume()
    const now = ctx.currentTime + .02
    for (const [f, at, len] of TUNES[kind]) for (const [k, loud] of [[1, 1], [4, .16]]) {      // âm chính và một âm cao tắt nhanh, nghe như gõ mộc cầm
      const o = ctx.createOscillator(), g = ctx.createGain(), end = now + at + (k === 1 ? len : len * .35)
      o.frequency.value = f * k
      g.gain.setValueAtTime(0, now + at)
      g.gain.linearRampToValueAtTime(sound.vol * .32 * loud, now + at + .006)
      g.gain.exponentialRampToValueAtTime(.0001, end + .12)
      o.connect(g).connect(ctx.destination)
      o.start(now + at)
      o.stop(end + .15)
    }
  } catch {}
}
/** Trình duyệt chỉ cho phát tiếng sau lần bấm đầu tiên. */
export const wake = () => addEventListener('pointerdown', () => { try { ctx ??= new AudioContext(); ctx.resume() } catch {} }, { once: true })
/** Chuyện nào thì tiếng nấy. */
export const ringFor = x => ring(x.kind === 'stop' ? 'stop' : x.kind === 'buy' || x.kind === 'sell' ? x.kind : x.kind === 'settle' ? 'cash' : x.kind === 'story' || x.kind === 'brief' ? 'news' : 'alert')

// ---------- giọng đọc ----------
const LETTER = { A: 'a', B: 'bê', C: 'xê', D: 'đê', E: 'e', F: 'ép', G: 'giê', H: 'hát', I: 'i', J: 'gi', K: 'ca', L: 'lờ', M: 'mờ', N: 'nờ', O: 'o', P: 'pê', Q: 'quy', R: 'rờ', S: 'ét', T: 'tê', U: 'u', V: 'vê', W: 'vê kép', X: 'ích', Y: 'y', Z: 'dét' }
const SAID = [[/VN-?Index/gi, 'Vi En In-đéc'], [/\bVN30\b/g, 'Vi En ba mươi'], [/S&P 500/g, 'ét en pi năm trăm'], [/\bUPCoM\b/gi, 'úp com'], [/\bT\+(\d)/g, 'tê cộng $1'], [/\bMA ?(\d+)/g, 'em a $1'], [/\bAI\b/g, 'ây ai'], [/\bETF\b/g, 'i ti ép'], [/\bBitcoin\b/gi, 'bít coi']]
/** Đổi chữ trên màn hình thành câu đọc lên nghe tự nhiên: dấu cộng trừ thành tăng giảm, mã đọc từng chữ cái. */
export function spoken(text) {
  let s = String(text).replace(/\*\*|__|`|#/g, '').replace(/\p{Lu}{2,}(?: \p{Lu}{2,})+/gu, w => w.toLowerCase()).replace(/ròng [−-](?=\d)/g, 'ròng ')
  for (const [a, b] of SAID) s = s.replace(a, b)
  s = s.replace(/(\d)\.(?=\d{3}(\D|$))/g, '$1').replace(/(\d)\.(?=\d{3}(\D|$))/g, '$1')
  s = s.replace(/\b(\d{1,2})\/(\d{1,2})\/(\d{4})\b/g, 'ngày $1 tháng $2 năm $3').replace(/\b(\d{1,2})\/(\d{1,2})\b(?!\d)/g, 'ngày $1 tháng $2').replace(/ngày ngày/gi, 'ngày')
  s = s.replace(/[−-](?=\d)/g, (_, i) => /[\d\w]/.test(s[i - 1] ?? '') ? ' đến ' : ' giảm ').replace(/\+(?=\d)/g, ' tăng ')
  s = s.replace(/%/g, ' phần trăm').replace(/(\d) ?đ(?![\p{L}\d])/gu, '$1 đồng').replace(/(\d) ?tr(?![\p{L}\d])/gu, '$1 triệu').replace(/(\d):(\d\d)\b/g, (_, a, b) => `${a} giờ${b === '00' ? '' : ' ' + +b}`)
  s = s.replace(/\b[A-Z][A-Z0-9]{2}\b/g, w => [...w].map(c => LETTER[c] ?? c).join(' '))
  return s.replace(/[()"“”]/g, ', ').replace(/\s+/g, ' ').replace(/[ ,]+([,.;!?])/g, '$1').trim()
}
const voicesNow = () => (window.speechSynthesis?.getVoices() ?? []).filter(v => /^vi/i.test(v.lang))
export const voices = () => new Promise(done => {
  if (!window.speechSynthesis) return done([])
  if (speechSynthesis.getVoices().length) return done(voicesNow())
  const t = setTimeout(() => done(voicesNow()), 1500)
  speechSynthesis.addEventListener('voiceschanged', () => { clearTimeout(t); done(voicesNow()) }, { once: true })
})
let reading = null
export const isReading = id => reading?.id === id
/** Đọc lần lượt các đoạn. Bấm lại lần nữa thì dừng. on(k): đang đọc tới đoạn thứ mấy, -1 là xong. */
export async function read(id, parts, on = () => {}) {
  if (reading) { const same = reading.id === id; stop(); if (same) return }
  const got = await voices()
  if (!got.length) return missing()
  const v = got.find(x => x.name === sound.voice) ?? got.find(x => !x.localService) ?? got[0], me = reading = { id, on }
  parts.forEach((text, k) => {
    for (const [i, bit] of (spoken(text).match(/[^.!?;]+[.!?;]*/g) ?? []).entries()) {
      const u = new SpeechSynthesisUtterance(bit.trim())
      Object.assign(u, { voice: v, lang: v.lang, rate: sound.rate, volume: Math.min(1, sound.vol * 1.6) })
      if (!i) u.onstart = () => reading === me && on(k)
      speechSynthesis.speak(u)
    }
  })
  const last = new SpeechSynthesisUtterance(' ')
  last.voice = v
  last.onend = () => { if (reading === me) { reading = null; on(-1) } }
  speechSynthesis.speak(last)
}
export function stop() { const r = reading; reading = null; window.speechSynthesis?.cancel(); r?.on(-1) }
function missing() {
  const form = dialog(html`<form novalidate>${head('Máy chưa có giọng tiếng Việt')}
    <p>Phần mềm đọc bằng giọng của Windows, mà máy này chưa cài giọng Việt. Thêm một lần là dùng được mãi, miễn phí:</p>
    <ol class="dots" style="list-style:decimal"><li>Mở <b>Cài đặt Windows</b>, chọn <b>Thời gian và ngôn ngữ</b>, rồi <b>Giọng nói</b> (Speech).</li><li>Ở mục Quản lý giọng nói, bấm <b>Thêm giọng nói</b> (Add voices), chọn <b>Tiếng Việt</b>.</li><li>Đợi tải xong rồi mở lại phần mềm.</li></ol>
    <p class="sub">Điện thoại thường có sẵn giọng Việt, mở sổ trên điện thoại là nghe được ngay.</p>
    <footer><button type="button" class="quiet" data-close>Để sau</button>${window.desktop?.speech ? html`<button type="button" class="primary" data-speech>Mở cài đặt giọng nói</button>` : ''}</footer></form>`)
  const b = $('[data-speech]', form)
  if (b) b.onclick = () => window.desktop.speech()
}
