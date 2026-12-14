// The one bridge from the app's pages to the Electron shell. Pages stay
// isolated (no Node access); this exposes a single call: show a desktop
// notification. The main process checks the sender and every field.

const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('portfolioDesktop', {
  notificationsSupported: true,
  notify: (notification) => {
    ipcRenderer.send('desktop-notification:show', {
      title: String(notification?.title ?? ''),
      body: String(notification?.body ?? ''),
      route: String(notification?.route ?? ''),
    })
  },
})
