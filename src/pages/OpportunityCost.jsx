import { useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import { useDialog } from '../components/DialogProvider'
import { addCustomRangeParams } from '../utils/performancePeriods'
import { formatMoney } from '../utils/money'
import { allocation, defaultFunds, equalWeights, maxFunds, percentage, readComparisons, writeComparisons } from '../utils/opportunityFunds'
import './OpportunityCost.css'

const pct = value => (value * 100).toFixed(2) + '%'

function ActivityReview({ row, disabled, onResolve }) {
  const [choice, setChoice] = useState('')
  const [remember, setRemember] = useState(false)
  const sweep = row.source_format === 'schwab_transactions' &&
    row.raw_type?.trim().toLowerCase() === 'futures mm sweep' && !row.quantity && Boolean(row.base_amount)
  const canRemember = sweep && ['internal', 'external'].includes(choice)
  const shares = !row.base_amount && row.quantity && row.ticker && row.price_per_share > 0
  return <div className="oc-review">
    <strong>{row.activity_date} · {row.profile_name} · {row.raw_type || 'Activity'}</strong>
    <p>{row.description} {row.ticker} {row.quantity ? ' · Quantity ' + row.quantity : ''}
      {row.base_amount != null ? ' · ' + formatMoney(row.base_amount) :
        row.amount != null ? ' · ' + row.amount + ' ' + (row.currency || '') : ''}</p>
    <div className="oc-line">
      <select disabled={disabled} aria-label={'Classify activity ' + row.id} value={choice}
        onChange={event => { setChoice(event.target.value); setRemember(false) }}>
        <option value="">Choose classification…</option>
        {Boolean(row.base_amount) && <option value="external">External cash {row.base_amount > 0 ? 'inflow' : 'outflow'}</option>}
        {Boolean(shares) && <><option value="shares_in">External shares in</option><option value="shares_out">External shares out</option></>}
        <option value="internal">Internal transfer</option>
        <option value="corporate">Corporate action</option>
        <option value="ordinary">Other activity within the account</option>
      </select>
      {canRemember && <label className="oc-check"><input type="checkbox" checked={remember} disabled={disabled}
        onChange={event => setRemember(event.target.checked)} /> Apply to future Schwab futures sweeps in {row.profile_name}</label>}
      <button type="button" className="btn" disabled={!choice || disabled}
        onClick={() => onResolve(row, choice, canRemember && remember)}>Save classification</button>
    </div>
    {sweep && <p className="summary-sub">Choose external if the futures balance is excluded from this account’s recorded value. Choose internal if the balance is included.</p>}
  </div>
}

export default function OpportunityCost({ period, start, end, lifetime, filtered, defaultOpen = false }) {
  const pf = useProfileFetch()
  const { confirm: showConfirm, alert: showAlert } = useDialog()
  const [funds, setFunds] = useState(defaultFunds)
  const [reinvest, setReinvest] = useState(true)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [reviewOpen, setReviewOpen] = useState(false)
  async function resolve(row, classification, remember) {
    const external = classification === 'external' || classification.startsWith('shares_')
    const effect = external ? 'Count as an external flow' : 'Exclude from external flows'
    if (!await showConfirm(effect + ' for ' + row.profile_name + ' on ' + row.activity_date + '?'
      + (remember ? ' Apply this rule to future Schwab futures sweeps for this account too.' : '')
      + ' This classification survives re-import.')) return
    setBusy(true)
    try {
      const response = await pf('/api/account-activity/' + row.id + '/review', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ profile_id: row.profile_id, classification, remember }),
      })
      if (!response.ok) throw new Error((await response.json()).error || 'Could not save classification.')
      setNotice('Classification saved for ' + row.profile_name + '.')
      await compare()
    } catch (e) {
      showAlert(e.message)
    } finally {
      setBusy(false)
    }
  }
  const [saved, setSaved] = useState(() => {
    try { return readComparisons() } catch { return null }
  })
  const [name, setName] = useState('')
  const [notice, setNotice] = useState('')
  const { entries, total, error } = allocation(funds)
  const results = result?.available ? [
    ['Account', result.account],
    ...funds.map(f => [f.ticker, result.alternatives[f.ticker]]),
    ['Blend', result.alternatives.Blend],
  ] : []
  const existing = saved?.find(item => item.name.toLowerCase() === name.trim().toLowerCase())

  function change(next, payouts = reinvest) {
    setFunds(next)
    setReinvest(payouts)
    setResult(null)
    setNotice('')
    setReviewOpen(false)
  }

  function edit(index, patch) {
    change(funds.map((fund, i) => i === index ? { ...fund, ...patch } : fund))
  }

  function load(selected) {
    const preset = saved?.find(item => item.name === selected)
    setName(preset?.name || '')
    change(preset?.funds || defaultFunds, preset?.reinvest ?? true)
  }

  async function persist(remove) {
    if (remove && !await showConfirm('Delete the saved comparison “' + existing.name + '”?')) return
    if (!remove && existing && !await showConfirm('Replace the saved comparison “' + existing.name + '”?')) return
    try {
      const next = readComparisons().filter(item => item.name.toLowerCase() !== name.trim().toLowerCase())
      if (!remove) next.push({ name: name.trim(), funds, reinvest })
      writeComparisons(next)
      setSaved(next)
      setName(remove ? '' : name.trim())
      setNotice(remove ? 'Deleted saved comparison.' : 'Saved on this computer.')
    } catch {
      showAlert('Could not update comparisons. Check local storage availability.')
    }
  }

  async function compare() {
    if (error) return
    const params = new URLSearchParams({ period, reinvest: Number(reinvest) })
    for (const [ticker, bp] of entries) params.append('fund', ticker + ':' + bp)
    addCustomRangeParams(params, period, start, end)
    setBusy(true)
    setResult(null)
    try {
      const response = await pf('/api/total-return/opportunity?' + params)
      const data = await response.json()
      if (response.status === 404 || (data.available && entries.some(([s, bp]) => data.allocations?.[s] !== bp))) {
        setResult({ message: 'The server did not recognize this comparison. Restart the portfolio backend and try again.' })
      } else {
        setResult(response.ok ? data : { message: data.error || 'Could not load the comparison.' })
      }
    } catch {
      setResult({ message: 'Could not load the comparison. Try again.' })
    } finally {
      setBusy(false)
    }
  }

  return <details className="card oc" open={defaultOpen}>
    <summary><strong>Opportunity Cost</strong> · Compare your account with individual funds and a custom blend</summary>
    {lifetime || filtered ? <p>{filtered ? 'Choose All Holdings and a dated performance range to compare the whole account.' : 'Open G/L is not a dated range. Pick a market range such as YTD or 1Y to compare the whole account.'}</p> : <>
      <fieldset disabled={busy}>
        <div className="oc-line">
          <label>Saved comparisons
            <select value="" onChange={e => load(e.target.value)}>
              <option value="" disabled>Load a comparison…</option>
              <option value=" ">SPY / SCHD · default</option>
              {saved?.map(item => <option key={item.name} value={item.name}>{item.name}</option>)}
            </select>
          </label>
          <label>Comparison name
            <input placeholder="e.g. Dividend funds" maxLength={64} value={name}
              onChange={e => { setName(e.target.value); setNotice('') }} />
          </label>
          <button type="button" className="btn" disabled={!saved || !name.trim() || Boolean(error)}
            onClick={() => persist(false)}>{existing ? 'Update comparison' : 'Save comparison'}</button>
          {existing && <button type="button" className="btn btn-secondary" onClick={() => persist(true)}>Delete saved</button>}
          <span role="status" className="summary-sub">{saved ? notice : 'Saved comparisons are unavailable on this computer.'}</span>
        </div>
        <div className="oc-funds">{funds.map((fund, i) =>
          <div key={i} className="oc-fund">
            <label>Fund {i + 1}<input value={fund.ticker} maxLength={15} placeholder="Ticker" spellCheck={false}
              onChange={e => edit(i, { ticker: e.target.value.trim().toUpperCase() })} /></label>
            <label>Weight %<input type="number" min="0" max="100" step="0.01" aria-label={'Fund ' + (i + 1) + ' weight percent'}
              value={fund.percent} onChange={e => edit(i, { percent: e.target.value })} /></label>
            <button type="button" className="btn btn-secondary" disabled={funds.length === 1}
              aria-label={'Remove fund ' + (i + 1)} title="Remove fund"
              onClick={() => change(funds.filter((_, j) => i !== j))}>×</button>
          </div>)}</div>
        <div className="oc-line">
          <button type="button" className="btn btn-secondary" disabled={funds.length >= maxFunds}
            onClick={() => change([...funds, { ticker: '', percent: '0' }])}>+ Add fund</button>
          <button type="button" className="btn btn-secondary" onClick={() => change(equalWeights(funds))}>Equal weights</button>
          {funds.length === 2 && <input type="range" aria-label="First fund allocation" min="0" max="100" step="0.01"
            value={funds[0].percent || 0} onChange={e => {
              const bp = Math.round(Number(e.target.value) * 100)
              change(funds.map((fund, i) => ({ ...fund, percent: percentage(i ? 10000 - bp : bp) })))
            }} />}
          <span role="status" className={error ? 'oc-error' : 'oc-valid'}>Total {percentage(total)}% {error && ' · ' + error}</span>
        </div>
        <div className="oc-line">
          <label className="oc-check"><input type="checkbox" checked={reinvest}
            onChange={e => change(funds, e.target.checked)} /> Reinvest benchmark payouts</label>
          <button type="button" className="btn btn-primary" disabled={Boolean(error)} onClick={compare}>{busy ? 'Comparing…' : 'Compare alternatives'}</button>
        </div>
        <p className="summary-sub">Use US-listed tickers. A 0% fund is compared individually and excluded from the blend. Saved comparisons keep weights and reinvestment settings for use with any portfolio and date range on this computer.</p>
      </fieldset>
      {result && !result.available && <p role="status">{result.message}</p>}
      {result?.available && <>
        <p>Verified overlap · {result.start} to {result.end} · {result.observations} account values · Opened with {formatMoney(result.opening)} · {result.flows} external movements totaling {formatMoney(result.net)}</p>
        {result.review > 0 && <section>
          <p role="alert">Provisional comparison. {result.review} {result.review === 1 ? 'activity was' : 'activities were'} excluded pending review.</p>
          <button type="button" className="btn" aria-expanded={reviewOpen} disabled={busy}
            onClick={() => setReviewOpen(!reviewOpen)}>Review Unclassified Activities ({result.review})</button>
          {reviewOpen && <div>
            <p>Only money or shares crossing the account boundary count as external flows. Classifications affect performance reports and leave transactions and holdings unchanged.</p>
            {result.review_items?.map(row => <ActivityReview key={row.id} row={row} disabled={busy} onResolve={resolve} />)}
            {!result.review_items?.length && <p>Restart the backend to load activity details.</p>}
          </div>}
        </section>}
        <div className="holdings-table-wrap"><table className="holdings-table">
          <thead><tr>{['Investment', 'Total return', 'Distributions', 'Max drawdown', 'Ending value', 'Above / below account'].map(h => <th key={h}>{h}</th>)}</tr></thead>
          <tbody>{results.map(([name, row]) =>
            <tr key={name}><th>{name}{name === 'Blend' && <div className="summary-sub">{funds.filter(f => Number(f.percent)).map(f => f.ticker + ' ' + f.percent + '%').join(' · ')}</div>}</th>{row.error ? <td colSpan={5}>{row.error}</td> : <>
              <td>{pct(row.total_return)}</td><td>{row.income == null ? 'No records' : formatMoney(row.income)}</td>
              <td>{pct(row.drawdown)}</td><td>{formatMoney(row.ending)}</td>
              <td>{name === 'Account' ? '—' : formatMoney(row.ending - result.account.ending)}</td>
            </>}</tr>)}</tbody>
        </table></div>
        <p className="summary-sub">Returns are time-weighted. Drawdown uses recorded account dates. Account distributions use recorded payments only and may be incomplete. Benchmarks credit payouts on ex-dates and reinvest at close or hold cash without interest. Distributions are included in ending wealth.</p>
      </>}
      <p className="summary-sub">Uses the overlapping account and activity history within the selected range. Deposits buy at the chosen weights. Withdrawals use cash first, then sell shares proportionally at the next available session close. No rebalancing, fees or taxes are simulated.</p>
    </>}
  </details>
}
