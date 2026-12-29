// Opens every page listed in src/pageCatalog.jsx on a fresh install (empty
// database) and fails when one crashes: the app's error screen appears, the page
// throws an uncaught error, or one of its API calls fails with a server error.
//
// Pages are read from the catalog source, so a new page is covered without
// touching this file. Market pages may still be loading when the check runs;
// this test is about crashes, not about data.
import fs from 'node:fs'
import { test, expect } from '@playwright/test'

const CATALOG = fs.readFileSync(new URL('../src/pageCatalog.jsx', import.meta.url), 'utf8')
const PAGES = [...CATALOG.matchAll(/\{\s*path:\s*'([^']+)',\s*label:\s*'((?:[^'\\]|\\.)*)'/g)]
  .map(([, path, label]) => ({ path, label: label.replace(/\\'/g, "'") }))
  .concat([{ path: '/split-screen', label: 'Split View' }])

// Pages known to fail today, with the reason. Remove an entry when its page is fixed.
const KNOWN_FAILURES = {}

// API calls that answer 503 on purpose when an outside market feed has nothing
// for this moment, which a fresh install always meets outside market hours.
// That is the page's "not available yet" state, not a crash. Only 503 from
// these paths is allowed; a 500, or a 503 anywhere else, still fails.
const UNAVAILABLE_FEEDS = {
  // No saved history and no current option chains from Yahoo yet: "No current
  // option chains. Check Yahoo availability and retry." (routes/positioning.py)
  '/api/macro/positioning': 'Options Positioning before Yahoo has the session\'s chains',
}

const ADVICE_ACK = ['portfolio-tracker-not-financial-advice-v1', 'accepted']
const CRASH_TEXT = 'Portfolio Tracker could not display this screen'
const SETTLE_MS = Number(process.env.SMOKE_SETTLE_MS || 4000)

test('the catalog lists the pages', () => {
  expect(PAGES.length).toBeGreaterThan(60)
  expect(new Set(PAGES.map(p => p.path)).size).toBe(PAGES.length)
})

for (const { path, label } of PAGES) {
  test(`${label} (${path}) opens without crashing`, async ({ page }) => {
    test.fail(path in KNOWN_FAILURES, KNOWN_FAILURES[path])
    const problems = []
    page.on('pageerror', error => problems.push(`Uncaught error: ${error.message}`))
    page.on('console', message => {
      if (message.type() === 'error' && message.text().includes('Application render error')) {
        problems.push(`Render error: ${message.text().slice(0, 300)}`)
      }
    })
    page.on('response', response => {
      const url = new URL(response.url())
      if (response.status() === 503 && url.pathname in UNAVAILABLE_FEEDS) return
      if (url.pathname.startsWith('/api/') && response.status() >= 500) {
        problems.push(`HTTP ${response.status()} from ${url.pathname}`)
      }
    })
    await page.addInitScript(([key, value]) => window.localStorage.setItem(key, value), ADVICE_ACK)

    await page.goto(`/#${path}`)
    // A crash replaces the whole app, menu included, so wait for either.
    await page.locator('nav').first().or(page.getByText(CRASH_TEXT)).first().waitFor()
    // Give the page's first requests time to answer; slow market feeds may not.
    await page.waitForLoadState('networkidle', { timeout: SETTLE_MS }).catch(() => {})

    await expect(page.getByText(CRASH_TEXT)).toHaveCount(0)
    expect(problems, problems.join('\n')).toEqual([])
  })
}
