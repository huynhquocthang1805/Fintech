// Phòng họp bot: mỗi bot một dáng đầu, nói xong thì bước ra thước theo ý kiến của mình. Bên trái là tiêu cực, bên phải là tích cực.
import { calm, html, slot } from './lib.js'

/** Dáng đầu gợi đúng việc của từng bot: nến, giọt nước, tòa nhà, tờ báo, quả đất, tấm khiên, cặp sừng, lục giác. */
const HEAD = {
  'ky-thuat': 'M9 13h26v24H9zM22 13V4M16 4h12', 'dong-tien': 'M22 4C30 14 37 20 37 27a15 13 0 0 1-30 0C7 20 14 14 22 4z', 'co-ban': 'M8 38V15h8V7h12v8h8v23z', 'tin-tuc': 'M7 8h23l7 7v23H7zM30 8v7h7',
  'vi-mo': 'M22 6a16 16 0 1 0 0 32 16 16 0 0 0 0-32zM2 25c6 6 34 6 40-6', 'rui-ro': 'M22 4l15 5v12c0 9-6 14-15 18C13 35 7 30 7 21V9z', 'phan-bien': 'M9 14L5 3l9 6a17 17 0 0 1 16 0l9-6-4 11a16 16 0 1 1-26 0z', 'truong-nhom': 'M22 3l16 9v20l-16 9-16-9V12z',
  'hoc-may': 'M8 9h28v27H8zM14 9V4M22 9V4M30 9V4', 'quy-tac': 'M7 30L22 5l15 25-15 9z', 'bot-ai': 'M22 4l5 9 10 2-7 8 1 11-9-4-9 4 1-11-7-8 10-2z', 'ngau-nhien': 'M9 8h26v26H9z',
  'xu-huong': 'M4 36L16 14l8 9 7-15 9 28z', nganh: 'M7 37V20h9V12h11V5h10v32z', 'mo-hinh': 'M22 4l16 7v7l-5 3 5 3v7l-16 8-16-8v-7l5-3-5-3v-7z', 'tien-le': 'M10 5h24v7l-8 9 8 9v8H10v-8l8-9-8-9z',
  'phe-tang': 'M10 15C5 13 3 8 4 3c3 5 7 6 11 6h14c4 0 8-1 11-6 1 5-1 10-6 12v11c0 7-6 13-12 13S10 33 10 26z', 'phe-giam': 'M11 12a5.500 5.500 0 1 1 7-5.200h8a5.500 5.500 0 1 1 7 5.200c3 3 4 7 4 12 0 9-7 15-15 15S7 33 7 24c0-5 1-9 4-12z', 'mua-giu': 'M22 5a17 17 0 1 0 0 34 17 17 0 0 0 0-34z',
}
const MOUTH = { good: 'M15 28q7 6 14 0', bad: 'M15 31q7-6 14 0', flat: 'M16 29h12', talk: 'M18 27h8v5h-8z' }
export const face = (id, mood = 'flat', size = 44, talk = false) => html`<svg class="bot m-${mood} ${talk ? 'talk' : ''}" viewBox="0 0 44 44" width="${size}" height="${size}" aria-hidden="true"><path class="head" d="${HEAD[id] ?? HEAD['mua-giu']}"/><g class="eyes"><circle cx="16.500" cy="21" r="2.300"/><circle cx="27.500" cy="21" r="2.300"/></g><path class="mouth" d="${talk ? MOUTH.talk : MOUTH[mood] ?? MOUTH.flat}"/></svg>`

const SURE = { cao: .9, 'trung bình': .62, vừa: .62, thấp: .34 }
export const place = b => !b ? 0 : typeof b.lean === 'number' ? b.lean : (b.stance === 'good' ? 1 : b.stance === 'bad' ? -1 : 0) * (SURE[String(b.sure ?? '').toLowerCase()] ?? .6)
const CHAIR = { buy: .8, add: .8, wait: 0, keep: 0, avoid: -.8, cut: -.7, exit: -.95 }
const mood = v => v > .1 ? 'good' : v < -.1 ? 'bad' : 'flat'
/** Câu mới nhất bot đang nói, bỏ dòng đầu chỉ ghi lập trường. */
const tail = t => {
  const s = (t ?? '').replace(/^\W*(LẬP TRƯỜNG|ĐỘ CHẮC|KẾT LUẬN|CHIỀU|XÁC SUẤT).*$/gmi, '').replace(/<\/?\w*>?/g, '').replace(/[*#`•]|^\s*[-–]\s*/gm, '').replace(/\s+/g, ' ').trim(), cut = s.split(/(?<=[.!?])\s/), last = cut.at(-1).length < 24 && cut.length > 1 ? cut.slice(-2).join(' ') : cut.at(-1)
  return last.length > 170 ? '…' + last.slice(-170).replace(/^\S*\s/, '') : last
}

/** state: {names, live: {bot: chữ đang viết}, done: {bot: {stance, sure}}, final: {call}, note, title}. */
export function stage(state, W) {
  const ids = Object.keys(state.names).filter(k => k !== 'truong-nhom'), n = ids.length, size = W < 620 ? 34 : 46, seat = i => (i + .5) / n * W, talking = [...ids, 'truong-nhom'].filter(k => state.live[k] != null && !state.done[k] && !(k === 'truong-nhom' && state.final))
  const spot = state.speak ?? (talking.length ? talking[Math.floor(Date.now() / 2600) % talking.length] : null), lanes = []
  const placed = [...ids.filter(k => state.done[k]).map(k => [k, place(state.done[k])]), ...(state.final ? [['truong-nhom', state.final.lean ?? CHAIR[state.final.call] ?? 0]] : [])].sort((a, b) => a[1] - b[1]).map(([k, v]) => {
    const x = Math.max(size, Math.min(W - size, W / 2 + v * (W / 2 - size)))
    let lane = 0
    while (lanes[lane] != null && x - lanes[lane] < size + 22) lane++
    lanes[lane] = x
    return [k, { x, y: 172 - lane * (size + 24) - (k === 'truong-nhom' ? 9 : 0), v }]
  })
  const at = Object.fromEntries(placed), high = Math.max(0, lanes.length - 1) * (size + 24) + (state.final ? 9 : 0), H = 286 + Math.max(0, high - 60), drop = H - 286
  const spotX = spot ? at[spot]?.x ?? (ids.includes(spot) ? seat(ids.indexOf(spot)) : W / 2) : W / 2, said = spot ? tail(state.live[spot] ?? state.words?.[spot]) : ''
  const name = k => (state.names[k] ?? state.sides?.[k])?.replace(/^Bot /, '')
  return html`<div class="meet" style="height:${H}px"><div class="mic ${spot ? '' : 'off'}" style="--x:${spotX.toFixed(0)}px">${spot ? html`<b>${name(spot)}</b> ${said || 'đang đọc số liệu…'}` : state.title}</div>
    <div class="ruler" style="top:${172 + drop + size + 20}px"><span class="down">Tiêu cực</span><i></i><span class="up">Tích cực</span></div>
    ${[...ids, ...(state.names['truong-nhom'] ? ['truong-nhom'] : [])].map((k, i) => {
      const p = at[k], x = p ? p.x : k === 'truong-nhom' ? W / 2 : seat(i), y = p ? p.y + drop : k === 'truong-nhom' ? 74 : 74, chair = k === 'truong-nhom'
      if (chair && !p && !(state.live[k] != null)) return ''
      return html`<div class="seat ${p ? 'sat' : ''} ${k === spot ? 'spot' : ''} ${chair ? 'chair-bot' : ''}" data-bot="${k}" style="transform:translate(${(x - 48).toFixed(1)}px,${y}px)">${face(k, p ? mood(p.v) : 'flat', chair ? size + 8 : size, k === spot && !p)}<small>${name(k)}</small></div>` })}</div>`
}

/** Chiếu lại cuộc họp đã có: lần lượt từng bot nói ý chính rồi ra thước. Không gọi AI thêm lần nào. */
export async function replay(el, last, alive) {
  const state = { names: last.names, live: {}, done: {}, words: {}, final: null }, wait = ms => new Promise(r => setTimeout(r, ms)), W = () => el.clientWidth, show = () => el.isConnected && slot(el, stage(state, W()))
  for (const k of Object.keys(last.names).filter(k => last.bots[k])) {
    state.live[k] = last.bots[k].points?.[0] ?? ''
    state.speak = k
    show()
    await wait(calm() ? 300 : 1900)
    if (!alive()) return
    state.done[k] = last.bots[k]
    state.speak = null
    show()
    await wait(calm() ? 50 : 420)
    if (!alive()) return
  }
  for (const [k, text] of last.sides ?? []) {      // phòng họp thị trường: hai phe nói trước khi chủ tọa chốt
    state.sides = { ...state.sides, [k]: k === 'phe-tang' ? 'Phe tăng' : 'Phe giảm' }
    state.live[k] = text
    state.speak = k
    show()
    await wait(calm() ? 300 : 2600)
    if (!alive()) return
  }
  state.live['truong-nhom'] = last.final.brief ?? ''
  state.speak = 'truong-nhom'
  show()
  await wait(calm() ? 300 : 2600)
  if (!alive()) return
  state.final = last.final
  state.speak = null
  state.title = `${last.chair ?? 'Trưởng nhóm'} chốt: ${last.call_name ?? 'chưa rõ'}`
  show()
}
