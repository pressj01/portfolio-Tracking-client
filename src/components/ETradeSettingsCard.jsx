import React, { useEffect, useId, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'

const KEY_URL = 'https://developer.etrade.com/getting-started'
const fieldLabel = { display: 'block', color: 'var(--text-dim)', fontSize: '0.8rem', margin: '0.7rem 0 5px' }
const wide = { width: '100%', boxSizing: 'border-box' }

/** The user's own E*TRADE key and daily sign-in: read-only backup for Yahoo's options data. */
export default function ETradeSettingsCard() {
  const pf = useProfileFetch()
  const uid = useId()
  const [provider, setProvider] = useState({ key_configured: false, masked_key: null, environment: 'live', signed_in: false, ready: false })
  const [key, setKey] = useState('')
  const [secret, setSecret] = useState('')
  const [environment, setEnvironment] = useState('live')
  const [signInUrl, setSignInUrl] = useState('')
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState(null)

  const apply = (data) => {
    setProvider(data)
    setEnvironment(data.environment || 'live')
  }

  useEffect(() => {
    let active = true
    pf('/api/etrade/provider')
      .then(r => r.json())
      .then(data => { if (active && data && !data.error) apply(data) })
      .catch(() => {})
    return () => { active = false }
    // The key belongs to the installation, not to the selected portfolio.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const send = async (path, body, onDone, onFail) => {
    setBusy(true)
    setStatus(null)
    try {
      const response = await pf(`/api/etrade/${path}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.error || 'The E*TRADE request failed.')
      apply(data)
      onDone(data)
    } catch (error) {
      setStatus({ type: 'error', msg: error.message })
      onFail?.()
    } finally {
      setBusy(false)
    }
  }

  const resetSignIn = () => { setSignInUrl(''); setCode('') }
  const saveKey = () => send('provider', {
    consumer_key: key.trim(), consumer_secret: secret.trim(), environment,
  }, () => {
    setKey('')
    setSecret('')
    resetSignIn()
    setStatus({ type: 'success', msg: 'Your E*TRADE key is saved. Sign in below to use it.' })
  })
  const startSignIn = () => send('sign-in', {}, data => { setSignInUrl(data.authorize_url); setCode('') })
  const finishSignIn = () => send('sign-in', { code: code.trim() }, data => {
    resetSignIn()
    setStatus(data.warning
      ? { type: 'error', msg: data.warning }
      : { type: 'success', msg: data.ready
        ? 'Signed in. E*TRADE now backs up Yahoo on the options pages until midnight Eastern.'
        : 'The sandbox sign-in works. Sandbox data is made up, so the app does not use it.' })
  }, resetSignIn)   // a refused code cannot be retried: show the sign-in button again
  const signOut = () => send('sign-out', {}, () => {
    resetSignIn()
    setStatus({ type: 'success', msg: 'Signed out of E*TRADE.' })
  })
  const removeKey = () => send('provider', { clear_key: true }, () => {
    resetSignIn()
    setStatus({ type: 'success', msg: 'The E*TRADE key was removed from this computer.' })
  })

  const typed = key.trim() && secret.trim()
  const environmentChanged = provider.key_configured && environment !== provider.environment
  return (
    <div className="card">
      <h2>E*TRADE Options Data</h2>
      <p style={{ color: 'var(--text-dim-2)', marginBottom: '0.75rem', fontSize: '0.9rem' }}>
        Optional. Yahoo supplies options data. With your own E*TRADE account and key, the app asks E*TRADE for
        expirations and option chains when Yahoo cannot supply them. This app only reads market data: it never looks
        at your E*TRADE accounts and cannot place orders.
      </p>

      {status && <div className={`alert alert-${status.type}`} role="status" style={{ marginBottom: '0.75rem' }}>{status.msg}</div>}

      <div style={{ padding: '0.75rem 0.8rem', border: '1px solid var(--border)', borderRadius: 6, background: 'var(--surface-sunken)', fontSize: '0.82rem' }}>
        <strong style={{ color: 'var(--text-strong)' }}>Get your own key</strong>
        <ol style={{ paddingLeft: '1.2rem', margin: '0.4rem 0 0', lineHeight: 1.7 }}>
          <li>Go to <a href={KEY_URL} target="_blank" rel="noreferrer">E*TRADE&apos;s developer page</a> and log in with your E*TRADE account.</li>
          <li>Accept its agreements and request an <strong>Individual</strong> key. For real-time prices, also sign its market data agreement; otherwise prices are delayed.</li>
          <li>The <strong>sandbox</strong> key works right away but returns made-up data. The <strong>live</strong> (PROD) key works once E*TRADE approves it.</li>
        </ol>
        <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginTop: 5 }}>
          Treat the key and secret like a password. Never share them or send them to anyone.
        </div>
      </div>

      <label htmlFor={`${uid}-etrade-env`} style={fieldLabel}>Key type</label>
      <select id={`${uid}-etrade-env`} value={environment} disabled={busy} onChange={event => setEnvironment(event.target.value)}>
        <option value="live">Live (PROD)</option>
        <option value="sandbox">Sandbox (sign-in test only)</option>
      </select>
      <label htmlFor={`${uid}-etrade-key`} style={fieldLabel}>API key</label>
      <input id={`${uid}-etrade-key`} type="password" autoComplete="off" value={key} disabled={busy} style={wide}
        placeholder={provider.masked_key || 'Paste your E*TRADE API key'} onChange={event => setKey(event.target.value)} />
      <label htmlFor={`${uid}-etrade-secret`} style={fieldLabel}>Secret</label>
      <input id={`${uid}-etrade-secret`} type="password" autoComplete="off" value={secret} disabled={busy} style={wide}
        placeholder={provider.key_configured ? 'Saved' : 'Paste your E*TRADE secret'} onChange={event => setSecret(event.target.value)} />
      <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginTop: 5 }}>
        {provider.key_configured
          ? 'A key is saved on this device. Leave both blank to keep it.'
          : 'Both are stored only in this application database. The secret itself is never sent anywhere.'}
      </div>
      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.8rem' }}>
        <button className="btn btn-primary" type="button" disabled={busy || (!typed && !environmentChanged)} onClick={saveKey}>Save E*TRADE key</button>
        {provider.key_configured && <button className="btn" type="button" disabled={busy} onClick={removeKey}>Remove E*TRADE key</button>}
      </div>

      {provider.key_configured && (
        <div style={{ marginTop: '1rem', paddingTop: '0.8rem', borderTop: '1px solid var(--border)' }}>
          <strong style={{ color: 'var(--text-strong)' }}>
            {provider.ready ? 'Signed in until midnight Eastern'
              : provider.signed_in ? 'Sandbox sign-in active (sample data is not used)' : 'Not signed in'}
          </strong>
          <div style={{ color: 'var(--text-dim)', fontSize: '0.8rem', margin: '4px 0 0.7rem' }}>
            E*TRADE ends access every night, and closing this app signs you out, so sign in on days you want the backup.
          </div>
          {provider.signed_in ? (
            <button className="btn btn-secondary" type="button" disabled={busy} onClick={signOut}>Sign out</button>
          ) : !signInUrl ? (
            <button className="btn btn-secondary" type="button" disabled={busy} onClick={startSignIn}>{busy ? 'Working…' : 'Sign in to E*TRADE'}</button>
          ) : (
            <>
              <p style={{ fontSize: '0.85rem', margin: '0 0 0.6rem' }}>
                1. <a href={signInUrl} target="_blank" rel="noreferrer">Open E*TRADE&apos;s sign-in page</a>, log in there and accept.<br />
                2. Enter the code it shows, within five minutes.<br />
                <span style={{ color: 'var(--text-dim)', fontSize: '0.8rem' }}>
                  If E*TRADE shows your normal account page instead, stay logged in there and open the link above again.
                </span>
              </p>
              <form style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}
                onSubmit={event => { event.preventDefault(); if (code.trim()) finishSignIn() }}>
                <input aria-label="Code from E*TRADE" autoComplete="off" value={code} disabled={busy} placeholder="Code from E*TRADE"
                  onChange={event => setCode(event.target.value)} style={{ width: 170 }} />
                <button className="btn btn-primary" type="submit" disabled={busy || !code.trim()}>Finish sign-in</button>
                <button className="btn" type="button" disabled={busy} onClick={resetSignIn}>Cancel</button>
              </form>
            </>
          )}
        </div>
      )}
    </div>
  )
}
