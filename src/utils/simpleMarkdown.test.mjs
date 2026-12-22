import test from 'node:test'
import assert from 'node:assert/strict'

import { parseBlocks, parseInline } from './simpleMarkdown.js'

test('paragraphs, headings, lists and tables', () => {
  const blocks = parseBlocks([
    '## Largest holdings',
    'Your top two are',
    'below.',
    '',
    '- **TEST** 80%',
    '- FUND 20%',
    '1. First',
    '2. Second',
    '',
    '| Ticker | Weight |',
    '|---|---:|',
    '| TEST | 80% |',
    '| FUND | 20% |',
    'After the table.',
  ].join('\n'))
  assert.deepEqual(blocks.map(b => b.type), ['heading', 'p', 'list', 'list', 'table', 'p'])
  assert.equal(blocks[1].text, 'Your top two are below.')
  assert.deepEqual(blocks[2].items, ['**TEST** 80%', 'FUND 20%'])
  assert.equal(blocks[3].ordered, true)
  assert.deepEqual(blocks[4].header, ['Ticker', 'Weight'])
  assert.deepEqual(blocks[4].rows, [['TEST', '80%'], ['FUND', '20%']])
})

test('a pipe line without a rule row stays text', () => {
  assert.deepEqual(parseBlocks('| not a table').map(b => b.type), ['p'])
})

test('bold and code markers become plain pieces, never markup', () => {
  assert.deepEqual(parseInline('Buy **less** of `X` <b>now</b>'), [
    { text: 'Buy ', bold: false }, { text: 'less', bold: true }, { text: ' of X <b>now</b>', bold: false },
  ])
})
