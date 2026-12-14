import test from 'node:test'
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'

// Outside Electron, require('electron') is only the path to its binary, so the
// module loads without registering anything.
const require = createRequire(import.meta.url)
const { safeRoute } = require('./desktop-notifications.js')

test('app screens pass through', () => {
  assert.equal(safeRoute('/action-center'), '/action-center')
  assert.equal(safeRoute('/distributions?tab=changes'), '/distributions?tab=changes')
  assert.equal(safeRoute('/closed-cef-info/PDI'), '/closed-cef-info/PDI')
})

test('anything that is not an app screen falls back to the Action Center', () => {
  for (const route of [
    '',
    'action-center',
    'https://example.com',
    '//example.com',
    "/'; alert(1); '",
    '/a"b',
    '/x#y',
    '/x?y=<script>',
    `/${'a'.repeat(250)}`,
    undefined,
    null,
  ]) {
    assert.equal(safeRoute(route), '/action-center', String(route))
  }
})
