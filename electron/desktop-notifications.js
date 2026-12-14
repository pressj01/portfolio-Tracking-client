// Windows desktop notifications for new Action Center alerts.
//
// The app's page decides what is new (src/utils/desktopNotifications.js) and
// asks for a notification through electron/preload.js. Notifications are
// informational: a plain toast with no buttons that fades on its own and
// stays in the Windows notification list. Nothing waits on the user, takes
// focus or opens a dialog. Clicking one brings the app forward on the screen
// it names.

const { ipcMain, Notification } = require('electron')

const CHANNEL = 'desktop-notification:show'
// Windows drops a notification whose object has been garbage collected, and a
// click on it from the notification list then goes nowhere. Hold the recent
// ones; older ones have long since left the list.
const KEEP_RECENT = 20
// Only app screens, e.g. /action-center or /distributions?tab=changes.
const SAFE_ROUTE = /^\/[A-Za-z0-9\-_/]*(\?[A-Za-z0-9\-_=&]*)?$/

function clip(value, max) {
  const text = String(value ?? '').replace(/\s+/g, ' ').trim()
  return text.length > max ? `${text.slice(0, max - 1)}…` : text
}

function safeRoute(route) {
  const value = String(route ?? '')
  return value.length <= 200 && SAFE_ROUTE.test(value) ? value : '/action-center'
}

/**
 * @param {object} options
 * @param {() => import('electron').BrowserWindow | null} options.getWindow
 * @param {string} [options.icon] Path to the app icon.
 * @param {(message: string, opts?: {error?: boolean}) => void} [options.log]
 */
function registerDesktopNotifications({ getWindow, icon, log = () => {} }) {
  const recent = []

  ipcMain.on(CHANNEL, (event, payload) => {
    const win = getWindow()
    // Only the app's own window, and only its top frame, may ask.
    if (!win || win.isDestroyed() || event.sender !== win.webContents) return
    if (event.senderFrame && event.senderFrame !== win.webContents.mainFrame) return
    if (!Notification.isSupported()) return

    const title = clip(payload?.title, 120)
    if (!title) return
    const route = safeRoute(payload?.route)

    const notification = new Notification({
      title,
      body: clip(payload?.body, 300),
      icon,
      // Fade out on the usual schedule rather than staying on screen.
      timeoutType: 'default',
    })

    notification.on('click', () => {
      const target = getWindow()
      if (!target || target.isDestroyed()) return
      if (target.isMinimized()) target.restore()
      target.show()
      target.focus()
      target.webContents
        .executeJavaScript(`window.location.hash = ${JSON.stringify(`#${route}`)}`)
        .catch(() => {})
    })
    notification.on('failed', (_event, error) => {
      log(`Desktop notification failed: ${error}`, { error: true })
    })

    recent.push(notification)
    if (recent.length > KEEP_RECENT) recent.shift()
    notification.show()
  })
}

module.exports = { registerDesktopNotifications, safeRoute }
