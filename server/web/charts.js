// Biểu đồ giá có vùng kế hoạch kéo được, và biểu đồ đường so sánh. Vẽ bằng Lightweight Charts của TradingView.
import { num, price, short, slot, html, spct, dir, S } from './lib.js'
import { at } from './fan.js'

const LC = window.LightweightCharts
const probe = document.createElement('i')
export function css(name) {
  probe.style.color = `var(--${name})`
  document.body.append(probe)
  const c = getComputedStyle(probe).color
  probe.remove()
  return c
}
const fade = (c, a) => c.replace(/rgba?\(([^,]+),([^,]+),([^,)]+).*/, `rgba($1,$2,$3,${a})`)
const VN = 7 * 3600
const intraday = d => d.length > 10
const stamp = (d, t) => intraday(d) ? t + VN : d

const common = () => ({
  autoSize: true,
  layout: { background: { color: css('page') }, textColor: css('ink2'), fontFamily: '"Encode Sans",system-ui,sans-serif', fontSize: 12,
    panes: { separatorColor: css('line'), separatorHoverColor: css('press') } },
  grid: { vertLines: { visible: false }, horzLines: { color: css('line') } },
  rightPriceScale: { borderVisible: false, entireTextOnly: true }, timeScale: { borderColor: css('line'), minBarSpacing: .3 },
  crosshair: { mode: LC.CrosshairMode.Normal, vertLine: { color: css('edge'), style: 0, labelBackgroundColor: css('ink') }, horzLine: { color: css('edge'), style: 0, labelBackgroundColor: css('ink') } },
  localization: { locale: 'vi-VN', dateFormat: 'dd/MM/yyyy' },
})

/** Tô vùng lãi và vùng lỗ của kế hoạch ở khoảng trống bên phải nến cuối. */
class Zone {
  attached({ chart, series, requestUpdate }) { Object.assign(this, { chart, series, ask: requestUpdate }) }
  set(plan, from) { this.plan = plan; this.from = from; this.ask?.() }
  updateAllViews() {}
  paneViews() { return [{ zOrder: () => this.ink ? 'top' : 'bottom', renderer: () => ({ draw: t => this.draw(t) }) }] }
  draw(target) {
    if (!this.plan) return
    const { entry, stop, target: goal } = this.plan
    const x0 = this.chart.timeScale().timeToCoordinate(this.from), Y = v => this.series.priceToCoordinate(v)
    if (x0 == null || !entry) return
    target.useBitmapCoordinateSpace(({ context: c, bitmapSize: b, horizontalPixelRatio: h, verticalPixelRatio: v }) => {
      const x = (x0 + this.chart.timeScale().options().barSpacing) * h
      for (const [p, color] of [[stop, this.lose], [goal, this.win]]) {
        if (!p) continue
        const a = Y(entry) * v, z = Y(p) * v
        c.fillStyle = color
        c.fillRect(x, Math.min(a, z), b.width - x, Math.abs(z - a))
      }
    })
  }
}

/** Quạt dự báo 20 phiên tới, vẽ mờ sau lưng nến: vùng đậm nhất chứa một nửa số lần, cả quạt chứa 9 trên 10 lần. */
class Cone extends Zone {
  draw(target) {
    const f = this.plan
    if (!f) return
    const ts = this.chart.timeScale(), days = Array.from({ length: 21 }, (_, k) => k), x = days.map(k => ts.logicalToCoordinate(this.from + k)), Y = v => this.series.priceToCoordinate(v)
    const row = k => days.map(h => Y(at(f, f.now, h, k))), rows = [0, 1, 2, 3, 4, 5, 6].map(row)
    if (x.some(v => v == null) || rows.some(r => r.some(v => v == null))) return
    target.useBitmapCoordinateSpace(({ context: c, horizontalPixelRatio: h, verticalPixelRatio: v }) => {
      const go = (r, start) => r.forEach((y, i) => c[start && !i ? 'moveTo' : 'lineTo'](x[i] * h, y * v))
      c.fillStyle = this.color
      for (const [lo, hi, q] of [[0, 6, .1], [1, 5, .14], [2, 4, .2]]) {
        c.globalAlpha = q
        c.beginPath()
        go(rows[lo], true)
        for (let i = 20; i >= 0; i--) c.lineTo(x[i] * h, rows[hi][i] * v)
        c.closePath()
        c.fill()
      }
      c.globalAlpha = .9
      c.strokeStyle = this.color
      c.lineWidth = 1.4 * h
      c.setLineDash([4 * h, 3 * h])
      c.beginPath()
      go(rows[3], true)
      c.stroke()
      c.setLineDash([])
      c.globalAlpha = 1
    })
  }
}

/** Khối lượng theo mức giá trong 20 phiên, vẽ mờ ở mép trái sau lưng nến. Phần đậm hơn chứa 70% khối lượng. */
class Shelf extends Zone {
  draw(target) {
    const z = this.plan
    if (!z) return
    const Y = v => this.series.priceToCoordinate(v)
    target.useBitmapCoordinateSpace(({ context: c, bitmapSize: b, verticalPixelRatio: v }) => {
      const px = Math.abs(Y(z.lo) - Y(z.lo + z.step)), g = Math.max(1, Math.ceil(3 / (px || 3))), most = Math.min(b.width * .2, 260 * v)   // trục giá bị nén thì gộp vài mức lại cho dễ nhìn
      let bins = Array.from({ length: Math.ceil(z.bins.length / g) }, (_, i) => z.bins.slice(i * g, i * g + g).reduce((p, x) => p + x, 0))
      const peak = Math.max(...bins), top = bins.indexOf(peak)
      bins = bins.map(x => x / peak)
      bins.forEach((q, i) => {
        const lo = z.lo + i * z.step * g, hi = lo + z.step * g, a = Y(hi), e = Y(lo)
        if (a == null || e == null || !q) return
        const mid = (lo + hi) / 2
        c.globalAlpha = i === top ? .5 : mid >= z.va[0] && mid <= z.va[1] ? .26 : .12
        c.fillStyle = this.color
        c.fillRect(0, Math.round(a * v), q * most, Math.max(1, Math.round((e - a) * v) - 1))
      })
      c.globalAlpha = 1
    })
  }
}

export function priceChart(el, legend, d, { plan, onDrag, rule, range, marks, zone: shelf0 }) {
  const chart = LC.createChart(el, { ...common(), timeScale: { ...common().timeScale, rightOffset: 13, timeVisible: intraday(d.bars.d[0]) } })
  const up = css('up'), down = css('down')
  // Chừa chỗ cho nhãn giá và khoảng dự báo, vẫn có thể thu nhỏ để xem toàn bộ.
  const view = Math.min(intraday(d.bars.d[0]) ? 160 : 150, Math.max(42, Math.floor((el.clientWidth - 64) / 4.5) - (range ? 21 : 13)))
  const small = d.price < 1, step = S.m === 'vn' ? .01 : d.tick
  const format = { type: 'custom', minMove: step, formatter: x => price(x) }
  const b = d.bars, T = b.d.map((x, i) => stamp(x, b.t[i]))
  let grab = null, fit = []
  const candles = chart.addSeries(LC.CandlestickSeries, { upColor: css('page'), borderUpColor: up, wickUpColor: up, downColor: down, borderDownColor: down, wickDownColor: down,
    priceFormat: format, priceLineColor: css('ink2'), priceLineStyle: 1, autoscaleInfoProvider: original => {
      const r = original()   // nới trục giá để luôn thấy dừng lỗ và mục tiêu
      for (const v of fit) if (r?.priceRange && v) { r.priceRange.minValue = Math.min(r.priceRange.minValue, v); r.priceRange.maxValue = Math.max(r.priceRange.maxValue, v) }
      return r
    } })
  candles.setData(T.map((time, i) => ({ time, open: b.o[i], high: b.h[i], low: b.l[i], close: b.c[i] })))
  const vol = chart.addSeries(LC.HistogramSeries, { priceScaleId: 'vol', priceFormat: { type: 'custom', formatter: short, minMove: 1 }, lastValueVisible: false, priceLineVisible: false })
  vol.setData(T.map((time, i) => ({ time, value: b.v[i], color: fade(b.c[i] >= b.o[i] ? up : down, .32) })))
  chart.priceScale('vol').applyOptions({ scaleMargins: { top: .84, bottom: 0 } })
  chart.priceScale('right').applyOptions({ scaleMargins: { top: .12, bottom: .2 } })
  const line = (key, color, width, pane = 0, extra = {}) => {
    const s = chart.addSeries(LC.LineSeries, { color, lineWidth: width, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, ...extra }, pane)
    s.setData(d.ind[key].map((value, i) => value == null ? { time: T[i] } : { time: T[i], value }))
    return s
  }
  const mas = [['ma20', 'MA20', 1], ['ma50', 'MA50', 2], ['ma200', 'MA200', 2]], drawn = {}
  for (const [k, , w] of mas) drawn[k] = line(k, css(k), w, 0, { priceFormat: format, autoscaleInfoProvider: k === 'ma200' ? () => null : undefined })
  if (S.osc === 'flow') {
    const bars = drawn.cmf = chart.addSeries(LC.HistogramSeries, { priceLineVisible: false, lastValueVisible: false, base: 0, priceFormat: { type: 'custom', minMove: .01, formatter: x => num(x, 1) }, autoscaleInfoProvider: () => ({ priceRange: { minValue: -.55, maxValue: .55 } }) }, 1)
    bars.setData(d.ind.cmf.map((value, i) => value == null ? { time: T[i] } : { time: T[i], value, color: fade(value >= 0 ? up : down, .5) }))
  } else if (S.osc === 'macd') {
    const f = { priceFormat: { type: 'custom', minMove: 1e-8, formatter: x => num(x, small ? 5 : 2) } }
    const bars = drawn.macdh = chart.addSeries(LC.HistogramSeries, { ...f, priceLineVisible: false, lastValueVisible: false }, 1)
    bars.setData(d.ind.macdh.map((value, i) => value == null ? { time: T[i] } : { time: T[i], value, color: fade(value >= 0 ? up : down, .45) }))
    drawn.macd = line('macd', css('ma50'), 2, 1, f)
    drawn.macds = line('macds', css('rest'), 1, 1, f)
  } else {
    const r = drawn.rsi = line('rsi', css('ma50'), 2, 1, { priceFormat: { type: 'custom', minMove: 1, formatter: x => Math.abs(Math.abs(x - 50) - 20) < .5 ? num(x) : '' }, autoscaleInfoProvider: () => ({ priceRange: { minValue: 15, maxValue: 85 } }) })
    for (const v of [30, 70]) r.createPriceLine({ price: v, color: css('ink2'), lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: '' })
  }
  chart.panes()[1].setHeight(Math.round(el.clientHeight * .2))

  // lệnh của người dùng và điểm vào ra của quy tắc
  const spotAt = x => { const k = x.length > 10 && !intraday(b.d[0]) ? x.slice(0, 10) : x; let i = b.d.length - 1; while (i >= 0 && b.d[i] > k) i--; return i }
  const mark = (x, side, text, color) => { const i = spotAt(x); return i < 0 ? null : { time: T[i], position: side === 'buy' ? 'belowBar' : 'aboveBar', shape: side === 'buy' ? 'arrowUp' : 'arrowDown', color, text } }
  const mine = d.mine.map(t => mark(t.d, t.kind, `${t.kind === 'buy' ? 'Mua' : 'Bán'} ${num(t.qty, t.qty % 1 ? 4 : 0)}`, css('ink')))
  const theirs = rule && d.test ? d.test.trades.flatMap(t => [mark(t.in, 'buy', '', css('mine')), mark(t.out, 'sell', '', css('mine'))]) : []
  // mẫu nến: chấm nhỏ màu trung tính, chỉ mẫu gần nhất mới ghi tên
  const seen = marks && d.marks ? b.d.map((x, i) => [i, d.marks[x]?.filter(m => m[1])]).filter(x => x[1]?.length && x[0] >= T.length - 60) : []
  const newest = seen.length && seen.at(-1)[0] >= T.length - 6 ? seen.at(-1)[0] : -1
  const spots = seen.map(([i, m]) => { const side = m.reduce((a, x) => a + x[1], 0); return { time: T[i], position: side > 0 ? 'belowBar' : 'aboveBar', shape: 'circle', color: css(i === newest ? 'ink' : 'edge'), size: .5, text: i === newest ? m[0][0] : '' } })
  LC.createSeriesMarkers(candles, [...spots, ...mine, ...theirs].filter(Boolean).sort((p, q) => p.time < q.time ? -1 : p.time > q.time ? 1 : 0))

  // kế hoạch: ba đường ngang và hai vùng màu
  const zone = new Zone()
  zone.win = fade(up, .13)
  zone.lose = fade(down, .16)
  candles.attachPrimitive(zone)
  const shelf = new Shelf()
  shelf.color = css('ink2')
  candles.attachPrimitive(shelf)
  shelf.set(shelf0)
  const fan = new Cone()
  fan.color = css('mine')
  candles.attachPrimitive(fan)
  const cone = f => fan.set(f ? { ...f, now: b.c.at(-1) } : null, T.length - 1)
  const rails = {}
  const NAMES = { entry: ['Giá vào', css('ink2')], stop: ['Dừng lỗ', down], target: ['Mục tiêu', up] }
  function setPlan(p) {
    plan = p
    const last = b.c.at(-1)
    if (!grab) fit = p ? [p.stop, p.target].filter(v => v > last * .6 && v < last * 1.6) : []
    for (const k in NAMES) {
      const v = p?.[k]
      if (!v || (k === 'entry' && Math.abs(v / b.c.at(-1) - 1) < .001)) { if (rails[k]) candles.removePriceLine(rails[k]); delete rails[k]; continue }
      const o = { price: v, color: NAMES[k][1], lineWidth: k === 'entry' ? 1 : 2, lineStyle: 0, axisLabelVisible: true, title: NAMES[k][0] }
      rails[k] ? rails[k].applyOptions(o) : rails[k] = candles.createPriceLine(o)
    }
    zone.set(p, T.at(-1))
  }
  setPlan(plan)

  // kéo đường dừng lỗ và mục tiêu bằng chuột
  const near = e => {
    const y = e.clientY - el.getBoundingClientRect().top
    return ['stop', 'target'].find(k => plan?.[k] && Math.abs(candles.priceToCoordinate(plan[k]) - y) < (e.pointerType === 'touch' ? 12 : 6))
  }
  const free = on => chart.applyOptions({ handleScroll: on, handleScale: on })
  el.addEventListener('pointerdown', e => { grab = near(e); if (grab) { free(false); el.setPointerCapture(e.pointerId) } }, true)
  el.addEventListener('pointermove', e => {
    if (!grab) { el.style.cursor = near(e) ? 'ns-resize' : ''; return }
    const v = candles.coordinateToPrice(e.clientY - el.getBoundingClientRect().top)
    if (v > 0) onDrag(grab, v)
  }, true)
  const drop = () => { if (grab) { grab = null; free(true); setPlan(plan) } }
  el.addEventListener('pointerup', drop, true)
  el.addEventListener('pointercancel', drop, true)

  // dòng đọc số ở góc trên
  const index = new Map(T.map((t, i) => [t, i]))
  const ind = (k, i) => { let j = Math.min(i, d.ind[k].length - 1); while (j > 0 && d.ind[k][j] == null) j--; return d.ind[k][j] }   // nến đang chạy chưa có chỉ báo thì đọc của nến trước
  function read(i) {
    const ref = b.c[i - 1]
    slot(legend, html`<div class="legend"><span>${intraday(b.d[i]) ? new Date((b.t[i] + VN) * 1000).toLocaleString('vi-VN', { timeZone: 'UTC', dateStyle: 'short', timeStyle: 'short' }) : b.d[i].split('-').reverse().join('/')}</span>
      <span>Mở <b>${price(b.o[i])}</b></span><span>Cao <b>${price(b.h[i])}</b></span><span>Thấp <b>${price(b.l[i])}</b></span><span>Đóng <b>${price(b.c[i])}</b>
      ${ref ? html` <b class="${dir(b.c[i] - ref)}">${spct(b.c[i] / ref - 1, 2)}</b>` : ''}</span><span>KL <b>${short(b.v[i])}</b></span></div>
      <div class="legend">${mas.map(([k, n]) => html`<span><i class="key" style="color:${css(k)}"></i>${n} <b>${price(ind(k, i))}</b></span>`)}
      ${S.osc === 'flow' ? html`<span>CMF 20 <b class="${dir(ind('cmf', i))}">${num(ind('cmf', i), 2)}</b> MFI <b>${num(ind('mfi', i))}</b></span>` : S.osc === 'macd' ? html`<span>MACD <b>${num(ind('macd', i), small ? 5 : 2)}</b> Tín hiệu <b>${num(ind('macds', i), small ? 5 : 2)}</b></span>` : html`<span>RSI <b>${num(ind('rsi', i))}</b></span>`}${marks && d.marks?.[b.d[i]] ? html`<span>Nến <b>${d.marks[b.d[i]].map(m => m[0]).join(', ')}</b></span>` : ''}</div>`)
  }
  let eye = T.length - 1
  const calc = running(b)
  read(eye)
  chart.subscribeCrosshairMove(p => read(eye = index.get(p.time) ?? T.length - 1))
  chart.timeScale().setVisibleLogicalRange({ from: T.length - view, to: T.length + (range ? 21 : 13) })
  if (range) cone(range)
  return {
    setPlan,
    cone,
    zone: z => shelf.set(z),
    /** Giá vừa đổi: sửa nến cuối, khối lượng, rồi tính lại chỉ báo của nến đang chạy. */
    live(q) {
      const i = T.length - 1, px = q.price, full = S.m === 'vn' && d.tf === '1d' && q.traded && b.d[i] === S.st.now.slice(0, 10)
      if (!px || (px === b.c[i] && (!full || q.vol === b.v[i]))) return
      b.c[i] = px
      b.h[i] = full ? q.h || px : Math.max(b.h[i], px)
      b.l[i] = full ? q.l || px : Math.min(b.l[i], px)
      if (full) { b.o[i] = q.o || b.o[i]; b.v[i] = q.vol; vol.update({ time: T[i], value: q.vol, color: fade(px >= b.o[i] ? up : down, .32) }) }
      candles.update({ time: T[i], open: b.o[i], high: b.h[i], low: b.l[i], close: px })
      for (const [k, v] of Object.entries(calc.at(px))) {
        d.ind[k][i] = v
        if (v != null) drawn[k]?.update(k === 'macdh' || k === 'cmf' ? { time: T[i], value: v, color: fade(v >= 0 ? up : down, k === 'cmf' ? .5 : .45) } : { time: T[i], value: v })
      }
      if (eye === i) read(i)
    },
    destroy: () => chart.remove(),
  }
}

/** Chỉ báo của nến đang chạy. Phần quá khứ tính sẵn một lần, giá mới tới chỉ tính nốt một bước. */
function running(b) {
  const n = b.c.length - 1, c = b.c, ago = k => c.slice(Math.max(0, n - k + 1), n), sum = a => a.reduce((x, y) => x + y, 0)
  const rest = [20, 50, 200].map(k => n >= k ? sum(ago(k)) : null)
  let g = 0, l = 0, fast = c[0], slow = c[0], sig = 0
  for (let i = 1; i < n; i++) {
    const x = c[i] - c[i - 1], w = i <= 14 ? 1 / i : 1 / 14
    g += (Math.max(x, 0) - g) * w
    l += (Math.max(-x, 0) - l) * w
    fast += (c[i] - fast) * 2 / 13
    slow += (c[i] - slow) * 2 / 27
    sig += (fast - slow - sig) * .2
  }
  const flow = i => b.h[i] > b.l[i] ? (2 * b.c[i] - b.h[i] - b.l[i]) / (b.h[i] - b.l[i]) * b.v[i] : 0, mid = i => (b.h[i] + b.l[i] + b.c[i]) / 3
  return { at(px) {
    const out = {}
    ;['ma20', 'ma50', 'ma200'].forEach((k, j) => { if (rest[j] != null) out[k] = (rest[j] + px) / [20, 50, 200][j] })
    if (n > 40) {
      const x = px - c[n - 1], a = g + (Math.max(x, 0) - g) / 14, z = l + (Math.max(-x, 0) - l) / 14
      out.rsi = a + z ? 100 * a / (a + z) : 50
      const m = fast + (px - fast) * 2 / 13 - slow - (px - slow) * 2 / 27, s = sig + (m - sig) * .2
      Object.assign(out, { macd: m, macds: s, macdh: m - s })
      let f = 0, v = 0, up = 0, dn = 0
      for (let i = n - 19; i <= n; i++) { f += flow(i); v += b.v[i] }
      for (let i = n - 13; i <= n; i++) { const w = mid(i) * b.v[i]; if (mid(i) > mid(i - 1)) up += w; else if (mid(i) < mid(i - 1)) dn += w }
      out.cmf = v ? f / v : 0
      out.mfi = up + dn ? 100 * up / (up + dn) : 50
    }
    return out
  } }
}

/** Diễn biến trong phiên: giá ở trên, tổng mua chủ động trừ bán chủ động cộng dồn ở dưới, chung trục thời gian. */
export function dayChart(el, legend, d) {
  const T = d.t.map((_, i) => i * 300 + 946684800), clockAt = t => d.t[Math.round((t - 946684800) / 300)] ?? ''
  const chart = LC.createChart(el, { ...common(), handleScroll: false, handleScale: false, timeScale: { ...common().timeScale, tickMarkFormatter: clockAt, timeVisible: true }, localization: { locale: 'vi-VN', timeFormatter: clockAt } })
  chart.priceScale('right').applyOptions({ scaleMargins: { top: .1, bottom: .1 } })
  const line = chart.addSeries(LC.LineSeries, { color: css('ink'), lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerRadius: 4, priceFormat: { type: 'custom', minMove: S.m === 'vn' ? .01 : 1e-8, formatter: x => price(x) } })
  line.setData(T.map((time, i) => ({ time, value: d.price[i] })))
  const up = css('up'), down = css('down')
  const net = chart.addSeries(LC.BaselineSeries, { baseValue: { type: 'price', price: 0 }, topLineColor: up, topFillColor1: fade(up, .3), topFillColor2: fade(up, .08), bottomLineColor: down, bottomFillColor1: fade(down, .08), bottomFillColor2: fade(down, .3), lineWidth: 2, priceLineVisible: false, lastValueVisible: false,
    priceFormat: { type: 'custom', minMove: .01, formatter: x => num(x, Math.abs(x) >= 10 || !x ? 0 : 1) } }, 1)
  net.setData(T.map((time, i) => ({ time, value: d.net[i] })))
  chart.panes()[1].setHeight(Math.round(el.clientHeight * .42))
  chart.timeScale().fitContent()
  const at = new Map(T.map((t, i) => [t, i]))
  const read = i => slot(legend, html`<span>${d.t[i]}</span><span><i class="key" style="color:${css('ink')}"></i>Giá <b>${price(d.price[i])}</b></span><span>Mua trừ bán chủ động, cộng dồn <b class="${dir(d.net[i])}">${num(d.net[i], Math.abs(d.net[i]) < 100 ? 1 : 0)} ${d.unit}</b></span>`)
  read(T.length - 1)
  chart.subscribeCrosshairMove(p => read(at.get(p.time) ?? T.length - 1))
  return { destroy: () => chart.remove() }
}

/** Mốc thời gian của biểu đồ đường: ngày dạng chữ, hoặc số giây nếu một ngày có nhiều mốc. */
const moment = t => typeof t === 'number' ? new Date(t * 1000).toISOString().replace(/^(\d+)-(\d+)-(\d+)T(\d+:\d+).*/, '$4 $3/$2/$1') : t.split('-').reverse().join('/')

/** Nhiều đường trên một trục, chú thích phía trên cho biết giá trị tại điểm đang trỏ. */
export function lineChart(el, legend, dates, series, { format, axis = format, log = false, steps = false, zero = !log }) {
  const clocked = typeof dates[0] === 'number', base = common()
  const chart = LC.createChart(el, { ...base, handleScroll: false, handleScale: false, timeScale: { ...base.timeScale, ...(clocked ? { timeVisible: true, tickMarkFormatter: t => moment(t).slice(6, 11) } : {}) }, localization: { ...base.localization, ...(clocked ? { timeFormatter: moment } : {}) } })
  chart.priceScale('right').applyOptions({ mode: log ? 1 : 0, scaleMargins: { top: .08, bottom: .08 } })
  const lines = series.map(s => {
    const x = chart.addSeries(LC.LineSeries, { color: css(s.color), lineWidth: s.thin ? 1 : 2, lineStyle: s.dash ? 2 : 0, lineType: steps ? 1 : 0, priceLineVisible: false, lastValueVisible: false, crosshairMarkerRadius: 4, crosshairMarkerBorderColor: css('page'), crosshairMarkerBorderWidth: 2,
      priceFormat: { type: 'custom', minMove: 1e-4, formatter: axis } })
    x.setData(dates.map((time, i) => s.data[i] == null ? { time } : { time, value: s.data[i] }))
    return x
  })
  if (zero) lines[0].createPriceLine({ price: 0, color: css('edge'), lineWidth: 1, lineStyle: 0, axisLabelVisible: false, title: '' })
  chart.timeScale().fitContent()
  const at = new Map(dates.map((d, i) => [d, i]))
  const read = i => slot(legend, html`<span>${moment(dates[i])}</span>${series.filter(s => !s.quiet).map(s => html`<span><i class="key" style="color:${css(s.color)}${s.dash ? ';border-top-style:dashed' : ''}"></i>${s.name} <b>${s.data[i] == null ? '–' : format(s.data[i])}</b></span>`)}`)
  let eye = dates.length - 1
  read(eye)
  chart.subscribeCrosshairMove(p => read(eye = at.get(p.time) ?? dates.length - 1))
  return {
    destroy: () => chart.remove(), axis: () => chart.priceScale('right').width(),
    last(vals) {
      const i = dates.length - 1
      vals.forEach((v, k) => { if (v != null) { series[k].data[i] = v; lines[k].update({ time: dates[i], value: v }) } })
      if (eye === i) read(i)
    },
  }
}
