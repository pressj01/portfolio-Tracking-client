import React, { useEffect, useId, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'

const KEY_URL = 'https://www.alphavantage.co/support/#api-key'
const PREMIUM_URL = 'https://www.alphavantage.co/premium/'
const TERMS_URL = 'https://www.alphavantage.co/terms_of_service/'
const ENDPOINT = '/api/alpha-vantage/provider'

/** The user's own Alpha Vantage key: backup analyst estimates when Yahoo has none. */
export default function AlphaVantageSettingsCard() {
  const pf = useProfileFetch()
  const inputId = `${useId()}-alpha-vantage-api-key`
  const [provider, setProvider] = useState({ key_configured: false, key_valid: false, masked_key: null, paid_plan: false, usage: null })
  const [paidPlan, setPaidPlan] = useState(false)
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState(null)

  useEffect(() => {
    let active = true
    pf(ENDPOINT)
      .then(r => r.json())
      .then(data => {
        if (!active || !data || data.error) return
        setProvider(data)
        setPaidPlan(Boolean(data.paid_plan))
      })
      .catch(() => {})
    return () => { active = false }
    // The key belongs to the installation, not to the selected portfolio.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const send = async (body, successMessage) => {
    setBusy(true)
    setStatus(null)
    try {
      const response = await pf(ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.error || 'Could not update the Alpha Vantage key.')
      if (!body.test_only) {
        setProvider(data)
        setPaidPlan(Boolean(data.paid_plan))
        setKey('')
      }
      setStatus({ type: 'success', msg: successMessage })
    } catch (error) {
      setStatus({ type: 'error', msg: error.message })
    } finally {
      setBusy(false)
    }
  }

  const typed = key.trim()
  const planChanged = provider.key_valid && paidPlan !== Boolean(provider.paid_plan)
  const usage = provider.usage
  return (
    <div className="card">
      <h2>Alpha Vantage Analyst Estimates</h2>
      <p style={{ color: 'var(--text-dim-2)', marginBottom: '0.75rem', fontSize: '0.9rem' }}>
        Optional. Yahoo supplies analyst earnings and revenue estimates. With your own Alpha Vantage key,
        the app asks Alpha Vantage whenever Yahoo has none for a stock on the Fundamentals tab. Tiingo and Yahoo
        keep supplying everything else.
      </p>

      {status && <div className={`alert alert-${status.type}`} style={{ marginBottom: '0.75rem' }}>{status.msg}</div>}

      <div style={{ marginBottom: '0.9rem', padding: '0.75rem 0.8rem', border: '1px solid var(--border)', borderRadius: 6, background: 'var(--surface-sunken)', fontSize: '0.82rem' }}>
        <div>
          <strong style={{ color: 'var(--text-strong)' }}>Free key (25 requests a day):</strong>{' '}
          <a href={KEY_URL} target="_blank" rel="noreferrer">Sign up at Alpha Vantage</a>
        </div>
        <div style={{ marginTop: 5 }}>
          <strong style={{ color: 'var(--text-strong)' }}>Paid plans (no daily limit):</strong>{' '}
          <a href={PREMIUM_URL} target="_blank" rel="noreferrer">See plans and prices</a>
        </div>
        <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginTop: 5 }}>
          The free key is enough for most people. Alpha Vantage licenses keys for personal, non-commercial use
          unless you arrange otherwise with them.
        </div>
      </div>

      <label htmlFor={inputId} style={{ display: 'block', color: 'var(--text-dim)', fontSize: '0.8rem', marginBottom: 5 }}>
        Your Alpha Vantage API key
      </label>
      <input
        id={inputId}
        type="password"
        autoComplete="off"
        value={key}
        onChange={event => { setKey(event.target.value); setStatus(null) }}
        placeholder={provider.masked_key || 'Paste your Alpha Vantage key'}
        disabled={busy}
        style={{ width: '100%', boxSizing: 'border-box' }}
      />
      <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginTop: 5 }}>
        {provider.key_valid
          ? `A key is saved on this device (${provider.masked_key || 'masked'}). Leave this blank to keep it.`
          : 'The key is stored only in this application database and is sent only to Alpha Vantage.'}
      </div>

      <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginTop: '0.8rem', fontSize: '0.85rem' }}>
        <input type="checkbox" checked={paidPlan} disabled={busy}
          onChange={event => { setPaidPlan(event.target.checked); setStatus(null) }} />
        This key has a paid plan (don&apos;t stop at 25 requests a day)
      </label>

      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.8rem' }}>
        <button className="btn btn-secondary" type="button" disabled={busy || (!typed && !provider.key_configured)}
          onClick={() => send({ alpha_vantage_api_key: typed || undefined, test_only: true }, 'Alpha Vantage answered with this key.')}>
          {busy ? 'Working…' : 'Test key'}
        </button>
        <button className="btn btn-primary" type="button" disabled={busy || (!typed && !planChanged)}
          onClick={() => send({ alpha_vantage_api_key: typed || undefined, paid_plan: paidPlan }, 'Your Alpha Vantage settings are saved. Alpha Vantage fills in analyst estimates when Yahoo has none.')}>
          Save Alpha Vantage settings
        </button>
        {provider.key_configured && (
          <button className="btn" type="button" disabled={busy}
            onClick={() => send({ clear_key: true }, 'The Alpha Vantage key was removed. Estimates come from Yahoo only.')}>
            Remove Alpha Vantage key
          </button>
        )}
      </div>

      {provider.key_valid && usage && (
        <div style={{ color: 'var(--text-dim)', fontSize: '0.8rem', marginTop: '0.9rem' }}>
          {usage.remaining === 0
            ? 'Today’s requests are used up. The app will ask again tomorrow.'
            : usage.limit === null
              ? `Paid plan: ${usage.used} requests made today.`
              : `${usage.used} of ${usage.limit} free requests used today.`}
        </div>
      )}
      <p style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginTop: '0.9rem', marginBottom: 0 }}>
        <a href={TERMS_URL} target="_blank" rel="noreferrer">Alpha Vantage Terms of Service</a>
      </p>
    </div>
  )
}
