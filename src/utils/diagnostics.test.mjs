import test from 'node:test'
import assert from 'node:assert/strict'
import { diagnostics, diagnosticsCsv } from './diagnostics.js'
import { wrapFetchForPending } from './pendingRequests.js'

test('diagnostics only export known categories and counts from potentially sensitive fields', () => {
  const hidden = 'private-content'
  const at = '2026-11-03T14:02:01.000Z'
  const row = {
    name: hidden, notes: hidden, came_from: hidden, updated: hidden, updated_time: hidden,
    text: hidden, status: 'amber', current_value: 98123.45, api_key: hidden,
    issues: { 'No new price': [hidden], [hidden]: [hidden], 'Behind the 2026-11-02 session': [hidden] },
  }
  const report = diagnostics('1.2.3', {
    headline: row, checked_at: hidden,
    portfolio: [{ ...row, name: 'Tiingo', updated: '2026-11-03' }],
    connections: [{ ...row, name: 'Tiingo · ' + hidden }],
    markets: [row], sources: [row], records: [{ ...row, status: hidden }],
    backup: { ...row, folder: hidden, latest_name: hidden },
    yahoo_activity: { rows: [{ feature: hidden, attempts: 4, blocked: 2, throttled: 1 }] },
  }, [{ event: 'backend ready', at, message: hidden }, { event: hidden, at }, { event: 'backend ready', at: hidden }])
  const json = JSON.stringify(report)
  assert.doesNotMatch(json, /private-content|98123|api_key/)
  const csv = diagnosticsCsv(report)
  assert.doesNotMatch(csv, /private-content|98123|api_key/)
  assert.match(csv, /Portfolio,Check 1 · prices and dividends,amber,2026-11-03,,No new price,1/)
  assert.match(csv, /Portfolio,Check 1 · prices and dividends,amber,2026-11-03,,Behind latest session,1/)
  assert.match(csv, /Yahoo requests,blocked,2,/)
  assert.deepEqual(report.desktop_log, [{ event: 'backend ready', at }])
  const health = report.data_health
  assert.equal(health.portfolio[0].check, 'prices and dividends')
  assert.equal(health.portfolio[0].updated, '2026-11-03')
  assert.deepEqual(health.portfolio[0].issues, [
    { reason: 'No new price', affected: 1 }, { reason: 'Unclassified portfolio issue', affected: 1 },
    { reason: 'Behind latest session', affected: 1 },
  ])
  assert.equal(health.providers[0].check, 'Tiingo')
  assert.equal(health.history[0].status, 'unknown')
  assert.deepEqual(health.yahoo_requests, { attempts: 4, blocked: 2, throttled: 1 })
})

test('request history is bounded and excludes paths, query strings, bodies and errors', async () => {
  const fetch = wrapFetchForPending(async () => ({ status: 429 }))
  for (let i = 0; i < 101; i++) await fetch('/api/holdings/private-content?profile_id=987654', { body: 'private-content' })
  const fail = wrapFetchForPending(async () => { throw new Error('private-content') })
  await assert.rejects(fail('/api/private-content'))
  const report = diagnostics('1.2.3', null)
  assert.equal(report.data_health.status, 'unavailable')
  assert.equal(report.request_log.length, 100)
  assert.equal(report.request_log[0].outcome, 429)
  assert.equal(report.request_log[0].area, 'holdings')
  assert.equal(report.request_log.at(-1).outcome, 'network error')
  assert.doesNotMatch(JSON.stringify(report), /private-content|987654/)
})

test('CSV keeps healthy checks, dates and zero counts in a fixed set of columns', () => {
  const report = diagnostics('1.2.3', {
    portfolio: [{ status: 'green', updated: '2026-11-04', updated_time: '14:05', data_through: '2026-11-03' }],
    connections: [], sources: [], records: [],
    backup: { status: 'green', latest: '2026-11-02 10:00' },
    yahoo_activity: { rows: [] },
  }, [])
  const lines = diagnosticsCsv(report).split('\r\n')
  assert.equal(lines[0], '\uFEFFSection,Check or event,Status or value,Timestamp (UTC),Data through,Issue,Affected count,Details,Duration (ms)')
  const checked = new Date(2026, 10, 4, 14, 5).toISOString()
  assert.ok(lines.includes(`Portfolio,Check 1 · prices and dividends,green,${checked},2026-11-03,,,,`))
  const backup = new Date(2026, 10, 2, 10).toISOString()
  assert.ok(lines.includes(`Backup,Latest backup,green,${backup},,,,,`))
  assert.ok(lines.includes('Yahoo requests,attempts,0,,,,,,'))
  assert.ok(lines.includes('Desktop log,Events,No events,,,,,,'))
  assert.ok(lines.every(line => line.split(',').length === 9))
})

test('CSV quotes punctuation and treats formula-like text as literal text', () => {
  const csv = diagnosticsCsv(diagnostics('=sample,"quoted"', null))
  assert.ok(csv.includes(`Report,App version,"'=sample,""quoted""",,,,`))
  assert.ok(csv.includes('Desktop log,Events,Unavailable,'))
})

test('warning details identify the problem without forwarding any free text', () => {
  const report = diagnostics('1.2.3', {
    checked_at: '2026-12-28 18:17', headline: { status: 'amber', text: 'private-content' },
    connections: [
      { name: 'Tiingo · prices and fundamentals', status: 'amber', text: 'paused 10 min after private-content' },
      { name: 'private-content · backup options data', status: 'grey' },
    ],
    sources: [
      { name: 'Fundamentals · 100 stocks', status: 'amber', notes: 'data is 8 days old · private-content' },
      { name: 'Household spending, income and saving', status: 'grey' },
    ],
    records: [{ name: 'CBOE put/call history', status: 'amber', latest: '2026-12-24' }],
    backup: { status: 'amber', folder: 'private-content' },
  })
  const health = report.data_health
  assert.equal(health.checked_at, new Date(2026, 11, 28, 18, 17).toISOString())
  assert.equal(health.history[0].updated, '2026-12-24')
  assert.match(health.details, /providers \(1\).*sources \(1\).*history \(1\)/)
  assert.match(health.providers[0].details, /paused/)
  assert.equal(health.providers[1].check, 'Backup options provider')
  assert.match(health.sources[0].details, /older than/)
  assert.match(health.history[0].details, /last completed trading session/)
  assert.match(health.backup.details, /No database backups/)
  const csv = diagnosticsCsv(report)
  assert.match(csv, /"Household spending, income and saving"/)
  assert.match(csv, /Tiingo paused/)
  assert.doesNotMatch(csv + JSON.stringify(report), /private-content/)
})

test('distinguish app cancellations, unrequested aborts, deadlines and HTTP failures', async t => {
  let now = 0
  t.mock.method(performance, 'now', () => now)
  const stop = new DOMException('private-content', 'AbortError')
  const timeout = new DOMException('private-content', 'TimeoutError')
  const fail = wrapFetchForPending(async () => { now += 17; throw stop })
  await assert.rejects(fail('/api/ticker-tape/private-content', { signal: AbortSignal.abort() }))
  await assert.rejects(fail('/api/ticker-tape', { signal: new AbortController().signal }))
  await assert.rejects(fail({ url: '/api/menu-order', signal: AbortSignal.abort(timeout) }))
  const http = wrapFetchForPending(async () => { now += 30; return { status: 503 } })
  await http('/api/private-content')
  const report = diagnostics('1.2.3', null)
  const rows = report.request_log.slice(-4)
  assert.deepEqual(rows.map(r => r.outcome), ['cancelled', 'interrupted', 'timeout', 503])
  assert.deepEqual(rows.map(r => r.duration_ms), [17, 17, 17, 30])
  assert.deepEqual(rows.map(r => r.area), ['ticker-tape', 'ticker-tape', 'menu-order', 'Unclassified API request'])
  const csv = diagnosticsCsv(report)
  assert.match(csv, /Cancelled by the app,17/)
  assert.match(csv, /Server error,30/)
  assert.doesNotMatch(csv + JSON.stringify(rows), /private-content/)
})
