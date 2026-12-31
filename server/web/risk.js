// Khối Rủi ro danh mục ở trang Danh mục.
import { S, dir, dm, html, link, money, num, pct, slot, spct } from './lib.js'

export function danger(el, r) {
  if (!el) return
  if (!r?.n) return void slot(el, r?.error ? html`<div class="cell"><h2>Rủi ro danh mục</h2><p class="sub" style="margin-top:4px">${r.error}</p></div>` : '')
  const eq = r.equity, share = x => eq > 0 ? pct(x / eq) + ' tài sản' : ''
  slot(el, html`<div class="split half"><section class="cell"><h2>Rủi ro danh mục</h2>
      <p class="lab" style="margin-top:8px">Nếu ${r.index} giảm ${pct(r.shock, 0)}, bạn mất khoảng</p><p class="big down">${money(r.lose)}</p><p class="sub">${share(r.lose)}. Beta ${num(r.beta, 2)}: ${r.index} đi 1% thì danh mục thường đi ${num(r.beta, 2)}%.</p>
      ${r.notes.map(([k, t]) => html`<p class="note" style="margin-top:10px">${t}</p>`)}
      <dl class="kpis"><div><dt>Một phiên xấu, 20 phiên gặp một lần</dt><dd>${money(r.day95)}<small>${share(r.day95)}</small></dd></div>
        <div><dt>Một tháng xấu, 20 tháng gặp một lần</dt><dd>${money(r.month95)}<small>${share(r.month95)}</small></dd></div>
        <div><dt>Đợt sụt sâu nhất một năm qua</dt><dd>${pct(-r.dd)}<small>nếu giữ đúng danh mục này</small></dd></div></dl>
      <p class="sub" style="margin-top:12px">Đo trên ${num(r.span)} phiên gần nhất với đúng tỷ trọng hiện tại. Tương lai có thể xấu hơn mọi thứ đã xảy ra.</p></section>
    <section class="cell"><h3>Mã nào hay đi cùng nhau</h3><p class="sub">Từ 0 là không liên quan tới 1 là luôn cùng lên cùng xuống, đo 120 phiên. Càng nhiều ô đậm thì chia ra nhiều mã càng ít tác dụng.</p>${r.n > 1 ? matrix(r) : html`<p style="margin-top:8px">Bạn chỉ giữ một mã, nên mọi rủi ro dồn vào mã đó.</p>`}
      <div class="scroll" style="margin-top:14px"><table><thead><tr><th>Mã</th><th>Tỷ trọng</th><th>Beta</th><th>Mất nếu ${r.index} −${pct(r.shock, 0)}</th><th>Bán hết cần</th></tr></thead><tbody>${r.rows.map(x => html`<tr><td>${link(x.symbol)}</td><td>${pct(x.weight, 0)}</td><td>${num(x.beta, 2)}</td><td class="down">${money(x.lose)}</td><td>${x.days == null ? '' : x.days < 1 ? 'trong phiên' : `${num(x.days, x.days < 10 ? 1 : 0)} phiên`}</td></tr>`)}</tbody></table></div>
      ${r.worst?.length ? html`<details class="fold"><summary>${S.m === 'vn' ? 'Năm phiên thị trường tệ nhất, danh mục này ra sao' : 'Năm ngày Bitcoin tệ nhất, danh mục này ra sao'}</summary><table class="cmp"><thead><tr><th>Ngày</th><th>${r.index}</th><th>Danh mục này</th></tr></thead><tbody>${r.worst.map(x => html`<tr><td>${dm(x.d)}/${x.d.slice(0, 4)}</td><td class="${dir(x.index)}">${spct(x.index)}</td><td class="${dir(x.mine)}">${spct(x.mine)}</td></tr>`)}</tbody></table></details>` : ''}</section></div>`)
}

function matrix(r) {
  const n = r.names.map(s => s.replace(/USDT$/, ''))
  return html`<div class="scroll" style="margin-top:10px"><table class="corr"><thead><tr><th></th>${n.map(s => html`<th>${s}</th>`)}</tr></thead><tbody>${n.map((s, i) => html`<tr><th>${s}</th>${n.map((t, j) => i === j ? html`<td class="self"></td>` : html`<td style="background:color-mix(in srgb,var(--ink) ${Math.round(Math.max(0, r.corr[i][j]) * 62)}%,var(--page));${r.corr[i][j] > .62 ? 'color:var(--page)' : ''}" title="${s} và ${t}">${num(r.corr[i][j], 1)}</td>`)}</tr>`)}</tbody></table></div>`
}
