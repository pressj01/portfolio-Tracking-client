import { HelpScreenshot } from './shared'

export function OptionsHelp() {
  const imageStyle = {
    maxWidth: '100%',
    height: 'auto',
    borderRadius: '4px',
    border: '1px solid var(--p-333)',
  }

  return (
    <div>
      <h2>Options Strategy Laboratory</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Options page is an educational modeling workspace for building simulated positions and studying how
        price, time, volatility, and strike selection affect an options strategy. It uses live or delayed market
        data for the underlying and available option chains, but it does not place or route orders.
      </p>
      <div className="alert alert-warning" style={{ marginBottom: '1.25rem' }}>
        <strong>Modeled results only:</strong> quotes can be delayed or incomplete, and theoretical values exclude
        some real-world effects such as commissions unless entered, early assignment behavior, taxes, and execution
        differences. Treat every result as an educational estimate rather than investment advice.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Simulated Trade</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Enter an underlying symbol and load its option chain. Expand an expiration, then click an ask to model a buy
        or a bid to model a sale. The column picker can show basic pricing, Greeks, liquidity, or all available
        columns. Each selection immediately appears in the Selected strikes box and in the position table below.
        With broker text entered, <strong>Build risk graph</strong> imports those lines; with selected chain legs and
        no broker text, <strong>Open risk graph</strong> uses the current position directly. You can also use quick
        learning templates, add stock coverage, edit quantities and strikes, and save a scenario for later analysis.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/options/options-simulated-trade.png" alt="Options Simulated Trade workspace with SPY quote, broker trade import, expiration browser, and option-chain controls" style={imageStyle} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Risk Profile</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Risk Profile combines every active stock, call, and put leg into one profit-and-loss graph. Move the analysis
        date forward, move the <strong>Vol surface</strong> bar, widen the displayed price range, and compare the
        open-position curve with expiration payoff. Summary cards show entry debit or credit, theoretical maximum profit and loss,
        breakevens, and portfolio Greeks. The analysis date, time slider, vol surface, price range and day-step lines sit
        inside the chart frame, so they stay next to the curves and move with the graph into the expanded view. The
        breakeven is a dotted line across the whole graph, which makes it easy to see whether a day-step line is in
        profit.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Price slices</strong> - three orange dashed lines, the middle one on the current price. Drag any line
          to read its price and the P/L of each day-step line at that price; the percentage gaps between the slices show
          across the top. <strong>Set slices</strong> picks the spacing (±5% to ±30%) and, chosen again, puts the lines
          back. The table under the graph lists the Greeks and P/L at each slice, with the current-price row
          highlighted.</li>
        <li><strong>Prob range</strong> - shades the range the underlying is expected to finish inside by expiration:
          1σ (68.27% of outcomes), 2σ (95.45%) or 3σ (99.73%), from at-the-money IV, or Off. The band narrows as the
          analysis date moves toward expiration.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Choose <strong>Add from option chain</strong> without leaving Risk Profile to build on a scanner trade or any
        simulated position. Every listed expiration is available with its DTE; select <strong>All strikes</strong> for
        far-out-of-the-money contracts. The Expiration / DTE selector includes every listed weekly, monthly, and LEAP;
        choose any one, then click an ask to add a bought leg or a bid to add a sold leg. You can open
        another expiration and keep adding legs, so the same graph can model calendars, diagonals, near-term trades
        with longer-dated protection, and other mixed-expiration positions. The scanner return controls stay visible
        while you edit the trade or replace a leg from its Chain button.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The volatility bar applies a proportional scenario to each leg&rsquo;s own modeled IV instead of forcing every
        strike to the same volatility. For example, a <strong>+10%</strong> surface move changes 20%, 25%, and 32% IV
        legs to 22%, 27.5%, and 35.2%. That preserves the position&rsquo;s current strike skew and expiration differences
        while every leg, Greek, probability, and pre-expiration P/L curve is repriced. It is a risk scenario, not a
        forecast of how the live volatility surface will move.
      </p>
      <p style={{ marginBottom: '0.5rem' }}>
        The <strong>Volatility scenario</strong> panel below the main controls extends that parallel move without
        changing any selected strike or quantity:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Downside skew change</strong> is entered in volatility points per 10% move below spot. A positive value steepens downside skew by adding more IV to lower strikes and less—or negative—IV to higher strikes. A negative value flattens or reverses that incremental skew.</li>
        <li><strong>Apply crash-vol spike</strong> combines a +50% parallel surface shock with a modest +2 volatility-point steepening per 10% lower strike. This makes the far-downside hedge puts respond more strongly than a parallel-only scenario while keeping both assumptions visible and editable.</li>
        <li><strong>Expiration-specific IV change</strong> adds or subtracts volatility points only from the named expiration after the parallel and skew changes. Mixed-expiration trades therefore can model a near-term event crush without forcing the back month to fall by the same amount.</li>
        <li><strong>Sticky strike</strong> keeps each contract&rsquo;s final modeled IV fixed as the risk chart sweeps underlying prices. This is the conservative, transparent default and matches the earlier risk-profile behavior.</li>
        <li><strong>Sticky delta</strong> moves the modeled surface with the underlying. A fixed strike samples a different point on the position&rsquo;s modeled skew as its moneyness changes. The slope is estimated separately from the modeled legs in each expiration; an expiration with fewer than two distinct strikes safely falls back to sticky strike.</li>
        <li><strong>Per-leg reconciliation</strong> shows market IV, the result after any manual leg adjustment, and the separate parallel, skew, and term contributions before the final modeled IV. The bubble cards repeat the active assumptions, and <strong>Reset to current surface</strong> clears every scenario change.</li>
      </ul>
      <div className="alert alert-info" style={{ marginBottom: '0.75rem' }}>
        The current chain supplies the ticker-specific starting surface. The scenario controls are explicit manual
        assumptions, not a calibration from historical option surfaces. Historical stock prices alone cannot
        reconstruct past implied-volatility skew or term structure.
      </div>
      <p style={{ marginBottom: '0.75rem' }}>
        Scanner handoffs prefer live two-sided quotes. When the data feed clears bid/ask outside market hours, every
        option scanner may keep the risk graph available from a recent traded price with a prominent estimate warning.
        Bid/ask-dependent values such as natural credit and slippage are then left blank, and multi-leg structures stay
        in the research/watchlist group rather than being labeled actionable. Always refresh and verify every live leg
        before placing an order.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        Dragging the graph pans it left or right through the prices; choose <strong>Zoom</strong> and drag over the graph
        to inspect a narrower price region. Zoom stops at 5% of the price, so the graph never shrinks to a sliver. The mouse wheel and the
        <strong> +</strong>/<strong>−</strong> buttons change only the price axis; the profit/loss height stays locked so
        the upper and lower curves remain visible. <strong>Fit</strong> or a double-click restores the full price range.
        <strong> Expand</strong> opens a larger
        window-level graph; choose <strong>Contract</strong> or press Escape to return it to the page. These view
        controls do not change the position or its calculations. Moving the analysis-date slider keeps the current
        graph visible while every leg is repriced, then updates the curves in place without blanking the chart. The
        full profit/loss range stays fixed while time moves so the plot does not jump vertically; <strong>Fit</strong>
        restores that complete fixed range after manual zooming or panning. Opening the expanded view also restores
        safe padding above the highest payoff and below the lowest loss so neither edge is clipped by an earlier zoom.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/options/options-risk-profile.png" alt="Options Risk Profile controls showing the analysis-date and proportional Vol surface bars, probability settings, and modeled scenario inputs" style={imageStyle} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Price &amp; Moneyness</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        This view places every active option strike over the underlying's recent price history. The cards identify
        each leg as in, at, or out of the money and show its distance from the current price. Switch between line
        and candlestick charts or change the lookback period to see how close the position has been to its strikes.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/options/options-price-moneyness-staggered.png" alt="SPY candlestick chart with staggered option strike labels, moneyness lines, and the simulated position table" style={imageStyle} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Greek Surfaces</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Greek Surfaces graphs a single contract or the signed exposure of an entire multi-leg position. Choose a
        first- or higher-order Greek, then compare its 2D price or time profile with the 3D price-and-time surface.
        The relationship view shows how second-order Greeks such as Gamma, Vanna, Charm, Vomma, Speed, Color, and
        Zomma change a linked first-order Greek. The linked risk graph uses the same traced price and elapsed-time
        scenario.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/options/options-greek-surfaces.png" alt="Options Greek Surfaces showing the signed Gamma profile, 3D price-and-time surface, and linked risk graph for an iron condor" style={imageStyle} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Backtest</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Backtest runs a modeled historical replay of continuously rolled same-expiration strategies. Choose a
        built-in or saved strategy, date range, capital allocation, target DTE, strike rules, pricing model,
        volatility index, commissions, and slippage. Results compare the strategy with dividend-reinvested buy and
        hold, provide lower- and higher-volatility sensitivity cases, and retain a cycle-level audit trail.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        Historical option quotes are not used. The model reconstructs contracts from underlying history,
        volatility assumptions, a listed-style strike grid, and the configured fills, so the comparison is useful
        for learning and sensitivity testing rather than proof of executable historical performance.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/options/options-backtest.png" alt="Options Backtest results comparing an SPY iron condor with buy and hold, including metrics, equity curve, sensitivity tabs, and cycle audit trail" style={imageStyle} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Reading the probability blocks</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A trade opened from a scanner carries two probability blocks. They answer different questions, and reading one
        as though it were the other is the most common way to misjudge the analysis.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Probability of success</strong> is the chance the complete position can be closed for more than $0 at one
        specific moment. The headline figure is expiration; each management checkpoint beneath it is the same calculation
        run at that earlier date.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Those checkpoints read lower than the expiration figure, and that is correct.</strong> Exiting early feels
        safer, so the numbers look backwards at first. Closing early means buying back time value you have not yet earned,
        so the price you need is closer to today's than the expiration breakeven is. A shorter horizon narrows the price
        distribution in your favour, but the target shrinks faster than the distribution tightens. Early exit lowers your
        risk; it does not raise your odds of being green at that moment.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Taking profit early</strong> prices the plan most short-premium trades are actually managed on: buying the
        position back for half or two-thirds of its maximum profit instead of holding to expiration. Each cell carries two
        readings. <em>Reached by then</em> is a path measure — the chance the target is available at least once on or before
        that date, which is what a resting good-till-cancelled closing order needs in order to fill. <em>Still there on the
        day</em> is a single-moment measure, and is always lower, because a target reached early can be handed back.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        A target that the structure cannot be worth by a checkpoint reads <strong>Out of reach</strong> rather than 0%.
        A long butterfly, for example, only approaches its maximum value near expiration, so half its maximum profit may
        be out of reach in the early weeks whatever the price does.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The Unbalanced Butterfly, Unbalanced Put Condor and Double-Hedge Put Butterfly also show a <strong>Holding it
        out</strong> table: what the trade is worth each month to expiration if the underlying sits at one of three
        prices on that date (today&apos;s, 5% toward the tent, and 5% away from it), with the odds of reaching each price.
        Each row highlights its own best month.
      </p>
      <div className="alert alert-info" style={{ marginBottom: '1.25rem' }}>
        <strong>Why &ldquo;by expiration&rdquo; can exceed the probability of success:</strong> a trade can show 88.3%
        probability of success at expiration while its 50%-of-maximum-profit target shows 93.9% by expiration. Success is
        measured only at expiration, so a path that reached the target in week two and then reversed into a loss counts
        against success yet still counts as reached. Compare like with like using <em>still there on the day</em> at
        expiration &mdash; 87.7% in that example, just below 88.3%, as it must be: finishing at the target is a subset of
        finishing profitable at all.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Suggested Workflow</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li>Load the underlying and build a simulated position from the chain, broker text, or a template.</li>
        <li>Confirm every leg's side, quantity, expiration, strike, entry price, IV, and active checkbox.</li>
        <li>Use Risk Profile to inspect payoff, breakevens, probabilities, and changes through time.</li>
        <li>Use Price &amp; Moneyness and Greek Surfaces to understand where the position is sensitive.</li>
        <li>Use Backtest for a modeled historical comparison, then review the assumptions and cycle audit trail.</li>
      </ol>
    </div>
  )
}

export function OptionDashboardHelp() {
  return (
    <div>
      <h2>Options Dashboard</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Options Dashboard answers the question that comes <em>before</em> picking a contract:
        given what SPY, QQQ, and IWM are doing and what the economy looks like right now, which
        scanner is worth opening first? It scores each of the three markets across three timeframes,
        scores the macro backdrop from market-based proxies, then ranks all twelve option strategies
        the app can scan for. It never selects a strike, an expiration, or a price &mdash; the linked
        scanner still does that.
      </p>

      <div className="alert alert-info" style={{ marginBottom: '1.25rem' }}>
        <strong>Ranks scanners, not trades.</strong> A high fit score means &ldquo;this structure suits
        the current regime,&rdquo; not &ldquo;there is a good trade available today.&rdquo; The scanner you open
        still has to find liquid contracts at acceptable prices, and it can legitimately return nothing.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Header and the four summary cards</h3>
      <HelpScreenshot
        src="./help-screenshots/option-dashboard/dashboard-overview.png"
        alt="Options Dashboard header with the live/cached badge, Refresh market data button, and the Weekly market posture, Economic prediction, Volatility regime, and Best scanner fit cards"
        caption="The top strip: data freshness on the right, then the four regime summaries."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Freshness badge</strong> &mdash; <em>live</em> means the numbers were just built from a fresh download, <em>cached</em> means a snapshot less than 15 minutes old is being reused, and <em>stale</em> means the refresh failed and the last good snapshot is shown along with the error. <strong>Refresh market data</strong> forces a new download and rebuild.</li>
        <li><strong>Market posture</strong> &mdash; the average technical score of the three markets for the selected timeframe, plus how many are bullish, how many are bearish, and an agreement percentage. High agreement with a strong score is a much cleaner signal than one market carrying the average.</li>
        <li><strong>Economic prediction</strong> &mdash; the outlook and recession-risk read from the Economic Nowcast section below.</li>
        <li><strong>Volatility regime</strong> &mdash; the average realized-volatility percentile of the three markets. Low percentiles favor buying premium; high percentiles favor selling it.</li>
        <li><strong>Best scanner fit</strong> &mdash; the top-ranked row of the Action Ranking table <em>as currently filtered</em>, so it changes when you click a market card or change the Fit filter.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Timeframe and the trend map</h3>
      <HelpScreenshot
        src="./help-screenshots/option-dashboard/timeframe-trend-map.png"
        alt="Daily, Weekly, and Monthly timeframe tabs above the SPY, QQQ, and IWM trend cards with technical score, price, trailing return, trend meter, and quick indicator values"
        caption="Every number on the page &mdash; scores, indicators, and the strategy ranking &mdash; follows the selected timeframe."
      />
      <p style={{ marginBottom: '0.75rem' }}>
        Daily bars are the raw session data, weekly bars are resampled to Friday closes, and monthly bars
        to month ends. The trailing-return rule changes with the timeframe as well: 20 days on daily,
        13 weeks on weekly, and 6 months on monthly. Use <strong>Monthly</strong> for the primary regime,
        <strong> Weekly</strong> for the trade thesis, and <strong>Daily</strong> for entry timing;
        agreement across all three is stronger evidence than any single tab.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        Each market card shows the technical score, the adjusted close, the trailing return, a
        &minus;100&hellip;+100 meter, and the four values that most often decide a trade: RSI 14, MACD
        histogram, ADX 14, and the realized-volatility percentile. <strong>Click a card</strong> to filter
        the Action Ranking to that market; click it again to go back to all three. Scores of +50 or
        better read as strong bullish, +20 to +50 bullish, &minus;20 to +20 neutral or mixed, and the
        mirror images on the downside.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Show score calculation</h3>
      <HelpScreenshot
        src="./help-screenshots/option-dashboard/score-calculation.png"
        alt="Expanded score calculation for SPY listing all eight technical rules with their +1, 0, or -1 contributions"
        caption="Every score is auditable: eight rules, each worth +1, 0, or &minus;1."
      />
      <p style={{ marginBottom: '0.5rem' }}>
        The score is simply the sum of the eight rules divided by eight and scaled to 100, so +62 means
        five net positive rules. The rules are:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Trend structure</strong> &mdash; price vs EMA 20, EMA 20 vs EMA 50, and EMA 50 vs EMA 200.</li>
        <li><strong>Momentum</strong> &mdash; MACD histogram above or below zero, RSI 14 (+1 at 55 or higher, &minus;1 at 45 or lower, otherwise 0), and the Awesome Oscillator.</li>
        <li><strong>Confirmation</strong> &mdash; the trailing return for the timeframe, and ADX direction, which only scores when ADX 14 is 20 or higher; below that the trend is treated as non-directional and contributes 0.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Indicator evidence</h3>
      <HelpScreenshot
        src="./help-screenshots/option-dashboard/indicator-evidence.png"
        alt="Indicator evidence table listing price, EMA 20/50/200, MACD, signal, histogram, RSI, Awesome Oscillator, ADX, +DI/-DI, ATR, realized volatility, and RV percentile for each market"
        caption="The raw values behind the scores, including ATR and realized volatility."
      />
      <p style={{ marginBottom: '0.75rem' }}>
        Nothing here is scored separately &mdash; this table exists so you can check a value yourself
        rather than take the score on faith. Two columns matter beyond the rules: <strong>ATR 14</strong>
        tells you how far the market typically travels in one bar, which is a sanity check on strike
        distance, and <strong>RV percentile</strong> compares current realized volatility with its own
        recent history, which is what drives the volatility part of every fit score.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Economic nowcast</h3>
      <HelpScreenshot
        src="./help-screenshots/option-dashboard/economic-nowcast.png"
        alt="Economic nowcast showing the macro score and the six evidence cards for yield curve, credit, discretionary vs staples, industrials, inflation proxy, and VIX"
        caption="Six market-implied proxies, each contributing a fixed number of macro points."
      />
      <p style={{ marginBottom: '0.5rem' }}>
        The macro score is the sum of six weighted signals, each of which can be positive, neutral (zero
        points), or negative:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>10Y &minus; 3M yield curve</strong> (25 pts) &mdash; positive above +0.25, warning below &minus;0.25.</li>
        <li><strong>High-yield / quality credit</strong>, HYG vs LQD (20 pts) &mdash; the 3-month change in risk appetite.</li>
        <li><strong>Discretionary / staples</strong>, XLY vs XLP (15 pts) &mdash; cyclical versus defensive consumer leadership.</li>
        <li><strong>Industrials trend</strong>, XLI versus its 200-day EMA (15 pts).</li>
        <li><strong>VIX stress gauge</strong> (15 pts) &mdash; supportive below 18, stressed above 25.</li>
        <li><strong>Inflation pressure proxy</strong>, TIP vs IEF (10 pts) &mdash; rising pressure counts against the score because it restricts policy.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Totals of +40 or better read as &ldquo;Expansion likely,&rdquo; +15 to +40 as a soft landing,
        &minus;15 to +15 as mixed or slowing, &minus;40 to &minus;15 as slowdown risk, and below
        &minus;40 as contraction risk. This is a market-implied proxy model, not an official GDP forecast.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Action ranking</h3>
      <HelpScreenshot
        src="./help-screenshots/option-dashboard/action-ranking.png"
        alt="Action ranking table with rank, market, trade to research, fit badge and score, technical, economy, and volatility components, the reasoning column, and Open scanner buttons"
        caption="Twelve strategies scored against every market, filtered by the Market and Fit dropdowns."
      />
      <p style={{ marginBottom: '0.75rem' }}>
        Each strategy carries its own preferred trend window, macro window, and volatility preference
        (high for premium selling, low for debit structures, medium for the balanced flies). The fit
        score is <strong>55% technical + 25% economic + 20% volatility</strong>, and the badge follows
        from it: <strong>Ideal</strong> at 78 and above, <strong>Favorable</strong> at 65,
        <strong> Selective</strong> at 50, and <strong>Low fit</strong> below that. Iron condors and iron
        butterflies additionally lose points when ADX 14 reaches 25, because a strong directional trend
        is the main way a neutral trade fails.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Why it ranks here</strong> column shows the strategy&rsquo;s thesis, the three facts
        that produced the score, and any cautions in amber &mdash; for example premium being too cheap
        for a short-volatility structure, or macro risk arguing for a defined-risk alternative to an
        undefined-risk trade. <strong>Open scanner</strong> jumps to that scanner. Use the
        <strong> Market</strong> dropdown (or a click on a trend card) and the <strong>Fit</strong>
        dropdown to narrow the list; choose <strong>All fits</strong> if you want to see what the model
        currently rates as poor.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How to use the page</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li>Start on <strong>Monthly</strong> to establish the regime, then switch to <strong>Weekly</strong> for the trade thesis. If the two disagree, prefer smaller size or defined risk.</li>
        <li>Read the posture and agreement card. Three markets agreeing is a much better backdrop than one strong index pulling the average.</li>
        <li>Check the volatility regime. It decides whether you should be selling premium or buying it, regardless of direction.</li>
        <li>Click the market you actually trade to filter the ranking, then read the reasoning and cautions on the top two or three rows rather than only the score.</li>
        <li>Press <strong>Open scanner</strong> and let the scanner validate liquidity, expiration, strikes, and price. If it finds nothing acceptable, that is a valid answer &mdash; a good regime is not a trade.</li>
      </ol>

      <div className="alert alert-warning" style={{ marginTop: '0.75rem' }}>
        <strong>Educational analysis only.</strong> Market data can be delayed or incomplete, and a
        technical score plus an economic nowcast are decision aids, not guarantees or personalized
        investment advice.
      </div>
    </div>
  )
}

export function OptionTradesHelp() {
  return (
    <div>
      <h2>Option Trades</h2>
      <p style={{ marginBottom: '1rem' }}>
        Option Trades is the ledger for positions you actually opened, as opposed to the modeling done
        on the Options page. It stores each leg and each broker execution, works out realized P/L,
        maximum risk, win rate, and profit factor, and lets you decide which trades count as income.
        It is a <strong>separate ledger from your holdings</strong> &mdash; adding, closing, or deleting
        an option trade never changes share counts, cost basis, or dividends.
      </p>

      <HelpScreenshot
        src="./help-screenshots/option-trades/trades-overview.png"
        alt="Option Trades header with Import option transactions and Add trade buttons, the Owner scope notice, and the six summary cards"
        caption="The header, the account-scope notice, and the six summary cards."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Which account you are looking at</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li>The eyebrow above the title names the selected portfolio, and every number on the page follows the portfolio selector.</li>
        <li>An <strong>owner rollup</strong> shows trades from its member accounts as well. Those rows are read-only here &mdash; the Actions column says <em>Manage in &lt;account&gt;</em>. Select the source account to close, classify, or delete them.</li>
        <li>An <strong>aggregate</strong> view is fully read-only: adding, importing, closing, and deleting are disabled until you select a single portfolio.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>The six summary cards</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        These always cover every trade in the selected account, not just the rows left after the table
        filters. Each card has a <strong>?</strong> tooltip with the same definition.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Open trades</strong> &mdash; count of trades still open, and how many of those have a known maximum risk.</li>
        <li><strong>Known open risk</strong> &mdash; the sum of maximum risk across open trades where risk is known. Trades with undefined risk are left out, so this is not your total account risk.</li>
        <li><strong>Realized MTD / YTD</strong> &mdash; net realized option P/L for the current month and calendar year, across every purpose.</li>
        <li><strong>Win rate</strong> &mdash; winning trades divided by fully closed trades. Open trades are excluded and breakeven trades stay in the denominator.</li>
        <li><strong>Profit factor</strong> &mdash; gross wins divided by gross losses on fully closed trades. A dash means there are no closed losses yet.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Income view</h3>
      <HelpScreenshot
        src="./help-screenshots/option-trades/income-view.png"
        alt="Income view panel with the Include realized options toggle and the Fund YTD, Income options YTD, and Selected YTD total values"
        caption="Option premium only joins your income total when the trade is classified as Income and the P/L is realized."
      />
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Include realized options</strong> adds <em>Income options YTD</em> to <em>Fund YTD</em>
        to produce the selected total. Two rules keep this honest: only trades whose purpose is
        <strong> Income</strong> qualify (Directional, Hedge, Adjustment, and Other never count), and only
        <strong> realized</strong> P/L counts &mdash; premium collected on a position that is still open is
        not income yet. The toggle is remembered between sessions and changes nothing in the ledger itself.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How these numbers are calculated</h3>
      <HelpScreenshot
        src="./help-screenshots/option-trades/calculation-audit.png"
        alt="Expanded How these numbers are calculated panel showing when P/L becomes realized, the month-to-date audit table, and the scope and income rules"
        caption="Expand this panel to see every realization event that produced the current MTD figure."
      />
      <p style={{ marginBottom: '0.75rem' }}>
        A leg becomes realized once <em>all</em> of its contracts are closed, expired, assigned, or
        exercised; its realized amount is the opening cash flow plus the closing cash flow, less fees.
        A finished leg counts even if the rest of the trade is still open, which is why MTD can move on a
        trade whose status is still Open. The date of the final closing execution decides the month and
        year. The middle column lists every event behind the current MTD total, so a surprising figure
        can be traced to a specific fill.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>The execution ledger</h3>
      <HelpScreenshot
        src="./help-screenshots/option-trades/execution-ledger.png"
        alt="Trades table with ticker, status, and purpose filters and columns for underlying, strategy, opened, expiration and DTE, entry, max risk, realized P/L, return on risk, status, and actions"
        caption="Filter by ticker, status, and purpose; each row is one trade, however many legs it has."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Underlying</strong> &mdash; ticker, leg count, and (in rollups) the account that owns the trade.</li>
        <li><strong>Strategy / purpose</strong> &mdash; the structure plus the income classification. A <em>Needs classification</em> flag appears when the strategy is still &ldquo;Custom&rdquo; or the purpose is still &ldquo;Other,&rdquo; which is common right after an import.</li>
        <li><strong>Expiration / DTE</strong> &mdash; the nearest expiration with open contracts and days to it; closed trades show the close date instead. A negative DTE means the trade holds legs that already expired and still need to be recorded.</li>
        <li><strong>Entry</strong> &mdash; the net opening cash: green <strong>CREDIT</strong> for premium received, red <strong>DEBIT</strong> for premium paid.</li>
        <li><strong>Max risk</strong> &mdash; what you entered, or a derived value with its method shown underneath: <em>net debit</em> for all-long positions, <em>derived spread width</em> for a two-leg vertical, and <em>derived condor width</em> for a four-leg condor (the wider wing minus the credit). Undefined-risk trades such as a naked short put show a dash.</li>
        <li><strong>Realized P/L</strong> &mdash; realized cash with a WIN, LOSS, or BREAKEVEN tag once the trade is closed.</li>
        <li><strong>Return on risk</strong> &mdash; realized P/L divided by maximum risk, only for closed trades that have a risk figure.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Row actions: <strong>Risk graph</strong> stages the trade on the Options page and draws its payoff
        with live chain data; <strong>Classify</strong> / <strong>Edit class</strong> sets strategy, purpose,
        max risk, and notes; <strong>Mark expired</strong> appears once open legs are past expiration and
        records a zero-value expiration in one click; <strong>Close</strong> opens the execution form; and
        <strong> Delete</strong> asks for a second click to confirm.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Expanding a trade</h3>
      <HelpScreenshot
        src="./help-screenshots/option-trades/trade-detail-expanded.png"
        alt="Expanded TSLA bull put spread showing source, total fees, net cash flow, risk method, notes, and a per-leg table with every execution"
        caption="The + button opens a full audit: per-leg contracts, net cash, and every recorded fill."
      />
      <p style={{ marginBottom: '0.75rem' }}>
        The summary line shows where the trade came from (manual entry or a broker format), total fees,
        net cash flow so far, and how maximum risk was determined. The table below lists each leg with its
        original and still-open contract counts, its net cash, and each execution with action, price, date,
        and cash effect. Stock-backed trades such as covered calls also show a <strong>LONG STOCK</strong>
        row that reads share coverage from the account&rsquo;s holdings &mdash; a read-only link that flags a
        shortfall without altering the holding.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Adding a trade by hand</h3>
      <HelpScreenshot
        src="./help-screenshots/option-trades/add-trade-form.png"
        alt="Add option trade form with underlying, strategy, purpose, open date, maximum risk, notes, and one leg row"
        caption="One row per contract leg; use + Add leg for spreads, condors, and butterflies."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li>Premiums are entered <strong>per share</strong> &mdash; the 100&times; multiplier is applied for you, so a $2.99 credit on one contract becomes $299.</li>
        <li>Side and type describe the leg (SHORT PUT, LONG CALL, and so on); the strategy dropdown only labels the trade, and <strong>Custom name&hellip;</strong> is there for structures not in the list.</li>
        <li><strong>Maximum risk</strong> can be left blank for defined-risk verticals and condors, which are derived. Enter it manually when you want to record the cash actually set aside &mdash; for example the full assignment cost of a cash-secured put.</li>
        <li><strong>Purpose</strong> is the field that decides whether this trade can ever reach your income total, so set it deliberately.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Closing works the same way in reverse: press <strong>Close</strong>, set the date, and give each
        open leg an action &mdash; buy/sell to close with a price, or <strong>Expired</strong>,
        <strong> Assigned</strong>, or <strong>Exercised</strong>, which are priced at zero automatically.
        You can close part of a position by lowering the contract count, and fees can be entered per leg.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Importing broker executions</h3>
      <HelpScreenshot
        src="./help-screenshots/option-trades/import-transactions.png"
        alt="Import Option Transactions page with the file-format selector, drop zone, generic template download, and the rules explaining how rows are handled"
        caption="Import option transactions accepts Schwab, E*TRADE, Fidelity, Robinhood, Shear Group, Interactive Brokers, and a generic CSV/XLSX template."
      />
      <p style={{ marginBottom: '0.75rem' }}>
        Pick the format, choose the file, and use <strong>Preview executions</strong> before importing;
        the preview reports how many rows were recognized, how many are duplicates of executions already
        stored, and how many closing rows could not be matched to an open contract. Legs are grouped into
        one trade by broker trade ID first and order ID second, so multi-leg orders arrive intact.
        Transaction history &mdash; not a positions export &mdash; is what produces accurate premium,
        fees, and realized P/L; if your history starts after a position was opened, add the missing
        opening executions with the generic template first. Imported trades usually arrive needing
        classification, so set strategy and purpose afterwards.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Suggested workflow</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li>Select the individual account that actually holds the trades before adding or importing.</li>
        <li>Import broker activity where you can, and add anything the broker export missed by hand.</li>
        <li>Clear every <em>Needs classification</em> flag &mdash; the income total and the Income options figure depend on it.</li>
        <li>Record closes, expirations, and assignments as they happen so MTD, win rate, and profit factor stay honest.</li>
        <li>Use <strong>Risk graph</strong> on open positions to check where a live trade stands, and the expanded row to reconcile fees and fills against the broker statement.</li>
      </ol>
    </div>
  )
}

export function GeneralOptionScannerHelpEntry() {
  return (
    <div>
      <h2>Option Scanner Help</h2>
      <p style={{ marginBottom: '1rem' }}>
        Every supported option strategy now uses the General Option Scanner. Choose a strategy, select the stock or ETF
        universe, apply a starting preset, and edit the green values to control that strategy&apos;s construction and filters.
        Open Filters is a wide discovery scan. Risk Averse and Moderate add earnings, size, liquidity, and IV Rank gates.
        Setup buttons such as My holdings, Pullback uptrend, High IV, Weeklies, and Core indexes appear only when they fit the selected strategy.
      </p>
      <div className="alert alert-info" style={{ marginBottom: '1.25rem' }}>
        <strong>One scanner, strategy-specific rules:</strong> changing the strategy loads its own trade construction,
        probability, payoff, and risk controls. The shared fields filter the market before a live option chain is priced.
      </div>
      <p style={{ marginBottom: '0.75rem' }}>
        Hover a white section heading or its <strong>?</strong> marker for a concise explanation. Each field also has a
        matching marker, and its editor includes a longer <strong>What does this mean?</strong> explanation.
      </p>
      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
        <a className="btn btn-sm btn-primary" href="#/general-option-scanner/help">Open the complete Option Scanner guide</a>
        <a className="btn btn-sm btn-outline" href="#/general-option-scanner/strategies">Every strategy&apos;s inputs, explained</a>
      </div>
    </div>
  )
}

export function OptionProbabilityCalculatorHelp() {
  const heading = { color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }
  const list = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }
  return (
    <div>
      <h2>Option Probability Calculator</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Probability Calculator estimates where a stock or fund could be trading on a future date, and the chance it
        finishes below, between, or above two prices you choose. Use it to judge strikes before building a trade: for
        example, how likely a price is to stay above a put you might sell. It works from a volatility you type in, or
        from the implied volatility of a real contract.
      </p>
      <HelpScreenshot
        src="./help-screenshots/options/probability-calculator.png"
        alt="Option Probability Calculator with an SPY call contract applied, targets 5% either side of the price, the standard-deviation prices and the three probability zones"
        caption="An SPY contract applied, with the targets set 5% below and above the price: the expected move, the price at each standard deviation, and the chance of finishing in each zone."
      />

      <h3 style={heading}>Optional: use a contract&apos;s implied volatility</h3>
      <ol style={list}>
        <li>Enter the <strong>Underlying</strong> and select <strong>Find contracts</strong>. The expiration nearest your
          future date is picked, and the current price shows at the top.</li>
        <li>Choose the <strong>Expiration</strong>, <strong>Option type</strong> (call or put) and <strong>Strike</strong>.
          Implied volatility belongs to one exact contract, so pick the one you are studying.</li>
        <li>Review the contract strip: implied volatility, bid and ask, mid and last price, volume and open interest. The
          premium cards show roughly what one contract brings in if sold at the mid price, or costs if bought (mid × 100
          shares), before commissions and slippage.</li>
        <li>Select <strong>Apply to calculator</strong> to copy the current price, the strike (as both targets), the
          expiration and the implied volatility into the inputs below. If the data feed has no implied volatility for that
          contract, enter one yourself.</li>
      </ol>

      <h3 style={heading}>Scenario inputs</h3>
      <ul style={list}>
        <li><strong>Current underlying price</strong> - today&apos;s price.</li>
        <li><strong>Future date</strong> and <strong>Days ahead</strong> - the horizon in calendar days. Changing one
          updates the other.</li>
        <li><strong>Future volatility</strong> - annualized volatility in percent: a contract&apos;s implied volatility or
          your own estimate. It stays editable after a lookup.</li>
        <li><strong>First</strong> and <strong>Second target price</strong> - the two prices that split the outcomes into
          three zones. They are sorted automatically, so the order you type them in does not matter.</li>
      </ul>

      <h3 style={heading}>Reading the results</h3>
      <ul style={list}>
        <li><strong>Expected move (1σ)</strong> - price × volatility × √(days ÷ 365.25): the size of a typical move over
          the horizon, in dollars and as a percentage of the price.</li>
        <li><strong>One-standard-deviation range</strong> - today&apos;s price minus and plus that move.</li>
        <li><strong>Price at each standard deviation</strong> - the price at −3σ to +3σ, never below $0.</li>
        <li><strong>Probability of finishing in each zone</strong> - below the lower target, between the two, and above the
          upper target on the future date, shown as cards and as one bar that adds up to 100%.</li>
        <li><strong>Annualized return at each target</strong> - the stock&apos;s simple return if it ends at each target,
          over the horizon and annualized (return × 365.25 ÷ days). It ignores option premium and leverage.</li>
      </ul>

      <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
        <strong>How it is calculated, and what it leaves out:</strong> the probabilities come from a zero-drift lognormal
        model, with volatility scaled by the square root of calendar time; the standard-deviation prices use a straight
        price × move. They describe where the price ends up on that date only, not whether it touches a level along the way,
        and they leave out drift, dividends, changes in skew, sudden jumps, early exercise and fees. A contract&apos;s
        implied volatility is the market&apos;s current pricing for that one option, not a forecast. Market data may be
        delayed.
      </div>
    </div>
  )
}


const H3 = { color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }
const LIST = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }

export function OptionAssignmentCalendarHelp() {
  return (
    <div>
      <h2>Options Assignment Calendar</h2>
      <p style={{ marginBottom: '1rem' }}>
        <strong>What would change if my open options were assigned?</strong> The calendar reads the open trades
        in <strong>Option Trades</strong>, groups them by account and expiration, and shows the cash short puts
        could take, the shares short calls pledge, ex-dividend dates that can bring an early assignment, and the
        account after the assignments you assume. It is a what-if: changing a price or ticking a box never
        changes your recorded trades, holdings or cash.
      </p>

      <HelpScreenshot
        src="./help-screenshots/assignment-calendar/assignment-calendar.png"
        alt="Options Assignment Calendar for one account: summary cards, assumed prices, the warnings, shares pledged to calls, the January and February expirations with each leg's moneyness and ex-dividend date, the account after the assumed assignments, and two expired legs"
        caption="Sample positions: a covered call and two cash-secured puts, plus an expired put spread still open in the ledger. Amounts, strikes and contract counts are hidden with Privacy Mode."
      />

      <p style={{ marginBottom: '0.5rem' }}>
        The same warnings appear in the <strong>Action Center</strong> as Options items, so you see them without
        opening the calendar.
      </p>

      <h3 style={H3}>The summary cards</h3>
      <ul style={LIST}>
        <li><strong>Open option legs</strong> &mdash; legs with contracts still open that have not expired.</li>
        <li><strong>Short put commitments</strong> &mdash; the cash every short put could take if assigned: strike &times; 100 &times; contracts. A long put below a short put in the same account and expiration (a put spread) offsets it, so a spread counts only its width.</li>
        <li><strong>Accounts short of cash</strong> &mdash; accounts whose short put commitments are larger than their cash plus money-market funds.</li>
        <li><strong>Accounts with uncovered calls</strong> &mdash; accounts whose short calls pledge more shares than they hold.</li>
      </ul>

      <h3 style={H3}>Assumed prices</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Each underlying starts at the price saved with the holding, or the latest quote when you do not hold it.
        Type another price to see which options would be in the money and what assignment would do.
        <strong> Reset prices</strong> goes back to the market.
      </p>

      <h3 style={H3}>Reading an account</h3>
      <ul style={LIST}>
        <li><strong>Available cash</strong> is the cash recorded for the account plus its money-market funds.</li>
        <li><strong>Shares pledged to calls</strong> compares the shares each stock&apos;s short calls must deliver with the shares held. A long call above a short call (a call spread) covers it, so it pledges no shares.</li>
        <li><strong>By expiration</strong> lists each date with its legs. The bar adds up every short put through that date, because a put assigned earlier has already used its cash when the next one comes due, and compares the total with the account&apos;s cash.</li>
        <li><strong>In / at / out of the money</strong> is judged at the assumed price; hover for how far the price is from the strike.</li>
        <li><strong>Ex-div</strong> marks an ex-dividend date before the option expires. On an in-the-money short call it is shown in red: such calls are often assigned the trading day before the ex-date, so the buyer collects the dividend. Dates marked <em>est.</em> are projected from the last ex-date and the payment frequency.</li>
        <li>Several separate positions with short options expiring on one date are flagged, because they settle together. The legs of one spread or condor count as one position.</li>
      </ul>

      <h3 style={H3}>The what-if and the account afterwards</h3>
      <ul style={LIST}>
        <li>At expiration an option in the money settles: a short option is assigned and a long one is exercised. The <strong>Assigned</strong> / <strong>Exercised</strong> boxes start that way at the assumed price; tick or untick one to test an early assignment or a leg you expect to close first.</li>
        <li><strong>After the assumed assignments</strong> shows the account&apos;s cash, value and estimated yearly income, and each holding whose share count changes, with its share of the account before and after. Values use the assumed prices.</li>
        <li>Income uses each holding&apos;s current yearly income per share. A stock you would receive but no account holds has no rate, so it is listed as not counted.</li>
        <li>Cash below zero or calls that would leave you short stock are called out.</li>
      </ul>

      <h3 style={H3}>Index options</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        SPX, SPXW, XSP, NDX, RUT, VIX and the other index options settle in cash for their value in the money
        instead of delivering shares. Their commitment is the spread&apos;s width, or the strike for an uncovered put,
        and the what-if moves cash only.
      </p>

      <h3 style={H3}>Past expiration</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        A leg that has expired but has no expiration, assignment or exercise recorded stays open in the ledger.
        The calendar lists those apart and leaves them out of every total. Settle them on Option Trades, or import
        the broker&apos;s assignment records.
      </p>
    </div>
  )
}
