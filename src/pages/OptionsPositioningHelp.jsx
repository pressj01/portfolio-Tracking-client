import { Link } from 'react-router-dom'

function Picture({ name, alt, children, ext = 'jpg' }) {
  const src = './help-screenshots/macro-dashboard/positioning-' + name + '.' + ext
  return <figure style={{ margin: '1rem 0 1.5rem' }}>
    <img src={src} alt={alt} style={{ display: 'block', maxWidth: '100%', height: 'auto', borderRadius: 8 }} />
    <figcaption style={{ marginTop: 6, color: 'var(--text-dim)', fontSize: '0.85rem' }}>{children}</figcaption>
  </figure>
}

export default function OptionsPositioningHelp() {
  return <div style={{ lineHeight: 1.65 }}>
    <h2>Options Positioning</h2>
    <p>Open <Link to="/options-positioning">Options Positioning</Link> with the <strong>Index Options Walls</strong> button beside Risk Consensus on the Dashboard, or choose <strong>Options → Options Positioning</strong>. Select an ETF to update the chart and the expandable explanation above the table.</p>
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
    <h3>3. Use the options walls charts</h3>
    <p>Below the gamma chart, two charts turn the walls into a simple picture for the selected ETF. Each shows a <strong style={{ color: '#5cb85c' }}>floor</strong>, a <strong style={{ color: '#e25c5c' }}>ceiling</strong> and a dot for the current price. The shaded bands mark prices within 3% of each wall.</p>
    <Picture name="walls" ext="png" alt="SPY options walls charts. Gamma walls: floor $695, price $697.43, ceiling $705, good for about 4 days. Open-interest walls: floor $650, ceiling $775, good for about 17 days.">
      December 14, 2026: the gamma walls sit tight around SPY at $695 and $705. The open-interest walls are much wider, at $650 and $775.
    </Picture>
    <ul>
      <li><strong>Options walls (gamma).</strong> The same put and call walls as the table: the strikes with the most estimated gamma below and above price. Gamma is largest near the price and in the nearest expirations, so these walls tend to sit close by and change quickly.</li>
      <li><strong>Open-interest walls.</strong> The strikes with the most open contracts: puts below price for the floor, calls above price for the ceiling. They use the same expirations and ±20% strike range as the gamma walls, but every contract counts the same. They are often further away. In the example, 148.7k puts sit at $650, 6.8% below SPY. The percentage beside the count is that strike’s share of all open contracts on its side of price.</li>
      <li><strong>What to do.</strong> When price is within 3% of the floor, the chart suggests selling puts at or below it, or adding shares near it. Near the ceiling it suggests selling calls at or above it, or trimming. Between the walls it says the walls give no edge. When net gamma is negative it warns that the walls are less reliable, because hedging can amplify moves through them.</li>
      <li><strong>Yellow dot.</strong> The price has moved through the previous session’s wall: above the prior ceiling or below the prior floor. Old resistance can turn into support, and the reverse.</li>
      <li><strong>Good for.</strong> Each wall is built from contracts across several expirations. “Good for” is the date by which half of a wall’s weight expires; after that the wall is mostly gone. The badge beside the title shows the sooner of the two walls. In the example the gamma walls last about 4 days, to the December 18 expiration, and the open-interest walls about 17 days, to December 31. Treat gamma walls as this week’s levels and open-interest walls as levels for the next few weeks.</li>
    </ul>
    <h4>Which walls hold better?</h4>
    <p>The <strong>Which walls hold better</strong> card scores both kinds of wall for all four ETFs, one and five trading sessions after each recorded close. <strong>Held</strong> means no close went beyond the wall. <strong>Held when tested</strong> counts only the times the day’s low (floor) or high (ceiling) came within 0.5% of the wall. That is the fairer comparison, because a wall far from price holds just by being far away. <strong>Avg distance</strong> shows how far each wall sat from price, and <strong>Same strike</strong> how often the two methods agreed. Results need about 30 tested readings before they mean much.</p>
    <h3>4. Check what moved the outlook</h3>
    <Picture name="outlook" alt="Experimental bearish outlook with four negative votes and a warning that prior walls are unavailable.">
      The first reading has no prior walls. Trend, breadth, liquidity and VIX account for all four negative votes here.
    </Picture>
    <p>Each available indicator votes +1, 0 or −1. A total of +2 or higher gives a bullish reading and −2 or lower gives a bearish reading. Other totals are mixed. The app requires SPY, at least two other ETFs and at least two indicators.</p>
    <p>Rising ETF prices, rising walls, breaks above prior calls, a falling VIX, broader participation and expanding Tether supply favor a positive reading. The opposite conditions favor a negative reading. Liquidity uses Tether supply as a proxy. Gamma and the Cboe put/call ratio are shown for context.</p>
    <h3>5. Check the dates and track results</h3>
    <p>Yahoo Finance provides prices and option chains. The sample targets 7, 14 and 30 calendar days to expiration and includes the next listed third Friday within 40 days. The chart lists the dates used. A change in expiration coverage can move a wall even if no new trades occurred. Refresh requests updated data, though open interest usually changes only overnight.</p>
    <p>Leave the app running after the US close. It checks about every ten minutes and saves the first eligible reading after a 15-minute buffer. Preview readings are excluded. Missed closes stay blank. The history table shows up to 20 earlier observations.</p>
    <p>The scorecard compares bullish and bearish calls with SPY’s closing price one and five trading sessions later. It also shows how often simply predicting a rise would have worked on the same dates. Mixed calls and missing outcomes are excluded. Five-session windows overlap, so a short winning streak can reflect one market move.</p>
    <Link to="/options-positioning">Return to Options Positioning →</Link>
  </div>
}
