import { HelpScreenshot } from './shared'


export function NavErosionHelp() {
  return (
    <div>
      <h2>NAV Erosion (Single Ticker)</h2>
      <p style={{ marginBottom: '1rem' }}>
        The NAV Erosion page back-tests one fund. It shows the same NAV result the Dashboard shows for that fund, worked out by
        the same code, next to a month-by-month dollar simulation with your chosen amount and reinvestment level. For the same
        dates and reference, the fund gets the same result here, on the Dashboard and in the NAV Erosion Screener.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/nav-erosion/Screenshot 2026-05-09 110511.jpg" alt="NAV Erosion analysis" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>How the result is decided</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The fund is compared with a reference (for example QQQ for a Nasdaq-100 income fund) that pays out the same cash on the
        same dates. Every completed calendar month is checked. A month is an <strong>erosion month</strong> when the reference
        was flat or up but the fund&apos;s price fell and it kept less capital than the reference after paying the same cash.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Estimated covered-call eroder</strong> — erosion months repeat, the price fell at least 1% and the fund ended at least 0.5% behind the reference over the whole period, it sells call options, and in those months it paid out more than the reference earned.</li>
        <li><strong>Losing capital vs reference</strong> — the same repeated shortfall without the covered-call conditions.</li>
        <li><strong>NAV lag — not erosion</strong> — a covered-call fund whose price trailed the reference&apos;s price by at least 1 point while the erosion check found nothing. Selling calls caps the upside and the option income is paid out as cash, so this is expected. It is never counted as NAV erosion.</li>
        <li><strong>No erosion signal</strong>, or a published-NAV status such as <strong>Capital preserved</strong> for funds with verified NAV.</li>
        <li><strong>Not applicable</strong> for stocks and money-market funds, and <strong>limited evidence</strong> when fewer than two usable months are in the dates.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Funds with published NAV (TappAlpha and NEOS funds) are also checked quarter by quarter against that NAV; a repeated
        published-NAV decline shows as <strong>Potential NAV erosion — review</strong>. The Dashboard&apos;s NAV help explains every
        rule and threshold.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Inputs</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Ticker</strong> — The ETF or fund to analyze (e.g., JEPI, QQQI, SPYI).</li>
        <li><strong>Initial Investment</strong> — Dollar amount to start with (default $10,000).</li>
        <li><strong>Reference</strong> — Leave blank to use the reference the Dashboard uses for this fund: one saved under Reference details, the Include (manual) benchmark, or the automatic one. A ticker typed here applies to this back-test only and is labelled &quot;Your benchmark for this run&quot;.</li>
        <li><strong>Start / End Date</strong> — The historical window. The check starts at the close on or before the start date.</li>
        <li><strong>Reinvestment %</strong> — Drag the slider or type a number (0–100%). At 0%, all distributions are taken as cash. At 100%, all distributions buy more shares at the month&apos;s last close.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Summary Tiles</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Reference / Reference Price Change</strong> — The reference used, how it was chosen, and its closing-price change without dividends.</li>
        <li><strong>Fund Price Change</strong> — The fund&apos;s share-price change, with distributions not added back.</li>
        <li><strong>NAV Lag</strong> — How many points the fund&apos;s price trailed the reference&apos;s price. Marked only for covered-call funds with no erosion signal; it is not erosion.</li>
        <li><strong>Capital vs Reference</strong> — How much more or less capital the fund kept than the reference would have after paying the same cash.</li>
        <li><strong>Paid Out</strong> — Distributions over the dates as a share of the starting price.</li>
        <li><strong>Erosion Months</strong> — Erosion months out of the months the reference was flat or up.</li>
        <li><strong>Strategy / Published NAV</strong> — Whether the fund sells call options, and its published NAV change when available.</li>
        <li><strong>Total Distributions, Shares Purchased, Total Reinvested, Cash Taken</strong> — The dollar simulation&apos;s cash flows.</li>
        <li><strong>Ending Shares Value / Ending Wealth / Investor Total Return</strong> — Shares value, plus cash taken, compared with the initial investment.</li>
        <li><strong>Final Shares Needed / Extra</strong> — Capital-only share gap; it excludes cash taken and is not an erosion test.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Chart and Monthly Detail</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The chart shows the fund price (blue), the reference&apos;s price scaled to the fund&apos;s starting price (orange dotted),
        the shares value (green) and the initial investment (gray dashed). The sortable monthly table adds, for each completed
        month, the reference&apos;s total return, the fund&apos;s capital versus the reference after the same cash, and whether it
        was an erosion month (&quot;paid more than earned&quot; when its payout also exceeded the reference&apos;s return).
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Enter a fund ticker and set your investment amount.</li>
        <li>Use a wide date range (several years) so the monthly check has many months to work with.</li>
        <li>Read the result box first: erosion, losing capital, NAV lag or no signal, with the fund&apos;s own numbers.</li>
        <li>Run at <strong>0% reinvestment</strong> and again at <strong>100%</strong> to see whether reinvesting covers the price decline.</li>
        <li>Find the reinvestment percentage where Shares Needed falls to zero or becomes Extra — that&apos;s the break-even DRIP rate for this fund.</li>
      </ol>
    </div>
  )
}

export function NavScreenerHelp() {
  return (
    <div>
      <h2>NAV Erosion Screener (Portfolio)</h2>
      <p style={{ marginBottom: '1rem' }}>
        The NAV Erosion Screener runs the NAV Erosion back-test on up to 80 funds at once. Each fund gets the same NAV result the
        Dashboard shows, from the same code, plus a dollar back-test with its own amount and reinvestment percentage. You can
        save and reload named backtest scenarios. When the screen opens it loads your current holdings as &quot;My Current
        Portfolio&quot;; click Run Backtest to run it.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/nav-erosion-portfolio/Screenshot 2026-05-09 112656.jpg" alt="NAV Erosion Screener portfolio backtest grid" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Building Your Backtest Grid</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Each row in the grid represents one fund. Enter the <strong>Ticker</strong>, <strong>Starting Value</strong>, and <strong>Dividends Reinvested (%)</strong> (0–100).</li>
        <li>Leave <strong>Reference</strong> blank to use the Dashboard&apos;s reference for that fund, or type a ticker to use it for this screener&apos;s runs only.</li>
        <li>Click <strong>+Add ETF</strong> to add more rows (up to 80), <strong>×</strong> to remove one, or <strong>Clear</strong> to wipe all rows.</li>
        <li>Set the global <strong>Start Date</strong> and <strong>End Date</strong> — all funds use the same date range.</li>
        <li>Click <strong>Run Backtest</strong> to analyze all rows.</li>
      </ol>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Saving and Loading Backtests</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Save List</strong> — Saves the current grid (tickers, amounts, reinvest %, references) without the date range.</li>
        <li><strong>Save Backtest…</strong> — Saves the full scenario including date range and grid under a custom name. The save form lets you overwrite an existing backtest or create a new one.</li>
        <li><strong>Saved Backtests dropdown</strong> — Load a previously saved scenario. Click <strong>Load</strong> to restore it, or <strong>Delete</strong> to remove it permanently.</li>
        <li>Older saved rows may hold the screener&apos;s previous automatic benchmark (for example SPY for a fund it did not recognize). A reference that matches that old default counts as blank, so the Dashboard&apos;s reference is used.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Summary Strip</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Strong / Weak / No NAV Erosion</strong> — The Dashboard&apos;s portfolio reading, weighting each fund by the amount entered here.</li>
        <li><strong>Erosion, Losing capital vs reference, NAV lag — not erosion, No erosion signal, Not checked</strong> — How many funds got each result, with their tickers. NAV lag is listed so it is visibly accounted for; it never counts as erosion.</li>
        <li>Total Invested, Ending Shares Value, Ending Wealth, Total Gain/Loss, and Portfolio Return %.</li>
        <li>Total Distributions, Total Reinvested, and Cash Taken, plus best/worst performer and data errors.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Results Table</h3>
      <p style={{ marginBottom: '0.75rem' }}>A sortable results table with a TOTAL footer row:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Ticker, Reference, Amount, Reinvest %</strong> — Inputs, plus the reference actually used and how it was chosen.</li>
        <li><strong>Start Price / End Price / Price Δ% / Reference Price Δ%</strong> — Share prices and price changes over the dates. Reverse splits are normalized into the same share units.</li>
        <li><strong>Total Distributions / Total Reinvested / Cash Taken</strong> — Distribution cash flow split by reinvestment choice.</li>
        <li><strong>Ending Shares Value / Ending Wealth / Gain/Loss / Total Return</strong> — Capital-only and distribution-inclusive results.</li>
        <li><strong>NAV Result</strong> — The fund&apos;s shared result, identical to the Dashboard&apos;s for the same dates and reference.</li>
        <li><strong>NAV Lag</strong> — Points the fund&apos;s price trailed the reference&apos;s price, for covered-call funds; highlighted when marked as NAV lag.</li>
        <li><strong>Capital vs Reference</strong> — Capital kept versus the reference after paying the same cash.</li>
        <li><strong>Erosion Months</strong> — Erosion months out of the months the reference was flat or up.</li>
        <li><strong>Strategy</strong> — Whether the fund sells call options, as detected or answered on the Dashboard.</li>
        <li><strong>Shares Needed / Extra To Breakeven</strong> — End-of-period capital-only share gap; informational, not an erosion test.</li>
        <li><strong>Note</strong> — Data warnings for that fund, such as a shorter price history.</li>
      </ul>
    </div>
  )
}

export function DripScoreHelp() {
  const screenshotStyle = {
    maxWidth: '100%',
    height: 'auto',
    borderRadius: '4px',
    border: '1px solid var(--p-333)',
  }

  return (
    <div>
      <h2>DRIP vs. Cash Analyzer</h2>
      <p style={{ marginBottom: '1rem' }}>
        The DRIP vs. Cash Analyzer replays each fund&apos;s actual prices and distributions
        over one common date window. It compares full reinvestment, 50% reinvestment, and
        taking every distribution as cash, then shows which choice produced the better result.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/drip-score/saved-set.png"
          alt="DRIP vs. Cash Analyzer saved set with ticker chips and Edit Tickers button"
          style={screenshotStyle}
        />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>
        Saved Sets
      </h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2', marginBottom: '1rem' }}>
        <li>Select a named set from <strong>Saved set</strong>. Its ticker chips, test settings, and latest cached results load together.</li>
        <li>Click <strong>Edit Tickers</strong> to change the set name or ticker membership. The date range and other run settings remain directly editable for quick reruns.</li>
        <li>Click <strong>Save</strong> to update the set, <strong>Save As</strong> to create a copy, or <strong>Cancel</strong> to discard changes made in edit mode.</li>
        <li>Use <strong>Delete</strong> only when you want to remove the entire saved set.</li>
      </ol>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/drip-score/edit-tickers.png"
          alt="DRIP vs. Cash Analyzer edit mode with individual ticker remove buttons"
          style={screenshotStyle}
        />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>
        Editing Tickers
      </h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Each ticker appears as a chip. Click its <strong>×</strong> to remove only that ticker.</li>
        <li>You can also type or paste symbols in the ticker editor. Commas, spaces, semicolons, and new lines are accepted; duplicates are removed automatically.</li>
        <li>The counter shows the current number of unique tickers, up to 75.</li>
        <li>The <strong>Run</strong> button stays disabled while a saved set has unsaved edits. Save or cancel first so cached results cannot be confused with a changed list.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>
        Running the Comparison
      </h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Start / End</strong> — the common historical window used for every fund.</li>
        <li><strong>Cash rate %</strong> — annual return assumed on distributions that are not reinvested.</li>
        <li><strong>Initial</strong> — the same starting investment applied to each ticker.</li>
        <li><strong>Short history</strong> — include newer funds in a separate table or exclude them entirely.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>
        Reading the Results
      </h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Large result tables get their own vertical scrollbar. The column headers stay pinned at the top, and the ticker column stays pinned while scrolling horizontally.</li>
        <li><strong>Full / 50% / No DRIP TR</strong> — total return under each distribution choice.</li>
        <li><strong>Initial Shares</strong> — the initial investment divided by the starting price.</li>
        <li><strong>100% Final Shares</strong> — Initial Shares plus every share purchased by reinvesting distributions.</li>
        <li><strong>50% Final Shares</strong> — Initial Shares plus the shares purchased by reinvesting half of each distribution.</li>
        <li><strong>100% Ending Value</strong> — 100% Final Shares multiplied by the final price. Full DRIP has no separate cash balance.</li>
        <li><strong>50% Ending Value</strong> — 50% Final Shares multiplied by the final price, plus the cash retained from the other half of distributions.</li>
        <li><strong>Initial Share Worth + Cash</strong> — Initial Shares multiplied by the final price, plus all No DRIP cash distributions and modeled cash interest.</li>
        <li><strong>DRIP Score</strong> — Full DRIP total return minus No DRIP total return. Positive means full reinvestment won for the final date.</li>
        <li><strong>Covered Yield</strong> and <strong>Coverage</strong> — compare historical distributions with total return using the same period and annualisation basis. Coverage of 1.00 or more means period total return fully supported the distribution rate. This is a performance proxy, not a tax classification of return of capital.</li>
        <li><strong>Price CAGR</strong> — annualized change in the split-adjusted market price. It is not the fund&apos;s official published NAV.</li>
        <li><strong>RE</strong> — Reinvestment Efficiency: what one dollar of distributions became under DRIP versus holding cash.</li>
        <li><strong>Win Rate</strong> — share of eligible daily closing dates where DRIP beat cash. A conflicted or unstable badge warns that the call depends heavily on timing.</li>
        <li><strong>Opportunity</strong> — ranking score combining price CAGR and covered yield.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>
        Result Colors
      </h3>
      <div style={{ marginBottom: '1rem' }}>
        <img
          src="./help-screenshots/drip-score/color-coding.png"
          alt="DRIP vs. Cash Analyzer table with green, yellow, amber, and red result cells"
          style={screenshotStyle}
        />
      </div>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Green</strong> — favorable result.</li>
        <li><strong>Yellow</strong> — borderline result near a decision threshold.</li>
        <li><strong>Amber</strong> — caution; the metric is positive or usable but incomplete or weak.</li>
        <li><strong>Red</strong> — unfavorable result.</li>
        <li>Color grading is applied to <strong>DRIP Score, Coverage, RE, Opportunity, Verdict, and Call</strong>. Exact values and labels remain authoritative.</li>
        <li><strong>Ending-value comparison:</strong> the highest of 100% Ending Value, 50% Ending Value, and Initial Share Worth + Cash is green; the lowest is red; the middle is neutral. Equal values remain neutral.</li>
        <li><strong>DRIP Score:</strong> red at −2% or worse, yellow from above −2% through +2%, and green above +2%.</li>
        <li><strong>Coverage:</strong> red below 0.50, amber from 0.50 to below 1.00, and green at 1.00 or higher.</li>
        <li><strong>RE:</strong> red at 0.98 or lower, yellow between 0.98 and 1.02, and green at 1.02 or higher.</li>
        <li><strong>Opportunity:</strong> red below 50, amber from 50 to below 65, yellow from 65 to below 80, and green at 80 or higher.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>
        Verdict Definitions
      </h3>
      <div style={{ marginBottom: '1rem' }}>
        <img
          src="./help-screenshots/drip-score/definitions.png"
          alt="Expanded DRIP vs. Cash Analyzer help showing all verdict definitions"
          style={screenshotStyle}
        />
      </div>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Compounder</strong> — yield is at least 8% and Coverage is at least 1.00. Total return fully supported the distributions.</li>
        <li><strong>Harvester</strong> — yield is at least 8% and Coverage is from 0 to below 1.00. Total return was positive, but price loss consumed part of the distributions. The name describes historical performance; it is not a tax or return-of-capital classification.</li>
        <li><strong>Liquidator</strong> — yield is at least 8% and Coverage is below 0. Total return was negative despite the distributions, indicating capital erosion over the test window.</li>
        <li><strong>Grower</strong> — yield is below 8% and Coverage is at least 1.00. Healthy return coverage, but not a high-income holding.</li>
        <li><strong>Fading</strong> — yield is below 8% and Coverage is from 0 to below 1.00. Low income with only partial return coverage.</li>
        <li><strong>Broken</strong> — yield is below 8% and Coverage is below 0. Negative total return with little income.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>
        Call and Badge Definitions
      </h3>
      <div style={{ marginBottom: '1rem' }}>
        <img
          src="./help-screenshots/drip-score/call-definitions.png"
          alt="Expanded DRIP vs. Cash Analyzer help showing DRIP, Take cash, Toss-up, and badge definitions"
          style={screenshotStyle}
        />
      </div>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>DRIP</strong> — RE is 1.02 or higher, so reinvested distributions finished at least 2% ahead of keeping them as cash.</li>
        <li><strong>Take cash</strong> — RE is 0.98 or lower, so keeping distributions as cash finished at least 2% ahead of reinvesting them.</li>
        <li><strong>Toss-up</strong> — RE is between 0.98 and 1.02. The difference is inside the 2% deadband and is too small for a directional call.</li>
        <li><strong>N/A</strong> — there was not enough meaningful distribution data to compare reinvestment with cash.</li>
        <li><strong>Conflicted</strong> — the final-date call disagrees with the majority of eligible exit dates.</li>
        <li><strong>Unstable</strong> — the win rate is near 50%, so the result depends heavily on exit timing.</li>
      </ul>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1rem' }}>
        Funds with incomplete histories are ranked separately because a partial market window is not
        comparable with funds tested over the full period.
      </div>
    </div>
  )
}

export function IncomeSimHelp() {
  return (
    <div>
      <h2>Income Simulator</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Income Simulator projects how your portfolio's dividend income will grow over time
        based on DRIP reinvestment, monthly contributions, and market scenarios. It has three modes:
        <strong> Historical</strong> (projects from actual past data), <strong>Simulate</strong>
        (forward-looking with market bias), and a <strong>Comparison</strong> mode that lets you
        put multiple tickers or strategies side by side.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/income-sim/Screenshot 2026-05-09 113052.jpg" alt="Income Simulator projections" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>DRIP Projections Panel</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The left panel controls which holdings are included and how dividends are handled:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Categories Filter</strong> — Multi-select dropdown to include only specific categories.</li>
        <li><strong>Tickers Filter</strong> — Multi-select from your portfolio holdings. Add custom tickers not in your portfolio too.</li>
        <li><strong>Horizon</strong> — Projection length: 1, 2, 3, 5, or 10 years.</li>
        <li><strong>Set All</strong> — Quickly set a single reinvestment % for every holding at once.</li>
        <li><strong>Monthly Contribution</strong> — Add a recurring dollar amount you'll invest each month. Optionally target specific tickers for contribution allocation.</li>
        <li><strong>Distribution Redirects</strong> — Route distributions from one ticker to buy another (e.g., redirect QYLD income into SCHD purchases).</li>
        <li><strong>Save Settings</strong> — Persist your current panel configuration for future sessions.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/income-sim/Screenshot 2026-05-09 113238.jpg" alt="Income Simulator settings and filters panel" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Simulation Modes</h3>

      <h4 style={{ marginBottom: '0.4rem' }}>Historical Mode</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Uses actual historical dividend and price data to project how your holdings would have
        grown over the selected horizon. Set start and end dates, then run. Results show year-by-year
        income growth including the compounding effect of DRIP and monthly contributions.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/income-sim/Screenshot 2026-05-09 113309.jpg" alt="Income Simulator historical projection results" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>Simulate Mode</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Projects forward using three market bias scenarios:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Neutral</strong> — Assumes dividends and price stay roughly flat.</li>
        <li><strong>Bullish</strong> — Assumes modest price appreciation and dividend growth.</li>
        <li><strong>Bearish</strong> — Assumes price and income headwinds.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Set the duration using preset buttons (3M, 6M, 1Y, 2Y, 3Y, 5Y) or a custom month count.
        Adjust the reinvestment slider. Click <strong>Run Analysis</strong>.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/income-sim/Screenshot 2026-05-09 113942.jpg" alt="Income Simulator forward projection with market bias" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>Comparison Mode</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Toggle <strong>Compare Tickers</strong> to enable side-by-side analysis. Add tickers
        with individual investment amounts and reinvestment percentages. Run to see a multi-line
        chart comparing projected income growth and cumulative value across all tickers.
        Use this to decide between alternative income ETFs or strategies.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/income-sim/Screenshot 2026-05-09 114242.jpg" alt="Income Simulator comparison mode with multiple tickers" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>
      <p style={{ marginBottom: '0.75rem' }}>
        You can also turn on <strong>Compare Reinvestment Impact</strong> to show baseline vs. reinvested
        results for the same holdings. In that mode, the charts and results table split each holding into
        paired rows so you can see exactly what reinvestment changes.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Saved Scenarios</h3>
      <p style={{ marginBottom: '1rem' }}>
        Click <strong>Save Scenario…</strong> to name and store your current simulation setup.
        Load saved scenarios from the dropdown to quickly compare different strategies without
        re-entering all parameters. Rename or delete saved scenarios as needed.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Charts and Results</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Income Chart</strong> — Bars showing projected income per period, with a cumulative growth line overlay.</li>
        <li><strong>Comparison Charts</strong> — In comparison mode, separate lines per ticker show projected income and cumulative portfolio value.</li>
        <li><strong>Results Table</strong> — Year-by-year or ticker-by-ticker breakdown with columns for Amount, Reinvest %, Price, Distributions, Reinvested, Final Value, Gain/Loss, Annualized Return, and Yield. Hover over any column header for a tooltip explaining what that column measures (e.g., Hist &mu;% = historical mean monthly return, Hist &sigma;% = volatility, Skew = downside tail risk).</li>
        <li><strong>Dividend Chart</strong> — Shows monthly dividend distributions with a trailing-3-month smoothing to eliminate pay-month spikes from quarterly or semi-annual payers.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/income-sim/Screenshot 2026-05-09 114346.jpg" alt="Income Simulator results table and charts" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/income-sim/Screenshot 2026-05-09 115416.jpg" alt="Income projection chart with dividend distributions" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/income-sim/Screenshot 2026-05-09 115453.jpg" alt="Monthly dividend chart with smoothing" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>
    </div>
  )
}

export function IncomeGrowthHelp() {
  return (
    <div>
      <h2>Income Growth Simulator</h2>
      <p style={{ marginBottom: '1rem' }}>
        Projects how your portfolio income changes over time using your actual holdings and their real
        distribution yields. Unlike the Portfolio Income Simulator (which uses Monte Carlo on manually-entered
        tickers), this page starts from your current portfolio and applies scenario-based growth rates.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Portfolio source.</strong> Income Growth uses whichever portfolio is currently selected in the app.
        If you are viewing the aggregate/Owner portfolio, it uses that aggregate view. The holdings editor on the
        page is a working copy: if you edit shares, toggle DRIP, disable holdings, or add a custom ticker, the next
        run uses those on-screen assumptions until you reset them.
      </p>
      <HelpScreenshot
        src="./help-screenshots/income-growth/income-growth.png"
        alt="Income Growth Simulator with the scenario controls, projection method and display options, and the projected income chart"
        caption="Privacy Mode hides the tickers and amounts here."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Controls</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Scenario</strong> — Bullish models a normal expansion (+4% annual distribution growth, +8% price drift), Neutral uses modest nominal growth (+1% distributions, +3% price), and Bearish applies a first-year shock (-35% distributions, -25% price) followed by gradual recovery. The model also caps forward yields by scenario, with tighter caps on unusually high current payouts so they mean-revert instead of compounding forever as if fully sustainable.</li>
        <li><strong>Timeframe</strong> — 1 to 20 years. Preset buttons or custom input.</li>
        <li><strong>Monthly Investment</strong> — Additional dollars invested each month, allocated proportionally across holdings. Increases share count and future income.</li>
        <li><strong>Reinvest All / DRIP toggle</strong> — Toggle DRIP on or off for all holdings at once, or use the per-holding checkboxes in the holdings table below. When DRIP is on, dividends are reinvested to buy more shares, compounding income over time.</li>
        <li><strong>Deterministic / Monte Carlo toggle</strong> — Choose a single fixed base case or a 300-path range of possible outcomes.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Projection Methods</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Deterministic</strong> — Runs one fixed projection using the selected scenario's dividend growth and price drift. The same inputs produce the same result, so it is best for a clean base case.</li>
        <li><strong>Monte Carlo (300 paths)</strong> — Runs 300 randomized paths around the selected scenario. Dividend changes and price changes vary month to month, then the chart displays the median path with a 10th-to-90th percentile band.</li>
        <li><strong>P10 / P90</strong> — These columns appear in Monte Carlo mode. P10 is the lower 10th-percentile outcome and P90 is the upper 90th-percentile outcome for that month or year.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>DRIP and Partial Shares</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        When viewing the Owner (aggregate) portfolio, DRIP reinvestment calculations use only the shares from
        sub-accounts that have DRIP enabled for each ticker — not the full aggregate share count. For example,
        if you hold 500 shares of QQQI across four accounts but only one account (86 shares) has DRIP on,
        the simulation reinvests dividends on those 86 shares only. This matches the real-world behavior where
        DRIP is configured per brokerage account. Use the <strong>DRIP Matrix</strong> on the Holdings page
        to see and control which accounts have DRIP enabled for each ticker.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Display</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Timeframe &le; 5 years</strong> — Monthly view: line chart and table showing month-by-month income with year subtotals. Income is smoothed evenly across months rather than spiking in pay months.</li>
        <li><strong>Timeframe &gt; 5 years</strong> — Annual view: bar chart and table showing year-over-year income changes.</li>
        <li><strong>Change columns</strong> — Green for income increases, red for decreases. Shows both dollar and percentage change.</li>
        <li><strong>Monte Carlo columns</strong> — P10 (pessimistic 10th percentile) and P90 (optimistic 90th percentile) appear when Monte Carlo is enabled.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Holdings Breakdown</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the timeline, a sortable table shows each holding's starting shares, ending shares (after
        DRIP and monthly contributions), frequency, current annual income, projected annual income, growth
        percentage, and DRIP status. You can toggle DRIP per holding using the checkboxes in the DRIP column,
        then re-run the simulation to see the impact.
      </p>
    </div>
  )
}
