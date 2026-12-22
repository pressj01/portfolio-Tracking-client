import {
  GENERIC_BROKER_ID,
  GENERIC_BROKER_LABEL,
  IMPORT_BROKERS,
  IMPORT_STEPS,
  TXN_FORMATS,
  formatLabel,
  needsPositionsSnapshotFirst,
} from '../utils/importWorkflow'

const APP_EXPORT = TXN_FORMATS.find((item) => item.value === 'portfolio_export')

export function TransactionOrderWarning({
  format,
  hasPositions,
  currentProfileName,
  txnOrderAck,
  onTxnOrderAckChange,
}) {
  const needsAck = needsPositionsSnapshotFirst(format) && !hasPositions
  if (!needsAck) return null

  return (
    <div className="alert alert-error" style={{ marginBottom: '1rem' }}>
      <strong>Positions first.</strong> This portfolio has no current holdings snapshot.
      A transaction file — especially a partial history — will rebuild share counts and cost
      basis from those rows alone, which usually does not match the live account.
      <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem', marginTop: '0.75rem', cursor: 'pointer' }}>
        <input
          type="checkbox"
          checked={txnOrderAck}
          onChange={(e) => onTxnOrderAckChange(e.target.checked)}
          style={{ marginTop: '0.2rem' }}
        />
        <span>
          This file is the complete history for {currentProfileName}, and I want to build
          positions from it anyway.
        </span>
      </label>
    </div>
  )
}

export default function ImportWorkflowPicker({
  format,
  step,
  workflow,
  genericSelected = false,
  completedSteps,
  autoAdvance = false,
  hasPositions,
  currentProfileName,
  isRollupTarget,
  skipTransactionOrderWarning = false,
  txnOrderAck,
  onTxnOrderAckChange,
  onAutoAdvanceChange,
  onSelectStep,
  onSelectBroker,
  onSelectBrokerScope,
  onSelectOtherFormat,
  onRefresh,
  refreshing,
  refreshMessage,
  stepsRef,
  refreshStepRef,
}) {
  const broker = IMPORT_BROKERS.find((item) => item.id === workflow.brokerId)
  const brokerMultiFormat = step === 'transactions'
    ? broker?.transactionsMultiFormat
    : broker?.positionsMultiFormat

  return (
    <div ref={stepsRef} className="import-step-anchor" style={{ marginBottom: '1rem' }}>
      <p className="import-workflow-label">Import in this order</p>
      <div className="import-steps" role="tablist" aria-label="Import steps">
        {IMPORT_STEPS.map((item) => {
          const done = Boolean(completedSteps[item.id] || (item.id === 'positions' && hasPositions))
          return (
            <button
              key={item.id}
              type="button"
              className={`import-step${step === item.id ? ' is-active' : ''}${done ? ' is-done' : ''}`}
              onClick={() => onSelectStep(item.id)}
              aria-pressed={step === item.id}
            >
              <b className="import-step-kicker">{done ? 'Done' : item.kicker}</b>
              <strong>{item.label}</strong>
              <span>{item.detail}</span>
            </button>
          )
        })}
      </div>

      <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem', margin: '0.75rem 0 1rem', cursor: 'pointer' }}>
        <input
          type="checkbox"
          checked={autoAdvance}
          onChange={(e) => onAutoAdvanceChange(e.target.checked)}
          style={{ marginTop: '0.2rem' }}
        />
        <span>
          <strong>Automatically continue to the next step</strong>
          <span style={{ display: 'block', color: 'var(--text-dim-2)', fontSize: '0.85rem', marginTop: '0.15rem' }}>
            After a successful Positions import, open Transactions. After a successful Transactions import, open Refresh.
          </span>
        </span>
      </label>

      {step !== 'refresh' && (
        <>
          <p className="import-workflow-label">Broker</p>
          <div className="import-broker-row">
            {IMPORT_BROKERS.map((item) => {
              const itemMultiFormat = step === 'transactions'
                ? item.transactionsMultiFormat
                : item.positionsMultiFormat
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`btn ${workflow.brokerId === item.id ? 'btn-primary' : 'btn-secondary'}`}
                  onClick={() => onSelectBroker(item.id)}
                  disabled={isRollupTarget && !itemMultiFormat}
                  aria-pressed={workflow.brokerId === item.id}
                >
                  {item.label}
                </button>
              )
            })}
            <button
              type="button"
              className={`btn ${genericSelected ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => onSelectBroker(GENERIC_BROKER_ID)}
              disabled={isRollupTarget}
              aria-pressed={genericSelected}
              title="Any other broker: fill in the app's own Excel or CSV template"
            >
              {GENERIC_BROKER_LABEL}
            </button>
          </div>
        </>
      )}

      {(step === 'positions' || step === 'transactions') && brokerMultiFormat && (
        <>
          <p className="import-workflow-label">
            {step === 'positions' ? 'Positions file' : 'Activity file'}
          </p>
          <div className="import-scope-row">
            <button
              type="button"
              className={`btn ${!workflow.schwabAllAccounts ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => onSelectBrokerScope(false)}
              disabled={isRollupTarget}
              aria-pressed={!workflow.schwabAllAccounts}
            >
              This account
            </button>
            <button
              type="button"
              className={`btn ${workflow.schwabAllAccounts ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => onSelectBrokerScope(true)}
              aria-pressed={workflow.schwabAllAccounts}
            >
              All Accounts
            </button>
          </div>
          <p style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', margin: '-0.35rem 0 0.85rem' }}>
            {workflow.schwabAllAccounts
              ? step === 'positions'
                ? `Optional shortcut: one ${broker.label} All Accounts Positions export can update several ${broker.label} portfolios. You map accounts after preview.${broker.transactionsMultiFormat ? ' The matching All Accounts Activity file can follow in Step 2.' : ' Transactions still import one account at a time.'}`
                : `One ${broker.label} All Accounts Activity export can update several ${broker.label} portfolios. You map the file accounts after preview.`
              : step === 'positions'
                ? `Import the current Positions export for ${currentProfileName}. This sets shares and cost basis. Choose All Accounts when one ${broker.label} file should update several portfolios.`
                : `Import the Activity export for ${currentProfileName}. Choose All Accounts when one ${broker.label} file contains activity for several portfolios.`}
          </p>
        </>
      )}

      {genericSelected && step !== 'refresh' && (
        <p style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', margin: '0 0 0.85rem' }}>
          {step === 'positions'
            ? <>For a broker not listed here: fill in the Generic holdings template (Excel or CSV) and import it into <strong>{currentProfileName}</strong>. Step 2 takes the Generic Transactions template.</>
            : <>Fill in the Generic Transactions template (Excel or CSV) with this account&apos;s buys, sells, dividends and DRIP for <strong>{currentProfileName}</strong>.</>}
        </p>
      )}

      {step === 'positions' && broker && !broker.positionsMultiFormat && (
        <p style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', margin: '0 0 0.85rem' }}>
          Import the current Positions export for <strong>{currentProfileName}</strong>.
          {broker.label} does not have an All-Accounts importer — each file updates the selected portfolio.
        </p>
      )}

      {step === 'transactions' && !brokerMultiFormat && !genericSelected && (
        <p style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', margin: '0 0 0.85rem' }}>
          Transaction files record dividends, DRIP, buys, and sells for{' '}
          <strong>{currentProfileName}</strong>. They are not a second snapshot of what you own.
          {broker ? ` Use the ${broker.label} history export for this account.` : ' Pick a broker first.'}
        </p>
      )}

      {step === 'refresh' && (
        <div ref={refreshStepRef} className="alert alert-info import-step-anchor" style={{ marginBottom: '1rem' }}>
          <p style={{ margin: '0 0 0.75rem' }}>
            This step is optional. After positions (and any transaction history) are in, use it to
            refresh market prices and dividend fields. Do it last so a refresh and an import are not
            writing the same holdings at once.
          </p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={onRefresh}
            disabled={refreshing}
          >
            {refreshing ? <><span className="spinner" /> Refreshing...</> : 'Refresh Prices & Divs'}
          </button>
          {refreshMessage && (
            <p style={{ margin: '0.75rem 0 0', color: 'var(--text-dim-2)', fontSize: '0.85rem' }}>
              {refreshMessage}
            </p>
          )}
        </div>
      )}

      {!skipTransactionOrderWarning && (
        <TransactionOrderWarning
          format={format}
          hasPositions={hasPositions}
          currentProfileName={currentProfileName}
          txnOrderAck={txnOrderAck}
          onTxnOrderAckChange={onTxnOrderAckChange}
        />
      )}

      {APP_EXPORT && step !== 'refresh' && (
        <details style={{ marginBottom: '0.5rem' }} open={format === 'portfolio_export'}>
          <summary style={{ cursor: 'pointer', color: 'var(--accent-bright)', fontSize: '0.9rem' }}>
            App export
          </summary>
          <p style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', margin: '0.6rem 0' }}>
            Restore a workbook from this app&apos;s Export page. Generic Positions and Generic
            Transactions have their own tabs. Snowball migration is on the Snowball tab.
          </p>
          <button
            type="button"
            className={`btn ${format === APP_EXPORT.value ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => onSelectOtherFormat(APP_EXPORT.value)}
            disabled={isRollupTarget}
          >
            {APP_EXPORT.label}
          </button>
        </details>
      )}

      {format && step !== 'refresh' && (
        <p style={{ color: 'var(--text-dim-2)', fontSize: '0.8rem', margin: '0.35rem 0 0' }}>
          Using {formatLabel(format)}.
        </p>
      )}
    </div>
  )
}
