import test from 'node:test'
import assert from 'node:assert/strict'

import {
  DEFAULT_PERFORMANCE_TAB,
  PERFORMANCE_TABS,
  parsePerformanceTab,
  performanceRedirect,
  resolvePerformanceTab,
} from './performanceWorkspace.js'

test('parsePerformanceTab accepts canonical ids and aliases', () => {
  for (const tab of PERFORMANCE_TABS) assert.equal(parsePerformanceTab(tab.id), tab.id)
  assert.equal(parsePerformanceTab('growth-2'), 'dollars')
  assert.equal(parsePerformanceTab('market'), 'vs-market')
  assert.equal(parsePerformanceTab('gains-losses'), 'lots')
  assert.equal(parsePerformanceTab('TR'), 'total-return')
  assert.equal(parsePerformanceTab('performance-attribution'), 'attribution')
  assert.equal(parsePerformanceTab('nope'), null)
  assert.equal(parsePerformanceTab(''), null)
})

test('resolvePerformanceTab prefers the URL, then storage, then dollars', () => {
  assert.equal(resolvePerformanceTab({ searchTab: 'lots', storedTab: 'vs-market' }), 'lots')
  assert.equal(resolvePerformanceTab({ storedTab: 'vs-market' }), 'vs-market')
  assert.equal(resolvePerformanceTab({}), DEFAULT_PERFORMANCE_TAB)
  assert.equal(resolvePerformanceTab({ searchTab: 'unknown' }), DEFAULT_PERFORMANCE_TAB)
})

test('old performance addresses open the matching Performance tab', () => {
  assert.equal(performanceRedirect('/growth', ''), '/performance')
  assert.equal(performanceRedirect('/growth', '?tab=gains'), '/performance?tab=lots')
  assert.equal(performanceRedirect('/growth-2', ''), '/performance?tab=dollars')
  assert.equal(performanceRedirect('/total-return', ''), '/performance?tab=total-return')
  assert.equal(performanceRedirect('/gains-losses', '?ticker=NVDA'), '/performance?ticker=NVDA&tab=lots')
  assert.equal(performanceRedirect('/time-machine', ''), '/performance?tab=time-machine')
  assert.equal(performanceRedirect('/holdings', ''), null)
})
