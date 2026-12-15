import React, { useCallback, useEffect, useState } from 'react'
import { AVERAGE_LINES, HistoryChart, TimeFrameBar } from './HistoryChart'
import { MACRO_DEFAULT_TIME_FRAME } from '../utils/macroHistory'
import '../pages/MacroHistory.css'

// The long-view sections of the Macro Pulse tab, each a row of cards with a
// reading's full history and its 10, 20 and 50-year averages:
// - Recession signals: the 10-yr minus 3-month and 10-yr minus 2-yr yield
//   curves and copper ÷ gold (/api/macro/recession-signals).
// - Credit & financial stress: the high-yield bond spread and the St. Louis
//   and Chicago Fed stress indexes (/api/macro/credit-stress).
// - Small caps vs. large caps, IWM ÷ SPY, on the Breadth tab (/api/macro/small-vs-large).
// Built by backend/macro_recession.py; this file only draws.

const TONE = {
  red: { color: '#ef9a9a', background: 'rgba(239,83,80,0.16)' },
  amber: { color: '#ffd54f', background: 'rgba(255,193,7,0.16)' },
  green: { color: '#81c784', background: 'rgba(76,175,80,0.16)' },
  grey: { color: 'var(--text-dim)', background: 'rgba(128,128,128,0.16)' },
}

const label = { fontSize: '0.68rem', fontWeight: 700, letterSpacing: 0.8, textTransform: 'uppercase', color: 'var(--text-dim-2)' }
const mono = { fontFamily: 'ui-monospace, SFMono-Regular, Consolas, monospace', fontVariantNumeric: 'tabular-nums' }

function fmt(v, dec) {
  if (v == null || !Number.isFinite(Number(v))) return '—'
  const x = Number(v)
  return `${x < 0 ? '−' : ''}${Math.abs(x).toFixed(dec)}`
}
function fmtSigned(v, dec) {
  if (v == null || !Number.isFinite(Number(v))) return '—'
  const x = Number(v)
  return `${x > 0 ? '+' : x < 0 ? '−' : ''}${Math.abs(x).toFixed(dec)}`
}

function chartFormat(card) {
  const d = card.dec ?? 2
  return { axis: { tickformat: `.${d}f` }, hover: `%{y:.${d}f}${card.unit ? ` ${card.unit}` : ''}` }
}

function SignalCard({ card, frameId }) {
  const tone = TONE[card.badge?.tone] || TONE.grey
  return (
    <div className="card mh-card" style={{ padding: '0.75rem 0.9rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8, flexWrap: 'wrap' }}>
        <h3 style={{ margin: 0, fontSize: '1rem', color: 'var(--text-strong)' }}>{card.title}</h3>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: 8 }}>
          <span style={{ ...mono, fontSize: '1.15rem', fontWeight: 700, color: 'var(--text-strong)' }}>
            {fmt(card.latest, card.dec)}{card.unit ? ` ${card.unit}` : ''}
          </span>
          {card.badge && (
            <span style={{ fontSize: '0.74rem', fontWeight: 600, padding: '1px 8px', borderRadius: 4, ...tone }}>{card.badge.text}</span>
          )}
        </div>
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 6, fontSize: '0.74rem', marginTop: 2 }}>
        <span style={mono} title="Today's reading minus each long-run average">
          {AVERAGE_LINES.map(avg => (
            <span key={avg.years} style={{ marginRight: 10 }}>
              <span style={{ color: avg.color }}>vs {avg.years}y</span>{' '}
              <strong>{card.vs?.[avg.years] == null ? '—' : fmtSigned(card.vs[avg.years], card.dec)}</strong>
            </span>
          ))}
        </span>
        <span style={{ ...mono, color: 'var(--text-dim)' }}>since {card.since}</span>
      </div>
      <div style={{ background: 'rgba(128,128,128,0.08)', borderRadius: 6, padding: '0.5rem 0.7rem', margin: '0.5rem 0 0.3rem', lineHeight: 1.45 }}>
        <div style={{ fontSize: '0.88rem' }}>
          <span aria-hidden="true" style={{ marginRight: 4 }}>{card.arrow}</span><strong>Now:</strong> {card.now}
        </div>
        <div style={{ fontSize: '0.8rem', color: 'var(--text-dim)', marginTop: 4 }}><strong style={{ color: 'var(--text)' }}>How to read it:</strong> {card.how}</div>
      </div>
      <HistoryChart chartKey={card.id} points={card.points} averages={card.averages} frameId={frameId}
        zeroLine={!!card.zero_label} {...chartFormat(card)} />
      <div style={{ ...mono, display: 'flex', flexWrap: 'wrap', gap: '0.2rem 1rem', fontSize: '0.74rem' }}>
        {AVERAGE_LINES.filter(avg => card.averages?.[avg.years] != null).map(avg => (
          <span key={avg.years} style={{ color: avg.color }}>╌ {avg.label} <strong style={{ color: 'var(--text)' }}>{fmt(card.averages[avg.years], card.dec)}</strong></span>
        ))}
        {card.zero_label && <span style={{ color: '#ef5350' }}>┈ {card.zero_label}</span>}
      </div>
      {card.source && <div style={{ fontSize: '0.7rem', color: 'var(--text-faint)', marginTop: 4 }}>{card.source}</div>}
    </div>
  )
}

// Plain-language guide, shown in the section's fold-out and on the Help page.
export function RecessionSignalsExplainer() {
  const h = { color: 'var(--accent-2)', margin: '0.9rem 0 0.3rem', fontSize: '0.95rem' }
  const ul = { paddingLeft: '1.3rem', margin: '0.2rem 0 0.5rem' }
  return (
    <div style={{ lineHeight: 1.6 }}>
      <h4 style={h}>The two yield-curve charts</h4>
      <p style={{ margin: '0 0 0.4rem' }}>
        Each chart is one number over time: the 10-year Treasury yield <em>minus</em> a shorter yield (the 3-month bill on one,
        the 2-year note on the other), in percentage points. A reading of 0.47 means the 10-year pays 0.47 percentage points more
        per year than the shorter bond. Normally that gap is positive, because lenders want extra pay for tying money up longer.
        When it drops below 0 the curve is <strong>inverted</strong>: short-term money pays more than long-term, which usually
        means the bond market expects the Fed to cut rates because growth is slowing.
      </p>
      <ul style={ul}>
        <li><strong>10-yr minus 3-month (FRED T10Y3M, since 1982):</strong> the spread the New York Fed uses in its recession-probability model. The 3-month yield sits close to the Fed&apos;s current policy rate.</li>
        <li><strong>10-yr minus 2-yr (FRED T10Y2Y, since 1976):</strong> the spread most quoted in the news. The 2-year follows where markets expect the Fed to take rates over the next two years.</li>
      </ul>
      <h4 style={h}>The state badge</h4>
      <ul style={ul}>
        <li><strong style={{ color: TONE.red.color }}>Inverted</strong> - below 0 now; the badge says for how long. Every US recession since the late 1960s was preceded by one, usually by 6-18 months. There has been a false alarm or two, and the lead time varies a lot.</li>
        <li><strong style={{ color: TONE.amber.color }}>Un-inverted</strong> - back above 0 within the last 18 months after an inversion. Historically this is the window when recessions have tended to <em>start</em>: the curve usually steepens because the Fed begins cutting as the economy weakens. So turning positive again is not an all-clear.</li>
        <li><strong>Flat</strong> - 0 to 0.5 points with no recent inversion. No clear signal either way.</li>
        <li><strong style={{ color: TONE.green.color }}>Normal</strong> - above 0.5 points with no recent inversion. The usual, upward-sloping curve.</li>
      </ul>
      <h4 style={h}>Copper ÷ gold</h4>
      <p style={{ margin: '0 0 0.4rem' }}>
        The price of a pound of copper divided by the price of an ounce of gold, times 1,000 (so 1.356 means copper at $5.00/lb
        with gold near $3,690/oz). Copper is used in wiring, construction and factories, so it rises when the economy is busy;
        gold is where people hide when they are nervous. A falling ratio means markets lean toward slower growth; a rising one
        means they expect a stronger economy. It also tends to move with the 10-year yield, so it is a cross-check on the bond market.
        The badge compares today with the 10-year average: more than 15% below is <strong style={{ color: TONE.amber.color }}>well below average</strong>,
        more than 15% above <strong style={{ color: TONE.green.color }}>well above average</strong>, otherwise <strong>near average</strong>.
        History is the World Bank&apos;s monthly copper and gold prices since 1960; recent months and today come from COMEX futures.
      </p>
      <h4 style={h}>Reading the cards</h4>
      <ul style={ul}>
        <li><strong>vs 10y / 20y / 50y</strong> - today&apos;s reading minus its 10, 20 and 50-year average (&quot;—&quot; when the history is shorter than that).</li>
        <li><strong>The chart</strong> - monthly averages since the series began, with today&apos;s reading as the last dot. The dashed lines are the 10, 20 and 50-year averages; on the yield curves the red dotted line is 0, below which the curve is inverted. Use the time-frame buttons to zoom out or in; drag across a chart to zoom, double-click to reset.</li>
        <li><strong>The arrow</strong> before &quot;Now&quot; is the direction over the last 3 months (↗ up, ↘ down, → little change).</li>
      </ul>
      <p style={{ margin: '0 0 0.2rem', fontSize: '0.8rem', color: 'var(--text-dim)' }}>
        These are warning lights, not timers: none of them says when a recession starts or what stocks will do. Describes market conditions only - not advice.
      </p>
    </div>
  )
}

// Plain-language guide to the credit section, shown in its fold-out and on the Help page.
export function CreditStressExplainer() {
  const h = { color: 'var(--accent-2)', margin: '0.9rem 0 0.3rem', fontSize: '0.95rem' }
  const ul = { paddingLeft: '1.3rem', margin: '0.2rem 0 0.5rem' }
  return (
    <div style={{ lineHeight: 1.6 }}>
      <p style={{ margin: '0.4rem 0' }}>
        Lenders are usually the first to sense trouble. When they get nervous they demand more interest or stop lending, and
        companies that cannot borrow cut jobs and spending. Stock sell-offs while credit stays calm have usually been
        corrections; sell-offs where credit also cracks are the ones that turned into bear markets. So when stocks are falling,
        this is the section to watch.
      </p>
      <h4 style={h}>The three charts</h4>
      <ul style={ul}>
        <li><strong>High-yield bond spread</strong> (FRED BAMLH0A0HYM2) - the extra interest, in percentage points, that
          riskier (&quot;junk&quot;) companies pay over US Treasuries. Under 3.5 = lenders relaxed (very low can mean complacent),
          3.5-5 normal, 5+ stress, 7+ crisis. A widening spread is often an early warning for stocks. FRED publishes only
          about the last 3 years of this series, so there are no long-run averages.</li>
        <li><strong>St. Louis Fed Financial Stress Index</strong> (STLFSI4, weekly since 1993) - 18 market measures (rates,
          spreads, volatility) in one number. 0 = average stress; above 0.5 elevated, above 2 high (it spiked in 2008 and
          March 2020); below 0 calmer than usual.</li>
        <li><strong>Chicago Fed National Financial Conditions Index</strong> (NFCI, weekly since 1971) - 105 measures of
          risk, credit and leverage. Below 0 = credit easier to get than average (good for growth and stocks); 0 to 0.5
          slightly tighter than average; above 0.5 tight. A move up toward 0 means money is getting harder to borrow.</li>
      </ul>
      <h4 style={h}>Reading the cards</h4>
      <ul style={ul}>
        <li><strong>The badge</strong> names today&apos;s level using the bands above.</li>
        <li><strong>vs 10y / 20y / 50y</strong> - today&apos;s reading minus its 10, 20 and 50-year average (&quot;—&quot; when the history is shorter).</li>
        <li><strong>The chart</strong> - monthly averages with today&apos;s reading as the last dot, the dashed long-run averages and, on the two indexes, a red dotted line at 0 (average).</li>
        <li><strong>The arrow</strong> before &quot;Now&quot; is the direction over the last 3 months. A steady climb matters more than one reading.</li>
      </ul>
      <p style={{ margin: '0 0 0.2rem', fontSize: '0.8rem', color: 'var(--text-dim)' }}>
        Better: spreads narrowing back toward 3 and both indexes below 0. Worse: the junk spread above 5, or the stress indexes climbing above 0.
        Describes market conditions only - not advice.
      </p>
    </div>
  )
}

function LongViewSection({ pf, endpoint, title, subtitle, helpLabel, Explainer, loadingText, keyNote, singleCard = false }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const [frameId, setFrameId] = useState(MACRO_DEFAULT_TIME_FRAME)
  const [showHelp, setShowHelp] = useState(false)

  const load = useCallback((force = false) => {
    setLoading(true)
    setError(null)
    pf(`${endpoint}${force ? '?force=1' : ''}`)
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf, endpoint])

  useEffect(() => { load(false) }, [load])

  const cards = data?.cards || []
  return (
    <div className="card" style={{ padding: '0.8rem 1rem', marginBottom: '0.75rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <div style={label}>{title}</div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '0.7rem', color: 'var(--text-dim-2)' }}>
          {subtitle}
          <button className="btn btn-secondary" style={{ fontSize: '0.72rem', padding: '2px 10px' }} disabled={loading} onClick={() => load(true)}>
            {loading ? 'Loading...' : 'Refresh'}
          </button>
        </div>
      </div>
      <button onClick={() => setShowHelp(v => !v)} aria-expanded={showHelp}
        style={{ background: 'none', border: 'none', color: 'var(--accent)', cursor: 'pointer', padding: 0, fontSize: '0.8rem', margin: '6px 0 8px' }}>
        {showHelp ? '▾' : '▸'} {helpLabel}
      </button>
      {showHelp && (
        <div style={{ fontSize: '0.8rem', color: 'var(--text)', background: 'rgba(128,128,128,0.08)', border: '1px solid var(--grid-line)', borderRadius: 6, padding: '0.4rem 0.9rem 0.7rem', marginBottom: 10 }}>
          <Explainer />
          <p style={{ margin: '0.5rem 0 0', fontSize: '0.75rem', color: 'var(--text-dim)' }}>More in Help → Analysis → Macro Pulse.</p>
        </div>
      )}
      {error && <div style={{ color: 'var(--neg-2)', fontSize: '0.8rem', marginBottom: 6 }}>Could not load this section: {error}</div>}
      {(data?.errors || []).length > 0 && <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginBottom: 6 }}>{data.errors.join(' · ')}</div>}
      {data?.fred_key_required && <div style={{ color: 'var(--text-dim)', fontSize: '0.8rem', marginBottom: 6 }}>{keyNote}</div>}
      {!data && !error && (
        <div role="status" style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '1rem 0', color: 'var(--text-dim)', fontSize: '0.8rem' }}>
          <span className="spinner" aria-hidden="true" /> {loadingText}
        </div>
      )}
      {cards.length > 0 && (
        <>
          <TimeFrameBar frameId={frameId} onChange={setFrameId} />
          <div style={{ display: 'grid', gridTemplateColumns: singleCard ? 'minmax(380px, 760px)' : 'repeat(auto-fit, minmax(380px, 1fr))', gap: '0.9rem' }}>
            {cards.map(card => <SignalCard key={card.id} card={card} frameId={frameId} />)}
          </div>
        </>
      )}
    </div>
  )
}

export default function RecessionSignals({ pf }) {
  return (
    <LongViewSection pf={pf} endpoint="/api/macro/recession-signals" title="Recession signals - the long view"
      subtitle="yield curves since 1976/1982 · copper ÷ gold since 1960 · context, no vote"
      helpLabel="What these charts mean" Explainer={RecessionSignalsExplainer}
      loadingText="Loading the long histories (FRED and World Bank)..."
      keyNote="Add a FRED API key in Settings to see the two yield-curve charts." />
  )
}

export function CreditStress({ pf }) {
  return (
    <LongViewSection pf={pf} endpoint="/api/macro/credit-stress" title="Credit & financial stress"
      subtitle="is money easy or hard to borrow? · FRED · context, no vote"
      helpLabel="What these charts mean, and why credit matters when stocks fall" Explainer={CreditStressExplainer}
      loadingText="Loading the credit and stress histories from FRED..."
      keyNote="Add a FRED API key in Settings to see the credit and financial-stress charts." />
  )
}

// Plain-language guide to the small vs. large caps card, shown in its fold-out.
export function SmallVsLargeExplainer() {
  const ul = { paddingLeft: '1.3rem', margin: '0.2rem 0 0.5rem' }
  return (
    <div style={{ lineHeight: 1.6 }}>
      <p style={{ margin: '0.4rem 0' }}>
        The price of the Russell 2000 small-cap fund (IWM) divided by the S&amp;P 500 fund (SPY), at each month-end since IWM
        started in 2000, with today&apos;s close as the last point. The level itself means nothing; what matters is the direction
        and where it sits against its own history.
      </p>
      <ul style={ul}>
        <li><strong>Why it matters:</strong> small companies borrow more, at floating rates, and sell mostly at home, so they need
          easy credit and a growing US economy. When investors feel confident they buy them (ratio rising ↗); when they get
          cautious they hide in the largest, most profitable companies (ratio falling ↘).</li>
        <li><strong>Now line:</strong> how much small caps have beaten or trailed large caps over the last 6 months (the arrow shows
          the same 6-month direction), and how far the ratio is from its 10-year average.</li>
        <li><strong>Badge:</strong> more than 15% below the 10-year average is <em>well below average</em>, more than 15% above
          <em> well above average</em>, otherwise <em>near average</em>.</li>
        <li><strong>The 1-year gauge above</strong> compares the ratio with its 50-day average - the short-term turn. This card is the
          long view: small caps have lagged for much of the last decade, so a low reading can last for years.</li>
      </ul>
      <p style={{ margin: '0 0 0.2rem', fontSize: '0.8rem', color: 'var(--text-dim)' }}>
        Price ratio only (dividends left out). Describes market conditions only - not advice.
      </p>
    </div>
  )
}

export function SmallVsLarge({ pf }) {
  return (
    <LongViewSection pf={pf} endpoint="/api/macro/small-vs-large" title="Small caps vs. large caps - the long view"
      subtitle="IWM ÷ SPY month-end since 2000 · context, no vote" singleCard
      helpLabel="What this chart means" Explainer={SmallVsLargeExplainer}
      loadingText="Loading IWM and SPY history from Yahoo..." keyNote="" />
  )
}
