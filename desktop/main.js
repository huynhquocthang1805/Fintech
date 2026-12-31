'use strict'
// Vỏ phần mềm Windows: mở cửa sổ, chạy máy chủ Python đi kèm, khay hệ thống và thông báo.
const { app, BrowserWindow, Menu, Tray, Notification, ipcMain, nativeImage, nativeTheme, screen, session, shell } = require('electron')
const { spawn } = require('node:child_process')
const fs = require('node:fs')
const path = require('node:path')

const NAME = 'Sổ giao dịch', AUMID = 'SoGiaoDich.App', WIN = process.platform === 'win32'
const root = app.isPackaged ? process.resourcesPath : path.join(__dirname, '..', 'stage', 'resources')
const icon = path.join(__dirname, WIN ? 'icon.ico' : 'icon.png')
app.setName(NAME)
app.setPath('userData', process.env.SO_GIAO_DICH_SHELL || path.join(app.getPath('appData'), 'SoGiaoDich'))
if (WIN) app.setAppUserModelId(AUMID)
app.commandLine.appendSwitch('disable-component-update')
app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required')      // tiếng báo phải kêu được cả khi chưa bấm gì
if (!app.requestSingleInstanceLock()) app.exit(0)

const keep = path.join(app.getPath('userData'), 'cua-so.json'), logFile = path.join(app.getPath('userData'), 'nhat-ky.txt')
let win = null, mini = null, tray = null, server = null, address = null, leaving = false, crashes = [], notes = new Set()
let conf = { tray: false, login: false, theme: 'system', bounds: null, max: false, mini: null, small: false, auto: false }
try { conf = { ...conf, ...JSON.parse(fs.readFileSync(keep, 'utf8')) } } catch {}
const remember = () => { try { fs.mkdirSync(path.dirname(keep), { recursive: true }); fs.writeFileSync(keep, JSON.stringify(conf)) } catch {} }
const log = text => { try { if (fs.existsSync(logFile) && fs.statSync(logFile).size > 1e6) fs.truncateSync(logFile); fs.appendFileSync(logFile, `${new Date().toISOString()} ${text.trimEnd()}\n`) } catch {} }
nativeTheme.themeSource = conf.theme

// ---------- máy chủ Python ----------
function start() {
  address = null
  const exe = process.env.SO_GIAO_DICH_PYTHON || path.join(root, 'python', 'python.exe'), dir = path.join(root, 'server')
  log(`khởi động ${exe}`)
  const p = server = spawn(exe, ['-X', 'utf8', '-E', '-s', '-u', path.join(dir, 'app.py'), '--desktop', '--port', '8791'], { cwd: dir, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] })
  let out = '', err = '', over = false
  p.stdin.on('error', () => {})
  p.stdout.setEncoding('utf8').on('data', t => {
    if (address) return
    out += t
    const m = out.match(/http:\/\/127\.0\.0\.1:\d+\//)
    if (m) { address = m[0]; log(`máy chủ ở ${address}`); open() }
  })
  p.stderr.setEncoding('utf8').on('data', t => { err = (err + t).slice(-4000); log(t) })
  const end = why => {
    if (over || server !== p) return
    over = true
    server = null
    log(`máy chủ dừng: ${why}`)
    if (leaving) return
    const now = Date.now()
    crashes = crashes.filter(t => now - t < 60_000).concat(now)
    if (crashes.length <= 3 && address) return void setTimeout(start, 600)
    address = null
    fail(err || String(why))
  }
  p.on('error', e => end(e.message))
  p.on('exit', (code, sig) => end(`mã ${code ?? sig}`))
}
const page = (name, q) => win?.loadFile(path.join(__dirname, name), { query: q })
function open() {
  if (!win || !address) return
  const u = win.webContents.getURL(), hash = u.startsWith(address) && u.includes('#') ? u.slice(u.indexOf('#')) : ''
  win.loadURL(address + hash).catch(() => {})
  if (mini) mini.loadURL(address + 'mini.html').catch(() => {})
  else if (conf.small) float(true)
}
function fail(text) { page('loi.html', { t: text.trim().split('\n').slice(-6).join('\n'), log: logFile }) }

// ---------- cửa sổ ----------
const ours = url => !!address && url.startsWith(address)
const outside = url => { if (/^https:\/\//i.test(url)) shell.openExternal(url).catch(() => {}) }
function seen(b) { return b && screen.getAllDisplays().some(d => b.x < d.workArea.x + d.workArea.width - 80 && b.x + b.width > d.workArea.x + 80 && b.y >= d.workArea.y - 10 && b.y < d.workArea.y + d.workArea.height - 80) }
function create(hidden) {
  const area = screen.getPrimaryDisplay().workAreaSize, size = seen(conf.bounds) ? conf.bounds : { width: Math.min(1500, Math.round(area.width * .92)), height: Math.min(960, Math.round(area.height * .94)) }
  win = new BrowserWindow({ ...size, minWidth: 720, minHeight: 520, show: false, title: NAME, icon, backgroundColor: nativeTheme.shouldUseDarkColors ? '#000000' : '#ffffff', autoHideMenuBar: true,
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, sandbox: true, nodeIntegration: false, spellcheck: false } })
  if (conf.max) win.maximize(), hidden && win.hide()
  win.once('ready-to-show', () => { if (!hidden) win.show() })
  const place = () => { if (!win || win.isMinimized() || !win.isVisible()) return; conf.max = win.isMaximized(); if (!conf.max && !win.isFullScreen()) conf.bounds = win.getBounds() }
  win.on('resize', place).on('move', place).on('maximize', place).on('unmaximize', place)
  win.on('close', e => { place(); remember(); if (!leaving && conf.tray) { e.preventDefault(); win.hide(); shelf() } })
  win.on('closed', () => { win = null; ending = true; mini?.destroy(); mini = null; ending = false })
  // thu nhỏ phần mềm thì cửa sổ mini tự hiện, mở lại thì tự cất, nếu người dùng bật
  const away = () => { if (conf.auto && !mini && !leaving) { float(true); byItself = true } }, back = () => { if (byItself && mini) { byItself = false; mini.close() } }
  win.on('minimize', away).on('hide', away).on('restore', back).on('show', back)
  const w = win.webContents
  w.setWindowOpenHandler(({ url }) => { outside(url); return { action: 'deny' } })
  w.on('will-navigate', (e, url) => { if (!ours(url)) { e.preventDefault(); outside(url) } })
  w.on('will-attach-webview', e => e.preventDefault())
  w.on('context-menu', (_, p) => {
    const can = p.editFlags, items = p.isEditable ? [{ label: 'Cắt', role: 'cut', enabled: can.canCut }, { label: 'Sao chép', role: 'copy', enabled: can.canCopy }, { label: 'Dán', role: 'paste', enabled: can.canPaste }, { type: 'separator' }, { label: 'Chọn hết', role: 'selectAll' }]
      : p.selectionText.trim() ? [{ label: 'Sao chép', role: 'copy' }] : p.linkURL && !ours(p.linkURL) ? [{ label: 'Mở bằng trình duyệt', click: () => outside(p.linkURL) }] : []
    if (items.length) Menu.buildFromTemplate(items).popup({ window: win })
  })
  w.on('before-input-event', (e, k) => {
    if (k.type !== 'keyDown') return
    const ctrl = k.control || k.meta, key = k.key.toLowerCase(), zoom = z => { w.setZoomLevel(Math.max(-3, Math.min(4, z))); e.preventDefault() }
    if (ctrl && (key === '=' || key === '+')) zoom(w.getZoomLevel() + .5)
    else if (ctrl && key === '-') zoom(w.getZoomLevel() - .5)
    else if (ctrl && key === '0') zoom(0)
    else if (key === 'f5' || (ctrl && key === 'r')) { address ? open() : w.reload(); e.preventDefault() }
    else if (key === 'f11') { win.setFullScreen(!win.isFullScreen()); e.preventDefault() }
    else if (ctrl && k.shift && key === 'i' && process.env.SO_GIAO_DICH_DEV) w.openDevTools()
  })
  // nút lùi, tiến bên hông chuột: chuyển thành phím để trang tự lùi, vì chỉ trang biết còn chỗ nào để về
  win.on('app-command', (e, what) => { const key = { 'browser-backward': 'Left', 'browser-forward': 'Right' }[what]; if (key) { e.preventDefault(); w.sendInputEvent({ type: 'keyDown', keyCode: key, modifiers: ['alt'] }); w.sendInputEvent({ type: 'keyUp', keyCode: key, modifiers: ['alt'] }) } })
  w.on('render-process-gone', (_, d) => { log(`trang bị dừng: ${d.reason}`); if (!leaving && address) setTimeout(open, 500) })
  page('cho.html')
}
let byItself = false, ending = false
/** Cửa sổ mini luôn nổi trên các cửa sổ khác, nhớ chỗ đặt lần trước. */
function float(on = !mini) {
  if (!on) { mini?.close(); return }
  if (mini || !address) return
  const area = screen.getPrimaryDisplay().workArea, w = 302, h = 330, at = seen(conf.mini && { ...conf.mini, width: w, height: h }) ? conf.mini : { x: area.x + area.width - w - 18, y: area.y + area.height - h - 18 }
  mini = new BrowserWindow({ x: at.x, y: at.y, width: w, height: h, frame: false, resizable: false, maximizable: false, minimizable: false, fullscreenable: false, skipTaskbar: true, alwaysOnTop: true, show: false, title: NAME, icon, backgroundColor: nativeTheme.shouldUseDarkColors ? '#000000' : '#ffffff',
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, sandbox: true, nodeIntegration: false, spellcheck: false } })
  const me = mini
  me.setAlwaysOnTop(true, 'floating')
  me.once('ready-to-show', () => me.showInactive())
  me.on('move', () => { if (!me.isDestroyed()) { const b = me.getBounds(); conf.mini = { x: b.x, y: b.y } } })
  me.on('closed', () => { if (mini === me) mini = null; if (!leaving && !byItself && !ending) conf.small = false; remember() })
  me.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  me.webContents.on('will-navigate', (e, url) => { if (!ours(url)) e.preventDefault() })
  me.loadURL(address + 'mini.html').catch(() => {})
}
function show(hash) {
  if (!win) { create(false); open() } else { if (win.isMinimized()) win.restore(); win.show(); win.focus() }
  if (hash) win.webContents.send('go', hash)
}
function shelf() {
  if (tray) return
  tray = new Tray(WIN ? icon : nativeImage.createFromPath(icon).resize({ width: 22 }))
  tray.setToolTip(NAME)
  tray.setContextMenu(Menu.buildFromTemplate([{ label: 'Mở Sổ giao dịch', click: () => show() }, { label: 'Cửa sổ mini', click: () => { float(); conf.small = !!mini } }, { type: 'separator' }, { label: 'Thoát', click: quit }]))
  tray.on('click', () => show())
}
function quit() { leaving = true; app.quit() }

// ---------- cầu nối với trang ----------
const from = e => ours(e.senderFrame?.url || '')
const login = on => { if (WIN && app.isPackaged) app.setLoginItemSettings({ openAtLogin: on, name: 'SoGiaoDich', args: ['--an'] }) }
ipcMain.handle('get', e => from(e) ? { tray: conf.tray, login: conf.login, theme: conf.theme, auto: conf.auto, version: app.getVersion() } : {})
ipcMain.handle('set', (e, x) => {
  if (!from(e) || !x || typeof x !== 'object') return
  if (typeof x.tray === 'boolean') conf.tray = x.tray
  if (typeof x.auto === 'boolean') conf.auto = x.auto
  if (typeof x.login === 'boolean' && x.login !== conf.login) { conf.login = x.login; login(x.login) }
  if (['system', 'light', 'dark'].includes(x.theme)) { conf.theme = x.theme; nativeTheme.themeSource = x.theme }
  if (conf.tray || conf.login) shelf(); else { tray?.destroy(); tray = null }
  remember()
})
ipcMain.on('mini', e => { if (!from(e)) return; byItself = false; float(); conf.small = !!mini; remember() })
ipcMain.on('fit', (e, h) => { if (!from(e) || !mini || e.sender !== mini.webContents || !(h > 60 && h < 900)) return; const b = mini.getBounds(), area = screen.getDisplayMatching(b).workArea, y = Math.max(area.y, Math.min(b.y, area.y + area.height - h)); mini.setBounds({ ...b, y, height: Math.round(h) }) })
ipcMain.on('front', (e, hash) => { if (from(e)) show(typeof hash === 'string' && /^[\w/-]{1,40}$/.test(hash) ? hash : '') })
ipcMain.on('speech', e => { if (from(e) && WIN) shell.openExternal('ms-settings:speech').catch(() => {}) })
ipcMain.on('notify', (e, text, hash) => {
  if (!from(e) || typeof text !== 'string') return
  if (win && win.isFocused()) return   // đang nhìn vào phần mềm thì dòng báo trong trang là đủ
  win?.flashFrame(true)
  if (!Notification.isSupported()) return
  const n = new Notification({ title: NAME, body: text.slice(0, 240), icon: path.join(__dirname, 'icon.png') })
  notes.add(n)
  n.on('click', () => { notes.delete(n); show(typeof hash === 'string' && /^[\w/-]{1,40}$/.test(hash) ? hash : '') })
  n.on('close', () => notes.delete(n))
  n.on('failed', (_, err) => { notes.delete(n); log(`không báo được: ${err}`) })
  n.show()
})
ipcMain.on('again', e => { if ((e.senderFrame?.url || '').startsWith('file:')) { crashes = []; page('cho.html'); server ? open() : start() } })
ipcMain.on('log', e => { if ((e.senderFrame?.url || '').startsWith('file:')) shell.showItemInFolder(logFile) })

/** Windows chỉ hiện thông báo khi lối tắt ở Start Menu mang đúng mã nhận dạng của phần mềm. */
function stamp() {
  if (!WIN || !app.isPackaged) return
  const lnk = path.join(app.getPath('appData'), 'Microsoft', 'Windows', 'Start Menu', 'Programs', `${NAME}.lnk`)
  try {
    if (!fs.existsSync(lnk)) return
    const now = shell.readShortcutLink(lnk)
    if (now.appUserModelId !== AUMID) shell.writeShortcutLink(lnk, 'update', { target: process.execPath, appUserModelId: AUMID, icon: process.execPath, iconIndex: 0 })
  } catch (e) { log(`lối tắt: ${e.message}`) }
}

app.on('second-instance', () => show())
app.on('activate', () => show())
app.on('before-quit', () => { leaving = true; remember() })
app.on('window-all-closed', () => app.quit())
app.on('quit', () => { try { server?.stdin.end() } catch {} ; const p = server; if (p) setTimeout(() => p.kill(), 800).unref() })
app.whenReady().then(() => {
  Menu.setApplicationMenu(null)
  const allow = new Set(['clipboard-sanitized-write', 'fullscreen', 'keyboardLock', 'screen-wake-lock'])
  session.defaultSession.setPermissionRequestHandler((_, what, done) => done(allow.has(what)))
  session.defaultSession.setPermissionCheckHandler((_, what) => allow.has(what))
  stamp()
  if (conf.tray || conf.login) shelf()
  create(process.argv.includes('--an'))
  start()
})
process.on('uncaughtException', e => log(`lỗi vỏ: ${e.stack || e}`))
