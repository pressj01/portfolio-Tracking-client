import test from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const pkg = JSON.parse(readFileSync(path.join(root, 'package.json'), 'utf8'))

// The installed backend runs from resources/flask-backend/_internal and reads
// its import templates from ../templates, i.e. resources/flask-backend/templates.
// Without them every template download fails and the app saves the error as a
// .json file instead of the spreadsheet.
test('the installer ships the import templates beside the backend', () => {
  const entry = (pkg.build.extraResources || []).find((r) => r.from === 'templates')
  assert.ok(entry, 'package.json build.extraResources must copy the templates folder')
  assert.equal(entry.to, 'flask-backend/templates')
})

// The installer ships only the electron files listed in build.files. A module
// main-prod.js loads that is missing there stops the installed app at launch.
test('the installer ships every local module the packaged main process loads', () => {
  const files = pkg.build.files || []
  for (const entry of ['electron/main-prod.js', 'electron/preload.js']) {
    const source = readFileSync(path.join(root, entry), 'utf8')
    for (const [, name] of source.matchAll(/require\('\.\/([^']+)'\)/g)) {
      const file = `electron/${name.endsWith('.js') ? name : `${name}.js`}`
      assert.ok(files.includes(file), `${entry} loads ${file}, which package.json build.files leaves out`)
    }
  }
})

test('every template the backend serves is in the templates folder', () => {
  const routes = readFileSync(path.join(root, 'backend', 'routes', 'templates.py'), 'utf8')
  const names = [...routes.matchAll(/'templates',\s*'([^']+)'/g)].map((m) => m[1])
  assert.ok(names.length >= 10, `expected the template routes, found ${names.length}`)
  for (const name of new Set(names)) {
    assert.ok(existsSync(path.join(root, 'templates', name)), `templates/${name} is missing`)
  }
})
