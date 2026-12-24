import test from 'node:test'
import assert from 'node:assert/strict'

import { isWebLink, parseBlocks, parseInline } from './simpleMarkdown.js'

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

test('web links become link pieces; other addresses stay text', () => {
  assert.deepEqual(parseInline('Up 2% ([example.com](https://example.com/a?b=1)) per **Reuters**[[1]](https://r.example/x).'), [
    { text: 'Up 2% (', bold: false },
    { text: 'example.com', bold: false, href: 'https://example.com/a?b=1' },
    { text: ') per ', bold: false },
    { text: 'Reuters', bold: true },
    { text: '[1]', bold: false, href: 'https://r.example/x' },
    { text: '.', bold: false },
  ])
  assert.deepEqual(parseInline('[click](javascript:alert(1)) [file](file:///c:/x)'), [
    { text: '[click](javascript:alert(1)) [file](file:///c:/x)', bold: false },
  ])
})

test('only http and https sources are linked', () => {
  assert.equal(isWebLink('https://example.com/a'), true)
  assert.equal(isWebLink('HTTP://example.com'), true)
  assert.equal(isWebLink('javascript:alert(1)'), false)
  assert.equal(isWebLink('https://exa mple.com'), false)
  assert.equal(isWebLink(undefined), false)
})
