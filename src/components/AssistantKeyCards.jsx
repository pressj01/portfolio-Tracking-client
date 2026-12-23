import { useEffect, useId, useState } from 'react'
import { Link } from 'react-router-dom'
import { useProfileFetch } from '../context/ProfileContext'

const ENDPOINT = '/api/assistant/provider'

// What each card says. The backend (portfolio_assistant.PROVIDERS) holds the
// models and the settings key each API key is stored under.
const PROVIDERS = [
  {
    id: 'anthropic', name: 'Claude', company: 'Anthropic', prefix: 'sk-ant-', console: 'Claude Console',
    // Both from Anthropic's "Get your Claude API key" guide.
    keyUrl: 'https://platform.claude.com/keys/api-keys',
    howToUrl: 'https://platform.claude.com/docs/en/get-api-key',
    steps: <>
      <li>Sign in, or create a Console account (separate from claude.ai), and add credits under Billing.</li>
      <li>On the API keys page, click <strong>Create key</strong>. If it asks where your code runs, choose <strong>Somewhere else</strong>.</li>
      <li>Linked account: <strong>yourself</strong>. Scope: <strong>one workspace</strong> (not Organization).</li>
      <li>Copy the key (it is shown only once) and paste it below. Never share it in email or chat.</li>
    </>,
  },
  {
    id: 'openai', name: 'ChatGPT', company: 'OpenAI', prefix: 'sk-', console: 'OpenAI Platform',
    keyUrl: 'https://platform.openai.com/api-keys',
    steps: <>
      <li>Sign in to the OpenAI Platform (an API account is separate from a ChatGPT subscription) and add credits under Billing.</li>
      <li>On the API keys page, click <strong>Create new secret key</strong> and give it a name.</li>
      <li>Copy the key (it is shown only once) and paste it below. Never share it in email or chat.</li>
    </>,
  },
  {
    id: 'xai', name: 'Grok', company: 'xAI', prefix: 'xai-', console: 'xAI Console',
    keyUrl: 'https://console.x.ai',
    steps: <>
      <li>Sign in to the xAI Console (separate from a Grok or X subscription) and add credits under Billing.</li>
      <li>Open <strong>API Keys</strong> and click <strong>Create API key</strong>.</li>
      <li>Copy the key (it is shown only once) and paste it below. Never share it in email or chat.</li>
    </>,
  },
]

/** One provider's API key, for Ask Your Portfolio. */
function AssistantKeyCard({ provider: p }) {
  const pf = useProfileFetch()
  const inputId = `${useId()}-${p.id}-api-key`
  const [status, setStatusData] = useState({ key_configured: false, masked_key: null })
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState(null)

  useEffect(() => {
    let active = true
    pf(`${ENDPOINT}?provider=${p.id}`).then(r => r.json()).then(data => {
      if (active && data && !data.error) setStatusData(data)
    }).catch(() => {})
    return () => { active = false }
    // The key belongs to the installation, not to the selected portfolio.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p.id])

  async function send(body, successMessage) {
    setBusy(true)
    setMessage(null)
    try {
      const response = await pf(ENDPOINT, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider: p.id, ...body }),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.error || `Could not update the ${p.company} key.`)
      if (!body.test_only) {
        setStatusData(data)
        setKey('')
      }
      setMessage({ type: 'success', msg: successMessage })
    } catch (error) {
      setMessage({ type: 'error', msg: error.message })
    } finally {
      setBusy(false)
    }
  }

  const typed = key.trim()
  return (
    <div className="card">
      <h2>Ask Your Portfolio ({p.name})</h2>
      <p style={{ color: 'var(--text-dim-2)', marginBottom: '0.75rem', fontSize: '0.9rem' }}>
        Optional. With your own {p.company} API key, the {p.name} tab of <Link to="/ask-portfolio">Ask Your Portfolio</Link> answers
        plain-English questions about the selected portfolio. Usage is billed to your {p.company} account.
      </p>

      {message && <div className={`alert alert-${message.type}`} style={{ marginBottom: '0.75rem' }}>{message.msg}</div>}

      <div style={{ marginBottom: '0.9rem', padding: '0.75rem 0.8rem', border: '1px solid var(--border)', borderRadius: 6, background: 'var(--surface-sunken)', fontSize: '0.82rem' }}>
        <div>
          <strong style={{ color: 'var(--text-strong)' }}>Get a key:</strong>{' '}
          <a href={p.keyUrl} target="_blank" rel="noreferrer">Open the {p.console} API keys page</a>
          {p.howToUrl && <>{' · '}<a href={p.howToUrl} target="_blank" rel="noreferrer">{p.company}&apos;s step-by-step guide</a></>}
          {' · '}<Link to="/help?topic=ask-portfolio-keys">Help: getting and setting up a key</Link>
        </div>
        <ol style={{ margin: '0.45rem 0 0', paddingLeft: '1.2rem', lineHeight: 1.5 }}>{p.steps}</ol>
        <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginTop: 8 }}>
          Nothing is sent until you ask a question on the {p.name} tab. Each question sends {p.company} a summary of
          the selected portfolio (holdings, values, income, yields and categories) with that tab&apos;s conversation
          so far. Account numbers and transactions are not included.
        </div>
      </div>

      <label htmlFor={inputId} style={{ display: 'block', color: 'var(--text-dim)', fontSize: '0.8rem', marginBottom: 5 }}>
        Your {p.company} API key
      </label>
      <input id={inputId} type="password" autoComplete="off" value={key} disabled={busy}
        onChange={event => { setKey(event.target.value); setMessage(null) }}
        placeholder={status.masked_key || `Paste your ${p.company} API key (${p.prefix}…)`}
        style={{ width: '100%', boxSizing: 'border-box' }} />
      <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginTop: 5 }}>
        {status.key_configured
          ? `A key is saved on this device (${status.masked_key || 'masked'}). Leave this blank to keep it.`
          : `The key is stored only in this application database and is sent only to ${p.company}.`}
      </div>

      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.8rem' }}>
        <button className="btn btn-secondary" type="button" disabled={busy || (!typed && !status.key_configured)}
          onClick={() => send({ api_key: typed || undefined, test_only: true }, `${p.company} accepted this key.`)}>
          {busy ? 'Working…' : 'Test key'}
        </button>
        <button className="btn btn-primary" type="button" disabled={busy || !typed}
          onClick={() => send({ api_key: typed }, `Your ${p.company} key is saved. The ${p.name} tab of Ask Your Portfolio is ready.`)}>
          Save {p.company} key
        </button>
        {status.key_configured && (
          <button className="btn" type="button" disabled={busy}
            onClick={() => send({ clear_key: true }, `The ${p.company} key was removed. The ${p.name} tab is off.`)}>
            Remove {p.company} key
          </button>
        )}
      </div>
    </div>
  )
}

/** The API key cards for Ask Your Portfolio: Claude, ChatGPT and Grok. */
export default function AssistantKeyCards() {
  return PROVIDERS.map(p => <AssistantKeyCard key={p.id} provider={p} />)
}
