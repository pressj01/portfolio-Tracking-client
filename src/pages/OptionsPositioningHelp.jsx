import { Link } from 'react-router-dom'

function Picture({ name, alt, children }) {
  const src = './help-screenshots/macro-dashboard/positioning-' + name + '.jpg'
  return <figure style={{ margin: '1rem 0 1.5rem' }}>
    <img src={src} alt={alt} style={{ display: 'block', maxWidth: '100%', height: 'auto', borderRadius: 8 }} />
    <figcaption style={{ marginTop: 6, color: 'var(--text-dim)', fontSize: '0.85rem' }}>{children}</figcaption>
  </figure>
}

export default function OptionsPositioningHelp() {
  return <div style={{ lineHeight: 1.65 }}>
    <h2>Options Positioning</h2>
    <p>Open <Link to="/options-positioning">Options Positioning</Link> beside Risk Consensus on the Dashboard, or choose <strong>Options → Options Positioning</strong>. Select an ETF to update the chart and the expandable explanation above the table.</p>
    <p>You can also find the same view under <Link to="/macro-dashboard?tab=positioning">Macro Regime Dashboard → Market internals</Link>. The pictures below use the December 11, 2026 session as a worked example. Prices and levels change over time.</p>
    <h3>1. Find the two walls</h3>
    <p>Start with <strong>spot</strong>, the ETF price. A <strong>strike</strong> is the price at which a put gives its owner the right to sell the ETF or a call gives its owner the right to buy it.</p>
    <h4>What is put gamma?</h4>
    <p><strong>Delta</strong> estimates how much a put’s price changes for a $1 rise in the ETF. A delta of −0.40 means the put would lose roughly 40 cents per share. <strong>Gamma</strong> estimates how much that delta changes. With gamma of 0.05, a $1 rise takes the delta from −0.40 to about −0.35, all else equal. The put is now less sensitive to another small price rise.</p>
    <p>Traders who hedge that sensitivity may adjust their positions as the ETF moves. To locate concentrations, the app multiplies each option’s gamma by its open contract count and combines the sampled expirations at each strike. Call gamma works the same way.</p>
    <Picture name="levels" alt="Market levels table with SPY selected at $705.29, a $700 put wall and a $730 call wall.">
      SPY is $5.29 above its put wall and $24.71 below its call wall. Select QQQ, IWM or DIA to compare another market.
    </Picture>
    <ul>
      <li><strong>Put wall.</strong> The largest concentration of put gamma below spot is at $700, a decline of 0.75% from spot. A rebound there would be consistent with support. A close below it would show that support failed.</li>
      <li><strong>Call wall.</strong> The largest concentration of call gamma above spot is at $730, up 3.50%. A rally could stall near this level or continue through it. Closeness alone gives no direction.</li>
      <li><strong>Share.</strong> Imagine dividing all the estimated put gamma below $705.29 into 100 equal parts. The $700 puts account for 16.2 parts and all other sampled strikes below spot account for 83.8. That is a measure of concentration, not a 16.2% chance of a bounce.</li>
      <li><strong>Δ and Prior walls.</strong> If the put wall rises from $695 to $700, Δ reads +5.00. A dash means the prior session is unavailable. Check Prior walls for a break because the app always picks fresh levels on either side of spot.</li>
    </ul>
    <h3>2. Read the bars and dotted lines</h3>
    <Picture name="gamma" alt="SPY gamma chart with orange put bars below zero and blue call bars above. Four vertical guides mark the walls, spot and gamma flip.">
      From left to right in this example, orange marks $700, gray marks $705.29, purple marks the $723.29 flip and blue marks $730.
    </Picture>
    <p>Hover over a bar to see the estimated dollar change in hedging exposure for a 1% ETF move, expressed in millions. Longer bars mean more sensitivity. The model assigns a positive sign to calls and a negative sign to puts. Open interest alone cannot reveal which side dealers hold.</p>
    <p><strong>Net GEX</strong> adds the signed estimates. Positive gamma can soften price swings. Negative gamma can amplify moves in either direction. The <strong>gamma flip</strong> is the nearest modeled sign change as spot varies with implied volatility held fixed. “None ±10%” means the model found no crossing in that window.</p>
    <p>The <strong>five-session range</strong> uses near-money implied volatility scaled to five trading days. In the example the range extends from $678.35 to $732.23, beyond both walls. Neither the walls nor the range guarantee where SPY will finish.</p>
    <h3>3. Check what moved the outlook</h3>
    <Picture name="outlook" alt="Experimental bearish outlook with four negative votes and a warning that prior walls are unavailable.">
      The first reading has no prior walls. Trend, breadth, liquidity and VIX account for all four negative votes here.
    </Picture>
    <p>Each available indicator votes +1, 0 or −1. A total of +2 or higher gives a bullish reading and −2 or lower gives a bearish reading. Other totals are mixed. The app requires SPY, at least two other ETFs and at least two indicators.</p>
    <p>Rising ETF prices, rising walls, breaks above prior calls, a falling VIX, broader participation and expanding Tether supply favor a positive reading. The opposite conditions favor a negative reading. Liquidity uses Tether supply as a proxy. Gamma and the Cboe put/call ratio are shown for context.</p>
    <h3>4. Check the dates and track results</h3>
    <p>Yahoo Finance provides prices and option chains. The sample targets 7, 14 and 30 calendar days to expiration and includes the next listed third Friday within 40 days. The chart lists the dates used. A change in expiration coverage can move a wall even if no new trades occurred. Refresh requests updated data, though open interest usually changes only overnight.</p>
    <p>Leave the app running after the US close. It checks about every ten minutes and saves the first eligible reading after a 15-minute buffer. Preview readings are excluded. Missed closes stay blank. The history table shows up to 20 earlier observations.</p>
    <p>The scorecard compares bullish and bearish calls with SPY’s closing price one and five trading sessions later. It also shows how often simply predicting a rise would have worked on the same dates. Mixed calls and missing outcomes are excluded. Five-session windows overlap, so a short winning streak can reflect one market move.</p>
    <Link to="/options-positioning">Return to Options Positioning →</Link>
  </div>
}
