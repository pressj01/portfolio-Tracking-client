import React, { useCallback, useEffect, useId, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'

// Owner's copy only (src/features.js, docs/snaptrade-personal.md). The browser
// never receives the Consumer Key: only a masked Client ID comes back.
const KEY_URL = 'https://dashboard.snaptrade.com/api-key'
const fieldLabel = { display: 'block', color: 'var(--text-dim)', fontSize: '0.8rem', margin: '0.7rem 0 5px' }
const wide = { width: '100%', boxSizing: 'border-box' }
const dim = { color: 'var(--text-dim)', fontSize: '0.78rem' }
const cell = { padding: '4px 8px', borderBottom: '1px solid var(--border)', textAlign: 'right', whiteSpace: 'nowrap' }

/** Amount in the currency SnapTrade reported. Never assumes USD. */
function money(amount, currency) {
  if (amount === null || amount === undefined) return '—'
  if (!currency) return `${amount.toLocaleString(undefined, { maximumFractionDigits: 2 })} (currency not reported)`
  try {
    return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(amount)
  } catch {
    return `${amount.toLocaleString(undefined, { maximumFractionDigits: 2 })} ${currency}`
  }
}

const when = (iso) => {
  if (!iso) return null
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? null : date.toLocaleString()
}

function AccountView({ account }) {
  const { balances, positions } = account
  return (
    <div style={{ marginTop: '0.9rem', paddingTop: '0.7rem', borderTop: '1px solid var(--border)' }}>
      <strong style={{ color: 'var(--text-strong)' }}>{account.portfolio}</strong>
      <span style={{ ...dim, marginLeft: 8 }}>
        {account.institution} · {account.name}{account.masked_number ? ` · ${account.masked_number}` : ''}
        {account.status && account.status !== 'open' ? ` · ${account.status}` : ''}
      </span>
      {account.connection_disabled && (
        <div className="alert alert-error" role="status" style={{ marginTop: 6 }}>
          This Schwab connection is broken, so SnapTrade shows its last saved data. Reconnect it in your SnapTrade dashboard.
        </div>
      )}
      {account.errors.map(error => (
        <div key={error} className="alert alert-error" role="status" style={{ marginTop: 6 }}>{error}</div>
      ))}
      {balances && (
        <div style={{ fontSize: '0.85rem', marginTop: 6 }}>
          Net value <strong>{money(balances.net_value?.amount, balances.net_value?.currency)}</strong>
          {balances.cash.length > 0 && <> · Cash {balances.cash.map(c => money(c.amount, c.currency)).join(', ')}</>}
          {balances.buying_power.length > 0 && <> · Buying power {balances.buying_power.map(b => money(b.amount, b.currency)).join(', ')}</>}
          {when(balances.as_of) && <span style={{ ...dim, marginLeft: 8 }}>SnapTrade data as of {when(balances.as_of)}</span>}
        </div>
      )}
      {positions && (positions.positions.length === 0 ? (
        <div style={{ ...dim, marginTop: 6 }}>No positions in this account.</div>
      ) : (
        <div style={{ overflowX: 'auto', marginTop: 6 }}>
          <table style={{ borderCollapse: 'collapse', fontSize: '0.8rem', width: '100%' }}>
            <thead>
              <tr>
                <th style={{ ...cell, textAlign: 'left' }}>Symbol</th>
                <th style={cell}>Units</th>
                <th style={cell}>Price</th>
                <th style={cell}>Market value</th>
                <th style={cell}>Cost basis</th>
              </tr>
            </thead>
            <tbody>
              {positions.positions.map((p, index) => (
                <tr key={`${p.symbol}-${index}`}>
                  <td style={{ ...cell, textAlign: 'left' }} title={p.description || ''}>{p.symbol}</td>
                  <td style={cell}>{p.units ?? '—'}</td>
                  <td style={cell}>{money(p.price, p.currency)}</td>
                  <td style={cell}>{money(p.market_value, p.currency)}</td>
                  <td style={cell}>{money(p.cost_basis, p.currency)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </div>
  )
}

/** SnapTrade Personal: a read-only view of the Owner's Schwab accounts. */
export default function SnapTradeSettingsCard() {
  const pf = useProfileFetch()
  const uid = useId()
  const [provider, setProvider] = useState({ key_configured: false, enabled: false, ready: false, sdk_installed: true })
  const [clientId, setClientId] = useState('')
  const [consumerKey, setConsumerKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState(null)
  const [view, setView] = useState({ loading: true, data: null, error: null })

  // The request alone, with no state change, so an effect can wait on it.
  const requestAccounts = useCallback(async () => {
    try {
      const response = await pf('/api/snaptrade/accounts')
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.error || 'SnapTrade could not be reached.')
      return { loading: false, data, error: null }
    } catch (error) {
      return { loading: false, data: null, error: error.message }
    }
    // The key belongs to the installation, not to the selected portfolio.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    let active = true
    pf('/api/snaptrade/provider')
      .then(r => r.json())
      .then(data => { if (active && data && !data.error) setProvider(data) })
      .catch(() => {})
    return () => { active = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Turned on with a key saved: connect automatically.
  useEffect(() => {
    if (!provider.ready || !provider.sdk_installed) return undefined
    let active = true
    requestAccounts().then(next => { if (active) setView(next) })
    return () => { active = false }
  }, [provider.ready, provider.sdk_installed, requestAccounts])

  const refreshAccounts = async () => {
    setView(v => ({ ...v, loading: true, error: null }))
    setView(await requestAccounts())
  }

  const send = async (body, done) => {
    setBusy(true)
    setStatus(null)
    try {
      const response = await pf('/api/snaptrade/provider', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.error || 'The SnapTrade request failed.')
      setProvider(data)
      if (done) setStatus({ type: 'success', msg: done })
      return true
    } catch (error) {
      setStatus({ type: 'error', msg: error.message })
      return false
    } finally {
      setBusy(false)
    }
  }

  const saveKey = () => send({ client_id: clientId.trim(), consumer_key: consumerKey.trim() }, 'Your SnapTrade key is saved.')
    .then(ok => { if (ok) { setClientId(''); setConsumerKey('') } })
  const removeKey = () => send({ clear_key: true }, 'The SnapTrade key was removed from this computer.')
  const toggle = (enabled) => send({ enabled })

  // Switched off or key removed: hide what was loaded earlier.
  const live = provider.ready && provider.sdk_installed
  const data = live ? view.data : null
  const typed = clientId.trim() && consumerKey.trim()
  return (
    <div className="card">
      <h2>SnapTrade (Owner&apos;s Schwab accounts)</h2>
      <p style={{ color: 'var(--text-dim-2)', marginBottom: '0.75rem', fontSize: '0.9rem' }}>
        Your own copy only: this never ships in the installer. With your SnapTrade <strong>Personal</strong> key, the app
        reads the balances and positions of the Schwab accounts in <strong>Owner</strong>. Prices still come from
        Tiingo or Yahoo; when they have no price for one of these holdings, a refresh uses Schwab&apos;s instead. Every
        other portfolio, including Adam and Kayden, keeps working the way it does now. This only reads data and cannot
        place orders.
      </p>

      {status && <div className={`alert alert-${status.type}`} role="status" style={{ marginBottom: '0.75rem' }}>{status.msg}</div>}
      {!provider.sdk_installed && (
        <div className="alert alert-error" role="status" style={{ marginBottom: '0.75rem' }}>
          The SnapTrade SDK is not installed. Run <code>py -m pip install {provider.sdk_package || 'snaptrade-python-sdk'}</code> and restart the app.
        </div>
      )}

      <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.65rem', cursor: provider.key_configured ? 'pointer' : 'default' }}>
        <input type="checkbox" checked={provider.enabled} disabled={busy || !provider.key_configured}
          onChange={event => toggle(event.target.checked)} style={{ marginTop: 3 }} />
        <span>
          <strong style={{ color: 'var(--text-strong)' }}>Connect to SnapTrade automatically</strong>
          <span style={{ display: 'block', ...dim, marginTop: 3 }}>
            {provider.key_configured ? 'When on, the accounts below load each time you open Settings.' : 'Save your key first.'}
          </span>
        </span>
      </label>

      <label htmlFor={`${uid}-st-client`} style={fieldLabel}>Client ID</label>
      <input id={`${uid}-st-client`} type="password" autoComplete="off" value={clientId} disabled={busy} style={wide}
        placeholder={provider.masked_client_id || 'Paste your SnapTrade Client ID'} onChange={event => setClientId(event.target.value)} />
      <label htmlFor={`${uid}-st-key`} style={fieldLabel}>Consumer Key</label>
      <input id={`${uid}-st-key`} type="password" autoComplete="off" value={consumerKey} disabled={busy} style={wide}
        placeholder={provider.key_configured ? 'Saved' : 'Paste your SnapTrade Consumer Key'} onChange={event => setConsumerKey(event.target.value)} />
      <div style={{ ...dim, marginTop: 5 }}>
        Get a Personal key from <a href={KEY_URL} target="_blank" rel="noreferrer">your SnapTrade dashboard</a>, where you also
        connect Schwab. Both values stay in this computer&apos;s database. Never share them: the key can see your brokerage accounts.
      </div>
      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.8rem' }}>
        <button className="btn btn-primary" type="button" disabled={busy || !typed} onClick={saveKey}>Save SnapTrade key</button>
        {provider.key_configured && <button className="btn" type="button" disabled={busy} onClick={removeKey}>Remove SnapTrade key</button>}
        {provider.ready && provider.sdk_installed && (
          <button className="btn btn-secondary" type="button" disabled={view.loading} onClick={refreshAccounts}>
            {view.loading ? 'Loading…' : 'Refresh accounts'}
          </button>
        )}
      </div>

      {live && view.error && <div className="alert alert-error" role="status" style={{ marginTop: '0.8rem' }}>{view.error}</div>}
      {data && (
        <div style={{ marginTop: '0.8rem' }}>
          <div style={dim}>
            Retrieved {when(data.retrieved_at)}.
            {data.skipped_other_brokerages + data.skipped_not_owner > 0 &&
              ` ${data.skipped_other_brokerages + data.skipped_not_owner} other account(s) on SnapTrade are not in Owner's Schwab portfolios and were skipped.`}
          </div>
          {data.partial && <div className="alert alert-error" role="status" style={{ marginTop: 6 }}>Some data could not be loaded. What did load is shown.</div>}
          {data.broken_connections.map(c => (
            <div key={c.id} className="alert alert-error" role="status" style={{ marginTop: 6 }}>
              {c.name} connection is broken. Reconnect it in your SnapTrade dashboard.
            </div>
          ))}
          {data.accounts.length === 0 ? (
            <div style={{ ...dim, marginTop: 6 }}>
              No SnapTrade account matched a Schwab portfolio in Owner
              {data.owner_portfolios.length ? ` (${data.owner_portfolios.join(', ')})` : ''}. An account matches by the last
              digits recorded from its Schwab imports.
            </div>
          ) : data.accounts.map(account => <AccountView key={account.id} account={account} />)}
        </div>
      )}
    </div>
  )
}
