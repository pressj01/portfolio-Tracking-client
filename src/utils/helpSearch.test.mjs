import test from 'node:test'
import assert from 'node:assert/strict'

import { listHelpTopics } from '../pages/help/helpCatalog.js'
import { helpSnippet, plainTextFromHtml, searchHelpTopics } from './helpSearch.js'

test('help catalog lists every topic once', () => {
  const topics = listHelpTopics()
  const ids = topics.map(topic => topic.id)
  assert.ok(topics.length > 50)
  assert.equal(new Set(ids).size, ids.length)
  assert.ok(ids.includes('time-machine'))
  assert.ok(ids.includes('ask-portfolio'))
  assert.ok(ids.includes('trade-preview'))
  assert.ok(ids.includes('income-stress'))
})

test('plainTextFromHtml keeps the readable help text', () => {
  assert.equal(
    plainTextFromHtml('<h2>Import</h2><p>Use the <strong>Snowball</strong> tab.</p>'),
    'Import Use the Snowball tab.',
  )
})

test('searchHelpTopics finds a topic by title or body text', () => {
  const topics = [
    { id: 'time-machine', label: 'Portfolio Time Machine', group: 'Portfolio', text: 'Later splits are reversed so the share count matches that day.' },
    { id: 'import', label: 'Import', group: 'Admin', text: 'The Snowball tab is only for migrating an old Snowball export.' },
    { id: 'holdings', label: 'Holdings', group: 'Portfolio', text: 'Add and edit positions.' },
  ]
  const byTitle = searchHelpTopics('time machine', topics)
  assert.equal(byTitle[0].id, 'time-machine')
  const byBody = searchHelpTopics('snowball', topics)
  assert.equal(byBody.length, 1)
  assert.equal(byBody[0].id, 'import')
  assert.match(byBody[0].snippet, /Snowball/)
  assert.equal(searchHelpTopics('zzz', topics).length, 0)
})

test('helpSnippet centers on the first matching word', () => {
  const snippet = helpSnippet('Cash is shown only for today because past cash balances are not stored.', 'past cash')
  assert.match(snippet, /past cash/)
})
