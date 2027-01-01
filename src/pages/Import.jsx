import React, { useState, useRef, useEffect, useMemo, useCallback } from 'react'
import { API_BASE } from '../config'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useMarketRefresh } from '../context/MarketRefreshContext'
import ImportWorkflowPicker, { TransactionOrderWarning } from '../components/ImportWorkflowPicker'
import DatabaseBackups from '../components/DatabaseBackups'
import RecordsCheck from '../components/RecordsCheck'
import { clearAllDashboardCache } from '../utils/dashboardCache'
import { downloadFile } from '../utils/fileDownload'
import { convertMoneyText, formatMoney as formatDisplayMoney } from '../utils/money'
import {
  NO_FORMAT,
  MULTI_ACCOUNT_FORMATS,
  TXN_FORMATS,
  brokerCountRetryFields,
  completedWorkflowSteps,
  describeWorkflow,
  formatForAccountSelection,
  formatForWorkflow,
  formatImportDetail,
  formatLabel,
  isPinnableFormat,
  isRollupImportTarget,
  isSnowballFormat,
  brokerById,
  brokerIdFromSource,
  needsPositionsSnapshotFirst,
  nextWorkflowStepAfterImport,
  GENERIC_BROKER_ID,
  preservedQuantityItems,
  readAutoAdvancePreference,
  workflowStepForFormat,
  writeAutoAdvancePreference,
} from '../utils/importWorkflow'
import {
  applyBrokerDestSelection,
  assignFileAccountToProfile,
  brokerImportDestinations,
  defaultBrokerDestSelection,
  defaultDestinationsKeyForBroker,
  destSelectionMatchesSaved,
  fileAccountForProfile,
  isBrokerSource,
  leftoverFileAccounts,
  mergeBrokerDestSelection,
  parseSavedDestinationIds,
  savedBrokerDestSelection,
  serializeDestinationIds,
  shouldAutodetectSchwabAllAccounts,
} from '../utils/schwabAllAccountsImport'

const dateInputToday = () => {
  const d = new Date()
  const yyyy = d.getFullYear()
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const dd = String(d.getDate()).padStart(2, '0')
  return `${yyyy}-${mm}-${dd}`
}

const blankValue = '-'
const formatMoney = (value, decimals = 2) => (
  formatDisplayMoney(value, { digits: decimals, fallback: blankValue })
)
const formatShares = (value) => (
  value != null && Number.isFinite(Number(value)) ? Number(value).toFixed(4) : blankValue
)

const multiAccountSummaryText = (summary = {}) => {
  if (summary.holdings != null) {
    const cash = summary.cash > 0 ? ` including ${formatMoney(summary.cash)} cash` : ''
    return `${summary.holdings || 0} holdings, ${formatMoney(summary.account_value)}${cash}`
  }
  const activity = summary.account_activity
    ? `, ${summary.account_activity} account activity records`
    : ''
  return `${summary.transactions || 0} transactions, ${summary.buys || 0} buys, ${summary.sells || 0} sells, ${summary.dividends || 0} dividends${activity}`
}

// The importer's ticker rule (transaction_import.TICKER_RE).
const IMPORT_TICKER_RE = /^[A-Z][A-Z0-9.\-/]{0,10}$/

// Files whose rows need a ticker chosen per security before they import
// (app.py _INVESTMENT_TICKER_TABLES), by the preview's source_variant.
const INVESTMENT_TABLE_COPY = {
  fidelity_401k: {
    title: '401(k) plan history',
    intro: 'NetBenefits names each fund instead of giving its symbol, so enter the ticker each fund should import under. Leave a fund blank to skip it (for example a stable value fund or collective trust with no ticker): its trades, and the contributions and fees booked to it, are left out. Tickers and skips are remembered for this plan\'s next import.',
    itemLabel: 'Investment',
    tickerLabel: 'Ticker',
    noun: 'fund',
  },
  rbc: {
    title: 'US listings for RBC symbols',
    intro: 'This app keeps every amount in USD and prices holdings from Yahoo, so each RBC symbol imports under the US ticker for the same shares. Suggestions are checked against RBC\'s CAD price at the current USD/CAD rate. Correct any that are wrong, or leave one blank to skip that holding with its trades and dividends. Your choices are remembered for the next RBC import.',
    itemLabel: 'RBC symbol',
    tickerLabel: 'US ticker',
    noun: 'holding',
  },
}

const BROKER_FORMAT_KEY = 'portfolio_defaultBrokerImportFormat'

// The Export page ships holdings and transactions in one workbook. Only the
// filename is readable here, so this nudges rather than blocks.
const looksLikeAppExportFile = (file) => {
  const name = String(file?.name || '').toLowerCase()
  return name.includes('portfolio_with_transactions')
}

const readDefaultBrokerFormat = () => {
  try {
    const saved = localStorage.getItem(BROKER_FORMAT_KEY)
    return isPinnableFormat(saved) ? saved : NO_FORMAT
  } catch {
    return NO_FORMAT
  }
}

// Reaching for localStorage can itself throw when storage is blocked.
const preferenceStorage = () => {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

function FileUpload({ onFileSelect, accept, file }) {
  const inputRef = useRef()
  const [dragOver, setDragOver] = useState(false)

  const handleFileSelect = (e) => {
    const selectedFile = e.target.files?.[0]
    // Keep the native input empty after copying the File into React state.
    // Otherwise the browser will not fire another change event when a user
    // corrects an invalid upload by selecting a file at the same path/name.
    e.target.value = ''
    if (selectedFile) onFileSelect(selectedFile)
  }

  const handleDrop = (e) => {
    e.preventDefault()
    setDragOver(false)
    const f = e.dataTransfer.files[0]
    if (f) onFileSelect(f)
  }

  return (
    <div
      className={`file-drop ${dragOver ? 'drag-over' : ''}`}
      onClick={() => inputRef.current.click()}
      onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
      onDragLeave={() => setDragOver(false)}
      onDrop={handleDrop}
    >
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        style={{ display: 'none' }}
        onChange={handleFileSelect}
      />
      {file ? (
        <p className="filename">{file.name}</p>
      ) : (
        <>
          <p>Drag & drop your spreadsheet here</p>
          <p style={{ fontSize: '0.85rem' }}>or click to browse</p>
          {accept && (
            <p style={{ fontSize: '0.8rem', color: 'var(--text-dim-2)' }}>
              Accepts {accept.split(',').map((ext) => ext.trim()).filter(Boolean).join(', ')}
            </p>
          )}
        </>
      )}
    </div>
  )
}

function BrokerDestinationPicker({
  brokerSource,
  brokerLabel,
  destinations,
  destSelected,
  onToggle,
  onSelectAll,
  onSelectNone,
  accounts,
  accountMap,
  onAssignAccount,
  previewed,
  savedDestIds,
  onSaveDefaults,
  onClearDefaults,
  savingDefaults,
}) {
  const selectedCount = destinations.filter(profile => destSelected[String(profile.id)]).length
  const isSavedDefault = destSelectionMatchesSaved(destSelected, savedDestIds)

  if (!destinations.length) {
    return (
      <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
        No portfolios are set up to receive a {brokerLabel} import. Set Broker Source
        to {brokerLabel} on the Manage Portfolios page, or create a new portfolio
        after previewing the file.
      </div>
    )
  }

  return (
    <div className="form-group" style={{ marginBottom: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap', marginBottom: '0.4rem' }}>
        <label style={{ margin: 0 }}>{brokerLabel} accounts</label>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={onSelectAll}
          style={{ padding: '0.2rem 0.65rem', fontSize: '0.8rem' }}
        >
          Select all
        </button>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={onSelectNone}
          style={{ padding: '0.2rem 0.65rem', fontSize: '0.8rem' }}
        >
          Select none
        </button>
        <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem' }}>
          {selectedCount} selected
        </span>
        <span style={{ flex: 1 }} />
        <button
          type="button"
          className="btn btn-secondary"
          onClick={onSaveDefaults}
          disabled={savingDefaults || isSavedDefault}
          title={isSavedDefault
            ? 'These accounts are already your saved default'
            : 'Remember these accounts and pre-check them next time'}
          style={{ padding: '0.2rem 0.65rem', fontSize: '0.8rem' }}
        >
          {savingDefaults ? 'Saving…' : isSavedDefault ? '✓ Saved as default' : 'Save as default'}
        </button>
        {savedDestIds != null && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onClearDefaults}
            disabled={savingDefaults}
            title={`Go back to checking every ${brokerLabel}-tagged portfolio`}
            style={{ padding: '0.2rem 0.65rem', fontSize: '0.8rem' }}
          >
            Clear default
          </button>
        )}
      </div>
      <p style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginBottom: '0.75rem' }}>
        Choose which of your {brokerLabel} portfolios this file should update. Unchecked accounts are left alone.
        {savedDestIds != null
          ? ' Your saved default is pre-checked each time you open this page.'
          : ' Use Save as default to have these same accounts pre-checked next time.'}
      </p>
      <div style={{ border: '1px solid var(--p-333)', borderRadius: '6px', overflow: 'hidden' }}>
        {destinations.map((profile, index) => {
          const id = String(profile.id)
          const checked = Boolean(destSelected[id])
          const matched = fileAccountForProfile(accounts, accountMap, id)
          const summary = matched?.summary || {}
          return (
            <div
              key={id}
              style={{
                padding: '0.75rem 1rem',
                borderBottom: index === destinations.length - 1 ? 'none' : '1px solid var(--p-333)',
                opacity: checked ? 1 : 0.65,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', flexWrap: 'wrap' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer', flex: '1 1 220px', minWidth: 0 }}>
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={(e) => onToggle(id, e.target.checked)}
                  />
                  <span>
                    <span style={{ fontWeight: 600 }}>{profile.name}</span>
                    {!isBrokerSource(profile.broker_source, brokerSource) && (
                      <span style={{ color: 'var(--text-dim-2)', fontSize: '0.8rem' }}> (broker source not set)</span>
                    )}
                  </span>
                </label>
                {previewed && checked && (
                  <div style={{ flex: '1 1 280px', display: 'flex', alignItems: 'center', gap: '0.5rem', minWidth: 0 }}>
                    <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', whiteSpace: 'nowrap' }}>Import from</span>
                    <select
                      value={matched?.account_key || ''}
                      onChange={(e) => onAssignAccount(e.target.value, id)}
                      style={{ flex: 1, minWidth: '180px' }}
                    >
                      <option value="">No matching account in this file</option>
                      {(accounts || []).map(account => (
                        <option data-private="" key={account.account_key} value={account.account_key}>
                          {account.account_label}
                          {account.summary
                            ? ` · ${multiAccountSummaryText(account.summary)}`
                            : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
              {previewed && checked && matched && (
                <div style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginTop: '0.35rem', paddingLeft: '1.6rem' }}>
                  {multiAccountSummaryText(summary)}
                </div>
              )}
              {previewed && checked && !matched && (
                <div style={{ color: 'var(--p-ffb74d)', fontSize: '0.8rem', marginTop: '0.35rem', paddingLeft: '1.6rem' }}>
                  Pick an account from the file, or uncheck to skip this portfolio.
                </div>
              )}
              {matched?.match_reason === 'saved_mapping' && (
                <div style={{ color: 'var(--text-dim-2)', fontSize: '0.8rem', marginTop: '0.25rem', paddingLeft: '1.6rem' }}>
                  Matched from your last All-Accounts import.
                </div>
              )}
              {brokerSource === 'schwab' && summary.options > 0 && (
                <div style={{ color: 'var(--text-dim-2)', fontSize: '0.8rem', marginTop: '0.25rem', paddingLeft: '1.6rem' }}>
                  {summary.options} option position{summary.options === 1 ? '' : 's'} ({formatMoney(summary.options_value)})
                  are skipped, so Schwab's account total of {formatMoney(summary.reported_total)} counts them and this does not.
                </div>
              )}
              {previewed && checked && matched?.positions?.length > 0 && (
                <details style={{ marginTop: '0.5rem', paddingLeft: '1.6rem' }}>
                  <summary style={{ cursor: 'pointer', fontSize: '0.85rem', color: 'var(--accent-bright)' }}>
                    Show {summary.holdings} holdings
                  </summary>
                  <div style={{ maxHeight: '320px', overflow: 'auto', border: '1px solid var(--p-333)', borderRadius: '6px', marginTop: '0.5rem' }}>
                    <table className="data-table" style={{ fontSize: '0.8rem' }}>
                      <thead>
                        <tr>
                          <th>Ticker</th>
                          <th>Description</th>
                          <th style={{ textAlign: 'right' }}>Shares</th>
                          <th style={{ textAlign: 'right' }}>Cost/Share</th>
                          <th style={{ textAlign: 'right' }}>Price</th>
                          <th style={{ textAlign: 'right' }}>Mkt Value</th>
                          <th style={{ textAlign: 'right' }}>G/L</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(matched.positions || []).map((p, i) => (
                          <tr key={i}>
                            <td style={{ fontWeight: 600 }}>{p.ticker}</td>
                            <td style={{ maxWidth: '200px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.description}</td>
                            <td style={{ textAlign: 'right' }}>{formatShares(p.quantity)}</td>
                            <td style={{ textAlign: 'right' }}>{formatMoney(p.cost_per_share)}</td>
                            <td style={{ textAlign: 'right' }}>{formatMoney(p.current_price, 4)}</td>
                            <td style={{ textAlign: 'right' }}>{formatMoney(p.current_value)}</td>
                            <td style={{ textAlign: 'right', color: (p.gain_or_loss || 0) >= 0 ? 'var(--p-4caf50)' : 'var(--p-f44336)' }}>
                              {formatMoney(p.gain_or_loss || 0)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </details>
              )}
              {previewed && checked && matched?.transactions?.length > 0 && (
                <details style={{ marginTop: '0.5rem', paddingLeft: '1.6rem' }}>
                  <summary style={{ cursor: 'pointer', fontSize: '0.85rem', color: 'var(--accent-bright)' }}>
                    Show {summary.transactions || matched.transactions.length} transactions
                  </summary>
                  <div style={{ maxHeight: '320px', overflow: 'auto', border: '1px solid var(--p-333)', borderRadius: '6px', marginTop: '0.5rem' }}>
                    <table className="data-table" style={{ fontSize: '0.8rem' }}>
                      <thead>
                        <tr>
                          <th>Type</th>
                          <th>Date</th>
                          <th>Ticker</th>
                          <th style={{ textAlign: 'right' }}>Shares</th>
                          <th style={{ textAlign: 'right' }}>Amount</th>
                          <th>Notes</th>
                        </tr>
                      </thead>
                      <tbody>
                        {matched.transactions.slice(0, 100).map((transaction, i) => (
                          <tr key={i}>
                            <td style={{ fontWeight: 600 }}>{transaction.type}</td>
                            <td>{transaction.date}</td>
                            <td style={{ fontWeight: 600 }}>{transaction.ticker}</td>
                            <td style={{ textAlign: 'right' }}>{formatShares(transaction.shares)}</td>
                            <td style={{ textAlign: 'right' }}>
                              {transaction.dividend_amount != null
                                ? formatMoney(transaction.dividend_amount)
                                : transaction.shares != null && transaction.price_per_share != null
                                  ? formatMoney(transaction.shares * transaction.price_per_share)
                                  : blankValue}
                            </td>
                            <td style={{ maxWidth: '240px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                              {(transaction.notes || '').substring(0, 70)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </details>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function SnowballImportTypeSwitch({ format, onSelect }) {
  const options = [
    { value: 'snowball_holdings', label: 'Holdings' },
    { value: 'snowball_categories', label: 'Categories' },
    { value: 'snowball', label: 'Transactions' },
  ]
  return (
    <div
      className="alert alert-info"
      style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap', marginBottom: '1rem' }}
    >
      <strong>Snowball file:</strong>
      {options.map((item) => (
        <button
          key={item.value}
          type="button"
          className={`btn ${format === item.value ? 'btn-primary' : 'btn-secondary'}`}
          onClick={() => onSelect(item.value)}
          aria-pressed={format === item.value}
        >
          {item.label}
        </button>
      ))}
    </div>
  )
}

// One template, two formats: Excel first (the default), CSV beside it at the same size.
function TemplateFormatButtons({ label, onDownload, guideKind }) {
  return (
    <div>
      <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', alignItems: 'center' }}>
        <strong>{label}:</strong>
        <button className="btn btn-secondary" onClick={() => onDownload('xlsx')}>
          Excel (.xlsx) — default
        </button>
        <button className="btn btn-secondary" onClick={() => onDownload('csv')}>
          CSV (.csv)
        </button>
        <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem' }}>
          Pick either one; both formats import the same way.
        </span>
      </div>
      {guideKind && <TemplateColumnGuide kind={guideKind} />}
    </div>
  )
}

// The Excel template's Instructions tab, shown on the page: a CSV has room for
// the data only, so this is where CSV users find what each column means.
function TemplateColumnGuide({ kind }) {
  const [guide, setGuide] = useState(null)
  const [guideError, setGuideError] = useState(null)
  const [loadingGuide, setLoadingGuide] = useState(false)

  const load = async () => {
    if (guide || loadingGuide) return
    setLoadingGuide(true)
    setGuideError(null)
    try {
      const res = await fetch(`${API_BASE}/api/template/guide/${kind}`)
      const data = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(data.error || `Could not load the column guide (${res.status}).`)
      setGuide(data)
    } catch (e) {
      setGuideError(e.message)
    } finally {
      setLoadingGuide(false)
    }
  }

  return (
    <details
      style={{ marginTop: '0.6rem', fontSize: '0.85rem' }}
      onToggle={(e) => { if (e.currentTarget.open) load() }}
    >
      <summary style={{ cursor: 'pointer', color: 'var(--accent-bright)' }}>
        Column guide: what goes in each column (for the CSV, or any file you build yourself)
      </summary>
      <div style={{ marginTop: '0.5rem' }}>
        {loadingGuide && <span className="spinner" />}
        {guideError && <div className="alert alert-error">{guideError}</div>}
        {guide && (
          <>
            {guide.intro?.map((line) => (
              <p key={line} style={{ margin: '0 0 0.5rem' }}>{line}</p>
            ))}
            <div style={{ maxHeight: '360px', overflowY: 'auto' }}>
              <table className="data-table" style={{ fontSize: '0.8rem' }}>
                <thead>
                  <tr>{guide.headers.map((h) => <th key={h}>{h}</th>)}</tr>
                </thead>
                <tbody>
                  {guide.columns.map((col) => (
                    <tr key={col[guide.headers[0]]}>
                      {guide.headers.map((h, i) => (
                        <td key={h} style={i === 0 ? { whiteSpace: 'nowrap', fontWeight: 600 } : undefined}>{col[h]}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {guide.notes?.map((note) => (
              <p key={note} style={{ margin: '0.5rem 0 0', color: 'var(--text-dim-2)' }}>{note}</p>
            ))}
            <p style={{ margin: '0.5rem 0 0', color: 'var(--text-dim-2)' }}>
              Keep the header row as it is. The same guide is on the Excel template&apos;s Instructions tab.
            </p>
          </>
        )}
      </div>
    </details>
  )
}

const GENERIC_PREVIEW_ACTION = {
  new: { label: 'New', color: 'var(--green, #4caf50)' },
  update: { label: 'Update', color: 'var(--accent)' },
  unchanged: { label: 'No change', color: 'var(--text-dim-2)' },
}

const formatPreviewShares = (value) => (
  value === null || value === undefined ? '—' : Number(value).toLocaleString(undefined, { maximumFractionDigits: 6 })
)

// What a Generic Positions file will import, one table per portfolio.
function GenericPositionsPreview({ preview }) {
  const sheets = preview.sheets || []
  return (
    <div style={{ marginTop: '1rem' }}>
      {sheets.map((sheet, si) => {
        const s = sheet.summary
        const counts = s ? [
          `${s.rows} holding${s.rows === 1 ? '' : 's'} to import`,
          s.new ? `${s.new} new` : null,
          s.update ? `${s.update} updated` : null,
          s.unchanged ? `${s.unchanged} unchanged` : null,
          s.skipped ? `${s.skipped} row${s.skipped === 1 ? '' : 's'} skipped` : null,
        ].filter(Boolean).join(' · ') : null
        return (
          <div key={sheet.sheet ?? si} className="card" style={{ marginBottom: '0.75rem', padding: '0.75rem 1rem' }}>
            <div style={{ fontWeight: 600, marginBottom: '0.35rem' }}>
              {sheet.sheet ? `Tab "${sheet.sheet}" → ` : 'Into '}
              {sheet.profile_name}
              {sheet.creates_portfolio && (
                <span style={{ color: 'var(--text-dim-2)', fontWeight: 400 }}> (new portfolio, created on import)</span>
              )}
            </div>
            {sheet.error && <div className="alert alert-error" style={{ margin: '0.5rem 0' }}>{sheet.error}</div>}
            {counts && <div style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginBottom: '0.5rem' }}>{counts}</div>}
            {s?.duplicates?.length > 0 && (
              <div className="alert alert-warning" style={{ margin: '0.5rem 0' }}>
                Listed more than once: <strong>{s.duplicates.join(', ')}</strong>. The import will stop until each ticker is on one row, so combine them (add the shares together) first.
              </div>
            )}
            {s && s.current_holdings > 0 && (
              <div style={{ color: 'var(--text-dim-2)', fontSize: '0.8rem', marginBottom: '0.5rem' }}>
                Holdings already in this portfolio but not in the file stay as they are.
              </div>
            )}
            {sheet.rows.length > 0 && (
              <div style={{ maxHeight: '320px', overflowY: 'auto' }}>
                <table className="data-table" style={{ fontSize: '0.8rem' }}>
                  <thead>
                    <tr>
                      <th>Ticker</th>
                      <th style={{ textAlign: 'right' }}>Shares in file</th>
                      <th style={{ textAlign: 'right' }}>Shares now</th>
                      <th style={{ textAlign: 'right' }}>Price paid</th>
                      <th>Category</th>
                      <th>Change</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sheet.rows.map((r) => {
                      const action = GENERIC_PREVIEW_ACTION[r.action] || GENERIC_PREVIEW_ACTION.update
                      return (
                        <tr key={`${r.row}-${r.ticker}`}>
                          <td title={r.description || undefined}><strong>{r.ticker}</strong></td>
                          <td style={{ textAlign: 'right' }}>{formatPreviewShares(r.shares)}</td>
                          <td style={{ textAlign: 'right' }}>{formatPreviewShares(r.current_shares)}</td>
                          <td style={{ textAlign: 'right' }}>{r.price_paid === null ? 'market price' : formatMoney(r.price_paid)}</td>
                          <td>{r.category || '—'}</td>
                          <td style={{ color: action.color }}>{action.label}{r.duplicate ? ' (repeat)' : ''}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
            {sheet.skipped.length > 0 && (
              <details style={{ marginTop: '0.5rem', fontSize: '0.85rem' }}>
                <summary style={{ cursor: 'pointer' }}>{sheet.skipped.length} row{sheet.skipped.length === 1 ? '' : 's'} will be skipped</summary>
                <ul style={{ margin: '0.35rem 0 0', paddingLeft: '1.25rem' }}>
                  {sheet.skipped.map((k) => (
                    <li key={k.row}>Row {k.row}{k.ticker ? ` (${k.ticker})` : ''}: {k.reason}</li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        )
      })}
      <div style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem' }}>
        Nothing has been imported yet. Prices, dividends and descriptions left blank are filled from market data when you import.
      </div>
    </div>
  )
}

function GenericImportTypeSwitch({ activeType, onPositions, onTransactions, onCombined }) {
  return (
    <div
      className="alert alert-info"
      style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap', marginBottom: '1rem' }}
    >
      <strong>Choose what you are importing:</strong>
      <button
        type="button"
        className={`btn ${activeType === 'positions' ? 'btn-primary' : 'btn-secondary'}`}
        onClick={onPositions}
        aria-pressed={activeType === 'positions'}
      >
        Positions
      </button>
      <button
        type="button"
        className={`btn ${activeType === 'transactions' ? 'btn-primary' : 'btn-secondary'}`}
        onClick={onTransactions}
        aria-pressed={activeType === 'transactions'}
      >
        Transactions
      </button>
      <button
        type="button"
        className={`btn ${activeType === 'combined' ? 'btn-primary' : 'btn-secondary'}`}
        onClick={onCombined}
        aria-pressed={activeType === 'combined'}
        title="One workbook that holds both a portfolio sheet and a Transactions sheet"
      >
        Positions + Transactions
      </button>
    </div>
  )
}

const PORTFOLIO_EXPORT_SCOPES = [
  { value: 'both', label: 'Both', hint: 'Holdings first, then transaction history' },
  { value: 'positions', label: 'Positions only', hint: 'Import the portfolio sheets, skip Transactions' },
  { value: 'transactions', label: 'Transactions only', hint: 'Import the Transactions sheet, leave holdings alone' },
]

function PortfolioExportScopeSwitch({ scope, onSelect }) {
  const active = PORTFOLIO_EXPORT_SCOPES.find((item) => item.value === scope)
  return (
    <div style={{ marginBottom: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
        <strong>Import from this workbook:</strong>
        {PORTFOLIO_EXPORT_SCOPES.map((item) => (
          <button
            key={item.value}
            type="button"
            className={`btn ${scope === item.value ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => onSelect(item.value)}
            aria-pressed={scope === item.value}
            title={item.hint}
          >
            {item.label}
          </button>
        ))}
      </div>
      <p style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', margin: '0.5rem 0 0' }}>
        {active?.hint}
        {scope !== 'both' && ' — the same file can be run again with the other scope.'}
      </p>
    </div>
  )
}

export default function Import() {
  const pf = useProfileFetch()
  const {
    isRefreshing: marketRefreshing,
    waitForMarketRefresh,
    runMarketRefresh,
    message: refreshMessage,
  } = useMarketRefresh()
  const { selection, profiles, profileId, isAggregate, refreshProfiles, currentProfileName } = useProfile()
  const [activeTab, setActiveTab] = useState('txnHistory')
  const [file, setFile] = useState(null)
  const [sheetName, setSheetName] = useState('All Accounts')
  const [loading, setLoading] = useState(false)
  const [waitingForRefresh, setWaitingForRefresh] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [multiSheet, setMultiSheet] = useState(false)
  const [navSnapshotDate, setNavSnapshotDate] = useState(dateInputToday)

  const [hasData, setHasData] = useState(false)
  const [hasPositions, setHasPositions] = useState(false)

  // Owner-format additional imports
  const [importWeekly, setImportWeekly] = useState(true)
  const [importMonthly, setImportMonthly] = useState(true)
  const [importMonthlyTickers, setImportMonthlyTickers] = useState(true)
  const [asTransactions, setAsTransactions] = useState(false)
  // Generic Positions preview: what the file would import, read without writing.
  const [genericPreview, setGenericPreview] = useState(null)
  const [genericPreviewLoading, setGenericPreviewLoading] = useState(false)
  // Broker Import with "Generic" chosen as the broker: Positions uses the generic
  // positions upload, Transactions uses the Generic Transactions format.
  const [brokerGeneric, setBrokerGeneric] = useState(false)

  // Transaction History tab state
  const [txnFormat, setTxnFormat] = useState(readDefaultBrokerFormat)
  const [defaultTxnFormat, setDefaultTxnFormat] = useState(readDefaultBrokerFormat)
  const [txnFile, setTxnFile] = useState(null)
  const [txnPreview, setTxnPreview] = useState(null)
  const [txnPreviewLoading, setTxnPreviewLoading] = useState(false)
  // Preview rows (by index) the user chose to import in post-split shares.
  // Empty by default: a split warning never converts anything on its own.
  const [splitConvert, setSplitConvert] = useState({})
  // Security key -> ticker for files whose rows need a ticker chosen per
  // security: a NetBenefits 401(k) history names funds, and RBC Direct
  // Investing gives Toronto symbols that import under their US listings.
  // Filled from the preview, editable before import.
  const [investmentTickers, setInvestmentTickers] = useState({})
  const [txnImporting, setTxnImporting] = useState(false)
  const [txnNavOnly, setTxnNavOnly] = useState(false)
  // The account ending the user types to import a file whose broker account
  // belongs to another portfolio. A checkbox was too easy to tick by mistake.
  const [txnConfirmAccount, setTxnConfirmAccount] = useState('')
  // Account key -> portfolio id (or 'new' / 'skip') for multi-account files
  const [txnAccountMap, setTxnAccountMap] = useState({})
  // Portfolio id -> whether this All-Accounts import should write to it
  const [txnDestSelected, setTxnDestSelected] = useState({})
  const [savedDestIdsByBroker, setSavedDestIdsByBroker] = useState({})
  const [savedDestLoaded, setSavedDestLoaded] = useState(false)
  const [savingDestDefaults, setSavingDestDefaults] = useState(false)
  const [workflowStep, setWorkflowStep] = useState(() => workflowStepForFormat(readDefaultBrokerFormat(), 'positions'))
  const [txnOrderAck, setTxnOrderAck] = useState(false)
  const [exportScope, setExportScope] = useState('both')
  const [completedSteps, setCompletedSteps] = useState({})
  const [autoAdvanceWorkflow, setAutoAdvanceWorkflow] = useState(
    () => readAutoAdvancePreference(preferenceStorage())
  )
  const [lastImportKind, setLastImportKind] = useState('')
  // Moving to the next step from below the import panel (a Next button, or
  // auto-advance after an import) swaps or hides that panel, so the page
  // shrinks and whatever sat under it — the Database Backups card — slid up
  // to where the user was looking. The step that opens is scrolled into view
  // once it has drawn.
  const workflowStepsRef = useRef(null)
  const refreshStepRef = useRef(null)
  const pendingStepScrollRef = useRef(null)
  // Holdings the last positions import kept at their existing share count, with
  // what it takes to re-send that file at the broker's count instead.
  const [preservedQuantity, setPreservedQuantity] = useState(null)
  const [acceptingBrokerCount, setAcceptingBrokerCount] = useState(false)

  // Backup / restore state
  const [backups, setBackups] = useState([])

  // Cost-basis repair state
  const [basisReport, setBasisReport] = useState(null)
  const [basisChecking, setBasisChecking] = useState(false)
  const [basisRepairing, setBasisRepairing] = useState(false)
  const [basisResult, setBasisResult] = useState(null)
  const [basisError, setBasisError] = useState(null)

  // Watchlist import state
  const [wlFile, setWlFile] = useState(null)
  const [wlReplace, setWlReplace] = useState(false)
  const [wlLoading, setWlLoading] = useState(false)
  const [wlResult, setWlResult] = useState(null)
  const [wlError, setWlError] = useState(null)

  const loadBackups = useCallback((shouldApply) => {
    pf('/api/import/backups')
      .then(r => r.json())
      .then(d => {
        if (!shouldApply || shouldApply()) setBackups(d.backups || [])
      })
      .catch(() => {})
  }, [pf])

  const loadDataStats = useCallback(async (shouldApply) => {
    try {
      const response = await pf('/api/data/stats')
      if (!response.ok) return null
      const data = await response.json()
      if (!shouldApply || shouldApply()) {
        setHasData(data.holdings > 0)
        setHasPositions((data.active_holdings ?? data.dividends) > 0)
      }
      return data
    } catch {
      return null
    }
  }, [pf])

  const checkCostBasis = async () => {
    setBasisChecking(true)
    setBasisError(null)
    setBasisResult(null)
    try {
      const res = await pf('/api/transactions/cost-basis-report')
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || 'Could not check cost basis.')
      setBasisReport(data)
    } catch (e) {
      setBasisError(e.message)
    } finally {
      setBasisChecking(false)
    }
  }

  const repairCostBasis = async () => {
    if (!window.confirm(
      'Recalculate realized gains?\n\n' +
      'This rebuilds the gain or loss on every past sale from your transaction ' +
      'history, applying the recovered cost basis.\n\n' +
      'Expect some totals to go DOWN. Sales that were reporting their whole ' +
      'proceeds as profit were wrong, and where the basis cannot be recovered ' +
      'at all the gain becomes blank rather than a made-up number.\n\n' +
      'Only the recorded gain is rewritten — shares, prices and holdings are ' +
      'untouched, and a database backup is taken first.'
    )) return
    setBasisRepairing(true)
    setBasisError(null)
    setBasisResult(null)
    try {
      const res = await pf('/api/transactions/repair-cost-basis', { method: 'POST' })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || 'Repair failed.')
      setBasisResult(data)
      setBasisReport(null)
      loadBackups()
    } catch (e) {
      setBasisError(e.message)
    } finally {
      setBasisRepairing(false)
    }
  }

  useEffect(() => {
    let cancelled = false
    queueMicrotask(() => {
      if (cancelled) return
      setHasData(false)
      setHasPositions(false)
      setCompletedSteps({})
      setLastImportKind('')
      setTxnOrderAck(false)
      setTxnFile(null)
      setTxnPreview(null)
      setTxnAccountMap({})
      setTxnDestSelected({})
      setTxnNavOnly(false)
      setResult(null)
      setError(null)
      setBackups([])
      loadDataStats(() => !cancelled)
      loadBackups(() => !cancelled)
    })
    return () => { cancelled = true }
  }, [selection, loadBackups, loadDataStats])

  // Owner can hold a single account in older databases. Only treat it as a
  // rollup when other portfolios actually feed it, regardless of its name.
  const ownerSourceCount = useMemo(
    () => profiles.filter(p => Number(p.id) !== 1 && p.include_in_owner).length,
    [profiles],
  )
  const currentProfile = useMemo(
    () => profiles.find(p => Number(p.id) === Number(profileId)) || null,
    [profiles, profileId],
  )
  const isRollupTarget = isRollupImportTarget({
    profile: currentProfile,
    ownerSourceCount,
    isAggregate,
  })

  const workflow = useMemo(() => describeWorkflow(txnFormat), [txnFormat])
  const txnIsMultiTransactionFormat = MULTI_ACCOUNT_FORMATS.has(txnFormat) && workflow.role === 'transactions'
  const txnIsMultiPositions = txnPreview?.format_type === 'positions_multi'
  const txnIsMultiTransactions = txnPreview?.format_type === 'transactions_multi'
  const txnIsMultiAccount = txnIsMultiPositions || txnIsMultiTransactions
  const multiAccountBrokerSource = workflow.brokerId || 'schwab'
  const multiAccountBrokerLabel = brokerById(multiAccountBrokerSource)?.label || 'Broker'
  const savedDestIds = savedDestIdsByBroker[multiAccountBrokerSource] ?? null
  const brokerDestinations = useMemo(
    () => brokerImportDestinations(
      txnIsMultiAccount ? (txnPreview.profile_choices || []) : profiles,
      multiAccountBrokerSource,
    ),
    [txnIsMultiAccount, txnPreview, profiles, multiAccountBrokerSource],
  )
  const txnMappedAccounts = txnIsMultiAccount
    ? (txnPreview.accounts || []).filter(a => (txnAccountMap[a.account_key] ?? '') !== 'skip'
        && (txnAccountMap[a.account_key] ?? '') !== '')
    : []
  const txnLeftoverAccounts = txnIsMultiAccount
    ? leftoverFileAccounts(txnPreview.accounts, txnAccountMap)
    : []

  // Saved destination default. Loaded once; the seeding effect below waits for
  // it, otherwise it would seed the broker-source default first and the saved
  // picks would never get a chance to apply.
  useEffect(() => {
    let cancelled = false
    fetch(`${API_BASE}/api/settings`)
      .then(r => r.json())
      .then((all) => {
        if (cancelled) return
        setSavedDestIdsByBroker({
          schwab: parseSavedDestinationIds(all?.[defaultDestinationsKeyForBroker('schwab')]),
          fidelity: parseSavedDestinationIds(all?.[defaultDestinationsKeyForBroker('fidelity')]),
          shear_group: parseSavedDestinationIds(all?.[defaultDestinationsKeyForBroker('shear_group')]),
        })
      })
      .catch(() => {})
      .finally(() => { if (!cancelled) setSavedDestLoaded(true) })
    return () => { cancelled = true }
  }, [])

  useEffect(() => {
    if (!MULTI_ACCOUNT_FORMATS.has(txnFormat) || !savedDestLoaded) return undefined
    let cancelled = false
    const destinations = brokerImportDestinations(profiles, multiAccountBrokerSource)
    queueMicrotask(() => {
      if (cancelled) return
      setTxnDestSelected((prev) => (
        Object.keys(prev).length
          ? mergeBrokerDestSelection(prev, destinations, multiAccountBrokerSource)
          : (savedBrokerDestSelection(destinations, savedDestIds)
            || defaultBrokerDestSelection(destinations, multiAccountBrokerSource))
      ))
    })
    return () => { cancelled = true }
  }, [txnFormat, profiles, savedDestLoaded, savedDestIds, multiAccountBrokerSource])

  const saveDestDefaults = async () => {
    const payload = serializeDestinationIds(txnDestSelected)
    setSavingDestDefaults(true)
    try {
      const res = await fetch(`${API_BASE}/api/settings`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ [defaultDestinationsKeyForBroker(multiAccountBrokerSource)]: payload }),
      })
      if (res.ok) {
        setSavedDestIdsByBroker(prev => ({
          ...prev,
          [multiAccountBrokerSource]: parseSavedDestinationIds(payload),
        }))
      }
    } finally {
      setSavingDestDefaults(false)
    }
  }

  const clearDestDefaults = async () => {
    setSavingDestDefaults(true)
    try {
      const res = await fetch(`${API_BASE}/api/settings`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ [defaultDestinationsKeyForBroker(multiAccountBrokerSource)]: '' }),
      })
      if (res.ok) {
        setSavedDestIdsByBroker(prev => ({ ...prev, [multiAccountBrokerSource]: null }))
      }
    } finally {
      setSavingDestDefaults(false)
    }
  }

  const txnHasRows = txnPreview
    ? (txnIsMultiAccount
        ? txnMappedAccounts.length > 0
        : txnPreview.format_type === 'combined_export'
        // Each scope needs rows on its own side of the workbook to be worth running.
        ? (exportScope === 'positions'
            ? (txnPreview.summary?.holdings || 0) > 0
            : exportScope === 'transactions'
            ? (txnPreview.summary?.transactions || 0) > 0
            : ((txnPreview.summary?.holdings || 0) > 0 || (txnPreview.summary?.transactions || 0) > 0))
        : txnPreview.format_type === 'categories'
        ? (txnPreview.summary?.categories || 0) > 0
        : txnPreview.format_type === 'positions'
        ? txnPreview.positions.length > 0
        : txnPreview.transactions.length > 0)
    : false
  const txnAccountMismatch = Boolean(txnPreview?.account_match && txnPreview.account_match.matched === false)
  // A broker-account mismatch (broker_accounts.py) can be confirmed; a name mismatch cannot.
  const txnBrokerAccountMismatch = txnAccountMismatch && Boolean(txnPreview?.account_match?.overridable)
  const txnAccountConfirmed = txnBrokerAccountMismatch
    && txnConfirmAccount.trim().replace(/^\.+/, '') === String(txnPreview?.broker_account?.ref || '')
  const txnAccountBlocked = txnAccountMismatch && !txnAccountConfirmed
  const currentProfileRecordId = currentProfile?.id ?? null
  const currentProfileBrokerSource = currentProfile?.broker_source || ''
  const txnNeedsPositionsAck = needsPositionsSnapshotFirst(txnFormat) && !hasPositions && !txnIsMultiTransactionFormat
  const txnPlanTable = INVESTMENT_TABLE_COPY[txnPreview?.source_variant] || null
  const txnPlanInvestments = txnPlanTable ? (txnPreview.investments || []) : []
  const txnPlanNoun = txnPlanTable?.noun || 'fund'
  // A blank ticker skips that security; only a mistyped one, or skipping them all, blocks the import.
  const planTicker = (item) => (investmentTickers[item.key] || '').trim().toUpperCase()
  const txnPlanSkipped = txnPlanInvestments.filter((item) => !planTicker(item))
  const txnPlanTickersInvalid = txnPlanInvestments.some(
    (item) => planTicker(item) && !IMPORT_TICKER_RE.test(planTicker(item)),
  )
  const txnPlanAllSkipped = txnPlanInvestments.length > 0 && txnPlanSkipped.length === txnPlanInvestments.length
  const txnPlanTickersMissing = txnPlanTickersInvalid || txnPlanAllSkipped
  const txnImportBlocked = (txnNeedsPositionsAck && !txnOrderAck) || txnPlanTickersMissing

  const setPlanInvestmentTicker = (item, value) => {
    const ticker = value.toUpperCase()
    setInvestmentTickers((prev) => ({ ...prev, [item.key]: ticker }))
    // Show the entered ticker in the preview rows straight away; the import
    // applies the same mapping on the server.
    const retag = (rows) => rows && rows.map((row) => (
      row._investment_key === item.key ? { ...row, ticker: ticker.trim() || null } : row
    ))
    setTxnPreview((prev) => prev && ({
      ...prev,
      transactions: retag(prev.transactions),
      positions: retag(prev.positions),
    }))
  }

  const resetState = () => {
    setFile(null)
    setResult(null)
    setError(null)
  }

  const applyTxnFormat = useCallback((nextFormat, nextStep, { preserveFeedback = false, keepGeneric = false } = {}) => {
    setBrokerGeneric(keepGeneric)
    setTxnFormat(nextFormat)
    setTxnPreview(null)
    setTxnAccountMap({})
    setTxnDestSelected({})
    setTxnFile(null)
    setTxnNavOnly(false)
    if (!preserveFeedback) {
      setResult(null)
      setError(null)
      setLastImportKind('')
    }
    setTxnOrderAck(false)
    if (nextStep) setWorkflowStep(nextStep)
    else setWorkflowStep((current) => workflowStepForFormat(nextFormat, current))
  }, [])

  useEffect(() => {
    if (!isRollupTarget && currentProfileRecordId == null) return undefined
    let cancelled = false
    const nextFormat = formatForAccountSelection({
      brokerSource: currentProfileBrokerSource,
      fallbackFormat: defaultTxnFormat,
      isRollup: isRollupTarget,
    })
    queueMicrotask(() => {
      if (!cancelled) {
        applyTxnFormat(nextFormat, workflowStepForFormat(nextFormat, 'positions'))
      }
    })
    return () => { cancelled = true }
  }, [
    applyTxnFormat,
    currentProfileBrokerSource,
    currentProfileRecordId,
    defaultTxnFormat,
    isRollupTarget,
    selection,
  ])

  const handleTabChange = (tab) => {
    setActiveTab(tab)
    resetState()
    setTxnFile(null)
    setTxnPreview(null)
    setTxnAccountMap({})
    setTxnNavOnly(false)
    if (tab === 'txnHistory') {
      setWorkflowStep(workflowStepForFormat(txnFormat, 'positions'))
    }
  }

  const scrollWorkflowStepIntoView = useCallback((step) => {
    const target = step === 'refresh' ? refreshStepRef.current : workflowStepsRef.current
    if (!target) return
    const { top, bottom } = target.getBoundingClientRect()
    const headerHeight = parseFloat(
      getComputedStyle(document.documentElement).getPropertyValue('--app-header-height'),
    ) || 0
    if (top >= headerHeight && bottom <= window.innerHeight) return
    target.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [])

  useEffect(() => {
    const requested = pendingStepScrollRef.current
    pendingStepScrollRef.current = null
    if (requested && requested === workflowStep) scrollWorkflowStepIntoView(requested)
  }, [workflowStep, scrollWorkflowStepIntoView])

  const selectWorkflowStep = (step, { preserveFeedback = false, scrollIntoView = false } = {}) => {
    if (scrollIntoView) {
      if (step === workflowStep) scrollWorkflowStepIntoView(step)
      else pendingStepScrollRef.current = step
    }
    setWorkflowStep(step)
    if (!preserveFeedback) {
      setResult(null)
      setError(null)
      setLastImportKind('')
    }
    if (step === 'refresh') return
    if (brokerGeneric) {
      applyTxnFormat(step === 'transactions' ? 'generic_transactions' : NO_FORMAT, step, { preserveFeedback, keepGeneric: true })
      return
    }
    if (workflow.brokerId) {
      applyTxnFormat(formatForWorkflow({
        brokerId: workflow.brokerId,
        role: step,
        schwabAllAccounts: workflow.schwabAllAccounts,
      }), step, { preserveFeedback })
      return
    }
    const brokerId = brokerIdFromSource(currentProfile?.broker_source)
    if (brokerId) {
      applyTxnFormat(formatForWorkflow({ brokerId, role: step }), step, { preserveFeedback })
    }
  }

  const selectImportBroker = (brokerId) => {
    const role = workflowStep === 'transactions' ? 'transactions' : 'positions'
    if (brokerId === GENERIC_BROKER_ID) {
      applyTxnFormat(role === 'transactions' ? 'generic_transactions' : NO_FORMAT, role, { keepGeneric: true })
      return
    }
    applyTxnFormat(formatForWorkflow({
      brokerId,
      role,
      schwabAllAccounts: isRollupTarget || workflow.schwabAllAccounts,
    }), role)
  }

  const selectBrokerScope = (allAccounts) => {
    const role = workflowStep === 'transactions' ? 'transactions' : 'positions'
    applyTxnFormat(formatForWorkflow({
      brokerId: workflow.brokerId,
      role,
      schwabAllAccounts: allAccounts,
    }), role)
  }

  const selectAllAccounts = (brokerId) => {
    setActiveTab('txnHistory')
    applyTxnFormat(formatForWorkflow({
      brokerId,
      role: 'positions',
      schwabAllAccounts: true,
    }), 'positions')
  }

  const maybeAutodetectSchwabAllAccounts = (file) => {
    if (file && shouldAutodetectSchwabAllAccounts(file.name, txnFormat)) {
      applyTxnFormat('schwab_all_accounts', 'positions')
      // applyTxnFormat clears the previous upload; keep the file that triggered
      // autodetection so the user can preview it without selecting it twice.
      setTxnFile(file)
    }
  }

  const handleToggleBrokerDest = (profileId, checked) => {
    const nextSelected = { ...txnDestSelected, [String(profileId)]: checked }
    setTxnDestSelected(nextSelected)
    if (txnIsMultiAccount) {
      setTxnAccountMap(applyBrokerDestSelection(nextSelected, txnPreview.accounts, txnAccountMap))
    }
  }

  const handleSelectAllBrokerDest = () => {
    const nextSelected = Object.fromEntries(brokerDestinations.map(profile => [String(profile.id), true]))
    setTxnDestSelected(nextSelected)
    if (txnIsMultiAccount) {
      setTxnAccountMap(applyBrokerDestSelection(nextSelected, txnPreview.accounts, txnAccountMap))
    }
  }

  const handleSelectNoneBrokerDest = () => {
    const nextSelected = Object.fromEntries(brokerDestinations.map(profile => [String(profile.id), false]))
    setTxnDestSelected(nextSelected)
    if (txnIsMultiAccount) {
      setTxnAccountMap(applyBrokerDestSelection(nextSelected, txnPreview.accounts, txnAccountMap))
    }
  }

  const handleAssignBrokerAccount = (accountKey, profileId) => {
    setTxnDestSelected(prev => ({ ...prev, [String(profileId)]: true }))
    setTxnAccountMap(prev => assignFileAccountToProfile(prev, accountKey, profileId))
  }

  const handleLeftoverAccountChange = (accountKey, value) => {
    if (value === 'new') {
      setTxnAccountMap(prev => ({ ...prev, [accountKey]: 'new' }))
      return
    }
    if (!value) {
      setTxnAccountMap(prev => ({ ...prev, [accountKey]: '' }))
      return
    }
    setTxnDestSelected(prev => ({ ...prev, [String(value)]: true }))
    setTxnAccountMap(prev => assignFileAccountToProfile(prev, accountKey, value))
  }

  const handleGenericTransactionsTab = () => {
    handleTabChange('txnHistory')
    applyTxnFormat('generic_transactions', 'transactions')
  }

  const handleAppExportTab = (scope = 'both') => {
    handleTabChange('txnHistory')
    applyTxnFormat('portfolio_export', 'positions')
    setExportScope(scope)
  }

  const handleSnowballTab = () => {
    handleTabChange('txnHistory')
    if (!isSnowballFormat(txnFormat)) applyTxnFormat('snowball_holdings', 'migration')
  }

  const handleBrokerageImportTab = () => {
    handleTabChange('txnHistory')
    if (brokerGeneric) return
    if (txnFormat === 'generic_transactions' || txnFormat === 'portfolio_export' || isSnowballFormat(txnFormat)) {
      const fallback = defaultTxnFormat || formatForWorkflow({
        brokerId: brokerIdFromSource(currentProfile?.broker_source) || 'schwab',
        role: 'positions',
      })
      applyTxnFormat(fallback, 'positions')
    }
  }

  const changeAutoAdvanceWorkflow = (enabled) => {
    setAutoAdvanceWorkflow(enabled)
    writeAutoAdvancePreference(preferenceStorage(), enabled)
  }

  const pinDefaultTxnFormat = () => {
    try {
      localStorage.setItem(BROKER_FORMAT_KEY, txnFormat)
    } catch {
      // A blocked localStorage only costs the preference, not the import.
    }
    setDefaultTxnFormat(txnFormat)
  }

  const uploadFile = async (endpoint, extraFields = {}) => {
    if (!file) return
    setLoading(true)
    setResult(null)
    setError(null)

    const formData = new FormData()
    formData.append('file', file)
    for (const [k, v] of Object.entries(extraFields)) {
      formData.append(k, v)
    }

    const res = await pf(endpoint, { method: 'POST', body: formData })
    const data = await res.json()
    if (!res.ok) throw new Error(data.error || 'Import failed')
    return data
  }

  const waitForRefreshBeforeImport = async () => {
    if (marketRefreshing) setWaitingForRefresh(true)
    try {
      await waitForMarketRefresh()
    } finally {
      setWaitingForRefresh(false)
    }
  }

  // Re-send the positions file the last import read, taking the broker's share
  // count for the chosen holdings where that import kept the existing one.
  const acceptBrokerCount = async (items) => {
    if (!preservedQuantity || !items.length) return
    setAcceptingBrokerCount(true)
    setError(null)
    const formData = new FormData()
    formData.append('file', preservedQuantity.file)
    formData.append('format', preservedQuantity.format)
    formData.append('nav_date', preservedQuantity.navDate)
    Object.entries(brokerCountRetryFields(items, preservedQuantity.appliedAccountMap))
      .forEach(([key, value]) => formData.append(key, value))
    try {
      await waitForRefreshBeforeImport()
      const res = await pf(`/api/import/transactions`, { method: 'POST', body: formData })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || 'Import failed')
      const taken = new Set(items.map((item) => `${item.profile_id}:${item.ticker}`))
      const remaining = preservedQuantity.items.filter(
        (item) => !taken.has(`${item.profile_id}:${item.ticker}`),
      )
      setPreservedQuantity(remaining.length ? { ...preservedQuantity, items: remaining } : null)
      const names = items.map((item) => (
        preservedQuantity.appliedAccountMap ? `${item.ticker} (${item.profile_name})` : item.ticker
      ))
      setResult((prev) => [
        ...(prev || []),
        `Took the broker's share count for ${names.join(', ')}.`,
      ])
      clearAllDashboardCache()
      await loadDataStats()
      loadBackups()
    } catch (e) {
      setError(e.message)
    } finally {
      setAcceptingBrokerCount(false)
    }
  }

  const handleOwnerImport = async () => {
    setLoading(true)
    setResult(null)
    setError(null)

    const results = []

    try {
      await waitForRefreshBeforeImport()
      // Main import
      const extraFields = multiSheet ? { multi_sheet: 'true' } : { sheet_name: sheetName }
      extraFields.nav_date = navSnapshotDate
      if (asTransactions) extraFields.as_transactions = 'true'
      const main = await uploadFile(`/api/import/excel`, extraFields)
      results.push(main.message)
      if (main.details) {
        main.details.forEach(d => results.push(`  ${d.profile_name}: ${d.message}`))
        refreshProfiles()
      }

      // Additional imports from the same file
      if (importWeekly) {
        try {
          const w = await uploadFile(`/api/import/weekly-payouts`)
          results.push(w.message)
        } catch (e) {
          results.push(`Weekly payouts: ${e.message}`)
        }
      }
      if (importMonthly) {
        try {
          const m = await uploadFile(`/api/import/monthly-payouts`)
          results.push(m.message)
        } catch (e) {
          results.push(`Monthly payouts: ${e.message}`)
        }
      }
      if (importMonthlyTickers) {
        try {
          const mt = await uploadFile(`/api/import/monthly-payout-tickers`)
          results.push(mt.message)
        } catch (e) {
          results.push(`Monthly tickers: ${e.message}`)
        }
      }

      setResult(results)
      clearAllDashboardCache()
      await loadDataStats()
      loadBackups()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  // The Generic Positions upload: its own tab, and step 1 of Broker Import when
  // "Generic" is the chosen broker.
  const renderGenericPositionsPanel = ({ inBrokerWorkflow }) => (
        <>
          <p style={{ color: 'var(--text-dim-2)', marginBottom: '1rem' }}>
            Upload an Excel or CSV file with at minimum <strong>Ticker</strong> and <strong>Shares</strong> columns.
            Optional columns: Price Paid, Dividend, Frequency, Ex-Div Date, DRIP.
            Market data will be enriched automatically via Yahoo Finance.{' '}
            {inBrokerWorkflow
              ? <>This imports into <strong>{currentProfileName || 'the selected portfolio'}</strong>. Use the Excel template&apos;s first tab, or the CSV template.</>
              : 'The Excel template includes up to 12 portfolio tabs and an Instructions tab; the CSV template holds one portfolio.'}
          </p>

          <div style={{ marginBottom: '0.75rem' }}>
            <TemplateFormatButtons label="Download holdings template" onDownload={handleDownloadTemplate} guideKind="positions" />
          </div>

          <FileUpload
            onFileSelect={setFile}
            accept=".xlsx,.xlsm,.xls,.csv"
            file={file}
          />
          {snapshotDateControl}

          <div style={{ marginTop: '1rem' }}>
            {!inBrokerWorkflow && (
            <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer', marginBottom: '1rem' }}>
              <input
                type="checkbox"
                checked={multiSheet}
                onChange={(e) => setMultiSheet(e.target.checked)}
              />
              <strong>Import all tabs as separate portfolios</strong>
              <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginLeft: '0.5rem' }}>
                (each filled tab creates a portfolio named after the tab)
              </span>
            </label>
            )}

            {hasData && (
              <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
                Merge mode: existing holdings will be updated with spreadsheet values. New tickers will be added. App-only fields are preserved unless the spreadsheet provides them.
              </div>
            )}

            <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer', marginBottom: '1rem' }}>
              <input
                type="checkbox"
                checked={asTransactions}
                onChange={(e) => setAsTransactions(e.target.checked)}
              />
              <strong>Import rows as transactions</strong>
              <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginLeft: '0.5rem' }}>
                (compares imported shares to current position — creates a BUY or SELL transaction for the difference)
              </span>
            </label>

            <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', alignItems: 'center' }}>
              <button
                className="btn btn-secondary"
                onClick={handleGenericPreview}
                disabled={!file || genericPreviewLoading || loading}
              >
                {genericPreviewLoading ? <><span className="spinner" /> Reading file...</> : 'Preview'}
              </button>
              <button
                className="btn btn-primary"
                onClick={handleGenericImport}
                disabled={!file || loading || marketRefreshing || waitingForRefresh}
              >
                {waitingForRefresh || marketRefreshing
                  ? <><span className="spinner" /> Waiting for price refresh...</>
                  : loading
                    ? <><span className="spinner" /> Importing...</>
                    : genericMulti
                      ? 'Import File (each tab to its own portfolio)'
                      : `Import File into ${currentProfileName || 'this portfolio'}${hasData ? ' (merge)' : ''}`}
              </button>
              {!file && (
                <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem' }}>Choose a file above to preview or import it.</span>
              )}
            </div>

            {genericPreviewCurrent && <GenericPositionsPreview preview={genericPreviewCurrent} />}

            {error && (
              <div className="alert alert-error" style={{ marginTop: '1rem' }}>{error}</div>
            )}
            {result && (
              <div className="alert alert-success" style={{ marginTop: '1rem' }}>
                {result.map((msg, i) => (
                  <div key={i}>{msg}</div>
                ))}
              </div>
            )}
          </div>
        </>
  )

  // Broker Import step 1 with "Generic" chosen: one file into the selected account.
  const brokerGenericPositions = activeTab === 'txnHistory' && brokerGeneric && workflowStep === 'positions'
  const genericMulti = multiSheet && !brokerGenericPositions

  // A preview describes one file, one portfolio and one tab setting; any change makes it stale.
  const genericPreviewCurrent = genericPreview
    && genericPreview.file === file
    && genericPreview.multiSheet === genericMulti
    && genericPreview.selection === selection
    ? genericPreview.data
    : null

  const handleGenericPreview = async () => {
    if (!file) return
    setGenericPreviewLoading(true)
    setGenericPreview(null)
    setResult(null)
    setError(null)
    try {
      const formData = new FormData()
      formData.append('file', file)
      if (genericMulti) formData.append('multi_sheet', 'true')
      const res = await pf('/api/import/generic/preview', { method: 'POST', body: formData })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(data.error || `Preview failed (${res.status})`)
      setGenericPreview({ file, multiSheet: genericMulti, selection, data })
    } catch (e) {
      setError(e.message)
    } finally {
      setGenericPreviewLoading(false)
    }
  }

  const handleGenericImport = async () => {
    setLoading(true)
    setResult(null)
    setError(null)
    setGenericPreview(null)

    try {
      await waitForRefreshBeforeImport()
      const extraFields = genericMulti ? { multi_sheet: 'true' } : {}
      extraFields.nav_date = navSnapshotDate
      if (asTransactions) extraFields.as_transactions = 'true'
      const data = await uploadFile(`/api/import/generic`, extraFields)
      setResult([data.message])
      if (data.details) {
        setResult([data.message, ...data.details.map(d => `  ${d.profile_name}: ${d.message}`)])
        refreshProfiles()
      }
      if (brokerGenericPositions) {
        // Step 1 of Broker Import is done; move on as the other brokers do.
        setFile(null)
        setLastImportKind('positions')
        setCompletedSteps((prev) => ({ ...prev, positions: true }))
        const nextStep = nextWorkflowStepAfterImport('positions', ['positions'], autoAdvanceWorkflow)
        if (nextStep) selectWorkflowStep(nextStep, { preserveFeedback: true, scrollIntoView: true })
      }
      clearAllDashboardCache()
      await loadDataStats()
      loadBackups()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  // Fetch first so a backend error is shown, not saved as a .json "template".
  const downloadTemplate = async (route, fallbackName) => {
    try {
      await downloadFile(`${API_BASE}/api/template/${route}`, fallbackName)
    } catch (e) {
      window.alert(`Couldn't download ${fallbackName}.\n\n${e.message}`)
    }
  }

  // Excel is the default; CSV is offered beside it for spreadsheet tools that prefer it.
  const handleDownloadTemplate = (format = 'xlsx') => {
    if (format === 'csv') downloadTemplate('download?format=csv', 'generic_positions_template.csv')
    else downloadTemplate('download', 'generic_positions_template.xlsx')
  }

  const handleDownloadGenericTransactionsTemplate = (format = 'xlsx') => {
    if (format === 'csv') downloadTemplate('generic-transactions-download?format=csv', 'generic_transactions_template.csv')
    else downloadTemplate('generic-transactions-download', 'generic_transactions_template.xlsx')
  }

  const handleDownloadEtradeTemplate = () => {
    downloadTemplate('etrade-download', 'etrade_positions_template.csv')
  }

  const handleDownloadSchwabTemplate = () => {
    downloadTemplate('schwab-download', 'schwab_positions_template.csv')
  }

  const handleDownloadSchwabTransactionsTemplate = () => {
    downloadTemplate('schwab-transactions-download', 'schwab_transactions_template.csv')
  }

  const handleDownloadSnowballHoldingsTemplate = () => {
    downloadTemplate('snowball-holdings-download', 'snowball_holdings_template.csv')
  }

  const handleDownloadEtradeTransactionsTemplate = () => {
    downloadTemplate('etrade-transactions-download', 'etrade_transactions_template.xlsx')
  }

  const handleDownloadFidelityTemplate = () => {
    downloadTemplate('fidelity-download', 'fidelity_positions_template.xlsx')
  }

  const handleDownloadFidelityTransactionsTemplate = () => {
    downloadTemplate('fidelity-transactions-download', 'fidelity_transactions_template.xlsx')
  }

  const handleDownloadFidelity401kTemplate = () => {
    downloadTemplate('fidelity-401k-download', 'fidelity_401k_history_template.csv')
  }

  const handleDownloadRobinhoodHoldingsTemplate = () => {
    downloadTemplate('robinhood-holdings-download', 'robinhood_holdings_template.csv')
  }

  const handleDownloadRobinhoodTransactionsTemplate = () => {
    downloadTemplate('robinhood-transactions-download', 'robinhood_transactions_template.csv')
  }

  const handleDownloadInteractiveBrokersTemplate = () => {
    downloadTemplate('interactive-brokers-download', 'interactive_brokers_positions_template.csv')
  }

  const handleDownloadInteractiveBrokersTransactionsTemplate = () => {
    downloadTemplate('interactive-brokers-transactions-download', 'interactive_brokers_transactions_template.csv')
  }

  const handleDownloadRbcHoldingsTemplate = () => {
    downloadTemplate('rbc-holdings-download', 'rbc_holdings_template.csv')
  }

  const handleDownloadRbcActivityTemplate = () => {
    downloadTemplate('rbc-activity-download', 'rbc_activity_template.csv')
  }

  const handleDownloadWellsFargoPositionsTemplate = () => {
    downloadTemplate('wells-fargo-positions-download', 'wells_fargo_positions_template.csv')
  }

  const handleDownloadWellsFargoActivityTemplate = () => {
    downloadTemplate('wells-fargo-activity-download', 'wells_fargo_activity_template.csv')
  }

  const handleDownloadWatchlistTemplate = () => {
    downloadTemplate('watchlist-download', 'watchlist_template.xlsx')
  }

  const handleWatchlistImport = async () => {
    if (!wlFile) return
    setWlLoading(true)
    setWlResult(null)
    setWlError(null)
    const formData = new FormData()
    formData.append('file', wlFile)
    if (wlReplace) formData.append('replace', 'true')
    try {
      const res = await pf('/api/import/watchlist', { method: 'POST', body: formData })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || 'Import failed')
      setWlResult(data.message)
      setWlFile(null)
    } catch (e) {
      setWlError(e.message)
    } finally {
      setWlLoading(false)
    }
  }

  const allAccountsFromRollup = (
    isRollupTarget && activeTab === 'txnHistory' && MULTI_ACCOUNT_FORMATS.has(txnFormat)
  )

  if (isRollupTarget && !allAccountsFromRollup) {
    return (
      <div className="page">
        <h1>Import Portfolio Data</h1>
        <div className="alert alert-info">
          {isAggregate
            ? 'Cannot import while viewing an Aggregate portfolio. Please select a specific portfolio from the navbar dropdown.'
            : `Cannot import into ${currentProfileName}, which is a rollup of ${ownerSourceCount} accounts. Please select one of those accounts from the navbar dropdown.`}
        </div>
        <p style={{ color: 'var(--text-dim-2)', marginTop: '0.75rem' }}>
          Most positions, transactions, and Snowball files describe one brokerage account, so they
          import into the single selected account. Schwab and Fidelity All Accounts Positions
          exports can update several matching broker portfolios. Shear Group All Accounts supports
          both its combined Positions and Activity files. You map each file account after preview.
        </p>
        <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', marginTop: '0.75rem' }}>
          <button className="btn btn-primary" onClick={() => selectAllAccounts('schwab')}>
            Import Charles Schwab (All Accounts Positions)
          </button>
          <button className="btn btn-primary" onClick={() => selectAllAccounts('fidelity')}>
            Import Fidelity (All Accounts Positions)
          </button>
          <button className="btn btn-primary" onClick={() => selectAllAccounts('shear_group')}>
            Import Shear Group (All Accounts)
          </button>
        </div>
      </div>
    )
  }

  const snapshotDateControl = (
    <div className="form-group" style={{ marginTop: '1rem', marginBottom: '1rem' }}>
      <label>NAV Snapshot Date</label>
      <input
        type="date"
        value={navSnapshotDate}
        onChange={(e) => setNavSnapshotDate(e.target.value)}
        style={{ width: '180px' }}
      />
    </div>
  )

  return (
    <div className="page">
      <h1>Import Portfolio Data</h1>
      <p style={{ color: 'var(--accent-bright)', marginBottom: '1rem', fontSize: '0.9rem' }}>
        {MULTI_ACCOUNT_FORMATS.has(txnFormat)
          ? `Each selected ${multiAccountBrokerLabel} account is imported from the All Accounts file into its own portfolio.`
          : <>Importing into: <strong>{currentProfileName}</strong></>}
      </p>
      {isRollupTarget && (
        <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
          {isAggregate
            ? 'Viewing an aggregate. Other import types need a single account selected.'
            : `${currentProfileName} is a rollup of ${ownerSourceCount} accounts. Other import types need a single account selected.`}
          {' '}This All Accounts import still works because each {multiAccountBrokerLabel} account is routed on its own.
        </div>
      )}
      {(marketRefreshing || waitingForRefresh) && (
        <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
          Price and dividend refresh is finishing. Imports will be available as soon as the refresh completes.
        </div>
      )}

      <div className="tabs">
        <button
          className={`tab ${activeTab === 'txnHistory' && (brokerGeneric || (txnFormat !== 'generic_transactions' && txnFormat !== 'portfolio_export' && !isSnowballFormat(txnFormat))) ? 'active' : ''}`}
          onClick={handleBrokerageImportTab}
        >
          Broker Import
        </button>
        <button
          className={`tab ${activeTab === 'generic' ? 'active' : ''}`}
          onClick={() => handleTabChange('generic')}
          disabled={isRollupTarget}
          title={isRollupTarget ? 'Select a single account to use Generic Positions' : undefined}
        >
          Generic Positions
        </button>
        <button
          className={`tab ${activeTab === 'txnHistory' && txnFormat === 'generic_transactions' && !brokerGeneric ? 'active' : ''}`}
          onClick={handleGenericTransactionsTab}
          disabled={isRollupTarget}
          title={isRollupTarget ? 'Select a single account to use Generic Transactions' : undefined}
        >
          Generic Transactions
        </button>
        <button
          className={`tab ${activeTab === 'txnHistory' && txnFormat === 'portfolio_export' ? 'active' : ''}`}
          onClick={() => handleAppExportTab('both')}
          disabled={isRollupTarget}
          title={isRollupTarget
            ? 'Select a single account to import a Positions + Transactions workbook'
            : 'One workbook holding both a portfolio sheet and a Transactions sheet'}
        >
          Positions + Transactions
        </button>
        <button
          className={`tab ${activeTab === 'txnHistory' && isSnowballFormat(txnFormat) ? 'active' : ''}`}
          onClick={handleSnowballTab}
          disabled={isRollupTarget}
          title={isRollupTarget ? 'Select a single account to import Snowball data' : undefined}
        >
          Snowball
        </button>
      </div>

      {/* ── Owner Excel Import ─────────────────────────────────────────── */}
      {activeTab === 'owner' && (
        <div className="card">
          <h2>Import Your Dividend Tracking Spreadsheet</h2>
          <p style={{ color: 'var(--text-dim-2)', marginBottom: '1rem' }}>
            Upload your Excel file (.xlsm or .xlsx) with the "All Accounts" sheet format.
            This will import your holdings, dividend data, and payout history.
          </p>

          <FileUpload
            onFileSelect={setFile}
            accept=".xlsx,.xlsm,.xls"
            file={file}
          />
          {snapshotDateControl}

          <div style={{ marginTop: '1rem' }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer', marginBottom: '1rem' }}>
              <input
                type="checkbox"
                checked={multiSheet}
                onChange={(e) => setMultiSheet(e.target.checked)}
              />
              <strong>Import all sheets as separate portfolios</strong>
              <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginLeft: '0.5rem' }}>
                (each sheet becomes its own portfolio, named after the sheet)
              </span>
            </label>

            {!multiSheet && (
              <div className="form-group">
                <label>Sheet Name</label>
                <input
                  type="text"
                  value={sheetName}
                  onChange={(e) => setSheetName(e.target.value)}
                  style={{ width: '250px' }}
                />
              </div>
            )}

            <div style={{ display: 'flex', gap: '1.5rem', marginBottom: '1rem' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={importWeekly}
                  onChange={(e) => setImportWeekly(e.target.checked)}
                />
                Import Weekly Payouts
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={importMonthly}
                  onChange={(e) => setImportMonthly(e.target.checked)}
                />
                Import Monthly Payouts
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={importMonthlyTickers}
                  onChange={(e) => setImportMonthlyTickers(e.target.checked)}
                />
                Import Dividend Months
              </label>
            </div>
          </div>

          {hasData && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              Merge mode: existing holdings will be updated with spreadsheet values. New tickers will be added. App-only fields (like DRIP toggles or pay dates you edited) are preserved unless the spreadsheet provides them.
            </div>
          )}

          <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer', marginBottom: '1rem' }}>
            <input
              type="checkbox"
              checked={asTransactions}
              onChange={(e) => setAsTransactions(e.target.checked)}
            />
            <strong>Import rows as transactions</strong>
            <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginLeft: '0.5rem' }}>
              (compares imported shares to current position — creates a BUY or SELL transaction for the difference)
            </span>
          </label>

          <button
            className="btn btn-primary"
            onClick={handleOwnerImport}
            disabled={!file || loading || marketRefreshing || waitingForRefresh}
          >
            {waitingForRefresh || marketRefreshing ? <><span className="spinner" /> Waiting...</> : loading ? <><span className="spinner" /> Importing...</> : hasData ? 'Merge Spreadsheet' : 'Import Spreadsheet'}
          </button>
        </div>
      )}

      {/* ── Generic Upload ─────────────────────────────────────────────── */}
      {activeTab === 'generic' && (
        <div className="card">
          <h2>Import Generic Positions</h2>
          <GenericImportTypeSwitch
            activeType="positions"
            onTransactions={handleGenericTransactionsTab}
            onCombined={() => handleAppExportTab('both')}
          />
          {looksLikeAppExportFile(file) && (
            <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
              <strong>This looks like a Positions + Transactions workbook.</strong> This tab imports
              the portfolio sheet only — the <em>Transactions</em> sheet would be ignored. Use{' '}
              <strong>Positions + Transactions</strong> to bring in both, or to run them as two steps.
              <div style={{ marginTop: '0.75rem' }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => handleAppExportTab('both')}
                >
                  Switch to Positions + Transactions
                </button>
              </div>
            </div>
          )}
          {renderGenericPositionsPanel({ inBrokerWorkflow: false })}

          <div style={{ marginTop: '2rem', paddingTop: '1.5rem', borderTop: '1px solid var(--p-2a3344)' }}>
            <h2 style={{ marginTop: 0 }}>Import Watchlist</h2>
            <p style={{ color: 'var(--text-dim-2)', marginBottom: '1rem' }}>
              Import a watchlist file (.xlsx or .csv) with at minimum a <strong>Ticker</strong> column.
              Optional: <strong>Notes</strong>, <strong>Div Yield Override</strong>, <strong>NAV Erosion Scope</strong>,
              and <strong>NAV Benchmark Override</strong>. The watchlist is global &mdash; it is not tied to the selected portfolio.
              Use the <em>Export Watchlist</em> button on the Export page to round-trip your list.
            </p>

            <div style={{ marginBottom: '1rem' }}>
              <button className="btn btn-secondary" onClick={handleDownloadWatchlistTemplate}>
                Download Watchlist Template
              </button>
            </div>

            <FileUpload
              onFileSelect={(f) => { setWlFile(f); setWlResult(null); setWlError(null) }}
              accept=".xlsx,.xls,.csv"
              file={wlFile}
            />

            <div style={{ marginTop: '1rem' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer', marginBottom: '1rem' }}>
                <input
                  type="checkbox"
                  checked={wlReplace}
                  onChange={(e) => setWlReplace(e.target.checked)}
                />
                <strong>Replace existing watchlist</strong>
                <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginLeft: '0.5rem' }}>
                  (otherwise: merge &mdash; new tickers added, notes updated for existing)
                </span>
              </label>

              <button
                className="btn btn-primary"
                onClick={handleWatchlistImport}
                disabled={!wlFile || wlLoading}
              >
                {wlLoading ? <><span className="spinner" /> Importing...</> : 'Import Watchlist'}
              </button>
            </div>

            {wlError && <div className="alert alert-error" style={{ marginTop: '1rem' }}>{wlError}</div>}
            {wlResult && <div className="alert alert-success" style={{ marginTop: '1rem' }}>{wlResult}</div>}
          </div>
        </div>
      )}

      {/* ── Transaction History Import ─────────────────────────────────── */}
      {activeTab === 'txnHistory' && (
        <div className="card">
          <h2>
            {txnFormat === 'generic_transactions' && !brokerGeneric
              ? 'Import Generic Transactions'
              : txnFormat === 'portfolio_export'
                ? 'Import Generic Positions + Transactions'
              : isSnowballFormat(txnFormat)
                ? 'Import Snowball (Migration)'
                : 'Broker Import'}
          </h2>
          {isSnowballFormat(txnFormat) && (
            <>
              <p style={{ color: 'var(--text-dim-2)', marginBottom: '1rem' }}>
                Use this tab only when moving an old Snowball portfolio into the app.
                If you import from Schwab or another broker, stay on <strong>Broker Import</strong> —
                you do not need Snowball.
              </p>
              <SnowballImportTypeSwitch
                format={txnFormat}
                onSelect={(value) => applyTxnFormat(value, 'migration')}
              />
            </>
          )}
          {(brokerGeneric || (txnFormat !== 'generic_transactions' && txnFormat !== 'portfolio_export' && !isSnowballFormat(txnFormat))) && (
            <ImportWorkflowPicker
              genericSelected={brokerGeneric}
              format={txnFormat}
              step={workflowStep}
              workflow={workflow}
              completedSteps={completedSteps}
              autoAdvance={autoAdvanceWorkflow}
              hasPositions={hasPositions}
              currentProfileName={currentProfileName}
              isRollupTarget={isRollupTarget}
              skipTransactionOrderWarning={txnIsMultiTransactionFormat}
              txnOrderAck={txnOrderAck}
              onTxnOrderAckChange={setTxnOrderAck}
              onAutoAdvanceChange={changeAutoAdvanceWorkflow}
              onSelectStep={selectWorkflowStep}
              stepsRef={workflowStepsRef}
              refreshStepRef={refreshStepRef}
              onSelectBroker={selectImportBroker}
              onSelectBrokerScope={selectBrokerScope}
              onSelectOtherFormat={(value) => applyTxnFormat(value, workflowStepForFormat(value, 'positions'))}
              onRefresh={async () => {
                setError(null)
                try {
                  await runMarketRefresh({ statusMessage: 'Updating prices & dividends...' })
                  setCompletedSteps((prev) => ({ ...prev, refresh: true }))
                  setResult(['Prices and dividend fields refreshed.'])
                } catch (e) {
                  setError(e.message)
                }
              }}
              refreshing={marketRefreshing}
              refreshMessage={refreshMessage}
            />
          )}
          {txnFormat === 'generic_transactions' && !brokerGeneric && (
            <GenericImportTypeSwitch
              activeType="transactions"
              onPositions={() => handleTabChange('generic')}
              onCombined={() => handleAppExportTab('both')}
            />
          )}
          {txnFormat === 'portfolio_export' && (
            <>
              <GenericImportTypeSwitch
                activeType="combined"
                onPositions={() => handleTabChange('generic')}
                onTransactions={handleGenericTransactionsTab}
              />
              <PortfolioExportScopeSwitch
                scope={exportScope}
                onSelect={(value) => {
                  setExportScope(value)
                  // The preview banner spells out what the scope will do, so a
                  // stale one would contradict the buttons.
                  setTxnPreview(null)
                  setResult(null)
                  setError(null)
                }}
              />
            </>
          )}
          {((txnFormat === 'generic_transactions' && !brokerGeneric) || isSnowballFormat(txnFormat)) && (
            <TransactionOrderWarning
              format={txnFormat}
              hasPositions={hasPositions}
              currentProfileName={currentProfileName}
              txnOrderAck={txnOrderAck}
              onTxnOrderAckChange={setTxnOrderAck}
            />
          )}
          {brokerGenericPositions && renderGenericPositionsPanel({ inBrokerWorkflow: true })}
          {!(brokerGeneric && workflowStep !== 'transactions') && (txnFormat === 'generic_transactions' || workflowStep !== 'refresh') && (
          <>
          <p style={{ color: 'var(--text-dim-2)', marginBottom: '1rem' }}>
            {txnFormat === 'portfolio_export'
              ? <>Import one workbook that carries <strong>both</strong> a portfolio sheet and a <strong>Transactions</strong> sheet &mdash; the file the <em>Export</em> page produces as <code>portfolio_with_transactions_*.xlsx</code>. Preview lists what the file holds; import brings in holdings first, then transaction history. Use the scope buttons above to run the two halves as separate steps instead.</>
            : txnFormat === 'generic_transactions'
              ? <>Import broker-neutral transaction history from the app's <strong>Generic Transactions XLSX or CSV</strong> format. BUY, SELL, DIVIDEND, and DRIP rows use the same preview, duplicate protection, position rollup, dividend tracking, and realized-gain workflow as broker transaction imports.</>
            : txnFormat === 'snowball_categories'
              ? <>Import categories, slash-delimited sub-categories, and ticker assignments from a Snowball <strong>Holdings CSV or XLSX</strong>. Existing assignments are preserved; position values and transactions are not imported.</>
            : txnFormat === 'schwab'
              ? <>Import current positions from a Schwab <strong>Positions CSV or XLSX</strong> export. In Schwab, go to Accounts {'>'} Positions, then export to CSV or Excel. This sets holdings, cost basis, and current prices directly.</>
            : txnFormat === 'schwab_all_accounts'
              ? <>Import every Schwab account from one <strong>All-Accounts Positions CSV or XLSX</strong> export. In Schwab, go to Accounts {'>'} Positions, switch the account selector to <strong>All Accounts</strong>, then export. Choose which of your Schwab portfolios to import into; preview then matches each selected portfolio to an account in the file.</>
              : txnFormat === 'snowball_holdings'
                ? <>Import a Snowball <strong>Holdings CSV or XLSX</strong> as a migration snapshot. This keeps only the holdings, dividend, and category fields the app can actually use, and ignores Snowball-only analytics columns.</>
              : txnFormat === 'schwab_transactions'
                ? <>Import transaction history from a Schwab <strong>Transactions CSV or XLSX</strong> export. In Schwab, go to Accounts {'>'} History, set the date range, then export to CSV or Excel. Imports buys, sells, DRIP reinvestments, and dividend payments.</>
              : txnFormat === 'etrade'
                ? <>Import current positions from an E*TRADE <strong>portfolio download CSV or XLSX</strong>. The file account must match the portfolio you currently have selected before import is allowed.</>
              : txnFormat === 'etrade_transactions'
                ? <>Import buy, sell, dividend, and DRIP rows from one E*TRADE <strong>All Transactions XLSX or CSV</strong> export. In E*TRADE, go to Accounts {'>'} Transaction History, choose all transaction activity types, then download.</>
                : txnFormat === 'fidelity'
                  ? <>Import current positions from a Fidelity <strong>Positions CSV, XLSX, or XLS</strong> file &mdash; the Fidelity website&apos;s Positions download or a Fidelity Trader+ positions export. This uses only the holdings and dividend fields the app already supports, and treats money market rows as cash.</>
                  : txnFormat === 'fidelity_all_accounts'
                    ? <>Import every Fidelity account from one combined <strong>Positions CSV, XLSX, or XLS</strong> export. Choose which Fidelity portfolios to update; preview matches each selected portfolio to the account name and number carried on its rows.</>
                  : txnFormat === 'fidelity_transactions'
                    ? <>Import transaction history from a Fidelity <strong>Transactions or Accounts History CSV, XLSX, or XLS</strong> export. This imports buys, sells, dividend cash receipts, and DRIP reinvestments for recordkeeping.</>
                  : txnFormat === 'robinhood'
                    ? <>Import current positions from a Robinhood <strong>Holdings PDF</strong>. Robinhood does not include cost basis in this PDF, so current value is used as the initial cost basis.</>
                  : txnFormat === 'robinhood_transactions'
                    ? <>Import transaction history from a Robinhood <strong>Transactions CSV or XLSX</strong> export. This imports buys, sells, cash/manufactured dividends, capital gains, and ACAT share transfers.</>
                  : txnFormat === 'shear_group'
                    ? <>Import current positions from a Shear Group <strong>Positions CSV or Excel</strong> export. This sets holdings, cost basis, current prices, and unrealized gain/loss directly.</>
                  : txnFormat === 'shear_group_all_accounts'
                    ? <>Import every Shear Group account from one combined <strong>Positions CSV or Excel</strong> export. Preview maps each account number to its Shear Group portfolio, including the James Presser account.</>
                  : txnFormat === 'shear_group_activity'
                    ? <>Import activity history from a Shear Group <strong>Activity CSV or Excel</strong> export. This imports buys, sells, cash dividends, capital gains, and dividend reinvestments.</>
                  : txnFormat === 'shear_group_all_accounts_activity'
                    ? <>Import every Shear Group account from one combined <strong>Activity CSV or Excel</strong> export. Preview uses the same account mapping as the All Accounts Positions import.</>
                  : txnFormat === 'interactive_brokers'
                    ? <>Import current positions from an Interactive Brokers <strong>Activity Statement CSV</strong>. In IBKR, go to Performance &amp; Reports {'>'} Statements, generate an Activity Statement, and download CSV. The importer reads the Open Positions section for shares and cost basis, converts non-USD rows, and skips option contracts.</>
                  : txnFormat === 'rbc'
                    ? <>Import current holdings from an RBC Direct Investing <strong>Holdings CSV</strong>. In RBC Direct Investing, open Holdings and choose Export. Amounts are converted from CAD to USD at the export&apos;s own exchange rate, and the preview asks which US listing each RBC symbol should import under.</>
                  : txnFormat === 'rbc_transactions'
                    ? <>Import history from an RBC Direct Investing <strong>Account Activity CSV</strong>. In RBC Direct Investing, open Account Activity, choose the date range, and choose Export. Imports buys, sells, cash dividends and DRIP reinvestments (with RBC&apos;s DRIP price corrections), converted from CAD to USD at each date&apos;s USD/CAD rate. RBC keeps 15 months of activity, so import Holdings first.</>
                  : txnFormat === 'wells_fargo'
                    ? <>Import current positions from a Wells Fargo <strong>Portfolio Positions</strong> export (.xls). In WellsTrade, open Portfolio {'>'} Positions and choose Export. Stocks, preferreds, ETFs, mutual funds and closed-end funds import with their cost basis; cash and the bank deposit sweep set the account&apos;s cash, and options are skipped.</>
                  : txnFormat === 'wells_fargo_transactions'
                    ? <>Import history from a Wells Fargo <strong>Account Activity</strong> export (.xls). In WellsTrade, open Activity, choose the time period, and choose Export. Imports buys, sells, dividends and dividend reinvestments; ACH transfers and sweep interest are kept as account activity. Wells Fargo exports at most a limited period, so import Positions first.</>
                  : txnFormat === 'interactive_brokers_transactions'
                    ? <>Import transaction history from an Interactive Brokers <strong>Transaction History CSV</strong>. In IBKR, go to Performance &amp; Reports {'>'} Transaction History and download CSV. An Activity Statement CSV also works: Trades become buys/sells and Dividends become payments. Imports buys, sells, assignments, cash dividends, payment in lieu, and DRIP reinvestments.</>
                 : <>Import BUY/SELL transactions and dividend payments from your broker or tracking app.
                 Each file should be a <strong>single account</strong> export — combined/merged exports will be rejected.</>
            }
          </p>

          {['generic_transactions', 'snowball', 'schwab_transactions', 'etrade_transactions', 'fidelity_transactions', 'robinhood_transactions', 'shear_group_activity', 'shear_group_all_accounts_activity', 'interactive_brokers_transactions', 'rbc_transactions', 'wells_fargo_transactions'].includes(txnFormat) && (
            <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
              <strong>Partial history warning:</strong> If this file does not cover the full account history
              (e.g. only the last 1–2 years), imported buy/sell transactions will recalculate your share
              counts and cost basis from the transactions alone — which may not match your actual holdings.
              {txnFormat === 'snowball' && (<>
                {' '}Snowball Analytics exports may also not exactly match the broker's live positions or account value.
              </>)}
              <br /><br />
              <strong>Recommended approach:</strong> Import a <em>Positions</em> file first (Schwab, E*TRADE, Fidelity, Robinhood, Shear Group, Interactive Brokers, RBC Direct Investing, or Wells Fargo)
              to set accurate current holdings, then import transaction history for dividend tracking and
              realized gain records. When a Positions import has been done first, transaction imports store
              history without overwriting your holdings data.
              <br /><br />
              A database backup is created automatically before every import and dividend repair — you can restore from the
              bottom of this page if needed.
            </div>
          )}

          {txnFormat === 'generic_transactions' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Generic transactions template available:</strong> download the template as Excel or CSV, replace the sample rows, and keep one transaction per row. DEPOSIT, WITHDRAWAL, TRANSFER IN, and TRANSFER OUT rows record money and shares moving in or out for the Dashboard&apos;s Account Alpha. A SPLIT row (Ticker, Date, and a Split Ratio such as 20:1) restates that ticker&apos;s earlier trades in post-split shares. Excel and CSV files with the same headers both import.
              <div style={{ marginTop: '0.75rem' }}>
                <TemplateFormatButtons label="Download transactions template" onDownload={handleDownloadGenericTransactionsTemplate} guideKind="transactions" />
              </div>
            </div>
          )}

          {txnFormat === 'etrade' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>E*TRADE template available:</strong> the downloadable template contains the exact account summary and holdings field names this importer reads.
              If you build or edit an E*TRADE CSV/XLSX manually, keep those headers unchanged. E*TRADE&apos;s own download has no security names, so the template adds a <strong>Description</strong> column: fill it in and each holding shows that description, as Schwab&apos;s does.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadEtradeTemplate}>
                  Download E*TRADE Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'schwab' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Schwab template available:</strong> the downloadable template contains the exact holdings field names this importer reads.
              If you build or edit a Schwab CSV/XLSX manually, keep those headers unchanged and leave the first "Positions for account ..." line in place when using CSV.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadSchwabTemplate}>
                  Download Schwab Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'schwab_all_accounts' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>One file, selected accounts:</strong> Schwab's All-Accounts export stacks each account
              under its own label row (for example <em>Roth_IRA ...995</em>). Check the Schwab portfolios
              you want this import to update. Preview matches each selected portfolio to an account in the
              file; anything unmatched can be pointed at a portfolio or given a new one. Unchecked
              portfolios are left alone. Your choices are remembered, so the next export maps itself.
              Options positions are listed for reconciliation but are not imported as holdings.
            </div>
          )}

          {txnFormat === 'fidelity_all_accounts' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>One file, selected accounts:</strong> Fidelity&apos;s combined Positions export
              identifies the account on every holding row. Check the Fidelity portfolios you want
              to update. Preview matches each selected portfolio to an account in the file; unmatched
              accounts can be skipped, mapped manually, or given a new portfolio. Transactions still
              import one account at a time.
            </div>
          )}

          {txnFormat === 'snowball_holdings' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Snowball holdings template available:</strong> the downloadable CSV contains the exact migration fields this importer reads. CSV and XLSX files with those fields are supported.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadSnowballHoldingsTemplate}>
                  Download Snowball Holdings Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'snowball_categories' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Snowball categories import:</strong> the file must include a <strong>Category</strong> column. Labels such as <em>GROWTH / Growth-Stocks</em> import as category <em>GROWTH</em> with subcategory <em>Growth-Stocks</em>. A label without a slash, such as <em>CASH</em>, is a top-level category. Duplicate entries in the file and categories already in this account are skipped. Existing categories are never deleted.
            </div>
          )}

          {txnFormat === 'schwab_transactions' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Schwab transactions template available:</strong> the downloadable template contains the exact transaction columns this importer reads for buys, sells, cash dividends, DRIP share purchases, and reinvestment adjustments. CSV and XLSX files with those fields are supported. Deposits, withdrawals, and transfers in the file are also kept for the Dashboard&apos;s Account Alpha, so export every activity type for the full date range.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadSchwabTransactionsTemplate}>
                  Download Schwab Transactions Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'etrade_transactions' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>E*TRADE transactions template available:</strong> the downloadable XLSX matches the all-transactions export this importer reads for buys, sells, cash dividends, and DRIP reinvestments. CSV files with the same headers are also supported. Deposits, withdrawals, and transfers in the file are also kept for the Dashboard&apos;s Account Alpha, so export every activity type for the full date range.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadEtradeTransactionsTemplate}>
                  Download E*TRADE Transactions Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'fidelity' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Fidelity positions template available:</strong> the downloadable XLSX contains the exact positions columns this importer reads. CSV exports with the same fields are also supported.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadFidelityTemplate}>
                  Download Fidelity Positions Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'fidelity_transactions' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Fidelity transactions template available:</strong> the downloadable XLSX keeps the transaction header row where this parser expects it and only includes the fields this importer reads. CSV exports with the same fields are also supported. Deposits, withdrawals, and transfers in the file are also kept for the Dashboard&apos;s Account Alpha, so export every activity type for the full date range.
              {' '}Workplace plan history from NetBenefits (401(k), 403(b): Date, Investment, Transaction Type, Shares/Unit, Amount) is recognized too; the preview asks for each fund&apos;s ticker. The 401(k) history template shows that layout.
              <div style={{ marginTop: '0.75rem', display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                <button className="btn btn-secondary" onClick={handleDownloadFidelityTransactionsTemplate}>
                  Download Fidelity Transactions Template
                </button>
                <button className="btn btn-secondary" onClick={handleDownloadFidelity401kTemplate}>
                  Download Fidelity 401(k) History Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'robinhood' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Robinhood holdings reference available:</strong> the downloadable CSV shows the fields read from the Robinhood Holdings PDF. The actual import still expects the PDF export.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadRobinhoodHoldingsTemplate}>
                  Download Robinhood Holdings Reference
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'robinhood_transactions' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Robinhood transactions template available:</strong> the downloadable CSV contains the exact activity columns this importer reads for buys, sells, dividends, capital gains, and ACAT share transfers. XLSX files with those fields are also supported. Deposits, withdrawals, and transfers in the file are also kept for the Dashboard&apos;s Account Alpha, so export every activity type for the full date range.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadRobinhoodTransactionsTemplate}>
                  Download Robinhood Transactions Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'interactive_brokers' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Interactive Brokers Activity Statement:</strong> IBKR does not export a flat positions table.
              Download the Activity Statement CSV and keep the section labels (Open Positions, Cash Report, Financial Instrument Information).
              Preferred shares such as <em>CIM PRB</em> import as <em>CIM-PRB</em>; class shares such as <em>PBR A</em> import as <em>PBR-A</em>.
              Option contracts are listed for reconciliation but are not imported as holdings. CAD positions are converted to USD using the statement FX rate.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadInteractiveBrokersTemplate}>
                  Download Interactive Brokers Positions Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'interactive_brokers_transactions' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Interactive Brokers transactions template available:</strong> the downloadable CSV matches the Transaction History export this importer reads for buys, sells, assignments, cash dividends, payment in lieu, and DRIP reinvestments. An Activity Statement CSV with Trades and Dividends sections is also accepted. Deposits, withdrawals, and transfers in the file are also kept for the Dashboard&apos;s Account Alpha, so export every activity type for the full date range.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadInteractiveBrokersTransactionsTemplate}>
                  Download Interactive Brokers Transactions Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'rbc' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>RBC Direct Investing holdings template available:</strong> the downloadable CSV matches the Holdings export this importer reads: the balances, whose combined CAD and USD totals set the exchange rate the import converts at, and one row per holding. Options are skipped.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadRbcHoldingsTemplate}>
                  Download RBC Holdings Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'rbc_transactions' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>RBC Direct Investing activity template available:</strong> the downloadable CSV matches the Account Activity export this importer reads for buys, sells, dividends and their reinvestments, withholding tax, and contributions. Amounts convert to USD at each date&apos;s USD/CAD rate.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadRbcActivityTemplate}>
                  Download RBC Activity Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'wells_fargo' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Wells Fargo positions template available:</strong> the downloadable CSV is laid out like the Portfolio Positions export this importer reads: the account ending, cash and the bank sweep, then one table per asset class with its own header and Total row. Preferreds written PSA.PRH import as PSA-PRH.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadWellsFargoPositionsTemplate}>
                  Download Wells Fargo Positions Template
                </button>
              </div>
            </div>
          )}

          {txnFormat === 'wells_fargo_transactions' && (
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              <strong>Wells Fargo activity template available:</strong> the downloadable CSV is laid out like the Account Activity export this importer reads for buys, sells, dividends and their reinvestments, sweep interest, and ACH transfers.
              <div style={{ marginTop: '0.75rem' }}>
                <button className="btn btn-secondary" onClick={handleDownloadWellsFargoActivityTemplate}>
                  Download Wells Fargo Activity Template
                </button>
              </div>
            </div>
          )}

          {txnFormat !== 'generic_transactions' && txnFormat !== 'portfolio_export' && workflowStep !== 'refresh' && !isSnowballFormat(txnFormat) && (
            <div className="form-group" style={{ marginBottom: '1rem' }}>
              <label>Format</label>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
                <select
                  value={txnFormat}
                  onChange={(e) => applyTxnFormat(e.target.value)}
                  title={formatLabel(txnFormat) || 'Select a format'}
                  style={{ width: '360px', maxWidth: '100%' }}
                  disabled={isRollupTarget}
                >
                  <option value={NO_FORMAT} disabled>Select a format...</option>
                  {TXN_FORMATS.filter(f => (
                    (!isRollupTarget || MULTI_ACCOUNT_FORMATS.has(f.value))
                    && (workflowStep === 'migration' || !isSnowballFormat(f.value))
                  )).map(f => (
                    <option key={f.value} value={f.value}>{f.label}</option>
                  ))}
                </select>
                {!isPinnableFormat(txnFormat) ? (
                  <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem' }}>
                    {defaultTxnFormat
                      ? `Default: ${formatLabel(defaultTxnFormat)}`
                      : 'Pick a broker above to continue'}
                  </span>
                ) : txnFormat === defaultTxnFormat ? (
                  <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem' }}>
                    This tab opens here by default
                  </span>
                ) : (
                  <button className="btn btn-secondary" onClick={pinDefaultTxnFormat}>
                    Set as default
                  </button>
                )}
              </div>
            </div>
          )}

          {MULTI_ACCOUNT_FORMATS.has(txnFormat) && (
            <BrokerDestinationPicker
              brokerSource={multiAccountBrokerSource}
              brokerLabel={multiAccountBrokerLabel}
              destinations={brokerDestinations}
              destSelected={txnDestSelected}
              onToggle={handleToggleBrokerDest}
              onSelectAll={handleSelectAllBrokerDest}
              onSelectNone={handleSelectNoneBrokerDest}
              accounts={txnIsMultiAccount ? txnPreview.accounts : []}
              accountMap={txnAccountMap}
              onAssignAccount={handleAssignBrokerAccount}
              previewed={txnIsMultiAccount}
              savedDestIds={savedDestIds}
              onSaveDefaults={saveDestDefaults}
              onClearDefaults={clearDestDefaults}
              savingDefaults={savingDestDefaults}
            />
          )}

          <FileUpload
            onFileSelect={(f) => {
              setTxnFile(f)
              setTxnPreview(null)
              setTxnAccountMap({})
              setTxnNavOnly(false)
              setResult(null)
              setPreservedQuantity(null)
              setError(null)
              maybeAutodetectSchwabAllAccounts(f)
            }}
            accept={txnFormat === 'robinhood' ? '.pdf' : txnFormat === 'portfolio_export' ? '.xlsx' : '.xlsx,.xls,.csv'}
            file={txnFile}
          />
          {snapshotDateControl}

          {txnPreview?.broker_account && (
            <div className={txnBrokerAccountMismatch ? 'alert alert-error' : 'alert alert-info'} style={{ marginTop: '1rem', marginBottom: 0 }}>
              {txnBrokerAccountMismatch ? (
                <>
                  <strong>Wrong account?</strong> {txnPreview.account_match.message}
                  <div style={{ marginTop: '0.6rem', fontSize: '0.88rem' }}>
                    Importing the wrong account&apos;s file mixes two accounts&apos; holdings and history. Only if you are sure this
                    file belongs in <strong>{currentProfileName}</strong> (for example, after opening a new account), type its
                    account ending to unlock Import. {currentProfileName} will then be linked to account ...{txnPreview.broker_account.ref}.
                  </div>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginTop: '0.5rem' }}>
                    Account ending
                    <input type="text" inputMode="numeric" autoComplete="off" value={txnConfirmAccount}
                      onChange={(e) => setTxnConfirmAccount(e.target.value)} onPaste={(e) => e.preventDefault()}
                      placeholder="type the digits" aria-label="Type the file's account ending to import anyway"
                      style={{ width: 130 }} />
                    {txnAccountConfirmed && <span>Import unlocked</span>}
                  </label>
                </>
              ) : (
                <>
                  This file is for {txnPreview.broker_account.broker === 'schwab' ? 'Schwab' : txnPreview.broker_account.broker} account{' '}
                  <strong data-private="">...{txnPreview.broker_account.ref}</strong>
                  {txnPreview.broker_account.label && <> ({txnPreview.broker_account.label})</>} → importing into <strong>{currentProfileName}</strong>.
                  {' '}The app remembers which account each portfolio uses and stops a file meant for another one.
                </>
              )}
            </div>
          )}

          <div style={{ marginTop: '1rem', display: 'flex', gap: '0.75rem' }}>
            <button
              className="btn btn-secondary"
              disabled={!txnFile || txnPreviewLoading || !txnFormat}
              onClick={async () => {
                setTxnPreviewLoading(true)
                setError(null)
                setResult(null)
                setPreservedQuantity(null)
                setTxnPreview(null)
                setTxnConfirmAccount('')
                const formData = new FormData()
                formData.append('file', txnFile)
                formData.append('format', txnFormat)
                if (txnFormat === 'portfolio_export') formData.append('export_scope', exportScope)
                try {
                  const res = await pf(`/api/import/transactions/preview`, { method: 'POST', body: formData })
                  const data = await res.json()
                  if (!res.ok) throw new Error(data.error || 'Preview failed')
                  setSplitConvert({})
                  setInvestmentTickers(Object.fromEntries(
                    (data.investments || []).map((item) => [item.key, item.ticker || '']),
                  ))
                  setTxnPreview(data)
                  if (data.as_of) {
                    setNavSnapshotDate(data.as_of)
                    // Only a file dated before today defaults to Record NAV only;
                    // importing an older snapshot would replace current holdings.
                    if (
                      data.as_of !== dateInputToday()
                      && (data.format_type === 'positions' || data.format_type === 'positions_multi')
                      && data.source_format !== 'interactive_brokers'
                    ) {
                      setTxnNavOnly(true)
                    }
                  }
                  if (data.format_type === 'positions_multi' || data.format_type === 'transactions_multi') {
                    const destSelected = mergeBrokerDestSelection(
                      txnDestSelected,
                      data.profile_choices || [],
                      data.broker_source || multiAccountBrokerSource,
                    )
                    setTxnDestSelected(destSelected)
                    setTxnAccountMap(applyBrokerDestSelection(
                      destSelected,
                      data.accounts || [],
                      {},
                    ))
                  }
                } catch (e) {
                  setError(e.message)
                } finally {
                  setTxnPreviewLoading(false)
                }
              }}
            >
              {txnPreviewLoading ? <><span className="spinner" /> Parsing...</> : 'Preview'}
            </button>

            {txnPreview && (
              <button
                className="btn btn-primary"
                disabled={txnImporting || marketRefreshing || waitingForRefresh || !txnHasRows || txnAccountBlocked || txnImportBlocked}
                onClick={async () => {
                  setTxnImporting(true)
                  setError(null)
                  setResult(null)
                  setPreservedQuantity(null)
                  const formData = new FormData()
                  formData.append('file', txnFile)
                  formData.append('format', txnFormat)
                  formData.append('nav_date', navSnapshotDate)
                  if (txnFormat === 'portfolio_export') formData.append('export_scope', exportScope)
                  if (txnNavOnly && (txnPreview?.format_type === 'positions' || txnIsMultiPositions)) formData.append('nav_only', 'true')
                  if (txnAccountConfirmed) formData.append('confirm_account', txnConfirmAccount.trim())
                  if (txnIsMultiAccount) formData.append('account_map', JSON.stringify(txnAccountMap))
                  const splitConversions = (txnPreview?.split_warnings || []).filter((w) => splitConvert[w.index])
                  if (splitConversions.length) formData.append('split_conversions', JSON.stringify(splitConversions))
                  if (txnPlanInvestments.length) {
                    formData.append('investment_tickers', JSON.stringify(Object.fromEntries(
                      txnPlanInvestments.map((item) => [item.key, (investmentTickers[item.key] || '').trim().toUpperCase()]),
                    )))
                  }
                  try {
                    await waitForRefreshBeforeImport()
                    const res = await pf(`/api/import/transactions`, { method: 'POST', body: formData })
                    const data = await res.json()
                    if (!res.ok) throw new Error(data.error || 'Import failed')
                    const completedKinds = completedWorkflowSteps(txnFormat, {
                      navOnly: txnNavOnly,
                      exportScope,
                    })
                    const nextKind = completedKinds.includes('transactions')
                      ? 'transactions'
                      : completedKinds[0] || ''
                    const nextStep = workflow.brokerId || brokerGeneric
                      ? nextWorkflowStepAfterImport(workflowStep, completedKinds, autoAdvanceWorkflow)
                      : ''
                    setLastImportKind(nextKind)
                    setCompletedSteps((prev) => ({
                      ...prev,
                      ...Object.fromEntries(completedKinds.map((kind) => [kind, true])),
                    }))
                    setResult([
                      data.message,
                      ...(data.details || []).map(formatImportDetail),
                    ])
                    const kept = preservedQuantityItems(data, currentProfileName)
                    setPreservedQuantity(kept.length ? {
                      items: kept,
                      file: txnFile,
                      format: txnFormat,
                      navDate: navSnapshotDate,
                      appliedAccountMap: data.applied_account_map || null,
                    } : null)
                    setTxnPreview(null)
                    setTxnAccountMap({})
                    setTxnFile(null)
                    setTxnNavOnly(false)
                    if (data.created_profiles?.length) refreshProfiles()
                    clearAllDashboardCache()
                    await loadDataStats()
                    loadBackups()
                    if (nextStep) selectWorkflowStep(nextStep, { preserveFeedback: true, scrollIntoView: true })
                  } catch (e) {
                    setError(e.message)
                  } finally {
                    setTxnImporting(false)
                  }
                }}
              >
                {marketRefreshing || waitingForRefresh
                  ? <><span className="spinner" /> Waiting...</>
                  : txnImporting
                    ? <><span className="spinner" /> Importing...</>
                    : txnIsMultiAccount
                      ? `Import ${txnMappedAccounts.length} account${txnMappedAccounts.length === 1 ? '' : 's'}`
                      : txnFormat === 'portfolio_export' && exportScope !== 'both'
                        ? `Import ${exportScope} into ${currentProfileName}`
                        : `Import into ${currentProfileName}`}
              </button>
            )}
          </div>

          {/* ── Positions preview (Schwab) ── */}
          {txnPreview && txnPreview.format_type === 'combined_export' && (
            <div style={{ marginTop: '1rem' }}>
              {txnPreview.preserve_positions_message && (
                <div className="alert alert-info" style={{ marginBottom: '0.75rem' }}>
                  {txnPreview.preserve_positions_message}
                </div>
              )}
              <div className="alert alert-info" style={{ marginBottom: '0.75rem' }}>
                <strong>{txnPreview.summary?.portfolios || 0}</strong> portfolio sheet{(txnPreview.summary?.portfolios || 0) === 1 ? '' : 's'},{' '}
                <strong>{txnPreview.summary?.holdings || 0}</strong> holdings,{' '}
                <strong>{txnPreview.summary?.transactions || 0}</strong> transactions found.{' '}
                <strong>{txnPreview.summary?.buys || 0}</strong> buys and <strong>{txnPreview.summary?.sells || 0}</strong> sells.
              </div>

              <div style={{ maxHeight: '260px', overflow: 'auto', border: '1px solid var(--p-333)', borderRadius: '6px', marginBottom: '1rem' }}>
                <table className="data-table" style={{ fontSize: '0.85rem' }}>
                  <thead>
                    <tr>
                      <th>Portfolio Sheet</th>
                      <th style={{ textAlign: 'right' }}>Holdings</th>
                      <th style={{ textAlign: 'right' }}>Current Value</th>
                      <th>Sample Tickers</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(txnPreview.portfolios || []).map((p, i) => (
                      <tr key={i}>
                        <td style={{ fontWeight: 600 }}>{p.sheet_name}</td>
                        <td style={{ textAlign: 'right' }}>{p.rows}</td>
                        <td style={{ textAlign: 'right' }}>
                          {formatMoney(p.total_value || 0)}
                        </td>
                        <td style={{ maxWidth: '420px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {(p.tickers || []).join(', ')}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {(txnPreview.transactions || []).length > 0 && (
                <div style={{ maxHeight: '360px', overflow: 'auto', border: '1px solid var(--p-333)', borderRadius: '6px' }}>
                  <table className="data-table" style={{ fontSize: '0.8rem' }}>
                    <thead>
                      <tr>
                        <th>Profile</th>
                        <th>Type</th>
                        <th>Date</th>
                        <th>Ticker</th>
                        <th style={{ textAlign: 'right' }}>Shares</th>
                        <th style={{ textAlign: 'right' }}>Price</th>
                        <th style={{ textAlign: 'right' }}>Fees</th>
                        <th>Notes</th>
                      </tr>
                    </thead>
                    <tbody>
                      {txnPreview.transactions.slice(0, 100).map((t, i) => (
                        <tr key={i}>
                          <td>{t.profile || txnPreview.target_profile_name || currentProfileName}</td>
                          <td>
                            <span style={{ color: t.type === 'BUY' ? 'var(--p-4caf50)' : 'var(--p-f44336)', fontWeight: 600 }}>
                              {t.type}
                            </span>
                          </td>
                          <td>{t.date}</td>
                          <td style={{ fontWeight: 600 }}>{t.ticker}</td>
                          <td style={{ textAlign: 'right' }}>{formatShares(t.shares)}</td>
                          <td style={{ textAlign: 'right' }}>{formatMoney(t.price_per_share)}</td>
                          <td style={{ textAlign: 'right' }}>{formatMoney(t.fees || 0)}</td>
                          <td style={{ maxWidth: '240px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {(t.notes || '').substring(0, 70)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {(txnPreview.transactions || []).length > 100 && (
                <p style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginTop: '0.5rem' }}>
                  Showing first 100 of {txnPreview.transactions.length} transactions.
                </p>
              )}
            </div>
          )}

          {txnPreview && txnPreview.format_type === 'categories' && (
            <div style={{ marginTop: '1rem' }}>
              <div className="alert alert-info" style={{ marginBottom: '0.75rem' }}>
                <strong>{txnPreview.summary.categories}</strong> categor{txnPreview.summary.categories === 1 ? 'y' : 'ies'} found.{' '}
                {txnPreview.summary.filtered > 0 && (
                  <>{txnPreview.summary.filtered} rows filtered out. </>
                )}
                {txnPreview.summary.duplicates_skipped > 0 && (
                  <>{txnPreview.summary.duplicates_skipped} duplicate categor{txnPreview.summary.duplicates_skipped === 1 ? 'y' : 'ies'} in the file skipped. </>
                )}
                Existing categories will be skipped. No holdings or ticker assignments will be changed.
              </div>
              <div style={{ maxHeight: '400px', overflow: 'auto', border: '1px solid var(--p-333)', borderRadius: '6px' }}>
                <table className="data-table" style={{ fontSize: '0.8rem' }}>
                  <thead>
                    <tr>
                      <th>Category</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(txnPreview.categories || []).map((category, i) => (
                      <tr key={i}>
                        <td style={{ fontWeight: 600 }}>{category.name}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* -- Multi-account positions/activity preview -- */}
          {txnIsMultiAccount && (
            <div style={{ marginTop: '1rem' }}>
              {txnIsMultiPositions && (
                <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer', marginBottom: '0.75rem' }}>
                  <input
                    type="checkbox"
                    checked={txnNavOnly}
                    onChange={(e) => setTxnNavOnly(e.target.checked)}
                  />
                  <strong>Record NAV only</strong>
                  <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginLeft: '0.5rem' }}>
                    (adds a chart snapshot to every mapped portfolio without changing holdings)
                  </span>
                </label>
              )}

              <div className="alert alert-info" style={{ marginBottom: '0.75rem' }}>
                <strong>{txnPreview.summary.accounts}</strong> account{txnPreview.summary.accounts === 1 ? '' : 's'} found
                {txnPreview.as_of && <> as of <strong>{txnPreview.as_of}</strong></>}:{' '}
                {txnIsMultiPositions ? (
                  <>
                    <strong>{txnPreview.summary.holdings}</strong> holdings, total{' '}
                    <strong>{formatMoney(txnPreview.summary.account_value)}</strong>
                    {txnPreview.summary.cash > 0 && (
                      <> including <strong>{formatMoney(txnPreview.summary.cash)}</strong> cash</>
                    )}.
                    {txnPreview.summary.options > 0 && (
                      <> {txnPreview.summary.options} option position{txnPreview.summary.options === 1 ? '' : 's'}{' '}
                        ({formatMoney(txnPreview.summary.options_value)}) are not imported as holdings.</>
                    )}
                  </>
                ) : (
                  <>
                    <strong>{txnPreview.summary.transactions}</strong> transactions —{' '}
                    <strong>{txnPreview.summary.buys}</strong> buys,{' '}
                    <strong>{txnPreview.summary.sells}</strong> sells, and{' '}
                    <strong>{txnPreview.summary.dividends}</strong> dividends.
                    {txnPreview.summary.account_activity > 0 && <> {txnPreview.summary.account_activity} account-level cash/activity records found.</>}
                    {txnPreview.summary.filtered > 0 && <> {txnPreview.summary.filtered} rows filtered out.</>}
                    {txnPreview.summary.drip_detected > 0 && <> {txnPreview.summary.drip_detected} DRIP reinvestments detected.</>}
                    {txnPreview.summary.drip_reversals_cancelled > 0 && <> {txnPreview.summary.drip_reversals_cancelled} DRIP reinvestment{txnPreview.summary.drip_reversals_cancelled === 1 ? '' : 's'} the broker reversed and rebooked at a corrected price left out.</>}
                    {txnPreview.currency_note && <> {txnPreview.currency_note}</>}
                  </>
                )}
              </div>

              {txnMappedAccounts.length < (txnPreview.accounts || []).length && (
                <div className="alert alert-warning" style={{ marginBottom: '0.75rem' }}>
                  {(txnPreview.accounts || []).length - txnMappedAccounts.length} account
                  {(txnPreview.accounts || []).length - txnMappedAccounts.length === 1 ? ' is' : 's are'}{' '}
                  set to skip and will not be imported.
                </div>
              )}
              {brokerDestinations.some(profile => (
                txnDestSelected[String(profile.id)]
                && !fileAccountForProfile(txnPreview.accounts, txnAccountMap, profile.id)
              )) && (
                <div className="alert alert-warning" style={{ marginBottom: '0.75rem' }}>
                  Some selected {multiAccountBrokerLabel} portfolios have no matching account in this file.
                  Pick an account from the list above, or uncheck those portfolios.
                </div>
              )}

              {txnLeftoverAccounts.length > 0 && (
                <div style={{ marginTop: '0.5rem' }}>
                  <h3 style={{ fontSize: '1rem', margin: '0 0 0.5rem' }}>Other accounts in this file</h3>
                  <p style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginBottom: '0.75rem' }}>
                    These {multiAccountBrokerLabel} accounts were not mapped to a selected portfolio. Skip them, create a new
                    portfolio, or point them at one of your accounts above.
                  </p>
                  {txnLeftoverAccounts.map((account) => {
                    const selected = txnAccountMap[account.account_key] ?? ''
                    const summary = account.summary || {}
                    return (
                      <div
                        key={account.account_key}
                        className="card"
                        style={{ marginBottom: '0.75rem', opacity: selected === 'new' ? 1 : 0.75 }}
                      >
                        <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', flexWrap: 'wrap' }}>
                          <div style={{ flex: '1 1 260px', minWidth: 0 }}>
                            <div data-private="" style={{ fontWeight: 600 }}>{account.account_label}</div>
                            <div style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem' }}>
                              {multiAccountSummaryText(summary)}
                            </div>
                          </div>
                          <div style={{ flex: '0 0 auto', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                            <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem' }}>Import into</span>
                            <select
                              value={selected}
                              onChange={(e) => handleLeftoverAccountChange(account.account_key, e.target.value)}
                              style={{ width: '230px' }}
                            >
                              <option value="">Skip this account</option>
                              {(txnPreview.profile_choices || brokerDestinations).map(choice => (
                                <option key={choice.id} value={String(choice.id)}>{choice.name}</option>
                              ))}
                              <option value="new">New portfolio: {account.new_profile_name}</option>
                            </select>
                          </div>
                        </div>
                        {account.match_reason === 'unmatched' && (
                          <div style={{ color: 'var(--p-ffb74d)', fontSize: '0.8rem', marginTop: '0.4rem' }}>
                            No portfolio matched this account by name - choose one above, or create a new portfolio for it.
                          </div>
                        )}
                        {(account.match_reason === 'no_holdings' || account.match_reason === 'no_transactions') && (
                          <div style={{ color: 'var(--p-ffb74d)', fontSize: '0.8rem', marginTop: '0.4rem' }}>
                            This account has no importable {txnIsMultiPositions ? 'holdings' : 'transactions'}, so it was not mapped automatically.
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          )}

          {txnPreview && txnPreview.format_type === 'positions' && (
            <div style={{ marginTop: '1rem' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer', marginBottom: '0.75rem' }}>
                <input
                  type="checkbox"
                  checked={txnNavOnly}
                  onChange={(e) => setTxnNavOnly(e.target.checked)}
                />
                <strong>Record NAV only</strong>
                <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginLeft: '0.5rem' }}>
                  (adds a chart snapshot for the selected NAV date without changing current holdings)
                </span>
              </label>
              {txnPreview.account_name && (
                <div className={txnAccountMismatch ? 'alert alert-error' : 'alert alert-info'} style={{ marginBottom: '0.75rem' }}>
                  File account: <strong data-private="">{txnPreview.account_name}</strong> → importing into <strong>{currentProfileName}</strong>.
                  {txnAccountMismatch && !txnBrokerAccountMismatch && txnPreview.account_match?.message && (
                    <> {txnPreview.account_match.message}</>
                  )}
                </div>
              )}
              <div className="alert alert-info" style={{ marginBottom: '0.75rem' }}>
                <strong>{txnPreview.summary.holdings}</strong> holdings found
                {txnPreview.as_of && <> as of <strong>{txnPreview.as_of}</strong></>}.{' '}
                {txnPreview.summary.options > 0 && (
                  <>{txnPreview.summary.options} options skipped. </>
                )}
                {txnPreview.summary.filtered > 0 && (
                  <>{txnPreview.summary.filtered} rows filtered. </>
                )}
                Total value: <strong>{formatMoney(txnPreview.positions.reduce((s, p) => s + (p.current_value || 0), 0))}</strong>
                {txnPreview.summary.cash != null && Number(txnPreview.summary.cash) !== 0 && (
                  <> Cash: <strong>{formatMoney(txnPreview.summary.cash)}</strong></>
                )}
                {txnPreview.currency_note && <> {txnPreview.currency_note}</>}
                {txnPreview.summary.cash_reported === false && (
                  <> This file lists no cash, so the portfolio&apos;s current cash balance is kept.</>
                )}
                {txnPreview.summary.account_value > 0 && (
                  <> Account value: <strong>{formatMoney(txnPreview.summary.account_value)}</strong></>
                )}
                {txnPreview.summary.cost_basis_missing && (
                  <> Cost basis not provided by file; current value will be used.</>
                )}
              </div>

              <div style={{ maxHeight: '400px', overflow: 'auto', border: '1px solid var(--p-333)', borderRadius: '6px' }}>
                <table className="data-table" style={{ fontSize: '0.8rem' }}>
                  <thead>
                    <tr>
                      <th>Ticker</th>
                      <th>Description</th>
                      <th style={{ textAlign: 'right' }}>Shares</th>
                      <th style={{ textAlign: 'right' }}>Cost/Share</th>
                      <th style={{ textAlign: 'right' }}>Price</th>
                      <th style={{ textAlign: 'right' }}>Mkt Value</th>
                      <th style={{ textAlign: 'right' }}>G/L</th>
                      <th>Type</th>
                    </tr>
                  </thead>
                  <tbody>
                    {txnPreview.positions.map((p, i) => (
                      <tr key={i}>
                        <td style={{ fontWeight: 600 }}>{p.ticker}</td>
                        <td style={{ maxWidth: '200px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.description}</td>
                        <td style={{ textAlign: 'right' }}>{p.quantity.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 4 })}</td>
                        <td style={{ textAlign: 'right' }}>{formatMoney(p.cost_per_share)}</td>
                        <td style={{ textAlign: 'right' }}>{formatMoney(p.current_price, 4)}</td>
                        <td style={{ textAlign: 'right' }}>{formatMoney(p.current_value)}</td>
                        <td style={{ textAlign: 'right', color: (p.gain_or_loss || 0) >= 0 ? 'var(--p-4caf50)' : 'var(--p-f44336)' }}>
                          {formatMoney(p.gain_or_loss || 0)}
                        </td>
                        <td>{p.asset_type}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ── Transactions preview (Snowball) ── */}
          {txnPreview && txnPreview.transactions && txnPreview.format_type !== 'positions' && txnPreview.format_type !== 'positions_multi' && txnPreview.format_type !== 'transactions_multi' && txnPreview.format_type !== 'combined_export' && txnPreview.format_type !== 'categories' && (
            <div style={{ marginTop: '1rem' }}>
              {txnPreview.preserve_positions && txnPreview.preserve_positions_message && (
                <div className="alert alert-info" style={{ marginBottom: '0.75rem' }}>
                  {txnPreview.preserve_positions_message}
                </div>
              )}
              {txnPreview.date_note && (
                <div className="alert alert-warning" style={{ marginBottom: '0.75rem' }}>
                  {txnPreview.date_note}
                </div>
              )}
              <div className="alert alert-info" style={{ marginBottom: '0.75rem' }}>
                <strong>{txnPreview.summary.buys}</strong> buys,{' '}
                <strong>{txnPreview.summary.sells}</strong> sells,{' '}
                <strong>{txnPreview.summary.dividends}</strong> dividends found.{' '}
                {txnPreview.summary.account_activity > 0 && (
                  <>{txnPreview.summary.account_activity} account-level cash/activity records found. </>
                )}
                {txnPreview.summary.filtered > 0 && (
                  <>{txnPreview.summary.filtered} rows filtered out. </>
                )}
                {txnPreview.summary.drip_detected > 0 && (
                  <>{txnPreview.summary.drip_detected} DRIP reinvestments detected. </>
                )}
                {txnPreview.summary.splits_applied > 0 && (
                  <>
                    {(txnPreview.splits || []).length > 0
                      ? `Stock splits restated the earlier rows in post-split shares: ${txnPreview.splits.map((s) => (
                        `${s.ticker} ${s.ratio >= 1 ? `${+s.ratio.toFixed(6)}-for-1` : `1-for-${+(1 / s.ratio).toFixed(6)}`} on ${s.date} (${s.rows_adjusted} row${s.rows_adjusted === 1 ? '' : 's'})`
                      )).join(', ')}.`
                      : `${txnPreview.summary.splits_applied} stock split${txnPreview.summary.splits_applied === 1 ? '' : 's'} restated earlier rows in post-split shares.`}
                  </>
                )}
              </div>

              {txnPlanInvestments.length > 0 && (
                <div className={`alert ${txnPlanTickersMissing ? 'alert-warning' : 'alert-info'}`} style={{ marginBottom: '0.75rem' }}>
                  <strong>{txnPlanTable.title}:</strong> {txnPlanTable.intro}
                  <table className="data-table" style={{ fontSize: '0.8rem', marginTop: '0.6rem' }}>
                    <thead>
                      <tr>
                        <th>{txnPlanTable.itemLabel}</th>
                        <th style={{ textAlign: 'right' }}>Rows</th>
                        <th>{txnPlanTable.tickerLabel}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {txnPlanInvestments.map((item) => {
                        const value = investmentTickers[item.key] || ''
                        const skipped = !value.trim()
                        const valid = skipped || IMPORT_TICKER_RE.test(value.trim().toUpperCase())
                        return (
                          <tr key={item.key} style={skipped ? { opacity: 0.6 } : undefined}>
                            <td>{item.investment}</td>
                            <td style={{ textAlign: 'right' }}>{item.rows}</td>
                            <td>
                              <input
                                type="text"
                                value={value}
                                onChange={(e) => setPlanInvestmentTicker(item, e.target.value)}
                                placeholder="blank = skip"
                                aria-label={`Ticker for ${item.investment}`}
                                aria-invalid={!valid}
                                maxLength={11}
                                style={{ width: '7rem', textTransform: 'uppercase' }}
                              />
                              {skipped && <span style={{ marginLeft: '0.4rem' }}>Skipped</span>}
                              {!skipped && item.ticker_source === 'saved' && value === item.ticker && (
                                <span style={{ marginLeft: '0.4rem', opacity: 0.75 }}>saved</span>
                              )}
                              {item.note && item.ticker_source !== 'saved' && (
                                <div style={{ marginTop: '0.2rem', opacity: 0.75 }}>{item.note}</div>
                              )}
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                  {txnPlanSkipped.length > 0 && !txnPlanAllSkipped && (
                    <div style={{ marginTop: '0.4rem' }}>
                      Skipping {txnPlanSkipped.length} {txnPlanNoun}{txnPlanSkipped.length === 1 ? '' : 's'} ({txnPlanSkipped.reduce((sum, item) => sum + (item.rows || 0), 0)} rows): {txnPlanSkipped.map((item) => item.investment).join(', ')}.
                    </div>
                  )}
                  {txnPlanTickersInvalid && (
                    <div style={{ marginTop: '0.4rem' }}>A ticker is a letter, then up to 10 letters, digits, dots or dashes. Fix the highlighted entry, or clear it to skip that {txnPlanNoun}.</div>
                  )}
                  {txnPlanAllSkipped && (
                    <div style={{ marginTop: '0.4rem' }}>Every {txnPlanNoun} is skipped, so there is nothing to import. Enter a ticker for at least one {txnPlanNoun}.</div>
                  )}
                </div>
              )}

              {(txnPreview.split_warnings || []).length > 0 && (
                <div className="alert alert-warning" style={{ marginBottom: '0.75rem' }}>
                  <strong>
                    {txnPreview.split_warnings.length === 1
                      ? '1 trade looks like it is in pre-split shares.'
                      : `${txnPreview.split_warnings.length} trades look like they are in pre-split shares.`}
                  </strong>{' '}
                  The cost-basis ledger does not adjust for splits, so a pre-split lot next to post-split sales
                  reports false gains and losses. Nothing is converted unless you tick it; leave a row unticked
                  if its figures are already post-split.
                  {txnPreview.split_warnings.map((w) => (
                    <div key={w.index} style={{ marginTop: '0.6rem', paddingTop: '0.5rem', borderTop: '1px solid rgba(255,184,108,0.25)' }}>
                      <div>{convertMoneyText(w.message)}</div>
                      {w.already_in_ledger ? (
                        <div style={{ marginTop: '0.3rem' }}>
                          This row is already in your records as entered, so converting it here would add a second
                          copy. Fix the saved row instead: Edit it in Transaction History, which offers the
                          post-split figures.
                        </div>
                      ) : (
                        <label style={{ display: 'flex', gap: '0.4rem', alignItems: 'center', marginTop: '0.3rem', cursor: 'pointer' }}>
                          <input
                            type="checkbox"
                            checked={!!splitConvert[w.index]}
                            onChange={(e) => setSplitConvert((prev) => ({ ...prev, [w.index]: e.target.checked }))}
                          />
                          Import as {Number(w.suggested_shares).toLocaleString(undefined, { maximumFractionDigits: 6 })} shares
                          @ {formatMoney(w.suggested_price_per_share)}
                          {w.post_split_in_ledger && ' (matches the post-split row already in your records, so it will be skipped as a duplicate)'}
                        </label>
                      )}
                    </div>
                  ))}
                </div>
              )}

              <div style={{ maxHeight: '400px', overflow: 'auto', border: '1px solid var(--p-333)', borderRadius: '6px' }}>
                <table className="data-table" style={{ fontSize: '0.8rem' }}>
                  <thead>
                    <tr>
                      <th>Type</th>
                      <th>Date</th>
                      <th>Ticker</th>
                      <th style={{ textAlign: 'right' }}>Shares</th>
                      <th style={{ textAlign: 'right' }}>Price</th>
                      <th style={{ textAlign: 'right' }}>Amount</th>
                      <th style={{ textAlign: 'right' }}>Fees</th>
                      <th>Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {txnPreview.transactions.slice(0, 100).map((t, i) => (
                      <tr key={i}>
                        <td>
                          <span style={{
                            color: t.type === 'BUY' ? 'var(--p-4caf50)' : t.type === 'SELL' ? 'var(--p-f44336)' : 'var(--p-ffb74d)',
                            fontWeight: 600,
                          }}>
                            {t.type}
                          </span>
                        </td>
                        <td>{t.date}</td>
                        <td style={{ fontWeight: 600 }}>{t.ticker}</td>
                        <td style={{ textAlign: 'right' }}>{formatShares(t.shares)}</td>
                        <td style={{ textAlign: 'right' }}>{formatMoney(t.price_per_share)}</td>
                        <td style={{ textAlign: 'right' }}>
                          {t.dividend_amount != null
                            ? formatMoney(t.dividend_amount)
                            : t.shares != null && t.price_per_share != null
                              ? formatMoney(t.shares * t.price_per_share)
                              : blankValue}
                        </td>
                        <td style={{ textAlign: 'right' }}>{formatMoney(t.fees || 0)}</td>
                        <td style={{ maxWidth: '200px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {(t.notes || '').substring(0, 60)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {txnPreview.transactions.length > 100 && (
                <p style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem', marginTop: '0.5rem' }}>
                  Showing first 100 of {txnPreview.transactions.length} transactions.
                </p>
              )}
            </div>
          )}
          </>
          )}
        </div>
      )}

      {/* ── Results ────────────────────────────────────────────────────── */}
      {/* Generic Positions shows its own beside its buttons, above the watchlist section. */}
      {error && activeTab !== 'generic' && !brokerGenericPositions && (
        <div className="alert alert-error">{error}</div>
      )}
      {result && activeTab !== 'generic' && !brokerGenericPositions && (
        <div className="alert alert-success">
          {result.map((msg, i) => (
            <div key={i}>{msg}</div>
          ))}
          {activeTab === 'txnHistory' && lastImportKind === 'positions' && workflowStep === 'positions' && (
            <div style={{ marginTop: '0.75rem' }}>
              <button type="button" className="btn btn-secondary" onClick={() => selectWorkflowStep('transactions', { scrollIntoView: true })}>
                Next: import transactions
              </button>
            </div>
          )}
          {activeTab === 'txnHistory' && lastImportKind === 'transactions' && workflowStep === 'transactions' && (
            <div style={{ marginTop: '0.75rem' }}>
              <button type="button" className="btn btn-secondary" onClick={() => selectWorkflowStep('refresh', { scrollIntoView: true })}>
                Next: refresh prices
              </button>
            </div>
          )}
        </div>
      )}
      {preservedQuantity && (() => {
        const { items, appliedAccountMap } = preservedQuantity
        const shares = (value) => Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 4 })
        // A single-account file goes to the selected portfolio, so it has to
        // still be the one the counts were kept in.
        const blockedReason = (item) => (
          !appliedAccountMap && (isAggregate || Number(profileId) !== Number(item.profile_id))
            ? `Switch back to ${item.profile_name || 'that portfolio'} to use this.`
            : ''
        )
        const allBlocked = items.some((item) => blockedReason(item))
        return (
          <div className="alert alert-warning">
            <strong>
              {items.length === 1
                ? 'The file\'s share count was not applied to 1 holding.'
                : `The file's share count was not applied to ${items.length} holdings.`}
            </strong>
            <div style={{ marginTop: '0.35rem' }}>
              The file shows a large drop that no recorded sale explains, so the portfolio kept its
              existing count. If you sold these shares, import this account&apos;s transactions next:
              once the sale is recorded, the broker&apos;s count is used automatically. If the file is
              right for another reason, take the broker&apos;s count now. A transfer missing from the
              transaction history, or a buy there that should not be, can also cause this.
            </div>
            <table style={{ marginTop: '0.75rem', borderCollapse: 'collapse', fontSize: '0.9rem' }}>
              <thead>
                <tr style={{ textAlign: 'left' }}>
                  <th style={{ padding: '0.25rem 1rem 0.25rem 0' }}>Ticker</th>
                  {appliedAccountMap && <th style={{ padding: '0.25rem 1rem 0.25rem 0' }}>Portfolio</th>}
                  <th style={{ padding: '0.25rem 1rem 0.25rem 0', textAlign: 'right' }}>File says</th>
                  <th style={{ padding: '0.25rem 1rem 0.25rem 0', textAlign: 'right' }}>Kept</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={`${item.profile_id}:${item.ticker}`}>
                    <td style={{ padding: '0.25rem 1rem 0.25rem 0', fontWeight: 600 }}>{item.ticker}</td>
                    {appliedAccountMap && (
                      <td style={{ padding: '0.25rem 1rem 0.25rem 0' }}>{item.profile_name}</td>
                    )}
                    <td style={{ padding: '0.25rem 1rem 0.25rem 0', textAlign: 'right' }}>{shares(item.imported_quantity)}</td>
                    <td style={{ padding: '0.25rem 1rem 0.25rem 0', textAlign: 'right' }}>{shares(item.kept_quantity)}</td>
                    <td style={{ padding: '0.25rem 0' }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        disabled={acceptingBrokerCount || txnImporting || Boolean(blockedReason(item))}
                        title={blockedReason(item) || undefined}
                        onClick={() => acceptBrokerCount([item])}
                      >
                        Use broker count
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {items.length > 1 && (
              <div style={{ marginTop: '0.75rem' }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={acceptingBrokerCount || txnImporting || allBlocked}
                  onClick={() => acceptBrokerCount(items)}
                >
                  {acceptingBrokerCount
                    ? <><span className="spinner" /> Applying...</>
                    : `Use broker count for all ${items.length}`}
                </button>
              </div>
            )}
            {allBlocked && (
              <div style={{ marginTop: '0.5rem', fontSize: '0.85rem' }}>
                {blockedReason(items.find((item) => blockedReason(item)))}
              </div>
            )}
          </div>
        )
      })()}

      {/* ── Cost Basis Repair ─────────────────────────────────────────── */}
      <div className="card" style={{ marginTop: '1.5rem' }}>
        <h3>Realized Gain Repair</h3>
        <p style={{ color: 'var(--text-dim-2)', marginBottom: '0.5rem', fontSize: '0.9rem' }}>
          A sale whose cost basis could not be established used to be priced at zero, so its
          entire proceeds were booked as capital gain. That happened to shares transferred in
          from another broker, to sales that followed a transfer out, and to cash sweep funds.
          This rebuilds the gain or loss on every past sale from your transaction history.
        </p>
        <p style={{ color: 'var(--text-dim-2)', marginBottom: '0.75rem', fontSize: '0.9rem' }}>
          <strong style={{ color: 'var(--p-ffb86c)' }}>Expect your realized gains to go down.</strong>{' '}
          The inflated gains were wrong. Most sales get a correct basis, but where none can be
          recovered — usually because more shares were sold than the imported purchase history
          covers — the gain is left blank rather than invented, and the Annual Tax Report leaves
          those out of its totals. Only the recorded gain is rewritten: shares, prices, and
          holdings are untouched, and a database backup is taken first.
        </p>

        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <button
            className="btn btn-secondary"
            disabled={basisChecking || basisRepairing}
            onClick={checkCostBasis}
          >
            {basisChecking ? 'Checking...' : 'Check for Problems'}
          </button>
          <button
            className="btn btn-primary"
            disabled={basisChecking || basisRepairing}
            onClick={repairCostBasis}
          >
            {basisRepairing ? 'Recalculating...' : 'Recalculate Realized Gains'}
          </button>
        </div>

        {basisError && (
          <div className="alert alert-error" style={{ marginTop: '0.75rem' }}>{basisError}</div>
        )}

        {basisReport && (
          <div style={{
            marginTop: '0.75rem', padding: '0.75rem 1rem', borderRadius: 4,
            background: 'var(--surface-2, rgba(255,255,255,0.04))',
            border: '1px solid var(--border)', fontSize: '0.88rem',
          }}>
            {basisReport.counts?.full_proceeds_sells > 0 ? (
              <div style={{ marginBottom: '0.4rem' }}>
                <strong style={{ color: 'var(--p-ffb86c)' }}>
                  {basisReport.counts.full_proceeds_sells} sale
                  {basisReport.counts.full_proceeds_sells === 1 ? '' : 's'} report their entire
                  proceeds as profit
                </strong>{' '}
                ({formatMoney(basisReport.full_proceeds_sells?.proceeds)} across{' '}
                {(basisReport.full_proceeds_sells?.tickers || []).join(', ') || 'no tickers'}).
                That is what a sale costed against a missing basis looks like. If the basis
                really was zero, no repair is needed.
              </div>
            ) : (
              <div style={{ marginBottom: '0.4rem', color: 'var(--p-81c784)' }}>
                No sale is reporting its entire proceeds as profit. Nothing looks outstanding.
              </div>
            )}
            {basisReport.counts?.unresolved > 0 && (
              <div style={{ marginBottom: '0.4rem' }}>
                {basisReport.counts.unresolved} transferred-in lot
                {basisReport.counts.unresolved === 1 ? '' : 's'} on closed positions
                {' '}({[...new Set((basisReport.unresolved || []).map(u => u.ticker))].join(', ')})
                {' '}{basisReport.counts.unresolved === 1 ? 'has' : 'have'} no basis left to read
                and {basisReport.counts.unresolved === 1 ? 'needs' : 'need'} a cost per share
                entered by hand. Recalculating cannot price those.
              </div>
            )}
            {basisReport.counts?.resolved > 0 && (
              <div style={{ marginBottom: '0.4rem', color: 'var(--text-dim-2)' }}>
                {basisReport.counts.resolved} transferred-in lot
                {basisReport.counts.resolved === 1 ? '' : 's'} can be priced automatically from
                the position they are still held in.
              </div>
            )}
            <div style={{ color: 'var(--text-dim-2)' }}>
              Recalculating replays {basisReport.counts?.positions_to_replay || 0} position
              {basisReport.counts?.positions_to_replay === 1 ? '' : 's'} — every position with a
              sell, because only the replay reveals which ones were affected.
            </div>
          </div>
        )}

        {basisResult && (
          <div className="alert alert-success" style={{ marginTop: '0.75rem' }}>
            <div>
              Replayed {basisResult.repaired_positions} position
              {basisResult.repaired_positions === 1 ? '' : 's'}.{' '}
              {basisResult.corrected_sells > 0
                ? `Corrected ${basisResult.corrected_sells} sale${basisResult.corrected_sells === 1 ? '' : 's'} that had been reporting ${formatMoney(basisResult.corrected_proceeds)} of proceeds as profit.`
                : 'No sale needed correcting.'}
            </div>
            {basisResult.sells_still_unpriced > 0 && (
              <div style={{ marginTop: '0.4rem' }}>
                {basisResult.sells_newly_unpriced > 0 && (
                  <>{basisResult.sells_newly_unpriced} sale
                    {basisResult.sells_newly_unpriced === 1 ? '' : 's'} that previously showed a
                    gain now show none, because no cost basis for them exists to compute one
                    from. </>
                )}
                {basisResult.sells_still_unpriced} sale
                {basisResult.sells_still_unpriced === 1 ? '' : 's'} in total report no gain, and
                the Annual Tax Report excludes them from its totals.
                {basisResult.transfer_lots_needing_basis > 0 && (
                  <> {basisResult.transfer_lots_needing_basis} of these
                    {' '}{basisResult.transfer_lots_needing_basis === 1 ? 'is a' : 'are'}
                    {' '}transferred-in lot
                    {basisResult.transfer_lots_needing_basis === 1 ? '' : 's'}
                    {' '}({[...new Set((basisResult.unresolved || []).map(u => u.ticker))].join(', ')})
                    {' '}you can fix by setting the price per share on that buy in Manage
                    Holdings.</>
                )}
                {' '}The rest are positions where more shares were sold than the imported
                purchase history covers — importing the missing buys is what fixes those.
              </div>
            )}
            {basisResult.positions_needing_basis?.length > 0 && (
              <div style={{ marginTop: '0.5rem' }}>
                <div style={{ fontSize: '0.82rem', color: 'var(--text-dim-2)', marginBottom: '0.3rem' }}>
                  Open a position to see what it needs — most are closed, so they are not on the
                  holdings table:
                </div>
                <div style={{ display: 'flex', gap: '0.3rem', flexWrap: 'wrap' }}>
                  {basisResult.positions_needing_basis.slice(0, 24).map(p => (
                    <a
                      key={`${p.ticker}-${p.profile_id}`}
                      href={`#/holdings?txn=${encodeURIComponent(p.ticker)}`}
                      className="btn btn-secondary"
                      style={{ padding: '0.15rem 0.45rem', fontSize: '0.76rem', textDecoration: 'none' }}
                      title={`${p.unpriced_sells} sale${p.unpriced_sells === 1 ? '' : 's'} · ${p.profile_name || 'account ' + p.profile_id}`}
                    >
                      {p.ticker}
                    </a>
                  ))}
                  {basisResult.positions_needing_basis.length > 24 && (
                    <span style={{ fontSize: '0.76rem', color: 'var(--text-dim-2)', alignSelf: 'center' }}>
                      +{basisResult.positions_needing_basis.length - 24} more
                    </span>
                  )}
                </div>
              </div>
            )}
            <div style={{ marginTop: '0.4rem' }}>
              {basisResult.backup_failed
                ? <span style={{ color: 'var(--p-ffb86c)' }}>
                    Warning: the database backup could not be written, so this ran without one.
                    The recalculation is rebuilt from your transactions and can be run again,
                    but check your disk space before the next import.
                  </span>
                : <span style={{ color: 'var(--text-dim-2)' }}>
                    Backup saved as {basisResult.backup}.
                  </span>}
            </div>
          </div>
        )}
      </div>

      {/* ── Records check ─────────────────────────────────────────────── */}
      <RecordsCheck />

      {/* ── Backup / Restore ──────────────────────────────────────────── */}
      {backups.length > 0 && <DatabaseBackups backups={backups} loadBackups={loadBackups} />}
    </div>
  )
}
