import test from 'node:test'
import assert from 'node:assert/strict'

import {
  IMPORT_BROKERS,
  IMPORT_STEPS,
  TXN_FORMATS,
  describeWorkflow,
  formatForAccountSelection,
  formatForWorkflow,
  formatImportDetail,
  preservedQuantityItems,
  brokerCountRetryFields,
  brokerIdFromSource,
  completedWorkflowSteps,
  nextWorkflowStepAfterImport,
  needsPositionsSnapshotFirst,
  isPositionsFormat,
  isSnowballFormat,
  workflowStepForFormat,
  isPinnableFormat,
  isRollupImportTarget,
  AUTO_ADVANCE_STORAGE_KEY,
  readAutoAdvancePreference,
  writeAutoAdvancePreference,
} from './importWorkflow.js'

function fakeStorage(initial = {}) {
  const data = { ...initial }
  return {
    data,
    getItem: (key) => (key in data ? data[key] : null),
    setItem: (key, value) => { data[key] = String(value) },
  }
}

test('keeps the 25 brokerage import formats', () => {
  assert.equal(TXN_FORMATS.length, 25)
  assert.deepEqual(TXN_FORMATS.map((item) => item.value), [
    'schwab',
    'schwab_all_accounts',
    'schwab_transactions',
    'etrade',
    'etrade_transactions',
    'fidelity',
    'fidelity_all_accounts',
    'fidelity_transactions',
    'robinhood',
    'robinhood_transactions',
    'shear_group',
    'shear_group_all_accounts',
    'shear_group_activity',
    'shear_group_all_accounts_activity',
    'interactive_brokers',
    'interactive_brokers_transactions',
    'rbc',
    'rbc_transactions',
    'wells_fargo',
    'wells_fargo_transactions',
    'portfolio_export',
    'generic_transactions',
    'snowball_holdings',
    'snowball_categories',
    'snowball',
  ])
})

test('Interactive Brokers is a single-account workflow like E*TRADE', () => {
  assert.deepEqual(describeWorkflow('interactive_brokers'), {
    brokerId: 'interactive_brokers',
    role: 'positions',
    schwabAllAccounts: false,
    kind: 'positions',
  })
  assert.deepEqual(describeWorkflow('interactive_brokers_transactions'), {
    brokerId: 'interactive_brokers',
    role: 'transactions',
    schwabAllAccounts: false,
    kind: 'transactions',
  })
  assert.equal(isPositionsFormat('interactive_brokers'), true)
  assert.equal(IMPORT_BROKERS.some((broker) => broker.id === 'interactive_brokers'), true)
})

test('RBC Direct Investing is a single-account workflow', () => {
  assert.deepEqual(describeWorkflow('rbc'), {
    brokerId: 'rbc',
    role: 'positions',
    schwabAllAccounts: false,
    kind: 'positions',
  })
  assert.deepEqual(describeWorkflow('rbc_transactions'), {
    brokerId: 'rbc',
    role: 'transactions',
    schwabAllAccounts: false,
    kind: 'transactions',
  })
  assert.equal(isPositionsFormat('rbc'), true)
  assert.equal(isPositionsFormat('rbc_transactions'), false)
})

test('Wells Fargo is a single-account workflow', () => {
  assert.deepEqual(describeWorkflow('wells_fargo'), {
    brokerId: 'wells_fargo',
    role: 'positions',
    schwabAllAccounts: false,
    kind: 'positions',
  })
  assert.deepEqual(describeWorkflow('wells_fargo_transactions'), {
    brokerId: 'wells_fargo',
    role: 'transactions',
    schwabAllAccounts: false,
    kind: 'transactions',
  })
  assert.equal(isPositionsFormat('wells_fargo'), true)
  assert.equal(isPositionsFormat('wells_fargo_transactions'), false)
  assert.equal(brokerIdFromSource('wells_fargo'), 'wells_fargo')
})

test('Schwab, Fidelity, and Shear Group have All-Accounts positions formats', () => {
  const multi = IMPORT_BROKERS.filter((broker) => broker.positionsMultiFormat)
  assert.deepEqual(multi.map((broker) => broker.id), ['schwab', 'fidelity', 'shear_group'])
  assert.equal(formatForWorkflow({
    brokerId: 'etrade',
    role: 'positions',
    schwabAllAccounts: true,
  }), 'etrade')
  assert.equal(formatForWorkflow({
    brokerId: 'shear_group',
    role: 'positions',
    schwabAllAccounts: true,
  }), 'shear_group_all_accounts')
  assert.equal(formatForWorkflow({
    brokerId: 'fidelity',
    role: 'positions',
    schwabAllAccounts: true,
  }), 'fidelity_all_accounts')
})

test('Schwab All-Accounts is a positions format, not transactions', () => {
  assert.deepEqual(describeWorkflow('schwab_all_accounts'), {
    brokerId: 'schwab',
    role: 'positions',
    schwabAllAccounts: true,
    kind: 'positions',
  })
  assert.equal(isPositionsFormat('schwab_all_accounts'), true)
  assert.equal(needsPositionsSnapshotFirst('schwab_all_accounts'), false)
  assert.equal(formatForWorkflow({
    brokerId: 'schwab',
    role: 'transactions',
    schwabAllAccounts: true,
  }), 'schwab_transactions')
})

test('Fidelity All Accounts follows the same positions workflow', () => {
  assert.deepEqual(describeWorkflow('fidelity_all_accounts'), {
    brokerId: 'fidelity',
    role: 'positions',
    schwabAllAccounts: true,
    kind: 'positions',
  })
  assert.equal(isPositionsFormat('fidelity_all_accounts'), true)
  assert.equal(needsPositionsSnapshotFirst('fidelity_all_accounts'), false)
})

test('Shear Group All Accounts supports positions and activity', () => {
  assert.deepEqual(describeWorkflow('shear_group_all_accounts'), {
    brokerId: 'shear_group',
    role: 'positions',
    schwabAllAccounts: true,
    kind: 'positions',
  })
  assert.deepEqual(describeWorkflow('shear_group_all_accounts_activity'), {
    brokerId: 'shear_group',
    role: 'transactions',
    schwabAllAccounts: true,
    kind: 'transactions',
  })
  assert.equal(isPositionsFormat('shear_group_all_accounts'), true)
  assert.equal(needsPositionsSnapshotFirst('shear_group_all_accounts_activity'), true)
  assert.equal(formatForWorkflow({
    brokerId: 'shear_group',
    role: 'transactions',
    schwabAllAccounts: true,
  }), 'shear_group_all_accounts_activity')
})

test('broker + role resolve to the single-account formats', () => {
  assert.equal(formatForWorkflow({ brokerId: 'schwab', role: 'positions' }), 'schwab')
  assert.equal(formatForWorkflow({
    brokerId: 'schwab',
    role: 'positions',
    schwabAllAccounts: true,
  }), 'schwab_all_accounts')
  assert.equal(formatForWorkflow({ brokerId: 'fidelity', role: 'transactions' }), 'fidelity_transactions')
  assert.equal(formatForWorkflow({ brokerId: 'shear_group', role: 'transactions' }), 'shear_group_activity')
  assert.equal(formatForWorkflow({ brokerId: 'interactive_brokers', role: 'positions' }), 'interactive_brokers')
  assert.equal(formatForWorkflow({ brokerId: 'interactive_brokers', role: 'transactions' }), 'interactive_brokers_transactions')
  assert.equal(formatForWorkflow({
    brokerId: 'interactive_brokers',
    role: 'positions',
    schwabAllAccounts: true,
  }), 'interactive_brokers')
})

test('switching accounts resets Broker Import to that account broker', () => {
  assert.equal(formatForAccountSelection({
    brokerSource: 'schwab',
    fallbackFormat: 'shear_group_all_accounts',
  }), 'schwab')
  assert.equal(formatForAccountSelection({
    brokerSource: 'shear_group',
    fallbackFormat: 'schwab_all_accounts',
  }), 'shear_group')
  assert.equal(formatForAccountSelection({
    brokerSource: 'schwab',
    fallbackFormat: 'shear_group_all_accounts',
    isRollup: true,
  }), '')
})

test('an untagged account never inherits an all-accounts destination', () => {
  assert.equal(formatForAccountSelection({
    brokerSource: '',
    fallbackFormat: 'shear_group_all_accounts',
  }), 'shear_group')
  assert.equal(formatForAccountSelection({
    brokerSource: '',
    fallbackFormat: 'fidelity_transactions',
  }), 'fidelity_transactions')
})

test('a standalone Owner or All Accounts portfolio can use every single-broker import', () => {
  for (const name of ['Owner', 'All Accounts']) {
    // Include the older API shape without is_owner as well.
    for (const profile of [{ id: 1, name, is_owner: 1 }, { id: '1', name }]) {
      const isRollup = isRollupImportTarget({ profile, ownerSourceCount: 0 })
      assert.equal(isRollup, false)
      for (const broker of IMPORT_BROKERS) {
        assert.equal(formatForAccountSelection({
          brokerSource: broker.source,
          fallbackFormat: broker.positionsMultiFormat,
          isRollup,
        }), broker.positionsFormat)
        assert.equal(formatForWorkflow({
          brokerId: broker.id,
          role: 'transactions',
          schwabAllAccounts: isRollup,
        }), broker.transactionsFormat)
      }
    }
  }
})

test('Owner requires account routing only when it has member portfolios', () => {
  const profile = { id: 1, name: 'All Accounts', is_owner: 1 }
  for (const ownerSourceCount of [1, 2]) {
    assert.equal(isRollupImportTarget({ profile, ownerSourceCount }), true)
  }
  assert.equal(isRollupImportTarget({
    profile: { id: 2, name: 'Owner', is_owner: 0 },
    ownerSourceCount: 2,
  }), false)
  assert.equal(isRollupImportTarget({
    profile: { id: 3, name: 'All Accounts', is_owner: 0 },
    ownerSourceCount: 2,
  }), false)
})

test('an explicit aggregate selection still requires account routing', () => {
  assert.equal(isRollupImportTarget({ isAggregate: true }), true)
})

test('transaction formats need a positions snapshot first', () => {
  assert.equal(needsPositionsSnapshotFirst('schwab_transactions'), true)
  assert.equal(needsPositionsSnapshotFirst('etrade_transactions'), true)
  assert.equal(needsPositionsSnapshotFirst('shear_group_activity'), true)
  assert.equal(needsPositionsSnapshotFirst('interactive_brokers_transactions'), true)
  assert.equal(needsPositionsSnapshotFirst('generic_transactions'), true)
  assert.equal(needsPositionsSnapshotFirst('schwab'), false)
  assert.equal(needsPositionsSnapshotFirst('interactive_brokers'), false)
  assert.equal(needsPositionsSnapshotFirst('snowball_categories'), false)
})

test('maps a portfolio broker source onto the checklist broker', () => {
  assert.equal(brokerIdFromSource('schwab'), 'schwab')
  assert.equal(brokerIdFromSource('E*TRADE'), '')
  assert.equal(brokerIdFromSource('etrade'), 'etrade')
  assert.equal(brokerIdFromSource('interactive_brokers'), 'interactive_brokers')
  assert.equal(brokerIdFromSource(''), '')
  assert.equal(brokerIdFromSource('snowball'), '')
})

test('refresh is a step, not a format', () => {
  assert.equal(workflowStepForFormat('schwab', 'refresh'), 'refresh')
  assert.equal(workflowStepForFormat('schwab_transactions', 'positions'), 'transactions')
})

test('only completed imports advance the checklist', () => {
  assert.deepEqual(completedWorkflowSteps('schwab'), ['positions'])
  assert.deepEqual(completedWorkflowSteps('schwab_transactions'), ['transactions'])
  assert.deepEqual(completedWorkflowSteps('portfolio_export'), ['positions', 'transactions'])
  assert.deepEqual(completedWorkflowSteps('snowball_holdings'), [])
  assert.deepEqual(completedWorkflowSteps('schwab', { navOnly: true }), [])
})

test('automatic progression advances only after the current import step succeeds', () => {
  assert.equal(nextWorkflowStepAfterImport('positions', ['positions'], true), 'transactions')
  assert.equal(nextWorkflowStepAfterImport('transactions', ['transactions'], true), 'refresh')
  assert.equal(nextWorkflowStepAfterImport('positions', [], true), '')
  assert.equal(nextWorkflowStepAfterImport('positions', ['positions'], false), '')
  assert.equal(nextWorkflowStepAfterImport('refresh', ['positions', 'transactions'], true), '')
})

test('a scoped app-export run only completes the half it imported', () => {
  assert.deepEqual(
    completedWorkflowSteps('portfolio_export', { exportScope: 'positions' }),
    ['positions'],
  )
  assert.deepEqual(
    completedWorkflowSteps('portfolio_export', { exportScope: 'transactions' }),
    ['transactions'],
  )
  assert.deepEqual(
    completedWorkflowSteps('portfolio_export', { exportScope: 'both' }),
    ['positions', 'transactions'],
  )
  // An unknown scope must not silently drop a step from the checklist.
  assert.deepEqual(
    completedWorkflowSteps('portfolio_export', { exportScope: 'bogus' }),
    ['positions', 'transactions'],
  )
})

test('formats both multi-account and app-export result details', () => {
  assert.equal(formatImportDetail({
    ok: false,
    account_label: 'Roth ...995',
    profile_name: 'Roth IRA',
    message: 'Account did not match',
  }), '  FAILED - Roth ...995 -> Roth IRA: Account did not match')
  assert.equal(formatImportDetail({
    source_sheet: 'Portfolio Export',
    profile_name: 'Owner',
    message: 'Imported 10 holdings',
  }), '  Portfolio Export -> Owner: Imported 10 holdings')
})

test('Snowball is a migration path, not a checklist step', () => {
  assert.deepEqual(IMPORT_STEPS.map((step) => step.id), ['positions', 'transactions', 'refresh'])
  assert.equal(isSnowballFormat('snowball_categories'), true)
  assert.equal(isSnowballFormat('snowball_holdings'), true)
  assert.equal(isSnowballFormat('snowball'), true)
  assert.equal(isSnowballFormat('schwab'), false)
  assert.deepEqual(describeWorkflow('snowball_categories'), {
    brokerId: '',
    role: 'migration',
    schwabAllAccounts: false,
    kind: 'migration',
  })
  assert.equal(workflowStepForFormat('snowball_categories', 'positions'), 'migration')
  assert.equal(formatForWorkflow({ brokerId: 'schwab', role: 'migration' }), '')
})

test('generic transactions cannot be pinned as the brokerage default', () => {
  assert.equal(isPinnableFormat('generic_transactions'), false)
  assert.equal(isPinnableFormat('snowball_holdings'), false)
  assert.equal(isPinnableFormat('schwab'), true)
})

test('the app-export workbook owns a tab, so it cannot be the brokerage default', () => {
  // Pinning it would make Broker Import open on a format that lights up the
  // Positions + Transactions tab instead.
  assert.equal(isPinnableFormat('portfolio_export'), false)
})

test('auto-continue is off until it has been ticked', () => {
  assert.equal(readAutoAdvancePreference(fakeStorage()), false)
})

test('ticking auto-continue survives a new session, and so does unticking it', () => {
  const storage = fakeStorage()
  assert.equal(writeAutoAdvancePreference(storage, true), true)
  // A later launch reads the same storage with fresh page state.
  assert.equal(readAutoAdvancePreference(storage), true)
  assert.equal(storage.data[AUTO_ADVANCE_STORAGE_KEY], '1')

  writeAutoAdvancePreference(storage, false)
  assert.equal(readAutoAdvancePreference(storage), false)
})

test('only an explicit saved yes turns auto-continue on', () => {
  for (const stored of ['0', 'true', 'yes', '', 'null', ' 1']) {
    const storage = fakeStorage({ [AUTO_ADVANCE_STORAGE_KEY]: stored })
    assert.equal(readAutoAdvancePreference(storage), false, JSON.stringify(stored))
  }
})

test('blocked or missing storage costs the preference, never the import', () => {
  const blocked = {
    getItem: () => { throw new Error('SecurityError') },
    setItem: () => { throw new Error('QuotaExceededError') },
  }
  assert.equal(readAutoAdvancePreference(blocked), false)
  assert.equal(writeAutoAdvancePreference(blocked, true), false)
  assert.equal(readAutoAdvancePreference(null), false)
  assert.equal(readAutoAdvancePreference(undefined), false)
  assert.equal(writeAutoAdvancePreference(null, true), false)
})

test('reads the holdings a positions import kept, naming the portfolio', () => {
  assert.deepEqual(preservedQuantityItems({
    preserved_quantity: [
      { ticker: 'SPYI', profile_id: 2, imported_quantity: 10, kept_quantity: 100 },
      { ticker: 'QQQI', profile_id: 3, profile_name: 'Fidelity IRA', imported_quantity: 1, kept_quantity: 20 },
    ],
  }, 'Roth IRA'), [
    { ticker: 'SPYI', profile_id: 2, imported_quantity: 10, kept_quantity: 100, profile_name: 'Roth IRA' },
    { ticker: 'QQQI', profile_id: 3, profile_name: 'Fidelity IRA', imported_quantity: 1, kept_quantity: 20 },
  ])
  assert.deepEqual(preservedQuantityItems({}), [])
  assert.deepEqual(preservedQuantityItems(null), [])
})

test('a single-account re-send names only the holdings to take at the broker count', () => {
  assert.deepEqual(
    brokerCountRetryFields([{ ticker: 'SPYI', profile_id: 2, kept_quantity: 100, profile_name: 'Roth' }]),
    { accept_broker_quantity: '[{"profile_id":2,"ticker":"SPYI"}]' },
  )
})

test('an All-Accounts re-send reuses the applied routing and skips the other accounts', () => {
  const fields = brokerCountRetryFields(
    [{ ticker: 'SPYI', profile_id: 2 }],
    { 'num:z111': 2, 'num:z222': 7, 'num:z333': 'skip' },
  )
  assert.deepEqual(JSON.parse(fields.account_map), {
    'num:z111': 2,
    'num:z222': 'skip',
    'num:z333': 'skip',
  })
  assert.deepEqual(JSON.parse(fields.accept_broker_quantity), [{ profile_id: 2, ticker: 'SPYI' }])
})

test('Generic is offered beside the brokers without being mistaken for one', async () => {
  const wf = await import('./importWorkflow.js')
  assert.equal(wf.GENERIC_BROKER_ID, 'generic')
  // Not a broker export mapping: no portfolio's broker_source can select it,
  // and the generic formats keep their own tabs.
  assert.equal(wf.IMPORT_BROKERS.some((b) => b.id === wf.GENERIC_BROKER_ID), false)
  assert.equal(wf.brokerIdFromSource(''), '')
  assert.equal(wf.brokerIdFromSource('generic'), '')
  assert.equal(wf.formatForWorkflow({ brokerId: wf.GENERIC_BROKER_ID, role: 'positions' }), wf.NO_FORMAT)
  assert.equal(wf.isPinnableFormat('generic_transactions'), false)
})
