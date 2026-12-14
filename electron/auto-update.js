// Automatic updates for the installed Windows app.
//
// Releases are published to GitHub by .github/workflows/build-installer.yml,
// which uploads the installer, its .blockmap and latest.yml. electron-updater
// reads latest.yml from the newest release, downloads the new installer in the
// background (only the changed blocks, when the old installer's blockmap is
// cached), and runs it when the user restarts or next quits the app.
//
// Only the Windows build updates itself. macOS updates need a signed app and a
// zip target, and the macOS build is neither, so it keeps installing by hand.
//
// Set PORTFOLIO_DISABLE_AUTO_UPDATE=1 to turn the checks off (the release
// workflow's smoke test does, so a packaged test run never reaches GitHub).

const { app, dialog } = require('electron')

// Give the backend and first screen time to settle before the first check.
const FIRST_CHECK_DELAY_MS = 15 * 1000
const CHECK_INTERVAL_MS = 6 * 60 * 60 * 1000

/**
 * @param {object} options
 * @param {(message: string, opts?: {error?: boolean}) => void} options.log
 *   Writes to the startup log in the user-data folder.
 * @param {() => import('electron').BrowserWindow | null} options.getWindow
 * @param {() => void} options.beforeInstall
 *   Stops the backend. The installer replaces backend.exe, which Windows will
 *   not overwrite while it is running.
 */
function startAutoUpdate({ log, getWindow, beforeInstall }) {
  if (!app.isPackaged) return
  if (process.env.PORTFOLIO_DISABLE_AUTO_UPDATE === '1') {
    log('Auto-update is turned off by PORTFOLIO_DISABLE_AUTO_UPDATE')
    return
  }
  if (process.platform !== 'win32') {
    log('Auto-update is only available in the Windows installer')
    return
  }

  let autoUpdater
  try {
    ({ autoUpdater } = require('electron-updater'))
  } catch (err) {
    log(`Auto-update is unavailable: ${err.message}`, { error: true })
    return
  }

  autoUpdater.autoDownload = true
  autoUpdater.autoInstallOnAppQuit = true
  autoUpdater.allowPrerelease = false
  autoUpdater.logger = {
    info: (message) => log(`[update] ${message}`),
    warn: (message) => log(`[update] ${message}`),
    error: (message) => log(`[update] ${message}`, { error: true }),
    debug: () => {},
  }

  // A failed check (offline, GitHub rate limit) is not the user's problem:
  // log it and try again at the next interval.
  autoUpdater.on('error', (err) => {
    log(`Update check failed: ${err?.message || err}`, { error: true })
  })

  let prompted = false
  autoUpdater.on('update-downloaded', async (info) => {
    if (prompted) return
    prompted = true

    const options = {
      type: 'info',
      buttons: ['Restart now', 'Later'],
      defaultId: 0,
      cancelId: 1,
      title: 'Update ready',
      message: `Portfolio Tracking Client ${info.version} is ready to install.`,
      detail: 'Restart now to finish updating, or choose Later and it will be '
        + 'installed the next time you close the app. Your portfolios, settings '
        + 'and license are kept.',
    }

    try {
      const win = getWindow()
      const { response } = win && !win.isDestroyed()
        ? await dialog.showMessageBox(win, options)
        : await dialog.showMessageBox(options)
      if (response !== 0) {
        log(`Update ${info.version} will install when the app closes`)
        return
      }
      log(`Installing update ${info.version} now`)
      beforeInstall()
      // Silent: reuse the current install folder without the setup wizard.
      // Force-run: start the updated app when the installer finishes.
      autoUpdater.quitAndInstall(true, true)
    } catch (err) {
      log(`Could not install update ${info.version}: ${err.message}`, { error: true })
    }
  })

  const check = () => {
    autoUpdater.checkForUpdates().catch((err) => {
      log(`Update check failed: ${err?.message || err}`, { error: true })
    })
  }
  setTimeout(check, FIRST_CHECK_DELAY_MS)
  setInterval(check, CHECK_INTERVAL_MS)
}

module.exports = { startAutoUpdate }
