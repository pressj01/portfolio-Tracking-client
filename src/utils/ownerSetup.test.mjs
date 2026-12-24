import test from 'node:test'
import assert from 'node:assert/strict'

import { joinNames, ownerCandidates, ownerMembers, ownerSetupStage } from './ownerSetup.js'

const owner = { id: 1, name: 'Owner', is_owner: true, is_user_owned: true }
const a = { id: 2, name: 'Brokerage', is_user_owned: true, include_in_owner: 1 }
const b = { id: 3, name: 'IRA', is_user_owned: true, include_in_owner: 0 }
const test_ = { id: 4, name: 'Practice', is_user_owned: false, include_in_owner: 0 }

test('stage follows Owner and its members', () => {
  assert.equal(ownerSetupStage({ ownerActive: false, profiles: [a, b] }), 'none')
  assert.equal(ownerSetupStage({ ownerActive: true, profiles: [owner, b] }), 'empty')
  assert.equal(ownerSetupStage({ ownerActive: true, profiles: [owner, a, b] }), 'ready')
})

test('members and candidates skip Owner and non-owned accounts', () => {
  assert.deepEqual(ownerMembers([owner, a, b, test_]).map(p => p.name), ['Brokerage'])
  assert.deepEqual(ownerCandidates([owner, a, b, test_]).map(p => p.name), ['IRA'])
})

test('names read as a sentence', () => {
  assert.equal(joinNames([]), '')
  assert.equal(joinNames(['A']), 'A')
  assert.equal(joinNames(['A', 'B']), 'A and B')
  assert.equal(joinNames(['A', 'B', 'C']), 'A, B and C')
  assert.equal(joinNames(['A', 'B', 'C', 'D', 'E', 'F'], 4), 'A, B, C, D and 2 more')
  assert.equal(joinNames(['A', 'B'], 4), 'A and B')
})
