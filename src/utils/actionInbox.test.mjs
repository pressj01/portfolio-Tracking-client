import test from 'node:test'
import assert from 'node:assert/strict'
import { matchesSearch } from './actionInbox.js'

const thesis = {
  id: 'thesis-13', kind: 'thesis', ticker: 'CSHI', cta: 'Review thesis',
  title: 'CSHI investment thesis · Watch',
  detail: '1Y payout coverage ≥ 100% (actual 89.03%, Watch)',
}
const income = {
  id: 'income-1', kind: 'income', tickers: ['SPYI', 'QQQI', 'IWMI'],
  title: 'Three holdings pay 40% of income', detail: 'Concentrated income sources',
}

test('an empty search matches everything', () => {
  assert.equal(matchesSearch(thesis, ''), true)
  assert.equal(matchesSearch(thesis, '   '), true)
})

test('every word must match somewhere, ignoring case', () => {
  assert.equal(matchesSearch(thesis, 'cshi'), true)
  assert.equal(matchesSearch(thesis, 'CSHI coverage'), true)
  assert.equal(matchesSearch(thesis, 'cshi erosion'), false)
})

test('tickers, kind label and button text are searched', () => {
  assert.equal(matchesSearch(income, 'qqqi'), true)
  assert.equal(matchesSearch(thesis, 'investment thesis', 'Investment thesis'), true)
  assert.equal(matchesSearch(income, 'income', 'Income'), true)
  assert.equal(matchesSearch(thesis, 'review thesis'), true)
  assert.equal(matchesSearch(income, 'cshi'), false)
})
