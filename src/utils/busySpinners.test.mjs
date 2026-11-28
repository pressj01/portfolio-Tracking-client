import test from 'node:test'
import assert from 'node:assert/strict'

import { BUSY_ATTR, isBusyLabelText, refreshBusyLabel } from './busySpinners.js'

test('busy labels are -ing words ending in an ellipsis', () => {
  for (const text of ['Saving...', 'Backfilling...', 'Looking up tickers…', ' Refreshing... ', 'Saving 3 rows...',
    'Returning to saved universe and refreshing data in batches...']) {
    assert.equal(isBusyLabelText(text), true, text)
  }
  for (const text of ['Save', 'Search...', 'Import file…', 'Pick Tickers…', 'loading...', 'Loading',
    'Nothing to show yet…', 'Something...', 'Loadings...',
    'Changing the period (6M, 1Y, 5Y…) changes which swings are used, so the levels change with it.']) {
    assert.equal(isBusyLabelText(text), false, text)
  }
})

// Just enough of a DOM element for refreshBusyLabel.
function element(texts, { tagName = 'BUTTON', childClasses = [], optedOut = false } = {}) {
  const attributes = new Map()
  return {
    nodeType: 1,
    tagName,
    childNodes: texts.map((value) => ({ nodeType: 3, nodeValue: value })),
    children: childClasses.map((name) => ({ classList: { contains: (c) => c === name } })),
    closest: () => (optedOut ? {} : null),
    hasAttribute: (name) => attributes.has(name),
    setAttribute: (name, value) => attributes.set(name, value),
    removeAttribute: (name) => attributes.delete(name),
  }
}

test('a busy element is marked, and unmarked once its text changes back', () => {
  const button = element(['Saving', '...'])
  refreshBusyLabel(button)
  assert.equal(button.hasAttribute(BUSY_ATTR), true)
  button.childNodes = [{ nodeType: 3, nodeValue: 'Save' }]
  refreshBusyLabel(button)
  assert.equal(button.hasAttribute(BUSY_ATTR), false)
})

test('elements with their own spinner, options and opted-out areas are left alone', () => {
  const withSpinner = element([' Refreshing...'], { childClasses: ['spinner'] })
  const option = element(['Loading...'], { tagName: 'OPTION' })
  const optedOut = element(['Working…'], { optedOut: true })
  for (const el of [withSpinner, option, optedOut]) {
    refreshBusyLabel(el)
    assert.equal(el.hasAttribute(BUSY_ATTR), false)
  }
})
