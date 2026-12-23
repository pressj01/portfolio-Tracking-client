import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { parseBlocks, parseInline } from '../utils/simpleMarkdown'
import './AskPortfolio.css'

const SUGGESTIONS = [
  'Which five holdings pay me the most income, and what share of the total is that?',
  'Where is my income most concentrated: by holding and by category?',
  'Which holdings have the highest yield on value, and how much of my money is in them?',
  'Which positions are below their cost basis, and by how much?',
]

function Inline({ text }) {
  return parseInline(text).map((piece, i) => piece.bold ? <strong key={i}>{piece.text}</strong> : <span key={i}>{piece.text}</span>)
}

function Answer({ text }) {
  return parseBlocks(text).map((block, i) => {
    if (block.type === 'heading') return <h3 key={i}><Inline text={block.text} /></h3>
    if (block.type === 'list') {
      const List = block.ordered ? 'ol' : 'ul'
      return <List key={i}>{block.items.map((item, j) => <li key={j}><Inline text={item} /></li>)}</List>
    }
    if (block.type === 'table') {
      return <div key={i} className="ap-table"><table>
        <thead><tr>{block.header.map((h, j) => <th key={j}><Inline text={h} /></th>)}</tr></thead>
        <tbody>{block.rows.map((row, j) => <tr key={j}>{row.map((c, k) => <td key={k}><Inline text={c} /></td>)}</tr>)}</tbody>
      </table></div>
    }
    return <p key={i}><Inline text={block.text} /></p>
  })
}

// The tabs, in order. The backend (portfolio_assistant.PROVIDERS) lists each
// one's models and the effort levels each model accepts.
const TABS = [
  { id: 'anthropic', name: 'Claude', company: 'Anthropic' },
  { id: 'openai', name: 'ChatGPT', company: 'OpenAI' },
  { id: 'xai', name: 'Grok', company: 'xAI' },
]
const TAB_STORAGE = 'askPortfolio.tab'
const choiceStorage = provider => `askPortfolio.choice.${provider}`

const EFFORT_LABELS = {
  none: 'None (no reasoning)', low: 'Low', medium: 'Medium', high: 'High', xhigh: 'Extra high', max: 'Max',
}

function readJSON(name, fallback) {
  try { return JSON.parse(localStorage.getItem(name) || 'null') ?? fallback } catch { return fallback }
}

/** The saved choice, or the provider's defaults where it is missing or no longer offered. */
function resolveChoice(info, saved) {
  const models = info?.models || []
  const model = models.find(m => m.id === saved?.model) || models.find(m => m.id === info?.default_model) || models[0]
  if (!model) return { model: '', effort: '' }
  const effort = model.efforts.includes(saved?.effort) ? saved.effort : model.default_effort
  return { model: model.id, effort }
}

const shortLabel = label => String(label || '').replace(/\s*\(.*\)$/, '')

function Conversation({ tab, active }) {
  const { currentProfileName } = useProfile()
  const pf = useProfileFetch()
  const [ready, setReady] = useState(null)
  const [info, setInfo] = useState(null)
  const [choice, setChoice] = useState(() => readJSON(choiceStorage(tab.id), {}))
  const [checkFailed, setCheckFailed] = useState(false)
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const end = useRef(null)
  const pending = useRef(null)
  const recheck = useRef(() => {})

  // Whether a key is saved: asked on opening, and again whenever the window
  // comes back into focus, so a key saved in the meantime (or a backend that
  // has since restarted) is picked up without reloading. A check that fails is
  // shown as a failed check, not as a missing key, and never hides a
  // conversation in progress.
  useEffect(() => {
    let live = true
    const check = () => pf(`/api/assistant/provider?provider=${tab.id}`)
      .then(r => { if (!r.ok) throw new Error(r.status); return r.json() })
      .then(data => { if (live) { setInfo(data); setReady(Boolean(data.key_configured)); setCheckFailed(false) } })
      .catch(() => { if (live) setCheckFailed(true) })
    recheck.current = check
    check()
    const onVisible = () => { if (document.visibilityState === 'visible') check() }
    window.addEventListener('focus', check)
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      live = false
      pending.current?.abort()
      window.removeEventListener('focus', check)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [pf, tab.id])

  useEffect(() => {
    if (active) end.current?.scrollIntoView?.({ block: 'end', behavior: 'smooth' })
  }, [messages, busy, active])

  const current = resolveChoice(info, choice)
  const model = info?.models?.find(m => m.id === current.model)

  function choose(next) {
    const resolved = resolveChoice(info, { ...current, ...next })
    setChoice(resolved)
    try { localStorage.setItem(choiceStorage(tab.id), JSON.stringify(resolved)) } catch { /* private mode */ }
  }

  async function ask(text) {
    const q = text.trim()
    if (!q || busy) return
    setError('')
    setBusy(true)
    setQuestion('')
    const history = messages.map(({ role, content }) => ({ role, content }))
    setMessages([...messages, { role: 'user', content: q }])
    const controller = new AbortController()
    pending.current = controller
    try {
      const response = await pf('/api/assistant/ask', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: controller.signal,
        body: JSON.stringify({ provider: tab.id, model: current.model, effort: current.effort, question: q, history }),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) {
        if (data.needs_key) setReady(false)
        throw new Error(data.error || 'The question could not be answered.')
      }
      const used = info?.models?.find(m => m.id === data.model)
      setMessages(current => [...current, {
        role: 'assistant', content: data.answer,
        meta: `${shortLabel(used?.label) || data.model} · ${(EFFORT_LABELS[data.effort] || data.effort || '').toLowerCase()} effort`,
      }])
    } catch (e) {
      if (controller.signal.aborted) return
      setError(e.message)
      setMessages(messages)
      setQuestion(q)
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  if (checkFailed && ready !== true) {
    return <div className="ap-setup" role="alert">
      <p>Could not check whether an {tab.company} API key is saved: the app&apos;s server did not answer. If it was just restarted, try again in a moment.</p>
      <button type="button" className="btn btn-sm" onClick={() => recheck.current()}>Check again</button>
    </div>
  }
  if (ready === null) return <p role="status">Loading…</p>
  if (!ready) {
    return <div className="ap-setup">
      <p>The {tab.name} tab uses your own {tab.company} API key. Add the key under <Link to="/settings">Settings → Ask Your Portfolio ({tab.name})</Link>, then come back here. This page checks again when you return to it. <Link to="/help?topic=ask-portfolio-keys">How to get a {tab.company} key</Link>.</p>
      <p>Nothing is sent until you ask a question. Each question sends {tab.company} a summary of the selected portfolio (holdings, values, income, yields and categories) and this tab&apos;s conversation so far.</p>
    </div>
  }

  const ids = { model: `ap-model-${tab.id}`, effort: `ap-effort-${tab.id}`, question: `ap-question-${tab.id}` }
  return <>
    <p className="ap-note">Asking {tab.name} about <strong>{currentProfileName}</strong>. Each question sends {tab.company} a summary of this portfolio and this tab&apos;s conversation so far. Answers are educational, not advice, and can be wrong: check important figures on the app&apos;s own screens.</p>
    <div className="ap-thread" aria-live={active ? 'polite' : 'off'}>
      {!messages.length && <div className="ap-suggestions">
        <p>Try one of these, or ask your own:</p>
        {SUGGESTIONS.map(s => <button key={s} type="button" className="btn btn-sm" onClick={() => ask(s)} disabled={busy}>{s}</button>)}
      </div>}
      {messages.map((m, i) => <div key={i} className={'ap-msg ap-' + m.role}>
        <div className="ap-who">{m.role === 'user' ? 'You' : tab.name}{m.meta && <span className="ap-meta">{m.meta}</span>}</div>
        {m.role === 'user' ? <p>{m.content}</p> : <Answer text={m.content} />}
      </div>)}
      {busy && <div className="ap-msg ap-assistant" role="status"><div className="ap-who">{tab.name}</div><p className="ap-thinking">Thinking about your portfolio…</p></div>}
      <div ref={end} />
    </div>
    {error && <p role="alert" className="ap-error">{error}</p>}
    <form className="ap-form" onSubmit={e => { e.preventDefault(); ask(question) }}>
      <div className="ap-choice">
        <label htmlFor={ids.model}>Model</label>
        <select id={ids.model} value={current.model} disabled={busy} onChange={e => choose({ model: e.target.value })}>
          {(info?.models || []).map(m => <option key={m.id} value={m.id}>{m.label}</option>)}
        </select>
        <label htmlFor={ids.effort}>Effort</label>
        <select id={ids.effort} value={current.effort} disabled={busy} onChange={e => choose({ effort: e.target.value })}>
          {(model?.efforts || []).map(level => <option key={level} value={level}>{EFFORT_LABELS[level] || level}</option>)}
        </select>
        <span>Higher effort thinks longer: slower and costs more.</span>
      </div>
      <label htmlFor={ids.question} className="ap-sr">Your question</label>
      <textarea id={ids.question} rows={3} maxLength={2000} value={question} disabled={busy}
        placeholder="Ask about your holdings, income, yields or categories…"
        onChange={e => setQuestion(e.target.value)}
        onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(question) } }} />
      <div className="ap-actions">
        <button type="button" className="btn btn-sm" disabled={busy || !messages.length}
          onClick={() => { setMessages([]); setError('') }}>New conversation</button>
        <span>Enter to send · Shift+Enter for a new line</span>
        <button type="submit" className="btn btn-primary" disabled={busy || !question.trim() || !current.model}>{busy ? 'Asking…' : 'Ask'}</button>
      </div>
    </form>
  </>
}

export default function AskPortfolio() {
  const { profileQueryString } = useProfile()
  const [activeTab, setActiveTab] = useState(() => {
    const saved = readJSON(TAB_STORAGE, 'anthropic')
    return TABS.some(t => t.id === saved) ? saved : 'anthropic'
  })
  const tabRefs = useRef({})

  function select(id) {
    setActiveTab(id)
    try { localStorage.setItem(TAB_STORAGE, JSON.stringify(id)) } catch { /* private mode */ }
  }

  function onTabKey(e) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
    if (!step) return
    e.preventDefault()
    const i = TABS.findIndex(t => t.id === activeTab)
    const next = TABS[(i + step + TABS.length) % TABS.length].id
    select(next)
    tabRefs.current[next]?.focus()
  }

  return <div className="page ap">
    <h1>Ask Your Portfolio</h1>
    <div className="ap-tabs" role="tablist" aria-label="Assistant" onKeyDown={onTabKey}>
      {TABS.map(t => <button key={t.id} type="button" role="tab" id={`ap-tab-${t.id}`}
        ref={el => { tabRefs.current[t.id] = el }}
        aria-selected={activeTab === t.id} aria-controls={`ap-panel-${t.id}`} tabIndex={activeTab === t.id ? 0 : -1}
        className={'ap-tab' + (activeTab === t.id ? ' ap-tab-active' : '')} onClick={() => select(t.id)}>
        {t.name}
      </button>)}
    </div>
    {/* Each tab keeps its own conversation while you switch between them. A new
        portfolio starts new conversations: answers refer to one summary. */}
    {TABS.map(t => <div key={t.id} role="tabpanel" id={`ap-panel-${t.id}`} aria-labelledby={`ap-tab-${t.id}`}
      hidden={activeTab !== t.id}>
      <Conversation key={profileQueryString + t.id} tab={t} active={activeTab === t.id} />
    </div>)}
  </div>
}
