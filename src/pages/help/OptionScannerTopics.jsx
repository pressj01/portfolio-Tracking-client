import { HelpScreenshot } from './shared'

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

export function PutSellingScannerHelp() {
  const screenshotStyle = {
    maxWidth: '100%',
    height: 'auto',
    borderRadius: '4px',
    border: '1px solid var(--p-333)',
  }

  const captionStyle = {
    margin: '0.45rem 0 0',
    color: 'var(--text-muted)',
    fontSize: '0.82rem',
  }

  const figureStyle = {
    background: 'var(--surface-sunken)',
    border: '1px solid var(--border)',
    borderRadius: '6px',
    padding: '0.75rem',
    marginBottom: '1.5rem',
  }

  return (
    <div>
      <h2>Put Selling Scanner</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Put Selling Scanner looks for large and mid-cap stocks that have sold off further than their own
        volatility justifies, then rates each one as a candidate for selling cash-secured puts. It suggests a
        specific strike and expiration for every candidate and shows what you would actually be paid.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 1: the only screen where losing is the plan
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A real scanned result on a true scale: Corning at $138.25, sell the $120 put 34 days out for a $5.57 credit.
        The shape is simple, and the number that matters is not the credit.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 300" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Cash-secured put payoff showing a 557 dollar credit kept above the 120 strike, a breakeven at 114.43 which is also the assignment basis, and a loss that continues all the way down">
          <line x1="50" y1="120" x2="700" y2="120" stroke="var(--border)" strokeWidth="1" />
          <text x="700" y="292" textAnchor="end" fill="var(--text-dim)" fontSize="11">GLW price at expiration →</text>

          <line x1="326" y1="55" x2="326" y2="262" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
          <text x="326" y="274" textAnchor="middle" fill="var(--text-dim)" fontSize="10">$120 strike</text>
          <line x1="487" y1="70" x2="487" y2="262" stroke="var(--accent)" strokeDasharray="2 4" strokeWidth="1" />
          <text x="487" y="64" textAnchor="middle" fill="var(--accent)" fontSize="10.5">today $138.25</text>

          <polyline points="60,230 276,120 326,95 680,95"
            fill="none" stroke="var(--accent-bright)" strokeWidth="2.5" strokeLinejoin="round" />
          <path d="M60 230 L 40 240" stroke="var(--neg)" strokeWidth="2.5" strokeDasharray="4 3" />
          <text x="62" y="256" fill="var(--neg)" fontSize="10">…continues to −$11,443 at zero</text>

          <circle cx="276" cy="120" r="4.5" fill="var(--amber)" />

          <text x="510" y="86" textAnchor="middle" fill="var(--pos)" fontSize="11.5" fontWeight="700">Max profit +$557 — the credit</text>
          <text x="510" y="112" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">50% annualized if it just stays up</text>

          <rect x="120" y="140" width="300" height="62" rx="4" fill="var(--surface-inset)" stroke="var(--amber)" strokeWidth="1.5" />
          <text x="270" y="159" textAnchor="middle" fill="var(--amber)" fontSize="11.5" fontWeight="700">Breakeven $114.43 = your basis</text>
          <text x="270" y="176" textAnchor="middle" fill="var(--text-muted)" fontSize="10.5">below here you own 100 shares</text>
          <text x="270" y="192" textAnchor="middle" fill="var(--text-muted)" fontSize="10.5">at $114.42 — 17% under today</text>
        </svg>
        <p style={captionStyle}>
          Every other screen in this family treats a breach as failure. Here the amber line is the
          <strong> outcome you agreed to</strong>: assignment at an effective $114.42, a 17% discount to today&rsquo;s
          price. That is why this screen carries a Quality axis that the Covered Call Scanner does not &mdash; you are
          not renting the shares out, you are agreeing to buy the business. If you would not want it at $114.42, the
          50% annualized return is irrelevant.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 2: why the biggest drop is not the biggest dislocation
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Two rows from the same scan. Ranked on the raw decline they are not close; ranked on
        <strong> Stretch</strong> the order reverses. This is the single measurement the whole screen is built on.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 260" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Comparison of XSD down 25 percent at 1.6 sigma against LIN down 12.5 percent at 2.1 sigma, showing that the smaller percentage decline is the larger dislocation once normalized by each name's own volatility">
          <text x="60" y="30" fill="var(--text-dim)" fontSize="11.5" fontWeight="700">Ranked on % off the high</text>
          <text x="410" y="30" fill="var(--accent-bright)" fontSize="11.5" fontWeight="700">Ranked on Stretch (σ)</text>

          <rect x="60" y="48" width="222" height="34" rx="3" fill="var(--neg)" opacity="0.30" stroke="var(--neg)" strokeWidth="1" />
          <text x="72" y="70" fill="var(--text-strong)" fontSize="12" fontWeight="700">XSD −25.0%</text>
          <rect x="60" y="98" width="111" height="34" rx="3" fill="var(--neg)" opacity="0.30" stroke="var(--neg)" strokeWidth="1" />
          <text x="72" y="120" fill="var(--text-strong)" fontSize="12" fontWeight="700">LIN −12.5%</text>
          <text x="60" y="154" fill="var(--text-dim)" fontSize="10.5">&ldquo;XSD fell twice as far&rdquo;</text>

          <line x1="330" y1="45" x2="330" y2="165" stroke="var(--border)" strokeWidth="1" />

          <rect x="410" y="48" width="230" height="34" rx="3" fill="var(--accent-bright)" opacity="0.30" stroke="var(--accent-bright)" strokeWidth="1" />
          <text x="422" y="70" fill="var(--text-strong)" fontSize="12" fontWeight="700">LIN 2.1σ</text>
          <rect x="410" y="98" width="175" height="34" rx="3" fill="var(--accent-bright)" opacity="0.30" stroke="var(--accent-bright)" strokeWidth="1" />
          <text x="422" y="120" fill="var(--text-strong)" fontSize="12" fontWeight="700">XSD 1.6σ</text>
          <text x="410" y="154" fill="var(--accent-bright)" fontSize="10.5">&ldquo;LIN moved further than it ever does&rdquo;</text>

          <rect x="60" y="180" width="600" height="62" rx="5" fill="var(--surface-inset)" stroke="var(--border)" strokeWidth="1" />
          <text x="360" y="202" textAnchor="middle" fill="var(--text-muted)" fontSize="11.5">
            A 12.5% fall in an industrial-gas company is a bigger event than a 25% fall in a semiconductor ETF,
          </text>
          <text x="360" y="220" textAnchor="middle" fill="var(--text-muted)" fontSize="11.5">
            because one of them does that all the time and the other does not.
          </text>
          <text x="360" y="236" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">
            Stretch divides the actual move by how far that name would ordinarily travel over the window.
          </text>
        </svg>
        <p style={captionStyle}>
          The same σ measure is shared with the Covered Call, Bull Put, and Bear Put screens, so the four cannot drift
          apart in how they judge &ldquo;that has moved a lot.&rdquo; <strong>vs Market</strong> then strips out the
          part of the move that was simply beta times the index &mdash; on the pictured Corning row, −45.9% off the
          high was still −37.8% after that subtraction, so the dislocation was genuinely company-specific.
        </p>
      </div>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/put-selling-scanner/01-scanner-overview.png"
          alt="Put Selling Scanner showing the ETF and stock include controls, presets, scan filters, and ranked put candidates"
          style={screenshotStyle}
        />
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          The scanner keeps the universe, risk filters, suggested contract, return, assignment basis, and warnings
          together so a high premium is never read without its tradeoffs.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        What &ldquo;fallen more than reasonable&rdquo; means here
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A 20% drop means very different things for a utility and a semiconductor stock, so the scanner does not rank
        on the raw decline. For each stock it measures the daily volatility of the period <em>before</em> the selloff,
        works out how far that stock would ordinarily travel over the lookback window, and expresses the actual drop
        as a multiple of that figure. This is the <strong>Sigma Stretch</strong> column, calculated as
        <strong> recent log-return decline &divide; (prior daily volatility &times; &radic;Lookback)</strong>. A positive
        result means the price fell; 2.5&sigma; is a decline equal to two and a half of its own normal lookback moves.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        Example: if daily volatility is 1% and Lookback is 21 trading days, one normal move is approximately
        1% &times; &radic;21 = 4.6%. A roughly 6.9% decline is therefore about 1.5&sigma;. Increasing
        <strong> Lookback</strong> changes both the historical return being measured and the square-root scaling.
        Increasing <strong>Target DTE</strong> does not change Stretch; it only changes the option expiration the
        scanner seeks. This is also different from <strong>% Off High</strong>, which is simply the distance from the
        52-week high and is not volatility-adjusted.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The scanner also subtracts the market&rsquo;s move times the stock&rsquo;s beta, reported as
        <strong> vs Market</strong>. A stock that merely fell along with everything else is not dislocated; this column
        isolates the part of the decline that is specific to the company.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How candidates are scored</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Each name receives a 0&ndash;100 composite and a letter grade built from four independent axes. Inputs between
        the thresholds below earn points on a straight-line ramp; values beyond them receive the minimum or maximum
        for that item.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Dislocation (30 points)</strong> — stretch from 1&sigma; to 3&sigma; earns 0&ndash;15 points; a 10&ndash;35% drawdown earns 0&ndash;8; and a 3&ndash;20% beta-unexplained decline earns 0&ndash;7.</li>
        <li><strong>Premium (25 points)</strong> — IV/RV from 1.0 to 1.6 earns 0&ndash;14 points; the IV-rank proxy from 30 to 80 earns 0&ndash;6; and an 8&ndash;30% annualized return earns 0&ndash;5. Earnings before expiry subtract 6 premium points.</li>
        <li><strong>Quality (25 points)</strong> — stocks use size (7), profitability (7), balance sheet (6), and share liquidity (5). Funds use AUM (8), diversification (9), and liquidity (8).</li>
        <li><strong>Stabilization (20 points)</strong> — not making a fresh 52-week low earns 7 points; a 0&ndash;6% bounce earns 0&ndash;5; 0&ndash;8 percentage points of deceleration earns 0&ndash;4; and sitting 2&ndash;15% above the 52-week low earns 0&ndash;4.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Grades are <strong>A &ge; 80, B &ge; 70, C &ge; 60, D &ge; 50</strong>, otherwise F. If no option chain is
        available, the other three axes are rescaled from 75 points to 100 and the grade gets an asterisk. That
        provisional score always sorts below fully priced candidates because the premium edge is still unknown.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/put-selling-scanner/03-score-derived.png"
          alt="Put Selling Scanner hidden help with the complete score derivation expanded"
          style={screenshotStyle}
        />
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          Select <strong>How this works</strong>, then expand <strong>How the score is built</strong> to see the same
          weights and thresholds without leaving the scan.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>The suggested put</h3>
      <p style={{ marginBottom: '1rem' }}>
        For the highest-rated candidates the scanner pulls the live option chain, picks the expiration closest to your
        target days-to-expiration, and selects the put nearest your target delta. It then reports the bid/ask, the
        premium per contract, the cash required to secure it, the return on that cash in both raw and annualized terms,
        the probability of expiring out of the money, and the <strong>basis if assigned</strong> — the strike minus the
        premium, which is your effective cost per share if the stock is put to you.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Stocks and ETFs together</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Include</strong> checkboxes at the top choose what gets scanned: <strong>Stocks</strong> (using the
        stock universe dropdown), <strong>Index ETFs</strong> (SPY, QQQ, IWM, DIA, style and rates funds), and
        <strong> Sector &amp; commodity ETFs</strong> (XLK, XLE, GLD, SLV, SMH, GDX and the rest). The groups are
        independent, so unchecking Stocks genuinely skips the stock universe rather than filtering it out afterwards —
        an ETF-only scan finishes in a few seconds. Everything selected is scored on the same scale and ranked in one
        table, with a <strong>Type</strong> badge marking each row as Stock, Index, or Sector.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Funds are judged differently where it matters. They report <strong>assets under management</strong> rather than
        a market cap, and they have no earnings, margins, or balance sheet — so the profitability and earnings filters
        never apply to them, and the Quality axis substitutes <strong>breadth of holdings</strong> for profitability: a
        broad index scores highest because no single company can sink it, a sector or commodity fund a little lower,
        and a leveraged or inverse fund scores zero there (those are excluded by default). Funds also get their own
        drop and stretch floors, because SPY almost never falls 12% from its high and would otherwise never appear.
        The stretch measure still does the real work &mdash; a 6% decline in a low-volatility index can be just as many
        standard deviations as a 25% decline in a semiconductor name.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Staying clear of earnings</h3>
      <p style={{ marginBottom: '1rem' }}>
        A single earnings report can gap a stock straight through your strike, so the scanner treats it as an event to
        avoid rather than merely warn about. With <strong>Skip earnings inside trade</strong> on, a stock is removed
        when its next report falls within Target DTE plus the safety buffer. The scanner will not replace the requested
        trade with a near-expiration contract just to get out before the announcement. The
        <strong> Earnings</strong> column shows the next known report for candidates that remain.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Price chart popup</h3>
      <p style={{ marginBottom: '1rem' }}>
        Click any ticker (or the <strong>Price chart</strong> button in the expanded row) to open the Stock and ETF
        Analysis price chart for that name without leaving the scanner. It shows candles or a line with the
        <strong> 50 and 200-day moving averages</strong>, volume, <strong>MACD</strong>, and <strong>RSI</strong>, and
        the period can be switched from 3 months to 5 years. The indicator math is shared with the Analysis screen, so
        both places show the same values for a given ticker.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Choose what to scan with the independent <strong>Stocks</strong>, <strong>Index ETFs</strong>, and <strong>Sector &amp; commodity ETFs</strong> checkboxes.</li>
        <li>Pick a <strong>preset</strong> (Conservative, Balanced, Aggressive) or set the filters yourself.</li>
        <li>Choose a <strong>universe</strong>: the built-in large-cap or mid-cap lists, your own holdings, your watchlist, or a custom ticker list.</li>
        <li>Click <strong>Run Scan</strong>. The first run pulls a year of history for the whole universe and takes roughly 20&ndash;40 seconds; re-running with different filters is much faster while that price data stays cached.</li>
        <li>Click any row to expand the score breakdown, the full trade detail, the dislocation metrics, and the underlying business fundamentals.</li>
        <li>Click the ticker to pull up its price chart with moving averages, MACD, and RSI.</li>
      </ol>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/put-selling-scanner/02-how-to-use.png"
          alt="Put Selling Scanner hidden help with the quick-start workflow expanded"
          style={screenshotStyle}
        />
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          The hidden quick-start guide stays on the scanner, above the filters, and can be closed as soon as the
          workflow is familiar.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Warnings</h3>
      <p style={{ marginBottom: '1rem' }}>
        The Warnings column flags conditions worth checking before writing a contract: earnings landing inside the
        trade, wide bid/ask spreads, thin open interest, heavy debt, unprofitable companies, fresh 52-week lows, and
        prices far below the 200-day average.
      </p>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1rem' }}>
        <strong>No trades execute here.</strong> The scanner rates setups from public market data. Scores are not
        advice, and assignment risk is real — a cash-secured put obliges you to buy 100 shares per contract at the
        strike no matter how far the stock has fallen.
      </div>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        If a scan returns nothing, that is usually correct rather than broken. In a market near its highs very few
        quality names are meaningfully dislocated. Lower the minimum drop or stretch, or widen the universe.
      </div>
    </div>
  )
}

export function CoveredCallScannerHelp() {
  const captionStyle = {
    margin: '0.45rem 0 0',
    color: 'var(--text-muted)',
    fontSize: '0.82rem',
  }

  const figureStyle = {
    background: 'var(--surface-sunken)',
    border: '1px solid var(--border)',
    borderRadius: '6px',
    padding: '0.75rem',
    marginBottom: '1.5rem',
  }

  return (
    <div>
      <h2>Covered Call Scanner</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Covered Call Scanner is the mirror of the Put Selling Scanner, but the trade is not symmetric, so the entry
        test is not simply the same screen flipped over. It looks for stocks and ETFs that have already made their move
        <em> and are starting to stall</em>, then rates each one as a candidate for selling a covered call, suggests a
        specific strike and expiration, and shows both what you are paid and what you give up.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 1: what you keep and what you sell
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A real scanned result, drawn to a true scale. You own Travelers at $374.36 and sell the $390 call 48 days out
        for a $6.35 credit. The dashed line is the shares on their own; the solid line is the shares plus the written
        call.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 300" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Covered call payoff showing profit capped at the 390 strike, a breakeven at 368.01, unprotected downside below it, and the forgone upside above the strike compared with holding the shares alone">
          <line x1="50" y1="170" x2="700" y2="170" stroke="var(--border)" strokeWidth="1" />
          <text x="700" y="292" textAnchor="end" fill="var(--text-dim)" fontSize="11">Stock price at expiration →</text>

          <line x1="503" y1="60" x2="503" y2="265" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
          <line x1="364" y1="120" x2="364" y2="265" stroke="var(--accent)" strokeDasharray="2 4" strokeWidth="1" />

          <path d="M503 90 L 680 90 L 680 40 Z" fill="var(--neg)" opacity="0.15" />
          <text x="612" y="80" textAnchor="middle" fill="var(--neg)" fontSize="10.5">upside you sold</text>

          <polyline points="364,170 680,40" fill="none" stroke="var(--text-dim)"
            strokeWidth="1.5" strokeDasharray="5 4" />
          <polyline points="60,272 308,170 503,90 680,90"
            fill="none" stroke="var(--accent-bright)" strokeWidth="2.5" strokeLinejoin="round" />

          <circle cx="308" cy="170" r="4" fill="var(--amber)" />
          <circle cx="503" cy="90" r="4" fill="var(--pos)" />

          <text x="150" y="255" textAnchor="middle" fill="var(--neg)" fontSize="11.5" fontWeight="700">Every dollar of the decline</text>
          <text x="150" y="270" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">the credit is the only cushion</text>

          <text x="308" y="188" textAnchor="middle" fill="var(--amber)" fontSize="10.5">breakeven $368.01</text>
          <text x="364" y="114" textAnchor="middle" fill="var(--accent)" fontSize="10.5">today $374.36</text>
          <text x="503" y="53" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">$390 strike</text>

          <text x="590" y="110" textAnchor="middle" fill="var(--pos)" fontSize="11.5" fontWeight="700">Capped at +$2,199</text>
          <text x="590" y="124" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">5.9% if called · 45% ann.</text>
        </svg>
        <p style={captionStyle}>
          The two things this picture is for. <strong>Left:</strong> the solid line falls with the shares almost all the
          way down &mdash; the $6.35 credit moves breakeven from $374.36 to $368.01 and that is the entire protection.
          <strong> Right:</strong> above $390 the line goes flat while the dashed shares keep climbing, and the shaded
          wedge is the move you sold. A covered call is an income trade, not a hedge.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Why &ldquo;overbought&rdquo; on its own is the wrong screen
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Selling a covered call trades the upside above the strike for a premium collected today. It wins when the
        underlying goes sideways or drifts down, and it loses its whole point when the underlying keeps running: the
        shares are called away and you watch the rest of the move without owning it.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        That is why screening purely for overbought names backfires. The strongest momentum names carry the fattest
        premium <em>because</em> they keep going up. This scanner therefore requires three conditions at once &mdash; the
        move has already happened, the options are genuinely overpriced rather than merely expensive-looking, and the
        advance is cooling rather than accelerating. A name printing fresh 52-week highs scores zero on the Stall axis
        and is excluded by default, exactly as a name printing fresh lows is excluded from the put screen.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        What &ldquo;already made its move&rdquo; means here
      </h3>
      <p style={{ marginBottom: '1rem' }}>
        A 15% rally means very different things for a utility and a semiconductor stock, so nothing is ranked on the raw
        advance. For each name the scanner measures the daily volatility of the period <em>before</em> the run, works out
        how far that name would ordinarily travel over the lookback window, and expresses the actual advance as a
        multiple of it. That is the <strong>Stretch</strong> column, in standard deviations (&sigma;). The measure is
        shared with the Put Selling Scanner so the two screens cannot drift apart. <strong>vs Market</strong> subtracts
        the market&rsquo;s move times beta, and <strong>% of Range</strong> shows where the price sits between its
        52-week low and high.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How candidates are scored</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Overextension (30 points)</strong> — stretch from 1&sigma; to 3&sigma; earns 0&ndash;12 points; sitting 60&ndash;100% of the way up the 52-week range earns 0&ndash;6; standing 0.5&ndash;3.0 ATRs above the 50-day average earns 0&ndash;6; and a 2&ndash;15% beta-unexplained advance earns 0&ndash;6.</li>
        <li><strong>Premium (25 points)</strong> — IV/RV from 1.0 to 1.6 earns 0&ndash;14 points; the IV-rank proxy from 30 to 80 earns 0&ndash;6; and an 8&ndash;30% annualized static return earns 0&ndash;5. Earnings before expiry subtract 6 premium points.</li>
        <li><strong>Stall (20 points)</strong> — not making a fresh 52-week high earns 7 points; a 0&ndash;4% pullback off the 10-day high earns 0&ndash;5; 0&ndash;8 percentage points of deceleration earns 0&ndash;4; and sitting 1&ndash;10% below the 52-week high earns 0&ndash;4.</li>
        <li><strong>Trade terms (25 points)</strong> — underlying size (4) and share liquidity (4) need no option chain. The rest does: a 10&ndash;40% annualized if-called return earns 0&ndash;6, 2&ndash;12% of upside room earns 0&ndash;5, the chain&rsquo;s spread and open interest earn 0&ndash;4, and freedom from dividend-driven early assignment earns 0&ndash;2.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Grades are <strong>A &ge; 80, B &ge; 70, C &ge; 60, D &ge; 50</strong>, otherwise F, and the bands are calibrated
        against the Put Selling Scanner so a C means the same thing on both screens. There is no Quality axis here: a
        covered call is written on shares you already hold, so the question is whether the option market is real rather
        than whether the business is one to be assigned into. If no option chain is available, the 58 points that did
        not need one are rescaled and the grade gets an asterisk; those provisional scores always sort below fully
        priced candidates.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 2: where the 100 points live
      </h3>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 190" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Bar showing the covered call score split into Overextension 30 points, Premium 25 points, Stall 20 points, and Trade terms 25 points, with grade thresholds at 50 60 70 and 80">
          {[
            ['Overextension', '30', 60, 180, 'var(--accent-bright)'],
            ['Premium', '25', 240, 150, 'var(--pos)'],
            ['Stall', '20', 390, 120, 'var(--amber)'],
            ['Trade terms', '25', 510, 150, 'var(--teal)'],
          ].map(([label, points, x, width, color]) => (
            <g key={label}>
              <rect x={x} y="45" width={width} height="46" fill={color} opacity="0.22" stroke={color} strokeWidth="1.5" />
              <text x={Number(x) + Number(width) / 2} y="68" textAnchor="middle" fill={color} fontSize="12.5" fontWeight="700">{label}</text>
              <text x={Number(x) + Number(width) / 2} y="84" textAnchor="middle" fill="var(--text-muted)" fontSize="11">{points} pts</text>
            </g>
          ))}
          <text x="60" y="35" fill="var(--text-dim)" fontSize="11">0</text>
          <text x="660" y="35" textAnchor="end" fill="var(--text-dim)" fontSize="11">100</text>

          {[['D', 50], ['C', 60], ['B', 70], ['A', 80]].map(([grade, value]) => (
            <g key={grade}>
              <line x1={60 + Number(value) * 6} y1="91" x2={60 + Number(value) * 6} y2="112" stroke="var(--text-dim)" strokeWidth="1" />
              <text x={60 + Number(value) * 6} y="126" textAnchor="middle" fill="var(--text-muted)" fontSize="11.5" fontWeight="700">{grade}</text>
              <text x={60 + Number(value) * 6} y="140" textAnchor="middle" fill="var(--text-dim)" fontSize="10">{value}</text>
            </g>
          ))}

          <rect x="60" y="155" width="348" height="26" rx="4" fill="var(--surface-inset)" stroke="var(--border)" strokeWidth="1" />
          <text x="234" y="172" textAnchor="middle" fill="var(--text-muted)" fontSize="11.5">
            58 pts need no option chain
          </text>
          <rect x="418" y="155" width="242" height="26" rx="4" fill="var(--surface-inset)" stroke="var(--amber)" strokeWidth="1" />
          <text x="539" y="172" textAnchor="middle" fill="var(--amber)" fontSize="11.5">42 pts require a live chain</text>
        </svg>
        <p style={captionStyle}>
          Note how little of the score the premium actually drives. A name can carry a fat credit and still grade badly
          because it has not stalled &mdash; and in the pictured scan the top-ranked result had an
          <strong> IV/RV of 0.70</strong>, meaning its options were <em>cheap</em> against realized movement, yet it led
          the table on extension and stall. If no chain is available the 58 chain-free points are rescaled and the grade
          gets an asterisk.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Small caps</h3>
      <p style={{ marginBottom: '1rem' }}>
        The universe dropdown offers <strong>Small caps only</strong>, <strong>Mid + small caps</strong>, and
        <strong> Large + mid + small caps</strong> &mdash; lists the Put Selling Scanner deliberately does not carry.
        Selling a put means agreeing to be assigned into the business, so a small cap has to clear a quality bar first;
        writing a call means selling upside on shares you already hold, where a small cap&rsquo;s much richer implied
        volatility is the whole attraction. The real risk is <em>option</em> liquidity rather than company size, since
        plenty of small caps list a chain that cannot actually be traded &mdash; so <strong>Min $ volume</strong> does
        the important filtering, the chain&rsquo;s spread and open interest are scored directly, and thin names collect
        the <em>Illiquid</em> and <em>Small</em> warnings. Because the large-cap floor would drop every small cap
        outright, they are measured against a separate <strong>Small-cap min cap</strong> figure, the same way funds are
        measured on AUM. The <strong>Small caps</strong> preset also asks for more room above the strike and a lower
        delta, since these names gap harder than a mega cap.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Your shares and your cost basis</h3>
      <p style={{ marginBottom: '1rem' }}>
        Your holdings are the default universe, because only a position you actually hold has a share count and a cost
        basis to check the strike against. The <strong>Shares</strong> column shows the shares held and how many
        contracts that supports &mdash; one per 100 shares, so a 60-share position supports none, and
        <strong> Only where I hold 100+ shares</strong> filters the scan down to positions you can write against today.
        With <strong>Keep strike above my cost basis</strong> on (the default) the scanner only considers strikes at or
        above your average cost, since being called away below what you paid turns a premium into a realized loss. If no
        strike above your basis has a live bid it falls back to the best available contract and flags
        <strong> Below basis</strong> rather than hiding the candidate. Basis follows the cost-basis mode selected in the
        header and is derived from shares times price per share.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>The two ways you lose the shares</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Earnings.</strong> A single report can gap the underlying straight through your strike, handing away the
        exact move you hold it for. With <strong>Skip earnings inside trade</strong> on, a stock is removed when its
        next report falls within Target DTE plus the safety buffer. The scanner will not substitute a near-expiration
        call to get out before the report. ETFs read &ldquo;no earnings&rdquo;.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Ex-dividend early assignment.</strong> This risk has no equivalent when selling puts. A call holder
        exercises early only to capture a dividend, and only once the option&rsquo;s remaining <em>extrinsic</em> value is
        worth less than that dividend. So when an ex-dividend date falls inside the trade, the scanner compares the
        dividend against the credit collected: under a quarter of it is noted, half or more is flagged as a real risk,
        and a dividend larger than the whole premium is flagged as likely assignment. In that case the management plan
        tells you to close or roll <em>before</em> the ex-date rather than at expiry. Ex-dates that have not yet been
        declared are projected from the payment frequency and labelled <em>estimated</em>.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>The suggested call and the management plan</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        For the highest-rated candidates the scanner pulls the live chain, takes the expiration closest to your target
        DTE, and picks the call nearest your target delta that is at least your minimum distance out of the money. A
        0.30 delta is the conventional covered-call target: enough premium to be worth writing, roughly a 70% chance of
        keeping the shares. <strong>Ann. Return</strong> is the credit against the value of the shares committed if the
        underlying goes nowhere; <strong>If Called</strong> adds the capital gain up to the strike, which is the capped
        best case. The expanded row also gives the effective sale price, the downside breakeven, and the gain against
        your own basis if the shares are called.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Buy Back At</strong> is a success-oriented exit: a limit to close early, keeping most of the credit while
        removing the assignment risk that the last of the premium pays for &mdash; 70% of the credit for strong liquid
        setups, 65% for balanced ones, 60% for anything carrying a warning. <strong>Defend At</strong> is the strike:
        reach it with time left and the shares are genuinely in play, so the choice is to roll up and out for a net
        credit or to let them go and bank the capped gain.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        The controls, one by one
      </h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Four presets sit above the filters. <strong>Conservative</strong> is holdings-only, must have stalled, strike
        above your basis and 5% out of the money at 0.20 delta. <strong>Balanced</strong> adds index ETFs and uses the
        conventional 0.30-delta write. <strong>Small caps</strong> asks for more room (6% OTM) at a lower delta.
        <strong> Aggressive</strong> widens the universe, allows names still breaking out, and drops the cost-basis
        rule &mdash; more premium, and far more chance of losing the shares.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Min run / Min stretch (σ):</strong> the two halves of &ldquo;has already moved.&rdquo; Run is the raw advance over the lookback; stretch normalizes it by the name&rsquo;s own prior volatility. Stretch is the one that travels across sectors.</li>
        <li><strong>Min mkt cap</strong> and <strong>Small-cap min cap:</strong> two separate floors, because the large-cap gate would drop every small cap outright. Funds are sized by <strong>ETF min AUM</strong> instead.</li>
        <li><strong>ETF min run / ETF min stretch:</strong> lower thresholds for funds, since a basket does not move like a single stock.</li>
        <li><strong>Min RSI</strong> and <strong>Min % of range:</strong> how overbought, and how far up the 52-week range. These are necessary but never sufficient &mdash; see the Stall axis.</li>
        <li><strong>Min $ volume:</strong> the single most useful liquidity control on this screen. Option quality tracks share dollar volume far better than it tracks market cap, which is what makes small caps workable here at all.</li>
        <li><strong>Lookback:</strong> trading days in the advance window, 21 by default.</li>
        <li><strong>Target DTE:</strong> 35 by default. The suggested expiration is the listed one nearest this.</li>
        <li><strong>Target delta:</strong> roughly the assignment probability you are accepting. 0.30 is conventional: enough premium to be worth writing, about a 70% chance of keeping the shares.</li>
        <li><strong>Min OTM:</strong> the floor on how far above spot the strike must sit, applied <em>after</em> the delta search. This is what stops a high-volatility name from handing you a 0.30-delta strike that is barely above the money.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        The five checkboxes are where most of the discipline lives: <strong>Skip fresh 52-wk highs</strong> (the names
        most likely to run through your strike), <strong>Skip earnings inside trade</strong>,
        <strong> Only where I hold 100+ shares</strong>, <strong>Keep strike above my cost basis</strong>, and
        <strong> Skip leveraged / inverse ETFs</strong>.
      </p>

      <HelpScreenshot
        src="./help-screenshots/covered-call-scanner/01-scanner-overview.png"
        alt="Covered Call Scanner showing the include row, the four presets, the filter panel, the scan stats line, and the ranked results table with score, shares held, percent of range, run, stretch, versus market, RSI, IV over RV, the suggested call, annualized return, if called, and buy-back price"
        caption={<>
          Each row names a specific contract &mdash; strike, expiration, how far above the price it sits, and the
          credit &mdash; alongside the extension metrics that justified it and any warnings.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Reading the columns and the warnings
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Shares</strong> shows what you hold and how many contracts it supports; a dash means you hold none, so
        the row is research rather than a trade you can place today. <strong>Ann. Return</strong> assumes the stock goes
        nowhere. <strong>If Called</strong> is the capped best case, premium plus the gain up to the strike &mdash; and
        it is usually the more honest number, since a name that just ran 30% is not obviously going to stand still.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The Warnings column is not decoration. <em>Wide spread</em> and <em>Thin OI</em> say the credit shown may not be
        obtainable. <em>Recent trade estimate &mdash; no live bid/ask</em> means the quote came from the last trade,
        not a live two-sided market. <em>Still climbing</em> means the name failed the stall test and got in anyway on
        a loosened preset. <em>Div assign likely</em> means the dividend inside the trade exceeds the whole premium, so
        expect early assignment. Any of these can invalidate an otherwise attractive row.
      </p>
      <HelpScreenshot
        src="./help-screenshots/covered-call-scanner/02-expanded-row.png"
        alt="Expanded Covered Call row showing the score breakdown by axis, the full example trade with effective sale price and downside breakeven, the management plan with buy back and defend levels, and the dividend and earnings detail"
        caption={<>
          The expansion gives the score breakdown, the effective sale price, the downside breakeven, the gain against
          your own basis if called, and the ex-dividend and earnings dates that could take the shares early.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Start with <strong>My holdings</strong> (the default), and tick <strong>Only where I hold 100+ shares</strong> to see nothing but writable positions.</li>
        <li>Add <strong>Index ETFs</strong> or <strong>Sector &amp; commodity ETFs</strong> with the independent Include checkboxes; an ETF-only scan skips the stock universe and finishes in a few seconds.</li>
        <li>Pick a <strong>preset</strong> (Conservative, Balanced, Small caps, Aggressive) or set the filters yourself.</li>
        <li>Click <strong>Run Scan</strong>. The first run pulls a year of history and takes roughly 20&ndash;40 seconds; the price cache is shared with the Put Selling Scanner, so running one after the other is much faster.</li>
        <li>Read the stats line: tickers scanned, how many were <em>extended</em>, how many passed size and liquidity, how many were rated, and how many option chains were priced.</li>
        <li>Click any row for the score breakdown, the full trade, the management plan, the extension metrics, and the dividend and earnings detail.</li>
        <li>Click the ticker to pull up its price chart with moving averages, MACD, and RSI &mdash; the fastest way to confirm by eye that the advance really is cooling.</li>
        <li>Before writing, ask the one question the scanner cannot: <em>am I willing to sell these shares at this strike?</em> If the answer is no, do not write the call.</li>
      </ol>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        When the scan returns nothing
      </h3>
      <p style={{ marginBottom: '1rem' }}>
        This is common and usually correct. A Balanced holdings-only run during a market pullback returned
        <em> 133 scanned &rarr; 0 extended</em> &mdash; not a single position had run far enough to be worth capping.
        Switching to the Aggressive preset over the full large+mid+small universe turned the same moment into
        <em> 729 scanned &rarr; 95 extended &rarr; 40 rated</em>. Both answers were right; they asked different
        questions. Loosening filters until something appears is how you end up writing calls on a name that is still
        climbing.
      </p>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1rem' }}>
        <strong>No trades execute here.</strong> The scanner rates setups from public market data. Scores are not
        advice. A covered call caps your upside at the strike and does almost nothing to protect the downside &mdash; you
        keep the credit, but you still own every dollar of a decline below it. Writing calls on shares you are not
        willing to sell is the most common way this trade goes wrong.
      </div>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        If a scan returns nothing, that is usually correct rather than broken. In a flat or falling market very few
        names are meaningfully extended. Lower the minimum run, stretch, or RSI, widen the universe, or untick
        <strong> Only where I hold 100+ shares</strong>.
      </div>
    </div>
  )
}

export function BullPutSpreadScannerHelp() {
  const captionStyle = {
    margin: '0.45rem 0 0',
    color: 'var(--text-muted)',
    fontSize: '0.82rem',
  }

  const figureStyle = {
    background: 'var(--surface-sunken)',
    border: '1px solid var(--border)',
    borderRadius: '6px',
    padding: '0.75rem',
    marginBottom: '1.5rem',
  }

  return (
    <div>
      <h2>Bull Put Spread Scanner</h2>
      <p style={{ marginBottom: '1rem' }}>
        This scanner adapts the Put Selling Scanner to a defined-risk credit spread. It looks for liquid, financially
        sound stocks and ETFs in a healthy longer-term trend that have pulled back without breaking down. For each
        candidate it sells a higher-strike put and buys a lower-strike put in the same expiration.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 1: what you are actually being paid
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        This is a real scanned result drawn on a <strong>true</strong> P/L scale &mdash; nothing is compressed. Amphenol
        at $160.70, sell the $145 put and buy the $130 put, 48 days out, for a $3.20 credit.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 300" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Expiration payoff of a bull put spread showing a thin 320 dollar maximum profit above the short strike and a 1180 dollar maximum loss below the long strike, drawn to a true scale">
          <line x1="50" y1="170" x2="700" y2="170" stroke="var(--border)" strokeWidth="1" />
          <text x="700" y="290" textAnchor="end" fill="var(--text-dim)" fontSize="11">Stock price at expiration →</text>

          <line x1="184" y1="60" x2="184" y2="265" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
          <line x1="370" y1="60" x2="370" y2="265" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
          <line x1="565" y1="100" x2="565" y2="265" stroke="var(--accent)" strokeDasharray="2 4" strokeWidth="1" />

          <rect x="330" y="148" width="235" height="22" fill="var(--pos)" opacity="0.12" />
          <text x="447" y="163" textAnchor="middle" fill="var(--pos)" fontSize="10.5">11.8% cushion</text>

          <polyline points="60,250 184,250 330,170 370,148 680,148"
            fill="none" stroke="var(--accent-bright)" strokeWidth="2.5" strokeLinejoin="round" />

          <circle cx="330" cy="170" r="4" fill="var(--amber)" />
          <circle cx="565" cy="148" r="4" fill="var(--accent)" />

          <text x="122" y="243" textAnchor="middle" fill="var(--neg)" fontSize="11.5" fontWeight="700">Max loss −$1,180</text>
          <text x="122" y="266" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">below $130 long put</text>

          <text x="184" y="53" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">$130 long</text>
          <text x="370" y="53" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">$145 short</text>

          <text x="330" y="188" textAnchor="middle" fill="var(--amber)" fontSize="10.5">breakeven $141.80</text>
          <text x="565" y="94" textAnchor="middle" fill="var(--accent)" fontSize="10.5">today $160.70</text>

          <text x="600" y="140" textAnchor="middle" fill="var(--pos)" fontSize="11.5" fontWeight="700">Max profit +$320</text>
          <text x="600" y="126" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">the credit, and nothing more</text>
        </svg>
        <p style={captionStyle}>
          Drawn honestly, the reward is a thin sliver and the risk is a deep step. You are risking
          <strong> $1,180 to make $320</strong> &mdash; a 27% return on risk &mdash; and the trade pays that maximum
          anywhere above $145. This is why the scanner spends most of its filters on the <em>probability</em> of staying
          up there rather than on the size of the credit.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Why the entry screen is different from cash-secured puts
      </h3>
      <p style={{ marginBottom: '1rem' }}>
        A cash-secured put can justify targeting a severe dislocation because assignment is an intended outcome. A
        bull put spread has a fixed loss below the long strike and works best when support holds, so its default screen
        is narrower: an orderly pullback, price above the 200-day average, RSI that is soft but not exhausted, and no
        fresh 52-week low. The scanner keeps the Put Selling Scanner&rsquo;s business-quality checks, then adds
        spread-specific safety and execution tests.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Trade math and hard gates
      </h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Maximum profit</strong> is the credit received.</li>
        <li><strong>Maximum loss</strong> is the strike width minus the credit.</li>
        <li><strong>Breakeven</strong> at expiration is the short strike minus the credit.</li>
        <li><strong>Return on risk</strong> is credit divided by maximum loss; the annualized figure is included only for comparison, not as a forecast.</li>
        <li>The default scan requires live, uncrossed quotes on both legs, a positive natural credit, enough credit and downside cushion, minimum open interest on the thinner leg, and tolerable two-leg execution cost.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 2: the funnel, and why so few survive it
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The stats line under the filter panel is the whole scan in one sentence. These are the real counts from a
        Balanced large-cap run:
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 250" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Funnel diagram: 348 tickers priced, 53 controlled pullbacks, 50 passed quality, 3 actionable spreads and 37 watchlist candidates">
          {[
            ['348', 'priced', 30, 640, 'var(--text-muted)'],
            ['53', 'controlled pullbacks', 75, 420, 'var(--accent)'],
            ['50', 'passed quality', 120, 390, 'var(--accent)'],
            ['13', 'live spreads priced', 165, 250, 'var(--amber)'],
          ].map(([count, label, y, width, color]) => (
            <g key={label}>
              <rect x={(720 - width) / 2} y={y} width={width} height="34" rx="4"
                fill="var(--surface-inset)" stroke={color} strokeWidth="1.5" />
              <text x="360" y={Number(y) + 22} textAnchor="middle" fill={color} fontSize="13" fontWeight="700">
                {count} — {label}
              </text>
            </g>
          ))}
          <rect x="120" y="210" width="230" height="34" rx="4" fill="var(--surface-inset)" stroke="var(--pos)" strokeWidth="1.5" />
          <text x="235" y="232" textAnchor="middle" fill="var(--pos)" fontSize="13" fontWeight="700">3 actionable</text>
          <rect x="370" y="210" width="230" height="34" rx="4" fill="var(--surface-inset)" stroke="var(--amber)" strokeWidth="1.5" />
          <text x="485" y="232" textAnchor="middle" fill="var(--amber)" fontSize="13" fontWeight="700">37 watchlist</text>
          <path d="M235 199 L 235 210 M485 199 L 485 210 M235 199 L 485 199 M360 187 L 360 199" fill="none" stroke="var(--border)" strokeWidth="1.5" />
        </svg>
        <p style={captionStyle}>
          348 tickers priced, 53 in a controlled pullback, 50 of those with acceptable business quality, 13 with a
          live two-leg market &mdash; and <strong>3</strong> that cleared every structure gate. A further 10 were
          dropped outright for earnings. Three actionable results from 348 is a normal outcome, not a broken scan.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Running the scan, control by control
      </h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Start with the <strong>Include</strong> row (Stocks, Index ETFs, Sector &amp; commodity ETFs) and a
        <strong> preset</strong>. Conservative wants confirmed uptrends, 20-delta shorts, 5% cushion and 100 open
        interest; Balanced is the conventional 25-delta write; Aggressive adds mid caps, drops the 200-day requirement,
        and tolerates 40% slippage. The preset button highlights only while the filters still match it exactly, so any
        hand edit deselects it.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Stock universe:</strong> large caps, large+mid, mid only, your holdings, your watchlist, or a custom ticker list. ETF inclusion is separate, via the Include checkboxes.</li>
        <li><strong>Min / Max pullback:</strong> the size of the dip, in percent, with separate lower ETF bounds since indexes move less than single names.</li>
        <li><strong>Min / Max stretch (σ):</strong> recent log-return decline &divide; (prior daily volatility &times; &radic;Lookback). With 1% daily volatility, a normal 21-day move is about 4.6%, so a roughly 6.9% dip is about 1.5&sigma;. The minimum requires a meaningful dip; the maximum rejects a dislocation too severe for a defined-risk trade.</li>
        <li><strong>Min / Max RSI:</strong> soft but not exhausted. Balanced uses 35&ndash;58.</li>
        <li><strong>Min mkt cap / ETF min AUM / Min $ volume:</strong> size and tradability floors. Dollar volume is the best single proxy for how tight the option market will be.</li>
        <li><strong>Lookback:</strong> historical trading days in the pullback window, 21 by default. Raising it changes both the return being measured and the &radic;Lookback term in Sigma Stretch.</li>
        <li><strong>Target DTE:</strong> 35 by default. It is independent of Lookback and Sigma Stretch; it only guides the listed expiration selected, and the scanner never substitutes a very short one to dodge an earnings report.</li>
        <li><strong>Short delta / Long delta:</strong> where the two legs sit. 0.25 short and 0.10 long is the Balanced pair. Raising short delta raises the credit and lowers the probability of keeping it &mdash; that trade is the whole strategy.</li>
        <li><strong>Min / Max width:</strong> strike width as a percentage of spot, which bounds the maximum loss.</li>
        <li><strong>Min credit (% width):</strong> the anti-token-premium gate. Below about 20% of width you are taking real defined risk for very little.</li>
        <li><strong>Min cushion:</strong> how far the stock can fall before the trade loses at expiration.</li>
        <li><strong>Min leg OI:</strong> applied to the <em>thinner</em> of the two legs.</li>
        <li><strong>Max slippage (% credit):</strong> both bid/ask spreads measured against the credit. A spread that looks good at the mid and is unfillable at the natural fails here.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        The six checkboxes are the structural safety rails: price above the 200-day, 50-day above the 200-day,
        profitable companies only, skip fresh 52-week lows, skip earnings inside the trade, and skip leveraged or
        inverse ETFs. The earnings skip removes the ticker entirely rather than working around the report.
      </p>

      <HelpScreenshot
        src="./help-screenshots/bull-put-spread-scanner/01-scanner-overview.png"
        alt="Bull Put Spread Scanner showing the include row, presets, the full filter panel, the scan funnel stats line, and the actionable spreads table with suggested strikes, credit, risk, cushion, probability out of the money, and buy-back price"
        caption={<>
          The live screen. Each actionable row names the exact spread to sell, the credit, maximum profit against
          maximum loss, the breakeven cushion, modeled probability out of the money, and the buy-back limit.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Reading a row and its expansion
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Trend</strong> column is two independent lights: <em>200</em> is green when price is above the
        200-day, <em>50/200</em> when the 50-day is above the 200-day. <strong>Pullback</strong> shows the dip and the
        σ underneath. <strong>IV/RV</strong> above 1.0 means the option market is charging more than recent realized
        movement &mdash; you want that as a seller, and one of the pictured results sat at 0.88, which is a genuine
        mark against it even though everything else passed.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        Click the row to expand. You get a plain-language verdict, the probability cards, the four score bars, and the
        full quote detail. The score is out of 100: <strong>Setup 30</strong> (pullback, RSI, 200-day, 50/200 structure),
        <strong> Quality 20</strong> (the same profitability, balance-sheet, size and liquidity model as Put Selling),
        <strong> Premium 25</strong> (IV over realized vol, credit against realized-vol fair value, annualized return on
        risk), and <strong>Safety 25</strong> (modeled probability out of the money, cushion, two-leg execution cost,
        open interest, and whether the natural fill is still a credit). A dashed grade badge with an asterisk means no
        live spread could be priced, and those partial scores always sort below fully priced ones.
      </p>
      <HelpScreenshot
        src="./help-screenshots/bull-put-spread-scanner/02-expanded-row.png"
        alt="Expanded Bull Put Spread row showing the verdict, probability cards, Setup Quality Premium and Safety score bars, both leg quotes, mid versus natural credit, breakeven and cushion, and the management plan"
        caption={<>
          Check <strong>Mid / natural credit</strong> before anything else. The scanner ranks on the mid; the natural is
          what you would actually get by hitting the market, and the gap between them is your real execution cost.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Actionable versus watchlist
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Actionable Spreads</strong> meet every price, quality, event, liquidity, and structure gate.
        With the earnings skip enabled, a stock whose report falls within Target DTE plus the safety buffer is removed
        entirely. <strong>Watchlist Candidates</strong> remain visible when the chain is unavailable or no spread clears
        every hard gate. A relaxed fallback is never promoted to the actionable table.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The watchlist Status column tells you which one it was: <em>Earnings inside trade</em>,
        <em> Structure limits missed</em>, <em>No quotable spread</em>, or <em>Awaiting live pricing</em>. That
        distinction matters &mdash; &ldquo;structure limits missed&rdquo; is a filter you could reasonably loosen,
        while &ldquo;no quotable spread&rdquo; means the market is not there to trade.
      </p>
      <HelpScreenshot
        src="./help-screenshots/bull-put-spread-scanner/03-watchlist.png"
        alt="Bull Put Spread Scanner watchlist candidates table showing per-ticker status reasons such as earnings inside trade, structure limits missed, and no quotable spread"
        caption={<>
          The watchlist is usually far longer than the actionable table, and it is where you learn which gate is
          binding on your current settings.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Management</h3>
      <p style={{ marginBottom: '1rem' }}>
        The result includes a buy-back target that captures roughly 50&ndash;65% of the original credit, a defensive
        debit near twice the credit, a DTE checkpoint, and a default instruction to close before the final three days.
        Short puts can be assigned before expiration, and pin risk rises near expiration, so the page treats monitoring
        and an early closing plan as part of the setup rather than an afterthought. The last of the credit is
        precisely the part you are paid least for and carry the most assignment risk to collect.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Suggested workflow</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Pick the Include boxes and a preset. Balanced on large caps plus index ETFs is the sane starting point.</li>
        <li>Run the scan and read the funnel line before the table. If <em>controlled pullbacks</em> is near zero, the market is not offering this setup today and no filter tweak will conjure one.</li>
        <li>Work the Actionable table first. Sort by <strong>Cushion</strong> or <strong>Prob. OTM</strong> rather than by score when you want safety, and by <strong>Credit / Risk</strong> when you want return.</li>
        <li>Expand the best candidate. Read the verdict, then mid versus natural credit, then the two leg quotes and thinner-leg OI.</li>
        <li>Open the risk graph to confirm the strikes, width, breakeven, maximum profit, and maximum loss.</li>
        <li>Enter as one vertical limit order at or near the mid. Never leg into it.</li>
        <li>Set the buy-back limit at the same time you open the trade, and diary the reassessment DTE.</li>
      </ol>

      <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
        The scanner is a research and ranking tool, not an order ticket. Verify the quotes as one vertical limit order,
        check earnings and other events again before entry, and size from maximum loss rather than the credit received.
        On the pictured trade that means budgeting $1,180 per contract, not $320.
      </div>
    </div>
  )
}

export function BearPutSpreadScannerHelp() {
  const captionStyle = {
    margin: '0.45rem 0 0',
    color: 'var(--text-muted)',
    fontSize: '0.82rem',
  }

  const figureStyle = {
    background: 'var(--surface-sunken)',
    border: '1px solid var(--border)',
    borderRadius: '6px',
    padding: '0.75rem',
    marginBottom: '1.5rem',
  }

  return (
    <div>
      <h2>Bear Put Spread Scanner</h2>
      <p style={{ marginBottom: '1rem' }}>
        The third screen in the options family, and the only one where you <em>pay</em> rather than collect. A bear put
        spread buys a higher-strike put and sells a lower-strike put in the same expiration: the debit is the entire
        risk, the width minus the debit is the entire reward, and the trade only pays if the underlying actually falls
        to the short strike. The scanner finds names whose breakdown has <em>started but not finished</em>, then prices
        a specific vertical on each one.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 1: the shape inverts
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A real scanned result on a true scale: SMH at $540.53, buy the $520 put and sell the $430 put 48 days out for a
        $21.85 debit. Compare this against the bull put spread picture and the difference is the whole point of a debit
        trade.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 300" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Bear put spread payoff showing a 6815 dollar maximum profit below the 430 short strike and a 2185 dollar maximum loss above the 520 long strike, with breakeven at 498.15">
          <line x1="50" y1="190" x2="700" y2="190" stroke="var(--border)" strokeWidth="1" />
          <text x="700" y="290" textAnchor="end" fill="var(--text-dim)" fontSize="11">Stock price at expiration →</text>

          <line x1="176" y1="50" x2="176" y2="262" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
          <line x1="525" y1="50" x2="525" y2="262" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
          <line x1="605" y1="120" x2="605" y2="262" stroke="var(--accent)" strokeDasharray="2 4" strokeWidth="1" />

          <path d="M440 190 L 605 190" stroke="var(--amber)" strokeWidth="6" opacity="0.25" />
          <text x="522" y="182" textAnchor="middle" fill="var(--amber)" fontSize="10.5">must fall 7.9% just to break even</text>

          <polyline points="60,60 176,60 440,190 525,232 680,232"
            fill="none" stroke="var(--accent-bright)" strokeWidth="2.5" strokeLinejoin="round" />

          <circle cx="440" cy="190" r="4" fill="var(--amber)" />
          <circle cx="605" cy="232" r="4" fill="var(--accent)" />

          <text x="118" y="52" textAnchor="middle" fill="var(--pos)" fontSize="11.5" fontWeight="700">Max profit +$6,815</text>
          <text x="118" y="80" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">below the $430 short</text>

          <text x="176" y="278" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">$430 short</text>
          <text x="525" y="278" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">$520 long</text>
          <text x="440" y="208" textAnchor="middle" fill="var(--amber)" fontSize="10.5">breakeven $498.15</text>
          <text x="605" y="114" textAnchor="middle" fill="var(--accent)" fontSize="10.5">today $540.53</text>

          <text x="640" y="252" textAnchor="end" fill="var(--neg)" fontSize="11.5" fontWeight="700">Max loss −$2,185</text>
          <text x="640" y="266" textAnchor="end" fill="var(--text-dim)" fontSize="10.5">the debit, lost in full if nothing happens</text>
        </svg>
        <p style={captionStyle}>
          Risk $2,185 to make $6,815 &mdash; a <strong>3.12:1</strong> reward-to-risk, the mirror image of the bull put
          spread&rsquo;s thin sliver. But look at the amber bar: the stock has to fall <strong>7.9% just to reach
          breakeven</strong> and 20.4% to collect the maximum. On the selling screens you win by default; here nothing
          happening loses the entire debit.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Why this is not the Put Selling Scanner run backwards
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Both obvious screens are wrong, and each one is wrong by being another scanner&rsquo;s screen. &ldquo;Find
        whatever just crashed and buy puts&rdquo; is precisely the Put Selling Scanner&rsquo;s setup &mdash; a name
        down three standard deviations, deeply oversold, printing fresh 52-week lows, is where put <em>sellers</em> get
        paid for taking the bounce. Buying downside there means paying peak implied volatility for the last leg of a
        move already made. &ldquo;Buy puts on whatever looks overbought&rdquo; is the Covered Call Scanner&rsquo;s
        setup, and it fails the same way that screen fails: the strongest names keep going up.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        So this screen asks for the awkward middle. Trend structure has genuinely turned and the name is
        underperforming the market with momentum still rolling over, but it is not yet spent. Names at fresh lows are
        excluded by default, and the size of the decline is scored as a <strong>band</strong> rather than a ramp:
        roughly 1&ndash;2&sigma; earns full credit and credit falls away above 2.5&sigma;, because past that you are
        paying for a move that is behind you. That single inversion is the difference between this screen and the put
        screen read upside-down.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 2: the band, not a ramp
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        This is the single most important idea on the screen. Every other scanner scores &ldquo;more is better&rdquo;
        on its headline measure. Here, more stops being better and starts being worse.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 265" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Trapezoid showing decline-size credit peaking between 1 and 2 sigma and falling away above 2.5 sigma, with the washed-out crash zone marked as the put seller's setup">
          <line x1="60" y1="200" x2="680" y2="200" stroke="var(--border)" strokeWidth="1" />
          {[0, 1, 2, 3, 4].map(tick => (
            <g key={tick}>
              <line x1={60 + tick * 150} y1="200" x2={60 + tick * 150} y2="206" stroke="var(--border)" strokeWidth="1" />
              <text x={60 + tick * 150} y="220" textAnchor="middle" fill="var(--text-dim)" fontSize="11">{tick}σ</text>
            </g>
          ))}
          <text x="680" y="240" textAnchor="end" fill="var(--text-dim)" fontSize="11">size of the decline, in this name&rsquo;s own standard deviations →</text>

          <path d="M135 200 L 210 90 L 360 90 L 510 200 Z" fill="var(--accent-bright)" opacity="0.18" />
          <polyline points="135,200 210,90 360,90 510,200" fill="none" stroke="var(--accent-bright)" strokeWidth="2.5" strokeLinejoin="round" />

          <text x="285" y="80" textAnchor="middle" fill="var(--accent-bright)" fontSize="12.5" fontWeight="700">full credit</text>
          <text x="285" y="120" textAnchor="middle" fill="var(--text-muted)" fontSize="11">breakdown started,</text>
          <text x="285" y="135" textAnchor="middle" fill="var(--text-muted)" fontSize="11">not finished</text>

          <text x="95" y="178" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">nothing</text>
          <text x="95" y="192" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">broken yet</text>

          <text x="600" y="150" textAnchor="middle" fill="var(--neg)" fontSize="11.5" fontWeight="700">crash-chasing</text>
          <text x="600" y="166" textAnchor="middle" fill="var(--text-muted)" fontSize="10.5">the put SELLER&rsquo;s setup —</text>
          <text x="600" y="180" textAnchor="middle" fill="var(--text-muted)" fontSize="10.5">peak IV, move already made</text>
          <text x="600" y="194" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">fresh lows excluded outright</text>

          <circle cx="255" cy="90" r="5" fill="var(--pos)" />
          <text x="255" y="60" textAnchor="middle" fill="var(--pos)" fontSize="11" fontWeight="700">SMH at 1.3σ</text>

          <line x1="135" y1="45" x2="135" y2="200" stroke="var(--amber)" strokeDasharray="4 3" strokeWidth="1" />
          <line x1="435" y1="45" x2="435" y2="200" stroke="var(--amber)" strokeDasharray="4 3" strokeWidth="1" />
          <text x="135" y="38" textAnchor="middle" fill="var(--amber)" fontSize="10">Min stretch 0.5σ</text>
          <text x="435" y="38" textAnchor="middle" fill="var(--amber)" fontSize="10">Max stretch 2.5σ</text>
        </svg>
        <p style={captionStyle}>
          The two amber lines are the Balanced preset&rsquo;s <strong>Min stretch</strong> and
          <strong> Max stretch</strong>. Max stretch is the gate that stops this becoming a crash-chaser, and it is the
          one most likely to be loosened for the wrong reason: widening it to 4σ will absolutely produce more
          candidates, and they will be exactly the names the Put Selling Scanner wants to sell puts on.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How candidates are scored</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Breakdown (30 points)</strong> — trend structure is worth 12: below the 50-day (4), the 20-day under the 50-day (3), the 50-day under the 200-day (3), and a break less than 15 sessions old (2). Relative weakness of 1&ndash;12pp earns 0&ndash;8. Momentum rolling over earns up to 6 &mdash; 3&ndash;20 points of RSI decline earns 0&ndash;4, plus 2 for a lower high. The last 4 come from the decline-size band.</li>
        <li><strong>Room to fall (20 points)</strong> — the payoff is capped at the short strike, so distance has to be left. Sitting 5&ndash;40% above the 52-week low earns 0&ndash;8; 25&ndash;80% of the way up the 52-week range earns 0&ndash;6; and a band on the drawdown gives the last 6, peaking between 6% and 25% off the high.</li>
        <li><strong>Structure (30 points)</strong> — needs a live chain. Reward-to-risk from 1:1 to 3:1 earns 0&ndash;9. A band on the required move earns 0&ndash;8, peaking where the short strike sits about 0.65&ndash;1.10 expected moves away. Edge from &minus;15% to +40% earns 0&ndash;8. A put-skew ratio from 1.00 to 1.25 earns 0&ndash;5. Earnings before expiry subtract 6.</li>
        <li><strong>Executability (20 points)</strong> — underlying size (4) and share liquidity (4) need no chain. The rest does: combined two-leg slippage from 40% down to 8% of the debit earns 0&ndash;7, and open interest on the thinner leg earns 0&ndash;5.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Grades are <strong>A &ge; 80, B &ge; 70, C &ge; 60, D &ge; 50</strong>, otherwise F, calibrated against the
        other two option screens so a C means the same thing on all three. A grade with an asterisk and a dashed
        outline had no option chain, so it is rescaled from the 58 points that could still be scored &mdash; the same
        partial budget the Covered Call Scanner uses &mdash; and partial scores always sort below fully priced ones.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Edge: what the spread is worth versus what it costs
      </h3>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Edge</strong> compares the debit against what the vertical would be worth if the stock simply kept
        moving the way it has actually been moving &mdash; priced off its own <em>realized</em> volatility, with no
        assumed direction at all. Positive means the market is charging less than the name&rsquo;s own movement
        justifies; negative means you are overpaying, which is the usual state of affairs after a scare. The comparison
        is deliberately direction-neutral so it cannot double-count the bearish thesis that Breakdown already scores,
        and it is why there is no separate implied-versus-realized term: a spread priced off inflated implied
        volatility simply fails to beat the realized-volatility value. Note that <strong>IV/RV</strong> reads the
        opposite way here than on the two selling screens &mdash; on this screen you are the buyer, so above 1.0 is a
        cost and it is coloured red.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Strike selection and the two-leg fill
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Rather than mechanically taking &ldquo;the 50-delta and the 25-delta&rdquo;, the scanner enumerates every
        plausible strike pair inside your delta bands and width window, then picks the best. A vertical has two free
        parameters that trade directly against each other &mdash; pay more for a nearer target, or less for one
        further away &mdash; and which end wins depends on the chain&rsquo;s skew and liquidity, not on a rule of
        thumb. <strong>Needs</strong> reports the distance to the short strike both as a percentage and as a multiple
        of the move this name would ordinarily make over the life of the trade; above about 2&sigma; the target is a
        lottery ticket however good the reward-to-risk looks.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        A covered call or cash-secured put crosses one bid/ask spread. A vertical crosses two, and both come out of
        the debit. <strong>Slippage</strong> adds the width of both quotes as a share of what you are paying: at 8% it
        is noise, at 30% it has quietly turned a 2:1 reward-to-risk into something nearer 1.4:1. Only strikes where
        <em> both</em> sides of the market are live and uncrossed are considered, because a one-sided quote makes the
        whole debit fictional.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Managing the trade</h3>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Take profit at</strong> is set as a share of <em>max profit</em> rather than of a credit, because
        there is no credit &mdash; 75% for strong setups, 65% for balanced, 50% for anything carrying a warning.
        Holding for the last slice requires the stock to sit still through the most gamma-sensitive stretch of the
        trade. <strong>Stop at</strong> is a discipline stop even though the risk is already capped: recovering half
        the debit funds the next attempt. <strong>Reassess by</strong> is a time stop &mdash; a directional debit
        spread that has not worked by the time decay bites is a wrong thesis, not an early one. And
        <strong> Invalidate above</strong> names the level that kills the reason for the trade: a close back above the
        nearest moving average the stock just lost.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Hedging what you own</h3>
      <p style={{ marginBottom: '1rem' }}>
        The <strong>Shares</strong> column shows any position you hold and how many contracts would cover it, one per
        100 shares. That is the screen&rsquo;s second use: when a holding breaks down, a bear put spread defines the
        downside for a known, capped cost instead of selling the position and triggering a taxable gain. It is a
        partial hedge only &mdash; protection stops at the short strike, and the debit is spent whether or not the
        stock falls. The <strong>Hedge my holdings</strong> preset scans your own positions and loosens the
        relative-weakness and fresh-low gates, since for a hedge what matters is that <em>this</em> position is
        falling, not that it is falling faster than the market.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        The controls, one by one
      </h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Four presets. <strong>Conservative</strong> demands a confirmed downtrend, 2pp of relative weakness, a debit
        under 45% of width and a target within 1.5σ. <strong>Balanced</strong> needs only a broken 50-day and the
        conventional 50/25-delta vertical. <strong>Hedge my holdings</strong> scans your own positions and drops the
        relative-weakness and fresh-low gates. <strong>Aggressive</strong> widens the universe and accepts wider,
        cheaper spreads that need a bigger move.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Min / Max stretch (σ):</strong> the band from the picture above. Max stretch is the load-bearing one.</li>
        <li><strong>Min / Max RSI:</strong> a floor <em>and</em> a ceiling. Below the floor the name is washed out and the next move is as likely to be the bounce; above the ceiling it has not rolled over yet.</li>
        <li><strong>Min vs market (pp):</strong> how far the name must lag the beta-adjusted market. ETFs get their own floor, usually 0, because a fund tracks its benchmark by construction &mdash; SPY has no weakness against itself.</li>
        <li><strong>Max drawdown:</strong> skip names already this far off the 52-week high. The payoff is capped at the short strike, so most of the move has to still be available.</li>
        <li><strong>Min above low:</strong> minimum room left above the 52-week low. Same logic from the other end.</li>
        <li><strong>Min mkt cap / Small-cap min cap / ETF min AUM / Min $ volume:</strong> size and liquidity floors, all set higher than on the single-leg screens because a vertical has to fill on two legs.</li>
        <li><strong>Target DTE:</strong> 45 by default, deliberately longer than a credit trade wants. A debit spread needs time for the move to happen, and buying too little of it is the most common way a correct call still loses money.</li>
        <li><strong>Long delta / Short delta:</strong> 0.50 and 0.25 by default. Lowering the short delta widens the spread &mdash; cheaper as a share of width, but a bigger move required.</li>
        <li><strong>Max debit (% of width):</strong> above 50% you are risking more than you can make. 33% is a clean 2:1.</li>
        <li><strong>Min R:R</strong> and <strong>Max move needed (σ):</strong> the two halves of the same judgement. A 4:1 spread that needs a 3σ move is a lottery ticket, and Max move needed is what rejects it.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        The checkboxes: <strong>Require price below the 50-day</strong> (the minimum definition of a broken trend),
        <strong> Require 50-day below 200-day</strong> (a confirmed downtrend, far fewer candidates),
        <strong> Skip fresh 52-wk lows</strong>, <strong>Skip earnings inside trade</strong>, and
        <strong> Skip leveraged / inverse ETFs</strong>.
      </p>

      <HelpScreenshot
        src="./help-screenshots/bear-put-spread-scanner/01-scanner-overview.png"
        alt="Bear Put Spread Scanner showing the four presets, the filter panel, the scan funnel stats line, and the actionable spreads table with trend lights, move in sigma, versus market, RSI, IV over RV, the suggested spread, risk and reward, the move needed, edge, and exit plan"
        caption={<>
          The live screen. The <strong>Trend</strong> cell is three lights (20-day, 50-day, downtrend), <strong>Move</strong>
          carries the σ underneath the percentage, and <strong>Needs</strong> gives the distance to the short strike both
          as a percentage and in expected moves.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Reading a row
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Read <strong>Needs</strong> before you read <strong>Risk / Reward</strong>. A 3.5:1 spread that needs 1.03σ and
        a 2.6:1 spread that needs 1.13σ are much closer trades than the ratios suggest, and the σ figure is what tells
        you so. Then read <strong>Edge</strong>: positive means the market is charging less than the name&rsquo;s own
        realized movement justifies. In the pictured scan the leaders ran +26% to +40%, while some rows were negative
        &mdash; paying up for a move after the scare, which is the usual state of affairs.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The <strong>Warnings</strong> column earns its place here. <em>Slippage</em> appeared on most of the pictured
        results, and on a debit trade slippage comes straight out of the reward-to-risk you were sold on.
        <em> Bounced</em> means the name has already started recovering off its low.
      </p>
      <HelpScreenshot
        src="./help-screenshots/bear-put-spread-scanner/02-expanded-row.png"
        alt="Expanded Bear Put Spread row showing the four score bars, both leg quotes with deltas, the debit against realized-volatility fair value, and the exit plan with take profit, stop, reassess by, and invalidate above levels"
        caption={<>
          The expansion carries the score breakdown, both leg quotes, and the four-part exit plan &mdash; take profit,
          stop, reassess by, and the price that invalidates the thesis outright.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Pick a <strong>preset</strong>. Conservative wants a confirmed downtrend and a cheap, reachable spread; <strong>Hedge my holdings</strong> scans what you already own.</li>
        <li>Add <strong>Index ETFs</strong> or <strong>Sector &amp; commodity ETFs</strong> with the independent Include checkboxes; an ETF-only scan finishes in seconds.</li>
        <li>Set <strong>Target DTE</strong> to anything from a few days to a LEAP &mdash; the scanner takes the listed expiration nearest to it and nothing clips your choice.</li>
        <li>Click <strong>Run Scan</strong>. The first run pulls a year of history and takes roughly 20&ndash;40 seconds; the price <em>and</em> option-chain caches are shared with the Put Selling Scanner, so running one after the other is much faster.</li>
        <li>Click any row for the score breakdown, both legs with their quotes, the exit plan, and the breakdown metrics.</li>
        <li>Click the ticker to pull up its price chart with moving averages, MACD, and RSI.</li>
      </ol>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1rem' }}>
        <strong>No trades execute here.</strong> The scanner rates setups from public market data. Scores are not
        advice. A bear put spread is a directional bet that expires: unlike selling premium, time works against you
        every day, and the entire debit is lost if the stock simply goes nowhere. Both selling screens can be wrong
        and still profit; this one cannot.
      </div>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        If a scan returns nothing, that is usually correct rather than broken &mdash; the gates here are deliberately
        narrow, and in a rising market very few names qualify. Lower <strong>Min vs market</strong>, widen the RSI
        band, untick <strong>Require 50-day below 200-day</strong>, or widen the universe. If candidates appear but
        none get a spread, loosen <strong>Max debit</strong> or <strong>Min R:R</strong>.
      </div>
    </div>
  )
}

export function BearCallSpreadScannerHelp() {
  const captionStyle = {
    margin: '0.45rem 0 0',
    color: 'var(--text-muted)',
    fontSize: '0.82rem',
  }

  const figureStyle = {
    background: 'var(--surface-sunken)',
    border: '1px solid var(--border)',
    borderRadius: '6px',
    padding: '0.75rem',
    marginBottom: '1.5rem',
  }

  return (
    <div>
      <h2>Bear Call Spread Scanner</h2>
      <p style={{ marginBottom: '1rem' }}>
        The fifth screen in the options family, and the bearish way to <em>collect</em> premium rather than pay it. A
        bear call spread sells a lower-strike call and buys a higher-strike call in the same expiration: the credit is
        the entire reward, the width minus the credit is the entire risk, and down, sideways, or up a little all win.
        Only a rally loses. The scanner finds rallies that have been <em>refused</em> under overhead supply, then prices
        a specific vertical on each one.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 1: the payoff, and where the strike goes
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A real scanned result on a true scale: Costco at $951.89, sell the $975 call and buy the $1010 call 27 days out
        for a $9.75 credit. The grey band is the overhead level the scanner found &mdash; a 200-day average sitting just
        0.6% above the price &mdash; and note where the short strike was placed relative to it.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 360" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Bear call spread payoff showing 975 dollars maximum profit below the 975 strike, a 2525 dollar maximum loss above 1010, breakeven at 984.75, and the 200-day resistance level sitting below the short strike">
          <line x1="50" y1="170" x2="700" y2="170" stroke="var(--border)" strokeWidth="1" />
          <text x="700" y="352" textAnchor="end" fill="var(--text-dim)" fontSize="11">Stock price at expiration →</text>

          <rect x="222" y="60" width="18" height="270" fill="var(--text-dim)" opacity="0.22" />
          <text x="231" y="52" textAnchor="middle" fill="var(--text-muted)" fontSize="10.5">200-day wall</text>

          <line x1="339" y1="70" x2="339" y2="330" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
          <line x1="556" y1="70" x2="556" y2="330" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
          <line x1="196" y1="120" x2="196" y2="330" stroke="var(--accent)" strokeDasharray="2 4" strokeWidth="1" />

          <polyline points="60,105 339,105 400,170 556,338 680,338"
            fill="none" stroke="var(--accent-bright)" strokeWidth="2.5" strokeLinejoin="round" />

          <circle cx="400" cy="170" r="4" fill="var(--amber)" />
          <circle cx="196" cy="105" r="4" fill="var(--accent)" />

          <text x="150" y="95" textAnchor="middle" fill="var(--pos)" fontSize="11.5" fontWeight="700">Max profit +$975</text>
          <text x="150" y="140" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">down, flat, or up a little</text>
          <text x="196" y="114" textAnchor="middle" fill="var(--accent)" fontSize="10.5">today $951.89</text>

          <text x="339" y="348" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">$975 short</text>
          <text x="556" y="348" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">$1010 long</text>
          <text x="400" y="190" textAnchor="middle" fill="var(--amber)" fontSize="10.5">breakeven $984.75 · only 3.5% up</text>

          <text x="670" y="320" textAnchor="end" fill="var(--neg)" fontSize="11.5" fontWeight="700">Max loss −$2,525</text>
          <text x="670" y="334" textAnchor="end" fill="var(--text-dim)" fontSize="10.5">2.6× the credit you collected</text>
        </svg>
        <p style={captionStyle}>
          Three things at once. The <strong>reward is the thin plateau</strong> and the risk is 2.6× larger &mdash; size
          from $2,525, never from $975. The <strong>cushion is only 3.5%</strong>, or 0.54 expected moves, which is
          uncomfortably little. And the short strike sits <em>above</em> the 200-day wall, so price has to break
          something structural before the trade starts losing. That last part is what this screen does that no other one does.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Why this is not the Covered Call Scanner without the shares
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The obvious screen &mdash; &ldquo;find the most overbought names, their call premium is fattest&rdquo; &mdash;
        is the Covered Call Scanner&rsquo;s setup, and that screen already warns overbought alone is a trap. Here the
        failure is <em>categorically</em> worse. A covered call writer who gets run over delivers shares they already
        own: a capped gain, an opportunity cost, an annoyance. This trade owns nothing, so a rally through the short
        strike is a realized cash loss up to the full width. The identical setup that merely disappoints a call writer
        genuinely loses money here &mdash; which is why accelerating momentum, fresh 52-week highs, market leadership,
        and a hard run off the recent low are all <strong>excluded by default</strong> rather than merely flagged.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The second temptation, &ldquo;sell calls on whatever just crashed, the implied vol is huge&rdquo;, fails twice
        over. The sharpest rallies in the market happen inside downtrends, and a short squeeze runs to the full width
        while the credit caps the gain at a nickel. And after a capitulation the <em>call</em> skew flattens or inverts
        &mdash; puts are bid, calls are cheap &mdash; so you are paid least exactly where the realized upside risk is
        highest. When a name is genuinely breaking down, the Bear Put Spread Scanner pays you for the move instead of
        capping you at a credit.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        So this screen asks for the awkward middle: a bounce that has <strong>stopped</strong>. Rally size is scored as
        a <strong>band</strong> rather than a ramp &mdash; roughly 0.75&ndash;2&sigma; earns full credit and credit
        falls away above 3&sigma; &mdash; and relative performance is gated as a <em>maximum</em>, the only screen in
        the family where outperformance disqualifies a candidate.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 2: three charts, only one of them yours
      </h3>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 220" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Three price path sketches: an accelerating breakout to fresh highs which is excluded, a collapsed name which belongs to the bear put screen, and a rally that stalled under a declining average which is this screen's setup">
          {[
            {
              x: 10, title: 'Still climbing', color: 'var(--neg)', verdict: 'EXCLUDED',
              path: 'M30 150 L 70 135 L 110 115 L 150 80 L 190 40',
              note: 'accelerating into fresh highs',
              note2: 'the Covered Call screen — and here it',
              note3: 'costs the full width, not a capped gain',
            },
            {
              x: 245, title: 'Already collapsed', color: 'var(--neg)', verdict: 'WRONG SCREEN',
              path: 'M30 45 L 70 70 L 110 115 L 150 145 L 190 155',
              note: 'call skew flat, credit tiny,',
              note2: 'sharpest rallies live in downtrends —',
              note3: 'Bear Put Spread pays you for this instead',
            },
            {
              x: 480, title: 'Rally refused', color: 'var(--pos)', verdict: 'THIS SCREEN',
              path: 'M30 140 L 70 105 L 110 78 L 150 88 L 190 96',
              note: 'bounce into a declining average,',
              note2: 'lower high, momentum rolling over,',
              note3: 'a wall to place the strike behind',
            },
          ].map(panel => (
            <g key={panel.title} transform={`translate(${panel.x}, 0)`}>
              <rect x="10" y="18" width="215" height="185" rx="5"
                fill="var(--surface-inset)" stroke={panel.color} strokeWidth="1.5" />
              <text x="117" y="38" textAnchor="middle" fill={panel.color} fontSize="12.5" fontWeight="700">{panel.title}</text>
              {panel.title === 'Rally refused' && (
                <line x1="28" y1="68" x2="200" y2="86" stroke="var(--text-dim)" strokeDasharray="4 3" strokeWidth="1.5" />
              )}
              <path d={panel.path} fill="none" stroke={panel.color} strokeWidth="2.5"
                strokeLinejoin="round" strokeLinecap="round" transform="translate(0, 22)" />
              <text x="117" y="182" textAnchor="middle" fill="var(--text-muted)" fontSize="9.5">{panel.note}</text>
              <text x="117" y="193" textAnchor="middle" fill="var(--text-muted)" fontSize="9.5">{panel.note2}</text>
              <text x="117" y="204" textAnchor="middle" fill="var(--text-dim)" fontSize="9.5">{panel.note3}</text>
              <text x="117" y="12" textAnchor="middle" fill={panel.color} fontSize="10" fontWeight="700">{panel.verdict}</text>
            </g>
          ))}
        </svg>
        <p style={captionStyle}>
          The dashed line in the third panel is a flat-or-declining moving average. That detail is load-bearing: a
          <em> rising</em> average that price has just slipped under is support about to be reclaimed, and treating it
          as a ceiling would put your short strike directly in the path of the next leg up &mdash; which is the Bull Put
          Spread Scanner&rsquo;s setup, not this one.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How candidates are scored</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Rejection (30 points)</strong> — a band on the rally size earns 0&ndash;8. Structure is worth 7: the last week failing to take out the fortnight&rsquo;s high (4) and this rally topping below the previous one (3). Momentum rolling over earns 7, cooling momentum 0&ndash;4, and lagging the market 0&ndash;4. Then the penalties, which are heavy on purpose: fresh highs cost 10, acceleration up to 6, leadership up to 6, a squeeze off the low up to 8, and overbought-and-still-rising 5. The axis floors at zero.</li>
        <li><strong>Ceiling (20 points)</strong> — a band on the distance to the nearest overhead level earns 0&ndash;8, peaking when the wall is 0.5&ndash;6% above. A confirmed downtrend earns 4, sitting under a flat-or-falling 50-day earns 4, and a band on position in the 52-week range gives the last 4, peaking mid-range.</li>
        <li><strong>Credit (25 points)</strong> — needs a live chain. IV/RV from 0.95 to 1.45 earns 0&ndash;8, edge over realized-vol fair value from 0% to +35% earns 0&ndash;7, annualized return on risk from 15% to 55% earns 0&ndash;6, and credit as a share of width from 15% to 35% earns 0&ndash;4.</li>
        <li><strong>Safety (25 points)</strong> — size (3) and share liquidity (3) need no chain. The rest does: P(OTM) 0&ndash;5, breakeven cushion 0&ndash;4, two-leg slippage 0&ndash;3, open interest on the thinner leg 0&ndash;2, a credit that survives crossing both markets 2, and a short strike above the wall 3. Deductions: earnings before expiry 8, a dividend inviting early assignment 6 (3 if merely elevated), and an upside wing above 1.05 up to 4.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Grades are <strong>A &ge; 80, B &ge; 70, C &ge; 60, D &ge; 50</strong>, otherwise F, calibrated against the
        other four option screens so a C means the same thing on all five. A grade with an asterisk and a dashed outline
        had no option chain, so it is rescaled from the 56 points that could still be scored, and partial scores always
        sort below fully priced ones.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        The ceiling: where the short strike goes
      </h3>
      <p style={{ marginBottom: '1rem' }}>
        Unique to this screen. Rather than taking whatever strike the target delta lands on, the scanner identifies every
        overhead level above the current price &mdash; a flat or declining 20-, 50-, or 200-day average, the 20-day or
        3-month swing high, the 52-week high &mdash; and prefers pairs whose short strike sits <em>above</em> the nearest
        one, so price has to break something structural before the trade starts losing. It is the Covered Call
        Scanner&rsquo;s cost-basis strike floor applied to a technical level, and it relaxes the same way when no listed
        strike clears it. Crucially a moving average only counts as resistance when it is flat or <em>falling</em>: a
        rising average price has just slipped under is support about to be reclaimed, and treating it as a ceiling would
        put the short strike directly in the path of the next leg up &mdash; which is the Bull Put Spread
        Scanner&rsquo;s setup, not this one.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Why IV/RV and the volatility wing both flip sign here
      </h3>
      <p style={{ marginBottom: '1rem' }}>
        <strong>IV/RV</strong> reads the opposite way to the Bear Put Spread Scanner. There you are the buyer, so
        implied vol above realized is a cost, coloured red. Here you are the seller, so rich implied vol is the point,
        coloured green. The volatility <strong>wing</strong> inverts too. The bear put screen treats a steep put skew as
        its one structural gift, because you sell the fatter vol. Here a steep upside wing is a <em>warning</em>, because
        it prices the exact move that costs you the width. <strong>Upside tail</strong> is the median implied vol of the far
        out-of-the-money calls against at-the-money; above about 1.05 the market is paying for a jump, which is the
        closest thing to a squeeze or takeover warning available from chain data alone. It needs at least five genuinely
        quoted far strikes to be reported at all — below that it reads as a dash and is charged nothing, because far
        strikes on thin chains carry stale marks rather than prices.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        That comparison is made against at-the-money rather than between the two legs for a measured reason. Sampling
        live chains at the 25- and 10-delta calls, the leg-to-leg ratio straddles 1.0 with a median near 0.97 for single
        names: the equity call wing turns back <em>up</em> at far strikes rather than sloping down, so only broad index
        funds show the clean downward call skew the textbooks describe (SPY around 1.12, most single names below parity).
        A &ldquo;the nearer leg should carry more vol&rdquo; test would fire on most of the market and mean nothing. The
        leg-to-leg ratio is still shown as <strong>Call skew (legs)</strong> for context, but it is not scored.
        <strong> Edge</strong> compares the credit to a realized-volatility fair value; because pricing a call spread
        with no drift flatters the seller slightly, the scoring ramp for edge starts at zero rather than below it.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        The two risks only a short call faces
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Early assignment for a dividend.</strong> A call holder exercises early only to capture a dividend, and
        only once the remaining extrinsic value is worth less than that dividend &mdash; which happens the day before
        the ex-date. In a covered call that means delivering shares you already own. In a spread it leaves you
        <em> short 100 shares you never owned</em>, holding a long call, and owing the dividend. The exposure is
        therefore measured as the dividend against the credit collected rather than against today&rsquo;s moneyness, and
        when it is material the exit plan sets a hard <strong>Close before</strong> date. That is the one risk on this
        screen with an exact calendar answer.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Earnings inside the trade.</strong> A report can gap the stock through the short strike overnight, and
        the pre-announcement implied vol is precisely what made the credit look generous. The scanner prefers an
        expiration closing before the report; with the earnings skip enabled a stock whose report falls inside Target
        DTE plus the buffer is removed entirely rather than given a very short expiration instead. A third gap risk has
        no technical signal at all &mdash; a takeover bid &mdash; which is why the small-cap floor here is higher than on
        the Bear Put Spread Scanner and why the warning is named <em>Gap risk</em>.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Trade math and management</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Maximum profit</strong> is the credit received.</li>
        <li><strong>Maximum loss</strong> is the strike width minus the credit &mdash; size the position from this, never from the premium.</li>
        <li><strong>Breakeven</strong> at expiration is the short strike plus the credit; everything below it wins.</li>
        <li><strong>Cushion</strong> is the distance up to that breakeven, shown as a percentage and as a multiple of the expected move over the life of the trade.</li>
        <li><strong>Two probabilities</strong> are shown and they deliberately disagree: P(OTM) comes off the short leg&rsquo;s delta, the conventional and slightly conservative reading, while Chance of max profit is the exact terminal probability. Delta always understates how often price finishes past a strike.</li>
        <li><strong>Buy back at</strong> captures 50&ndash;65% of the credit depending on setup quality; <strong>Stop at</strong> is roughly twice the credit, capped just inside the width so the spread can still trade; <strong>Invalidate above</strong> is the overhead level the strike was placed behind, reached long before the defined loss is.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>If you already own the shares</h3>
      <p style={{ marginBottom: '1rem' }}>
        The <strong>Shares</strong> column shows any position you hold and how many contracts it would cover. That
        changes what the trade <em>is</em>: with 100 shares behind it the short leg is covered, so assignment delivers
        stock you already hold rather than opening a short position, and the long call simply caps the tail. It becomes a
        covered call with the upside disaster hedged &mdash; materially safer than the same two legs with nothing behind
        them.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        The controls, one by one
      </h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Four presets: <strong>Conservative</strong>, <strong>Balanced</strong>, <strong>Downtrend rips</strong> (the
        highest-probability version &mdash; confirmed downtrends that have just bounced into a declining average), and
        <strong> Aggressive</strong>. This screen has more controls than any other in the family, because it has more
        ways to lose.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Min / Max rally (σ):</strong> the band. Below the minimum nothing has been rejected; above the maximum it is a momentum thrust, not a refused rally.</li>
        <li><strong>Max vs market (pp):</strong> a <em>maximum</em>, and the only one of its kind in the family. You never sell calls against the market&rsquo;s leader. ETFs get their own, tighter ceiling.</li>
        <li><strong>Min / Max RSI:</strong> below the floor the name is already broken and you are selling calls on something the Bear Put screen would buy puts on; above the ceiling it is trending, not rolling over.</li>
        <li><strong>Max acceleration (pp):</strong> rejects names whose last 5 sessions gained this much more than the prior 5. Accelerating momentum is the single condition that loses the whole width.</li>
        <li><strong>Max run off low (%):</strong> rejects names already up this much from the 20-day low &mdash; the shape of a short squeeze, and a squeeze runs to the full width while your gain is capped at the credit.</li>
        <li><strong>Max % of range:</strong> near the highs there is no overhead supply left to reject anything.</li>
        <li><strong>Small-cap min cap:</strong> set higher here than on the Bear Put screen, and not for liquidity reasons &mdash; a takeover bid gaps a short call straight through any strike, and those land on small companies.</li>
        <li><strong>Target DTE:</strong> 30&ndash;45, deliberately shorter than the debit screens. A seller is paid by time; buying more of it just means more chances to be wrong.</li>
        <li><strong>Short delta / Long delta / Min strike OTM:</strong> where the two legs sit, plus a hard floor on how far above spot the short strike must be so a normal week does not put it in play immediately.</li>
        <li><strong>Min credit (% of width) / Min cushion / Min open interest / Max slippage:</strong> the four execution gates. Below about 20% of width you are not being paid enough for defined risk.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Three checkboxes are unique to this screen: <strong>Require a rolled-over high</strong> (the minimum definition
        of a refused rally), <strong>Require resistance overhead</strong> (skip names where nothing has to break for
        price to reach your strike), and <strong>Place the strike above resistance</strong> (prefer pairs clearing the
        nearest wall rather than taking whatever the target delta lands on). The rest match the other screens.
      </p>

      <HelpScreenshot
        src="./help-screenshots/bear-call-spread-scanner/01-scanner-overview.png"
        alt="Bear Call Spread Scanner showing the four presets, the full filter panel, the scan stats line including how many strikes were placed above resistance, and the results table with setup lights, rally size, versus market, RSI, the ceiling level, IV over RV, the suggested spread, credit and risk, cushion, edge, and exit"
        caption={<>
          The <strong>Ceiling</strong> column names the actual overhead level and how far above price it sits &mdash;
          &ldquo;0.6% &middot; 200-day average&rdquo; &mdash; and the stats line reports how many strikes the scanner
          managed to place above one.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Reading a row, and taking the warnings seriously
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Read <strong>Cushion</strong> first &mdash; both the percentage and the σ figure next to it. A 3.5% cushion that
        is only 0.54 expected moves is a very different trade from a 3.5% cushion worth 1.5σ. Then read
        <strong> Edge</strong>: negative means the credit is below what the name&rsquo;s own realized movement justifies,
        so you are being underpaid for the risk.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The warnings matter more here than anywhere else in the family, because each one names a specific way the full
        width gets lost. <em>Leader</em> means the name is outperforming. <em>Below the wall</em> means the strike could
        not be placed above resistance. <em>Strike close</em> means the short strike sits near the money.
        <em> Upside bid</em> means the far calls are pricing a jump. <em>Underpaid</em> and <em>IV cheap</em> mean the
        credit does not compensate. A row carrying four or five of these is telling you something even when the grade
        looks acceptable.
      </p>
      <HelpScreenshot
        src="./help-screenshots/bear-call-spread-scanner/02-expanded-row.png"
        alt="Expanded Bear Call Spread row showing the four score axes, both call leg quotes, the upside tail and call skew diagnostics, the dividend close-before date, and the exit plan"
        caption={<>
          The expansion carries both leg quotes, the upside-tail and call-skew diagnostics, any dividend
          <strong> Close before</strong> date, and the exit plan.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        What a real scan looks like, and the trap in loosening it
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        This screen returns nothing more often than any other, and the reason is structural rather than a bug. A
        Balanced large-cap run during a market pullback gave <em>443 scanned &rarr; <strong>2</strong> rallies rejected
        &rarr; 0 actionable</em>. There were no refused rallies to find, because the market had just sold off &mdash;
        the same session in which the Bull Put Spread Scanner found 53 controlled pullbacks.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Switching to the Aggressive preset over the full universe turned that into <em>729 scanned &rarr; 76 rallies
        rejected &rarr; <strong>3 actionable</strong></em>. But look at what the three were: grades of
        <strong> D 51.7, F 44.5, and F 42</strong>, carrying <em>Leader</em>, <em>Underpaid</em>, <em>Below the wall</em>,
        <em> Strike close</em>, and <em>Upside bid</em> between them. The scanner did exactly what it was told and
        graded the results honestly. Three actionable F-grade rows are not three trades &mdash; they are the screen
        telling you the setup does not exist today.
      </p>
      <HelpScreenshot
        src="./help-screenshots/bear-call-spread-scanner/03-empty-scan.png"
        alt="Bear Call Spread Scanner after a Balanced run showing 443 tickers scanned, only 2 rallies rejected, zero actionable spreads, and the watchlist explaining which limit each candidate missed"
        caption={<>
          An empty actionable table with a short watchlist is a normal, correct outcome for this screen. The watchlist
          Status column tells you which gate each candidate missed.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Pick a <strong>preset</strong>. <strong>Downtrend rips</strong> is the highest-probability version: only names already in a confirmed downtrend that have just bounced into a declining average.</li>
        <li>Add <strong>Index ETFs</strong> or <strong>Sector &amp; commodity ETFs</strong> with the independent Include checkboxes. Index funds are the one underlying here with no takeover risk and nothing to squeeze.</li>
        <li>Click <strong>Run Scan</strong>. The first run pulls a year of history and takes roughly 20&ndash;40 seconds; the price <em>and</em> call-chain caches are shared with the Covered Call Scanner, so running one after the other is much faster.</li>
        <li>Click any row for the score breakdown, both legs with their quotes, the exit plan including any close-before date, and the rejection metrics.</li>
        <li>Click the ticker to pull up its price chart with moving averages, MACD, and RSI.</li>
      </ol>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1rem' }}>
        <strong>No trades execute here.</strong> The scanner rates setups from public market data and scores are not
        advice. A bear call spread has a defined maximum loss that is several times the credit collected, so size from
        the max loss and never from the premium. Short calls can be assigned before expiration and pin risk rises near
        expiry, so monitoring and an early closing plan are part of the setup rather than an afterthought.
      </div>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        If a scan returns nothing, that is usually correct rather than broken &mdash; in a strong market very few names
        qualify, and that is the screen working. Raise <strong>Max vs market</strong>, widen the RSI band, untick
        <strong> Require 50-day below 200-day</strong> or <strong>Require resistance overhead</strong>, or widen the
        universe. If candidates appear but none get a spread, lower <strong>Min credit</strong> or
        <strong> Min cushion</strong>.
      </div>
    </div>
  )
}

export function IronCondorScannerHelp() {
  const screenshotStyle = {
    maxWidth: '100%',
    height: 'auto',
    borderRadius: '4px',
    border: '1px solid var(--p-333)',
  }

  const captionStyle = {
    margin: '0.45rem 0 0',
    color: 'var(--text-muted)',
    fontSize: '0.82rem',
  }

  const figureStyle = {
    background: 'var(--surface-sunken)',
    border: '1px solid var(--border)',
    borderRadius: '6px',
    padding: '0.75rem',
    marginBottom: '1.5rem',
  }

  return (
    <div>
      <h2>Iron Condor Scanner</h2>
      <p style={{ marginBottom: '1rem' }}>
        The sixth screen in the options family, and structurally the sum of two of the others: a bull put spread below
        the market and a bear call spread above it, same underlying and same expiration, opened for one net credit. The
        credit is the maximum profit and it is kept in full if the stock finishes between the two short strikes. The
        scanner finds names that are going <em>nowhere</em> and whose options are expensive relative to how far they
        actually travel, then prices a specific four-leg structure on each one.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/iron-condor-scanner/01-parameter-presets.png"
          alt="Iron Condor Scanner showing the Balanced preset, universe controls, range filters, strike targets, and execution limits"
          style={screenshotStyle}
        />
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          Start with Conservative, Balanced, or Aggressive, then refine the range, premium,
          strike, liquidity, and event-risk gates. The scan summary shows how many names passed
          each stage before a four-leg structure was considered actionable.
        </p>
      </div>

      <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
        <strong>Maximum loss is the wider wing minus the credit &mdash; not the sum of both wings.</strong> Price can
        only finish on one side of the range, so only one wing can ever be breached. This is how brokers margin the
        position. Adding the two wings together is the most common arithmetic error in condor trading: it roughly
        doubles the apparent risk and halves the apparent return on it.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 1: only one side can ever be breached
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A real scanned result on a true scale: IWM at $291.20, sell the $270/$280 put wing and the $304/$315 call wing,
        34 days out, for a $2.91 net credit. The wings are deliberately <em>not</em> equal &mdash; 10 points on the put
        side, 11 on the call side &mdash; which is exactly what makes the arithmetic point visible.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 320" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Iron condor payoff showing a 290 dollar credit plateau between the short strikes, a 709 dollar loss on the put side, and a 809 dollar loss on the call side, with the two never occurring together">
          <line x1="50" y1="150" x2="700" y2="150" stroke="var(--border)" strokeWidth="1" />
          <text x="700" y="312" textAnchor="end" fill="var(--text-dim)" fontSize="11">IWM price at expiration →</text>

          {[[155, '$270'], [251, '$280'], [480, '$304'], [585, '$315']].map(([x, label]) => (
            <g key={label}>
              <line x1={x} y1="60" x2={x} y2="288" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
              <text x={x} y="300" textAnchor="middle" fill="var(--text-dim)" fontSize="10">{label}</text>
            </g>
          ))}
          <line x1="358" y1="70" x2="358" y2="288" stroke="var(--accent)" strokeDasharray="2 4" strokeWidth="1" />
          <text x="358" y="64" textAnchor="middle" fill="var(--accent)" fontSize="10.5">today $291.20</text>

          <rect x="223" y="96" width="284" height="54" fill="var(--pos)" opacity="0.10" />

          <polyline points="60,260 155,260 223,150 251,105 480,105 507,150 585,276 680,276"
            fill="none" stroke="var(--accent-bright)" strokeWidth="2.5" strokeLinejoin="round" />

          <circle cx="223" cy="150" r="4" fill="var(--amber)" />
          <circle cx="507" cy="150" r="4" fill="var(--amber)" />

          <text x="365" y="92" textAnchor="middle" fill="var(--pos)" fontSize="11.5" fontWeight="700">Max profit +$290 (the credit)</text>
          <text x="223" y="168" textAnchor="middle" fill="var(--amber)" fontSize="10">BE $277.09</text>
          <text x="507" y="168" textAnchor="middle" fill="var(--amber)" fontSize="10">BE $306.91</text>

          <text x="105" y="250" textAnchor="middle" fill="var(--neg)" fontSize="11.5" fontWeight="700">−$709</text>
          <text x="105" y="234" textAnchor="middle" fill="var(--text-dim)" fontSize="10">put wing</text>
          <text x="640" y="266" textAnchor="middle" fill="var(--neg)" fontSize="11.5" fontWeight="700">−$809</text>
          <text x="640" y="250" textAnchor="middle" fill="var(--text-dim)" fontSize="10">call wing</text>

          <rect x="245" y="228" width="245" height="52" rx="4" fill="var(--surface-inset)" stroke="var(--neg-strong)" strokeWidth="1.5" />
          <text x="367" y="247" textAnchor="middle" fill="var(--neg-strong)" fontSize="11.5" fontWeight="700">Max loss = $809, the worse side</text>
          <text x="367" y="263" textAnchor="middle" fill="var(--text-muted)" fontSize="10.5">NOT $709 + $809. NOT both wings</text>
          <text x="367" y="276" textAnchor="middle" fill="var(--text-dim)" fontSize="10">minus the credit ($1,809)</text>
        </svg>
        <p style={captionStyle}>
          IWM finishes in one place. It cannot be below $270 <em>and</em> above $315, so the two tails can never both
          happen &mdash; the position is margined at the worse one. Sizing this trade from $1,809 instead of
          <strong> $809</strong> more than doubles the apparent risk and turns a 35.9% return on risk into about 16%.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 2: why net drift is not enough
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Both paths below start and end in exactly the same place. Every net-drift measure &mdash; window return, stretch
        sigma, distance from a moving average &mdash; scores them identically. One of them was a fine condor and the
        other was breached twice.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 250" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Two price paths with identical start and end points: a quiet path staying inside the condor range with a low efficiency ratio, and a round trip that breaches both short strikes despite zero net drift">
          <rect x="60" y="95" width="600" height="60" fill="var(--pos)" opacity="0.10" />
          <line x1="60" y1="95" x2="660" y2="95" stroke="var(--pos)" strokeDasharray="5 4" strokeWidth="1.5" />
          <line x1="60" y1="155" x2="660" y2="155" stroke="var(--pos)" strokeDasharray="5 4" strokeWidth="1.5" />
          <text x="668" y="99" fill="var(--pos)" fontSize="10" textAnchor="end">short call $304</text>
          <text x="668" y="167" fill="var(--pos)" fontSize="10" textAnchor="end">short put $280</text>
          <text x="66" y="88" fill="var(--pos)" fontSize="10.5" fontWeight="700">the range you sold</text>

          <polyline points="60,130 140,118 220,136 300,122 380,140 460,120 540,134 620,124 660,128"
            fill="none" stroke="var(--accent-bright)" strokeWidth="2.5" strokeLinejoin="round" />
          <polyline points="60,130 140,105 220,72 300,50 380,62 460,110 540,168 620,196 660,128"
            fill="none" stroke="var(--neg)" strokeWidth="2.5" strokeLinejoin="round" />

          <circle cx="60" cy="130" r="4.5" fill="var(--text-muted)" />
          <circle cx="660" cy="128" r="4.5" fill="var(--text-muted)" />
          <text x="60" y="222" textAnchor="start" fill="var(--text-dim)" fontSize="10">same start</text>
          <text x="660" y="222" textAnchor="end" fill="var(--text-dim)" fontSize="10">same finish</text>

          <text x="250" y="200" fill="var(--accent-bright)" fontSize="11.5" fontWeight="700">efficiency 0.19 — never left the range</text>
          <text x="300" y="42" fill="var(--neg)" fontSize="11.5" fontWeight="700">breached the call wing…</text>
          <text x="560" y="212" fill="var(--neg)" fontSize="11.5" fontWeight="700">…then the put wing</text>
        </svg>
        <p style={captionStyle}>
          This is what the <strong>efficiency ratio</strong> catches and nothing else on the screen does: net distance
          travelled divided by total path length. The blue path covered little ground and stayed put. The red path had
          <em> zero net drift</em> and was a disaster. The pictured IWM result scored 0.19 &mdash; a lot of walking,
          almost no travelling.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Why this is not the Bull Put and Bear Call scanners run together
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The obvious construction is to take both credit screens and keep whatever appears on both lists. That returns
        the empty set. The Bull Put Spread Scanner wants a <em>bullish</em> underlying &mdash; a controlled pullback
        inside an intact uptrend. The Bear Call Spread Scanner wants a <em>bearish</em> one &mdash; a rally refused
        under overhead supply. Nothing is both. Taking the union instead returns a directional bet wearing four legs.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Neutral is not the average of bullish and bearish; it is its own property, it needs its own measurements, and no
        other screen here measures it. That is what this scanner adds. The thesis has two parts and both must hold:
        the underlying is <strong>range-bound and likely to stay that way</strong>, and its <strong>implied volatility
        is expensive relative to what it actually delivers</strong>. The second part is the entire edge &mdash; a
        directional spread can be right about direction and profit on ordinary premium, but a condor has no direction to
        be right about, so if the premium is not rich nothing is paying you.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        How &ldquo;going nowhere&rdquo; is measured
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Efficiency ratio</strong> is net distance travelled divided by total path length. Near 0 means price
        covered a great deal of ground and arrived nowhere, which is what a condor is paid for; near 1 means every day
        pointed the same way. This is the heaviest single term on the screen because it catches what no net-drift test
        can: a stock that rises 20% and falls straight back has <em>zero</em> net drift, so window return, stretch
        sigma, and distance from a moving average all call it quiet &mdash; and a condor sold inside that round trip was
        breached twice.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Variance ratio</strong> compares the variance of five-day moves against five times the variance of daily
        moves. Below 1 the name mean-reverts, which is the behaviour that refills the premium between entry and
        expiration; above 1 its moves compound in one direction. Where the efficiency ratio describes the window just
        observed, this describes the name&rsquo;s habit across the whole year, so it survives a window that happened to
        be quiet. Measured across large caps and index funds the median sits near 0.89, slightly mean-reverting.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Net drift, both moving-average slopes, and relative strength are all read as <strong>magnitudes</strong>, and
        RSI is scored as a band centred on 50. This is the family&rsquo;s only screen that does so. On the Bear Call
        Spread Scanner a falling 50-day is resistance and therefore an asset; to a condor a falling 50-day is simply a
        downtrend, and it breaks the put wing. Fresh 52-week highs <em>and</em> fresh lows are both disqualifying,
        because this is the only screen here short both tails at once.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Reading the premium</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>IV/RV</strong> is at-the-money implied volatility over recent realized volatility. Note this reads the
        opposite way from the Bear Put Spread Scanner, where rich implied vol is a <em>cost</em> because that screen
        buys; this one sells, so rich is the point. The ramp starts at 1.0 rather than the 0.95 the directional sellers
        use, because premium that merely matches realized volatility pays a neutral trade for nothing.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>IV percentile</strong> is the more useful of the two, and is the honest substitute for the
        practitioner&rsquo;s &ldquo;only sell condors at high IV rank&rdquo; rule &mdash; true IV rank needs a year of
        stored implied vol history this application does not keep. It reports the share of the name&rsquo;s own
        past-year <em>realized</em> volatility readings that sit below today&rsquo;s implied, which answers the question
        the rule is actually asking. It matters because it disagrees with IV/RV exactly when the point estimate is
        misleading: a stock whose volatility swings between 15% and 60% but happens to sit at 20% today shows a
        flattering 1.3&times; IV/RV at an implied 26%, while against its own distribution that reading is unremarkable.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Strike selection: delta, not distance
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Short strikes default to <strong>16 delta</strong>, approximately the one-standard-deviation strike, which is
        where the classic condor is sold. Both breakevens must sit outside the expected move over the life of the trade,
        and that is scored on the <em>nearer</em> side &mdash; a generous call wing does nothing for a tight put wing.
        Selling short strikes inside the expected move is the classic condor failure, and the credit looks generous
        there precisely because the market expects to reach them.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>The two wings are matched by delta rather than by distance from spot</strong>, and the difference is not
        cosmetic. Equity put skew means the put 5% below spot carries a materially higher delta than the call 5% above
        it, so a condor with equidistant strikes is a net short-delta position &mdash; a bullish bet, sized by accident,
        inside a structure the trader believes is neutral. It also collects most of its credit from the wing carrying
        most of its risk. The scanner reports the gap between the two short deltas, the whole structure&rsquo;s net
        delta, and each wing&rsquo;s share of the credit, and flags a structure as <em>Lopsided</em> when the two shorts
        drift apart.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How candidates are scored</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Range (30 points)</strong> &mdash; efficiency ratio earns 0&ndash;9, net drift as a magnitude 0&ndash;7, variance ratio 0&ndash;5, moving-average flatness 0&ndash;4, and a band on RSI centred at 50 gives the last 5. Penalties: fresh 52-week highs 9, fresh lows 9, and trending against the market up to 6. The axis floors at zero.</li>
        <li><strong>Vol (25 points)</strong> &mdash; IV/RV from 1.0 to 1.6 earns 0&ndash;10, IV percentile from the 40th to the 85th earns 0&ndash;6, credit over the four-leg realized-vol fair value 0&ndash;6, and contracting realized volatility 0&ndash;3. Only that last term works without a live chain.</li>
        <li><strong>Structure (20 points)</strong> &mdash; needs a live chain throughout. The nearer breakeven from 0.8&sigma; to 1.8&sigma; earns 0&ndash;8, delta balance 0&ndash;4, credit as a share of the wing width from 12% to 33% earns 0&ndash;5, and the odds of finishing between the shorts 0&ndash;3.</li>
        <li><strong>Safety (25 points)</strong> &mdash; size (3) and share liquidity (3) need no chain. The rest does: four-leg slippage 0&ndash;6, the odds of finishing between the breakevens 0&ndash;4, open interest on the worst of four legs 0&ndash;4, a credit surviving all four markets 3, and equal wings 2. Deductions: earnings before expiry 9, and a dividend inviting early assignment 5 (2.5 if merely elevated).</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Grades are <strong>A &ge; 80, B &ge; 70, C &ge; 60, D &ge; 50</strong>, otherwise F, calibrated against the
        other five option screens so a C means the same thing on all six. A grade with an asterisk and a dashed outline
        had no option chain, so it is rescaled from the 39 points that could still be scored, and partial scores always
        sort below fully priced ones.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/iron-condor-scanner/02-expanded-candidate.png"
          alt="Expanded Iron Condor Scanner watchlist candidate showing status warnings and probability of success"
          style={screenshotStyle}
        />
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          Expand a result to see the probability cards, score components, quotes, trade math,
          and management plan. This example is deliberately a watchlist candidate: the yellow
          status and warning chips mean it did not satisfy every enabled risk gate.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        The quiet killer: four markets, twice
      </h3>
      <p style={{ marginBottom: '1rem' }}>
        Execution cost carries roughly <strong>double the weight it does on the two-leg screens</strong>, and the
        default ceiling is 45% of the credit rather than 30%. There are four bid/ask spreads to cross opening the
        position and four closing it, against a credit that is not twice a vertical&rsquo;s. The scanner shows the
        mid-price credit beside the <em>natural</em> credit &mdash; what is left after crossing every market &mdash; and
        a structure whose natural credit is not still positive is flagged, because that credit is fictional. Open
        interest is applied to the <em>worst</em> of the four legs, since all four must fill to open and all four to
        close.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Trade math and management</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Maximum profit</strong> is the net credit, kept if price finishes between the short strikes.</li>
        <li><strong>Maximum loss</strong> is the wider wing minus the credit &mdash; size the position from this, never from the premium.</li>
        <li><strong>Breakevens</strong> are the short put minus the credit and the short call plus the credit. Everything between them profits, which is a wider window than the max-profit zone.</li>
        <li><strong>Cushion</strong> is the <em>nearer</em> breakeven expressed as a multiple of the expected move over the life of the trade, alongside the smaller of the two percentage distances.</li>
        <li><strong>Two probabilities</strong> are shown: the odds of finishing between the breakevens (any profit) and between the short strikes (max profit). Both are exact terminal probabilities rather than delta proxies.</li>
        <li><strong>Buy back at</strong> targets <strong>50% of the credit</strong> rather than the 60&ndash;65% a clean vertical can hold for. A condor&rsquo;s payoff is a high win rate against a fat tail, so the last stretch of credit is the part bought most expensively in risk &mdash; earned only by holding a position short gamma on both sides through the period where gamma is largest.</li>
        <li><strong>Reassess at 21 DTE.</strong> Inside three weeks a short condor&rsquo;s gamma rises sharply, and a strike that was comfortably distant becomes one a single session can reach.</li>
        <li><strong>Stop at</strong> roughly twice the credit, capped just inside the wing so the structure can still trade.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Using the risk graph
      </h3>
      <p style={{ marginBottom: '1rem' }}>
        Click <strong>Risk graph</strong> on an expanded row to load the exact four legs into
        Strategy Lab. Confirm both breakevens, the flat maximum-profit zone between the short
        strikes, and the loss slope toward each long strike. The current-date curve shows how
        time value rounds the expiration shape. Move the analysis date or drag the
        <strong> Vol surface</strong> bar to test how theta, gamma, and vega alter the position
        before expiration. The bar proportionally shocks each leg&rsquo;s own IV so the current
        put/call skew remains visible; the graph is a modeled scenario, not an executable closing quote.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/iron-condor-scanner/03-risk-graph.png"
          alt="Iron condor risk graph showing the current-date curve, expiration payoff, both breakevens, strike markers, and position metrics"
          style={screenshotStyle}
        />
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          The cyan expiration line shows the defined-risk condor: maximum profit between the
          short strikes and maximum loss beyond a long strike. The purple current-date curve
          includes remaining time value.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Defending a tested side</h3>
      <p style={{ marginBottom: '1rem' }}>
        If price reaches one of the short strikes, that side is tested. <strong>Roll the untested wing closer rather
        than widening the tested one.</strong> The untested side is risk that has just become <em>less</em> likely to
        matter, so bringing it in is the only adjustment that collects new credit without adding to the side already in
        trouble. If both breakevens come into play the range thesis is simply gone, and the position should be closed
        rather than adjusted &mdash; adjusting a broken thesis is how a defined-risk trade becomes an open-ended one.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Event risk</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Earnings inside the expiration remove the name entirely</strong> rather than merely flagging it, and the
        penalty is heavier than on any single vertical. The implied volatility that made the credit look generous
        <em> is</em> the earnings premium; it collapses the morning after regardless of direction, and the gap breaks
        whichever wing it points at. This is also why broad index funds are the classic condor underlying and are
        included by default &mdash; they mean-revert more than single names, cannot be taken over, never report
        earnings, and carry the deepest chains in the market.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>A dividend inside the trade</strong> puts the short call at risk of early exercise, which happens the
        day before the ex-date once remaining extrinsic value is worth less than the dividend. That leaves a short stock
        position nobody intended, arriving alongside three other open legs, so when the exposure is material the plan
        sets a hard <strong>Close before</strong> date. Small caps are deliberately absent from this screen&rsquo;s
        universes: a condor is exposed to a takeover gap <em>and</em> a collapse at the same time, and thin chains turn
        a theoretical credit into an unfillable one.
      </p>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        This screen is educational research, not a recommendation or personalized advice. An iron condor has a high win
        rate and a loss that is several times the credit collected, which is the shape most likely to encourage
        oversizing &mdash; size from the maximum loss, never from the premium or the win rate. All four legs should be
        opened and closed as a single condor order. Short options can be assigned before expiration and pin risk rises
        sharply near expiry, so monitoring and an early closing plan are part of the setup rather than an afterthought.
      </div>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        If a scan returns nothing, that is usually correct rather than broken &mdash; in a trending market very few
        names are genuinely range-bound, and that is the screen working. Raise <strong>Max efficiency</strong> or
        <strong> Max drift</strong>, widen the RSI band, loosen the range-position window, or make sure
        <strong> Index ETFs</strong> are included, since broad funds range far more often than single names. If
        candidates appear but none get a structure, lower <strong>Min credit</strong>, <strong>Min cushion</strong>, or
        <strong> Min leg OI</strong>, or raise <strong>Max slippage</strong>.
      </div>
    </div>
  )
}

export function UnbalancedPutCondorScannerHelp() {
  const screenshotStyle = {
    maxWidth: '100%',
    height: 'auto',
    borderRadius: '4px',
    border: '1px solid var(--p-333)',
  }

  const captionStyle = {
    margin: '0.45rem 0 0',
    color: 'var(--text-muted)',
    fontSize: '0.82rem',
  }

  const figureStyle = {
    background: 'var(--surface-sunken)',
    border: '1px solid var(--border)',
    borderRadius: '6px',
    padding: '0.75rem',
    marginBottom: '1.5rem',
  }

  return (
    <div>
      <h2>Unbalanced Put Condor Scanner</h2>
      <p style={{ marginBottom: '1rem' }}>
        This scanner builds a long-dated, four-put position on broad index ETFs such as SPY, QQQ, IWM, and VOO.
        It buys an upper put debit spread and sells a farther-out-of-the-money put credit spread at the same
        expiration, then searches nearby strikes for the complete package whose net delta best matches the
        selected neutral, slightly bullish, or slightly bearish target.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 1: two spreads, one table-top
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The four legs are easier to hold in your head as two separate spreads that get added together. This is a real
        scanned SPY result at $747.03, 167 days out.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 200" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Diagram showing the purchased upper put spread of buy 715 and sell 710 combined with the sold lower spread of sell 665 and buy 655, producing the complete four-put structure">
          <rect x="20" y="30" width="290" height="120" rx="6" fill="var(--surface-inset)" stroke="var(--pos)" strokeWidth="1.5" />
          <text x="165" y="52" textAnchor="middle" fill="var(--pos)" fontSize="12.5" fontWeight="700">Purchased spread (upper)</text>
          <text x="165" y="76" textAnchor="middle" fill="var(--text-muted)" fontSize="11.5">BUY 1 × $715 put &nbsp;Δ 28.1</text>
          <text x="165" y="96" textAnchor="middle" fill="var(--text-muted)" fontSize="11.5">SELL 1 × $710 put &nbsp;Δ 26.5</text>
          <text x="165" y="120" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">5 points wide · costs money</text>
          <text x="165" y="138" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">this is the part that pays</text>

          <text x="340" y="96" textAnchor="middle" fill="var(--text-muted)" fontSize="22" fontWeight="700">+</text>

          <rect x="370" y="30" width="290" height="120" rx="6" fill="var(--surface-inset)" stroke="var(--amber)" strokeWidth="1.5" />
          <text x="515" y="52" textAnchor="middle" fill="var(--amber)" fontSize="12.5" fontWeight="700">Sold spread (lower / back)</text>
          <text x="515" y="76" textAnchor="middle" fill="var(--text-muted)" fontSize="11.5">SELL 1 × $665 put &nbsp;Δ 15.5</text>
          <text x="515" y="96" textAnchor="middle" fill="var(--text-muted)" fontSize="11.5">BUY 1 × $655 put &nbsp;Δ 13.8</text>
          <text x="515" y="120" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">10 points wide · brings money in</text>
          <text x="515" y="138" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">this is the part that funds it</text>

          <text x="360" y="180" textAnchor="middle" fill="var(--accent-bright)" fontSize="12" fontWeight="700">
            Net delta +0.01 · entered for a $4 credit · widths and quantities stay independent
          </text>
        </svg>
      </div>
      <p style={{ marginBottom: '0.75rem' }}>
        Added together at expiration they make a lopsided table-top. Note the two things that make this structure
        unusual: the profit plateau is <em>wide</em>, and the upper flat is slightly <em>positive</em>, so there is no
        upper breakeven at all &mdash; the market going nowhere is a small win rather than a small loss.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 300" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Four-put condor payoff showing a small positive upper flat above 715, a 504 dollar plateau between 665 and 710, a fall to a 496 dollar loss flat below 655, and a single lower breakeven at 659.96">
          <line x1="50" y1="165" x2="700" y2="165" stroke="var(--border)" strokeWidth="1" />
          <text x="700" y="292" textAnchor="end" fill="var(--text-dim)" fontSize="11">SPY price at expiration →</text>

          {[[145, '$655'], [200, '$665'], [500, '$710'], [560, '$715']].map(([x, label]) => (
            <g key={label}>
              <line x1={x} y1="55" x2={x} y2="268" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
              <text x={x} y="280" textAnchor="middle" fill="var(--text-dim)" fontSize="10">{label}</text>
            </g>
          ))}
          <line x1="655" y1="120" x2="655" y2="268" stroke="var(--accent)" strokeDasharray="2 4" strokeWidth="1" />
          <text x="655" y="114" textAnchor="middle" fill="var(--accent)" fontSize="10.5">today $747</text>

          <polyline points="60,242 145,242 200,165 234,80 500,80 560,161 680,161"
            fill="none" stroke="var(--accent-bright)" strokeWidth="2.5" strokeLinejoin="round" />

          <circle cx="200" cy="165" r="4" fill="var(--amber)" />

          <text x="367" y="70" textAnchor="middle" fill="var(--pos)" fontSize="11.5" fontWeight="700">Centre max +$504</text>
          <text x="200" y="183" textAnchor="middle" fill="var(--amber)" fontSize="10">breakeven $659.96</text>
          <text x="102" y="232" textAnchor="middle" fill="var(--neg)" fontSize="11.5" fontWeight="700">−$496</text>
          <text x="102" y="258" textAnchor="middle" fill="var(--text-dim)" fontSize="10">lower flat</text>
          <text x="620" y="151" textAnchor="middle" fill="var(--pos)" fontSize="11" fontWeight="700">upper flat +$4</text>
          <text x="620" y="137" textAnchor="middle" fill="var(--text-dim)" fontSize="10">no upper breakeven</text>
        </svg>
        <p style={captionStyle}>
          The structure sits far below the market &mdash; SPY would have to fall about 4.3% just to reach the top of
          the plateau. That is the point: you are paid a small amount for the market staying up, and paid well if it
          drifts down into the tent. The modeled odds of the underlying even touching the back short strike were 38.8%.
        </p>
      </div>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/unbalanced-put-condor-scanner/01-scanner-overview.png"
          alt="Unbalanced Put Condor Scanner controls, active delta and quantity presets, and ranked four-put results"
          style={screenshotStyle}
        />
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          The green buttons show the active delta lean and quantity ratio. Widths and quantities remain independent,
          so a 5-point purchased spread can be paired with a 10-point sold spread and a 5:10 contract ratio.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        The four legs and delta presets
      </h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Buy the upper long put</strong> and <strong>sell the upper short put</strong> to create the purchased spread.</li>
        <li><strong>Sell the lower short put</strong> and <strong>buy the lower long put</strong> to create the back spread.</li>
        <li><strong>15/5, 20/10, and 25/15</strong> name the target deltas of the upper and lower short puts. The scanner checks nearby listed strikes because the net delta of all four legs is the governing result.</li>
      </ol>
      <p style={{ marginBottom: '1rem' }}>
        A <strong>neutral</strong> target seeks approximately zero share-equivalent delta. The +1.5 and −1.5
        quick choices intentionally lean the package slightly bullish or bearish. Contract quantities are included
        in that calculation: five purchased spreads and ten sold spreads can be flatter than a 1:1 construction
        even though the lower wing carries twice as many contracts.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Probability of closing the trade profitably
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Expanding a result shows two planned-exit estimates: close after <strong>50% of the original DTE has
        elapsed</strong> and after <strong>67% has elapsed</strong>. A win means closing all four legs together for
        more than $0 of modeled P/L. Each estimate also shows the underlying price range that produces a modeled
        profit on that close date and the DTE that would still remain.
      </p>
      <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
        Entry uses the current mid; the early-close probability reprices every exit leg at a theoretical mark,
        holds each leg&rsquo;s current implied volatility constant, and excludes commissions and slippage. It
        measures the result <em>on the planned close date</em>; the underlying may have crossed a strike earlier.
        It is a risk-neutral model estimate, not a forecast or a guaranteed win rate.
      </div>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/unbalanced-put-condor-scanner/02-probability-cards.png"
          alt="Expanded unbalanced put condor result showing profitable-close probabilities and downside risk probabilities"
          style={screenshotStyle}
        />
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          The first card answers whether the whole trade can be closed profitably at the planned dates. The middle
          card answers whether the underlying ever falls far enough to reach the structure at all. The last
          card separates touching the back short, reaching the back long where the expiration max-loss area begins,
          and actually finishing below those strikes.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Reading the payoff and downside probabilities
      </h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Upper flat</strong> is the expiration result above the highest strike. This is why the upper expiration line should begin flat.</li>
        <li><strong>Center max</strong> is the best expiration outcome between the two short puts.</li>
        <li><strong>Lower flat</strong> is the expiration result below the back long. With unequal widths or quantities, this can be much worse than the upper flat outcome.</li>
        <li><strong>Reach the structure</strong> estimates the chance of touching the front long—the highest strike, the first put the position owns below the current price—at any time before expiration. Above that strike the payoff is flat, so this is the probability the trade ever leaves its upper flat outcome. It is measured with the front long&rsquo;s own implied volatility instead of the far out-of-the-money back short&rsquo;s, because put skew would otherwise overstate a barrier this close to the money.</li>
        <li><strong>Never touches it</strong> is the complement of that figure: the chance the underlying stays above the front long for the entire holding period, in which case the four puts expire untested and the result is the upper flat outcome shown on the card. Note that it is normally smaller than the chance of simply <em>finishing</em> above the front long, because the terminal figure also counts paths that dipped below and recovered.</li>
        <li><strong>By expiration versus the earlier close dates.</strong> Both headline percentages on those two cards run the full term to expiration, which is what the &ldquo;· by expiration&rdquo; tag next to each title marks. Beneath each one, the same probability is repeated for the two planned close dates used by the profitable-close card—50% and 67% of the original days to expiration—measured over the shorter window from today to that date only. A touch becomes likelier the longer the position is held, so those interim figures are always below the headline.</li>
        <li><strong>Touch back short</strong> estimates the chance of reaching the sold lower put at any time before expiration.</li>
        <li><strong>Reach max-loss area</strong> estimates the chance of touching the back long before expiration—the price boundary where the expiration payoff becomes flat at its lower-tail result.</li>
        <li><strong>Finish below</strong> probabilities are terminal estimates and are normally lower than the corresponding touch probabilities.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Raising the upper expiration line after an upside move
      </h3>
      <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
        <strong>This is an upside-only adjustment.</strong> “Price moved away from the trade” means the
        underlying moved <strong>up</strong>, leaving the upper long and both short puts farther below the
        market. Do not use this adjustment while price is flat, falling, testing the upper long, or moving
        toward either short put.
      </div>
      <p style={{ marginBottom: '0.75rem' }}>
        The upper expiration line is the position&rsquo;s payoff above the highest put strike. At that
        price every put expires worthless, so the result is the cumulative net cash received or paid for
        the entire position. Selling one or more additional lower put credit spreads brings in another
        net credit. Before transaction costs, that credit raises the upper expiration line dollar for
        dollar. For example, one additional credit spread sold for $0.50 raises the upper line by $50.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The same adjustment makes the complete condor more bullish because a short put spread normally
        carries positive delta. It may also add positive theta while price remains safely above the
        strikes. The quantity ratio changes at the same time: a package with five purchased debit spreads
        and ten sold credit spreads becomes 5:11 after one additional sale. From that point forward, every
        payoff, Greek, probability, and buying-power figure must be calculated from the new 5:11 package,
        not from the original scan and not from the added spread in isolation.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The new credit is compensation for accepting more downside risk. Below the added credit spread,
        its maximum loss is approximately its width minus the credit received. The lower expiration line
        therefore normally moves down, maximum loss and buying-power usage rise, and a downside reversal
        becomes more damaging. The position also becomes more short gamma: positive delta can grow quickly
        as price falls toward the short puts. Assignment, gap, volatility, and four-leg execution risks
        remain, and the small premium available after a large rally may not justify the added tail risk.
      </p>
      <h4 style={{ color: 'var(--text-strong)', marginBottom: '0.4rem' }}>
        Adjustment decision sequence
      </h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Confirm direction:</strong> price has moved up and away from all puts; the structure is untested and the original thesis remains intact.</li>
        <li><strong>Define a target:</strong> specify the upper-line dollar amount or bullish-delta range you are trying to reach. “Collect more credit” by itself is not a risk rule.</li>
        <li><strong>Use the smallest size:</strong> model one added credit spread first, then increase only if the complete package still fits the target delta and capital limits.</li>
        <li><strong>Price the actual market:</strong> use the net executable credit after bid/ask spread and commissions, not a theoretical mid that may not fill.</li>
        <li><strong>Rebuild the whole payoff:</strong> verify the adjusted upper line, center maximum, lower flat, breakeven, maximum loss, and buying-power requirement.</li>
        <li><strong>Recalculate the Greeks and probabilities:</strong> review delta, theta, gamma, vega, the success/failure cards, and every touch/finish probability using the adjusted quantities.</li>
        <li><strong>Plan the reversal response:</strong> if price turns down toward the puts, reduce or close according to the risk plan. Do not keep selling progressively more spreads to repair the mark.</li>
      </ol>
      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        Raising the upper expiration line is <strong>not</strong> the same as locking in profit. It exchanges
        additional downside capacity for current credit. If the updated maximum loss, bullish delta, or
        lower-tail probability is outside the trade plan, skip the adjustment even though price has moved up.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How to use it</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Enter one or more liquid tickers and choose one delta pair or scan all three.</li>
        <li>Choose the target expiration and allowed DTE window.</li>
        <li>Set the purchased and sold widths independently, then choose a 1:1 or 5:10 quantity ratio—or enter custom quantities.</li>
        <li>Select neutral, slightly bullish, or slightly bearish, and adjust the delta tolerances if needed.</li>
        <li>Run the scan. Exact matches satisfy every enabled delta, width, liquidity, and credit constraint; near matches show the closest listed construction and its warnings.</li>
        <li>Expand a row to compare the early-close win probabilities, downside tests, payoff, execution quality, and maximum loss.</li>
        <li>Use <strong>Risk graph</strong> for the full payoff model or <strong>Save trade</strong> to send the exact strikes and quantities to Strategy Lab.</li>
      </ol>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        <strong>Trade at your own risk.</strong> Probability is not protection. Volatility, skew, gaps, dividends,
        assignment, commissions, and four-leg execution can materially change a real closing price. Size from the
        maximum loss, verify every leg and quantity, and use one multi-leg closing order where supported.
      </div>

      <p style={{ color: 'var(--text-muted)', fontSize: '0.82rem' }}>
        Educational references:{' '}
        <a href="https://www.optionseducation.org/optionsoverview/options-pricing" target="_blank" rel="noreferrer">
          Options Industry Council—Options Pricing
        </a>
        {' · '}
        <a href="https://www.optionseducation.org/oic-profit-and-loss-simulator" target="_blank" rel="noreferrer">
          OIC Profit &amp; Loss Simulator
        </a>
      </p>
    </div>
  )
}

export function FourteenDayAicScannerHelp() {
  return <AsymmetricalIronCondorScannerHelp campaign="fourteen_day" />
}

export function MonthlyAicScannerHelp() {
  return <AsymmetricalIronCondorScannerHelp campaign="monthly" />
}

function AsymmetricalIronCondorScannerHelp({ campaign = 'fourteen_day' }) {
  const isFourteenDay = campaign === 'fourteen_day'
  return (
    <div>
      <h2>{isFourteenDay ? '14-Day' : 'Monthly'} Asymmetrical Iron Condor Scanner</h2>
      <p>
        This scanner builds Amy Meissner’s <strong>asymmetrical iron condor</strong> (AIC / Weirdor)
        from the SMB Capital video: a put-heavy credit condor with a put debit hedge on from
        entry, a flatter T+0 line, slightly long delta, and less upside risk than a balanced condor.
      </p>
      {isFourteenDay ? (
        <p>
          The <strong>14-day</strong> campaign is a weekly trade. Enter 30–35 DTE, a little closer
          to the money (about a 25-delta short put and a 12-delta short call), and be out in
          14 days or less. The name is the hold, not 14-DTE options. Plan capital is about
          $16,000–$18,000 per unit. The source video's exit inputs are stored with the campaign; they are not a promised result.
        </p>
      ) : (
        <p>
          The <strong>monthly</strong> campaign enters 40–50 DTE and plans to exit at 14 DTE
          remaining, so the source plan's typical hold is about 30 days. Same plan capital.
          The original unit is 10 put credits, 2 call credits, and 1 put debit hedge.
        </p>
      )}
      <h3>Structure</h3>
      <ul>
        <li>Sell the put credit spread farther out, more contracts than the call side.</li>
        <li>Sell a smaller call credit spread around 12 delta so upside risk stays small.</li>
        <li>Buy a closer put debit spread as the built-in downside hedge.</li>
        <li>Net delta should be slightly long. Defined risk on both tails is required.</li>
      </ul>
      <h3>Reading the results</h3>
      <ul>
        <li><strong>Plan capital</strong> is the campaign margin the profit and stop percentages use.</li>
        <li><strong>Day-6 review / 14-day hold</strong> (14-day) or <strong>14-DTE exit</strong> (monthly) are the management dates on the probability cards.</li>
        <li>Expand a row for the six legs, risk graph, and Save trade into Strategy Lab.</li>
      </ul>
      <div className="alert alert-warning">
        Modeled probabilities and early-close outcomes are estimates, not promised returns.
        Verify strikes, quantities, quotes, buying power, and multi-leg execution before trading.
      </div>
    </div>
  )
}

export function SixtyFortyTwentyFlyScannerHelp() {
  return (
    <div>
      <h2>60/40/20 Fly Scanner</h2>
      <p>
        This scanner builds a same-expiration <strong>1/−2/+1 put butterfly</strong> by
        buying the put nearest 60 delta, selling two puts nearest 40 delta, and buying
        the put nearest 20 delta. It searches listed expirations from 60 through 80 DTE.
        At the target deltas, the three legs begin near delta neutral.
      </p>
      <p>
        SPY, QQQ, IWM, and VOO are included by default. VOO must pass the same live-quote,
        open-interest, bid/ask-width, delta-fit, theta, and net-delta gates as SPY. A thin
        chain is shown as needing review or unavailable rather than treated as equivalent.
      </p>
      <h3>Reading the results</h3>
      <ul>
        <li><strong>Landed deltas</strong> compare the listed contracts with the 60/40/20 targets.</li>
        <li><strong>Net delta</strong> is the complete position in share equivalents.</li>
        <li><strong>Delta/theta</strong> is absolute position delta divided by positive daily theta.</li>
        <li><strong>Liquidity</strong> shows the widest leg bid/ask percentage and minimum leg open interest.</li>
        <li>Expand a row for probability cards, 8- and 14-day modeled P/L, expiration geometry, the risk graph, and the complete exit plan.</li>
      </ul>
      <h3>Management rules</h3>
      <p>
        Monitor the <em>original entry contracts</em>. A 20% change in either monitored
        delta is caution: 48–72 delta for the upper long and 32–48 for the body short.
        Exit at the exact 30% boundaries: 42/78 or 28/52. Also caution when delta/theta
        exceeds 50%, exit above 60%, and close at 30 DTE regardless of price or P/L.
      </p>
      <div className="alert alert-warning">
        Modeled probabilities and 8- or 14-day outcomes are estimates, not promised
        returns. Verify the exact contracts, current Greeks, quotes, maximum loss, and
        multi-leg execution before trading.
      </div>
    </div>
  )
}

export function RoadTripButterflyScannerHelp() {
  const screenshotStyle = {
    maxWidth: '100%',
    height: 'auto',
    borderRadius: '4px',
    border: '1px solid var(--p-333)',
  }

  const captionStyle = {
    margin: '0.45rem 0 0',
    color: 'var(--text-muted)',
    fontSize: '0.82rem',
  }

  const figureStyle = {
    background: 'var(--surface-sunken)',
    border: '1px solid var(--border)',
    borderRadius: '6px',
    padding: '0.75rem',
    marginBottom: '1.5rem',
  }

  return (
    <div>
      <h2>Road Trip Unbalanced Butterfly Scanner</h2>
      <p style={{ marginBottom: '0.75rem' }}>
        This scanner builds the Harvey/Nunamaker road-trip put butterfly: buy one upper put,
        sell two body puts, and buy one lower put at the same expiration. The default five-unit
        position is therefore <strong>5/−10/5</strong>. It looks 70–85 days out, places the upper
        long about 1.25% behind the market, and makes the lower wing wider than the upper wing.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The governing entry rule is price, not a particular delta ladder. The net debit must stay
        below 5% of initial margin, the complete position should be near delta neutral with positive
        theta, and every result reports the exact strikes, quantities, debit, margin, Greeks, close
        window, target, stop, and adjustment plan.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 1: the expiration shape
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The pictured SPY trade drawn to a true scale: buy 5 × $738 puts, sell 10 × $723, buy 5 × $702,
        for a $120 debit against $3,120 of initial margin.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 300" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Road trip butterfly expiration payoff showing a 7380 dollar peak at the 723 body strike, breakevens at 708.24 and 737.76, and a 3120 dollar loss flat below the 702 lower long">
          <line x1="50" y1="120" x2="700" y2="120" stroke="var(--border)" strokeWidth="1" />
          <text x="700" y="292" textAnchor="end" fill="var(--text-dim)" fontSize="11">SPY price at expiration →</text>

          {[[150, '$702'], [360, '$723'], [510, '$738']].map(([x, label]) => (
            <g key={label}>
              <line x1={x} y1="40" x2={x} y2="268" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
              <text x={x} y="280" textAnchor="middle" fill="var(--text-dim)" fontSize="10">{label}</text>
            </g>
          ))}

          <polyline points="60,192 150,192 212,120 360,45 508,118 512,127 680,127"
            fill="none" stroke="var(--accent-bright)" strokeWidth="2.5" strokeLinejoin="round" />

          <circle cx="212" cy="120" r="4" fill="var(--amber)" />
          <circle cx="508" cy="120" r="4" fill="var(--amber)" />
          <circle cx="360" cy="45" r="4.5" fill="var(--pos)" />

          <text x="360" y="36" textAnchor="middle" fill="var(--pos)" fontSize="11.5" fontWeight="700">Max profit +$7,380 at the body</text>
          <text x="212" y="138" textAnchor="middle" fill="var(--amber)" fontSize="10">BE $708.24</text>
          <text x="540" y="112" textAnchor="middle" fill="var(--amber)" fontSize="10">BE $737.76</text>
          <text x="100" y="182" textAnchor="middle" fill="var(--neg)" fontSize="11.5" fontWeight="700">−$3,120</text>
          <text x="100" y="208" textAnchor="middle" fill="var(--text-dim)" fontSize="10">the broken-wing flat</text>
          <text x="612" y="145" textAnchor="middle" fill="var(--text-dim)" fontSize="10">upper line −$120 (the debit)</text>
        </svg>
        <p style={captionStyle}>
          The lower wing (21 points) is wider than the upper (15), which is what creates the loss flat on the left
          rather than a symmetric tent. <strong>Initial margin is that broken-wing risk</strong> &mdash; the width
          difference times 100 times the quantity, plus the debit &mdash; and the 5% debit-to-margin rule is measured
          against it: $120 on $3,120 is 3.8%.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 2: why you never see that shape
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        This is the idea the whole strategy turns on, and the reason the headline probability is not the expiration
        number. The sharp tent above only exists on the final day. For the months you actually hold the trade, the
        profit zone is a broad rounded hill covering a far wider price range &mdash; and the plan is to leave well
        before the two converge.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 280" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Comparison of the narrow sharp expiration tent against the broad rounded pre-expiration profit curve, with the preferred close window marked between halfway and two-thirds through the trade">
          <line x1="50" y1="180" x2="700" y2="180" stroke="var(--border)" strokeWidth="1" />
          <text x="700" y="272" textAnchor="end" fill="var(--text-dim)" fontSize="11">underlying price →</text>

          <polyline points="60,215 150,215 212,180 360,70 508,178 512,183 680,183"
            fill="none" stroke="var(--text-dim)" strokeWidth="2" strokeDasharray="5 4" strokeLinejoin="round" />
          <path d="M60 210 C 170 205, 200 160, 290 145 S 430 140, 520 158 C 590 170, 630 178, 680 180"
            fill="none" stroke="var(--accent-bright)" strokeWidth="2.5" />

          <text x="360" y="60" textAnchor="middle" fill="var(--text-dim)" fontSize="11">expiration: narrow and sharp</text>
          <text x="300" y="130" textAnchor="middle" fill="var(--accent-bright)" fontSize="11.5" fontWeight="700">two-thirds through: broad and rounded</text>

          <rect x="212" y="196" width="296" height="26" rx="4" fill="var(--pos)" opacity="0.14" />
          <text x="360" y="213" textAnchor="middle" fill="var(--pos)" fontSize="11" fontWeight="700">the wide zone you are actually trading</text>

          <g transform="translate(0, 238)">
            <line x1="60" y1="0" x2="680" y2="0" stroke="var(--border)" strokeWidth="1.5" />
            <rect x="370" y="-9" width="145" height="18" rx="3" fill="var(--pos)" opacity="0.22" stroke="var(--pos)" strokeWidth="1" />
            <text x="442" y="4" textAnchor="middle" fill="var(--pos)" fontSize="10" fontWeight="700">close window</text>
            <text x="62" y="22" fill="var(--text-dim)" fontSize="10">entry</text>
            <text x="200" y="22" textAnchor="middle" fill="var(--text-dim)" fontSize="10">hands off 21–30 days</text>
            <text x="600" y="22" textAnchor="middle" fill="var(--amber)" fontSize="10">15–20 DTE backstop</text>
            <text x="680" y="4" textAnchor="end" fill="var(--text-dim)" fontSize="10">expiry</text>
          </g>
        </svg>
        <p style={captionStyle}>
          This is why the pictured example reads <strong>88.4% success at halfway and 86.6% at two-thirds</strong> while
          the unadjusted expiration tent is only <strong>19.7%</strong>. Those numbers are not in conflict &mdash; they
          answer different questions, and only one of them describes the trade as planned. The 15&ndash;20 DTE date is
          the latest planned exit, not the target.
        </p>
      </div>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/road-trip-butterfly-scanner/01-scanner-overview.png"
          alt="Road Trip Butterfly Scanner settings and ranked IWM QQQ and SPY results with structure, debit-to-margin, Greeks, two-thirds value, plan, and status"
          style={screenshotStyle}
        />
        <p style={captionStyle}>
          Start with the article defaults, then run the scan. A green <strong>Entry ready</strong>
          row fits the structure and price gates; expand it before acting. Live strikes and dollar
          values change with the option chain, so the pictured SPY trade is an example, not a fixed recommendation.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Reading the probability cards
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The headline probability is the <strong>two-thirds close</strong>, not expiration. The two
        checkpoints bracket the preferred close window: halfway through the trade and two-thirds
        through it. At each checkpoint all three option legs are repriced with their current implied
        volatilities held constant, creating the broad rounded T+0 profit zone that exists before the
        sharp expiration tent forms.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Success:</strong> positive modeled closing P/L plus the rally region above the upper long, where the planned reverse Harvey is continued until the right side is at least flat.</li>
        <li><strong>Failure:</strong> the exact complementary downside loss region. Success and failure always total 100% at the same checkpoint.</li>
        <li><strong>Unadjusted expiration tent:</strong> shown separately as context. It is deliberately not the headline because the strategy is managed and normally closed earlier.</li>
        <li><strong>Model limitation:</strong> these are theoretical price-distribution estimates, not historical win rates or guarantees. A volatility, skew, fill, or gap change can alter the real outcome.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/road-trip-butterfly-scanner/02-probability-cards.png"
          alt="Expanded SPY Road Trip result showing 88.4 percent managed success at halfway and 86.6 percent at two-thirds, with exact complementary failure probabilities"
          style={screenshotStyle}
        />
        <p style={captionStyle}>
          In the pictured SPY example, managed success is 88.4% at halfway and 86.6% at
          two-thirds. The unadjusted expiration tent is only 19.7%; that lower number answers a
          different question because it ignores both the earlier close and the reverse-Harvey rally management.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Entry math and the close plan
      </h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Debit ÷ initial margin:</strong> must remain below 5%. Initial margin is the broken-wing downside risk—lower-wing width minus upper-wing width, times 100 and the upper-long quantity—plus the debit paid.</li>
        <li><strong>Hands-off window:</strong> leave the trade alone for the first 21–30 days so theta can work.</li>
        <li><strong>Preferred close window:</strong> manage the exit from halfway through two-thirds through the trade, while the time-value profit zone remains broad.</li>
        <li><strong>Article exit backstop:</strong> the 15–20 DTE date is the latest planned exit, not the probability headline or the start of the preferred close window.</li>
        <li><strong>Profit and stop:</strong> the article uses a 7%–15% management band on utilized capital as an editable exit input, not an expected return. It also uses a 4%–5% loss limit, well before the expiration maximum loss.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Pre-planned adjustments
      </h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Reverse Harvey on a rally:</strong> sell the upper long and buy the next lower strike toward the body for a credit. Repeat only as needed to lift the right-side expiration line to flat or slightly profitable. Reprice the complete position after every roll.</li>
        <li><strong>Downside trigger:</strong> place the planned conditional near the body, where the curve turns back down, rather than improvising after the decline.</li>
        <li><strong>Put debit-spread hedge:</strong> buy the higher strike and sell the lower strike. The screen prices one current-chain example and shows the planned 50%–75% hedge close; actual size and execution still require judgment.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/road-trip-butterfly-scanner/03-management-adjustments.png"
          alt="Road Trip SPY result showing debit and margin checks, halfway and two-thirds close values, article backstop, reverse Harvey roll, and downside put-spread hedge"
          style={screenshotStyle}
        />
        <p style={captionStyle}>
          The example paid a $120 debit on $3,120 of initial margin, modeled +$256 unchanged at
          halfway and +$419 at two-thirds, and priced one $738-to-$737 reverse Harvey roll that
          would lift the upper line from −$120 to +$25 before costs.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Confirming the payoff in Strategy Lab
      </h3>
      <p style={{ marginBottom: '1rem' }}>
        Click <strong>Risk graph</strong> to load the exact strikes, quantities, entry prices, and
        per-leg implied volatilities into Strategy Lab. The cyan expiration line should show the
        broken-wing tent and lower loss flat; the purple pre-expiration curve should show the wider,
        rounded time-value zone. Confirm that Strategy Lab agrees with the scanner before using any
        target or stop. For the pictured 738/723/702 SPY example, the exact expiration breakevens are
        $708.24 and $737.76, maximum profit is $7,380 at the body, and maximum loss is $3,120 below
        the lower long.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/road-trip-butterfly-scanner/04-risk-graph.png"
          alt="Strategy Lab risk graph for the 738 723 702 SPY Road Trip butterfly showing the rounded current curve, expiration tent, and exact 708.24 and 737.76 breakevens"
          style={screenshotStyle}
        />
        <p style={captionStyle}>
          The graph makes the timing distinction visible: the expiration payoff is narrow and sharp,
          while the earlier model curve spreads positive time value across a much wider price range.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Suggested workflow
      </h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Scan liquid index ETFs with the article defaults and confirm the selected expiration is inside 70–85 DTE.</li>
        <li>Reject any row above the 5% debit-to-margin ceiling or outside the selected net-delta, theta, liquidity, and wing-ratio gates.</li>
        <li>Expand the row and compare halfway and two-thirds success, unchanged P/L, targets, stop, close window, and both adjustments.</li>
        <li>Open the risk graph and reconcile the entry debit, breakevens, maximum profit, maximum loss, strikes, quantities, and expiration.</li>
        <li>Verify a live multi-leg quote at the broker. Use the planned stop and schedule; do not substitute the displayed model for executable prices.</li>
      </ol>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        <strong>Trade at your own risk.</strong> The reverse Harvey prevents the modeled upside line
        from remaining a loss only when the required rolls are available and executed as planned.
        Slippage, volatility and skew changes, gaps, assignment, commissions, liquidity, and delayed
        execution can all produce a different result. Size from the full expiration maximum loss.
      </div>
    </div>
  )
}

export function DoubleHedgePutButterflyScannerHelp() {
  const captionStyle = {
    margin: '0.45rem 0 0',
    color: 'var(--text-muted)',
    fontSize: '0.82rem',
  }

  const figureStyle = {
    background: 'var(--surface-sunken)',
    border: '1px solid var(--border)',
    borderRadius: '6px',
    padding: '0.75rem',
    marginBottom: '1.5rem',
  }

  return (
    <div>
      <h2>Double-Hedge Put Butterfly Scanner</h2>
      <p style={{ marginBottom: '0.75rem' }}>
        This screen adapts a March 2021 SPX trade plan to liquid index ETFs. One tranche is a
        single-expiration put butterfly with a <strong>doubled lower wing</strong>: buy 4 puts near
        25 delta, sell 8 puts near 15 delta, and buy 8 puts near 2.5 delta. The default order is
        therefore <strong>4/−8/+8</strong>, roughly 200 days out, on a standard monthly expiration.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The extra 4 lower puts are the &ldquo;double hedge.&rdquo; They are what separates this from
        the ordinary broken-wing butterfly on the Unbalanced Butterfly screen, and they change the
        shape of the trade in a way that is worth seeing before you touch any control.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 1: the shape you are buying
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Every number on this screen describes one of the four regions below. The diagram is the
        expiration payoff of a real scanned SPY tranche &mdash; buy 4 × 705 puts, sell 8 × 640 puts,
        buy 8 × 290 puts &mdash; drawn with a compressed vertical scale so the deep valley and the
        small profits are visible together.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 320" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Expiration payoff of a 4 by minus 8 by plus 8 double-hedge put butterfly, showing the crash tail at zero, the deep valley at the lower strike, the tall body tent, and the near-flat upper line">
          <line x1="50" y1="215" x2="700" y2="215" stroke="var(--border)" strokeWidth="1" />
          <text x="700" y="233" textAnchor="end" fill="var(--text-dim)" fontSize="11">Underlying price at expiration →</text>
          <text x="52" y="30" fill="var(--text-dim)" fontSize="11">P/L (compressed scale)</text>

          <line x1="300" y1="45" x2="300" y2="285" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
          <line x1="590" y1="45" x2="590" y2="285" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
          <line x1="644" y1="45" x2="644" y2="285" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />

          <polyline
            points="60,197 65,215 300,278 536,215 590,55 644,208 695,208"
            fill="none" stroke="var(--accent-bright)" strokeWidth="2.5"
            strokeLinejoin="round" strokeLinecap="round"
          />

          <circle cx="60" cy="197" r="4" fill="var(--pos)" />
          <circle cx="300" cy="278" r="4" fill="var(--neg)" />
          <circle cx="590" cy="55" r="4" fill="var(--pos)" />
          <circle cx="644" cy="208" r="4" fill="var(--amber)" />

          <text x="66" y="188" fill="var(--pos)" fontSize="11.5" fontWeight="700">Crash tail +$2,182</text>
          <text x="66" y="174" fill="var(--text-muted)" fontSize="10.5">8 lower puts recover</text>

          <text x="300" y="298" textAnchor="middle" fill="var(--neg)" fontSize="11.5" fontWeight="700">Valley −$113,818 at 290</text>
          <text x="300" y="60" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">lower long</text>

          <text x="590" y="45" textAnchor="middle" fill="var(--pos)" fontSize="11.5" fontWeight="700">Body peak +$26,182 at 640</text>
          <text x="590" y="298" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">body short</text>

          <text x="695" y="200" textAnchor="end" fill="var(--amber)" fontSize="11.5" fontWeight="700">Upper line +$182</text>
          <text x="644" y="298" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">upper long 705</text>

          <text x="536" y="207" textAnchor="middle" fill="var(--accent)" fontSize="10.5">breakeven 574.54</text>
          <text x="86" y="228" textAnchor="middle" fill="var(--accent)" fontSize="10.5">breakeven 5.45</text>
        </svg>
        <p style={captionStyle}>
          Four regions, left to right: a <strong>crash tail</strong> that turns profitable again only
          in a near-total collapse, a <strong>valley</strong> that is the real maximum loss, a
          <strong> tent</strong> that pays most at the body strike, and a nearly flat
          <strong> upper line</strong> where the market simply stays up. Sloped segments all move at
          the same $400 per index point, because the net contract count is 4 everywhere.
        </p>
      </div>
      <p style={{ marginBottom: '1rem' }}>
        Read the two profit regions honestly. The tent is the trade. The crash tail is insurance whose
        breakeven, in this SPY example, sits at $5.45 &mdash; SPY would have to fall 99% for the doubled
        hedge to pay. What the extra puts really buy you is a <em>less steep</em> loss on the way down
        and a much better mark in a fast selloff, which is exactly what the T+0 stress numbers measure.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 2: the scanner and its two gates
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The screen has two filter panels stacked above the results, and they do very different jobs.
        The top panel is everything the scanner can compute from the option chain. The bottom panel is
        everything the scanner <em>cannot</em> know and you must tell it.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 240" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Diagram showing computed structural gates and manually entered monitor gates both feeding the entry ready status">
          <rect x="20" y="20" width="270" height="130" rx="6" fill="var(--surface-inset)" stroke="var(--pos)" strokeWidth="1.5" />
          <text x="36" y="44" fill="var(--pos)" fontSize="13" fontWeight="700">Panel 1 — computed</text>
          <text x="36" y="66" fill="var(--text-muted)" fontSize="11.5">Strikes, deltas, wing ratio</text>
          <text x="36" y="86" fill="var(--text-muted)" fontSize="11.5">Tranche delta inside bias band</text>
          <text x="36" y="106" fill="var(--text-muted)" fontSize="11.5">ATM theta ≥ minimum</text>
          <text x="36" y="126" fill="var(--text-muted)" fontSize="11.5">T+0 at −20% ≥ floor</text>
          <text x="36" y="144" fill="var(--text-dim)" fontSize="10.5">→ Structure matched</text>

          <rect x="20" y="165" width="270" height="60" rx="6" fill="var(--surface-inset)" stroke="var(--amber)" strokeWidth="1.5" />
          <text x="36" y="188" fill="var(--amber)" fontSize="13" fontWeight="700">Panel 2 — you supply</text>
          <text x="36" y="208" fill="var(--text-muted)" fontSize="11.5">3 monitors · warning count · all-clear</text>
          <text x="36" y="222" fill="var(--text-dim)" fontSize="10.5">→ Entry monitors ready</text>

          <path d="M290 90 L 360 110 L 360 130 L 430 130" fill="none" stroke="var(--border)" strokeWidth="1.5" />
          <path d="M290 195 L 360 175 L 360 155 L 430 155" fill="none" stroke="var(--border)" strokeWidth="1.5" />

          <rect x="430" y="105" width="260" height="76" rx="6" fill="var(--surface-inset)" stroke="var(--accent-bright)" strokeWidth="1.5" />
          <text x="450" y="132" fill="var(--accent-bright)" fontSize="13" fontWeight="700">Entry ready</text>
          <text x="450" y="154" fill="var(--text-muted)" fontSize="11.5">Both gates clean, campaign has room</text>
          <text x="450" y="172" fill="var(--text-dim)" fontSize="10.5">Anything missing → &quot;Needs review&quot;</text>
        </svg>
        <p style={captionStyle}>
          A row can be a perfect <strong>Structure matched</strong> and still say
          <strong> Needs review</strong>, and on a fresh install it always will &mdash; the three
          monitors default to <em>Unconfirmed</em>. That is deliberate, not a bug.
        </p>
      </div>

      <HelpScreenshot
        src="./help-screenshots/double-hedge-put-butterfly-scanner/01-scanner-overview.png"
        alt="Double-Hedge Put Butterfly Scanner showing the structure panel, the monitor and campaign panel, and ranked SPY QQQ and IWM results with structure, net delta, theta, T plus zero stress, upper line, and expiration geometry"
        caption={<>
          The live screen. Top panel sets the structure, bottom panel carries the monitors, campaign
          capital, and the <strong>Run scan</strong> button. Strikes and dollar values move with the
          option chain, so every figure pictured here is an example, not a recommendation.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Setting up the scan, control by control
      </h3>
      <p style={{ marginBottom: '0.5rem' }}>Top panel &mdash; the structure:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Tickers:</strong> liquid index ETFs. SPY, QQQ, and IWM are the defaults; they stand in for the original SPX plan without matching its notional size. Up to 20 tickers are scanned.</li>
        <li><strong>STFS market bias:</strong> picks the allowed tranche delta band &mdash; bearish −3 to −1, neutral −1 to +1, bullish +1 to +3 share equivalents. The scanner shifts the <em>lower</em> strike to hit the band, which is why the lower long is not always exactly 2.5 delta.</li>
        <li><strong>Target / Minimum / Maximum DTE:</strong> 200 / 160 / 230 by default. It starts at the standard monthly nearest the target and walks the rest of the window only if the first one yields nothing. Weeklies are excluded.</li>
        <li><strong>Upper-long qty:</strong> scales the whole 1/−2/+2 ratio. Changing 4 to 8 gives 8/−16/+16 <em>and</em> automatically rescales the theta minimum, T+0 floor, upper-line tolerance, and capital per tranche. Do not rescale those by hand.</li>
        <li><strong>Leg Δ tolerance:</strong> how far each leg may sit from 25 / 15 / 2.5 delta. Default 0.02. Widen it when a chain has coarse strikes; every widening is a real drift from the documented structure.</li>
        <li><strong>Min lower-wing ratio:</strong> forces the body-to-lower distance to exceed the upper-to-body distance. Default 1.05. This is what makes it a broken wing rather than a symmetric butterfly.</li>
        <li><strong>Minimum leg OI:</strong> open-interest floor on each of the three strikes. Leave at 0 for a first look, then raise it before you would actually route the order &mdash; a 2.5-delta long-dated put can be very thin.</li>
      </ul>
      <p style={{ marginBottom: '0.5rem' }}>Top panel &mdash; the three entry gates:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Minimum theta</strong> (default +$10/day per base tranche): the trade has to be paid to wait. A structure below this is rejected as a structural miss.</li>
        <li><strong>Minimum T+0 −20%</strong> (default −$10,000): reprice every leg for an immediate 20% drop, keeping each leg&rsquo;s current implied volatility fixed. This is the stress test the doubled hedge exists to pass.</li>
        <li><strong>UEL tolerance</strong> (default $250): how close the upper expiration line must sit to $0. A large positive upper line usually means you were paid a credit and the market simply going nowhere is a small win; a large negative one means a rally costs money.</li>
      </ul>
      <p style={{ marginBottom: '0.5rem' }}>Bottom panel &mdash; what only you can answer:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Structure-price, Concavity, and Skew monitors:</strong> the original plan reads these as changes against their own recent histories. One chain snapshot cannot reconstruct a history, so the scanner refuses to guess and asks you to set Favorable, Unfavorable, or Unconfirmed yourself.</li>
        <li><strong>Warning signals (0&ndash;5):</strong> your count from OBV, ATR, STFS, Force Index, and the term-structure monitor. At <strong>4 or 5 the scanner blocks a new tranche</strong> outright.</li>
        <li><strong>Awaiting 8/34 all-clear:</strong> after a 4- or 5-warning event, leave this checked until a bullish 8/34 EMA crossover prints on the 30-minute chart.</li>
        <li><strong>Campaign capital / Capital per tranche / Open tranches:</strong> $150,000 ÷ $12,500 allows at most 12 open tranches. When capacity is full, every row drops to Needs review no matter how good the structure is.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        The screen still measures today&rsquo;s <strong>body richness</strong> (body mid versus a straight
        line between the two long strikes) and today&rsquo;s <strong>put-skew slope</strong> in IV points,
        and shows them beside the monitors. They are transparent cross-sectional context, offered
        precisely so they cannot be mistaken for the historical monitors.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 3: reading a result row
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Rows sort worst-status-last, so entry-ready structures float to the top. Click any row to
        expand it. Every column heading with an arrow is sortable.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>4/−8/+8 structure:</strong> the three strikes and quantities, green for buys and red for the short body.</li>
        <li><strong>Wing widths:</strong> upper width / lower width, plus the ratio. A 5.38× lower wing means the downside leg is more than five times as wide as the front wing.</li>
        <li><strong>Net delta:</strong> the complete tranche in share equivalents, with the selected bias band underneath. Green means inside the band.</li>
        <li><strong>Theta and T+0 −20%:</strong> the two hard gates, each printed with the floor you set.</li>
        <li><strong>Upper line:</strong> dollars, target near $0.</li>
        <li><strong>Expiration geometry:</strong> peak, valley, and crash tail &mdash; the same three landmarks as the diagram above.</li>
        <li><strong>Entry readiness:</strong> Entry ready or Needs review on top, <em>Structure matched</em> or <em>near_match</em> underneath, warning count last. Always read both lines; they fail independently.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/double-hedge-put-butterfly-scanner/02-entry-trio.png"
        alt="Expanded Double-Hedge result showing the probability cards and the entry trio metrics for tranche delta, ATM theta, T plus zero after a twenty percent and fifteen percent decline, and the upper expiration line"
        caption={<>
          Expanding a row leads with the probability cards, then the entry trio. Success counts both
          the tent and the recovered crash tail; failure is the exact complement, so the pair always
          sums to 100% at the same checkpoint. These are model estimates from a price distribution,
          not historical win rates.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Geometry, monitors, and the campaign panel
      </h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Expiration geometry card:</strong> upper flat, body peak, lower-strike valley, crash tail at $0, and both breakevens. The valley is the number to size from &mdash; in the pictured SPY tranche it is −$113,818, more than nine times the $12,500 of planned capital.</li>
        <li><strong>Roll-down / roll-up reviews:</strong> printed as prices, roughly 2% and 14% above the upper long. They are calendar-free reminders to look, not automatic orders.</li>
        <li><strong>Campaign card:</strong> the presentation's planned-capital, management-loss, holding-period, and learning-reserve figures, plus tranche capacity and the LPTA put count. These are document context, not expected profits. Dollar figures scale with Upper-long qty.</li>
        <li><strong>LPTA context:</strong> at 4 warnings the plan calls for one roughly 30-DTE, 2-delta long put per three <em>already open</em> tranches; at 5 warnings, two. It hedges the campaign you have, and is not part of this entry order.</li>
        <li><strong>Theta references:</strong> the 120× and 71× appendix figures are shown as context. The source plan preferred conservative tiered fixed targets, so do not treat them as exits.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/double-hedge-put-butterfly-scanner/03-geometry-campaign.png"
        alt="Double-Hedge expanded row showing the expiration geometry landmarks, the monitor confirmation states with body richness and put skew context, and the campaign sizing and LPTA card"
        caption={<>
          The monitor card shows why a clean structure still reads Needs review: three
          <em> Unconfirmed</em> states. Set them only after you have actually checked the signals.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Confirming it in Strategy Lab
      </h3>
      <p style={{ marginBottom: '1rem' }}>
        The <strong>Risk graph</strong> button at the bottom of the expanded row loads the exact
        strikes, quantities, entry prices, and per-leg implied volatilities into Strategy Lab.
        Reconcile the breakevens, peak, and valley against the scanner before trusting either. The
        expiration line should show the sharp tent and the long descent into the lower strike; the
        pre-expiration curve is much rounder and is where the trade actually lives for its first months.
      </p>
      <HelpScreenshot
        src="./help-screenshots/double-hedge-put-butterfly-scanner/04-risk-graph.png"
        alt="Strategy Lab risk graph of the scanned double-hedge put butterfly showing the expiration tent, the descent to the lower strike valley, and the rounded pre-expiration curve"
        caption={<>
          Strategy Lab is the reconciliation step. If the two screens disagree on a breakeven or a
          maximum loss, stop and find out why before routing anything.
        </>}
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Suggested workflow
      </h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Leave the defaults alone on the first run. Enter your tickers, pick the bias that matches your read, and click <strong>Run scan</strong>.</li>
        <li>Check the stats line: tickers scanned, monthly expirations priced, structural matches, entry ready. Structural matches are the number worth reading.</li>
        <li>Ignore <em>Entry readiness</em> for a moment and sort by <strong>Net delta</strong>, then confirm theta and T+0 −20% clear your floors on the rows that interest you.</li>
        <li>Expand the best row. Read the valley first, then the probability cards, then the entry trio.</li>
        <li>Now go do the outside work: check the three monitors and count your warning signals. Come back, set them in the bottom panel, and re-run. Only then does Entry ready mean anything.</li>
        <li>Open the risk graph and reconcile strikes, quantities, breakevens, peak, and valley.</li>
        <li>Price the four-leg complex order live at the broker and confirm the −15% and −20% buying-power scenarios there. Portfolio margin uses broker models and your whole account; the T+0 marks here do not.</li>
      </ol>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        <strong>Trade at your own risk.</strong> Size this from the expiration valley, not from the
        planned $2,500 management loss &mdash; the two differ by more than an order of magnitude. The
        T+0 marks hold each leg&rsquo;s current implied volatility constant, which a real crash will not
        do; a volatility or skew shift, a gap, thin 2.5-delta strikes, early assignment on the short
        body, or slippage across four legs can all produce a materially different result. Outside
        market hours the option feed can blank bid/ask, and any row built from last-trade estimates
        is labelled as such &mdash; re-run during regular hours before acting on it.
      </div>
    </div>
  )
}

export function UnbalancedButterflyScannerHelp() {
  const screenshotStyle = {
    maxWidth: '100%',
    height: 'auto',
    borderRadius: '4px',
    border: '1px solid var(--p-333)',
  }

  const captionStyle = {
    margin: '0.45rem 0 0',
    color: 'var(--text-muted)',
    fontSize: '0.82rem',
  }

  const figureStyle = {
    background: 'var(--surface-sunken)',
    border: '1px solid var(--border)',
    borderRadius: '6px',
    padding: '0.75rem',
    marginBottom: '1.5rem',
  }

  return (
    <div>
      <h2>Unbalanced Butterfly Scanner</h2>
      <p style={{ marginBottom: '1rem' }}>
        This scanner builds the long-dated put broken-wing butterfly from a 4/−8/4 base
        tranche: buy upper puts, sell twice as many body puts, and buy the same number of
        lower puts at one expiration. The lower wing is wider than the front wing. The
        scanner can start with either a 20- or 25-delta upper long, keeps the body near
        15 delta, and searches the lower long and adjacent listed strikes for the selected
        bearish, neutral, or bullish complete-position delta.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 1: what the broken wing buys
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A real scanned SPY result at $747.03, 167 days out: buy 4 &times; $685 puts, sell 8 &times; $650, buy
        4 &times; $590. The upper wing is 35 points and the lower is 60 &mdash; a 1.71&times; ratio &mdash; and the
        whole structure was entered for a $6 debit.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 300" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Unbalanced butterfly payoff showing a near-zero upper flat above 685, a 13994 dollar peak at the 650 body, a breakeven near 615, and a 10006 dollar loss flat below the 590 lower long">
          <line x1="50" y1="120" x2="700" y2="120" stroke="var(--border)" strokeWidth="1" />
          <text x="700" y="292" textAnchor="end" fill="var(--text-dim)" fontSize="11">SPY price at expiration →</text>

          {[[130, '$590'], [400, '$650'], [558, '$685']].map(([x, label]) => (
            <g key={label}>
              <line x1={x} y1="38" x2={x} y2="266" stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
              <text x={x} y="278" textAnchor="middle" fill="var(--text-dim)" fontSize="10">{label}</text>
            </g>
          ))}
          <line x1="656" y1="70" x2="656" y2="266" stroke="var(--accent)" strokeDasharray="2 4" strokeWidth="1" />
          <text x="656" y="64" textAnchor="middle" fill="var(--accent)" fontSize="10.5">today $747</text>

          <polyline points="60,230 130,230 243,120 400,44 556,119 560,121 680,121"
            fill="none" stroke="var(--accent-bright)" strokeWidth="2.5" strokeLinejoin="round" />

          <circle cx="243" cy="120" r="4" fill="var(--amber)" />
          <circle cx="400" cy="44" r="4.5" fill="var(--pos)" />

          <text x="400" y="35" textAnchor="middle" fill="var(--pos)" fontSize="11.5" fontWeight="700">Body peak +$13,994</text>
          <text x="243" y="138" textAnchor="middle" fill="var(--amber)" fontSize="10">breakeven ≈ $615</text>
          <text x="95" y="220" textAnchor="middle" fill="var(--neg)" fontSize="11.5" fontWeight="700">−$10,006</text>
          <text x="95" y="246" textAnchor="middle" fill="var(--text-dim)" fontSize="10">lower flat — it stays flat</text>

          <rect x="498" y="140" width="190" height="50" rx="4" fill="var(--surface-inset)" stroke="var(--pos)" strokeWidth="1.5" />
          <text x="593" y="158" textAnchor="middle" fill="var(--pos)" fontSize="11" fontWeight="700">Upper flat −$6</text>
          <text x="593" y="174" textAnchor="middle" fill="var(--text-muted)" fontSize="10">the market staying up costs</text>
          <text x="593" y="186" textAnchor="middle" fill="var(--text-muted)" fontSize="10">essentially nothing</text>
        </svg>
        <p style={captionStyle}>
          The broken wing is what pushes the upper expiration line to roughly $0. A symmetric butterfly is bought for a
          real debit, so a market that simply stays up loses it; widening the lower wing sells enough extra premium to
          pay for the structure. You buy that with a much deeper loss on the far downside &mdash; and here the lower
          flat really is <em>flat</em>, because the 4 lower longs exactly balance the remaining short exposure below $590.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Picture 2: the same shape with the wing doubled
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        This is the one structural difference between this screen and the Double-Hedge Put Butterfly Scanner, and it is
        worth seeing side by side. Both sell 8 body puts. The only change is how many lower puts are bought.
      </p>
      <div style={figureStyle}>
        <svg viewBox="0 0 720 250" role="img" style={{ width: '100%', height: 'auto' }}
          aria-label="Side by side comparison: the 4 by minus 8 by 4 butterfly whose downside loss stays flat, against the 4 by minus 8 by plus 8 double hedge whose downside turns back up into a recovering crash tail">
          {[
            {
              x: 0, title: '4 / −8 / +4', sub: 'this screen', color: 'var(--accent-bright)',
              path: 'M35 175 L 90 175 L 150 120 L 215 55 L 285 118 L 330 118',
              note: 'the downside loss is a flat — it stops',
              note2: 'falling, but it never comes back',
            },
            {
              x: 360, title: '4 / −8 / +8', sub: 'Double-Hedge screen', color: 'var(--teal)',
              path: 'M35 128 L 90 175 L 150 120 L 215 55 L 285 118 L 330 118',
              note: 'the extra 4 puts turn that flat into a',
              note2: 'recovering crash tail',
            },
          ].map(panel => (
            <g key={panel.title} transform={`translate(${panel.x}, 0)`}>
              <rect x="15" y="16" width="330" height="215" rx="6" fill="var(--surface-inset)" stroke={panel.color} strokeWidth="1.5" />
              <text x="180" y="38" textAnchor="middle" fill={panel.color} fontSize="13" fontWeight="700">{panel.title}</text>
              <text x="180" y="54" textAnchor="middle" fill="var(--text-dim)" fontSize="10.5">{panel.sub}</text>
              <line x1="30" y1="118" x2="335" y2="118" stroke="var(--border)" strokeWidth="1" />
              <path d={panel.path} fill="none" stroke={panel.color} strokeWidth="2.5" strokeLinejoin="round" />
              <text x="180" y="200" textAnchor="middle" fill="var(--text-muted)" fontSize="10">{panel.note}</text>
              <text x="180" y="214" textAnchor="middle" fill="var(--text-muted)" fontSize="10">{panel.note2}</text>
            </g>
          ))}
        </svg>
        <p style={captionStyle}>
          Neither is better &mdash; they are different trades. The doubled hedge costs more premium and pulls the
          structure&rsquo;s delta around, which is why that screen has to balance the lower strike into a bias band. The
          version here is cheaper and simpler, and accepts that a genuine collapse is where the money goes.
        </p>
      </div>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/unbalanced-butterfly-scanner/01-scanner-overview.png"
          alt="Unbalanced Butterfly Scanner controls and ranked near-match results using the four-contract base tranche"
          style={screenshotStyle}
        />
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          The scanner starts with the monthly expiration nearest the target DTE and continues through
          the allowed monthly window when needed. Exact matches satisfy every enabled constraint; near
          matches show the closest listed construction and explain which target or quote check was missed.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Scaling the complete structure
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Changing <strong>Tranche long qty</strong> preserves the 1/−2/1 relationship. For example,
        increasing it from 4 to 8 changes the order from 4/−8/4 to 8/−16/8. The 20- or 25-delta
        upper-long target and the approximately 15-delta body target remain per-contract strike-selection
        rules, so they do not double. The complete-position delta and theta do double for the same strikes,
        which is why the scanner scales the bearish, neutral, or bullish net-delta range, target theta,
        theta tolerance, and upper-expiration-line tolerance by the same quantity factor.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Modeled dollar outcomes also scale with the number of complete units: entry cost or credit,
        upper line, tent peak, lower flat, planned profit and loss targets, maximum profit, maximum loss,
        and planned capital all rise proportionally before commissions, slippage, or fill differences.
        Probability percentages do not mechanically double because they describe price paths rather than
        contract count.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/unbalanced-butterfly-scanner/03-quantity-scaling.png"
          alt="Unbalanced Butterfly Scanner doubled to an eight-contract long quantity with an 8 minus 16 plus 8 structure and scaled theta and delta targets"
          style={screenshotStyle}
        />
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          In this doubled example, each row uses 8/−16/8, the neutral range becomes −2 to +2,
          and the target theta becomes +$40 per day. The selected 20- and 25-delta strike rules
          remain unchanged.
        </p>
      </div>

      <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
        When live bid and ask quotes are unavailable after hours, the scanner can use recent traded
        option prices to estimate volatility, delta, and structure geometry. Those rows are clearly
        marked as <strong>near matches</strong>; their natural price and executable width remain
        unavailable. Refresh during market hours and verify a live multi-leg quote before trading.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Payoff geometry and how the tent develops
      </h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Upper expiration line:</strong> above the upper long, all three put strikes expire worthless. The result is the cumulative net debit or credit from entry and every later adjustment. The course seeks this line near $0 initially.</li>
        <li><strong>Front wing:</strong> the distance from the upper long to the double-short body. This side determines how rapidly the expiration payoff rises into the tent.</li>
        <li><strong>Body or tent peak:</strong> expiration near the double-short strike produces the largest payoff because the upper longs have intrinsic value while the body and lower longs are at or out of the money.</li>
        <li><strong>Lower wing and lower flat:</strong> the body-to-lower-long distance is deliberately wider. Below the lower long, the payoff becomes horizontal again, often at the maximum-loss result.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Before expiration the position does not have a sharp intrinsic-value triangle. Every leg still
        contains time value, so its mark-to-model P/L is a rounded, lower tent. Positive theta generally
        raises and sharpens that tent as time passes. The halfway, two-thirds, and expiration bubbles
        reprice all three strikes at the remaining DTE so the screen shows this evolution instead of
        applying the expiration diagram to every date.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The successful region is intentionally asymmetric. Price above the upper long is an untested,
        acceptable outcome even when the upper line is approximately flat. Inside the structure,
        success means the complete tranche has modeled P/L of $0 or better on that date. Failure is the
        exact complement: the downside region where the entire adjusted tranche has negative modeled
        P/L. More elapsed time can widen the tent while the probability still moves slightly in either
        direction, because the underlying distribution also has more time to spread into the downside tail.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Reading the probability cards
      </h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Success and failure:</strong> shown at the halfway review, two-thirds review, and expiration. The two values always total 100% at each date.</li>
        <li><strong>Time evolution:</strong> shows theoretical P/L if price is unchanged, at the upper long, and at the body/tent peak, plus the successful underlying range at each checkpoint.</li>
        <li><strong>Reach the structure / never touches:</strong> estimates whether price ever reaches the upper long before the relevant date, not merely where price finishes.</li>
        <li><strong>Finish below the upper long:</strong> can be smaller than the touch probability because price may test the structure and recover.</li>
        <li><strong>Body and lower-tail cards:</strong> separate touching the double-short body, finishing below it, touching the lower long, and finishing in the lower tail.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/unbalanced-butterfly-scanner/02-expanded-analysis.png"
          alt="Expanded Unbalanced Butterfly Scanner result showing success and failure probabilities, time evolution, and touch probabilities"
          style={screenshotStyle}
        />
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          Expand a row to compare success and failure as exact complements, see the rounded tent
          develop through time, and separate the chance of touching a strike from the chance of
          finishing beyond it.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Using the risk graph
      </h3>
      <p style={{ marginBottom: '1rem' }}>
        Click <strong>Risk graph</strong> on an expanded result to load the exact strikes,
        quantities, and entry estimate into Strategy Lab. Confirm the nearly flat upper line,
        the body peak, the wider lower wing, the lower breakeven, and the maximum-loss tail.
        The current-date curve shows the rounded pre-expiration tent; the expiration curve shows
        the completed intrinsic-value payoff. Move the analysis date or drag the
        <strong> Vol surface</strong> bar to test how the tent develops. The bar proportionally
        shocks every leg from its own starting IV. Open the volatility-scenario panel to steepen
        or flatten downside skew, shock the butterfly&rsquo;s expiration independently, switch between
        sticky-strike and sticky-delta price paths, and verify each leg&rsquo;s market-to-modeled IV
        reconciliation. These settings reprice the rounded pre-expiration tent; the intrinsic-value
        expiration line itself is unchanged by IV. Every plotted value remains a model estimate.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/unbalanced-butterfly-scanner/04-risk-graph.png"
          alt="Unbalanced butterfly risk graph showing the current-date curve, expiration tent, lower breakeven, strike markers, and position metrics"
          style={screenshotStyle}
        />
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          The cyan expiration line forms the broken-wing tent, while the purple current-date
          curve includes remaining time value. The metrics above the graph should agree with the
          scanner row for the same strikes, quantities, and entry estimate.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Raising the upper expiration line by narrowing the front wing
      </h3>
      <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
        <strong>This is an upside-only adjustment.</strong> It is eligible only after the underlying
        has moved <strong>up and away</strong> from the butterfly, leaving the upper long and body
        farther out of the money. Do not narrow the front wing while price is flat, falling, testing
        the upper long, or moving into the butterfly.
      </div>
      <p style={{ marginBottom: '0.75rem' }}>
        Narrowing means reducing the strike distance between the upper long and the double-short body.
        The roll must produce a <strong>net credit</strong> if its purpose is to raise the upper
        expiration line. That credit becomes part of the trade&rsquo;s cumulative cashflow. Above the
        upper long, where the puts expire worthless, the upper line rises by the net adjustment credit
        after commissions and slippage. For example, collecting $0.40 per 1/−2/1 unit across four
        units raises the upper line by $160 before costs.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        There is more than one way to reduce the front-wing width. An upper long can be rolled down
        toward the body, a body can be rolled up toward the upper long, or both front strikes can be
        repositioned. These are not equivalent. Rolling the long down usually removes put protection;
        rolling eight body contracts can have a much larger Greek and downside-payoff effect than rolling
        four upper longs. The order must therefore be modeled as the exact closing and opening legs that
        will be sent to the broker, not described only as “narrow the wing.”
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The adjustment makes the complete position more bullish. Reducing long-put exposure or adding
        higher-strike short-put exposure shifts delta in the positive direction. That is why the rally
        is a prerequisite: the trade is using distance created by the upside move to accept more bullish
        exposure. If price is already moving down, the same adjustment removes protection or adds short
        puts precisely when their delta and gamma are increasing.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The raised upper line is not free. A narrower front wing changes the tent&rsquo;s height and
        location. Depending on the legs rolled, the body peak may shrink or move, the lower wing may
        effectively become wider, the downside flat and breakeven may worsen, and maximum loss or buying
        power may rise. Positive theta can improve, but short-gamma and volatility exposure can become
        less forgiving. The roll also crosses additional bid/ask markets, so a theoretical credit that
        disappears at executable prices does not raise the real upper line.
      </p>

      <h4 style={{ color: 'var(--text-strong)', marginBottom: '0.4rem' }}>
        Adjustment decision sequence
      </h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Confirm the rally:</strong> price is higher and farther from the upper long; none of the puts is being tested and the original trade thesis remains valid.</li>
        <li><strong>Set the objective:</strong> choose a specific upper-line dollar target or allowed bullish-delta range. Do not adjust merely because a credit is available.</li>
        <li><strong>Model the exact roll:</strong> identify every closing and opening strike and quantity. Confirm that the executable order is a net credit after costs.</li>
        <li><strong>Use the smallest change:</strong> test the narrowest qualifying roll first. Large or repeated rolls can transform the original risk profile.</li>
        <li><strong>Rebuild the complete payoff:</strong> recalculate the cumulative upper line, body peak, lower flat, breakeven, maximum profit, maximum loss, and buying power.</li>
        <li><strong>Recalculate the Greeks:</strong> check total delta, theta, gamma, and vega. The new delta must remain inside the intended bullish limit rather than simply becoming “more positive.”</li>
        <li><strong>Refresh every probability:</strong> recompute success/failure at all three dates and the upper-long, body, and lower-tail touch and finish probabilities from the adjusted structure.</li>
        <li><strong>Define the reversal response:</strong> if price turns back down toward the puts, reduce or close according to the management plan. Do not keep narrowing to repair an adverse mark.</li>
      </ol>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        Raising the upper expiration line is an exchange: the trade receives current credit and becomes
        more bullish while giving up some downside capacity or tent geometry. It does not lock in profit.
        Skip the adjustment whenever the updated maximum loss, delta, liquidity, or downside probability
        falls outside the trade plan—even if the underlying has rallied.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>
        Practical workflow
      </h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Choose the complete-position quantity, then scan both 20- and 25-delta upper-long variants in the 120–240 DTE window around the 160 DTE target.</li>
        <li>Choose the desired market-bias range and compare the complete-position delta, theta, upper line, execution, and maximum loss.</li>
        <li>Expand a result to review success/failure, time-evolved tent values, reach/never-touch, and lower-tail risk.</li>
        <li>Use the risk graph and verify the exact displayed strikes and quantities before entry.</li>
        <li>At the halfway and two-thirds reviews, compare the live mark and Greeks with the original plan. An upside-only narrowing adjustment is optional, not automatic.</li>
        <li>If an adjustment is modeled, save and manage the revised structure as one complete position with its new cashflow and quantities.</li>
      </ol>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        <strong>Trade at your own risk.</strong> Probability and theoretical P/L are model estimates.
        Volatility, skew, gaps, dividends, early assignment, commissions, liquidity, and multi-leg
        execution can materially change the result. Verify the complete adjusted order and size from
        its worst credible loss.
      </div>
    </div>
  )
}
