import test from 'node:test'
import assert from 'node:assert/strict'
import { EventEmitter } from 'node:events'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { createRequire } from 'node:module'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import vm from 'node:vm'

const require = createRequire(import.meta.url)
const crypto = require('crypto')

// Run the packaged main process with Electron, the backend and its health
// check faked, so the test can stop the backend the way antivirus or a crash would.
function launch() {
  const userData = mkdtempSync(path.join(os.tmpdir(), 'backend-restart-'))
  const token = 'test-instance-token'
  const fingerprint = crypto.createHash('sha256').update(token, 'utf8').digest('hex')
  const spawned = []
  const appEvents = {}
  const dialogs = []

  const electron = {
    app: {
      setAppUserModelId() {},
      on(name, handler) { appEvents[name] = handler },
      whenReady: () => Promise.resolve(),
      getPath: () => userData,
      getVersion: () => 'test',
      isPackaged: false,
      quit() {},
    },
    BrowserWindow: class {
      constructor() { this.webContents = {} }
      loadFile() {}
      on() {}
      setIcon() {}
      isDestroyed() { return false }
    },
    nativeImage: { createFromPath: () => ({ isEmpty: () => true }) },
    dialog: {
      showErrorBox(title, body) { dialogs.push({ title, body }) },
      async showMessageBox(...args) { dialogs.push(args.at(-1)); return { response: 1 } },
    },
    shell: { openExternal() {} },
    session: { defaultSession: { webRequest: { onBeforeSendHeaders() {} } } },
    ipcMain: { handle() {} },
  }
  const childProcess = {
    execSync() {},
    spawn() {
      const proc = new EventEmitter()
      proc.stdout = new EventEmitter()
      proc.stderr = new EventEmitter()
      proc.exitCode = null
      proc.killed = false
      proc.pid = 1000 + spawned.length
      proc.kill = () => { proc.killed = true }
      proc.stop = (code = 1, signal = null) => { proc.exitCode = code; proc.emit('exit', code, signal) }
      spawned.push(proc)
      return proc
    },
  }
  const http = {
    get(_options, callback) {
      const req = new EventEmitter()
      req.destroy = () => {}
      setImmediate(() => {
        const res = new EventEmitter()
        res.statusCode = 200
        res.setEncoding = () => {}
        callback(res)
        res.emit('data', JSON.stringify({ ok: true, instance_token_sha256: fingerprint }))
        res.emit('end')
      })
      return req
    },
  }
  const modules = {
    electron,
    child_process: childProcess,
    http,
    './auto-update': { startAutoUpdate() {} },
    './desktop-notifications': { registerDesktopNotifications() {} },
    './backend-supervisor': require('./backend-supervisor.js'),
  }
  const context = vm.createContext({
    require: (name) => modules[name] ?? require(name),
    process: { ...process, env: { ...process.env, PORTFOLIO_BACKEND_TOKEN: token, PORTFOLIO_DB_DIR: userData } },
    console: { log() {}, warn() {}, error() {} },
    setTimeout,
    __dirname: path.dirname(fileURLToPath(import.meta.url)),
  })
  vm.runInContext(readFileSync(new URL('./main-prod.js', import.meta.url), 'utf8'), context)
  const log = () => readFileSync(path.join(userData, 'startup.log'), 'utf8')
  const cleanup = () => rmSync(userData, { recursive: true, force: true })
  return { context, spawned, appEvents, dialogs, log, cleanup }
}

async function until(condition, what) {
  const deadline = Date.now() + 5000
  while (!condition()) {
    if (Date.now() > deadline) throw new Error(`timed out waiting for ${what}`)
    await new Promise((resolve) => setTimeout(resolve, 20))
  }
}

test('the packaged app starts the backend again when it stops after the window opens', async (t) => {
  const app = launch()
  t.after(app.cleanup)
  await until(() => vm.runInContext('Boolean(backendSupervisor)', app.context), 'startup')
  assert.equal(app.spawned.length, 1)

  app.spawned[0].stop(1)
  await until(() => app.spawned.length === 2, 'the restart')
  await until(() => (app.log().match(/Backend is ready/g) || []).length === 2, 'the restarted backend')
  assert.match(app.log(), /Restarting backend \(attempt 1 of 3\)/)
  assert.deepEqual(app.dialogs, [])
})

test('the backend is not started again when the app is closing', async (t) => {
  const app = launch()
  t.after(app.cleanup)
  await until(() => vm.runInContext('Boolean(backendSupervisor)', app.context), 'startup')

  app.appEvents['before-quit']()
  app.spawned[0].stop(0)
  await new Promise((resolve) => setTimeout(resolve, 1200))
  assert.equal(app.spawned.length, 1)
  assert.doesNotMatch(app.log(), /Restarting backend/)
})
