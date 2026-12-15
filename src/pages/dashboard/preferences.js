// Dashboard choices remembered in localStorage between visits.
import { DEFAULT_NAV_CHART_RANGE, isNavChartRange, isNavHistoryInterval } from '../../utils/navHistoryInterval'

const OVERVIEW_RETURN_MODE_KEY = 'dashboard_overview_return_mode_v1'
const NAV_RETURN_MODE_KEY = 'dashboard_nav_return_mode_v1'
const NAV_HISTORY_INTERVAL_KEY = 'dashboard_nav_history_interval_v1'
const NAV_CHART_RANGE_KEY = 'dashboard_nav_chart_range_v1'
const NAV_TOTAL_RETURN_WARNING_HIDDEN_KEY = 'dashboard_nav_total_return_warning_hidden_v1'
const IRR_EXCLUSIONS_KEY_PREFIX = 'dashboard_irr_exclusions_v1_'

export const normalizeIrrExclusions = tickers => [...new Set((tickers || [])
  .map(ticker => String(ticker || '').trim().toUpperCase())
  .filter(Boolean))].sort()

export const readIrrExclusions = selection => {
  if (typeof window === 'undefined' || !selection) return []
  try {
    const parsed = JSON.parse(window.localStorage.getItem(`${IRR_EXCLUSIONS_KEY_PREFIX}${selection}`) || '[]')
    return Array.isArray(parsed) ? normalizeIrrExclusions(parsed) : []
  } catch {
    return []
  }
}

export const persistIrrExclusions = (selection, tickers) => {
  if (typeof window === 'undefined' || !selection) return
  try {
    window.localStorage.setItem(
      `${IRR_EXCLUSIONS_KEY_PREFIX}${selection}`,
      JSON.stringify(normalizeIrrExclusions(tickers)),
    )
  } catch {
    // best-effort
  }
}

export const portfolioValuePath = (selection, tickers = readIrrExclusions(selection)) => {
  const exclusions = normalizeIrrExclusions(tickers)
  if (!exclusions.length) return '/api/portfolio-value'
  const params = new URLSearchParams({ irr_exclude: exclusions.join(',') })
  return `/api/portfolio-value?${params}`
}

export const readOverviewReturnMode = () => {
  if (typeof window === 'undefined') return 'price'
  try {
    return window.localStorage.getItem(OVERVIEW_RETURN_MODE_KEY) === 'total' ? 'total' : 'price'
  } catch {
    return 'price'
  }
}

export const persistOverviewReturnMode = (mode) => {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(OVERVIEW_RETURN_MODE_KEY, mode)
  } catch {}
}

export const readNavReturnMode = () => {
  if (typeof window === 'undefined') return 'price'
  try {
    return window.localStorage.getItem(NAV_RETURN_MODE_KEY) === 'total' ? 'total' : 'price'
  } catch {
    return 'price'
  }
}

export const persistNavReturnMode = (mode) => {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(NAV_RETURN_MODE_KEY, mode)
  } catch {}
}

export const readTotalReturnWarningHidden = () => {
  if (typeof window === 'undefined') return false
  try {
    return window.localStorage.getItem(NAV_TOTAL_RETURN_WARNING_HIDDEN_KEY) === '1'
  } catch {
    return false
  }
}

export const persistTotalReturnWarningHidden = (hidden) => {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(NAV_TOTAL_RETURN_WARNING_HIDDEN_KEY, hidden ? '1' : '0')
  } catch {}
}

export const readNavChartRange = () => {
  if (typeof window === 'undefined') return DEFAULT_NAV_CHART_RANGE
  try {
    const range = window.localStorage.getItem(NAV_CHART_RANGE_KEY)
    return isNavChartRange(range) ? range : DEFAULT_NAV_CHART_RANGE
  } catch {
    return DEFAULT_NAV_CHART_RANGE
  }
}

export const persistNavChartRange = (range) => {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(NAV_CHART_RANGE_KEY, range)
  } catch {}
}

export const readNavHistoryInterval = () => {
  if (typeof window === 'undefined') return 'daily'
  try {
    const interval = window.localStorage.getItem(NAV_HISTORY_INTERVAL_KEY)
    return isNavHistoryInterval(interval) ? interval : 'daily'
  } catch {
    return 'daily'
  }
}

export const persistNavHistoryInterval = (interval) => {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(NAV_HISTORY_INTERVAL_KEY, interval)
  } catch {}
}
