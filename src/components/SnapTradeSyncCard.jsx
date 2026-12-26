import React, { useEffect, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'

// Owner's copy only (src/features.js, docs/snaptrade-personal.md). Nothing is
// written until the user ticks changes and confirms. The apply request names
// tickers only; the backend reads SnapTrade again and writes Schwab's numbers,
// skipping anything that changed since this review.
const dim = { color: 'var(--text-dim)', fontSize: '0.78rem' }
const cell = { padding: '4px 8px', borderBottom: '1px solid var(--border)', textAlign: 'right', whiteSpace: 'nowrap' }
const left = { ...cell, textAlign: 'left', whiteSpace: 'normal' }
const ACTION = { changed: 'update', new: 'add', missing: 'remove' }
const LABEL = { changed: 'Share count differs', new: 'Only at Schwab', missing: 'Not at Schwab', not_supported: 'Not synced', ambiguous: 'Two spellings' }

const shares = (value) => (value === null || value === undefined ? '—' : value.toLocaleString(undefined, { maximumFractionDigits: 6 }))
const usd = (value) => (value === null || value === undefined ? '—'
  : new Intl.NumberFormat(undefined, { style: 'currency', currency: 'USD' }).format(value))
const signed = (value, format) => (value === null || value === undefined ? '—' : `${value > 0 ? '+' : ''}${format(value)}`)
const when = (iso) => {
  if (!iso) return null
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? null : date.toLocaleString()
}

/** Which rows start ticked: share-count updates and cash. Adding and removing must be ticked by hand. */
function defaultChoice(plan) {
  const choice = {}
  for (const account of plan.accounts) {
    for (const row of account.rows) {
      if (row.applicable) choice[`${account.profile_id}:${row.ticker}`] = row.status === 'changed'
    }
    if (account.cash?.applicable) choice[`${account.profile_id}:cash`] = true
  }
  return choice
}

function describe(account, row) {
  if (row.status === 'changed') return `${account.portfolio} ${row.ticker}: ${shares(row.app_quantity)} → ${shares(row.schwab_quantity)} shares`
  if (row.status === 'new') return `${account.portfolio} ${row.ticker}: add ${shares(row.schwab_quantity)} shares at ${usd(row.schwab_cost_per_share)}/share`
  return `${account.portfolio} ${row.ticker}: remove the holding (transactions are kept)`
}

function AccountPlan({ account, choice, setChoice, busy }) {
  const differences = account.rows.filter(row => row.status !== 'match')
  const matches = account.rows.length - differences.length
  const toggle = (key) => setChoice(c => ({ ...c, [key]: !c[key] }))
  const cash = account.cash
  return (
    <div style={{ marginTop: '0.9rem', paddingTop: '0.7rem', borderTop: '1px solid var(--border)' }}>
      <strong style={{ color: 'var(--text-strong)' }}>{account.portfolio}</strong>
      <span style={{ ...dim, marginLeft: 8 }}>
        {account.account_name}{account.account ? ` · ${account.account}` : ''}
        {when(account.shares_as_of) && ` · Schwab data as of ${when(account.shares_as_of)}`}
        {` · last Schwab import ${when(account.last_import_at) || 'never'}`}
      </span>
      {account.errors.map(error => <div key={error} className="alert alert-error" role="status" style={{ marginTop: 6 }}>{error}</div>)}
      {account.blocked && <div className="alert alert-error" role="status" style={{ marginTop: 6 }}>{account.blocked}</div>}
      {!account.blocked && account.shares_note && <div className="alert alert-info" role="status" style={{ marginTop: 6 }}>{account.shares_note}</div>}

      {differences.length === 0 ? (
        <div style={{ ...dim, marginTop: 6 }}>Share counts match Schwab{matches ? ` for all ${matches} holdings` : ''}.</div>
      ) : (
        <div style={{ overflowX: 'auto', marginTop: 6 }}>
          <table style={{ borderCollapse: 'collapse', fontSize: '0.8rem', width: '100%' }}>
            <thead>
              <tr>
                <th style={{ ...cell, width: 28 }}>Apply</th>
                <th style={left}>Ticker</th>
                <th style={cell}>In the app</th>
                <th style={cell}>At Schwab</th>
                <th style={cell}>Difference</th>
                <th style={cell}>Cost / share</th>
                <th style={cell}>Total cost after</th>
                <th style={left}>Note</th>
              </tr>
            </thead>
            <tbody>
              {differences.map(row => {
                const key = `${account.profile_id}:${row.ticker}`
                const cost = row.status === 'new' ? row.schwab_cost_per_share : row.cost_per_share
                const total = row.status === 'new' && cost !== null && row.schwab_quantity !== null
                  ? cost * row.schwab_quantity : row.status === 'missing' ? null : row.new_total_cost
                return (
                  <tr key={key}>
                    <td style={cell}>
                      <input type="checkbox" aria-label={`Apply ${row.ticker}`} checked={!!choice[key]}
                        disabled={busy || !row.applicable} onChange={() => toggle(key)} />
                    </td>
                    <td style={left} title={row.description || ''}>{row.ticker}</td>
                    <td style={cell}>{shares(row.app_quantity)}</td>
                    <td style={cell}>{shares(row.schwab_quantity)}</td>
                    <td style={cell}>{signed(row.difference, shares)}</td>
                    <td style={cell}>{usd(cost)}</td>
                    <td style={cell}>{usd(total)}</td>
                    <td style={{ ...left, ...dim }}>{LABEL[row.status]}{row.reason ? `: ${row.reason}` : ''}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {matches > 0 && <div style={{ ...dim, marginTop: 4 }}>{matches} other holding(s) already match Schwab.</div>}
        </div>
      )}

      {account.skipped.length > 0 && (
        <div style={{ ...dim, marginTop: 4 }}>
          Left to the file imports: {account.skipped.map(s => `${s.symbol} (${s.reason})`).join('; ')}.
        </div>
      )}

      {cash && (
        <label style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', marginTop: 8, fontSize: '0.85rem' }}>
          <input type="checkbox" checked={!!choice[`${account.profile_id}:cash`]} disabled={busy || !cash.applicable}
            onChange={() => toggle(`${account.profile_id}:cash`)} />
          <span>
            Cash: app {usd(cash.app)} · Schwab {usd(cash.schwab)}
            {cash.status === 'match' ? ' · matches' : ` · ${signed(cash.difference, usd)}`}
            {cash.reason && <span style={{ ...dim, marginLeft: 6 }}>{cash.reason}</span>}
          </span>
        </label>
      )}
      {!cash && account.cash_note && <div style={{ ...dim, marginTop: 6 }}>Cash: {account.cash_note}</div>}
    </div>
  )
}

/** Review Schwab's share counts and cash (through SnapTrade) and apply the chosen ones. */
export default function SnapTradeSyncCard() {
  const pf = useProfileFetch()
  const [ready, setReady] = useState(false)
  const [plan, setPlan] = useState(null)
  const [choice, setChoice] = useState({})
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState(null)

  useEffect(() => {
    let active = true
    pf('/api/snaptrade/provider')
      .then(r => r.json())
      .then(data => { if (active) setReady(!!(data && data.ready && data.sdk_installed)) })
      .catch(() => {})
    return () => { active = false }
    // The SnapTrade key belongs to the installation, not to the selected portfolio.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const check = async (keepStatus = false) => {
    setBusy(true)
    if (!keepStatus) setStatus(null)
    try {
      const response = await pf('/api/snaptrade/sync')
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.error || 'Schwab could not be checked through SnapTrade.')
      setPlan(data)
      setChoice(defaultChoice(data))
    } catch (error) {
      setPlan(null)
      setStatus({ type: 'error', msg: error.message })
    } finally {
      setBusy(false)
    }
  }

  const chosen = []
  const body = { accounts: [] }
  for (const account of plan?.accounts || []) {
    const items = account.rows
      .filter(row => row.applicable && choice[`${account.profile_id}:${row.ticker}`])
      .map(row => {
        chosen.push(describe(account, row))
        return { ticker: row.ticker, action: ACTION[row.status], app_quantity: row.app_quantity, schwab_quantity: row.schwab_quantity }
      })
    const cash = !!(account.cash?.applicable && choice[`${account.profile_id}:cash`])
    if (cash) chosen.push(`${account.portfolio} cash: ${usd(account.cash.app)} → ${usd(account.cash.schwab)}`)
    if (items.length || cash) {
      body.accounts.push({
        profile_id: account.profile_id, items, cash,
        expected_cash: cash ? { app: account.cash.app, schwab: account.cash.schwab } : undefined,
      })
    }
  }

  const apply = async () => {
    const list = chosen.slice(0, 25).join('\n') + (chosen.length > 25 ? `\n…and ${chosen.length - 25} more` : '')
    if (!window.confirm(`Apply these ${chosen.length} change(s) from Schwab?\n\n${list}\n\nA backup is made first. No transactions are added or changed.`)) return
    setBusy(true)
    setStatus(null)
    let ok = false
    try {
      const response = await pf('/api/snaptrade/sync/apply', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.error || 'The Schwab sync could not be applied.')
      const parts = [`Applied ${data.applied.length} change(s) from Schwab.`]
      if (data.skipped.length) parts.push(`Skipped: ${data.skipped.join(' ')}`)
      if (data.warning) parts.push(data.warning)
      setStatus({ type: data.skipped.length || data.warning ? 'info' : 'success', msg: parts.join(' ') })
      ok = true
    } catch (error) {
      setStatus({ type: 'error', msg: error.message })
    } finally {
      setBusy(false)
    }
    if (ok) await check(true)
  }

  if (!ready) return null
  return (
    <div className="card">
      <h2>Sync from Schwab</h2>
      <p style={{ color: 'var(--text-dim-2)', marginBottom: '0.75rem', fontSize: '0.9rem' }}>
        Your own copy only. Compares Schwab&apos;s share counts and cash, through SnapTrade, with Owner&apos;s Schwab
        portfolios. Nothing changes until you tick what to apply. A share count is set the way a Holdings edit sets it:
        cost per share stays, total cost follows the shares, and no transaction is written. When your last Schwab file
        import is newer than SnapTrade&apos;s data, the import&apos;s numbers stay.
      </p>
      {status && <div className={`alert alert-${status.type}`} role="status" style={{ marginBottom: '0.75rem' }}>{status.msg}</div>}
      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
        <button className="btn btn-secondary" type="button" disabled={busy} onClick={() => check()}>
          {busy && !plan ? 'Checking…' : plan ? 'Check again' : 'Check Schwab for changes'}
        </button>
        {plan && (
          <button className="btn btn-primary" type="button" disabled={busy || chosen.length === 0} onClick={apply}>
            Apply {chosen.length} selected
          </button>
        )}
      </div>
      {plan && (
        <div style={{ marginTop: '0.8rem' }}>
          <div style={dim}>
            Retrieved {when(plan.retrieved_at)}.
            {plan.skipped_other_brokerages + plan.skipped_not_owner > 0 &&
              ` ${plan.skipped_other_brokerages + plan.skipped_not_owner} other SnapTrade account(s) are not Owner's Schwab portfolios and were not read.`}
          </div>
          {plan.accounts.length === 0 ? (
            <div style={{ ...dim, marginTop: 6 }}>No SnapTrade account matched a Schwab portfolio in Owner.</div>
          ) : plan.accounts.map(account => (
            <AccountPlan key={account.profile_id} account={account} choice={choice} setChoice={setChoice} busy={busy} />
          ))}
        </div>
      )}
    </div>
  )
}
