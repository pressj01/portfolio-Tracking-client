import { useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import { convertMoneyText } from '../utils/money'
import { NavLink } from 'react-router-dom'
import './MyRules.css'

const notes = {
  weight: 'Combined value of this ticker across the selected accounts, divided by total holdings value. Excludes cash balances.',
  income_share: 'Estimated monthly income from one ticker divided by total estimated monthly income.',
  monthly: 'Total estimated monthly income from all current holdings. Enter the floor in US dollars.',
  assets: 'Checks ETFs with reported assets. Enter the minimum fund size in US dollars.',
  discount: 'Enter a positive discount. A fund at 12% below NAV exceeds a 10% limit.',
  cut: 'Compares the two latest regular payouts at their annual rates, excluding specials. Checking all tickers may take time.',
  nav: 'Checks the one-year portfolio assessment. Weak also catches Strong erosion. This check can take time.',
}
const statuses = { triggered: 'Triggered', clear: 'Clear', unavailable: 'Unavailable', paused: 'Paused', snoozed: 'Snoozed' }

function RuleEditor({ initial, options, tickers, save, cancel, busy }) {
  const [rule, setRule] = useState(initial)
  const option = options.find(o => o.metric === rule.metric)
  const set = fields => setRule(old => ({ ...old, ...fields }))
  function changeMetric(metric) {
    const next = options.find(o => o.metric === metric)
    set({ metric, threshold: next.suggested, ticker: next.portfolio ? '' : rule.ticker })
  }
  function submit(event) {
    event.preventDefault()
    const { metric, threshold, ticker, priority, notify } = rule
    save(rule.id ? 'PUT' : 'POST', rule.id, { metric, threshold: Number(threshold), ticker, priority, notify })
  }
  return <form className="card ac-rule-editor" onSubmit={submit}>
    <h3>{rule.id ? 'Edit rule' : 'New rule'}</h3>
    <fieldset disabled={busy}>
      <label>Check<select value={rule.metric} onChange={e => changeMetric(e.target.value)}>
        {options.map(o => <option key={o.metric} value={o.metric}>{o.label}</option>)}
      </select></label>
      {!option.portfolio && <label>Apply to<select value={rule.ticker} onChange={e => set({ ticker: e.target.value })}>
        <option value="">All eligible holdings</option>
        {rule.ticker && !tickers.includes(rule.ticker) && <option value={rule.ticker}>{rule.ticker} (no longer held)</option>}
        {tickers.map(t => <option key={t}>{t}</option>)}
      </select></label>}
      <label>{option.comparison === 'below' ? 'Below' : option.comparison === 'above' ? 'Above' : 'At least'}
        {option.unit === 'level' ? <select value={rule.threshold} onChange={e => set({ threshold: e.target.value })}>
          <option value="1">Weak</option><option value="2">Strong</option>
        </select> : <>{' ('}{option.unit})<input type="number" step="0.01" min="0.01" max={option.unit === '%' ? '99.99' : undefined}
          required value={rule.threshold} onChange={e => set({ threshold: e.target.value })} /></>}
      </label>
      <label>Priority<select value={rule.priority} onChange={e => set({ priority: e.target.value })}>
        <option value="warning">Needs Review</option><option value="info">Watch</option>
      </select></label>
      <label>Notifications<select value={rule.notify ? 'on' : 'off'} onChange={e => set({ notify: e.target.value === 'on' })}>
        <option value="on">Action Center alerts</option><option value="off">My Rules only</option>
      </select></label>
    </fieldset>
    <p>{notes[rule.metric]}</p>
    <div className="ac-item-actions">
      <button type="button" className="btn btn-secondary" disabled={busy} onClick={cancel}>Cancel</button>
      <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Save rule'}</button>
    </div>
  </form>
}

export default function MyRules({ data, portfolio, reload }) {
  const pf = useProfileFetch()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { rules = [], rule_options: options = [], rule_tickers: tickers = [] } = data
  const fresh = { metric: 'weight', threshold: 8, priority: 'warning', notify: true, ticker: '' }
  const [editing, setEditing] = useState(rules.length ? null : fresh)
  const [deleting, setDeleting] = useState(null)
  if (!options.length) return <div className="alert alert-info">Restart the backend to load My Rules.</div>

  async function save(method, id, body) {
    setBusy(true)
    setError('')
    try {
      const response = await pf('/api/action-center/rules' + (id ? '/' + id : ''), {
        method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      const result = await response.json()
      if (!response.ok) throw new Error(result.error || 'Unable to update this rule.')
      reload()
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }
  const editor = editing && <RuleEditor key={editing.id || 'new'} initial={editing} options={options} tickers={tickers}
    busy={busy} save={save} cancel={() => { setError(''); setEditing(null) }} />
  return <section className="ac-rules ac-list">
    <div className="ac-title-row">
      <div>
        <h2>My Rules</h2>
        <p>{portfolio} · {rules.filter(r => r.status === 'triggered').length} triggered of {rules.length} saved</p>
      </div>
      {!editing && <div className="ac-item-actions">
        <button type="button" className="btn btn-secondary" disabled={busy} onClick={reload}>Check rules</button>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={() => { setDeleting(null); setEditing(fresh) }}>Add rule</button>
      </div>}
    </div>
    <p>Rules run when Action Center loads or refreshes. Alerts appear alongside built-in checks. Choose My Rules only to keep a check off the alert list.</p>
    {error && <div role="alert" className="alert alert-error">{error}</div>}
    {!editing?.id && editor}
    {rules.map(rule => {
      if (editing?.id === rule.id) return editor
      const hit = rule.status === 'triggered'
      const tone = hit ? rule.priority : rule.status === 'clear' ? 'success' : ''
      const disabled = busy || !!editing
      const patch = fields => save('PATCH', rule.id, fields)
      return <article className={`ac-item ac-${tone}`} key={rule.id}>
        <div>
          <div className="ac-item-top">
            <span className={`ac-priority ${tone}`}>{statuses[rule.status]}</span>
            <span className="ac-kind">Priority · {rule.priority === 'warning' ? 'Needs Review' : 'Watch'}</span>
            <small>{rule.notify ? 'Action Center alerts' : 'My Rules only'}</small>
          </div>
          <h2>{convertMoneyText(rule.title)}</h2>
          <p>{rule.status === 'snoozed' ? `Resumes ${rule.snooze_until}` : convertMoneyText(rule.detail || 'Checks are paused.')}
            {rule.checked > 0 && !rule.ticker && !['nav','monthly'].includes(rule.metric) && ` · ${rule.checked} of ${tickers.length} holdings checked`}
          </p>
          {rule.matches?.length > 4 && <details><summary>All {rule.matches.length} matches</summary>{convertMoneyText(rule.matches.join(', '))}</details>}
        </div>
        <div className="ac-item-actions">
          {deleting === rule.id ? <>
            <strong>Delete this rule?</strong>
            <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => setDeleting(null)}>Cancel</button>
            <button type="button" className="btn btn-danger" disabled={busy} onClick={() => save('DELETE', rule.id)}>Confirm delete</button>
          </> : <>
            {hit && <NavLink to={rule.route} className="btn btn-secondary">Review</NavLink>}
            <button type="button" className="btn btn-secondary" disabled={disabled} onClick={() => { setDeleting(null); setEditing(rule) }}>Edit</button>
            {rule.status === 'snoozed' ? <button type="button" className="btn btn-secondary" disabled={disabled} onClick={() => patch({ days: 0 })}>End snooze</button>
              : rule.enabled && <select aria-label={`Snooze ${rule.title}`} disabled={disabled} value="" onChange={e => patch({ days: Number(e.target.value) })}>
                <option value="" disabled>Snooze</option>
                {[1, 7, 30].map(n => <option key={n} value={n}>{n} {n === 1 ? 'day' : 'days'}</option>)}
              </select>}
            <button type="button" className="btn btn-secondary" disabled={disabled} onClick={() => patch({ enabled: !rule.enabled })}>{rule.enabled ? 'Pause' : 'Resume'}</button>
            <button type="button" className="btn btn-secondary" disabled={disabled} onClick={() => setDeleting(rule.id)}>Delete</button>
          </>}
        </div>
      </article>
    })}
  </section>
}
