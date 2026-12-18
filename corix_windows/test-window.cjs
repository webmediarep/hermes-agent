// Test fixture only. This module is excluded from all personal builds.
const fs = require('node:fs')
const path = require('node:path')
const delay = ms => new Promise(resolve => setTimeout(resolve, ms))
module.exports = async function (win, app) {
  const wc = win.webContents
  const report = (file, data) => fs.writeFileSync(path.join(process.env.TEST_OUTPUT, file), data)
  const take = async name => report(name + '.png', (await wc.capturePage()).toPNG())
  let sent = false
  let text = ''
  for (let i=0; i<100; i++) {
    await delay(800)
    try {
      text = await wc.executeJavaScript('document.body.innerText')
      if (!sent) {
        const ready = await wc.executeJavaScript(`(() => {
          const e = document.querySelector('[data-slot="composer-rich-input"][contenteditable="true"], [contenteditable="true"][role="textbox"]')
          if (!e || !e.getBoundingClientRect().width) return false
          e.focus()
          return document.activeElement===e
        })()`)
        if (!ready) continue
        await delay(1500)
        await take('chat')
        win.focus()
        wc.focus()
        await wc.insertText("Reply with the mock server's unique confirmation.")
        await delay(500)
        wc.sendInputEvent({type:'keyDown', keyCode:'Enter'})
        wc.sendInputEvent({type:'keyUp', keyCode:'Enter'})
        sent = true
      } else if (text.includes('CORIX_WINDOWS_SMOKE_7ECC52')) {
        await delay(1200)
        await take('reply')
        report('result.txt','ok')
        app.quit()
        return
      }
    } catch (e) { report('last-error.txt',String(e)) }
  }
  await take('failure')
  report('result.txt',String(sent) + '\n' + text.slice(0,1200))
  app.quit()
}
