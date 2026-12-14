import React, { useState, useEffect, useCallback } from 'react'
import Plot from '../components/ThemedPlot'
import { NavLink } from 'react-router-dom'
import { useProfileFetch } from '../context/ProfileContext'
import NotFinancialAdviceNotice from '../components/NotFinancialAdviceNotice'
import './OptionsPositioningTab.css'

export function OptionsPositioningPage() {
  const pf = useProfileFetch()
  return <div className="page">
    <NavLink to="/">← Dashboard</NavLink>
    <h1>Options Positioning</h1>
    <NotFinancialAdviceNotice />
    <OptionsPositioningTab pf={pf} standalone />
  </div>
}

export default function OptionsPositioningTab({ pf, standalone = false }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const load = useCallback(async (force = false) => {
    setLoading(true)
    setError('')
    try {
      const res = await pf('/api/macro/positioning', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force }),
      })
      if (res.status === 404) throw new Error('Restart the backend to load the new options route.')
      const result = await res.json()
      if (!res.ok || result.error) throw new Error(result.error || 'Could not load options data.')
      setData(result)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [pf])
  useEffect(() => { load() }, [load])
  return <div className="positioning">
    <header>
      {standalone
        ? <NavLink to="/macro-dashboard?tab=positioning">Open in Macro Regime Dashboard</NavLink>
        : <strong>Options positioning</strong>}
      <NavLink to="/help?topic=options-positioning" style={{ marginLeft: 'auto' }}>Illustrated guide</NavLink>
      <button className="btn btn-secondary" disabled={loading} onClick={() => load(true)}>
        {loading ? 'Loading option chains…' : 'Refresh'}
      </button>
    </header>
    {error && <p role="alert">{error}</p>}
    {data && <Report data={data} />}
  </div>
}

const fmt = (x, n = 2) => x == null ? '—' : x.toFixed(n)
const signed = x => x == null ? '—' : (x > 0 ? '+' : '') + fmt(x)
const millions = x => fmt(x / 1e6, 1) + 'M'
const tone = x => x > 0 ? 'op-pos' : x < 0 ? 'op-neg' : ''
const names = { SPY: 'S&P 500', QQQ: 'Nasdaq 100', IWM: 'Russell 2000', DIA: 'Dow 30' }

function Wall({ wall }) {
  return <td>
    <strong>{fmt(wall.strike)}</strong> · {signed(wall.distance)}%
    <small>{wall.share}% share · Δ {signed(wall.change)}</small>
  </td>
}

function WallHelp({ market }) {
  const { symbol, spot, put, call } = market
  return <details className="op-wall-help">
    <summary>What do the put and call walls mean?</summary>
    <p><strong>{symbol} is at ${fmt(spot)}.</strong> Spot means the ETF price. Select a different ETF to update this example.</p>
    <p><strong>What is put gamma?</strong> Delta estimates how much a put’s price changes when the ETF rises $1. Gamma estimates how much that delta changes. For example, with a delta of −0.40 and gamma of 0.05, a $1 rise would move the put’s delta to about −0.35, all else equal.</p>
    <p>We multiply gamma by the number of open contracts at each strike and add up the sampled expirations. A higher share means more of that sensitivity is concentrated at one price.</p>
    <p><strong>Put wall · ${fmt(put.strike)}</strong> is ${fmt(spot - put.strike)} below spot. This strike accounts for {put.share}% of estimated put gamma below spot. Watch for a bounce or a move through potential support.</p>
    <p><strong>Call wall · ${fmt(call.strike)}</strong> is ${fmt(call.strike - spot)} above spot. This strike accounts for {call.share}% of estimated call gamma above spot. Watch for a stall or a move through potential resistance.</p>
    <p>The signed percentage is the distance from spot. <strong>Share</strong> measures concentration, not the chance of a bounce. <strong>Δ</strong> shows how many dollars the strike moved since the previous session. A dash means the comparison is unavailable.</p>
    <p>Today’s walls are always selected on either side of spot. Check <strong>Prior walls</strong> for breaks of yesterday’s levels. Either wall can fail, especially when hedging amplifies a move.</p>
    <NavLink to="/help?topic=options-positioning">See the illustrated guide</NavLink>
  </details>
}

function GammaChart({ market }) {
  if (!market.profile) return null
  const profile = market.profile
  const lines = [
    [market.put.strike, '#db8543'], [market.call.strike, '#469fd2'],
    [market.spot, '#939ba7'], [market.flip, '#a584d9'],
  ].filter(([x]) => x != null)
  return <section>
    <h3>{market.symbol} · Estimated gamma by strike</h3>
    <p>USD millions per 1% move • Dotted lines mark the walls, spot and estimated flip.</p>
    <Plot data={['put', 'call'].map((side, i) => ({
      type: 'bar', name: i ? 'Calls' : 'Puts', x: profile.map(b => b.strike),
      y: profile.map(b => (i ? 1 : -1) * b[side] / 1e6),
      marker: { color: i ? '#469fd2' : '#db8543' },
      hovertemplate: 'Strike %{x}<br>%{y:.2f}M<extra>%{fullData.name}</extra>',
    }))} layout={{
      height: 295, autosize: true, barmode: 'relative', hovermode: 'x unified',
      margin: { l: 52, r: 14, b: 36, t: 8 },
      legend: { orientation: 'h', y: -0.14 },
      xaxis: { range: [market.spot * .89, market.spot * 1.11], tickprefix: '$' },
      shapes: lines.map(([x, color]) => ({ type: 'line', x0: x, x1: x, yref: 'paper',
        y0: 0, y1: 1, line: { color, dash: 'dot', width: 1.5 } })),
    }} config={{ responsive: true, displaylogo: false }} useResizeHandler style={{ width: '100%' }} />
    <small>Expirations · {market.expiries.join('  /  ')}</small>
  </section>
}

const NEAR = 0.03
const money = x => '$' + x.toFixed(x % 1 ? 2 : 0)

function wallAction({ spot, put, call, gex, breach }) {
  const floor = put?.strike, ceiling = call?.strike
  const caution = gex < 0 ? 'dealer gamma negative: walls less reliable' : null
  if (breach === 'Above prior call') return { tone: 'broke', head: 'Broke above the prior ceiling',
    text: 'Price cleared yesterday’s call wall. Old resistance can turn into support; avoid selling calls into the breakout.', caution }
  if (breach === 'Below prior put') return { tone: 'broke', head: 'Broke below the prior floor',
    text: 'Price fell through yesterday’s put wall. Old support can turn into resistance; wait for a new floor before selling puts.', caution }
  if (floor == null || ceiling == null) return { tone: 'mid', head: 'Walls unavailable', text: '', caution }
  const toFloor = (spot - floor) / spot, toCeiling = (ceiling - spot) / spot
  const nearFloor = toFloor <= NEAR, nearCeiling = toCeiling <= NEAR
  if (nearFloor && (!nearCeiling || toFloor <= toCeiling)) return { tone: 'floor', head: 'Near the floor',
    text: `Sell puts ≤ ${money(floor)} (${fmt(100 * toFloor, 1)}% below), or add shares near it.`, caution }
  if (nearCeiling) return { tone: 'ceiling', head: 'Near the ceiling',
    text: `Sell calls ≥ ${money(ceiling)} (${fmt(100 * toCeiling, 1)}% above), or trim near it.`, caution }
  return { tone: 'mid', head: 'Between the walls',
    text: `No edge from the walls. Floor is ${fmt(100 * toFloor, 1)}% below and ceiling ${fmt(100 * toCeiling, 1)}% above.`, caution }
}

const compact = n => n >= 1e6 ? fmt(n / 1e6, 1) + 'M' : n >= 1e3 ? fmt(n / 1e3, 1) + 'k' : String(n)

// When half of a wall's weight has expired; counted from today so a saved report stays honest.
function wallLife(wall) {
  if (!wall?.good_through) return null
  const [y, m, d] = wall.good_through.split('-').map(Number)
  const end = new Date(y, m - 1, d), today = new Date()
  today.setHours(0, 0, 0, 0)
  return { left: Math.round((end - today) / 864e5), date: end.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) }
}
const lifeText = life => life.left <= 0 ? 'expires today' : `${life.left} day${life.left === 1 ? '' : 's'} · to ${life.date}`

const WALL_KINDS = {
  gamma: {
    title: 'Options walls: what to do',
    floor: 'put wall, the strike below price with the most put gamma (support)',
    ceiling: 'call wall, the strike above price with the most call gamma (resistance)',
  },
  oi: {
    title: 'Open-interest walls: what to do',
    floor: 'the strike below price with the most open put contracts (support)',
    ceiling: 'the strike above price with the most open call contracts (resistance)',
  },
}

function WallChart({ market, kind = 'gamma' }) {
  const { symbol, spot, gex } = market
  const walls = kind === 'oi' ? market.oi : market
  const copy = WALL_KINDS[kind]
  if (kind === 'oi' && !walls) return <section className="op-walls">
    <h3>{symbol} · {copy.title}</h3>
    <p>Open-interest walls appear after the backend restarts and the option chains reload.</p>
  </section>
  const { put, call, breach } = walls || {}
  if (put?.strike == null || call?.strike == null) return null
  const floor = put.strike, ceiling = call.strike
  const lo = Math.min(floor, spot), hi = Math.max(ceiling, spot)
  const pad = (hi - lo) * 0.06 || spot * 0.01
  const min = lo - pad, max = hi + pad
  const pos = x => Math.min(100, Math.max(0, 100 * (x - min) / (max - min)))
  const action = wallAction({ spot, put, call, gex, breach })
  const broke = action.tone === 'broke'
  const agree = kind === 'oi' && market.put?.strike === floor && market.call?.strike === ceiling ? 'Both walls match the gamma walls.'
    : kind === 'oi' && market.put?.strike === floor ? 'Floor matches the gamma floor.'
      : kind === 'oi' && market.call?.strike === ceiling ? 'Ceiling matches the gamma ceiling.' : null
  const floorLife = wallLife(put), ceilingLife = wallLife(call)
  const lives = [floorLife, ceilingLife].filter(Boolean)
  const soonest = lives.length ? lives.reduce((a, b) => (b.left < a.left ? b : a)) : null
  return <section className="op-walls">
    <div className="op-head">
      <h3>{symbol} · {copy.title}</h3>
      {soonest && <span className="op-wall-life" title="Half of the contracts behind the sooner-dated wall expire by this date. Walls are recalculated after each close.">
        Good for {soonest.left <= 0 ? 'today only' : `~${soonest.left} day${soonest.left === 1 ? '' : 's'}`} · through {soonest.date}
      </span>}
    </div>
    <p className="op-walls-legend">
      <span className="op-wl-floor">▮ floor</span> = {copy.floor} ·{' '}
      <span className="op-wl-ceiling">▮ ceiling</span> = {copy.ceiling} ·{' '}
      ● = price now (<span className="op-wl-broke">yellow</span> = broke through a prior wall) · shaded = within 3% of a wall
    </p>
    <div className="op-wall-row">
      <span className="op-wall-name">{names[symbol] || symbol}<small>{symbol}</small></span>
      <div className="op-wall-gauge">
        <div className="op-wall-track" role="img"
          aria-label={`${symbol} floor ${money(floor)}, now ${fmt(spot)}, ceiling ${money(ceiling)}`}>
          <i className="op-wall-zone floor" style={{ left: pos(floor) + '%', width: (pos(Math.min(floor * (1 + NEAR), ceiling)) - pos(floor)) + '%' }} />
          <i className="op-wall-zone ceiling" style={{ left: pos(Math.max(ceiling * (1 - NEAR), floor)) + '%', width: (pos(ceiling) - pos(Math.max(ceiling * (1 - NEAR), floor))) + '%' }} />
          <i className="op-wall-tick floor" style={{ left: pos(floor) + '%' }} />
          <i className="op-wall-tick ceiling" style={{ left: pos(ceiling) + '%' }} />
          <i className={'op-wall-dot' + (broke ? ' broke' : '')} style={{ left: pos(spot) + '%' }} />
        </div>
        <div className="op-wall-labels">
          <span className="op-wl-floor">floor {money(floor)}</span>
          <span>now {money(spot)}</span>
          <span className="op-wl-ceiling">ceiling {money(ceiling)}</span>
        </div>
        {lives.length > 0 && <div className="op-wall-labels op-wall-sub">
          <span>{floorLife ? 'good for ' + lifeText(floorLife) : ''}</span>
          <span>{ceilingLife ? 'good for ' + lifeText(ceilingLife) : ''}</span>
        </div>}
        {kind === 'oi' && <div className="op-wall-labels op-wall-sub">
          <span>{compact(put.contracts)} puts · {put.share}%</span>
          <span>{compact(call.contracts)} calls · {call.share}%</span>
        </div>}
      </div>
      <div className={'op-wall-action ' + action.tone}>
        <strong>{action.tone === 'ceiling' ? '←' : action.tone === 'broke' ? '!' : action.tone === 'mid' ? '↔' : '→'} {action.head}</strong>
        {action.caution && <span className="op-wall-caution"> ({action.caution})</span>}
        {action.text && <p>{action.text}</p>}
        {agree && <small>{agree}</small>}
      </div>
    </div>
    <small>“Good for” is the date by which half of the {kind === 'oi' ? 'open contracts' : 'gamma'} behind each wall expires; after that the wall is mostly gone. {kind === 'oi' ? 'Open interest counts every sampled expiration equally, so these walls usually last longer.' : 'Gamma is largest in the nearest expirations, so these walls are short-dated.'} Both are recalculated after each close.</small>
    {kind === 'oi' && <small>Contracts are summed over the same sampled expirations and ±20% strike range as the gamma walls. Share is that strike’s portion of open contracts on its side of price.</small>}
  </section>
}

const pct = (a, b) => b ? fmt(100 * a / b, 0) + '%' : '—'

function WallAccuracy({ rows }) {
  if (!rows?.length) return null
  const pick = (horizon, side, kind) => rows.find(r => r.horizon === horizon && r.side === side && r.kind === kind)
  const scored = Math.max(...rows.map(r => r.count))
  const cell = r => <>
    <td>{pct(r.held, r.count)}<small>{r.held} of {r.count}</small></td>
    <td>{pct(r.tested_held, r.tested)}<small>{r.tested_held} of {r.tested}</small></td>
    <td>{r.distance == null ? '—' : fmt(r.distance) + '%'}</td>
  </>
  const winner = (h, side) => {
    const g = pick(h, side, 'gamma'), o = pick(h, side, 'oi')
    if (!g?.tested || !o?.tested) return '—'
    const a = g.tested_held / g.tested, b = o.tested_held / o.tested
    return a === b ? 'Tie' : a > b ? 'Gamma' : 'Open interest'
  }
  return <section>
    <div className="op-head"><h3>Which walls hold better · gamma vs open interest</h3>
      <small>All four ETFs · {scored} wall readings scored</small></div>
    {!scored ? <p>Scoring starts once a recorded close has a later session to check against. The open-interest walls are saved with each close, so the first results appear after the next trading session closes.</p>
      : <div className="op-scroll"><table>
        <thead><tr>
          <th rowSpan={2}>Window</th><th rowSpan={2}>Wall</th>
          <th colSpan={3} style={{ textAlign: 'center' }}>Gamma wall</th>
          <th colSpan={3} style={{ textAlign: 'center' }}>Open-interest wall</th>
          <th rowSpan={2}>Same strike</th><th rowSpan={2}>Held better when tested</th>
        </tr><tr>
          <th>Held</th><th>Held when tested</th><th>Avg distance</th>
          <th>Held</th><th>Held when tested</th><th>Avg distance</th>
        </tr></thead>
        <tbody>{[1, 5].flatMap(h => ['floor', 'ceiling'].map(side => {
          const g = pick(h, side, 'gamma'), o = pick(h, side, 'oi')
          if (!g || !o) return null
          return <tr key={h + side}>
            <td>{h} session{h > 1 ? 's' : ''}</td><td>{side}</td>{cell(g)}{cell(o)}
            <td>{pct(g.same, g.count)}</td><td>{winner(h, side)}</td>
          </tr>
        }))}</tbody>
      </table></div>}
    <small>Held: no close beyond the wall during the window. Tested: the day’s low (floor) or high (ceiling) came within 0.5% of the wall. “Held when tested” is the fairer comparison, because a wall far from price holds just by being far away. Treat results under about 30 tested readings as noise.</small>
  </section>
}

function History({ market, history }) {
  const rows = history.map(r => ({ ...r, m: r.markets.find(m => m.symbol === market.symbol) })).filter(r => r.m)
  return <section>
    <h3>{market.symbol} · Previous closes</h3>
    {!rows.length ? <p>Wall changes appear after the first recorded close. Keep the app open at least 15 minutes after the US close to build history.</p>
      : <div className="op-scroll" style={{ maxHeight: 325 }}>
        <table><thead><tr><th>Session</th><th>Put</th><th>Spot</th><th>Call</th><th>Outlook</th></tr></thead>
          <tbody>{rows.map(({ session, bias, m }) => <tr key={session}>
            <td>{session}</td><td>{m.put.strike}</td><td>{fmt(m.spot)}</td><td>{m.call.strike}</td><td>{bias}</td>
          </tr>)}</tbody>
        </table>
      </div>}
  </section>
}

function Report({ data }) {
  const [selected, setSelected] = useState('SPY')
  const { markets, context: ctx, bias, votes, warnings, history } = data
  const market = markets.find(m => m.symbol === selected) || markets[0]
  const negatives = markets.filter(m => m.gex < 0).length
  const voteTone = bias === 'Bullish' ? 1 : bias === 'Bearish' ? -1 : 0
  return <>
    {data.stale && <p role="alert">Showing a saved snapshot. Current chains could not be loaded.</p>}
    {warnings.length > 0 && <p className="op-note">{warnings.join(' ')}</p>}
    <section>
      <div className="op-summary">
        <div>
          <span className="op-eyebrow">1–5 session outlook</span>
          <h3 className={'op-heading ' + tone(voteTone)}>{bias}</h3>
          <small>Experimental · {markets.length} of 4 ETFs</small>
          <small>Negative gamma in {negatives} of {markets.length}</small>
        </div>
        <div className="op-votes">
          {Object.entries(votes).map(([k, v]) => <div key={k}>
            <span>{k}</span><strong className={tone(v)}>{v > 0 ? '+1' : v}</strong>
          </div>)}
        </div>
      </div>
      <p>{[
        ctx.vix != null && 'VIX ' + fmt(ctx.vix) + ' (' + signed(ctx.vix_change) + ' over 5 sessions)',
        ctx.breadth != null && fmt(ctx.breadth, 1) + '% above 50-day average (' + ctx.breadth_date + ')',
        ctx.put_call != null && 'Cboe total put/call ' + fmt(ctx.put_call) + ' (' + ctx.put_call_date + ')',
        ctx.liquidity_state && 'Tether supply ' + ctx.liquidity_state + ' (' + ctx.liquidity_date + ')',
      ].filter(Boolean).join('  ·  ')}</p>
      {!('Wall movement' in votes) && <p className="op-note">No comparable prior walls yet. This outlook uses only the indicators shown above.</p>}
      <small>Session {data.session} · Retrieved {data.fetched} ET · {data.recorded ? 'Close recorded' : 'Preview only'} · Yahoo Finance</small>
    </section>
    <section>
      <div className="op-head"><h3>Market levels · USD</h3><small>Select an ETF for its chart and history.</small></div>
      <WallHelp market={market} />
      <div className="op-scroll">
        <table><thead><tr>
          <th>ETF</th><th>Spot / 5D</th><th>Put wall</th><th>Call wall</th><th>Net GEX</th>
          <th>Gamma flip</th><th>5-session range</th><th>Prior walls</th>
        </tr></thead><tbody>{markets.map(m => <tr key={m.symbol} className={market === m ? 'op-selected' : ''}>
          <td><button className="op-select" aria-pressed={market === m} onClick={() => setSelected(m.symbol)}>{m.symbol}</button><small>{names[m.symbol]}</small></td>
          <td>{fmt(m.spot)}<small className={tone(m.momentum)}>{signed(m.momentum)}%</small></td>
          <Wall wall={m.put} /><Wall wall={m.call} />
          <td>{millions(m.gex)}<small>{m.gex < 0 ? 'Amplifying' : m.gex > 0 ? 'Dampening' : 'Balanced'}</small></td>
          <td>{m.flip == null ? 'None ±10%' : fmt(m.flip)}</td>
          <td>{m.band ? m.band.map(x => fmt(x)).join(' – ') : '—'}</td>
          <td>{m.breach || '—'}</td>
        </tr>)}</tbody></table>
      </div>
      <small>Wall distances are measured from spot. Share measures concentration on that side. Δ is the strike change since the prior session.</small>
    </section>
    <div className="op-cols">
      <GammaChart market={market} />
      <History market={market} history={history} />
    </div>
    <WallChart market={market} />
    <WallChart market={market} kind="oi" />
    <WallAccuracy rows={data.wall_accuracy} />
    {!!data.accuracy.length && <section>
      <h3>SPY forecast accuracy</h3>
      {data.accuracy.map(s => <p key={s.horizon}><strong>{s.horizon} session{s.horizon > 1 ? 's' : ''} · </strong>
        {s.count ? s.hits + ' of ' + s.count + ' correct (' + fmt(100 * s.hits / s.count, 1) + '%) · Always bullish ' + fmt(100 * s.up / s.count, 1) + '%'
          : 'Waiting for a directional forecast and its subsequent close.'}</p>)}
      <small>Up to 252 recorded closes. Mixed calls and missing prices are excluded. Five-session windows overlap.</small>
    </section>}
    <details>
      <summary>How to read these estimates</summary>
      <p>The sample targets 7, 14 and 30 calendar days plus the next listed third Friday within 40 days. It uses regular contracts within 20% of spot with positive open interest and usable implied volatility. Expiration changes can move walls. Yahoo data may be delayed and open interest usually changes overnight.</p>
      <p>Walls mark the largest gamma concentration among puts below spot or calls above spot. A wall can break. Net gamma assumes positive calls and negative puts, a 100-share multiplier, 3.75% annual rate and zero dividends. Actual dealer positions are unknown. Negative gamma could amplify either direction. The flip is the closest modeled sign change within 10% of spot at fixed volatility.</p>
      <p>The five-session range uses near-money implied volatility from the expiration closest to a week, scaled by √(5/252). It is a volatility estimate, with no guarantee the price stays inside.</p>
      <p>Each displayed indicator contributes −1, 0 or +1. A net score of +2 or higher is bullish, −2 or lower bearish. At least three ETFs including SPY and two indicators are required. Trend, wall changes and breaks count the balance of rising versus falling readings. A falling VIX, more than half of S&amp;P members above their 50-day averages and expanding Tether supply each vote positive. Breadth and liquidity use available dashboard logs from this or the prior session. Put/call and gamma provide context only.</p>
      <p>The first eligible reading after the 15-minute closing buffer is saved while the app runs. Later refreshes can differ from that forecast. Missing days are left blank. This rule has no calibrated probability of success.</p>
    </details>
  </>
}
