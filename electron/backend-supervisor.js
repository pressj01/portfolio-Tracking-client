// Keeps the packaged backend running after the window opens.
//
// Before this, a backend that stopped mid-session (antivirus quarantining or
// ending backend.exe, a crash, Windows closing it) was only written to the
// startup log. The window stayed open and every request, import previews and
// template downloads included, failed with "Failed to fetch" and nothing on
// screen to say why. Now the backend is started again. If it keeps stopping,
// the user is told and can try again or quit.

const DEFAULT_MAX_RESTARTS = 3
const DEFAULT_WINDOW_MS = 10 * 60 * 1000
const DEFAULT_RESTART_DELAY_MS = 1000

/**
 * @param {object} options
 * @param {() => Promise<void>} options.restart Start the backend and resolve once it answers.
 * @param {(reason: string) => Promise<boolean>} options.onGiveUp Tell the user; resolve true to try again.
 * @param {(message: string, options?: {error?: boolean}) => void} options.log
 */
function createBackendSupervisor({
  restart,
  onGiveUp,
  log,
  maxRestarts = DEFAULT_MAX_RESTARTS,
  windowMs = DEFAULT_WINDOW_MS,
  restartDelayMs = DEFAULT_RESTART_DELAY_MS,
  now = Date.now,
  wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
}) {
  let stopping = false
  let recovering = false
  const restartTimes = []

  function recentRestarts() {
    const t = now()
    while (restartTimes.length && t - restartTimes[0] > windowMs) restartTimes.shift()
    return restartTimes.length
  }

  async function recover(reason) {
    if (stopping || recovering) return
    recovering = true
    try {
      while (!stopping) {
        if (recentRestarts() >= maxRestarts) {
          const tryAgain = await onGiveUp(reason)
          if (!tryAgain || stopping) return
          restartTimes.length = 0
        }
        restartTimes.push(now())
        log(`Restarting backend (attempt ${restartTimes.length} of ${maxRestarts})`)
        await wait(restartDelayMs)
        if (stopping) return
        try {
          await restart()
          log('Backend is ready')
          return
        } catch (err) {
          reason = err && err.message ? err.message : String(err)
          log(`Backend restart failed: ${reason}`, { error: true })
        }
      }
    } finally {
      recovering = false
    }
  }

  return {
    // The backend process exited after startup. Exits the app asked for, and
    // exits while a restart is already under way, are not acted on.
    backendExited(code, signal) {
      if (stopping || recovering) return Promise.resolve()
      const how = signal ? `signal ${signal}` : `code ${code}`
      return recover(`The backend stopped unexpectedly (${how}).`).catch((err) => {
        log(`Backend restart failed: ${err && err.message ? err.message : err}`, { error: true })
      })
    },
    // The app is closing or installing an update: leave the backend stopped.
    stop() {
      stopping = true
    },
    get stopping() {
      return stopping
    },
    get recovering() {
      return recovering
    },
  }
}

module.exports = { createBackendSupervisor }
