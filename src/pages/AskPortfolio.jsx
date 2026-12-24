import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useDialog } from '../components/DialogProvider'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import {
  choiceFromSaved, conversationMeta, deleteConfirmMessage, filterConversations, formatWhen, messagesFromSaved,
  pruneSelection, sortConversations, toggleSelection,
} from '../utils/askHistory'
import { isWebLink, parseBlocks, parseInline } from '../utils/simpleMarkdown'
import './AskPortfolio.css'

const SUGGESTIONS = [
  'Which five holdings pay me the most income, and what share of the total is that?',
  'Where is my income most concentrated: by holding and by category?',
  'Which holdings have the highest yield on value, and how much of my money is in them?',
  'Which positions are below their cost basis, and by how much?',
]

function Inline({ text }) {
  return parseInline(text).map((piece, i) => {
    if (piece.href) return <a key={i} href={piece.href} target="_blank" rel="noreferrer">{piece.text}</a>
    return piece.bold ? <strong key={i}>{piece.text}</strong> : <span key={i}>{piece.text}</span>
  })
}

// The pages an answer cited when it searched the web; they open in the browser.
function Sources({ sources }) {
  const links = (sources || []).filter(s => isWebLink(s?.url))
  if (!links.length) return null
  return <div className="ap-sources">
    <p>Sources from the web</p>
    <ol>{links.map(s => <li key={s.url}>
      <a href={s.url} target="_blank" rel="noreferrer" title={s.url}>{s.title || s.url}</a>
    </li>)}</ol>
  </div>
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
const webStorage = provider => `askPortfolio.webSearch.${provider}`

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

function answerMeta(info, m) {
  if (!m.model) return ''
  const used = info?.models?.find(x => x.id === m.model)
  const effort = (EFFORT_LABELS[m.effort] || m.effort || '').toLowerCase()
  const web = m.sources?.length ? ' · searched the web' : ''
  return `${shortLabel(used?.label) || m.model}${effort ? ` · ${effort} effort` : ''}${web}`
}

// One tab's conversation. Every answered question is saved by the backend to
// a conversation of this tab's provider. The page opens a saved one, or
// starts a new one, through the open(id or null) this tab hands to
// `register`; `onChange` tells the page which saved conversation it now shows.
function Conversation({ tab, active, register, conversationId, onChange, onSaved }) {
  const { currentProfileName } = useProfile()
  const pf = useProfileFetch()
  const [ready, setReady] = useState(null)
  const [info, setInfo] = useState(null)
  const [choice, setChoice] = useState(() => readJSON(choiceStorage(tab.id), {}))
  // Off until the user turns it on; remembered per tab.
  const [webSearch, setWebSearch] = useState(() => readJSON(webStorage(tab.id), false) === true)
  const [checkFailed, setCheckFailed] = useState(false)
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [opening, setOpening] = useState(false)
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

  const openToken = useRef(0)
  function open(id) {
    pending.current?.abort()
    const token = ++openToken.current
    setBusy(false)
    setError('')
    setQuestion('')
    setMessages([])
    onChange(id ?? null)
    if (id == null) {
      setChoice(readJSON(choiceStorage(tab.id), {}))  // a new conversation uses the tab's own default
      return
    }
    setOpening(true)
    pf(`/api/assistant/conversations/${id}`)
      .then(async r => {
        const data = await r.json().catch(() => ({}))
        if (!r.ok) throw new Error(data.error || 'The conversation could not be opened.')
        return data
      })
      .then(data => {
        if (token !== openToken.current) return
        const saved = messagesFromSaved(data.messages)
        setMessages(saved)
        // Continue on the model and effort that last answered it (not saved as
        // this tab's default); one no longer offered falls back to the default.
        const used = choiceFromSaved(saved)
        if (used) setChoice(used)
      })
      .catch(e => { if (token === openToken.current) { onChange(null); setError(e.message) } })
      .finally(() => { if (token === openToken.current) setOpening(false) })
  }
  useEffect(() => register(tab.id, open))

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

  function chooseWebSearch(on) {
    setWebSearch(on)
    try { localStorage.setItem(webStorage(tab.id), JSON.stringify(on)) } catch { /* private mode */ }
  }

  async function ask(text) {
    const q = text.trim()
    if (!q || busy || opening) return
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
        body: JSON.stringify({
          provider: tab.id, model: current.model, effort: current.effort, question: q, history,
          conversation_id: conversationId, web_search: webSearch,
        }),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) {
        if (data.needs_key) setReady(false)
        throw new Error(data.error || 'The question could not be answered.')
      }
      setMessages(current => [...current, {
        role: 'assistant', content: data.answer, model: data.model, effort: data.effort,
        ...(data.sources?.length ? { sources: data.sources } : {}),
      }])
      if (data.saved) {
        onChange(data.conversation_id)
        onSaved()
      } else {
        setError('This answer could not be saved to your conversation history.')
      }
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
  const setup = <div className="ap-setup">
    <p>The {tab.name} tab uses your own {tab.company} API key. Add the key under <Link to="/settings">Settings → Ask Your Portfolio ({tab.name})</Link>, then come back here. This page checks again when you return to it. <Link to="/help?topic=ask-portfolio-keys">How to get a {tab.company} key</Link>.</p>
    <p>Nothing is sent until you ask a question. Each question sends {tab.company} a summary of the selected portfolio (holdings, values, income, yields and categories) and this tab&apos;s conversation so far. {tab.name} can also search the web for a question if you turn on Search the web.</p>
  </div>
  const thread = <div className="ap-thread" aria-live={active ? 'polite' : 'off'} aria-busy={opening}>
    {opening && <p role="status" className="ap-thinking">Opening the conversation…</p>}
    {!messages.length && !opening && ready && <div className="ap-suggestions">
      <p>Try one of these, or ask your own:</p>
      {SUGGESTIONS.map(s => <button key={s} type="button" className="btn btn-sm" onClick={() => ask(s)} disabled={busy}>{s}</button>)}
    </div>}
    {messages.map((m, i) => {
      const meta = m.role === 'assistant' ? answerMeta(info, m) : ''
      return <div key={i} className={'ap-msg ap-' + m.role}>
        <div className="ap-who">{m.role === 'user' ? 'You' : tab.name}{meta && <span className="ap-meta">{meta}</span>}</div>
        {m.role === 'user' ? <p>{m.content}</p> : <><Answer text={m.content} /><Sources sources={m.sources} /></>}
      </div>
    })}
    {busy && <div className="ap-msg ap-assistant" role="status"><div className="ap-who">{tab.name}</div><p className="ap-thinking">{webSearch ? 'Searching the web and thinking about your portfolio…' : 'Thinking about your portfolio…'}</p></div>}
    <div ref={end} />
  </div>
  // Without a key a saved conversation can still be read, just not continued.
  if (!ready) {
    return <>
      {messages.length > 0 && thread}
      {error && <p role="alert" className="ap-error">{error}</p>}
      {messages.length > 0 && <p role="note" className="ap-note">This conversation is saved. To ask follow-up questions in it, add a {tab.company} API key under <Link to="/settings">Settings → Ask Your Portfolio ({tab.name})</Link>; it then continues here, on {tab.name}.</p>}
      {setup}
    </>
  }

  const ids = {
    model: `ap-model-${tab.id}`, effort: `ap-effort-${tab.id}`, question: `ap-question-${tab.id}`,
    web: `ap-web-${tab.id}`, webHint: `ap-web-hint-${tab.id}`,
  }
  return <>
    <p className="ap-note">Asking {tab.name} about <strong>{currentProfileName}</strong>. Each question sends {tab.company} a summary of this portfolio and this tab&apos;s conversation so far. Answers are educational, not advice, and can be wrong: check important figures on the app&apos;s own screens.</p>
    {thread}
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
      <div className="ap-choice ap-web">
        <input id={ids.web} type="checkbox" checked={webSearch} disabled={busy}
          aria-describedby={ids.webHint} onChange={e => chooseWebSearch(e.target.checked)} />
        <label htmlFor={ids.web}>Search the web</label>
        <span id={ids.webHint}>{webSearch
          ? `${tab.name} may search for news and other current information (up to 5 searches a question), then lists the pages it used. Searches are billed to your ${tab.company} account on top of the question, and the search terms go to ${tab.company}'s search service.`
          : `Off: ${tab.name} answers from your portfolio summary only.`}</span>
      </div>
      <label htmlFor={ids.question} className="ap-sr">Your question</label>
      <textarea id={ids.question} rows={3} maxLength={2000} value={question} disabled={busy || opening}
        placeholder="Ask about your holdings, income, yields or categories…"
        onChange={e => setQuestion(e.target.value)}
        onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(question) } }} />
      <div className="ap-actions">
        <span>{conversationId ? 'Saved to your conversation history' : 'Your first question starts a new saved conversation'} · Enter to send · Shift+Enter for a new line</span>
        <button type="submit" className="btn btn-primary" disabled={busy || opening || !question.trim() || !current.model}>{busy ? 'Asking…' : 'Ask'}</button>
      </div>
    </form>
  </>
}

// The saved conversations of the selected portfolio, from every tab, newest
// first. Opening one switches to its tab; deleting asks first.
function History({ conversations, loadError, openId, modelLabel, onOpen, onNew, onDeleted, onRenamed, onRetry }) {
  const pf = useProfileFetch()
  const dialog = useDialog()
  const [query, setQuery] = useState('')
  const [provider, setProvider] = useState('all')
  const [selected, setSelected] = useState(() => new Set())
  const [renaming, setRenaming] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const cancelRename = useRef(false)

  const list = conversations || []
  const shown = filterConversations(provider === 'all' ? list : list.filter(c => c.provider === provider), query)
  const picked = pruneSelection(selected, shown)

  async function remove(ids, all = false) {
    const one = ids.length === 1 ? list.find(c => c.id === ids[0]) : null
    const message = deleteConfirmMessage({ count: all ? list.length : ids.length, all, title: one?.title })
    if (!await dialog.confirm(message)) return
    setBusy(true)
    setError('')
    try {
      const response = await pf('/api/assistant/conversations/delete', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(all ? { all: true } : { ids }),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.error || 'The conversations could not be deleted.')
      setSelected(new Set())
      onDeleted(all ? list.map(c => c.id) : ids)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function rename(id, title) {
    const text = title.trim()
    const before = list.find(c => c.id === id)
    setRenaming(null)
    if (cancelRename.current) { cancelRename.current = false; return }
    if (!text || text === before?.title) return
    setError('')
    try {
      const response = await pf(`/api/assistant/conversations/${id}`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: text }),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.error || 'The conversation could not be renamed.')
      onRenamed()
    } catch (e) {
      setError(e.message)
    }
  }

  const tabName = id => TABS.find(t => t.id === id)?.name || id
  return <aside className="ap-history" aria-label="Saved conversations">
    <div className="ap-history-head">
      <h2>Conversations</h2>
      <button type="button" className="btn btn-sm btn-primary" onClick={onNew}>New conversation</button>
    </div>
    {conversations === null && !loadError && <p role="status" className="ap-history-empty">Loading…</p>}
    {loadError && <div role="alert" className="ap-history-empty">
      <p>{loadError}</p>
      <button type="button" className="btn btn-sm" onClick={onRetry}>Try again</button>
    </div>}
    {conversations && !list.length && <p className="ap-history-empty">Your conversations are saved here automatically, so you can come back to them. Ask a question to start one.</p>}
    {list.length > 0 && <>
      <div className="ap-history-filters">
        <label className="ap-sr" htmlFor="ap-history-search">Search conversations</label>
        <input id="ap-history-search" type="search" placeholder="Search conversations" value={query}
          onChange={e => setQuery(e.target.value)} />
        <label className="ap-sr" htmlFor="ap-history-provider">Show conversations from</label>
        <select id="ap-history-provider" value={provider} onChange={e => setProvider(e.target.value)}>
          <option value="all">All tabs</option>
          {TABS.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select>
      </div>
      <div className="ap-history-bulk">
        <label>
          <input type="checkbox" disabled={!shown.length}
            checked={shown.length > 0 && picked.size === shown.length}
            ref={el => { if (el) el.indeterminate = picked.size > 0 && picked.size < shown.length }}
            onChange={e => setSelected(e.target.checked ? new Set(shown.map(c => c.id)) : new Set())} />
          {picked.size ? `${picked.size} selected` : 'Select'}
        </label>
        {picked.size > 0 && <button type="button" className="btn btn-sm ap-danger" disabled={busy}
          onClick={() => remove([...picked])}>Delete selected</button>}
        <button type="button" className="btn btn-sm ap-danger" disabled={busy} onClick={() => remove([], true)}>Delete all</button>
      </div>
      {error && <p role="alert" className="ap-error">{error}</p>}
      {!shown.length && <p className="ap-history-empty">No conversations match.</p>}
      <ul className="ap-history-list">
        {shown.map(c => <li key={c.id} className={'ap-history-item' + (c.id === openId ? ' ap-history-open' : '')}>
          <input type="checkbox" aria-label={`Select "${c.title}"`} checked={picked.has(c.id)}
            onChange={() => setSelected(toggleSelection(picked, c.id))} />
          {renaming === c.id
            ? <input className="ap-history-rename" aria-label="Conversation name" defaultValue={c.title} autoFocus maxLength={200}
                onBlur={e => rename(c.id, e.target.value)}
                onKeyDown={e => {
                  if (e.key === 'Enter') { e.preventDefault(); e.currentTarget.blur() }
                  if (e.key === 'Escape') { e.preventDefault(); cancelRename.current = true; e.currentTarget.blur() }
                }} />
            : <button type="button" className="ap-history-title" aria-current={c.id === openId ? 'true' : undefined}
                title={`Open in the ${tabName(c.provider)} tab`} onClick={() => onOpen(c)}>
                <span className="ap-history-name">{c.title}</span>
                <span className="ap-history-sub">
                  <time dateTime={c.updated_at}>{formatWhen(c.updated_at)}</time>
                  {' · '}{conversationMeta(c, TABS, modelLabel)}
                </span>
              </button>}
          <span className="ap-history-tools">
            <button type="button" className="ap-icon" aria-label={`Rename "${c.title}"`} title="Rename"
              onClick={() => setRenaming(c.id)}>✎</button>
            <button type="button" className="ap-icon ap-danger" aria-label={`Delete "${c.title}"`} title="Delete"
              disabled={busy} onClick={() => remove([c.id])}>×</button>
          </span>
        </li>)}
      </ul>
    </>}
  </aside>
}

// A different portfolio has its own conversations: the page starts afresh.
export default function AskPortfolio() {
  const { profileQueryString } = useProfile()
  return <AskPortfolioPage key={profileQueryString} />
}

function AskPortfolioPage() {
  const [activeTab, setActiveTab] = useState(() => {
    const saved = readJSON(TAB_STORAGE, 'anthropic')
    return TABS.some(t => t.id === saved) ? saved : 'anthropic'
  })
  const tabRefs = useRef({})
  const pf = useProfileFetch()
  const [conversations, setConversations] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [openIds, setOpenIds] = useState({})
  const openers = useRef({})
  const register = useCallback((id, open) => { openers.current[id] = open }, [])
  const [labels, setLabels] = useState({})
  const modelLabel = useCallback(id => labels[id] || id, [labels])

  const refresh = useCallback(() => pf('/api/assistant/conversations')
    .then(r => { if (!r.ok) throw new Error(r.status); return r.json() })
    .then(data => { setConversations(sortConversations(data.conversations)); setLoadError('') })
    .catch(() => setLoadError('Could not load your saved conversations. If the app was just restarted, try again in a moment.')),
  [pf])

  // Loaded on opening and again when the window regains focus, so a
  // conversation saved in another window (Split View) shows up too.
  useEffect(() => {
    refresh()
    const onVisible = () => { if (document.visibilityState === 'visible') refresh() }
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [refresh])

  // Short model names for the list ("Sonnet 5.6"), from each provider's model list.
  useEffect(() => {
    let live = true
    Promise.all(TABS.map(t => pf(`/api/assistant/provider?provider=${t.id}`)
      .then(r => (r.ok ? r.json() : null)).catch(() => null)))
      .then(all => {
        if (!live) return
        const next = {}
        for (const info of all) for (const m of info?.models || []) next[m.id] = shortLabel(m.label)
        setLabels(next)
      })
    return () => { live = false }
  }, [pf])

  function select(id) {
    setActiveTab(id)
    try { localStorage.setItem(TAB_STORAGE, JSON.stringify(id)) } catch { /* private mode */ }
  }

  function send(tabId, id) {
    openers.current[tabId]?.(id)
  }

  const onChange = useMemo(() => Object.fromEntries(TABS.map(t => [
    t.id, id => setOpenIds(o => (o[t.id] === id ? o : { ...o, [t.id]: id })),
  ])), [])

  function openConversation(c) {
    select(c.provider)
    if (openIds[c.provider] !== c.id) send(c.provider, c.id)
  }

  function deleted(ids) {
    const gone = new Set(ids)
    for (const t of TABS) if (gone.has(openIds[t.id])) send(t.id, null)
    setConversations(list => (list || []).filter(c => !gone.has(c.id)))
    refresh()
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
    <div className="ap-layout">
      <History conversations={conversations} loadError={loadError} openId={openIds[activeTab] || null} modelLabel={modelLabel}
        onOpen={openConversation} onNew={() => send(activeTab, null)} onDeleted={deleted}
        onRenamed={refresh} onRetry={refresh} />
      <div className="ap-main">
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
          <Conversation tab={t} active={activeTab === t.id}
            register={register} conversationId={openIds[t.id] || null}
            onChange={onChange[t.id]} onSaved={refresh} />
        </div>)}
      </div>
    </div>
  </div>
}
