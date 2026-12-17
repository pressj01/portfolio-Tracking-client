import { useEffect, useRef } from 'react'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import {
  NOTIFICATION_LEVEL_KEY,
  NOTIFICATION_STATE_KEY,
  normalizeLevel,
  notificationsFor,
  planNotifications,
  scopeKeyFor,
} from '../utils/desktopNotifications'

// Check soon after launch (or a portfolio switch), then every 15 minutes.
const FIRST_CHECK_MS = 60 * 1000
const CHECK_EVERY_MS = 15 * 60 * 1000

export function desktopNotificationsAvailable() {
  return typeof window !== 'undefined' && Boolean(window.portfolioDesktop?.notificationsSupported)
}

export function readNotificationLevel() {
  try {
    return normalizeLevel(window.localStorage.getItem(NOTIFICATION_LEVEL_KEY))
  } catch {
    return normalizeLevel(null)
  }
}

function readState() {
  try {
    const parsed = JSON.parse(window.localStorage.getItem(NOTIFICATION_STATE_KEY) || '{}')
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {}
  } catch {
    return {}
  }
}

function writeState(state) {
  try {
    window.localStorage.setItem(NOTIFICATION_STATE_KEY, JSON.stringify(state))
  } catch {
    // Storage full or unavailable: the next check simply finds nothing new.
  }
}

/**
 * Announces new Action Center alerts for the selected portfolio as Windows
 * notifications. Renders nothing, and never interrupts: the notifications are
 * plain toasts that fade on their own (electron/desktop-notifications.js).
 */
export default function DesktopNotifier() {
  const { isAggregate, aggregateId, profileId, currentProfileName } = useProfile()
  const profileFetch = useProfileFetch()
  const nameRef = useRef(currentProfileName)
  useEffect(() => { nameRef.current = currentProfileName }, [currentProfileName])

  const scope = scopeKeyFor({ isAggregate, aggregateId, profileId })

  useEffect(() => {
    if (!desktopNotificationsAvailable()) return undefined
    let cancelled = false
    let timer = null
    let controller = null

    const check = async () => {
      const level = readNotificationLevel()
      if (level !== 'off') {
        controller = new AbortController()
        try {
          const response = await profileFetch('/api/action-center', { signal: controller.signal })
          if (response.ok && !cancelled) {
            const data = await response.json()
            if (cancelled || document.documentElement.matches('[data-privacy~="alerts"]')) return
            const state = readState()
            // Someone looking at the Action Center already sees what is new.
            const quiet = document.hasFocus() && window.location.hash.startsWith('#/action-center')
            const { announce, seen } = planNotifications(data.items, state[scope], {
              level, now: Date.now(), quiet,
            })
            writeState({ ...state, [scope]: seen })
            for (const notification of notificationsFor(announce, nameRef.current)) {
              window.portfolioDesktop.notify(notification)
            }
          }
        } catch {
          // Offline, backend busy or the check was cancelled: try next time.
        }
      }
      if (!cancelled) timer = setTimeout(check, CHECK_EVERY_MS)
    }

    timer = setTimeout(check, FIRST_CHECK_MS)
    return () => {
      cancelled = true
      clearTimeout(timer)
      controller?.abort()
    }
  }, [scope, profileFetch])

  return null
}
