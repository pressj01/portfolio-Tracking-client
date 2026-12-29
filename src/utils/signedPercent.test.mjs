import assert from 'node:assert/strict'
import test from 'node:test'
import fs from 'node:fs'
import { signedPercent, signedValue } from './signedPercent.js'

test('signedPercent rounds to two decimals and always shows the sign', () => {
  assert.equal(signedPercent(27.96650000000001), '+27.97%')
  assert.equal(signedPercent(12.34), '+12.34%')
  assert.equal(signedPercent(-3.1), '-3.10%')
  assert.equal(signedPercent(1234.5), '+1234.50%')
})

test('signedPercent honors the digit count', () => {
  assert.equal(signedPercent(20, 0), '+20%')
  assert.equal(signedPercent(-50, 0), '-50%')
  assert.equal(signedPercent(4.25, 1), '+4.3%')
})

test('signedPercent shows zero, and a loss that rounds to zero, as positive', () => {
  assert.equal(signedPercent(0), '+0.00%')
  assert.equal(signedPercent(-0), '+0.00%')
  assert.equal(signedPercent(-0.004), '+0.00%')
  assert.equal(signedPercent(-0.005), '-0.01%')
  assert.equal(signedPercent(0, 0), '+0%')
})

test('signedPercent accepts numeric strings', () => {
  assert.equal(signedPercent('7.5'), '+7.50%')
})

test('signedPercent does not turn a missing value into a zero return', () => {
  assert.equal(signedPercent(null), '-')
  assert.equal(signedPercent(undefined), '-')
  assert.equal(signedPercent(''), '-')
  assert.equal(signedPercent(NaN), '-')
  assert.equal(signedPercent(Infinity), '-')
  assert.equal(signedPercent('n/a'), '-')
})

test('signedValue adds any unit, with the same sign rules', () => {
  assert.equal(signedValue(25, 0, ' bp'), '+25 bp')
  assert.equal(signedValue(-12.4, 0, ' bp'), '-12 bp')
  assert.equal(signedValue(-0.2, 0, ' bp'), '+0 bp')
  assert.equal(signedValue(null, 0, ' bp'), '-')
  assert.equal(signedPercent(1.834), '+1.83%')
})

// Plotly 3 prints the raw float for a "+" number format in a hover or text
// template ("%{y:+.2f}"), so none may come back. Comments are ignored.
test('no chart template asks Plotly for a "+" number format', () => {
  const roots = [new URL('../', import.meta.url), new URL('../../backend/', import.meta.url)]
  const found = []
  const walk = dir => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      if (['node_modules', '__pycache__', '.pytest_cache'].includes(entry.name)) continue
      const url = new URL(entry.name + (entry.isDirectory() ? '/' : ''), dir)
      if (entry.isDirectory()) walk(url)
      else if (/\.(jsx?|py)$/.test(entry.name) && !/(^test_|\.test\.)/.test(entry.name)) {
        fs.readFileSync(url, 'utf8').split('\n').forEach((line, i) => {
          if (/^\s*(\/\/|#)/.test(line)) return
          if (/%\{[^}]*:\+/.test(line)) found.push(`${url.pathname.split('/').slice(-2).join('/')}:${i + 1}`)
        })
      }
    }
  }
  roots.forEach(walk)
  assert.deepEqual(found, [])
})
