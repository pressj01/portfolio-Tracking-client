import { HelpScreenshot } from './help/shared'
import { Link } from 'react-router-dom'
import './OrcaHelp.css'

function Definitions({ items }) {
  return (
    <dl className="orca-help-definitions">
      {items.map(([term, description]) => (
        <div key={term}><dt>{term}</dt><dd>{description}</dd></div>
      ))}
    </dl>
  )
}

export function OrcaReadingsHelp({ lookback = 126, confirmationDays = 10 }) {
  return (
    <div className="orca-help-text">
      <h3>Read the three market cards</h3>
      <p>Each rule compares the latest values with their values {lookback} observations earlier. It counts only dates with every input for that rule, so the dates and lookback windows can differ across cards.</p>
      <Definitions items={[
        ['Fixed market rule', <>The change in the Moody’s Baa corporate bond yield minus the 10-year Treasury yield (FRED BAA10Y). A negative change means the spread narrowed and credit firmed. A positive change means the spread widened and credit weakened. A flat spread counts as firm.</>],
        ['Orca market rule', <>The price return on HYG, a high-yield corporate bond ETF. The app divides the latest closing price by the price {lookback} shared observations earlier, subtracts one and expresses the result as a percentage. A flat or positive return counts as firm credit.</>],
        ['Hedged HYG', <>The dividend-adjusted return on HYG minus 0.45 times the dividend-adjusted return on IEF, a Treasury bond ETF. This reduces the effect of Treasury moves on HYG. For example, HYG up 2% and IEF up 3% gives 2% − 0.45 × 3% = +0.65%. A flat or positive result counts as firm credit.</>],
        ['10-year Treasury yield change', <>The change in the 10-year yield (FRED DGS10) over that card’s window. One basis point (bp) is 0.01 percentage point. A move from 4.00% to 4.43% reads +43 bp.</>],
      ]} />
      <p>The credit input and the direction of yields determine the quad. Flat yields go on the flat-or-lower side.</p>
      <Definitions items={[
        ['Q1 · Goldilocks', 'Firm credit and flat or lower yields.'],
        ['Q2 · Inflationary boom', 'Firm credit and higher yields.'],
        ['Q3 · Stagflation', 'Weak credit and higher yields.'],
        ['Q4 · Disinflationary bust', 'Weak credit and flat or lower yields.'],
      ]} />

      <h3>Raw daily, confirmation and dates</h3>
      <p><strong>Raw daily</strong> applies the rule each time the inputs are available. In <strong>{confirmationDays}-session confirmation</strong>, the same new raw quad must appear for {confirmationDays} consecutive available readings. The confirmed quad switches on the session that completes the run. If a different raw quad appears first, the pending count resets. For example, with confirmed Q2 and raw Q3 at <strong>4 of {confirmationDays} sessions</strong>, the card keeps showing Q2 while Q3 is pending.</p>
      <Definitions items={[
        ['Data through', 'The latest date with all inputs for that rule. The credit and Treasury numbers on the card always show the change as of this date.'],
        ['In this quad since', 'The first date of the current uninterrupted run under the selected filter. In confirmed mode this is the date the switch was confirmed.'],
        ['Changes in the past year', 'The number of quad switches in the year ending on the card’s data date, using the selected filter.'],
        ['Weekly regime history', 'Each block shows that rule’s last available reading in the week ending Friday. Hover or click a block, or move the Inspect week slider. The legend decodes the colors. The daily rules and weekly strip follow the selected filter.'],
      ]} />

      <h3>Monthly PMI / core CPI check</h3>
      <p>Choose the data month, enter the ISM Manufacturing Purchasing Managers’ Index (PMI), then select <strong>Save PMI</strong>. The app saves the entry on this device and shows the latest month with both a saved PMI and core CPI data.</p>
      <p>PMI above 50 counts as expansion, and 50 or below goes on the weaker-growth side. The app compares core CPI inflation over the past 12 months with the 12-month rate as of three months earlier. For example, PMI of 52 and core CPI of 2.8% versus 3.0% three months earlier gives Q1. This check has its own inputs and monthly schedule.</p>

      <h3>Data and refresh</h3>
      <p>ETF prices and the S&amp;P 500 come from the app’s market-data provider. Rates, spreads and core CPI come from FRED. A validated FRED API key is required in <strong>Settings → FRED Economic Data</strong>. <strong>Refresh data</strong> reloads the cards and weekly history with available observations. <strong>Historical backtest</strong> loads when opened and has its own <strong>Refresh backtest</strong> button.</p>
      <p>Oraclum’s signed-in dashboard is the source for its published regime, confidence and transition watch. The market cards on this tab are local calculations. <a href="https://app.oraclumcapital.com/macro" target="_blank" rel="noreferrer">Open Oraclum’s dashboard ↗</a></p>
    </div>
  )
}

export function OrcaBacktestHelp({ confirmationDays = 10, warningSessions = 63 }) {
  return (
    <div className="orca-help-text">
      <h3>Read the backtest scorecard</h3>
      <p><strong>Raw versus confirmed</strong> always shows both versions of each rule side by side. The filter buttons change the drawdown and forward-return details below and stay in sync with the cards above. The date range at the top of the scorecard is the sample used for the numbers. It starts in 2013 where the available rules share data. <strong>Earlier history through 2012</strong> uses each rule’s own available date range, which is shown in that table.</p>

      <h4>What counts as a warning</h4>
      <p>A drawdown starts at an S&amp;P 500 closing peak, qualifies when the index closes at least 10% below it, and stays open until the index closes back at that peak or higher. The low is the lowest close in the episode, or the lowest so far for an open episode. The backtest includes drawdowns whose first 10% breach falls in the sample.</p>
      <p>Q3 and Q4 count as stress. A continuous stretch in either counts as one stress run, even if it switches between Q3 and Q4. The warning window begins up to {warningSessions} S&amp;P 500 sessions before the peak and ends at the low, inclusive. The first stressed session inside that window is the flag date. The backtest first uses a market-rule observation on the next S&amp;P 500 trading session after its data date. Actual FRED release timing can differ and historical observations can be revised.</p>

      <h4>What each scorecard row means</h4>
      <Definitions items={[
        ['Drawdowns flagged', 'Drawdowns with at least one flag in their warning window, out of all qualifying drawdowns. In the example below, 5 of 7 means two had no confirmed flag.'],
        ['Flagged before the 10% breach', 'Drawdowns whose first flag was strictly before the first close down 10% from the peak. A flag on the breach date counts in Drawdowns flagged if it falls in the warning window.'],
        ['False alarms', <>Unmatched stress runs out of all scored stress runs. A run is a hit if it overlaps any qualifying warning window. An unmatched run is scored once it ended at least {warningSessions} S&amp;P 500 sessions before the sample ends. Several runs can hit the same drawdown, so this denominator differs from the number of drawdowns.</>],
        ['Median lead time before low (weeks)', 'The middle lead time among flagged drawdowns, measured in calendar weeks from the first flag to the low. Raw and confirmed versions each use the drawdowns they flagged. Compare the individual flag dates to see how confirmation changed the timing for the same drawdown.'],
        [`Stress runs shorter than ${confirmationDays} sessions`, <>Completed Q3/Q4 stress runs shorter than {confirmationDays} scored sessions. Runs touching either edge of the sample are left out of this count.</>],
        ['Quad changes per year', 'Every switch from one quad to another, divided by the elapsed years in the sample. A move from Q3 to Q4 is a quad switch and continues the same stress run.'],
        ['Median weeks in a quad', 'The middle duration of an uninterrupted run in a single quad. The app divides the number of scored sessions in each run by five to express it in weeks.'],
        ['Time in Q3 or Q4', 'The percentage of scored sessions in either stress quad. For example, 35.1% means about 35 of every 100 scored sessions were in Q3 or Q4.'],
        ['F1 score', 'A score from 0 to 1 that balances precision (the share of scored stress runs that hit) and recall (the share of qualifying drawdowns flagged). F1 equals 2 × precision × recall ÷ (precision + recall).'],
      ]} />

      <h4>Worked example · Fixed market rule</h4>
      <p>In the Jan 2, 2013–Dec 4, 2026 example, <strong>Raw daily</strong> flagged <strong>6 of 7</strong> drawdowns and <strong>Confirmed</strong> flagged <strong>5 of 7</strong>. Both flagged <strong>4 of 7</strong> before the 10% breach. The confirmed version had <strong>3 of 11</strong> false alarms, compared with <strong>30 of 44</strong> for raw. That gives the confirmed version precision of <strong>8 of 11</strong>, recall of <strong>5 of 7</strong>, and an <strong>F1 of 0.72</strong>. The raw F1 was <strong>0.46</strong>.</p>
      <p>The same columns show how often the label changed. The fixed rule averaged <strong>15.4</strong> changes per year raw and <strong>2.8</strong> confirmed. The median run in one quad grew from <strong>0.7 weeks</strong> to <strong>15.3 weeks</strong>, and the number of short stress runs fell from <strong>35</strong> to <strong>0</strong>.</p>
      <p>Confirmation produced fewer alerts and missed one more drawdown overall in this sample. Compare early warnings and false alarms together. For example, <strong>Hedged HYG · Confirmed</strong> shows <strong>0 of 6</strong> false alarms and only <strong>2 of 7</strong> early warnings. These are historical counts for the dates shown and can change with a refresh.</p>

      <h3>Read the tables below the scorecard</h3>
      <h4>S&amp;P 500 drawdowns of 10% or more</h4>
      <p><strong>Peak</strong> and <strong>Low</strong> are the dates of the starting high and lowest close. <strong>Fall</strong> is the percentage loss between those closes. <strong>10% breach</strong> is the first close at least 10% below the peak. Each rule shows its first eligible flag date and the number of calendar weeks before the low. <strong>Missed</strong> means the rule had no stress reading inside the warning window. <strong>Open</strong> means the earlier peak was still unrecovered at the sample end.</p>

      <h4>S&amp;P 500 outcomes by quad</h4>
      <Definitions items={[
        ['Time in quad', 'Share of scored sessions assigned to that quad for the rule and filter shown.'],
        ['Avg. 1 mo. and Avg. 3 mo.', 'Average S&P 500 price return from the scored close to the close 21 or 63 trading sessions later, using observations with a complete forward window.'],
        ['3 mo. positive and 3 mo. samples', 'The percentage of those complete 63-session returns that were above zero, and the number of starting sessions used. Adjacent starting sessions share much of the same price history.'],
        ['Next mo. volatility', 'Average annualized volatility from the daily price changes over the next 21 sessions. It measures the size of fluctuations in either direction.'],
      ]} />

      <h4>Check against Orca’s published calls</h4>
      <p>Each row compares the published quad with the three local <strong>raw</strong> quads on the <strong>Data date</strong>. That is the observation date. The linked article can have a later publication date. <strong>Reported HYG</strong> and <strong>Reported 10Y</strong> are values quoted in that source where available. <strong>Local 10Y</strong> is the app’s yield change for its HYG price rule. A dash indicates a missing quote or calculation.</p>
      <p>Each rule cell gives its credit input followed by its quad. The fixed rule uses the Baa spread change in basis points. The Orca and hedged rules show percentages. For example, on Jul 24, 2026, Orca reported <strong>−0.40%</strong> for HYG, <strong>+43 bp</strong> for the 10-year yield and called <strong>Q3</strong>. The local Orca rule used <strong>−2.40%</strong> and the app’s <strong>+43 bp</strong>, which also gave <strong>Q3</strong>. A <strong>3 of 6 matched</strong> badge means three local quad labels equaled the published call across six comparable dates.</p>

      <h4>Alternative HYG definitions</h4>
      <p>Each row substitutes a different HYG price measure while keeping the same local Treasury input. <strong>Average error</strong> is the mean absolute gap from the reported HYG values, in percentage points (pp). <strong>HYG quotes</strong> counts the available values used to compute that gap. <strong>Calls matched</strong> counts matching quad labels among all comparable published dates, including dates with a published quad and no quoted HYG value. The market card continues to use the 126-session HYG price return.</p>
    </div>
  )
}

export default function OrcaHelp() {
  return (
    <div>
      <h2>Orca</h2>
      <div className="orca-help-text">
        <p>Open <strong>Analysis → Macro Regime Dashboard → Orca</strong> to compare three credit-and-yield market rules and see how their historical warnings performed. On the tab, open <strong>How this works</strong> for the cards or <strong>How to read the backtest</strong> next to the historical scorecard. <Link to="/macro-dashboard">Open Macro Regime Dashboard</Link></p>
      </div>
      <HelpScreenshot
        src="./help-screenshots/macro-dashboard/orca.png"
        alt="Orca tab of the Macro Regime Dashboard with the fixed market rule, Orca market rule and hedged HYG cards, the weekly regime history and the monthly PMI check"
        caption="Public market and FRED data; nothing from your portfolio appears on this tab."
      />
      <OrcaReadingsHelp />
      <OrcaBacktestHelp />
    </div>
  )
}
