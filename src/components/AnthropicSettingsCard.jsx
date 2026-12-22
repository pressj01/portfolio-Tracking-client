import { useEffect, useId, useState } from 'react'
import { Link } from 'react-router-dom'
import { useProfileFetch } from '../context/ProfileContext'

const ENDPOINT = '/api/assistant/provider'
// Both from Anthropic's "Get your Claude API key" guide.
const KEY_URL = 'https://platform.claude.com/keys/api-keys'
const HOW_TO_URL = 'https://platform.claude.com/docs/en/get-api-key'

/** The user's own Anthropic API key, for Ask Your Portfolio. */
export default function AnthropicSettingsCard() {
  const pf = useProfileFetch()
  const inputId = `${useId()}-anthropic-api-key`
  const [provider, setProvider] = useState({ key_configured: false, masked_key: null })
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState(null)

  useEffect(() => {
    let active = true
    pf(ENDPOINT).then(r => r.json()).then(data => {
      if (active && data && !data.error) setProvider(data)
    }).catch(() => {})
    return () => { active = false }
    // The key belongs to the installation, not to the selected portfolio.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function send(body, successMessage) {
    setBusy(true)
    setStatus(null)
    try {
      const response = await pf(ENDPOINT, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.error || 'Could not update the Anthropic key.')
      if (!body.test_only) {
        setProvider(data)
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
  return (
    <div className="card">
      <h2>Ask Your Portfolio (Claude)</h2>
      <p style={{ color: 'var(--text-dim-2)', marginBottom: '0.75rem', fontSize: '0.9rem' }}>
        Optional. With your own Anthropic API key, <Link to="/ask-portfolio">Ask Your Portfolio</Link> answers
        plain-English questions about the selected portfolio using Claude. Usage is billed to your Anthropic account.
      </p>

      {status && <div className={`alert alert-${status.type}`} style={{ marginBottom: '0.75rem' }}>{status.msg}</div>}

      <div style={{ marginBottom: '0.9rem', padding: '0.75rem 0.8rem', border: '1px solid var(--border)', borderRadius: 6, background: 'var(--surface-sunken)', fontSize: '0.82rem' }}>
        <div>
          <strong style={{ color: 'var(--text-strong)' }}>Get a key:</strong>{' '}
          <a href={KEY_URL} target="_blank" rel="noreferrer">Open the Claude Console API keys page</a>{' · '}
          <a href={HOW_TO_URL} target="_blank" rel="noreferrer">Anthropic&apos;s step-by-step guide</a>
        </div>
        <ol style={{ margin: '0.45rem 0 0', paddingLeft: '1.2rem', lineHeight: 1.5 }}>
          <li>Sign in, or create a Console account (separate from claude.ai), and add credits under Billing.</li>
          <li>On the API keys page, click <strong>Create key</strong>. If it asks where your code runs, choose <strong>Somewhere else</strong>.</li>
          <li>Linked account: <strong>yourself</strong>. Scope: <strong>one workspace</strong> (not Organization).</li>
          <li>Copy the key (it is shown only once) and paste it below. Never share it in email or chat.</li>
        </ol>
        <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginTop: 8 }}>
          Nothing is sent until you ask a question. Each question sends Anthropic a summary of the selected
          portfolio (holdings, values, income, yields and categories) with the conversation so far.
          Account numbers and transactions are not included.
        </div>
      </div>

      <label htmlFor={inputId} style={{ display: 'block', color: 'var(--text-dim)', fontSize: '0.8rem', marginBottom: 5 }}>
        Your Anthropic API key
      </label>
      <input id={inputId} type="password" autoComplete="off" value={key} disabled={busy}
        onChange={event => { setKey(event.target.value); setStatus(null) }}
        placeholder={provider.masked_key || 'Paste your Anthropic API key (sk-ant-…)'}
        style={{ width: '100%', boxSizing: 'border-box' }} />
      <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginTop: 5 }}>
        {provider.key_configured
          ? `A key is saved on this device (${provider.masked_key || 'masked'}). Leave this blank to keep it.`
          : 'The key is stored only in this application database and is sent only to Anthropic.'}
      </div>

      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.8rem' }}>
        <button className="btn btn-secondary" type="button" disabled={busy || (!typed && !provider.key_configured)}
          onClick={() => send({ anthropic_api_key: typed || undefined, test_only: true }, 'Anthropic accepted this key.')}>
          {busy ? 'Working…' : 'Test key'}
        </button>
        <button className="btn btn-primary" type="button" disabled={busy || !typed}
          onClick={() => send({ anthropic_api_key: typed }, 'Your Anthropic key is saved. Ask Your Portfolio is ready.')}>
          Save Anthropic key
        </button>
        {provider.key_configured && (
          <button className="btn" type="button" disabled={busy}
            onClick={() => send({ clear_key: true }, 'The Anthropic key was removed. Ask Your Portfolio is off.')}>
            Remove Anthropic key
          </button>
        )}
      </div>
    </div>
  )
}
