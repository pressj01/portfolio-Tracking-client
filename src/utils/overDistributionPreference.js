// The TR/Und over-distribution margin, in NAV points per year (stored as a
// fraction: 0.03 = 3 pts/yr). Per-computer, like the Dashboard's other display
// choices. Every open table (Dashboard, Manage Holdings) follows a change at once.
import { useEffect, useState } from 'react'
import {
  DEFAULT_THRESHOLD_PER_YEAR, SHORT_RANGE_FLOOR, THRESHOLD_LIMITS, cleanThresholdPerYear,
} from './fundUnderlyingReturn.js'

const KEY = 'tr_und_over_distribution_per_year_v1'
export const OVER_DISTRIBUTION_EVENT = 'over-distribution-threshold'

// A fraction as points: 0.03 -> "3", 0.015 -> "1.5".
export const pts = value => (value * 100).toFixed(1).replace(/\.0$/, '')

// Common ranges, for showing what a rate per year becomes on each.
export const THRESHOLD_RANGES = Object.freeze([
  ['1M', 1 / 12], ['3M', 0.25], ['6M', 0.5], ['1Y', 1], ['3Y', 3], ['5Y', 5],
])

// NAV lost over 5 years by a fund shrinking just under this rate every year.
export const fiveYearLoss = perYear => 1 - (1 - perYear) ** 5

// Whether a rate per year is in the accurate band, and what it costs if not.
export function thresholdAdvice(perYear) {
  if (perYear < THRESHOLD_LIMITS.accurateLow) {
    return {
      tone: 'warn',
      text: `Below ${pts(THRESHOLD_LIMITS.accurateLow)} pt/yr, normal noise starts to count: a market price can sit 1–2% away from NAV, and a range that ends just after an ex-dividend date shows one payment's drop. Expect funds to be flagged that are not over-distributing, mostly on ranges of a year or longer (shorter ranges keep the ${pts(SHORT_RANGE_FLOOR)}-point minimum).`,
    }
  }
  if (perYear > THRESHOLD_LIMITS.accurateHigh) {
    return {
      tone: 'warn',
      text: `Above ${pts(THRESHOLD_LIMITS.accurateHigh)} pts/yr, real erosion goes unflagged: a fund paying out more than it earns can lose this much NAV every year without a badge.`,
    }
  }
  return { tone: 'ok', text: `Within the accurate range (${pts(THRESHOLD_LIMITS.accurateLow)}–${pts(THRESHOLD_LIMITS.accurateHigh)} pts/yr).` }
}

export function readThresholdPerYear() {
  try {
    const stored = window.localStorage.getItem(KEY)
    return stored == null ? DEFAULT_THRESHOLD_PER_YEAR : cleanThresholdPerYear(stored)
  } catch {
    return DEFAULT_THRESHOLD_PER_YEAR
  }
}

export function writeThresholdPerYear(value) {
  const clean = cleanThresholdPerYear(value)
  try {
    if (clean === DEFAULT_THRESHOLD_PER_YEAR) window.localStorage.removeItem(KEY)
    else window.localStorage.setItem(KEY, String(clean))
  } catch {
    // Storage unavailable: the choice lasts until the page reloads.
  }
  window.dispatchEvent(new CustomEvent(OVER_DISTRIBUTION_EVENT, { detail: clean }))
  return clean
}

export function useThresholdPerYear() {
  const [value, setValue] = useState(readThresholdPerYear)
  useEffect(() => {
    const sync = event => setValue(event?.detail ?? readThresholdPerYear())
    const fromStorage = event => { if (event.key === KEY) setValue(readThresholdPerYear()) }
    window.addEventListener(OVER_DISTRIBUTION_EVENT, sync)
    window.addEventListener('storage', fromStorage)
    return () => {
      window.removeEventListener(OVER_DISTRIBUTION_EVENT, sync)
      window.removeEventListener('storage', fromStorage)
    }
  }, [])
  return [value, writeThresholdPerYear]
}
