import React, { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { useMarketRefresh } from '../context/MarketRefreshContext'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { convertMoneyText, formatMoney } from '../utils/money'
import NotFinancialAdviceNotice from '../components/NotFinancialAdviceNotice'
import { useTickerResearch } from '../context/TickerResearchContext'
import { changesSince, matchesSearch, reviewSnapshot } from '../utils/actionInbox'
import './ActionInbox.css'
import MyRules from './MyRules'
import { thesisHelp } from '../utils/thesisHelp'

const PRIORITY_LABEL = {
  all: 'All',
  warning: 'Needs Review',
  info: 'Watch',
  success: 'Clear',
  completed: 'Completed',
  deferred: 'Investigate later',
  changed: 'New or changed',
  cleared: 'Cleared',
}

const KIND_LABEL = {
  guardrail: 'My Rules',
  thesis: 'Investment thesis',
  allocation: 'Allocation',
  data: 'Data',
  dividend: 'Dividend',
  income: 'Income',
  macro: 'Macro',
  nav: 'NAV / CEF',
  options: 'Options',
  portfolio: 'Portfolio',
  rebalance: 'Rebalance',
  risk: 'Risk',
  tax: 'Tax',
}

function ActionSummaryCard({ label, value, sub, tone }) {
  return (
    <div className={`ac-stat ${tone || ''}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      {sub && <small>{sub}</small>}
    </div>
  )
}

function ActionItem({ item, onDefer, changes, onComplete, onRestore, onRefresh, onManage, busy, refreshing }) {
  const { openTickerResearch } = useTickerResearch()
  const symbols = item.tickers || (item.ticker ? [item.ticker] : [])
  const deferred = 'resume_on' in item
  const previous = changes.get(item.id)
  const kind = KIND_LABEL[item.kind] || item.kind || 'Portfolio'
  const isRefresh = item.action === 'refresh'
  return (
    <div className={`ac-item ac-${item.priority || 'info'}${item.completed ? ' ac-completed' : ''}`}>
      <div className="ac-item-main">
        <div className="ac-item-top">
          <span className="ac-kind">{kind}</span>
          <span className={`ac-priority ${item.priority || 'info'}`}>
            {item.priority === 'warning' ? 'Needs review' : item.priority === 'success' ? 'Clear' : 'Watch'}
          </span>
          {changes.has(item.id) && <strong>{previous ? 'Changed' : 'New'}</strong>}
          {deferred && <span>{item.resume_on ? 'Returns ' + item.resume_on : 'Investigate later'}</span>}
          {item.impact != null && <strong>{item.impact_label} · {formatMoney(item.impact)}</strong>}
          {item.completed && <span className="ac-complete-status">Completed</span>}
        </div>
        <h2>{convertMoneyText(item.title)}</h2>
        <p>{item.kind === 'thesis' ? item.detail.split(' · ').map((part, index) =>
          <span key={part} title={thesisHelp(part)} style={{ cursor: 'help' }}>
            {index > 0 && ' · '}{part} ⓘ
          </span>) : convertMoneyText(item.detail)}</p>
        {previous && <details><summary>Previous review</summary><p>{PRIORITY_LABEL[previous.priority]} · {convertMoneyText(previous.title)}
          {previous.impact != null && ' · ' + formatMoney(previous.impact)}</p><p>{convertMoneyText(previous.detail)}</p></details>}
        {symbols.length > 0 && <div className="ac-symbols">
          {symbols.slice(0, 5).map(t => <button type="button" className="tr-pbtn" key={t} onClick={() => openTickerResearch(t)}>{t}</button>)}
          {symbols.length > 5 && <select aria-label="Open holding" value="" onChange={e => openTickerResearch(e.target.value)}>
            <option value="" disabled>All {symbols.length} holdings</option>
            {symbols.map(t => <option key={t}>{t}</option>)}</select>}
        </div>}
      </div>
      <div className="ac-item-actions">
        {!item.completed && item.priority !== 'success' && (deferred ?
          <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => onDefer(item, 'restore')}>Return to inbox</button> :
          <select aria-label={'Defer ' + item.title} disabled={busy} value="" onChange={e => onDefer(item, e.target.value)}>
            <option value="" disabled>Remind me…</option>
            {[7, 14, 30].map(n => <option key={n} value={n}>Snooze {n} days</option>)}
            <option value="later">Investigate later</option>
          </select>)}
        {item.rule_id && <button type="button" className="btn btn-secondary" onClick={onManage}>My Rules</button>}
        {item.completed ? (
          <button
            type="button"
            className="btn btn-secondary ac-complete-btn"
            onClick={() => onRestore(item)}
            disabled={busy}
          >
            {busy ? 'Saving...' : 'Restore'}
          </button>
        ) : item.can_complete && !deferred ? (
          <button
            type="button"
            className="btn btn-secondary ac-complete-btn"
            onClick={() => onComplete(item)}
            disabled={busy}
            title="Mark this action complete and remove it from the active list"
          >
            {busy ? 'Saving...' : 'Mark complete'}
          </button>
        ) : null}
        {isRefresh ? (
          <button
            type="button"
            className="btn btn-primary ac-item-link"
            onClick={() => onRefresh(item)}
            disabled={refreshing || busy}
          >
            {refreshing ? 'Refreshing...' : (item.cta || 'Refresh')}
          </button>
        ) : (
          <NavLink className="btn btn-secondary ac-item-link" to={item.route || '/'}>
            {item.cta || 'Open'}
          </NavLink>
        )}
      </div>
    </div>
  )
}

export default function ActionCenter() {
  const { selection } = useProfile()
  const [filter, setFilter] = useState('all')
  return <ActionCenterView key={selection} filter={filter} setFilter={setFilter} />
}

function ActionCenterView({ filter, setFilter }) {
  const pf = useProfileFetch()
  const { selection, currentProfileName } = useProfile()
  const { runMarketRefresh, isRefreshing, message: refreshMessage } = useMarketRefresh()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [busyItemId, setBusyItemId] = useState(null)
  const [refreshVersion, setRefreshVersion] = useState(0)
  const [query, setQuery] = useState('')

  useEffect(() => {
    let stale = false
    setLoading(true)
    setError(null)
    pf('/api/action-center?inbox=1')
      .then(async r => {
        const body = await r.json()
        if (!r.ok || body.error) throw new Error(body.error || 'Could not load Action Center.')
        return body
      })
      .then(body => {
        if (!stale) setData(body)
      })
      .catch(e => {
        if (!stale) setError(e.message)
      })
      .finally(() => {
        if (!stale) setLoading(false)
      })
    return () => { stale = true }
  }, [pf, selection, refreshVersion])

  const items = data?.items || []
  const completedItems = data?.completed_items || []
  const deferredItems = data?.deferred_items || []
  const key = 'action-review-v1:' + selection
  const [sort, setSort] = useState('severity')
  const [baseline, setBaseline] = useState(() => {
    try { return JSON.parse(localStorage.getItem(key)) } catch { return null }
  })
  const snapshot = { items, completed_items: completedItems, deferred_items: deferredItems }
  const { changed, cleared } = changesSince(snapshot, baseline)
  const markReviewed = () => {
    const next = reviewSnapshot(snapshot)
    try {
      localStorage.setItem(key, JSON.stringify(next))
      setBaseline(next)
      setFilter('all')
    } catch { setError('Unable to save this review on this computer.') }
  }
  // The search narrows every view, and the view buttons count what matches.
  const searching = query.trim() !== ''
  const found = list => searching ? list.filter(item => matchesSearch(item, query, KIND_LABEL[item.kind])) : list
  const active = found(items)
  const views = { all: active, completed: found(completedItems), deferred: found(deferredItems), cleared: found(cleared),
    changed: found([...items, ...deferredItems].filter(i => changed.has(i.id))),
    ...Object.fromEntries(['warning', 'info', 'success'].map(key =>
      [key, active.filter(item => item.priority === key)])) }
  const shown = views[filter] || active.filter(item => item.priority === filter)
  const filteredItems = sort === 'impact' ? [...shown].sort((a, b) =>
    (b.impact == null ? -1 : Math.abs(b.impact)) - (a.impact == null ? -1 : Math.abs(a.impact))) : shown
  const defer = async (item, when) => {
    setBusyItemId(item.id)
    try {
      const res = await pf('/api/action-center/defer', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: item.id, when }),
      })
      if (!res.ok) throw new Error((await res.json()).error || 'Could not change reminder.')
      setRefreshVersion(v => v + 1)
    } catch (e) { setError(e.message) }
    finally { setBusyItemId(null) }
  }

  const counts = data?.summary?.counts || {}
  const warningCount = counts.warning || 0
  const infoCount = counts.info || 0
  const portfolioName = currentProfileName || data?.summary?.profile

  const updateCompletion = async (item, method) => {
    setBusyItemId(item.id)
    setError(null)
    try {
      const res = await pf(
        method === 'complete'
          ? '/api/action-center/completions'
          : `/api/action-center/completions/${encodeURIComponent(item.id)}`,
        method === 'complete'
          ? {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ action_id: item.id }),
            }
          : { method: 'DELETE' },
      )
      const body = await res.json()
      if (!res.ok || body.error) throw new Error(body.error || 'Could not update this action.')
      setRefreshVersion(version => version + 1)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusyItemId(null)
    }
  }

  const handleRefreshData = async () => {
    setError(null)
    try {
      await runMarketRefresh({ statusMessage: 'Updating prices & dividends...' })
      setRefreshVersion(version => version + 1)
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div className="page action-center-page">
      <NotFinancialAdviceNotice />
      <div className="ac-title-row">
        <div>
          <h1>Action Center</h1>
          <p>{portfolioName} follow-ups · <NavLink to="/what-if">Test changes in the What-If Sandbox</NavLink></p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          onClick={handleRefreshData}
          disabled={isRefreshing}
        >
          {isRefreshing ? 'Refreshing...' : 'Refresh Data'}
        </button>
      </div>

      {loading && <div className="ac-loading"><span className="spinner" /> Loading action items...</div>}
      {error && <div className="alert alert-error">{error}</div>}
      {!error && refreshMessage && <div className="alert alert-info">{refreshMessage}</div>}

      {data && !loading && (
        <>
          <div className="ac-stat-grid">
            <ActionSummaryCard label="Items" value={data.summary.item_count || 0} sub={`As of ${data.summary.as_of}`} />
            <ActionSummaryCard label="Needs Review" value={warningCount} tone={warningCount ? 'warn' : 'good'} />
            <ActionSummaryCard label="Watch" value={infoCount} />
            <ActionSummaryCard label="Portfolio Value" value={formatMoney(data.summary.total_value, { zeroIfInvalid: true })} sub={`${data.summary.holding_count} holdings`} />
            <ActionSummaryCard label="Monthly Income" value={formatMoney(data.summary.monthly_income, { zeroIfInvalid: true })} />
          </div>

          <div className="ac-review">
            <input
              type="search"
              className="ac-search"
              placeholder="Search tickers, titles or details"
              aria-label="Search action items"
              value={query}
              onChange={e => setQuery(e.target.value)}
              onKeyDown={e => { if (e.key === 'Escape') setQuery('') }}
            />
            {searching && <small className="ac-search-count" aria-live="polite">
              {filteredItems.length} match{filteredItems.length === 1 ? '' : 'es'} in this view</small>}
            <label>Sort by <select value={sort} onChange={e => setSort(e.target.value)}>
              <option value="severity">Severity, then financial impact</option>
              <option value="impact">Financial impact, highest first</option>
            </select></label>
            <span>{baseline ? 'Last review · ' + new Date(baseline.at).toLocaleString() : 'Save a review to track changes on this computer.'}</span>
            <button type="button" className="btn btn-secondary" onClick={markReviewed}>Mark reviewed</button>
          </div>
          <p className="summary-sub">Dollar labels show the amount involved, not a predicted loss. Mark reviewed saves the whole list for comparison. Cleared items no longer appear in the latest checks.</p>
          <div className="ac-filter-row" role="group" aria-label="Action Center views">
            {['all', 'warning', 'info', 'success', 'changed', 'cleared', 'deferred', 'completed'].map(key => {
              const count = views[key]?.length ?? counts[key] ?? 0
              return (
                <button
                  key={key}
                  aria-pressed={filter === key}
                  type="button"
                  className={`tr-pbtn${filter === key ? ' tr-pbtn-active' : ''}`}
                  onClick={() => setFilter(key)}
                >
                  {PRIORITY_LABEL[key]} ({count})
                </button>
              )
            })}
            <button type="button" className={`tr-pbtn${filter === 'rules' ? ' tr-pbtn-active' : ''}`}
              aria-pressed={filter === 'rules'} onClick={() => setFilter('rules')}>
              My Rules ({data.rules?.length || 0})
            </button>
          </div>

          {filter === 'rules' ? (
            <MyRules data={data} portfolio={portfolioName} reload={() => setRefreshVersion(v => v + 1)} />
          ) : filteredItems.length === 0 ? (
            <div className="card ac-empty">
              {searching
                ? `No action items in this view match “${query.trim()}”.`
                : filter === 'completed'
                ? 'No completed action items.'
                : data.summary.holding_count
                  ? 'No active action items match this filter.'
                  : 'No holdings are available for this portfolio yet. Import or add holdings to begin generating action items.'}
            </div>
          ) : (
            <div className="ac-list">
              {filteredItems.map(item => filter === 'cleared' ?
                <div className="card" key={item.id}><strong>{convertMoneyText(item.title)}</strong><p>{convertMoneyText(item.detail)}</p></div> : (
                <ActionItem
                  key={item.id}
                  item={item}
                  changes={changed}
                  onDefer={defer}
                  busy={busyItemId === item.id}
                  refreshing={isRefreshing}
                  onComplete={action => updateCompletion(action, 'complete')}
                  onRestore={action => updateCompletion(action, 'restore')}
                  onRefresh={handleRefreshData}
                  onManage={() => setFilter('rules')}
                />
              ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}
