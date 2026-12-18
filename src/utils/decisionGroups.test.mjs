import test from 'node:test'
import assert from 'node:assert/strict'
import { decisionGroups, groupTradeResult } from './decisionGroups.js'

test('ANT group distinguishes realized profit from purchase minus sale less costs', () => {
  const result = groupTradeResult([
    ...[90, 90, 90, 86.332].map(price => ({ action: 'BUY', shares: 5, price })),
    { action: 'SELL', shares: 20, price: 143.97, fees: 0.06 },
  ])
  assert.equal(result.net, 1097.68)
  assert.equal(result.verdict, 'Successful')
  assert.equal(result.purchaseMinusSale, -1097.80)
  assert.equal(result.partial, false)
})

test('partial trades allocate buy fees to sold shares and exclude unsold lots', () => {
  const buy = { action: 'BUY', shares: 4, price: 10, fees: 2 }
  const sell = { action: 'SELL', shares: 2, price: 8, fees: 1 }
  const result = groupTradeResult([buy, { ...buy, price: 20 }, sell])
  assert.equal(result.net, -6)
  assert.equal(result.partial, true)
  assert.equal(result.verdict, 'Still open')
  assert.ok(groupTradeResult([buy]).reason)
  assert.ok(groupTradeResult([sell]).reason)
  assert.ok(groupTradeResult([buy, { ...sell, price: null }]).reason)
})

test('closed trade verdicts use net proceeds after fees and require complete trades', () => {
  const buy = { action: 'BUY', shares: 10, price: 10, fees: 1 }
  const sell = { action: 'SELL', shares: 10, price: 10.2, fees: 1 }
  assert.equal(groupTradeResult([buy, sell]).verdict, 'Break-even')
  assert.equal(groupTradeResult([buy, { ...sell, fees: 1.01 }]).verdict, 'Unsuccessful')
  assert.equal(groupTradeResult([buy]).verdict, 'Still open')
  assert.equal(groupTradeResult([sell]).verdict, 'Incomplete')
  assert.equal(groupTradeResult([]).verdict, 'No trades selected')
})

const trade = (ticker, action, id = 2, day = '2025-04-01') =>
  ({ ticker, action, profile_id: id, account: 'Account ' + id, day })

test('exact ticker matches come first and accounts stay separate', () => {
  const groups = decisionGroups([trade('PLANT', 'BUY'), trade('ANTX', 'SELL'), trade('ANT', 'BUY', 3),
    trade('ant', 'SELL'), trade('ANT', 'BUY'), { ...trade('ANT', 'BUY'), position: true }], ' ant ')
  assert.deepEqual(groups.map(g => g.key), ['2:ANT', '3:ANT', '2:ANTX', '2:PLANT'])
  assert.equal(groups[0].buys, 1)
  assert.equal(groups[0].sells, 1)
})

test('a date match retains the whole ticker history even beyond 25 transactions', () => {
  const rows = Array.from({ length: 30 }, () => trade('ANT', 'BUY'))
  rows.push(trade('ANT', 'SELL', 2, '2025-01-10'))
  const [group] = decisionGroups(rows, '2025-01')
  assert.equal(group.rows.length, 31)
  assert.equal(group.buys, 30)
  assert.equal(group.sells, 1)
})

test('shorts and covers are visible and separate from ordinary trades', () => {
  const [g] = decisionGroups([trade('ANT', 'COVER'), trade('ANT', 'SHORT')])
  assert.deepEqual([g.buys, g.sells, g.shorts, g.covers], [0, 0, 1, 1])
})
