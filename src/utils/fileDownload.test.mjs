import test from 'node:test'
import assert from 'node:assert/strict'

import { downloadFile, filenameFromDisposition } from './fileDownload.js'

const response = (status, body, headers = {}) =>
  new Response(body, { status, headers })

const run = (res) => {
  const saved = []
  const result = downloadFile('/api/template/download', 'fallback.xlsx', {
    fetchImpl: async () => res,
    save: (blob, name) => saved.push({ blob, name }),
  })
  return { result, saved }
}

test('a good response is saved under the name the server gives', async () => {
  const { result, saved } = run(response(200, 'xlsx-bytes', {
    'Content-Disposition': 'attachment; filename=generic_transactions_template.xlsx',
  }))
  assert.equal(await result, 'generic_transactions_template.xlsx')
  assert.equal(saved.length, 1)
  assert.equal(saved[0].name, 'generic_transactions_template.xlsx')
  assert.equal(await saved[0].blob.text(), 'xlsx-bytes')
})

test('a JSON error is reported, not saved as the file', async () => {
  const { result, saved } = run(response(403, JSON.stringify({
    error: 'Portfolio Tracker needs an active license.',
    license_required: true,
  }), { 'Content-Type': 'application/json' }))
  await assert.rejects(result, /needs an active license/)
  assert.equal(saved.length, 0)
})

test('an error without a JSON body still says what happened', async () => {
  const { result, saved } = run(response(500, '<html>Internal Server Error</html>'))
  await assert.rejects(result, /500/)
  assert.equal(saved.length, 0)
})

test('the file name falls back when the server gives none', () => {
  assert.equal(filenameFromDisposition(null, 'fallback.xlsx'), 'fallback.xlsx')
  assert.equal(filenameFromDisposition('attachment', 'fallback.xlsx'), 'fallback.xlsx')
  assert.equal(filenameFromDisposition('attachment; filename="a b.csv"', 'x'), 'a b.csv')
  assert.equal(filenameFromDisposition("attachment; filename*=UTF-8''r%C3%A9sum%C3%A9.csv", 'x'), 'résumé.csv')
})
