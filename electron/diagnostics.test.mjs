import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'

test('desktop logs expose only recent event codes to the main app frame', () => {
  // Load the production IPC handler without launching Electron or starting Flask.
  let events
  const electron = {
    app: { setAppUserModelId() {}, on() {}, whenReady: () => new Promise(() => {}) },
    ipcMain: { handle(channel, handler) { if (channel === 'diagnostics:events') events = handler } },
  }
  const sender = { mainFrame: {} }
  const context = vm.createContext({
    require: name => name === 'electron' ? electron : {},
    win: { webContents: sender, isDestroyed: () => false },
  })
  vm.runInContext(readFileSync(new URL('./main-prod.js', import.meta.url), 'utf8'), context)
  vm.runInContext('mainWindow = win', context)
  const caller = { sender, senderFrame: sender.mainFrame }
  assert.equal(events({ ...caller, sender: {} }), null)
  assert.equal(events({ ...caller, senderFrame: {} }), null)

  for (let i = 0; i < 55; i++) context.logStartup('Backend is ready')
  context.logStartup('Starting backend: private-content')
  context.logStartup('Backend: sqlite3.OperationalError: private-content')
  context.logStartup('Backend: private-content')
  const rows = events(caller)
  assert.equal(rows.length, 50)
  assert.equal(rows.at(-2).event, 'backend starting')
  assert.equal(rows.at(-1).event, 'database error')
  assert.doesNotMatch(JSON.stringify(rows), /private-content/)
})
