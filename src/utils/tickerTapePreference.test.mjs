import assert from 'node:assert/strict'
import test from 'node:test'
import {
  DEFAULT_TAPE_ITEMS,
  DEFAULT_TAPE_GROUP,
  MAX_TAPE_ITEMS,
  addTapeItem,
  cleanTicker,
  defaultTapeItems,
  formatTapePrice,
  moveTapeItem,
  normalizeTapeItems,
  removeTapeItem,
  updateTapeItem,
} from './tickerTapePreference.js'

test('the default tape leads with the S&P 500, QQQ and Russell 2000, then commodities', () => {
  assert.deepEqual(DEFAULT_TAPE_ITEMS.slice(0, 3).map(i => i.ticker), ['^GSPC', 'QQQ', '^RUT'])
  assert.ok(DEFAULT_TAPE_ITEMS.slice(3).every(i => i.group === 'Commodities'))
})

test('cleanTicker upper-cases Yahoo spellings and rejects junk', () => {
  assert.equal(cleanTicker(' aapl '), 'AAPL')
  assert.equal(cleanTicker('gc=f'), 'GC=F')
  assert.equal(cleanTicker('^vix'), '^VIX')
  assert.equal(cleanTicker('brk.b'), 'BRK.B')
  assert.equal(cleanTicker('two words'), '')
  assert.equal(cleanTicker('<script>'), '')
})

test('adding fills in the label and group, and refuses duplicates and bad tickers', () => {
  const start = defaultTapeItems()
  const added = addTapeItem(start, { ticker: 'aapl' })
  assert.equal(added.error, null)
  assert.deepEqual(added.items.at(-1), { ticker: 'AAPL', label: 'AAPL', group: DEFAULT_TAPE_GROUP, unit: '', scale: 1 })

  assert.match(addTapeItem(added.items, { ticker: 'AAPL' }).error, /already/)
  assert.match(addTapeItem(start, { ticker: '' }).error, /Enter a ticker/)
  const full = Array.from({ length: MAX_TAPE_ITEMS }, (_, i) => ({ ticker: `T${i}`, label: `T${i}`, group: 'X', unit: '', scale: 1 }))
  assert.match(addTapeItem(full, { ticker: 'ONE' }).error, /up to/)
})

test('re-adding a default commodity keeps its cents-to-dollars scale', () => {
  const { items } = addTapeItem([], { ticker: 'zc=f', label: 'Corn', unit: '$/bu' })
  assert.equal(items[0].scale, 0.01)
})

test('editing a ticker resets its scale and carries a plain label along', () => {
  const items = defaultTapeItems()
  const corn = items.findIndex(i => i.ticker === 'ZC=F')
  const renamed = updateTapeItem(items, corn, { ticker: 'DBA' })
  assert.equal(renamed.error, null)
  assert.equal(renamed.items[corn].ticker, 'DBA')
  assert.equal(renamed.items[corn].scale, 1)
  assert.equal(renamed.items[corn].label, 'Corn')

  const qqq = items.findIndex(i => i.ticker === 'QQQ')
  assert.equal(updateTapeItem(items, qqq, { ticker: 'spy' }).items[qqq].label, 'SPY')
  assert.match(updateTapeItem(items, qqq, { ticker: '^GSPC' }).error, /already/)
  assert.equal(updateTapeItem(items, qqq, { label: '  ' }).items[qqq].label, 'QQQ')
})

test('remove and move keep the rest of the list in order', () => {
  const items = defaultTapeItems().slice(0, 3)
  assert.deepEqual(removeTapeItem(items, 1).map(i => i.ticker), ['^GSPC', '^RUT'])
  assert.deepEqual(moveTapeItem(items, 2, -1).map(i => i.ticker), ['^GSPC', '^RUT', 'QQQ'])
  assert.equal(moveTapeItem(items, 0, -1), items)
})

test('stored lists are cleaned: bad entries dropped, duplicates removed', () => {
  const cleaned = normalizeTapeItems([{ ticker: 'qqq' }, { ticker: 'QQQ' }, { ticker: '' }, null, { ticker: 'x', scale: -2 }])
  assert.deepEqual(cleaned.map(i => i.ticker), ['QQQ', 'X'])
  assert.equal(cleaned[1].scale, 1)
  assert.deepEqual(normalizeTapeItems('not a list'), [])
})

test('prices read in their unit', () => {
  const byTicker = Object.fromEntries(DEFAULT_TAPE_ITEMS.map(i => [i.ticker, i]))
  assert.equal(formatTapePrice(byTicker['GC=F'], 3692.2), '$3,692/oz')
  assert.equal(formatTapePrice(byTicker['ZC=F'], 444.75), '$4.45/bu')
  assert.equal(formatTapePrice(byTicker['SB=F'], 17.76), '17.76¢/lb')
  assert.equal(formatTapePrice(byTicker['^GSPC'], 6984.58), '6,984.58')
  assert.equal(formatTapePrice(byTicker['^GSPC'], null), '—')
})
