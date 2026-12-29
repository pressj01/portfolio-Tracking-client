import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'

// Privacy Mode hides whole tickers it recognizes. A badge that shows only the
// first letters of a ticker is not a whole symbol, so it must carry
// data-security="tickers" for Privacy Mode to hide it.
const SRC = new URL('..', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1')
const BADGE = /\{String\([^)]*\.ticker[^)]*\)\.slice\(0, ?\d\)\}/g

function jsxFiles(dir) {
  return readdirSync(dir).flatMap(name => {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) return name === 'node_modules' ? [] : jsxFiles(path)
    return path.endsWith('.jsx') ? [path] : []
  })
}

test('every ticker-initials badge is marked as ticker text for Privacy Mode', () => {
  const badges = []
  for (const file of jsxFiles(SRC)) {
    const source = readFileSync(file, 'utf8')
    for (const match of source.matchAll(BADGE)) {
      const tag = source.slice(source.lastIndexOf('<', match.index), match.index)
      badges.push({ file, marked: tag.includes('data-security="tickers"') })
    }
  }
  assert.ok(badges.length >= 2, 'expected the Dashboard week and Dividend Calendar badges')
  assert.deepEqual(badges.filter(badge => !badge.marked).map(badge => badge.file), [])
})
