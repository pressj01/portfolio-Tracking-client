import assert from 'node:assert/strict'
import test from 'node:test'

import { expenseCoverage } from './expenseCoverage.js'

test('reads average expenses from the summary the route wraps them in', () => {
  const response = { summary: { normalized_monthly_expenses: 4000, plan: { name: 'Default' } } }
  assert.deepEqual(expenseCoverage(response, 6000), { expenses: 4000, pct: 150 })
})

test('a top-level field is not the route shape and shows nothing', () => {
  assert.equal(expenseCoverage({ normalized_monthly_expenses: 4000 }, 6000), null)
})

test('no expenses, no income, or a failed read shows nothing', () => {
  assert.equal(expenseCoverage({ summary: { normalized_monthly_expenses: 0 } }, 6000), null)
  assert.equal(expenseCoverage({ summary: { normalized_monthly_expenses: 4000 } }, 0), null)
  assert.equal(expenseCoverage(null, 6000), null)
  assert.equal(expenseCoverage({ error: 'boom' }, 6000), null)
})
