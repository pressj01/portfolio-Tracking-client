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

function Conversation() {
  const { currentProfileName } = useProfile()
  const pf = useProfileFetch()
  const [ready, setReady] = useState(null)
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
    let active = true
    const check = () => pf('/api/assistant/provider')
      .then(r => { if (!r.ok) throw new Error(r.status); return r.json() })
      .then(data => { if (active) { setReady(Boolean(data.key_configured)); setCheckFailed(false) } })
      .catch(() => { if (active) setCheckFailed(true) })
    recheck.current = check
    check()
    const onVisible = () => { if (document.visibilityState === 'visible') check() }
    window.addEventListener('focus', check)
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      active = false
      pending.current?.abort()
      window.removeEventListener('focus', check)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [pf])

  useEffect(() => { end.current?.scrollIntoView?.({ block: 'end', behavior: 'smooth' }) }, [messages, busy])

  async function ask(text) {
    const q = text.trim()
    if (!q || busy) return
    setError('')
    setBusy(true)
    setQuestion('')
    const history = messages
    setMessages([...history, { role: 'user', content: q }])
    const controller = new AbortController()
    pending.current = controller
    try {
      const response = await pf('/api/assistant/ask', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: controller.signal,
        body: JSON.stringify({ question: q, history }),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) {
        if (data.needs_key) setReady(false)
        throw new Error(data.error || 'The question could not be answered.')
      }
      setMessages(current => [...current, { role: 'assistant', content: data.answer }])
    } catch (e) {
      if (controller.signal.aborted) return
      setError(e.message)
      setMessages(history)
      setQuestion(q)
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  if (checkFailed && ready !== true) {
    return <div className="ap-setup" role="alert">
      <p>Could not check whether an Anthropic API key is saved: the app&apos;s server did not answer. If it was just restarted, try again in a moment.</p>
      <button type="button" className="btn btn-sm" onClick={() => recheck.current()}>Check again</button>
    </div>
  }
  if (ready === null) return <p role="status">Loading…</p>
  if (!ready) {
    return <div className="ap-setup">
      <p>Ask Your Portfolio uses Claude with your own Anthropic API key. Add the key under <Link to="/settings">Settings → Ask Your Portfolio (Claude)</Link>, then come back here. This page checks again when you return to it.</p>
      <p>Nothing is sent until you ask a question. Each question sends Anthropic a summary of the selected portfolio (holdings, values, income, yields and categories) and the conversation so far.</p>
    </div>
  }

  return <>
    <p className="ap-note">Asking about <strong>{currentProfileName}</strong>. Each question sends Anthropic a summary of this portfolio and the conversation so far. Answers are educational, not advice, and can be wrong: check important figures on the app&apos;s own screens.</p>
    <div className="ap-thread" aria-live="polite">
      {!messages.length && <div className="ap-suggestions">
        <p>Try one of these, or ask your own:</p>
        {SUGGESTIONS.map(s => <button key={s} type="button" className="btn btn-sm" onClick={() => ask(s)} disabled={busy}>{s}</button>)}
      </div>}
      {messages.map((m, i) => <div key={i} className={'ap-msg ap-' + m.role}>
        <div className="ap-who">{m.role === 'user' ? 'You' : 'Claude'}</div>
        {m.role === 'user' ? <p>{m.content}</p> : <Answer text={m.content} />}
      </div>)}
      {busy && <div className="ap-msg ap-assistant" role="status"><div className="ap-who">Claude</div><p className="ap-thinking">Thinking about your portfolio…</p></div>}
      <div ref={end} />
    </div>
    {error && <p role="alert" className="ap-error">{error}</p>}
    <form className="ap-form" onSubmit={e => { e.preventDefault(); ask(question) }}>
      <label htmlFor="ap-question" className="ap-sr">Your question</label>
      <textarea id="ap-question" rows={3} maxLength={2000} value={question} disabled={busy}
        placeholder="Ask about your holdings, income, yields or categories…"
        onChange={e => setQuestion(e.target.value)}
        onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(question) } }} />
      <div className="ap-actions">
        <button type="button" className="btn btn-sm" disabled={busy || !messages.length}
          onClick={() => { setMessages([]); setError('') }}>New conversation</button>
        <span>Enter to send · Shift+Enter for a new line</span>
        <button type="submit" className="btn btn-primary" disabled={busy || !question.trim()}>{busy ? 'Asking…' : 'Ask'}</button>
      </div>
    </form>
  </>
}

export default function AskPortfolio() {
  const { profileQueryString } = useProfile()
  return <div className="page ap">
    <h1>Ask Your Portfolio</h1>
    {/* A new portfolio starts a new conversation: answers refer to one summary. */}
    <Conversation key={profileQueryString} />
  </div>
}
