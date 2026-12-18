const {app, BrowserWindow, Menu, dialog, shell} = require('electron')
const {execFile} = require('node:child_process')
const path = require('node:path')
const fs = require('node:fs')

const root = path.resolve(process.resourcesPath, '../..')
const key = process.env.ONYX_API_KEY
delete process.env.ONYX_API_KEY
const origin = 'http://127.0.0.1:19129'
const profile = path.join(process.env.LOCALAPPDATA, 'HermesQwenChat')
app.setPath('userData', path.join(profile, 'window'))
app.setAppUserModelId('Hermes.Qwen.Chat')
app.commandLine.appendSwitch('lang', 'ru')
let win

function openLink(url) {
  try {
    if (['https:', 'http:'].includes(new URL(url).protocol) && !url.startsWith(origin))
      shell.openExternal(url).catch(() => {})
  } catch {}
}

function connect() {
  const options = {
    windowsHide: true, timeout: 175000, encoding: 'utf8',
    env: {...process.env, ONYX_API_KEY: key || ''}, maxBuffer: 1024 * 1024
  }
  execFile(path.join(root, 'python', 'python.exe'),
    ['-I', '-X', 'utf8', path.join(root, 'desktop.py')], options, async (err, stdout, stderr) => {
      if (!win || win.isDestroyed()) return
      try {
        if (err) {
          const last = stderr.trim().split(/\r?\n/).pop() || ''
          throw new Error(/^(Ключ |Сервер |Чат |Не удалось |Доступ |Модель )/.test(last)
            ? last : 'Не удалось запустить Hermes. Проверьте подключение к офисной сети или VPN.')
        }
        const line = stdout.split(/\r?\n/).find(s => s.startsWith('HERMES_CHAT '))
        const url = new URL(JSON.parse(line.slice(12)))
        if (url.origin !== origin) throw new Error()
        await win.loadURL(url.href)
        // UI_TEST_HOOK
      } catch (e) {
        if (win.isDestroyed()) return
        const {response} = await dialog.showMessageBox(win, {
          type: 'error', title: 'Hermes • Qwen', message: 'Не удалось открыть чат',
          detail: err ? e.message : 'Перезапустите подключение к Hermes.',
          buttons: ['Повторить', 'Закрыть'], cancelId: 1
        })
        if (response === 0) connect()
        else app.quit()
      }
    })
}

if (!app.requestSingleInstanceLock()) app.quit()
else {
  app.on('second-instance', () => {
    if (!win) return
    if (win.isMinimized()) win.restore()
    win.show()
    win.focus()
  })
  app.on('window-all-closed', () => app.quit())
  app.whenReady().then(async () => {
    Menu.setApplicationMenu(Menu.buildFromTemplate([{role: 'editMenu'}, {role: 'viewMenu',
      submenu: [{role:'resetZoom'}, {role:'zoomIn'}, {role:'zoomOut'}, {role:'togglefullscreen'}]}]))
    win = new BrowserWindow({
      width: 1280, height: 850, minWidth: 720, minHeight: 540,
      icon: path.join(__dirname, 'icon.ico'), autoHideMenuBar: true,
      title: 'Hermes • Qwen', backgroundColor: '#faf9f7',
      webPreferences: {sandbox: true, contextIsolation: true, nodeIntegration: false,
        spellcheck: true, devTools: false}
    })
    const wc = win.webContents
    wc.setWindowOpenHandler(({url}) => {
      openLink(url)
      return {action:'deny'}
    })
    wc.on('will-navigate', (event, url) => {
      if (!url.startsWith(origin + '/')) {
        event.preventDefault()
        openLink(url)
      }
    })
    wc.session.setPermissionRequestHandler((contents, permission, answer) => {
      answer(contents === wc && contents.getURL().startsWith(origin + '/') &&
        ['clipboard-sanitized-write', 'fullscreen', 'notifications'].includes(permission))
    })
    await win.loadFile(path.join(__dirname, 'loading.html'))
    connect()
  })
}
