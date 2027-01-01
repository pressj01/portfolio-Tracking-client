import test from 'node:test'
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { createBackendSupervisor } = require('./backend-supervisor.js')

function harness({ restartResults = [], giveUpAnswers = [], maxRestarts = 3 } = {}) {
  let clock = 0
  const calls = { restart: 0, giveUp: [], logs: [] }
  const supervisor = createBackendSupervisor({
    restart: async () => {
      calls.restart += 1
      const result = restartResults.shift()
      if (result instanceof Error) throw result
    },
    onGiveUp: async (reason) => {
      calls.giveUp.push(reason)
      return giveUpAnswers.shift() ?? false
    },
    log: (message) => calls.logs.push(message),
    maxRestarts,
    windowMs: 1000,
    now: () => clock,
    wait: async () => {},
  })
  return { supervisor, calls, advance: (ms) => { clock += ms } }
}

test('a backend that stops after startup is started again', async () => {
  const { supervisor, calls } = harness()
  await supervisor.backendExited(1, null)
  assert.equal(calls.restart, 1)
  assert.deepEqual(calls.giveUp, [])
  assert.equal(calls.logs.at(-1), 'Backend is ready')
  assert.equal(supervisor.recovering, false)
})

test('a failed restart is tried again, then the user is asked', async () => {
  const fail = () => new Error('Backend exited during startup with code 1')
  const { supervisor, calls } = harness({ restartResults: [fail(), fail(), fail()] })
  await supervisor.backendExited(null, 'SIGKILL')
  assert.equal(calls.restart, 3)
  assert.deepEqual(calls.giveUp, ['Backend exited during startup with code 1'])
  assert.ok(calls.logs.includes('Restarting backend (attempt 3 of 3)'))
})

test('the reason names the exit when no restart was attempted', async () => {
  const { supervisor, calls } = harness({ maxRestarts: 0 })
  await supervisor.backendExited(null, 'SIGKILL')
  assert.deepEqual(calls.giveUp, ['The backend stopped unexpectedly (signal SIGKILL).'])
  assert.equal(calls.restart, 0)
})

test('choosing Try again starts a fresh round of restarts', async () => {
  const fail = () => new Error('Backend failed to start')
  const { supervisor, calls } = harness({
    maxRestarts: 1,
    restartResults: [fail(), undefined],
    giveUpAnswers: [true],
  })
  await supervisor.backendExited(1, null)
  assert.equal(calls.restart, 2)
  assert.equal(calls.giveUp.length, 1)
  assert.equal(calls.logs.at(-1), 'Backend is ready')
})

test('restarts older than the window no longer count', async () => {
  const { supervisor, calls, advance } = harness({ maxRestarts: 1 })
  await supervisor.backendExited(1, null)
  advance(500)
  await supervisor.backendExited(1, null)
  assert.equal(calls.giveUp.length, 1, 'two stops within the window reach the limit')
  advance(2000)
  await supervisor.backendExited(1, null)
  assert.equal(calls.giveUp.length, 1, 'a stop after the window is restarted without asking')
  assert.equal(calls.restart, 2)
})

test('an exit the app asked for is not restarted', async () => {
  const { supervisor, calls } = harness()
  supervisor.stop()
  await supervisor.backendExited(0, null)
  assert.equal(calls.restart, 0)
  assert.deepEqual(calls.giveUp, [])
})

test('an exit during a restart does not start a second one', async () => {
  let release
  const calls = { restart: 0 }
  const supervisor = createBackendSupervisor({
    restart: () => { calls.restart += 1; return new Promise((resolve) => { release = resolve }) },
    onGiveUp: async () => false,
    log: () => {},
    wait: async () => {},
  })
  const first = supervisor.backendExited(1, null)
  await new Promise((resolve) => setImmediate(resolve))
  await supervisor.backendExited(1, null)
  release()
  await first
  assert.equal(calls.restart, 1)
})
