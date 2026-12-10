import React, { useCallback, useEffect, useMemo, useState } from 'react'
import RiskAccuracySection from './RiskAccuracySection'

// Risk Consensus tab: six readings each vote risk-on / neutral / risk-off and
// the consensus is their average. Everything is computed by
// /api/macro/risk-consensus (backend/risk_consensus.py); this file only draws.

const VOTE_STYLE = {
  on: { label: 'Risk-on', short: 'RISK-ON', color: '#4caf50', bg: 'rgba(76,175,80,0.14)' },
  neutral: { label: 'Neutral', short: 'NEUTRAL', color: '#9575cd', bg: 'rgba(149,117,205,0.16)' },
  off: { label: 'Risk-off', short: 'RISK-OFF', color: '#ef5350', bg: 'rgba(239,83,80,0.14)' },
}
const EMPTY_CELL = 'rgba(128,128,128,0.18)'

// Every row of the weekly strip, with the description shown when its name is hovered.
const HISTORY_ROWS = [
  { key: 'hmm_full', label: 'Hidden Markov model', note: 'hindsight', group: 'his', tip: [
    'One of his 4 models. It reads weekly S&P 500 returns, 10-year Treasury yield changes, gold returns and S&P 500 volatility, and sorts each week into a Calm-Bull state (green, risk-on), a Transitional state (purple, neutral) or a Crisis state (red, risk-off).',
    '"Hindsight" means every week here is judged with the whole history in view, including the weeks after it, so it looks sharper than it could have been at the time. His Blend and Your Consensus use the real-time Hidden Markov model row at the bottom instead.'] },
  { key: 'jump_full', label: 'Jump model', note: 'hindsight', group: 'his', tip: [
    'One of his 4 models: a statistical jump model. It splits S&P 500 history into Bull stretches (green, risk-on) and Bear stretches (red, risk-off) from weekly return, volatility and downside volatility, charging a penalty for every switch so it only changes on lasting moves.',
    'Shown with hindsight, as in his layout: each week is judged knowing what came after. His Blend and Your Consensus use the real-time Jump model row at the bottom instead.'] },
  { key: 'market_rule', label: 'Market quadrant rule', note: 'ORCA-based', group: 'his', tip: [
    'One of his 4 models, based on the ORCA rule. It takes the market-priced growth and inflation quadrant from the Regime Quadrants tab (momentum in SPY and XLI against TIP and IEF).',
    'Growth-rising quadrants (Q1 Goldilocks, Q2 Reflation) are green, risk-on; growth-falling quadrants (Q3 Stagflation, Q4 Deflation) are red, risk-off, once the new quadrant has held two weeks. ORCA\'s exact inputs are not public, so this is an approximation.'] },
  { key: 'hedged_credit', label: 'Hedged HYG credit', group: 'his', tip: [
    'One of his 4 models: hedged high-yield credit. High-yield bonds with the interest-rate part hedged out (HYG minus 0.45 × IEF), so what is left is credit risk: whether lenders are getting nervous about companies.',
    'Red, risk-off, when its 13-week return is below −2% two weeks running; green, risk-on, otherwise. It never votes neutral.'] },
  { key: 'scorecard', label: 'Scorecard', extra: true, group: 'yours', tip: [
    'In your 6 only: one of the two models this app adds; it is not in his Blend. 16 indicators in five groups (policy and liquidity, credit and stress, volatility, market structure, growth), each ranked against its own last 15 years and averaged into a 0–100 score where 100 is most risk-on.',
    'Green at 60 or more, red at 40 or less, purple in between. It is read a week late because its FRED data is published after the week it covers.'] },
  { key: 'app_regime', label: 'App regime', extra: true, group: 'yours', tip: [
    'In your 6 only: the other model this app adds; it is not in his Blend. It checks the Regime Quadrants tab\'s economic-data quadrant (from FRED) against its market-priced quadrant.',
    'Both showing growth rising is green, risk-on; both showing growth falling is red, risk-off; when they disagree it is purple, neutral (the tab\'s "Hold"). Needs a FRED key.'] },
  { key: 'divider', label: 'Combined votes' },
  { key: 'blend4', label: 'His Blend', note: 'his 4 models, layered', bold: true, tip: [
    'His 4 models combined: the Blend from the reference dashboard this tab is modeled on. It uses only the four models in the top group: HMM, Jump model, Market quadrant rule and Hedged HYG, with the real-time HMM and Jump readings, not the hindsight rows.',
    'It works in layers, not as an average: red, risk-off, if Hedged HYG or the Jump model says risk-off; otherwise purple, caution, if the Market quadrant rule says risk-off or the HMM has left its calm state; otherwise green, risk-on. Scorecard and App regime do not count in it.'] },
  { key: 'consensus', label: 'Your Consensus', note: 'all 6 models, averaged', bold: true, tip: [
    'All 6 models averaged: his four (Hidden Markov model, Jump model, Market quadrant rule, Hedged HYG credit) plus the two this app adds (Scorecard and App regime), using the real-time Hidden Markov and Jump readings.',
    'Every model counts equally: risk-on is +1, neutral 0, risk-off −1, averaged over the models with a reading that week. An average of +0.33 or more is green, risk-on; −0.33 or less is red, risk-off; anything between is purple, neutral.'] },
  { key: 'divider2', label: 'Context, not votes · and the real-time readings the votes use' },
  { key: 'pct_above_200', label: 'S&P 500 stocks above 200-day', note: '%', context: true, tip: [
    'Context only; not a vote. The share of S&P 500 members trading above their 200-day average price, a measure of how broad the market\'s strength is.',
    'Green at 60% or more, purple 40–60%, red under 40%. It uses today\'s S&P 500 member list, so older weeks read healthier than they were: companies that later dropped out are not counted.'] },
  { key: 'weekly_quadrant', label: 'Weekly market quadrant', context: true, tip: [
    'Context only; not a vote. The market-priced quadrant from Regime Quadrants each week, without the two-week wait the Market quadrant rule uses.',
    'Green when market-priced growth is rising (Q1 or Q2), red when it is falling (Q3 or Q4).'] },
  { key: 'dealer_gamma', label: 'SPX dealer gamma', note: 'not collected', context: true, tip: [
    'Not collected, so this row stays grey. His layout shows SPX dealer gamma: whether options dealers\' hedging tends to calm the market or amplify its moves.',
    'Working it out needs the history of options open interest at every strike, which this app does not collect.'] },
  { key: 'hmm', label: 'Hidden Markov model', note: 'real-time', context: true, tip: [
    'The same Hidden Markov model read the way it could have been at the time: each week\'s state comes only from the weeks up to it, though the model\'s settings are fitted on the whole history.',
    'It adds a tripwire: a risk-on reading turns purple when the chance of having left the calm state is above 10% two weeks running. This is the reading His Blend and Your Consensus actually use.'] },
  { key: 'jump', label: 'Jump model', note: 'real-time', context: true, tip: [
    'The same jump model read the way it could have been at the time: each week\'s Bull or Bear call comes only from the weeks up to it, though the model\'s settings are fitted on the whole history.',
    'This is the reading His Blend and Your Consensus actually use.'] },
]

const BLEND_NAMES = { hedged_credit: 'Hedged HYG', jump: 'Jump model', market_rule: 'Market quadrant rule (ORCA-based)', hmm: 'HMM tripwire' }

const LEAN_TONE = { on: '#4caf50', neutral: '#90a4ae', off: '#ef5350' }

const panel = {
  background: 'var(--p-0e1525)', border: '1px solid var(--grid-line)', borderRadius: 8, padding: '0.75rem 1rem',
}
const label = {
  fontSize: '0.68rem', fontWeight: 700, letterSpacing: 0.8, textTransform: 'uppercase', color: 'var(--text-dim-2)',
}
const th = { textAlign: 'left', padding: '4px 8px', fontSize: '0.68rem', color: 'var(--text-dim-2)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 0.5 }
const td = { padding: '5px 8px', fontSize: '0.8rem', borderTop: '1px solid var(--grid-line)', verticalAlign: 'top' }
const num = { ...td, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }

function VoteBadge({ vote, big }) {
  const s = VOTE_STYLE[vote]
  if (!s) return <span style={{ color: 'var(--text-dim-2)', fontSize: '0.75rem' }}>no vote</span>
  return (
    <span style={{
      display: 'inline-block', fontWeight: 800, letterSpacing: 0.6, color: s.color, background: s.bg,
      border: `1px solid ${s.color}66`, borderRadius: 5, padding: big ? '3px 12px' : '1px 8px',
      fontSize: big ? '1.15rem' : '0.7rem', whiteSpace: 'nowrap',
    }}>{s.short}</span>
  )
}

function fmt(v, d = 1, suffix = '') {
  if (v == null || Number.isNaN(Number(v))) return '--'
  return `${Number(v).toFixed(d)}${suffix}`
}

function scoreColor(v) {
  if (v == null) return 'var(--text-dim-2)'
  if (v >= 60) return '#4caf50'
  if (v <= 40) return '#ef5350'
  return '#ffb74d'
}

function Modal({ title, subtitle, onClose, children }) {
  useEffect(() => {
    const onKey = e => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-content" style={{ maxWidth: 760 }} onClick={e => e.stopPropagation()}>
        <button className="modal-close" onClick={onClose} aria-label="Close">&times;</button>
        <h3 style={{ margin: '0 0 0.25rem', color: 'var(--text-strong)' }}>{title}</h3>
        {subtitle && <p style={{ margin: '0 0 0.75rem', fontSize: '0.78rem', color: 'var(--text-dim)' }}>{subtitle}</p>}
        {children}
        <p style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)', marginTop: '1rem' }}>
          Describes conditions only - not a recommendation to buy, sell or reposition anything.
        </p>
      </div>
    </div>
  )
}

function SectionTitle({ children, right }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', margin: '0.9rem 0 0.35rem' }}>
      <div style={label}>{children}</div>
      {right && <div style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)' }}>{right}</div>}
    </div>
  )
}

function DetailsLink({ onClick }) {
  return (
    <button onClick={onClick} style={{ background: 'none', border: 'none', color: 'var(--accent)', cursor: 'pointer', fontSize: '0.75rem', padding: 0 }}>
      Details
    </button>
  )
}

function Bar({ value, color }) {
  const w = Math.max(0, Math.min(100, value ?? 0))
  return (
    <div style={{ background: 'rgba(128,128,128,0.18)', borderRadius: 3, height: 6, width: '100%' }}>
      <div style={{ width: `${w}%`, height: 6, borderRadius: 3, background: color }} />
    </div>
  )
}

// ─── Cards ──────────────────────────────────────────────────────────────────

function ScorecardCard({ sc, onDetails }) {
  return (
    <div style={panel}>
      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
        <div style={label}>Scorecard</div>
        <DetailsLink onClick={onDetails} />
      </div>
      <div style={{ display: 'flex', gap: '1.25rem', alignItems: 'baseline', margin: '0.35rem 0 0.15rem' }}>
        <span style={{ fontSize: '1.7rem', fontWeight: 800, color: scoreColor(sc.composite_15y) }}>{fmt(sc.composite_15y)}</span>
        <span style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)' }}>/100 · 15y</span>
        <span style={{ fontSize: '1.7rem', fontWeight: 800, color: scoreColor(sc.composite_25y) }}>{fmt(sc.composite_25y)}</span>
        <span style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)' }}>/100 · 25y</span>
      </div>
      <div style={{ fontSize: '0.72rem', color: 'var(--text-dim)', marginBottom: '0.5rem' }}>
        {sc.trend || '--'}{sc.change_4w != null && ` (${sc.change_4w > 0 ? '+' : ''}${sc.change_4w} pts in 4 wks)`}
        {sc.dispersion != null && ` · pillar spread ${sc.dispersion} pts`}
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead><tr><th style={th}>Pillar</th><th style={{ ...th, textAlign: 'right' }}>15y</th><th style={{ ...th, width: '40%' }} /><th style={{ ...th, textAlign: 'right' }}>25y</th></tr></thead>
        <tbody>
          {(sc.pillars || []).map(p => (
            <tr key={p.name}>
              <td style={td}>{p.name}</td>
              <td style={{ ...num, color: scoreColor(p.s15) }}>{fmt(p.s15, 0)}</td>
              <td style={{ ...td, verticalAlign: 'middle' }}><Bar value={p.s15} color={scoreColor(p.s15)} /></td>
              <td style={{ ...num, color: 'var(--text-dim)' }}>{fmt(p.s25, 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {sc.drivers?.length > 0 && (
        <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', marginTop: 6 }}>Weakest: {sc.drivers.join(' · ')}</div>
      )}
    </div>
  )
}

function HmmCard({ hmm, onDetails }) {
  const probs = hmm.now_probs || {}
  const tone = hmm.now_state === 'CRISIS' ? 'off' : hmm.now_state === 'CALM-BULL' ? 'on' : 'neutral'
  return (
    <div style={panel}>
      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
        <div style={label}>Hidden Markov model</div>
        <DetailsLink onClick={onDetails} />
      </div>
      <div style={{ margin: '0.4rem 0 0.2rem', display: 'flex', alignItems: 'center', gap: 8 }}>
        <span style={{ fontWeight: 800, color: VOTE_STYLE[tone].color, background: VOTE_STYLE[tone].bg, padding: '2px 10px', borderRadius: 5 }}>{hmm.now_state}</span>
        <span style={{ fontSize: '0.8rem', color: 'var(--text-dim)' }}>{fmt((probs[hmm.now_state] || 0) * 100, 0, '%')} real-time posterior</span>
      </div>
      <div style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)', marginBottom: '0.5rem' }}>
        {hmm.k} states chosen by BIC · {hmm.switches_52w} switches in 52 wks · fit through {hmm.fit_through}
      </div>
      {['CRISIS', 'TRANSITIONAL', 'CALM-BULL'].map(s => (
        <div key={s} style={{ display: 'grid', gridTemplateColumns: '110px 1fr 44px', gap: 8, alignItems: 'center', fontSize: '0.75rem', marginBottom: 4 }}>
          <span>{s}</span>
          <Bar value={(probs[s] || 0) * 100} color="#9575cd" />
          <span style={{ textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{fmt((probs[s] || 0) * 100, 0, '%')}</span>
        </div>
      ))}
      <div style={{ fontSize: '0.72rem', color: 'var(--text-dim)', marginTop: 6, background: 'rgba(128,128,128,0.08)', padding: '4px 8px', borderRadius: 5 }}>
        Full-sample (hindsight) view: <strong>{hmm.full_now_state}</strong>
        {hmm.realtime_agreement != null && ` · real-time matched it at ${hmm.realtime_agreement}% of quarterly refits`}
      </div>
    </div>
  )
}

function JumpCard({ jump, onDetails }) {
  const cmp = jump.hmm_compare || {}
  return (
    <div style={panel}>
      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
        <div style={label}>Jump model</div>
        <DetailsLink onClick={onDetails} />
      </div>
      <div style={{ margin: '0.4rem 0 0.2rem', display: 'flex', alignItems: 'center', gap: 8 }}>
        <VoteBadge vote={jump.now_state === 'BEAR' ? 'off' : 'on'} />
        <span style={{ fontWeight: 700 }}>{jump.now_state}</span>
        <span style={{ fontSize: '0.78rem', color: 'var(--text-dim)' }}>since {jump.state_since} · no posterior - judge by persistence</span>
      </div>
      <div style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)', marginBottom: '0.5rem' }}>Penalty λ = {jump.lam} (smallest with a median run of 26+ weeks)</div>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <tbody>
          <tr><td style={td}>Switches since {jump.since?.slice(0, 4)}</td><td style={num}>{jump.switches}</td></tr>
          <tr><td style={td}>Median run</td><td style={num}>{fmt(jump.median_run, 0)} wks</td></tr>
          <tr><td style={td}>HMM on same features: switches</td><td style={num}>{cmp.hmm_switches ?? '--'}</td></tr>
          <tr><td style={td}>Agreement with that HMM</td><td style={num}>{fmt(cmp.agreement, 1, '%')}</td></tr>
          <tr><td style={td}>That HMM says now</td><td style={num}>{cmp.hmm_now ?? '--'}</td></tr>
        </tbody>
      </table>
    </div>
  )
}

// ─── Detail modals ──────────────────────────────────────────────────────────

function Table({ cols, rows, highlight }) {
  return (
    <table style={{ width: '100%', borderCollapse: 'collapse', marginBottom: '0.75rem' }}>
      <thead><tr>{cols.map(c => <th key={c.key} style={{ ...th, textAlign: c.align || 'left' }}>{c.label}</th>)}</tr></thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i} style={highlight?.(r) ? { fontWeight: 700, background: 'rgba(128,128,128,0.08)' } : undefined}>
            {cols.map(c => (
              <td key={c.key} style={c.align === 'right' ? num : td}>{c.render ? c.render(r) : (r[c.key] ?? '--')}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function ScorecardModal({ sc, onClose }) {
  const groups = useMemo(() => {
    const out = {}
    for (const r of sc.indicators || []) (out[r.pillar] ||= []).push(r)
    return out
  }, [sc])
  return (
    <Modal title="Scorecard" onClose={onClose}
      subtitle="Each indicator's latest reading as a percentile of its own trailing window, sign-aligned so 100 = most risk-on. Pillars average their indicators; the composite averages the pillars. Ratio indicators are scored on their 13-week change so long trends do not decide the score.">
      {Object.entries(groups).map(([pillar, rows]) => (
        <div key={pillar}>
          <div style={{ ...label, margin: '0.5rem 0 0.15rem' }}>{pillar}</div>
          <Table rows={rows} cols={[
            { key: 'label', label: 'Indicator' },
            { key: 'latest', label: 'Latest', align: 'right', render: r => r.latest == null ? '--' : `${Number(r.latest).toLocaleString(undefined, { maximumFractionDigits: 4 })}${r.change_13w != null ? ` (${r.change_13w > 0 ? '+' : ''}${r.change_13w}%)` : ''}` },
            { key: 'as_of', label: 'As of' },
            { key: '15y', label: '15y', align: 'right', render: r => <span style={{ color: scoreColor(r['15y']) }}>{fmt(r['15y'])}</span> },
            { key: '25y', label: '25y', align: 'right', render: r => fmt(r['25y']) },
            { key: 'gap', label: 'Gap', align: 'right', render: r => r.gap == null ? '--' : `${r.gap > 0 ? '+' : ''}${r.gap}` },
          ]} />
        </div>
      ))}
      <p style={{ fontSize: '0.75rem', color: 'var(--text-dim)' }}>
        Credit leads, participation coincides, the curve lags. The indicators are correlated, so the composite is not 16 independent votes.
        Vote: on at 60 or more, off at 40 or less, neutral between.
      </p>
    </Modal>
  )
}

function HmmModal({ hmm, onClose }) {
  const names = hmm.state_names || []
  return (
    <Modal title="Hidden Markov model" onClose={onClose}
      subtitle={`Gaussian HMM (full covariance) on weekly S&P 500 return, 10-year yield change, gold return and S&P realized volatility (^GSPC, ^TNX, GC=F), since ${hmm.since} · ${hmm.weeks} weeks · Bae, Kim & Mulvey (2014).`}>
      <div style={label}>State count (BIC, lower is better; fits with a state under 3% occupancy are refused)</div>
      <Table rows={hmm.bic_table || []} highlight={r => r.chosen} cols={[
        { key: 'k', label: 'K' },
        { key: 'loglik', label: 'Log-lik', align: 'right' },
        { key: 'params', label: 'Params', align: 'right' },
        { key: 'bic', label: 'BIC', align: 'right' },
        { key: 'min_occ', label: 'Min occ', align: 'right', render: r => `${fmt(r.min_occ, 3)}${r.refused ? ' (refused)' : ''}` },
      ]} />
      <div style={label}>State profiles (equity leg, annualized; duration in weeks)</div>
      <Table rows={hmm.profiles || []} cols={[
        { key: 'state', label: 'State' },
        { key: 'occ', label: 'Occ %', align: 'right' },
        { key: 'ret', label: 'Ret %', align: 'right' },
        { key: 'vol', label: 'Vol %', align: 'right' },
        { key: 'sharpe', label: 'Sharpe', align: 'right' },
        { key: 'worst', label: 'Worst wk %', align: 'right' },
        { key: 'dur', label: 'Dur', align: 'right' },
      ]} />
      <div style={label}>Transition matrix (row = from)</div>
      <table style={{ width: '100%', borderCollapse: 'collapse', marginBottom: '0.75rem' }}>
        <thead><tr><th style={th} />{names.map(n => <th key={n} style={{ ...th, textAlign: 'right' }}>{n}</th>)}</tr></thead>
        <tbody>
          {(hmm.transition || []).map((row, i) => (
            <tr key={i}><td style={td}>{names[i]}</td>{row.map((v, j) => <td key={j} style={num}>{fmt(v, 3)}</td>)}</tr>
          ))}
        </tbody>
      </table>
      <div style={label}>Real-time vs full sample (quarterly refits)</div>
      <Table rows={hmm.realtime_table || []} highlight={r => r.real_time !== r.full_sample} cols={[
        { key: 'week', label: 'Week' },
        { key: 'real_time', label: 'Real-time' },
        { key: 'full_sample', label: 'Full sample' },
        { key: 'conf', label: 'Conf', align: 'right' },
      ]} />
      <p style={{ fontSize: '0.75rem', color: 'var(--text-dim)' }}>
        States are named from their equity behaviour: the most volatile is Crisis, other states with a Sharpe of 0.5 or more are Calm-Bull, the rest Transitional.
        Vote: Calm-Bull = on, Transitional = neutral, Crisis = off; the tripwire turns a Calm-Bull vote neutral when the off-calm probability has been above 10% two weeks running.
        Probabilities, not verdicts. The full-sample fit uses hindsight; the real-time read does not.
      </p>
    </Modal>
  )
}

function JumpModal({ jump, onClose }) {
  const cmp = jump.hmm_compare || {}
  return (
    <Modal title="Statistical jump model" onClose={onClose}
      subtitle={`K-means-style clustering of S&P 500 return / volatility / downside-volatility features (6- and 14-week half-lives) with a penalty on every switch · ${jump.weeks} weeks since ${jump.since?.slice(0, 4)} · Nystrup et al. (2020); Shu, Yu & Mulvey (2024).`}>
      <div style={label}>Jump penalty selection (smallest λ above 0 with median run of 26+ weeks; λ = 0 is plain k-means)</div>
      <Table rows={jump.lambda_table || []} highlight={r => r.chosen} cols={[
        { key: 'lam', label: 'λ' },
        { key: 'switches', label: 'Switches', align: 'right' },
        { key: 'median_run', label: 'Median run', align: 'right' },
        { key: 'min_occ', label: 'Min occ', align: 'right' },
      ]} />
      <div style={label}>State profiles</div>
      <Table rows={jump.profiles || []} cols={[
        { key: 'state', label: 'State' },
        { key: 'occ', label: 'Occ %', align: 'right' },
        { key: 'ret', label: 'Ret %', align: 'right' },
        { key: 'vol', label: 'Vol %', align: 'right' },
        { key: 'worst', label: 'Worst wk %', align: 'right' },
      ]} />
      <div style={label}>Jump model vs HMM on identical features</div>
      <p style={{ fontSize: '0.82rem', margin: '0.25rem 0 0.75rem' }}>
        Agreement {fmt(cmp.agreement, 1, '%')} · switches JM {cmp.jm_switches ?? '--'} vs HMM {cmp.hmm_switches ?? '--'} · now JM {cmp.jm_now ?? '--'} / HMM {cmp.hmm_now ?? '--'}
      </p>
      <div style={label}>Recent weeks</div>
      <Table rows={(jump.recent || []).slice().reverse()} cols={[
        { key: 'week', label: 'Week' },
        { key: 'state', label: 'State', render: r => <span style={{ color: r.state === 'BEAR' ? '#ef5350' : '#4caf50', fontWeight: 700 }}>{r.state}</span> },
      ]} />
    </Modal>
  )
}

// ─── History strip ──────────────────────────────────────────────────────────

const LABEL_COL = 240
const MARKET_COLORS = { spx: '#e0e8f5', rsp: '#4fc3f7', band: 'rgba(255,167,38,0.16)', cross: '#ffa726', bottom: '#cfd8dc' }
// Rows named in the hover readout, in strip order (context rows left out).
const READOUT_ROWS = ['hmm_full', 'jump_full', 'market_rule', 'hedged_credit', 'scorecard', 'app_regime', 'blend4', 'consensus', 'hmm', 'jump']
const shortDate = iso => new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
const fmtPct = v => v == null ? '--' : `${v > 0 ? '+' : ''}${v.toFixed(1)}%`

// Index of a sell-off date on the strip; dates before the strip map to -1.
function weekIndex(weeks, iso) {
  const i = weeks.indexOf(iso)
  if (i >= 0) return i
  return iso < weeks[0] ? -1 : weeks.findIndex(w => w >= iso)
}

// A tick step that gives about four to six labels across the range.
function tickStep(range) {
  const steps = [2, 5, 10, 20, 25, 50, 100]
  return steps.find(s => range / s <= 6) || 100
}

// The S&P 500 and equal-weight S&P 500, week by week on the same columns as the
// votes below, with the S&P 500's 10%+ sell-offs shaded.
function MarketChart({ weeks, market, hover }) {
  const n = weeks.length
  const series = useMemo(() => {
    const change = vals => {
      const base = vals.find(v => v != null)
      return vals.map(v => (v == null || base == null ? null : (v / base - 1) * 100))
    }
    return { spx: change(market.spx || []), rsp: change(market.rsp || []) }
  }, [market])
  const all = [...series.spx, ...series.rsp].filter(v => v != null)
  if (!all.length) return null
  const step = tickStep(Math.max(...all) - Math.min(...all) || 10)
  const lo = Math.floor(Math.min(0, ...all) / step) * step
  const hi = Math.ceil(Math.max(0, ...all) / step) * step
  const y = v => 100 - ((v - lo) / (hi - lo)) * 100
  const ticks = []
  for (let t = lo; t <= hi + 1e-9; t += step) ticks.push(t)
  const path = vals => vals.map((v, i) => (v == null ? null : `${i + 0.5},${y(v).toFixed(2)}`)).filter(Boolean).join(' ')
  const bands = (market.selloffs || []).map(e => ({ ...e, p: weekIndex(weeks, e.peak), c: weekIndex(weeks, e.cross), t: weekIndex(weeks, e.trough) }))
  const height = 170
  return (
    <div style={{ display: 'grid', gridTemplateColumns: `${LABEL_COL}px 1fr`, marginBottom: 4 }}>
      <div style={{ position: 'relative', height, paddingRight: 8 }}>
        <div style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--text)' }}>Market, week by week</div>
        <div style={{ fontSize: '0.66rem', color: 'var(--text-dim-2)', lineHeight: 1.35, marginTop: 2, maxWidth: 150 }}>
          Weekly close, % change since {shortDate(weeks[0])}
        </div>
        {ticks.map(t => (
          <span key={t} style={{ position: 'absolute', right: 8, top: `calc(${(y(t) / 100) * height}px - 7px)`, fontSize: '0.66rem',
            color: t === 0 ? 'var(--text-dim)' : 'var(--text-dim-2)' }}>{fmtPct(t).replace('.0', '')}</span>
        ))}
      </div>
      <div style={{ position: 'relative', height }}>
        <svg viewBox={`0 0 ${n} 100`} preserveAspectRatio="none" width="100%" height={height} role="img"
          aria-label="Line chart of the S&P 500 and the equal-weight S&P 500, as percent change over the three years shown, with 10% or larger S&P 500 sell-offs shaded"
          style={{ display: 'block', overflow: 'visible' }}>
          {bands.map(b => (
            <rect key={b.peak} x={Math.max(b.p, 0)} width={Math.max(b.t - Math.max(b.p, 0) + 1, 1)} y={0} height={100} fill={MARKET_COLORS.band} />
          ))}
          {ticks.map(t => (
            <line key={t} x1={0} x2={n} y1={y(t)} y2={y(t)} stroke={t === 0 ? 'rgba(255,255,255,0.35)' : 'var(--grid-line)'}
              strokeDasharray={t === 0 ? '' : '2 3'} vectorEffect="non-scaling-stroke" strokeWidth={1} />
          ))}
          <polyline points={path(series.rsp)} fill="none" stroke={MARKET_COLORS.rsp} strokeWidth={1.6} strokeDasharray="5 3" vectorEffect="non-scaling-stroke" />
          <polyline points={path(series.spx)} fill="none" stroke={MARKET_COLORS.spx} strokeWidth={2} vectorEffect="non-scaling-stroke" />
        </svg>
        {bands.map(b => {
          // Near the right edge, hang the labels to the left of their spot so they stay on the chart.
          const at = (i, extra = {}) => {
            const pct = ((i + 0.5) / n) * 100
            return pct > 80 ? { right: `${100 - pct}%`, ...extra } : { left: `${pct}%`, ...extra }
          }
          const tag = { position: 'absolute', fontSize: '0.64rem', fontWeight: 700, background: 'rgba(14,21,37,0.8)', padding: '0 3px', borderRadius: 3, whiteSpace: 'nowrap' }
          const same = b.c === b.t
          const start = (Math.max(b.p, 0) / n) * 100
          return <React.Fragment key={`l-${b.peak}`}>
            <span title={`S&P 500 sell-off: peak ${shortDate(b.peak)}, first closed 10% below it ${shortDate(b.cross)}, ${b.ongoing ? 'lowest close so far' : 'lowest close'} ${shortDate(b.trough)}`}
              style={{ ...tag, top: 2, color: MARKET_COLORS.cross, ...(start > 80 ? { right: `${100 - ((b.t + 1) / n) * 100}%` } : { left: `${start}%` }) }}>
              S&amp;P 500 sell-off {b.depth}%{b.ongoing ? ' so far' : ''}{b.p < 0 ? ' (began earlier)' : ''}
            </span>
            {b.c >= 0 && <span style={{ ...tag, bottom: same ? 2 : 16, color: MARKET_COLORS.cross, ...at(b.c) }}>{same ? (b.ongoing ? 'down 10% & low so far, same week' : 'down 10% & low, same week') : 'down 10%'}</span>}
            {!same && b.t >= 0 && <span style={{ ...tag, bottom: 2, color: MARKET_COLORS.bottom, ...at(b.t) }}>{b.ongoing ? 'low so far' : 'low'}</span>}
          </React.Fragment>
        })}
      </div>
    </div>
  )
}

function MarketLegend() {
  const item = (swatch, text) => <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>{swatch}{text}</span>
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px 16px', fontSize: '0.72rem', color: 'var(--text-dim)', margin: '2px 0 8px' }}>
      {item(<span style={{ width: 18, height: 0, borderTop: `2px solid ${MARKET_COLORS.spx}` }} />, 'S&P 500 (^GSPC)')}
      {item(<span style={{ width: 18, height: 0, borderTop: `2px dashed ${MARKET_COLORS.rsp}` }} />, 'Equal-weight S&P 500 (RSP)')}
      {item(<span style={{ width: 14, height: 10, background: MARKET_COLORS.band, border: '1px solid rgba(255,167,38,0.4)' }} />, 'S&P 500 sell-off of 10% or more, peak to bottom')}
      {item(<span style={{ width: 0, height: 12, borderLeft: `2px dashed ${MARKET_COLORS.cross}` }} />, 'week the S&P 500 first closed 10% below its peak')}
      {item(<span style={{ width: 0, height: 12, borderLeft: `2px dotted ${MARKET_COLORS.bottom}` }} />, 'week of the bottom')}
    </div>
  )
}

function HoverReadout({ weeks, market, rows, hover }) {
  const base = v => (market?.[v] || []).find(x => x != null)
  if (hover == null) {
    return <div style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)', minHeight: 36, padding: '4px 0' }}>
      Point at any week on the chart or the strip to see the market that week and every model&apos;s vote.
    </div>
  }
  const w = weeks[hover]
  const val = k => market?.[k]?.[hover]
  const pct = k => (val(k) == null || base(k) == null ? null : (val(k) / base(k) - 1) * 100)
  const inSell = (market?.selloffs || []).find(e => e.peak <= w && w <= e.trough)
  const rowLabel = Object.fromEntries(HISTORY_ROWS.map(r => [r.key, r.note && r.note !== '%' ? `${r.label} (${r.note})` : r.label]))
  return (
    <div style={{ fontSize: '0.72rem', color: 'var(--text)', minHeight: 36, padding: '4px 0', lineHeight: 1.6 }}>
      <strong>Week ending {shortDate(w)}</strong>
      {' · '}S&amp;P 500 {val('spx')?.toLocaleString() ?? '--'} ({fmtPct(pct('spx'))} since {shortDate(weeks[0])})
      {' · '}RSP {val('rsp') ?? '--'} ({fmtPct(pct('rsp'))})
      {inSell && <span style={{ color: MARKET_COLORS.cross }}>{' · '}in the {inSell.depth}% sell-off from the {shortDate(inSell.peak)} peak{w >= inSell.cross ? ' (already down 10%+)' : ''}</span>}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '2px 12px' }}>
        {READOUT_ROWS.map(k => {
          const v = rows[k]?.[hover]
          return <span key={k} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, color: 'var(--text-dim)' }}>
            <span style={{ width: 8, height: 8, borderRadius: 2, background: VOTE_STYLE[v]?.color || EMPTY_CELL }} />
            {rowLabel[k]}: {VOTE_STYLE[v]?.label || 'no reading'}
          </span>
        })}
      </div>
    </div>
  )
}

// A strip row's name; hovering or focusing it shows what the row is and how it is colored.
function RowLabel({ row }) {
  const [open, setOpen] = useState(false)
  return (
    <div style={{ position: 'relative', fontSize: '0.75rem', fontWeight: row.bold ? 800 : 400, color: row.context ? 'var(--text-dim)' : 'var(--text)' }}>
      <span tabIndex={0} role="button" aria-describedby={open ? `tip-${row.key}` : undefined}
        onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)} onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}
        style={{ cursor: 'help', borderBottom: '1px dotted var(--text-dim-2)', outline: 'none' }}>
        {row.label}
        {row.note && <span style={{ fontSize: '0.64rem', color: 'var(--text-dim-2)', marginLeft: 5 }}>({row.note})</span>}
        {row.extra && <span style={{ fontSize: '0.64rem', color: 'var(--accent)', marginLeft: 5 }}>in your 6 only</span>}
        <span aria-hidden="true" style={{ fontSize: '0.62rem', color: 'var(--text-dim-2)', marginLeft: 4 }}>ⓘ</span>
      </span>
      {open && row.tip && (
        <div id={`tip-${row.key}`} role="tooltip" style={{ position: 'absolute', left: 0, top: 'calc(100% + 4px)', zIndex: 30, width: 380,
          background: 'var(--p-0e1525, #0e1525)', border: '1px solid var(--accent)', borderRadius: 6, padding: '8px 10px',
          boxShadow: '0 6px 18px rgba(0,0,0,0.45)', fontSize: '0.74rem', fontWeight: 400, lineHeight: 1.5, color: 'var(--text)' }}>
          <div style={{ fontWeight: 800, marginBottom: 4 }}>{row.label}{row.note ? ` (${row.note})` : ''}</div>
          {row.tip.map((t, i) => <p key={i} style={{ margin: i ? '6px 0 0' : 0 }}>{t}</p>)}
        </div>
      )}
    </div>
  )
}

function HistoryStrip({ history }) {
  const weeks = useMemo(() => history?.weeks || [], [history])
  const rows = history?.rows || {}
  const market = history?.market
  const [hover, setHover] = useState(null)
  const years = useMemo(() => {
    const out = []
    weeks.forEach((w, i) => {
      const y = w.slice(0, 4)
      if (i === 0 || weeks[i - 1].slice(0, 4) !== y) out.push({ i, y })
    })
    // A year that shows only a few weeks at the left edge would overlap the next label.
    return out.length > 1 && out[1].i < 10 ? out.slice(1) : out
  }, [weeks])
  if (!weeks.length) return null
  const n = weeks.length
  const hasMarket = Boolean(market?.spx?.some(v => v != null))
  const bands = hasMarket ? (market.selloffs || []).map(e => ({ c: weekIndex(weeks, e.cross), t: weekIndex(weeks, e.trough), key: e.peak })) : []
  // Vertical lines through the chart and every row, at a week's column.
  const colLeft = i => `calc(${LABEL_COL}px + (100% - ${LABEL_COL}px) * ${(i + 0.5) / n})`
  const onMove = e => {
    const box = e.currentTarget.getBoundingClientRect()
    const x = e.clientX - box.left - LABEL_COL
    const i = Math.floor((x / (box.width - LABEL_COL)) * n)
    setHover(x >= 0 && i >= 0 && i < n ? i : null)
  }
  return (
    <div style={panel}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
        <div style={label}>Last 3 years, week by week: the market and each model&apos;s vote</div>
        <div style={{ display: 'flex', gap: 12, fontSize: '0.72rem', color: 'var(--text-dim)' }}>
          {['on', 'neutral', 'off'].map(v => (
            <span key={v} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
              <span style={{ width: 10, height: 10, borderRadius: 2, background: VOTE_STYLE[v].color }} />
              {v === 'neutral' ? 'neutral · transitional / caution' : VOTE_STYLE[v].label.toLowerCase()}
            </span>
          ))}
        </div>
      </div>
      {hasMarket && <>
        <p style={{ fontSize: '0.72rem', color: 'var(--text-dim)', margin: '0 0 4px', lineHeight: 1.5 }}>
          <strong style={{ color: 'var(--text)' }}>How to read it:</strong> the chart shows how the stock market moved each week, and the colored rows
          under it show what each model said that same week. Look straight down from a shaded sell-off: a model that had turned red (risk-off) before
          the orange dashed line got you out before the S&amp;P 500 was down 10%; one that turned green (risk-on) soon after the dotted bottom line got
          you back in near the low. The top Hidden Markov and Jump model rows use hindsight, so check them against their real-time rows at the bottom.
        </p>
        <MarketLegend />
      </>}
      <div style={{ position: 'relative' }} onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        {hasMarket && <MarketChart weeks={weeks} market={market} hover={hover} />}
        {hasMarket && <div style={{ display: 'grid', gridTemplateColumns: `${LABEL_COL}px 1fr`, margin: '2px 0 6px' }}>
          <div style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--text)' }}>Model votes, same weeks
            <div style={{ fontSize: '0.64rem', fontWeight: 400, color: 'var(--text-dim-2)' }}>Point at a name for what it means</div>
            <div style={{ fontSize: '0.64rem', fontWeight: 700, letterSpacing: 0.5, textTransform: 'uppercase', color: 'var(--text-dim-2)', marginTop: 6 }}>His 4 models, then the 2 this app adds</div></div>
          <div style={{ borderTop: '1px solid var(--grid-line)', alignSelf: 'center' }} />
        </div>}
        {HISTORY_ROWS.map(row => {
          if (row.key.startsWith('divider')) return <div key={row.key} style={{ borderTop: '1px dashed var(--grid-line)', margin: '6px 0 3px', paddingTop: 3,
            fontSize: '0.64rem', fontWeight: 700, letterSpacing: 0.5, textTransform: 'uppercase', color: 'var(--text-dim-2)' }}>{row.label}</div>
          const vals = rows[row.key] || []
          return (
            <div key={row.key} style={{ display: 'grid', gridTemplateColumns: `${LABEL_COL}px 1fr`, alignItems: 'center', marginBottom: 3 }}>
              <RowLabel row={row} />
              <div style={{ display: 'grid', gridTemplateColumns: `repeat(${n}, 1fr)`, gap: 1, height: row.bold ? 16 : 12 }}>
                {weeks.map((w, i) => {
                  const v = vals[i]
                  return <div key={w} title={`${w}: ${VOTE_STYLE[v]?.label || 'no reading'}`} style={{ background: VOTE_STYLE[v]?.color || EMPTY_CELL, borderRadius: 1 }} />
                })}
              </div>
            </div>
          )
        })}
        {bands.flatMap(b => [
          b.c >= 0 && <div key={`c-${b.key}`} style={{ position: 'absolute', top: 0, bottom: 0, left: colLeft(b.c), borderLeft: `2px dashed ${MARKET_COLORS.cross}`, pointerEvents: 'none' }} />,
          b.t >= 0 && <div key={`t-${b.key}`} style={{ position: 'absolute', top: 0, bottom: 0, left: colLeft(b.t), borderLeft: `2px dotted ${MARKET_COLORS.bottom}`, pointerEvents: 'none' }} />,
        ])}
        {hover != null && <div style={{ position: 'absolute', top: 0, bottom: 0, left: `calc(${LABEL_COL}px + (100% - ${LABEL_COL}px) * ${hover / n})`,
          width: `calc((100% - ${LABEL_COL}px) / ${n})`, minWidth: 2, outline: '1px solid rgba(255,255,255,0.85)', background: 'rgba(255,255,255,0.12)', pointerEvents: 'none' }} />}
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: `${LABEL_COL}px 1fr`, marginTop: 2 }}>
        <div />
        <div style={{ position: 'relative', height: 14 }}>
          {years.map(({ i, y }) => (
            <span key={y} style={{ position: 'absolute', left: `${(i / n) * 100}%`, fontSize: '0.68rem', color: 'var(--text-dim-2)' }}>{y}</span>
          ))}
        </div>
      </div>
      {hasMarket && <HoverReadout weeks={weeks} market={market} rows={rows} hover={hover} />}
      <p style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', margin: '6px 0 0' }}>
        {hasMarket && <>Both market lines start at 0% on the first week shown, so they compare how far each moved, not their prices. A sell-off band runs from the
          S&amp;P 500&apos;s peak to its lowest weekly close; the label gives its depth. These are the same 10% sell-offs that Which rules have worked scores each model against. </>}
        The top four rows are his 4 models, combined in His Blend; Scorecard and App regime (in your 6 only) are the two this app adds, and Your Consensus averages all six.
        The top Hidden Markov and Jump model rows are shown with hindsight, as in his layout; His Blend and Your Consensus use their real-time readings, shown at the bottom.
        Rows under the second dashed line are context, not votes. SPX dealer gamma needs options open-interest history the app does not collect.
        % above 200-day: green 60%+, purple 40-60%, red under 40% (today's S&P 500 members, so older weeks read healthier than they were).
        Weekly quadrant: green when market-priced growth is rising, red when falling.
      </p>
    </div>
  )
}

// ─── Main tab ───────────────────────────────────────────────────────────────

export default function RiskConsensusTab({ pf }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)
  const [modal, setModal] = useState(null)
  const [showHelp, setShowHelp] = useState(false)

  const load = useCallback((force = false) => {
    setLoading(true)
    setError(null)
    pf('/api/macro/risk-consensus', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ force }),
    })
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  useEffect(() => { load(false) }, [load])

  if (!data) {
    return (
      <div className="card" style={{ padding: '2.5rem 1.25rem', textAlign: 'center', color: 'var(--text-dim)' }}>
        {error ? (
          <>
            <span style={{ color: 'var(--neg-2)' }}>Could not build the risk consensus: {error}</span>
            <div style={{ marginTop: 8 }}><button className="btn btn-primary" onClick={() => load(false)}>Retry</button></div>
          </>
        ) : (
          <div role="status" aria-live="polite" data-busy-label-off style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.9rem' }}>
            <span className="spinner" style={{ width: 40, height: 40, borderWidth: 3 }} aria-hidden="true" />
            <div style={{ fontSize: '0.95rem', color: 'var(--text)' }}>Building the risk consensus...</div>
            <div style={{ fontSize: '0.78rem' }}>The first load of the week fits the models and takes about 20 seconds; later loads reuse them.</div>
          </div>
        )}
      </div>
    )
  }

  const c = data.consensus || {}
  const b4 = data.blend4
  const cs = VOTE_STYLE[c.label] || VOTE_STYLE.neutral
  const strip = data.strip || {}
  const val = data.valuation

  return (
    <div>
      {/* Consensus headline */}
      <div className="card" style={{ padding: '0.9rem 1.1rem', marginBottom: '0.75rem', borderLeft: `4px solid ${cs.color}` }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap' }}>
          <div>
            <div style={label}>Risk consensus · {c.headline}</div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginTop: 6, flexWrap: 'wrap' }}>
              <VoteBadge vote={c.label} big />
              <span style={{ fontSize: '0.85rem', color: 'var(--text-dim)' }}>
                since {c.since || '--'} · score {c.score > 0 ? '+' : ''}{fmt(c.score, 2)} (on at +0.33, off at -0.33)
              </span>
            </div>
            <div style={{ fontSize: '0.8rem', marginTop: 6, color: 'var(--text-dim)' }}>
              <span style={{ color: VOTE_STYLE.on.color }}>{c.counts?.on ?? 0} risk-on</span> ·{' '}
              <span style={{ color: VOTE_STYLE.neutral.color }}>{c.counts?.neutral ?? 0} neutral</span> ·{' '}
              <span style={{ color: VOTE_STYLE.off.color }}>{c.counts?.off ?? 0} risk-off</span>
              {c.changed && c.previous && <> · changed from <strong>{VOTE_STYLE[c.previous]?.label}</strong> last week</>}
            </div>
            {b4 && (
              <div style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid var(--grid-line)', fontSize: '0.8rem', color: 'var(--text-dim)' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <span style={label}>His 4-model Blend</span>
                  <VoteBadge vote={b4.label} />
                  <span>since {b4.since || '--'}</span>
                  <span style={{ color: b4.agree_now ? VOTE_STYLE.on.color : '#ffb74d', fontWeight: 600 }}>
                    {b4.agree_now ? 'agrees with your consensus' : 'differs from your consensus'}
                  </span>
                </div>
                <div style={{ marginTop: 4 }}>
                  {b4.firing?.length ? <>Firing: {b4.firing.map(k => BLEND_NAMES[k] || k).join(', ')}. </> : 'Nothing firing. '}
                  Over the last {b4.weeks_compared} weeks the two matched {fmt(b4.agreement_pct, 0, '%')} of the time; your 6 were more cautious in {b4.consensus_more_cautious} weeks, his 4 in {b4.blend_more_cautious}.
                </div>
              </div>
            )}
          </div>
          <div style={{ textAlign: 'right', fontSize: '0.72rem', color: 'var(--text-dim-2)' }}>
            <div>Data through {data.as_of} · built {data.generated_at}</div>
            <div>Models fit through {data.models_fit_through}</div>
            <button className="btn btn-secondary" style={{ marginTop: 6, fontSize: '0.75rem', padding: '3px 10px' }} disabled={loading} onClick={() => load(true)}
              title="Download fresh data and refit the models (about 20 seconds)">
              {loading ? 'Refreshing...' : 'Refresh & refit'}
            </button>
          </div>
        </div>
        {error && <div style={{ color: 'var(--neg-2)', fontSize: '0.8rem', marginTop: 6 }}>{error}</div>}
      </div>

      {/* Market strip */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '0.6rem', marginBottom: '0.75rem' }}>
        <div style={panel}>
          <div style={label}>Volatility</div>
          <div style={{ fontSize: '0.95rem', marginTop: 4 }}>VIX {fmt(strip.vix, 2)} · VIX3M {fmt(strip.vix3m, 2)}</div>
        </div>
        <div style={{ ...panel, borderLeft: `3px solid ${(strip.pct_above_200 ?? 0) >= 60 ? '#4caf50' : (strip.pct_above_200 ?? 0) < 40 ? '#ef5350' : '#9575cd'}` }}>
          <div style={label}>Participation</div>
          <div style={{ fontSize: '0.95rem', marginTop: 4 }}>
            {fmt(strip.pct_above_200, 0, '%')} above 200-day{strip.above_200 != null && ` (${strip.above_200} of ${strip.members_total})`}
          </div>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)' }}>
            {strip.participation_universe}{strip.ew_cap_13w != null && ` · equal-weight ${strip.ew_cap_13w > 0 ? 'gaining on' : 'lagging'} the index (${strip.ew_cap_13w > 0 ? '+' : ''}${strip.ew_cap_13w}% 13w)`}
          </div>
        </div>
        <div style={{ ...panel, borderLeft: `3px solid ${strip.liquidity_lean === 'rising' ? '#4caf50' : strip.liquidity_lean === 'falling' ? '#ef5350' : '#90a4ae'}` }}>
          <div style={label}>Fed net liquidity</div>
          <div style={{ fontSize: '0.95rem', marginTop: 4 }}>{strip.liquidity || (data.fred_key_required ? 'Needs a FRED key' : '--')}</div>
        </div>
      </div>

      {/* Votes */}
      <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '0.75rem' }}>
        <SectionTitle right="each reading votes once; the consensus is the average">All models together</SectionTitle>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead><tr><th style={th}>Model</th><th style={th}>Input</th><th style={th}>Reading</th><th style={th}>Since</th><th style={{ ...th, textAlign: 'right' }}>Vote</th></tr></thead>
          <tbody>
            {(data.models || []).map(m => (
              <tr key={m.key}>
                <td style={{ ...td, fontWeight: 600, whiteSpace: 'nowrap' }}>
                  {m.name}
                  {m.note && <div style={{ fontSize: '0.66rem', fontWeight: 400, color: 'var(--text-dim-2)', whiteSpace: 'normal' }}>{m.note}</div>}
                  {!['hmm', 'jump', 'market_rule', 'hedged_credit'].includes(m.key) && <div style={{ fontSize: '0.66rem', fontWeight: 400, color: 'var(--accent)' }}>yours - not in his Blend</div>}
                </td>
                <td style={{ ...td, color: 'var(--text-dim)', fontSize: '0.74rem' }}>{m.input}</td>
                <td style={td}>{m.reading}</td>
                <td style={{ ...td, whiteSpace: 'nowrap', color: 'var(--text-dim)' }}>{m.since || '--'}</td>
                <td style={{ ...td, textAlign: 'right' }}><VoteBadge vote={m.vote} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Model cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '0.75rem', marginBottom: '0.75rem' }}>
        {data.scorecard && <ScorecardCard sc={data.scorecard} onDetails={() => setModal('scorecard')} />}
        {data.hmm && <HmmCard hmm={data.hmm} onDetails={() => setModal('hmm')} />}
        {data.jump && <JumpCard jump={data.jump} onDetails={() => setModal('jump')} />}
      </div>

      {/* Context */}
      <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '0.75rem' }}>
        <SectionTitle right="no vote">Context - what's underneath the models</SectionTitle>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead><tr><th style={th}>Layer</th><th style={th}>Reading</th><th style={{ ...th, textAlign: 'right' }}>Leans</th></tr></thead>
          <tbody>
            {(data.context || []).map(r => (
              <tr key={r.key}>
                <td style={td}><div style={{ fontWeight: 600 }}>{r.layer}</div><div style={{ fontSize: '0.68rem', color: 'var(--text-dim-2)' }}>{r.sub}</div></td>
                <td style={td}>{r.reading}</td>
                <td style={{ ...td, textAlign: 'right' }}>
                  <span style={{ fontSize: '0.72rem', fontWeight: 700, color: LEAN_TONE[r.tone] || 'var(--text-dim)', border: `1px solid ${(LEAN_TONE[r.tone] || '#888')}55`, borderRadius: 4, padding: '1px 7px', whiteSpace: 'nowrap' }}>{r.lean}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {val && (
          <p style={{ fontSize: '0.78rem', margin: '0.6rem 0 0', color: 'var(--text-dim)' }}>
            <strong style={{ color: 'var(--text-strong)' }}>Valuation backdrop:</strong> US corporate equities are worth about {fmt(val.estimate, 2)}x GDP
            (estimate for today), the {fmt(val.percentile, 0)}th percentile since {val.since}; the long-run median is {fmt(val.median, 2)}x.
            Last published: {fmt(val.published, 2)}x for {val.published_q}{val.spx_change != null && `; S&P 500 ${val.spx_change > 0 ? '+' : ''}${val.spx_change}% since`}.
            Slow-moving - it says little about the next few months. No vote.
          </p>
        )}
      </div>

      <div style={{ marginBottom: '0.75rem' }}><HistoryStrip history={data.history} /></div>

      <RiskAccuracySection pf={pf} />

      {/* How it works */}
      <div className="card" style={{ padding: '0.6rem 1rem', marginBottom: '0.75rem' }}>
        <button onClick={() => setShowHelp(s => !s)} style={{ background: 'none', border: 'none', color: 'var(--accent)', cursor: 'pointer', padding: 0, fontSize: '0.82rem' }}>
          {showHelp ? '▾' : '▸'} How the consensus is built
        </button>
        {showHelp && (
          <div style={{ fontSize: '0.78rem', color: 'var(--text-dim)', lineHeight: 1.55, marginTop: 6 }}>
            <p style={{ margin: '0 0 0.4rem' }}>Six readings each vote <strong>risk-on (+1)</strong>, <strong>neutral (0)</strong> or <strong>risk-off (-1)</strong>. The consensus is their average: +0.33 or above is Risk-on, -0.33 or below is Risk-off, anything between is Neutral. A reading with no data does not vote.</p>
            <ul style={{ margin: '0 0 0.4rem', paddingLeft: '1.2rem' }}>
              <li><strong>Scorecard</strong> - 16 indicators across policy, credit, volatility, market structure and growth, scored as percentiles of their last 15 years.</li>
              <li><strong>Hidden Markov model</strong> - finds calm, transitional and crisis states in weekly stock, bond, gold and volatility data; votes from the real-time probability.</li>
              <li><strong>Jump model</strong> - splits S&P 500 history into bull and bear stretches, charging a penalty for every switch so it only changes on persistent moves.</li>
              <li><strong>Market quadrant rule</strong> (based on the ORCA rule by Vukovic, whose exact inputs are not public) - the Regime Quadrants tab's market-priced quadrant; growth-up quadrants vote on, growth-down vote off, after holding two weeks.</li>
              <li><strong>Hedged credit</strong> - high-yield bonds with the interest-rate part hedged out (HYG minus 0.45x IEF); off when it has lost more than 2% over 13 weeks, two weeks running.</li>
              <li><strong>App regime</strong> - the Regime Quadrants tab's economic-data quadrant checked against its market quadrant: both growth-up = on, both growth-down = off, disagreement = neutral (the tab's "Hold").</li>
            </ul>
            <p style={{ margin: '0 0 0.4rem' }}>
              <strong>His 4-model Blend</strong> uses only HMM, Jump model, the ORCA-based rule and Hedged HYG, in layers: risk-off when Hedged HYG or the Jump model says so;
              caution (neutral) when the ORCA-based rule says risk-off or the HMM is off calm; risk-on otherwise. It is shown beside your consensus for comparison and does not change it.
            </p>
            <p style={{ margin: 0 }}>
              The market quadrant rule and the app regime both use the market-priced quadrant, so they are not fully independent. Dealer gamma is not included: it needs
              per-strike options open interest history that the app does not collect. The models fit once per completed week (about 20 seconds) and are reused until the next week closes.
            </p>
          </div>
        )}
      </div>

      {data.notes?.length > 0 && <p style={{ fontSize: '0.75rem', color: 'var(--p-ff9800)' }}>{data.notes.join(' ')}</p>}
      {data.fred_key_required && (
        <p style={{ fontSize: '0.75rem', color: 'var(--p-ff9800)' }}>Add a FRED API key in Settings to include the economic indicators, Fed liquidity and the app regime vote.</p>
      )}
      <p style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)' }}>Describes market conditions only - not advice to buy, sell or change anything.</p>

      {modal === 'scorecard' && <ScorecardModal sc={data.scorecard} onClose={() => setModal(null)} />}
      {modal === 'hmm' && <HmmModal hmm={data.hmm} onClose={() => setModal(null)} />}
      {modal === 'jump' && <JumpModal jump={data.jump} onClose={() => setModal(null)} />}
    </div>
  )
}
