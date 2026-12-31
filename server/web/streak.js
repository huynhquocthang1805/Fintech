// Chuỗi kỷ luật: ngọn nến cao dần theo số phiên liền giữ đủ quy tắc của chính bạn. Phá quy tắc thì nến tắt, thắp lại từ đầu.
import { S, api, dayName, dm, html, num } from './lib.js'

/** Thân nến cao theo quãng đường tới mốc kế tiếp, có lửa khi chuỗi còn. */
export function flame(n, next, h = 132, w = 46) {
  const goal = next ?? n, part = n ? Math.max(.16, Math.min(1, n / Math.max(1, goal))) : .1, top = 34, room = h - top - 4, tall = room * part, y = h - 4 - tall, m = w / 2
  return html`<svg class="wax ${n ? 'lit' : ''}" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true"><path class="plate" d="M2 ${h - 2}H${w - 2}"/><rect class="ghost" x="${m - 9}" y="${top + .5}" width="18" height="${room - .5}"/><rect class="body" x="${m - 9}" y="${y.toFixed(1)}" width="18" height="${tall.toFixed(1)}"/><path class="wick" d="M${m} ${y.toFixed(1)}v-8"/>
    ${n ? html`<g transform="translate(${m} ${(y - 6).toFixed(1)})"><path class="fire" d="M0 0C-7-5-8-12-1-26C0-19 8-15 7-7C6-3 3 0 0 0z"/><path class="core" d="M0-1C-3-4-3-8 0-13C2-9 4-7 3-4C2-2 1-1 0-1z"/></g>` : html`<path class="smoke" d="M${m} ${(y - 10).toFixed(1)}c-4-5 4-8 0-14"/>`}</svg>`
}
export async function habit() {
  const m = S.m, b = S.book, d = await api('habit').catch(() => null)
  return S.m === m && S.book === b ? d : null
}
/** Dòng gọn cho trang Danh mục. */
export const tiny = d => !d?.since && !d?.days.length ? '' : html`<a class="tiny" href="#danh-gia" title="Xem chuỗi kỷ luật">${flame(d.streak, d.next, 64, 30)}<span><b>${num(d.streak)} phiên</b><small>giữ kỷ luật${d.next ? `, tới mốc ${num(d.next)}` : ''}</small></span></a>`

export function panel(d) {
  if (!d?.days.length) return html`<h2>Chuỗi kỷ luật</h2><div class="streak">${flame(0, 5)}<div><p>Ngọn nến được thắp từ lệnh mua đầu tiên.</p><p class="sub">Mỗi phiên giữ đủ quy tắc thì chuỗi dài thêm một. Đứng ngoài không mua cũng là giữ kỷ luật, mua bán nhiều không được cộng thêm gì.</p></div></div>`
  const bad = d.days.findLast(x => !x.ok), show = d.days.slice(-100)
  return html`<h2>Chuỗi kỷ luật</h2><div class="streak">${flame(d.streak, d.next)}<div>
      <p class="big">${d.streak ? `${num(d.streak)} phiên liền` : 'Nến vừa tắt'}</p><p class="sub">${d.next ? `Còn ${num(d.next - d.streak)} phiên tới mốc ${num(d.next)}. ` : ''}Dài nhất ${num(d.best)} phiên.</p>
      <div class="days" role="img" aria-label="${num(show.filter(x => x.ok).length)} trong ${num(show.length)} phiên gần nhất giữ đủ quy tắc">${show.map(x => html`<i class="${x.ok ? 'ok' : 'no'} ${x.n ? 'did' : ''}" title="${dayName(x.d)}: ${x.ok ? x.n ? `${num(x.n)} lệnh, giữ đủ quy tắc` : 'không đặt lệnh' : x.why.join('. ')}"></i>`)}</div></div></div>
    <ul class="rules">${d.rules.map(r => html`<li><span>${r.name}</span><span class="keep"><i style="width:${(r.kept / r.all * 100).toFixed(1)}%"></i></span><b>${num(r.kept)}/${num(r.all)}</b></li>`)}</ul>
    ${bad ? html`<p class="sub" style="margin-top:10px">Lần gần nhất chuỗi bị đứt, ${dm(bad.d)}: ${bad.why.join('. ')}.</p>` : html`<p class="sub" style="margin-top:10px">Chưa lần nào phá quy tắc.</p>`}`
}
