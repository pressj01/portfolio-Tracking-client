// Only desktop notifications and the fixed, non-sensitive event list cross this bridge.
const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('portfolioDesktop', {
  diagnosticEvents: () => ipcRenderer.invoke('diagnostics:events'),
  notificationsSupported: true,
  notify: (notification) => {
    ipcRenderer.send('desktop-notification:show', {
      title: String(notification?.title ?? ''),
      body: String(notification?.body ?? ''),
      route: String(notification?.route ?? ''),
    })
  },
})
