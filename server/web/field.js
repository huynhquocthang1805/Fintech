// Bản đồ thị trường tự sống: lấy bảng giá, xếp chỗ, rồi tô lại màu theo giá trực tiếp. Dùng cho Bảng điện, và cho trang Danh mục khi chưa giữ mã nào.
import { S, api, html, slot } from './lib.js'
import { board } from './board.js'
import { alive, arrange, heat } from './heat.js'
import { feed } from './live.js'
import * as zone from './zone.js'

export class Field {
  /** spot: chỗ vẽ. on: trang này còn đang mở không. least: ô nhỏ nhất còn đọc được, điểm ảnh vuông. */
  constructor({ spot, on, least = 900, pad = () => 0, after }) { Object.assign(this, { spot, on, least, pad, after, plan: null, at: 0, timer: 0, due: 0 }) }
  async open() {
    this.plan = null
    // phần quanh bản đồ hiện ra dần làm chỗ vẽ đổi cỡ, đổi là xếp lại cho vừa khít
    this.eye?.disconnect()
    this.eye = new ResizeObserver(() => { const el = this.spot(); if (el && this.plan && this.on() && (el.clientHeight !== this.plan.H || el.clientWidth - this.pad() !== this.plan.W)) this.draw() })
    this.eye.observe(this.spot())
    board.reset()
    if (board.rows.length) this.draw()      // vừa ở Bảng giá sang thì có ngay, khỏi đợi
    await this.load()
  }
  stop() { this.eye?.disconnect(); clearTimeout(this.timer); clearTimeout(this.due); this.timer = this.due = 0 }
  async load() {
    clearTimeout(this.timer)
    const m = S.m, d = await api('board', { q: { v: board.v } }).catch(() => null)
    if (S.m !== m || !this.on()) return
    if (d) { board.take(d); if (board.rows.length) { this.draw(); zone.again() } else if (d.error) slot(this.spot(), html`<p class="sub" style="padding:30px">${d.error}</p>`) }
    this.timer = setTimeout(() => this.load(), !d || d.busy ? 4000 : feed.on === 'live' ? 120_000 : 25_000)
  }
  tick(d) {
    if (d.q && board.rows.length) { for (const s in d.q) { const r = board.at.get(s); if (r) board.fill(r, d.q[s]) } zone.tick() }
    this.due ||= setTimeout(() => { this.due = 0; if (this.on()) this.draw() }, 900)
  }
  draw() {
    const el = this.spot(), vn = S.m === 'vn'
    if (!el || !board.rows.length) return
    const W = el.clientWidth - this.pad(), H = el.clientHeight, now = board.rows.filter(r => alive(r, vn)), early = vn && now.length < 20      // trước giờ mở cửa bảng giá về 0, tạm xếp theo giá trị trung bình 20 phiên
    const rows = early ? board.rows.filter(r => r.val20 > 0).map(r => ({ ...r, val: r.val20 })) : now
    if (!rows.length) return void slot(el, html`<p class="sub" style="padding:30px">Phiên này chưa có mã nào khớp lệnh.</p>`)
    if (this.early !== early) { this.early = early; this.plan = null }
    // giữ nguyên chỗ các ô trong một phút rưỡi, chỉ đổi màu và số, để bản đồ không nhảy lung tung
    if (!this.plan || this.plan.W !== W || this.plan.H !== H || Date.now() - this.at > 90_000) { this.plan = arrange(rows, W, H, vn, this.least); this.at = Date.now() } else for (const t of this.plan.tiles) t[0] = board.at.get(t[0].s) ?? t[0]
    slot(el, heat(this.plan, true, s => board.at.get(s)))
    this.after?.()
  }
}
