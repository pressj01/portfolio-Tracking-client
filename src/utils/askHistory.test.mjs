import test from 'node:test'
import assert from 'node:assert/strict'

import {
  choiceFromSaved, conversationMeta, deleteConfirmMessage, filterConversations, formatWhen, messagesFromSaved,
  pruneSelection, sortConversations, toggleSelection,
} from './askHistory.js'

const TABS = [{ id: 'anthropic', name: 'Claude' }, { id: 'openai', name: 'ChatGPT' }, { id: 'xai', name: 'Grok' }]

const list = [
  { id: 1, provider: 'anthropic', title: 'Which holdings pay the most income?', updated_at: '2026-12-20T10:00:00.000+00:00', message_count: 2, model: 'claude-sonnet-5-6' },
  { id: 2, provider: 'xai', title: 'Where is my income concentrated?', updated_at: '2026-12-23T09:00:00.000+00:00', message_count: 4, model: null },
  { id: 3, provider: 'openai', title: 'Positions below cost', updated_at: '2026-12-23T09:00:00.000+00:00', message_count: 1, model: 'gpt-x' },
]

test('conversations are listed newest first, the later id first on a tie', () => {
  assert.deepEqual(sortConversations(list).map(c => c.id), [3, 2, 1])
  assert.deepEqual(list.map(c => c.id), [1, 2, 3]) // the input is left alone
  assert.deepEqual(sortConversations(null), [])
})

test('search matches every word of the title, in any order and case', () => {
  assert.deepEqual(filterConversations(list, 'INCOME most').map(c => c.id), [1])
  assert.deepEqual(filterConversations(list, 'income').map(c => c.id), [1, 2])
  assert.equal(filterConversations(list, '   '), list)
  assert.deepEqual(filterConversations(list, 'dividends'), [])
})

test('each row names its tab, the model that last answered and its length', () => {
  const label = id => ({ 'claude-sonnet-5-6': 'Sonnet 5.6' })[id] || id
  assert.equal(conversationMeta(list[0], TABS, label), 'Claude · Sonnet 5.6 · 2 messages')
  assert.equal(conversationMeta(list[1], TABS, label), 'Grok · 4 messages')
  assert.equal(conversationMeta({ ...list[2] }, TABS), 'ChatGPT · gpt-x · 1 message')
  assert.equal(conversationMeta({ provider: 'other', message_count: 0 }, TABS), 'other · 0 messages')
})

test('dates read as a time today, yesterday, a date this year or a full date', () => {
  const now = new Date(2026, 11, 23, 15, 0)
  assert.match(formatWhen(new Date(2026, 11, 23, 9, 5).toISOString(), now), /9:05/)
  assert.equal(formatWhen(new Date(2026, 11, 22, 23, 59).toISOString(), now), 'Yesterday')
  const thisYear = formatWhen(new Date(2026, 6, 4, 12).toISOString(), now)
  assert.match(thisYear, /4/)
  assert.doesNotMatch(thisYear, /2026/)
  assert.match(formatWhen(new Date(2025, 11, 20, 12).toISOString(), now), /2025/)
  assert.equal(formatWhen('not a date', now), '')
})

test('selection toggles and drops conversations no longer shown', () => {
  let picked = toggleSelection(new Set(), 1)
  picked = toggleSelection(picked, 3)
  assert.deepEqual([...picked].sort(), [1, 3])
  assert.deepEqual([...toggleSelection(picked, 1)], [3])
  assert.deepEqual([...pruneSelection(picked, list.filter(c => c.id !== 3))], [1])
})

test('deleting always asks first and says it cannot be undone', () => {
  assert.equal(deleteConfirmMessage({ count: 1, title: 'Positions below cost' }),
    'Delete the conversation "Positions below cost"? This cannot be undone.')
  assert.equal(deleteConfirmMessage({ count: 3 }), 'Delete 3 saved conversations? This cannot be undone.')
  assert.equal(deleteConfirmMessage({ count: 1 }), 'Delete 1 saved conversation? This cannot be undone.')
  assert.equal(deleteConfirmMessage({ count: 5, all: true }),
    'Delete all 5 saved conversations for this portfolio? This cannot be undone.')
})

test('saved messages keep the model and effort of each answer', () => {
  assert.deepEqual(messagesFromSaved([
    { role: 'user', content: 'Q?', model: null, effort: null, created_at: 't' },
    { role: 'assistant', content: 'A.', model: 'claude-sonnet-5-6', effort: 'medium', created_at: 't' },
    { role: 'assistant', content: 'B.', model: null, effort: null },
    { role: 'assistant', content: 'C.', model: 'grok-4.7', effort: 'low', sources: [{ url: 'https://example.com', title: 'Ex' }] },
    { role: 'assistant', content: 'D.', model: 'grok-4.7', effort: 'low', sources: [] },
  ]), [
    { role: 'user', content: 'Q?' },
    { role: 'assistant', content: 'A.', model: 'claude-sonnet-5-6', effort: 'medium' },
    { role: 'assistant', content: 'B.', model: '', effort: '' },
    { role: 'assistant', content: 'C.', model: 'grok-4.7', effort: 'low', sources: [{ url: 'https://example.com', title: 'Ex' }] },
    { role: 'assistant', content: 'D.', model: 'grok-4.7', effort: 'low' },
  ])
  assert.deepEqual(messagesFromSaved(undefined), [])
})

test('a reopened conversation continues on the model and effort that last answered it', () => {
  assert.deepEqual(choiceFromSaved([
    { role: 'user', content: 'Q?' },
    { role: 'assistant', content: 'A.', model: 'claude-opus-5-6', effort: 'high' },
    { role: 'user', content: 'Follow-up?' },
    { role: 'assistant', content: 'B.', model: 'claude-sonnet-5-6', effort: 'low' },
  ]), { model: 'claude-sonnet-5-6', effort: 'low' })
  assert.deepEqual(choiceFromSaved([{ role: 'assistant', content: 'A.', model: 'grok-4.7' }]),
    { model: 'grok-4.7', effort: '' })
  assert.equal(choiceFromSaved([{ role: 'user', content: 'Q?' }, { role: 'assistant', content: 'A.', model: '' }]), null)
  assert.equal(choiceFromSaved(undefined), null)
})
