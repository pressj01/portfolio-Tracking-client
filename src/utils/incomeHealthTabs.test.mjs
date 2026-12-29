import test from 'node:test'
import assert from 'node:assert/strict'

import { INCOME_HEALTH_TABS, incomeHealthPath, incomeHealthRedirect } from './incomeHealthTabs.js'

test('Income health has one tab per income question', () => {
  assert.deepEqual(INCOME_HEALTH_TABS.map(tab => tab.id), [
    'quality', 'sustainability', 'at-risk', 'concentration', 'health', 'reliability', 'forecast-accuracy',
  ])
  assert.ok(INCOME_HEALTH_TABS.every(tab => tab.label && tab.title.endsWith('?')))
})

test('old Distributions links to a health question open Income health', () => {
  assert.equal(incomeHealthRedirect('health'), '/income-health?tab=health')
  assert.equal(incomeHealthRedirect('forecast-accuracy', null), '/income-health?tab=forecast-accuracy')
  assert.equal(incomeHealthRedirect('quality', 'QQQI'), '/income-health?tab=sustainability&ticker=QQQI')
  assert.equal(incomeHealthRedirect('monthly'), null)
  assert.equal(incomeHealthRedirect(null), null)
  assert.equal(incomeHealthPath('at-risk'), '/income-health?tab=at-risk')
})
