import test from 'node:test'
import assert from 'node:assert/strict'
import { robustScale, sideStrength, signalVerdict, strengthLevel } from './regimeSignal.js'

test('strength bands at 0.5 and 1.0', () => {
  assert.equal(strengthLevel(0.2), 'weak')
  assert.equal(strengthLevel(0.5), 'moderate')
  assert.equal(strengthLevel(1.4), 'strong')
  assert.equal(strengthLevel(NaN), null)
})

test('the axis nearest its border sets the strength', () => {
  const s = sideStrength({ growth: 2.5, inflation: -0.2, recentQuadrants: [1, 1, 1] })
  assert.equal(s.quadrant, 1)
  assert.equal(s.level, 'weak')
  assert.equal(s.weakerAxis, 'inflation')
  assert.equal(s.persistent, true)
})

test('market readings are scaled by their own spread', () => {
  const s = sideStrength({ growth: -4, inflation: -1.5, growthScale: 8, inflationScale: 2, recentQuadrants: [4, 4, 3, 4] })
  assert.equal(s.quadrant, 4)
  assert.equal(s.distance, 0.5)
  assert.equal(s.level, 'moderate')
  assert.equal(s.held, 3)
  assert.equal(s.persistent, false)
})

test('robustScale ignores a single outlier and needs enough data', () => {
  assert.equal(robustScale([1, 2, 3]), null)
  const values = [-2, -1, -1, 0, 0, 0, 1, 1, 2, 2, 500]
  assert.ok(robustScale(values) < 3)
})

const side = (quadrant, level, persistent = true) => ({ quadrant, level, persistent })

test('agreement, clearance and persistence make a strong signal', () => {
  assert.equal(signalVerdict(side(2, 'strong'), side(2, 'moderate')).key, 'strong')
  assert.equal(signalVerdict(side(2, 'strong'), side(2, 'moderate', false)).key, 'moderate')
  assert.equal(signalVerdict(side(2, 'weak'), side(2, 'weak')).key, 'weak')
})

test('disagreement is a possible turn, a conflict or weak', () => {
  assert.equal(signalVerdict(side(2, 'weak'), side(4, 'moderate')).key, 'turn')
  assert.equal(signalVerdict(side(2, 'strong'), side(4, 'strong')).key, 'conflict')
  assert.equal(signalVerdict(side(2, 'moderate'), side(4, 'weak')).key, 'weak')
})

test('without economic data the market side decides alone', () => {
  assert.equal(signalVerdict(null, side(1, 'strong')).key, 'strong')
  assert.equal(signalVerdict(null, side(1, 'moderate')).key, 'moderate')
  assert.equal(signalVerdict(null, null), null)
})
