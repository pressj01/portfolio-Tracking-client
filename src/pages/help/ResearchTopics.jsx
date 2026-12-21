import { CANDLE_ODDS_PRIOR_WEIGHT, CANDLE_PATTERN_TYPES } from '../../utils/candlestickPatterns'
import { HelpScreenshot } from './shared'

export function SecurityResearchHelp() {
  return (
    <div>
      <h2>Security Research</h2>
      <p style={{ marginBottom: '1rem' }}>
        Security Research is a quick lookup screen for checking an ETF or stock before adding it to a portfolio.
        It combines identity, dividend, holdings, allocation, valuation, and one-year return context in one place.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/security-research/Screenshot 2026-05-09 103658.jpg" alt="Security Research page" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Lookup Modes</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>ETF</strong> - enter an ETF ticker to review the fund name, objective, issuer, category, legal type, expense ratio, assets, NAV, inception date, yield data, top holdings, and allocation breakdown.</li>
        <li><strong>Stock</strong> - enter a stock ticker to review business description, sector and industry, valuation metrics, fundamentals, dividend data, and payout context.</li>
        <li><strong>Lookup</strong> - fetches the selected ticker using the current ETF or Stock mode. Pressing Enter in the ticker box also runs the lookup.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>ETF Research Results</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Name &amp; Description</strong> summarizes the fund objective or description.</li>
        <li><strong>Metric grid</strong> shows issuer, category, legal type, expense ratio, total assets, NAV, inception date, <strong>Distribution Frequency</strong> (Daily, Weekly, Monthly, Quarterly, Semiannual, or Annual), estimated yield, SEC yield, <strong>1Y Ret vs Yield</strong>, TTM dividend per share, and source link when available.</li>
        <li><strong>Top Holdings</strong> lists the largest reported positions with weights.</li>
        <li><strong>Allocation</strong> displays sector or asset-class weights as horizontal bars.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Stock Research Results</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Business Description</strong> gives a plain-language company summary.</li>
        <li><strong>Valuation</strong> includes price, market cap, enterprise value, beta, trailing and forward P/E, price/book, and price/sales.</li>
        <li><strong>Fundamentals</strong> includes revenue, revenue growth, margins, net income, free cash flow, and debt/equity.</li>
        <li><strong>Dividends</strong> includes distribution frequency (Daily, Weekly, Monthly, Quarterly, Semiannual, or Annual), rate, yield, <strong>1Y Ret vs Yield</strong>, payout ratio, TTM dividend per share, and last dividend when available.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>1Y Return vs. Yield</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>1Y Ret vs Yield</strong> field appears in the ETF metric grid (next to the yield fields) and in the Stock dividends section.
        It compares the ticker's trailing one-year total return to its current dividend yield to give a quick signal on whether the return justifies the income:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Good</strong> (green) — the 1-year total return exceeds the current yield. Price appreciation is adding return on top of the income the fund pays.</li>
        <li><strong>Poor</strong> (red) — the current yield is higher than the 1-year total return. The position is paying income, but price decline over the past year has offset more than the dividend provided.</li>
        <li><strong>—</strong> — shown when 1-year return data has not yet loaded or the ticker pays no dividend.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem', color: 'var(--text-dim-2)', fontSize: '0.9rem' }}>
        The 1-year return data is fetched from the same source as the Annual Chart (Yahoo Finance total return). The value populates a few seconds after the research result loads. No toggle is available here because there is no portfolio cost basis — only current market yield is used.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Annual Chart</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Click <strong>Open Annual Chart</strong> from any research result to show a one-year chart comparing price return and total return.
        The chart scrolls into view below the research cards and helps you see whether dividends materially changed the one-year outcome.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Average Return Chart</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the annual chart, an <strong>Average Return</strong> bar chart shows average annualized returns over standard multi-year windows
        (1Y, 3Y, 5Y, 10Y, and since inception where available), comparing the ticker against its selected benchmark.
        The benchmark defaults to SPY and can be changed in the benchmark field above the research result.
        This helps you quickly assess whether the ticker has outperformed its reference index over multiple time horizons.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Distribution History Chart</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the average return chart, a <strong>Distribution History</strong> bar chart shows recent dividend
        or distribution payments for the looked-up ticker. The chart toolbar repeats the
        <strong>Distribution Frequency</strong> (Daily, Weekly, Monthly, Quarterly, and so on) next to estimated yield.
        When the chart is in <strong>Yield %</strong> mode,
        an <strong>Annual / Monthly</strong> toggle appears. <em>Monthly</em> shows the per-period yield
        (distribution ÷ price × 100). <em>Annual</em> uses the latest completed distribution cycle—such as
        four payments for a quarterly fund or twelve months for a monthly fund—so one unusually high or low
        payment does not distort the annual yield. Switching back to <strong>$ Amount</strong> resets to Monthly.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>When to Use It</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li>Use Security Research for a fast first pass on a single ticker.</li>
        <li>Use ETF Comparer or Stock Comparer when you need to compare multiple tickers side-by-side with a full return history chart and comparison table.</li>
        <li>Use Stock and ETF Analysis when you need a deeper technical chart with indicators, drawing tools, or return simulations.</li>
        <li>Use General Scanner when you want to compare many tickers at once with filters and sortable columns.</li>
      </ul>
    </div>
  )
}

// What each candlestick pattern looks like, for the Candlestick Patterns table.
const CANDLE_PATTERN_LOOKS = {
  hammer: 'After a fall: a small body at the top of the bar, a lower wick at least twice the body and most of the bar, little or no upper wick.',
  inv_hammer: 'After a fall: a small body at the bottom of the bar, an upper wick at least twice the body and most of the bar, little or no lower wick.',
  bull_engulfing: 'After a fall: a down candle, then an up candle whose body covers all of the first body.',
  piercing: 'After a fall: a long down candle, then an up candle that opens below its close and closes above the middle of its body, but not above its open.',
  morning_star: 'After a fall: a long down candle, a small candle whose body gaps below it, then a strong up candle closing at least halfway back into the first body.',
  three_soldiers: 'Not after a rise: three strong up candles in a row, each closing higher and near its high, each opening inside (or just above) the last body.',
  tweezer_bottom: 'After a fall: a down candle, then an up candle with a matching low, the lowest of the last several bars.',
  bull_harami: 'After a fall: a long down candle, then a small up candle whose body sits inside it.',
  rising_three: 'In a rise: a long up candle, three small candles (mostly down) with bodies inside its range, then a long up candle closing above the first.',
  hanging_man: 'The hammer shape, after a rise.',
  shooting_star: 'The inverted hammer shape, after a rise.',
  bear_engulfing: 'After a rise: an up candle, then a down candle whose body covers all of the first body.',
  dark_cloud: 'After a rise: a long up candle, then a down candle that opens above its close and closes below the middle of its body, but not below its open.',
  evening_star: 'After a rise: a long up candle, a small candle whose body gaps above it, then a strong down candle closing at least halfway into the first body.',
  three_crows: 'Not after a fall: three strong down candles in a row, each closing lower and near its low, each opening inside (or just below) the last body.',
  tweezer_top: 'After a rise: an up candle, then a down candle with a matching high, the highest of the last several bars.',
  bear_harami: 'After a rise: a long up candle, then a small down candle whose body sits inside it.',
  falling_three: 'In a fall: a long down candle, three small candles (mostly up) with bodies inside its range, then a long down candle closing below the first.',
}

export function ETFScreenHelp() {
  return (
    <div>
      <h2>Stock and ETF Analysis</h2>
      <p style={{ marginBottom: '1rem' }}>
        The ETF/Stock Analysis page is an advanced technical analysis and returns-simulation tool.
        You can chart any ticker with professional indicators, draw trendlines, and overlay comparison
        tickers — then switch to a Returns tab to simulate the impact of dividend reinvestment (DRIP)
        at any percentage over any time period. A third <strong>Markov</strong> tab adds a regime model
        that labels each bar Bull / Bear / Sideways and estimates what tends to happen next.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/etf-screen/etf-analysis-overview.png" alt="Stock and ETF Analysis showing the Technical, Returns, and Markov tabs with a candlestick chart and StochasticMACD study" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Loading a Ticker</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Type a ticker symbol in the input field and click <strong>Load</strong> (or press Enter).</li>
        <li>Select a <strong>time period</strong>: 1D, 5D, 1W, 1M, 3M, 6M, YTD, 1Y, or 5Y.</li>
        <li>The main chart loads with price data, the 50- and 200-period simple moving averages, and volume bars below it.</li>
      </ol>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Chart Controls</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Chart Type</strong> — Toggle between Line and Candlestick.</li>
        <li><strong>Scale</strong> — Linear, Logarithmic, or Percentage. Use Log for long-term charts; Percentage to normalize from a 100-base.</li>
        <li><strong>Y-Axis Expansion</strong> — Top/bottom margin inputs to add breathing room around price action.</li>
        <li><strong>X-Axis Expansion</strong> — Horizontal padding to see more whitespace on either side.</li>
        <li><strong>Volume</strong> — Toggle volume bars on or off.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Technical Indicators</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Click any indicator name in the sidebar to add it to the chart. Most indicators appear as
        a subplot panel below the price chart. Click an indicator's header to expand its parameter settings.
        Available indicators include:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Overlays</strong> — SMA 50 and SMA 200 are drawn on the price pane by default. Add more Simple Moving Averages or Bollinger Bands from the studies list; they also plot on the price chart itself.</li>
        <li><strong>Momentum</strong> — RSI (Relative Strength Index), MACD (Moving Average Convergence Divergence), Stochastic, CCI (Commodity Channel Index), Momentum.</li>
        <li><strong>Volatility</strong> — ATR (Average True Range), Awesome Oscillator.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>Remove any indicator by clicking its × or toggling it off in the sidebar.</p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Drawing Tools</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Select a drawing mode from the toolbar to annotate the chart:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Trendline</strong> — Click two points to draw a diagonal line.</li>
        <li><strong>Horizontal Line</strong> — Click once to draw a full-width horizontal level.</li>
        <li><strong>Rectangle</strong> — Click and drag to highlight a price/time zone.</li>
        <li><strong>Path</strong> — Free-draw multiple connected segments.</li>
        <li><strong>Fibonacci Retracement</strong> — Click two points to auto-draw Fib levels.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Customize each drawing's color and line style (solid, dash, dot) before drawing.
        Click an existing drawing to select and delete it.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Price Level Overlays</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Four toggles at the end of the chart toolbar mark reference prices on the chart: <strong>% Levels</strong>,
        <strong> S/R</strong> (support and resistance), <strong>Off High</strong> and <strong>Hi/Lo</strong>. Click a
        button to show or hide its overlay; % Levels and S/R also have a ▾ beside them for settings. (The
        <strong> Patterns</strong> and <strong>Candle Patterns</strong> buttons after them are covered under
        <em> Chart Patterns</em> and <em>Candlestick Patterns</em> below.) Each one answers
        a different question about where price is now:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>% Levels</strong>: where would price be after a fixed move, such as a 10% drop?</li>
        <li><strong>S/R</strong>: where has price turned around before, and how far away are those prices?</li>
        <li><strong>Off High</strong>: how far has price already fallen from its best close in the period?</li>
        <li><strong>Hi/Lo</strong>: what were the highest and lowest prices in the period, and on which day?</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        The % level and S/R labels sit outside the chart, % levels on the left past the price numbers and S/R on
        the right, so they never cover a bar. The chart narrows a little to make room. The Off High and Hi/Lo labels
        sit inside the chart, next to the bars they describe. Every setting, including colors, is
        remembered between sessions. The levels are reference points drawn from past prices, not predictions or
        trade instructions. The screenshot at the top of this page has the first three turned on: % levels on the left,
        S1–S3 support and R1–R3 resistance on the right, and the Off High label with its dashed drop line beside the
        last bar.
      </p>

      <h4 style={{ marginTop: '1.25rem', marginBottom: '0.4rem' }}>% Levels</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Dashed lines at fixed percent moves from a reference price, each labeled with the percent and the price it
        works out to. With QQQ closing at $645.04, the −10% line sits at $580.54: the price QQQ would reach after a
        10% drop from here. They are plain arithmetic, useful for sizing a move in dollars or picking a stop or a
        target. They say nothing about where price is likely to go.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Which levels:</strong> tick any of +20%, +10%, +5%, −5%, −10%, −20%, −25%, −40% and −50% in the ▾
          menu. <em>All</em> and <em>None</em> set every box at once.</li>
        <li><strong>Custom levels:</strong> the <em>Custom</em> row at the end of each list takes a percent you type,
          up to +1000% above and −99% below. Type 12.5 in the upside row for a +12.5% line, or 30 in the downside row
          for −30%. Typing a number ticks the row's box; untick it to hide the line and keep the number. A custom
          level that matches a ticked preset (say, a custom +10% with +10% ticked) replaces it, drawn in the custom
          row's color.</li>
        <li><strong>Remembered:</strong> the ticked levels, the custom percents, the colors and the Measured from
          choice stay as you left them the next time you open the app.</li>
        <li><strong>Measured from:</strong> the <em>last close</em> (the default), or the <em>period high</em>, the
          highest high in the loaded period. Measured from the period high, a gray dotted 0% line marks the high
          itself, and the −10% and −20% lines mark the usual correction and bear-market thresholds.</li>
        <li><strong>Colors:</strong> the color square beside each level changes that line and its label.
          <em> Reset colors</em> puts back the defaults (blues above, yellows through magenta below, indigo and pink
          for the custom rows).</li>
        <li>The price axis stretches so every ticked level is on screen. If the candles get squeezed, untick the
          deeper levels.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/etf-screen/price-levels-percent.png"
        alt="% Levels menu open over a QQQ chart, with a color square and checkbox for each level and a custom +12.5% and −30% row"
        caption="The % Levels menu: a color square and checkbox for each level, a Custom row at the end of each list (here +12.5% and −30%), All / None / Reset colors, and what the levels are measured from. The labels sit left of the price axis."
      />

      <h4 style={{ marginTop: '1.25rem', marginBottom: '0.4rem' }}>Support and Resistance (S/R)</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Support</strong> is a price below the last close where buying has stepped in before: a floor that
        price bounced off. <strong>Resistance</strong> is a price above it where selling has stepped in: a ceiling
        that price turned down from. The chart finds them in the loaded period's own price swings. Every bar where
        price made a turn (a <em>swing high</em> or <em>swing low</em>) is collected, and turns at nearly the same
        price are grouped into one level. The solid line is the level's average price, and the shaded band behind
        it is the range those turns covered. Supports are numbered S1, S2… and resistances R1, R2…, nearest first.
        The exact steps are under <em>How the Levels Are Calculated</em> below.
      </p>
      <p style={{ marginBottom: '0.5rem' }}>Each label, right of the chart, reads like this:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>S2 Support $597.35</strong>: the level and its price.</li>
        <li><strong>−3.75% from close</strong>: how far the last bar's close has to fall to reach a support (a
          negative number), or rise to reach a resistance (a positive one).</li>
        <li><strong>5 touches</strong>: how many swing highs and lows make up the level, that is, how many times
          price turned around there. Both kinds count, so a level that stopped a rally and later held a pullback
          has touches from each. More touches means a level the market has respected more often. The period's
          highest high and lowest low always count as a touch, so a level can show <em>1 touch</em>.</li>
        <li><strong>testing</strong>: price is sitting on this level right now (within about two-thirds of a typical
          bar's range). It counts as support if price came down into it and as resistance if price rose into it,
          even when the close is just past it. That is why a support being tested can show a small <em>+</em>
          distance: the close has slipped just under it.</li>
        <li><strong>last touch Feb 11, 2026</strong> on a <em>dotted</em> line: an older level. When the loaded
          period has fewer levels on a side than you asked for (say price has just broken to a new low, so nothing
          in the period sits below it), the chart looks back over a longer history at the same bar size (6M looks
          back 2 years, 1Y looks back 5) and fills that side from there. These only reach as far from price as
          the period's own high-to-low range.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/etf-screen/price-levels-sr.png"
        alt="QQQ chart with three resistance levels above the close and three support levels below it, labeled right of the chart"
        caption="S/R on QQQ: R1–R3 in red above the close and S1–S3 in green below it. The shaded bands show where each level's swings sat, and each label gives the distance from the close and the number of touches."
      />
      <p style={{ marginBottom: '0.5rem' }}>In the S/R ▾ menu:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Levels per side:</strong> how many supports and resistances to draw, 1 to 5.</li>
        <li><strong>Show:</strong> <em>Both</em> (the default), <em>Support only</em> or <em>Resistance only</em>. The
          hidden side's lines, bands and labels go away, and the price axis no longer stretches for them. The
          levels keep their numbers, so S1 is still the nearest support.</li>
        <li><strong>Line colors:</strong> a row for each level being shown, with its price and distance from the
          close. Click a color square to recolor that line, its band and its label. <em>Reset colors</em> goes back
          to green and red.</li>
        <li>Changing the period (6M, 1Y, 5Y…) changes which swings are used, so the levels change with it.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/etf-screen/price-levels-sr-support-only.png"
        alt="S/R menu set to Support only, with the line-color rows for S1, S2 and S3"
        caption="Show set to Support only: just S1–S3 are drawn, and the menu lists each one's color, price and distance from the close."
      />

      <h4 style={{ marginTop: '1.25rem', marginBottom: '0.4rem' }}>Off High</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        How far the last close sits below the highest <em>close</em> in the loaded period: its drawdown from the
        period's best close. The label reads, for example, <em>−18.3% from highest close $759.66 · Oct 6, 2026</em>:
        the size of the fall, the highest close, and the day it happened. A dotted purple line runs from that day to
        just beyond the last bar, where a dashed purple line shows the drop to the last close.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>It uses closing prices only, so an intraday spike that didn't hold is not the yardstick.</li>
        <li>When the last close is the highest close, it reads <em>At highest close</em>.</li>
        <li>The label’s right edge lines up with the dashed drop line. With <em>Hi/Lo</em> on and the period
          high underneath it, the label moves up above the <em>High</em> label instead, on a short line rising
          from the end of the dotted line, so neither label covers the other or the bars.</li>
        <li>The period sets the window: on 6M it is the drop from the 6-month high close, on 5Y from the 5-year
          high close.</li>
        <li>Turn on % Levels measured from the period high too, to compare the drop with the −10% and −20% lines.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/etf-screen/price-levels-off-high.png"
        alt="Off High on QQQ: a dotted line from the October 6 highest close to the last bar and a dashed drop line spanning an 18.3% fall"
        caption="Off High on QQQ: down 18.3% from its highest close of the year, $759.66 on Oct 6."
      />

      <h4 style={{ marginTop: '1.25rem', marginBottom: '0.4rem' }}>Hi/Lo</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Labels the highest and lowest prices of the loaded period. A green <em>High</em> label sits on an arrow
        above the bar that made the high, and a red <em>Low</em> label sits below the bar that made the low. Each
        label shows the price and the day, for example <em>High $762.86 · Oct 6, 2026</em>.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>On a candle chart it uses each bar's <strong>high</strong> and <strong>low</strong>, the tips of the
          wicks, so it matches the H and L shown above the chart for that bar.</li>
        <li>On a line chart or the % scale, where only closes are drawn, it uses the highest and lowest
          <strong> close</strong> instead, and the labels read <em>High close</em> and <em>Low close</em>.</li>
        <li>The period sets the window: on 6M it marks the 6-month high and low, on 5Y the 5-year high and low.
          If the same price was reached more than once, the label points to the first time.</li>
        <li>On intraday bars the label shows the time of the bar as well as the day.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/etf-screen/price-levels-high-low.png"
        alt="Hi/Lo on a one-year QQQ candle chart: a green High label above the Oct 6 bar and a red Low label below the Mar 30 bar"
        caption="Hi/Lo on a one-year QQQ candle chart: the high, $762.86 on Oct 6, and the low, $555.60 on Mar 30."
      />

      <h4 style={{ marginTop: '1.25rem', marginBottom: '0.4rem' }}>How the Levels Are Calculated</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Every overlay is worked out from the bars loaded on the chart: the period (1M, 6M, 1Y…) and the bar size
        (daily, weekly, 5-minute…) you picked. Each bar has an open, high, low and close. Change either one and the
        levels are recalculated from the new bars. Here is exactly which prices each one uses.
      </p>

      <p style={{ marginBottom: '0.4rem' }}><strong>% Levels</strong></p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>The reference price is either the <strong>close of the last bar</strong> (<em>Last close</em>) or the
          <strong> highest high of any bar</strong> in the period (<em>Period high</em>, which includes intraday spikes).</li>
        <li>Each level is that price × (1 + the percent). From a $645.04 close: −10% = $645.04 × 0.90 = $580.54, and
          +5% = $645.04 × 1.05 = $677.29. A custom level works the same way: −30% = $645.04 × 0.70 = $451.53.</li>
      </ul>

      <p style={{ marginBottom: '0.4rem' }}><strong>Off High</strong></p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>It finds the <strong>highest close</strong> among the loaded bars (highs are ignored) and compares the
          <strong> last bar's close</strong> to it.</li>
        <li>Off High = (last close ÷ highest close − 1) × 100. QQQ: ($620.61 ÷ $759.66 − 1) × 100 = −18.3%.</li>
      </ul>

      <p style={{ marginBottom: '0.4rem' }}><strong>Hi/Lo</strong></p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>High = the largest bar <strong>high</strong> among the loaded bars; Low = the smallest bar
          <strong> low</strong>. A bar with no high or low counts its close.</li>
        <li>On line charts and the % scale, both use <strong>closes</strong> only.</li>
      </ul>

      <p style={{ marginBottom: '0.4rem' }}><strong>Support and resistance</strong>, step by step:</p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Find the turning points.</strong> A <em>swing high</em> is a bar whose <strong>high</strong> is above
          the highs of a few bars on each side of it, a peak price turned down from. A <em>swing low</em> is a bar whose
          <strong> low</strong> is below the lows of the bars on each side, a trough price turned up from. How many bars
          on each side depends on how many bars are loaded: about one-fortieth of them, at least 2 and at most 8. On a
          1-year daily chart (about 251 bars) that is 6, so a swing high must be the highest high of 13 bars in a row.
          When two bars tie at a flat top or bottom, only the first counts.</li>
        <li><strong>Always include the extremes.</strong> The period's highest high and lowest low are added even if
          they fall too close to either end of the chart to be confirmed as swings. The one exception is an extreme in
          the last few bars that price is still sitting on, such as today's low during a sell-off. That is the move in
          progress, not a level anything has bounced off yet.</li>
        <li><strong>Set the tolerance.</strong> How close two swings must be to count as the same level: the larger of
          0.6 × the 14-bar <em>average true range</em> (the typical size of a bar, gaps included) and 0.4% of the last
          close.</li>
        <li><strong>Group the swings.</strong> All swing prices, highs and lows together, are sorted and grouped: a swing
          within the tolerance of a group's average price joins that group. Each group is a candidate level.
          <ul style={{ paddingLeft: '1.25rem' }}>
            <li>The level's <strong>price</strong> (the solid line) is the average of its swing prices.</li>
            <li>Its <strong>band</strong> (the shading) runs from its lowest swing to its highest swing, and is at
              least half a tolerance tall.</li>
            <li>Its <strong>touches</strong> are the number of swings in the group.</li>
          </ul></li>
        <li><strong>Score the levels.</strong> Score = touches + 1.5 × how recent the latest touch is (0 for the first bar
          of the chart, 1 for the last). A level touched 3 times last month outranks one touched 3 times a year ago.</li>
        <li><strong>Decide the side.</strong> A level at or below the last close is support, and one above it is
          resistance. A level within the tolerance of the last close is marked <em>testing</em>, and its side comes from
          the direction price arrived from: the most recent close that was clearly away from the level (more than the
          tolerance) tells which. If that close was above, it is support; if below, resistance.</li>
        <li><strong>Pick the strongest, keep them apart.</strong> On each side, levels are taken highest score first, up
          to <em>Levels per side</em>, skipping any that would sit within 2 tolerances of a level already chosen. Two
          weaker copies of the same zone never crowd out a distinct one.</li>
        <li><strong>Number them by distance.</strong> S1 is the chosen support nearest the last close, then S2 and S3
          further down. R1 is the nearest resistance above, then R2 and R3 further up.</li>
        <li><strong>Distance from close</strong> = (level price ÷ last close − 1) × 100. S3 at $555.60 from a $620.61
          close: ($555.60 ÷ $620.61 − 1) × 100 = −10.48%.</li>
        <li><strong>Fill in from older history if a side runs short.</strong> If the period gives fewer levels on a side
          than you asked for, the same steps run over a longer stretch of bars at the same bar size (1M looks back 6
          months, 3M 1 year, 6M and YTD 2 years, 1Y and 2Y 5 years, 5Y 10 years, 10Y everything; a 1-day chart looks back 5 days and a 5-day chart a month, except 5 days
          of 1-minute bars, which have no longer history). Only levels no further from the last close than the loaded period's own high-to-low range
          are used. They are drawn dotted with the date of their last touch.</li>
      </ol>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Chart Patterns</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Patterns</strong> button at the end of the chart toolbar looks for classic chart patterns in the
        loaded bars and draws each one it finds on the chart. Nothing needs to be marked by hand: change the ticker,
        the period or the bar size and the search runs again, adding the patterns in the new bars and removing the
        ones that are no longer there. The patterns are textbook shapes found in past prices, not predictions or
        trade instructions, and a confirmed pattern can still fail.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Turning patterns on and off:</strong> every pattern starts unticked. Click the ▾ beside
          <em> Patterns</em> to tick or untick each pattern on its own; <em>All</em> and <em>None</em> set every box at
          once, and ticking a pattern turns the overlay on. Click <em>Patterns</em> itself to show or hide them all.
          While Patterns is on, each row shows how many of that pattern were found (ticked or not), or
          <em> not found</em> for a ticked pattern with none. Your choices are remembered between sessions.</li>
        <li><strong>Patterns not found:</strong> when a ticked pattern isn't in the loaded period, a line above the
          chart says so, for example <em>Patterns not found in the loaded period: Bear Flag, Bear Pennant</em>. It sits
          above the chart, never on it, so it covers nothing. Untick a pattern and it leaves the line at once. When
          every ticked pattern was found, the line goes away; with none ticked, it says so and how many patterns were
          found. If none of the ticked patterns were found, a longer period or a different bar size may show
          some.</li>
        <li><strong>Reading the drawing:</strong> each pattern has its own color, shown beside its name in the menu.
          Solid lines mean the pattern is <em>confirmed</em>: price broke out the way the pattern points. Dotted lines
          mean it is still <em>forming</em>: the shape is there but no breakout yet. Dashed lines mark an ascending
          triangle that <em>broke down</em> instead of up. A label names each pattern; hover it for the dates, the
          measurements and, once confirmed, the measured move.</li>
        <li><strong>Measured move:</strong> the usual textbook projection: the pattern's height (or a flag's pole)
          added to the breakout price, or taken away for a bearish pattern. It is arithmetic on the shape, not a
          forecast.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/etf-screen/chart-patterns-menu.png"
        alt="Patterns menu for a one-year QQQ chart, with each pattern's color, a checkbox, and a count or 'not found' beside it"
        caption="The Patterns menu for a one-year QQQ chart: each pattern's color, a count beside each one found, and not found beside the ticked ones that weren't."
      />

      <h4 style={{ marginTop: '1.25rem', marginBottom: '0.4rem' }}>The Patterns</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Sizes are measured against the ticker's <strong>typical bar range</strong> (the median high-to-low range of
        the loaded bars, counting gaps from the prior close), and in percent rather than dollars, so the same rules
        work for a $20 stock and a $500 one, on daily, weekly or intraday bars.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Head &amp; Shoulders</strong> (bearish reversal): three peaks after a rise, the middle one (the
          head, <em>H</em>) clearly highest, the two shoulders (<em>LS</em>, <em>RS</em>) at similar heights and
          similar distances in time on either side. The neckline runs through the two dips between them. It is
          confirmed when a bar closes below the neckline after the right shoulder, and dropped if price climbs above
          the head first.</li>
        <li><strong>Inverse Head &amp; Shoulders</strong> (bullish reversal): the same shape upside down after a fall:
          three dips, the middle one lowest, confirmed by a close above the neckline.</li>
        <li><strong>V Bottom</strong> (bullish reversal): a steep fall of at least 6 typical bar ranges, then a climb
          back at least three quarters of the way in no more than about one and a half times as many bars, with few
          bars lingering near the low. It shows as forming once half the fall has been won back.</li>
        <li><strong>Ascending Triangle</strong> (usually bullish): at least two tops at about the same price (a flat
          ceiling) and at least two rising lows beneath them, closing in on the ceiling. It is listed as
          <em> uptrend</em> or <em>downtrend</em> by the direction price moved before the triangle began, so each kind
          can be turned on and off on its own. It is confirmed by a close above the ceiling, and marked
          <em> broke down</em> after a close below the rising line.</li>
        <li><strong>Bull Flag / Bear Flag</strong> (continuation): a pole, a steep move of at least 4 typical bar
          ranges in at most 20 bars, followed by 5 to 30 bars drifting sideways or against the pole inside a
          parallel channel, giving back no more than half the pole. It is confirmed when a bar closes outside the
          channel in the pole's direction (up for a bull flag, down for a bear flag).</li>
        <li><strong>Bull Pennant / Bear Pennant</strong> (continuation): the same pole, followed by a small range that
          narrows, its upper line falling and lower line rising toward each other, then a close out of it in the
          pole's direction.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/etf-screen/chart-patterns.png"
        alt="JPMorgan weekly chart with a V bottom, a head and shoulders and an inverse head and shoulders drawn on it"
        caption="Two years of weekly JPM bars: a V bottom, then a head and shoulders and an inverse head and shoulders, each with its neckline. The line above the chart names the ticked patterns that weren't found."
      />
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Why a pattern you can see isn't marked:</strong> the rules are strict on purpose, so a shape that is
        close but misses one rule (shoulders too uneven, a flag that gave back more than half its pole, a triangle
        whose lows don't rise) is left out. Patterns also depend on the bar size: a head and shoulders on daily bars
        may be too small to count on weekly bars, and a large one on weekly bars may be too noisy to see on daily
        bars. Try another period or bar size.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Candlestick Patterns</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Candle Patterns</strong> button at the end of the chart toolbar hunts for 18 classic
        candlestick patterns, 9 bullish and 9 bearish, in the loaded bars and marks each one it finds. Every pattern
        starts unticked: click the ▾ beside the button and tick the ones you want to hunt for. The search runs again
        whenever the ticker, the period or the bar size changes. Like chart patterns, these are shapes found in past
        prices, not predictions or trade instructions.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Choosing patterns:</strong> the menu lists each pattern with its chart code, its odds and, while
          the overlay is on, how many were found in the loaded period. The <em>Found</em> column counts unticked
          patterns too, so you can see what is on the chart before ticking anything. <em>All</em>, <em>None</em>,
          <em> Bullish</em> and <em>Bearish</em> set several boxes at once. <em>Only show odds of at least</em> hides
          patterns whose odds are under 50%, 60% or 70%. Your choices are remembered between sessions.</li>
        <li><strong>Reading the chart:</strong> a faint box surrounds the candles that make up each pattern. Bullish
          patterns get a green code with ▲ below the box; bearish ones get a red code with ▼ above it. Codes that
          would land on each other move further out. Hover a code for the pattern&apos;s name and dates, the chance
          of the expected move, the two figures that chance comes from, and how that particular pattern turned
          out.</li>
        <li><strong>Nothing drawn:</strong> while the overlay is on but draws nothing, a line above the chart says
          why: no patterns are ticked (with a count of what was found), none of the ticked ones were found, or none
          met the minimum odds.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/etf-screen/candle-patterns.png"
        alt="One-year QQQ candlestick chart with candlestick patterns boxed and labeled, and the hover box for one of them"
        caption="Six candlestick patterns ticked on a one-year QQQ chart. Each pattern's candles are boxed, and hovering a code shows the chance of the expected move and how that one turned out."
      />
      <HelpScreenshot
        src="./help-screenshots/etf-screen/candle-patterns-menu.png"
        alt="Candle Patterns menu listing the 18 patterns with codes, odds, and how many were found"
        caption="The Candle Patterns menu: every pattern starts unticked. Odds under 50% are dimmed, and Found shows how many of each are in the loaded period."
      />

      <h4 style={{ marginTop: '1.25rem', marginBottom: '0.4rem' }}>The Odds</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Expected move:</strong> after the pattern&apos;s last candle, price <em>closes above the
          pattern&apos;s highest high</em> before it closes below its lowest low (bullish), or <em>closes below the
          lowest low</em> before it closes above the highest high (bearish). This is the breakout test Thomas
          Bulkowski uses in his published candlestick studies (thepatternsite.com). The hover says whether the
          pattern <em>played out</em>, <em>did not play out</em>, or is <em>not decided yet</em> because neither
          close has happened.</li>
        <li><strong>From published tests:</strong> the share of Bulkowski&apos;s tested patterns that broke out the
          way the pattern points. Several textbook patterns tested under 50%: the Inverted Hammer, Hanging Man, both
          Tweezers and the Bearish Harami more often went the other way. The menu dims those, and the hover says
          what the tests found.</li>
        <li><strong>From this chart:</strong> how the earlier patterns of the same kind in the loaded bars turned
          out, counting only the ones that have played out or failed.</li>
        <li><strong>Chance of the expected move:</strong> the published figure, leaning toward this chart&apos;s
          record as it builds up. The published figure counts as {CANDLE_ODDS_PRIOR_WEIGHT} results: chance =
          (published % × {CANDLE_ODDS_PRIOR_WEIGHT} + played out here) ÷ ({CANDLE_ODDS_PRIOR_WEIGHT} + decided
          here). For example, a Hammer (published 60%) that played out 4 times out of 5 on this chart shows
          (0.60 × {CANDLE_ODDS_PRIOR_WEIGHT} + 4) ÷ ({CANDLE_ODDS_PRIOR_WEIGHT} + 5) = 64%. A few results move it
          a little; once {CANDLE_ODDS_PRIOR_WEIGHT} have been decided, the chart&apos;s record counts for half.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Keep in mind:</strong> the shapes here follow the usual textbook descriptions, which differ in small
        ways from the exact rules behind the published tests, so treat the published figures as a guide. A
        chart&apos;s own record is a small sample from one ticker and one period, and it includes the pattern you are
        hovering once that one has been decided.
      </p>

      <h4 style={{ marginTop: '1.25rem', marginBottom: '0.4rem' }}>The Patterns</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        <em>After a fall</em> (or <em>rise</em>) means the 5 bars before the pattern fell (or rose) by at least one
        typical bar range and the last of them closed below (or above) its 10-bar average. A <em>long</em> candle
        has a body at least 1.2 times the ticker&apos;s typical body, and a <em>small</em> one at most 0.6 times;
        typical sizes are the medians of the loaded bars, in percent, so the same rules fit any price and bar size.
        <em> Matching</em> highs or lows are within a tenth of a typical bar range.
      </p>
      <div style={{ overflowX: 'auto', marginBottom: '1rem' }}>
        <table style={{ fontSize: '0.85rem', minWidth: '640px' }}>
          <thead>
            <tr>
              <th style={{ padding: '0.4rem 0.75rem' }}>Pattern</th>
              <th style={{ padding: '0.4rem 0.75rem' }}>Code</th>
              <th style={{ padding: '0.4rem 0.75rem' }}>Candles</th>
              <th style={{ padding: '0.4rem 0.75rem' }}>What it looks like</th>
              <th style={{ padding: '0.4rem 0.75rem' }}>Published tests</th>
            </tr>
          </thead>
          <tbody>
            {CANDLE_PATTERN_TYPES.map(t => (
              <tr key={t.key}>
                <td style={{ padding: '0.4rem 0.75rem', fontWeight: 600, whiteSpace: 'nowrap' }}>
                  {t.label}
                  <div style={{ fontWeight: 400, fontSize: '0.78rem', color: 'var(--text-dim-2)' }}>{t.signal}</div>
                </td>
                <td style={{ padding: '0.4rem 0.75rem', color: t.color, fontWeight: 700, whiteSpace: 'nowrap' }}>{t.arrow}{t.code}</td>
                <td style={{ padding: '0.4rem 0.75rem', textAlign: 'center' }}>{t.bars}</td>
                <td style={{ padding: '0.4rem 0.75rem' }}>{CANDLE_PATTERN_LOOKS[t.key]}</td>
                <td style={{ padding: '0.4rem 0.75rem' }}>
                  <strong>{t.published}%</strong>
                  {t.published < 50 && (
                    <div style={{ fontSize: '0.78rem', color: 'var(--text-dim-2)' }}>Tested as: {t.study.toLowerCase()}</div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Comparison Tickers</h3>
      <p style={{ marginBottom: '1rem' }}>
        Add comparison tickers to overlay multiple securities on the same chart. Each additional
        ticker gets a unique colored line and appears as a chip below the input. Remove a comparison
        ticker by clicking the × on its chip.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Returns Tab</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Switch to the <strong>Returns</strong> tab to analyze historical performance including dividends.
      </p>
      <HelpScreenshot
        src="./help-screenshots/etf-screen/returns-tab.png"
        alt="Returns tab for SCHD compared with VTI and JEPI over 1Y: the metric, Saved, Options and Download buttons above the return modes, the statistics sidebar and summary cards, and the chart with its scale on the right and value badges"
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Periods</strong> — the Returns tab adds 1D and 5D (intraday bars) and 3Y and 10Y to the period row.</li>
        <li><strong>Metric, Saved, Options, Download</strong> — the same chart toolbar as ETF Comparer and Stock Comparer, described below.</li>
        <li><strong>Return Mode</strong> — Toggle between Total Return (price + DRIP), Price Only (relative, indexed to the period start), Actual Price (the real dollar share price), Price + Divs, Both, All Three, or All Four.</li>
        <li><strong>Reinvestment Slider</strong> — Set 0–100% of dividends to reinvest. 0% = take all distributions as cash; 100% = reinvest everything. The slider updates results instantly.</li>
        <li><strong>Return Summary Strip</strong> — Shows the period, total return %, price return %, dividend contribution %, annualized return, and max drawdown for the loaded ticker.</li>
        <li><strong>Comparison Statistics</strong> — If comparison tickers are added, a sidebar shows the same metrics for each one side-by-side.</li>
      </ul>

      <ChartToolbarHelp page="analysis" />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Markov Tab</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Markov</strong> tab uses the same chart as Technical — candlesticks, volume, studies,
        and drawing tools all work identically — and shades it by <strong>market regime</strong>. Each bar
        is labeled <span style={{ color: 'var(--pos)' }}>Bull</span>, <span style={{ color: 'var(--neg)' }}>Bear</span>,
        or Sideways, then a Markov chain estimates how regimes tend to follow one another. Enter a ticker
        and click <strong>Load</strong> (there is no portfolio dropdown on this tab — it is ticker-driven).
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/etf-screen/markov-tab.png" alt="Markov tab showing the regime badge, next-bar forecast, trend stickiness, threshold controls, and regime-shaded candlestick chart for MSFT" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>Reading the Panel</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Regime badge</strong> — The current regime (Bull / Bear / Sideways) as of the most recent bar.</li>
        <li><strong>Smoothed next-bar estimate</strong> — Given today's regime, the estimated probability that the next bar is Bull, Sideways, or Bear. The displayed <strong>n</strong> is the number of observed transitions behind that row; small n means low confidence. This is a base-rate tendency, <em>not</em> a price prediction.</li>
        <li><strong>Estimated stickiness</strong> — How likely the current regime label is to persist (High ≥ 80%, Moderate ≥ 60%, otherwise Low/choppy). Because consecutive lookback windows overlap, high persistence is partly mechanical and does not mean the next price will be flat.</li>
        <li><strong>Current log move</strong> — Shows the exact lookback return being compared with the threshold. If it is near the boundary, small lookback or threshold changes can legitimately flip the current classification and switch which matrix row is displayed.</li>
        <li><strong>Regime shading</strong> — The chart background behind the candles is tinted by regime (green Bull, rose Bear, faint grey Sideways) so you can see how regimes line up with price.</li>
      </ul>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>How the Labeling Works</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Before the model can estimate probabilities it must first label every bar. For each bar on the chart the
        model asks one question: <em>"What is the log-return over the past N bars?"</em> The
        answer to that one question determines the regime label for that bar. The two controls — Lookback and
        Move Threshold — together define what N is and what "enough of a move" means.
      </p>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>Move Threshold (%)</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The move threshold is the <strong>minimum log-return percentage that counts as a real directional move</strong>.
        Think of it as the signal filter sitting between raw price data and the model. Here is the exact rule applied
        to every bar:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li>Price rose more than <em>+threshold%</em> over the lookback window → bar is labeled <span style={{ color: 'var(--pos)' }}><strong>Bull</strong></span></li>
        <li>Price fell more than <em>−threshold%</em> over the lookback window → bar is labeled <span style={{ color: 'var(--neg)' }}><strong>Bear</strong></span></li>
        <li>Price moved <em>less than ±threshold%</em> in either direction → bar is labeled <strong>Sideways</strong></li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        The threshold does not affect the chart directly — it affects how the data going <em>into</em> the model is
        classified, which in turn changes every probability the model produces.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The classification is intentionally a hard boundary. For example, +4.9% is Sideways at a 5% threshold,
        while +5.1% is Bull. Changing the lookback also changes the historical comparison price, so the current
        move does not have to rise smoothly as the lookback increases. Use the current log-move readout to see
        when the model is close to this boundary.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Raise the threshold</strong> → the bar for "meaningful move" is set higher. More bars land inside
          the ±threshold band and are called Sideways. Fewer bars qualify as Bull or Bear. The model becomes more
          conservative — it takes a larger, clearer trend to call a regime directional. The transition probabilities
          become smoother and less reactive because the model has seen fewer regime changes to learn from.
        </li>
        <li>
          <strong>Lower the threshold</strong> → the bar is set lower. Smaller moves count as Bull or Bear. Almost
          every bar has <em>some</em> directional tilt, so Sideways becomes rare and the regime flips more often.
          The model becomes more sensitive to short-term price wiggles and the forecast can appear choppy or
          unreliable if the threshold is too small.
        </li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Practical test:</strong> after loading a ticker, open the <strong>Advanced</strong> panel and check
        how often each regime appears (the long-run base rate). A well-calibrated threshold produces a <em>mix</em>
        of all three regimes. If the base rate shows 80%+ Sideways, the threshold is too high — lower it. If
        Sideways is near zero and the regime badge flips every few bars, the threshold is too low — raise it.
      </p>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>Lookback (bars)</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The lookback sets <strong>how far back the model measures the price move</strong> for each bar. A lookback
        of 20 means: "Compare today's close to the close 20 bars ago." On a daily chart, 20 bars is approximately
        one calendar month; 50 bars is approximately one quarter.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Short lookback (e.g., 10 bars)</strong> → the model measures short-term momentum. It reacts
          quickly — a single strong week can flip the regime. Labels are noisier and regime changes are more
          frequent. Useful for more active, shorter-horizon analysis.
        </li>
        <li>
          <strong>Long lookback (e.g., 50 bars)</strong> → the model measures medium-term trend. It reacts
          slowly — a small dip inside a broader uptrend does not flip the regime. Labels are smoother and
          stickier. Useful for understanding the macro trend behind day-to-day noise.
        </li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        On weekly charts the same numbers apply, but each "bar" is a week, so a 20-bar lookback covers about
        five months rather than one month. When you switch between daily and weekly, consider rescaling the
        lookback accordingly.
      </p>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>How Lookback and Threshold Work Together</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        This is the most important thing to understand: <strong>lookback and threshold are not independent
        knobs — they must be matched to each other</strong>. The reason is straightforward: a longer lookback
        naturally accumulates a larger price move. Over 50 days SPY might move 10–12%; over 10 days it might
        only move 2–3%. If you use a long lookback with a small threshold, nearly every 50-day window will
        exceed the threshold and the model sees almost no Sideways. If you use a short lookback with a large
        threshold, almost every 10-day window is too small to exceed it and everything becomes Sideways.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        A simple way to think about it: <em>the threshold should be set to roughly the "normal" expected move
        for that asset over that lookback period</em>. Moves larger than normal are directional (Bull/Bear);
        moves smaller than normal are noise (Sideways). Because "normal expected move" grows with the lookback,
        the threshold should grow with it too.
      </p>

      <p style={{ marginBottom: '0.5rem' }}><strong>Example — SPY on a daily chart:</strong></p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Lookback 20 / Threshold 5%</strong> — over one month, SPY moving more than ±5% is a meaningful
          directional month. Months that drift sideways stay inside the band. This produces a healthy mix of Bull,
          Bear, and Sideways labels. <em>(Default — good starting point for SPY/QQQ.)</em>
        </li>
        <li>
          <strong>Lookback 20 / Threshold 2%</strong> (threshold too low) — almost every month moves more than
          ±2% in some direction, so nearly every bar becomes Bull or Bear. Sideways nearly disappears. The regime
          flips constantly and the forecast is noisy.
        </li>
        <li>
          <strong>Lookback 50 / Threshold 5%</strong> (threshold too low for the longer window) — over a full
          quarter, SPY almost always moves more than ±5% in one direction. Again, Sideways nearly disappears.
          Raise the threshold to 8% and the distribution becomes balanced again.
        </li>
        <li>
          <strong>Lookback 10 / Threshold 8%</strong> (threshold too high for the shorter window) — SPY rarely
          moves 8% in just 10 days, so nearly every bar is Sideways. The model has nothing to distinguish.
          Drop the threshold to 3% and it works well again.
        </li>
      </ul>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>Recommended Starting Points</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The three built-in presets (10 / 3%, 20 / 5%, 50 / 8%) are designed so the threshold scales with the
        lookback. They are good starting points for most broad market ETFs and large-cap stocks. For more
        volatile assets, shift both numbers up together:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Broad ETFs / indices</strong> (SPY, QQQ, DIA) — use presets as-is (20 / 5% is the default)</li>
        <li><strong>Large-cap individual stocks</strong> — 20 / 6–8% or 50 / 10%</li>
        <li><strong>Sector ETFs / mid-cap stocks</strong> — 20 / 8% or 50 / 12%</li>
        <li><strong>High-volatility stocks / small-cap / commodities</strong> — 20 / 10–15% or 50 / 15–20%</li>
        <li><strong>Low-volatility income funds</strong> (CEFs, covered-call ETFs) — 20 / 3% or 10 / 2%</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Always verify against the output: after loading, open <strong>Advanced</strong> and check that the
        long-run base rate shows a reasonable split across all three regimes. If one regime dominates above
        ~70%, adjust the threshold (down if too much Sideways, up if too little) until the distribution looks
        balanced for that asset.
      </p>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>Advanced Details</h4>
      <p style={{ marginBottom: '1rem' }}>
        Click <strong>Advanced</strong> to reveal the full 3×3 <strong>smoothed transition matrix</strong>
        (rows = today's regime, columns = next bar; each row sums to 100% and the diagonal is persistence) and the
        <strong> long-run base rate</strong> — the share of time price spends in each regime over the long run if
        these odds hold. Each row shows its observed transition count (n). A small Jeffreys prior adds 0.5 to
        each possible outcome so rows with little history do not jump to misleading 0% or 100% estimates; n=0
        is prior-only. The base rate is solved from the smoothed matrix and is a backdrop for comparison, not a forecast.
      </p>
    </div>
  )
}

export function DistCompareHelp() {
  const heading = { color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }
  const list = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }
  return (
    <div>
      <h2>Distribution Compare</h2>
      <p style={{ marginBottom: '1rem' }}>
        Distribution Compare runs two or three funds, or two or three whole baskets, side by side over the same period
        with the same withdrawals, and shows which one lasts longer and leaves you better off. It answers questions like
        <em> &ldquo;If I put $50,000 into an income fund or a growth fund and take $300 a month, which comes out
        ahead?&rdquo;</em>
      </p>
      <p style={{ marginBottom: '1rem' }}>
        There are two tabs. <strong>Funds</strong> compares single tickers. <strong>Portfolios</strong> compares baskets:
        a saved portfolio or a list of tickers on each side.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/dist-compare/Screenshot 2026-05-09 123641.jpg" alt="Distribution Compare analysis" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={heading}>Funds tab</h3>
      <ul style={list}>
        <li><strong>Mode</strong> - <strong>Historical</strong> replays actual prices and distributions;
          <strong> Simulation</strong> projects forward in a <strong>Neutral</strong>, <strong>Bullish</strong> or
          <strong> Bearish</strong> market.</li>
        <li><strong>Compare</strong> - Income vs Growth, Income vs Income, or Growth vs Growth. This sets which fund is
          treated as the income side and which as the growth side.</li>
        <li><strong>Fund A and Fund B</strong> - type a ticker (your holdings are suggested) and select
          <strong> Lookup</strong>. Set the <strong>Investment</strong>, optionally a <strong>Yield Override</strong>
          (leave blank to use the detected yield), and whether to <strong>Reinvest excess dividends (DRIP)</strong>.
          With DRIP off, income left after the withdrawal builds up as cash.</li>
        <li><strong>+ Add Benchmark (Fund C)</strong> - adds a third fund to compare against.</li>
      </ul>

      <h3 style={heading}>Portfolios tab</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A forward simulation of one basket against another, in the market you pick. For each side (A, B, and optionally C
        with <strong>+ Add Third Side</strong>):
      </p>
      <ul style={list}>
        <li><strong>Portfolio</strong> - one of your saved portfolios, using its <strong>Actual $ amounts</strong>, or an
          <strong> Even split</strong> of a total you enter.</li>
        <li><strong>Manual tickers</strong> - your own list, with a dollar amount per ticker or an even split of a total.</li>
        <li><strong>Role</strong> - Income or Growth, which decides how withdrawals are funded (see below), and DRIP on or off.</li>
        <li><strong>Exclude penny stocks from portfolios</strong> - drops portfolio holdings priced under the amount you
          set; an even split spreads across the rest. Manual tickers are not affected.</li>
      </ul>

      <h3 style={heading}>Withdrawals (both tabs)</h3>
      <ul style={list}>
        <li><strong>Fixed Amount</strong> - the same dollar amount every month.</li>
        <li><strong>Percentage of Current Value</strong> - a yearly percentage of what the fund or basket is worth at the time.</li>
        <li><strong>4% Rule (of cost)</strong> and <strong>8% Rule (of cost)</strong> - 4% or 8% of each side&apos;s
          starting cost every year, whatever it is worth later.</li>
        <li><strong>Dynamic (Reduce on Drawdown)</strong> - a fixed amount that is cut by the percentage you set while the
          value is below a share of the starting amount.</li>
        <li><strong>Cash Flow Plan</strong> - takes the withdrawals from one of your Cash Flow &amp; Sustainability plans.
          <strong> Portfolio must fund</strong> chooses all expenses or only the expenses left after your additional income;
          the page shows the normalized monthly need, and future simulations follow the plan month by month.</li>
        <li><strong>Inflation adjust</strong> - raises the withdrawal each year by the rate you enter (not offered with a
          Cash Flow Plan, which has its own schedule).</li>
        <li><strong>Duration</strong> - 1 to 20 years; Historical mode also offers <strong>Max</strong>.</li>
        <li><strong>Cash Wedge ($)</strong> - a cash reserve given to the growth side. Its withdrawals come from the
          wedge first, then from distributions, and only then from selling shares. Not used for Income vs Income.</li>
      </ul>

      <h3 style={heading}>Results</h3>
      <ul style={list}>
        <li><strong>Grade panel</strong> - the winner, each side&apos;s letter grade, and recap cards for the winner and
          loser: Total Value, End Portfolio, Distributions, Withdrawn, Starting and Ending Shares, Total ROI, and whether
          (and in which month) it ran out. The metrics table compares investment, shares at the start and end, shares
          bought and sold, total distributions and withdrawals, final and total value, total ROI, how often income
          covered the withdrawal, max drawdown, recovery time, Ulcer Index, whether it ran out, and the cash wedge.</li>
        <li><strong>What Drove the Result</strong> (when a side holds more than one ticker) - how far the winner leads and why. It splits the lead into
          each ticker&apos;s profit or loss and any difference in starting capital or cash, then lists the tickers that
          widened the lead and the ones that helped the runner-up narrow it. <strong>Best Performers</strong> and
          <strong> Worst Performers</strong> show each basket&apos;s top and bottom holdings. Their return counts ending
          value, distributions, funded withdrawals and cash kept, not price alone.</li>
        <li><strong>Charts</strong> - portfolio value, total value, cumulative distributions, share count (single funds),
          and price over time, for every side on the same axes.</li>
        <li><strong>Monthly tables</strong> - one per side: price, shares, portfolio value, distribution per share,
          income, withdrawal, cash wedge drawn and balance, cash accumulated (DRIP off), excess or shortfall, shares
          bought or sold, growth or loss, cumulative income and ROI. Red rows are months where income did not cover the
          withdrawal.</li>
      </ul>

      <h3 style={heading}>Saving and exporting</h3>
      <ul style={list}>
        <li><strong>Save Setup</strong> (Funds tab) - saves the funds and settings as a named chip; click the chip to reload it.</li>
        <li><strong>Save Scenario</strong> - keeps up to three results (S1 to S3) to compare; <strong>Clear Scenarios</strong> removes them.</li>
        <li><strong>Export to Excel</strong> - the monthly tables for every fund.</li>
      </ul>
    </div>
  )
}

// The metric / Saved / Options / Download toolbar is the same on ETF Comparer,
// Stock Comparer and the Returns tab of Stock & ETF Analysis, so all three
// help sections share this explanation. `page` is 'etf' | 'stock' | 'analysis'.
function ChartToolbarHelp({ page }) {
  const h3 = { color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }
  const list = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }
  const comparer = page !== 'analysis'
  return (
    <>
      <h3 style={h3}>Chart Toolbar: Metric, Saved, Options and Download</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        {comparer
          ? 'Three menus sit to the right of the ticker box, and a Download button sits at the right end of the period row inside the chart.'
          : 'On the Returns tab the four buttons sit in a row above the return-mode buttons.'}
        {' '}The same toolbar appears on ETF Comparer, Stock Comparer and the Returns tab of Stock &amp; ETF Analysis.
      </p>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.4rem' }}>Metric menu — what the chart plots</h4>
      <HelpScreenshot
        src="./help-screenshots/etf-comparer/metric-menu.png"
        alt="The metric menu open, listing Total Return (%), Total Return, Growth of $10K, Stock Price (%), Stock Price, Dividends (TTM), Dividend Growth and Dividend Growth (YoY)"
      />
      <ul style={list}>
        <li><strong>Total Return (%)</strong> — percentage change with dividends reinvested. The return-mode buttons (Total Return, Price + Divs, Both, All Three, All Four) choose which lines are drawn.</li>
        <li><strong>Total Return</strong> — the dividend-adjusted share price in dollars. The last point equals today&apos;s price; earlier points are lower by the dividends reinvested since, the way an &quot;adjusted close&quot; works.</li>
        <li><strong>Growth of $10K</strong> — what $10,000 invested at the start of the visible window would be worth. It follows the return-mode buttons too, and replaces the old % / Index toggle.</li>
        <li><strong>Stock Price (%)</strong> — share-price change only, dividends ignored (the Price Only mode).</li>
        <li><strong>Stock Price</strong> — each ticker&apos;s actual share price in dollars (the Actual Price mode).</li>
        <li><strong>Dividends (TTM)</strong> — dividends paid per share over the trailing twelve months, drawn as steps that move when a payment is made. It uses each ticker&apos;s full payment history, so the first day of the window already counts the year before it. Each date sums the payments the ticker&apos;s own schedule implies (4 for quarterly, 12 for monthly), so a payment that arrives a few days earlier or later than last year does not briefly show five quarters or three.</li>
        <li><strong>Dividend Growth</strong> — percentage change in the TTM dividend since the start of the visible window.</li>
        <li><strong>Dividend Growth (YoY)</strong> — the TTM dividend against the TTM one year of payments earlier. It stays blank until a ticker has two years of dividends; a note under the chart names any ticker in that position or with no dividends at all.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Clicking <strong>Price Only</strong> or <strong>Actual Price</strong> on the return-mode row switches the metric to Stock Price (%) or
        Stock Price; clicking any other mode returns to a percentage chart.
        {comparer
          ? ' The Reinvest slider applies to Total Return (%), Growth of $10K and Total Return.'
          : ' On this page the Reinvest slider applies to the All Three and All Four modes.'}
      </p>
      {comparer && (
        <HelpScreenshot
          src="./help-screenshots/etf-comparer/dividends-ttm.png"
          alt="Dividends (TTM) chart for SPY, QQQ and SCHD drawn as step lines, with value badges of $7.58, $3.09 and $1.06 on the right-hand scale"
          caption="Dividends (TTM): each step is a payment; the badges show the current trailing-twelve-month dividend per share."
        />
      )}

      <h4 style={{ marginTop: '1rem', marginBottom: '0.4rem' }}>Right-hand scale and value badges</h4>
      <ul style={list}>
        <li>The value scale is on the right-hand side of the chart, and percentage scales show a sign (+20.00%, 0.00%, −5.00%).</li>
        <li>With <strong>Labels</strong> on, each line ends in a badge in its own color showing its last visible value. Badges are nudged apart so they never sit on top of each other{page === 'stock' ? '; on MAX and ALL each badge adds the CAGR' : ''}.</li>
        <li>Turn off <strong>Scale on Right</strong> in Options to move the scale back to the left, with its axis title.</li>
      </ul>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.4rem' }}>1D and 5D</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>1D</strong> and <strong>5D</strong> chart intraday bars (5-minute and 15-minute) measured from the previous session&apos;s close,
        with nights and weekends hidden so the sessions sit side by side. A dividend that goes ex inside the window is counted on
        the bar where the price drops. Custom dates and range-slider zoom are day-based, so they do not apply to these two windows,
        and the Sharpe and Sortino columns stay blank because they need daily returns.
      </p>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.4rem' }}>Saved comparisons</h4>
      <HelpScreenshot
        src="./help-screenshots/etf-comparer/saved-menu.png"
        alt="The Saved menu showing Save Current Comparison and two saved comparisons, SPY, QQQ, VOO (Total Return (%), 1Y) and VTI, SCHD, VOO (Dividend Growth, 5Y), each with rename and delete icons"
      />
      <ul style={list}>
        <li><strong>+ Save Current Comparison</strong> saves the tickers with the metric, period, return mode and Reinvest %. It is named after its tickers.</li>
        <li>Click a saved comparison to load it{page === 'analysis' ? ' (the first ticker becomes the primary ticker and the rest become comparison chips)' : ''}.</li>
        <li>The pencil renames it (Enter saves, Esc cancels). The trash can asks for <strong>Delete</strong> or <strong>Keep</strong> before removing it.</li>
        <li>Saved comparisons are stored in the app&apos;s database, so they survive restarts and updates and are part of database backups. Each screen keeps its own list.</li>
      </ul>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.4rem' }}>Options</h4>
      <HelpScreenshot
        src="./help-screenshots/etf-comparer/options-menu.png"
        alt="The Options menu with switches for Labels, Date Picker, Range Slider, Log Scale, Unified Hover and Scale on Right, then Print, View full screen, Download to Excel, Download to CSV, Download to Google Sheets and Download Image"
      />
      <ul style={list}>
        <li><strong>Labels</strong> — the value badges at the end of each line.</li>
        <li><strong>Date Picker</strong> — shows or hides the start and end date boxes beside the periods.</li>
        <li><strong>Range Slider</strong> — the strip under the chart; drag its handles to zoom into part of the window.</li>
        <li><strong>Log Scale</strong> — a logarithmic scale. It turns on by itself (shown as &quot;Auto&quot;) when the visible range is extreme; it does not apply to the dividend metrics.</li>
        <li><strong>Unified Hover</strong> — one hover box listing every line at the hovered date, highest first.</li>
        <li><strong>Scale on Right</strong> — the value scale on the right (on by default) or the left.</li>
        <li><strong>Print</strong> — prints the chart on a white background (the range slider is left off the page).</li>
        <li><strong>View full screen</strong> — fills the screen with the chart. Press Esc or click <strong>Exit Full Screen</strong> to return.</li>
        <li><strong>Download to Excel</strong> / <strong>Download to CSV</strong> — the plotted data for the visible window: a Date column, then one column per line, in the chart&apos;s unit (% or $).</li>
        <li><strong>Download to Google Sheets</strong> — copies the same table and opens a new blank Google Sheet in your browser. Click cell A1 and paste (Ctrl+V); the columns split into cells.</li>
        <li><strong>Download Image</strong> — a PNG of the chart as shown on screen.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Download</strong> button offers the same four downloads in one click.
        {comparer && <> <strong>Full Width »</strong> beside the page title removes the page&apos;s width limit so the chart can use the whole window.</>}
      </p>
    </>
  )
}

export function ETFComparerHelp() {
  return (
    <div>
      <h2>ETF Comparer</h2>
      <p style={{ marginBottom: '1rem' }}>
        ETF Comparer lets you compare up to seven ETFs side-by-side using an interactive return chart,
        a customizable data table, a distribution history chart, an average return bar chart, and a multi-period comparison table.
        It is designed for a direct head-to-head comparison of ETF return history, yield, distribution patterns, and fund characteristics.
      </p>

      <HelpScreenshot
        src="./help-screenshots/etf-comparer/return-chart.png"
        alt="ETF Comparer comparing SPY, QQQ and SCHD over 1Y: the metric, Saved and Options menus beside the ticker box, the period row with date boxes and a Download button, and the Total Return (%) chart with its scale on the right and a colored value badge at the end of each line"
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Adding Tickers</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Type one or more ETF tickers (comma- or space-separated) in the input field and press <strong>Add</strong> or Enter.</li>
        <li>Each ticker appears as a chip below the input. Click the × on a chip to remove it.</li>
        <li>Up to seven tickers can be loaded simultaneously.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Return Chart</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Period</strong> — 1D, 5D, 1M, 3M, 6M, YTD, 1Y, 2Y, 3Y, 4Y, 5Y, 10Y, MAX (the window all selected ETFs share) or ALL (every ETF&apos;s full history). The date boxes beside the periods set a custom window.</li>
        <li><strong>Metric</strong> — the menu beside the ticker box picks what is plotted: Total Return (%), Total Return, Growth of $10K, Stock Price (%), Stock Price, Dividends (TTM), Dividend Growth or Dividend Growth (YoY). See the toolbar section below.</li>
        <li><strong>Return Mode</strong> — choose Total Return (price + reinvested dividends), Price Only (relative share-price change, indexed to the period start), Actual Price (each ETF's real dollar share price, not a relative return), Price + Dividends (cash), Both (total and price), All Three, or All Four traces per ticker.</li>
        <li><strong>Reinvestment %</strong> — adjustable slider from 0% (all dividends taken as cash) to 100% (all dividends reinvested). Only applies to the blended trace in applicable modes.</li>
        <li><strong>Refresh</strong> — fetches fresh market data instead of the copy cached for the last few minutes.</li>
      </ul>

      <ChartToolbarHelp page="etf" />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Distribution History</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The Distribution History section appears below the main return chart. It shows one ETF at a time so the monthly
        distribution bars stay readable when several ETFs are loaded. Use the ticker buttons to switch which ETF is shown,
        or use <strong>Hide Chart</strong> to collapse the section.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        Distribution amounts and expected yield prefer supported official issuer sites when available. For NEOS funds,
        Goldman Sachs funds such as GPIQ and GPIX, and other supported families, the chart and expected yield use fund-site
        data first and fall back to Yahoo Finance when official data is unavailable. The source label shows where the chart
        data came from.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        When the chart is in <strong>Yield %</strong> mode, an <strong>Annual / Monthly</strong> toggle appears.
        <em>Monthly</em> shows each distribution's per-period yield (distribution ÷ price × 100).
        <em>Annual</em> uses a rolling completed distribution cycle—four payments for quarterly funds,
        twelve months for monthly funds, and the equivalent cycle for other schedules. This keeps one
        unusually high or low payment from distorting the annual yield. Switching back to
        <strong>$ Amount</strong> mode resets the toggle to Monthly automatically.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/etf-comparer/distribution-history.jpg" alt="ETF Comparer distribution history chart" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Comparison Table</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A sortable table shows live market data for each ticker. Symbol and Fund Name columns are always visible;
        all other columns are optional. Click <strong>Indicators</strong> to open the column picker and toggle which fields appear.
        Available columns include: stock price, daily % change, assets under management, expense ratio, PE ratio,
        expected dividend yield, dividend yield, expected yield source, volume, dollar volume, open price, 1Y CAGR,
        52-week high/low, issuer, category, max drawdown, and <strong>Ret vs Yld</strong>.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Expected Div. Yield</strong> is a forward-looking estimate based on official issuer distribution rates,
        official distribution history, saved provider data, or Yahoo Finance fallback data, depending on what is available.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Ret vs Yld</strong> compares each ETF's 1-year total return to its expected dividend yield.
        <strong> Good</strong> (green) means the 1-year return exceeds the yield — price appreciation is contributing
        value on top of the income. <strong>Poor</strong> (red) means the yield exceeds the 1-year return — the price
        declined enough over the past year to offset more than the dividend provided. Hover a cell for the exact
        return, yield, and spread values. This column is on by default and can be hidden via the Indicators menu.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/etf-comparer/comparison-table.jpg" alt="ETF Comparer comparison table" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Average Return Bar Chart</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the comparison table, a grouped bar chart shows average annualized returns for each ticker
        across standard time windows (year-to-date, 1Y, 5Y, 10Y, and inception where available). This makes it easy to spot which ETF has led
        or lagged across different horizons at a glance.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        Use <strong>Download CSV</strong> to export the Average Return table. Exported return columns include
        <strong> Return (%)</strong> in the heading so values such as 19.27 are clearly understood as 19.27%.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/etf-comparer/average-returns.jpg" alt="ETF Comparer average return bar chart and multi-period table" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Multi-Period Table</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A tabular summary shows the same available average-return windows for each ticker. Blank cells mean that ticker
        does not have enough history or aligned data for that period.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>When to Use It</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li>Use ETF Comparer when you want to evaluate several ETFs head-to-head with full return history and fund metrics.</li>
        <li>Use Stock Comparer for the same workflow applied to individual stocks, with stock-specific fundamentals (market cap, PE, PEG, margins, etc.).</li>
        <li>Use Security Research for a single-ticker quick lookup.</li>
        <li>Use ETF/Stock Analysis when you need technical indicators, drawing tools, or a reinvestment-rate simulation for a single ticker.</li>
      </ul>
    </div>
  )
}

export function EtfOverlapHelp() {
  return (
    <div>
      <h2>ETF Overlap</h2>
      <p style={{ marginBottom: '1rem' }}>
        ETF Overlap answers one question before you buy a second fund: how much of it do you
        already own? Enter two fund tickers and the page compares what each one holds, by
        weight. Two funds can share most of their tickers and still be quite different
        investments, or look different by name and turn out to be nearly the same basket.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Each ticker box also lists the funds in the portfolio you are currently viewing: click
        the box or its ▾, type to narrow the list, and pick one. Any other ticker can still be
        typed in. A collapsed <strong>What everything on this screen means</strong> panel at the
        top of the page explains each number and control.
      </p>
      <HelpScreenshot
        src="./help-screenshots/etf-overlap/pick-funds.png"
        alt="The Pick two funds card with SPYI entered as Fund A and QQQI as Fund B, Swap and Compare buttons, and six popular pairs underneath"
        caption="Type two tickers and press Compare, or click a popular pair to run it straight away."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How the Overlap Is Calculated</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        For every holding both funds own, the smaller of the two weights is taken, and those
        values are added up. If one fund holds 8% Apple and the other 0.5%, the two share 0.5%
        of Apple, not 8%. A result of 40% means about two-fifths of each fund sits in the same
        names at similar size.
      </p>
      <HelpScreenshot
        src="./help-screenshots/etf-overlap/overlap-summary.png"
        alt="SPYI vs QQQI: a diagram with 414 holdings only in SPYI, 88 shared and 15 only in QQQI, a 54% overlap by weight, and 88 overlapping holdings"
        caption="SPYI and QQQI share 88 holdings worth 54% of each fund. Almost all of QQQI (95%) is in companies SPYI also owns; only about half of SPYI is in companies QQQI owns."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>What the Page Shows</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>Overlap by weight</strong> — the headline number, with a diagram counting the holdings only in the first fund, in both, and only in the second.</li>
        <li><strong>Weight in shared names</strong> — for each fund, how much of it is invested in companies the other fund also holds, whatever the size.</li>
        <li><strong>Sector drift</strong> — one bar per sector. A bar to the left means the first fund is heavier in that sector; to the right, the second. Hover a bar to see both funds' weights and the difference.</li>
        <li><strong>Overweight / underweight</strong> — the individual holdings where the two funds differ most.</li>
        <li><strong>Holdings table</strong> — switch between shared holdings and those held by only one fund. Each row shows the holding's sector and industry beside both weights. Search by ticker or name, set a minimum weight, filter by sector or industry, and click a column heading to sort.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/etf-overlap/sector-drift.png"
        alt="The Sector drift chart for SPYI vs QQQI with the Financials row highlighted and a readout showing SPYI 12.3%, QQQI 0.2%, and a difference of -12.0%"
        caption="Sector drift with the pointer on Financials: SPYI holds 12.3% and QQQI 0.2%, so the bar points left, toward SPYI."
      />
      <HelpScreenshot
        src="./help-screenshots/etf-overlap/over-underweight.png"
        alt="Two lists side by side: SPYI overweight led by JPM at +1.5%, and SPYI underweight led by MU at -2.8%"
        caption="The holdings behind the difference. Each line gives both funds’ weights, so a name one fund does not hold at all reads as 0.0%."
      />
      <HelpScreenshot
        src="./help-screenshots/etf-overlap/holdings-table.png"
        alt="The filter bar, the Shared, Only SPYI and Only QQQI tabs, and the first ten shared holdings with their sector, industry, both weights and overlap"
        caption="Shared holdings, largest overlap first. The Overlap column is the smaller of the two weights."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Reading the Result</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>The overlap can be a minimum.</strong> Holdings come from the same look-through data as the Diversification page. Where a fund publishes only its largest positions, the rest cannot be matched, and the page says how much of the fund is disclosed. The true overlap may then be higher.</li>
        <li><strong>Cash and option positions are left out.</strong> Option-income funds file Treasury bills and option legs alongside their stocks. Two funds that both hold Treasury bills do not share an investment, so those rows are reported separately and not compared.</li>
        <li><strong>Wrapper funds are opened up.</strong> A fund that mostly holds another ETF is compared on that ETF's holdings.</li>
        <li><strong>Sector and industry fill in shortly after the first comparison.</strong> They are looked up in the background for each fund's 60 largest holdings the first time it is compared, and remembered afterwards. Smaller holdings show a dash.</li>
        <li><strong>A single stock or a money-market fund cannot be compared</strong> — it has no holdings list. If a real fund reports no holdings data, its holdings can be entered on Fund Definitions.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/etf-overlap/partial-disclosure.png"
        alt="JEPI vs JEPQ showing a 15% overlap with a warning underneath that only 40.4% of JEPI and 64.3% of JEPQ is disclosed"
        caption="JEPI and JEPQ publish only their largest positions here, so the 15% is a minimum and the page says so."
      />
      <HelpScreenshot
        src="./help-screenshots/etf-overlap/no-stock-holdings.png"
        alt="A message reading: KGLD holds only cash, Treasury bills and option positions, so it has no stock holdings to compare"
        caption="A fund with nothing to compare gets a plain explanation in place of a result."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>When to Use It</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li>Use ETF Overlap to check whether two funds duplicate each other before holding both.</li>
        <li>Use ETF Comparer to compare the same funds on returns, yield and distributions.</li>
        <li>Use Diversification to see the combined look-through of your whole portfolio.</li>
      </ul>
    </div>
  )
}

export function StockComparerHelp() {
  return (
    <div>
      <h2>Stock Comparer</h2>
      <p style={{ marginBottom: '1rem' }}>
        Stock Comparer lets you compare up to seven individual stocks side-by-side using an interactive return chart,
        a customizable data table, an average return bar chart, a multi-period comparison table,
        a distribution history chart, and a Key Fundamentals card panel showing 24+ metrics per stock.
        It mirrors the ETF Comparer layout but uses stock-specific columns and fundamentals.
      </p>

      <HelpScreenshot
        src="./help-screenshots/stock-comparer/return-chart.png"
        alt="Stock Comparer comparing AAPL, MSFT and KO over 5Y: the metric, Saved and Options menus beside the ticker box and the Cumulative Total Return (%) chart with its scale on the right and value badges at the end of each line"
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Adding Tickers</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Type one or more stock tickers (comma- or space-separated) and press <strong>Add</strong> or Enter.</li>
        <li>Each ticker appears as a colored chip. Click × to remove it.</li>
        <li>Up to seven tickers can be compared simultaneously.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Return Chart</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Identical controls to ETF Comparer: period selector (1D–ALL), the metric menu, return mode (Total Return, Price Only, Actual Price, Price + Divs, Both, All Three, All Four),
        and the reinvestment % slider. Actual Price charts each stock&apos;s real dollar share price instead of a relative return.
      </p>

      <ChartToolbarHelp page="stock" />
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/stock-comparer/distribution-history.jpg" alt="Stock Comparer distribution history chart" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Comparison Table</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Symbol and Company Name are always visible. Optional columns include stock-specific fields not available for ETFs:
        market cap, forward PE, PEG ratio, dividend growth rate, and EPS (TTM), in addition to the common fields
        (price, daily % change, PE ratio, dividend yield, volume, dollar volume, open, 1Y CAGR, beta, payout ratio,
        debt/equity, 52-week high/low, sector, industry, max drawdown, revenue, profit margin).
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/stock-comparer/comparison-table.jpg" alt="Stock Comparer comparison table" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Average Return Bar Chart &amp; Multi-Period Table</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Same as ETF Comparer — grouped bar chart of 1Y/3Y/5Y/10Y annualized returns and a tabular multi-period summary.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/stock-comparer/average-returns.jpg" alt="Stock Comparer average return bar chart and multi-period table" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Distribution History</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The Distribution History section shows up to three years of dividend payments for each stock as a bar chart.
        Use the ticker buttons to switch which stock is displayed, or use <strong>Hide Chart</strong> to collapse the section.
        Bars are colored green when the dividend amount is at or above the rolling average, and blue when below.
        Data is sourced from Yahoo Finance, and the source label is shown in the top-right corner of the chart.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        When the chart is in <strong>Yield %</strong> mode, an <strong>Annual / Monthly</strong> toggle appears.
        <em>Monthly</em> shows each payment's per-period yield (distribution ÷ price × 100).
        <em>Annual</em> multiplies by 12 to approximate an annualized rate for direct comparison across payers
        with different frequencies. Switching back to <strong>$ Amount</strong> resets to Monthly.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Key Fundamentals Cards</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the charts and table, each loaded stock gets a fundamentals card showing 24 metrics organized into groups:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Size &amp; Valuation</strong> — Market Cap, Enterprise Value, Trailing PE, Forward PE, PEG Ratio, Price/Book, Price/Sales, Beta.</li>
        <li><strong>Profitability</strong> — Revenue, Net Income, Free Cash Flow, EBITDA, Gross Margin, Operating Margin, Profit Margin, Revenue Growth.</li>
        <li><strong>Balance Sheet</strong> — Total Cash, Total Debt, Debt/Equity.</li>
        <li><strong>Dividend</strong> — Dividend Yield, Payout Ratio, Dividend Growth Rate.</li>
        <li><strong>52-Week Range</strong> — 52-Wk Low and 52-Wk High.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Dividend yield in the fundamentals card is computed from trailing twelve-month dividends divided by current price,
        which avoids scaling inconsistencies in the data provider's reported yield field.
      </p>
    </div>
  )
}

export function StockValuationHelp() {
  const imgStyle = { maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }
  const h3 = { color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }
  return (
    <div>
      <h2>Stock Valuation (DCF)</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Stock Valuation screen estimates what a stock is <strong>worth</strong> and tells you whether
        today's price is <strong>undervalued, fairly valued, or overvalued</strong>. Type a ticker and it
        shows a 12-month target from analysts&apos; earnings estimates, a conservative intrinsic value, a
        margin-of-safety price and a one-year range of likely prices, then a plain over/under verdict and a full
        ratio scorecard. It is built for operating companies;
        funds (ETFs, CEFs, mutual funds, BDCs) are turned away because a company DCF doesn't apply to them.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/stock-valuation/verdict-and-intrinsic-value.jpg" alt="Stock Valuation verdict banner, intrinsic-value method table, implied-price chart, and editable DCF assumptions" style={imgStyle} />
      </div>

      <h3 style={h3}>Fair Value: Target, Intrinsic Value and One-Year Range</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The block under the verdict answers two different questions, kept apart on purpose:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li><strong>12-month target</strong> — where analysts&apos; earnings estimates point. Earnings for the next 12
          months (this fiscal year&apos;s and next year&apos;s estimates, blended by date) times a P/E that is
          three-quarters today&apos;s and one-quarter the stock&apos;s own typical forward P/E over ten years. That value
          is rolled forward a year at the cost of equity, less the dividends paid. When growth is over 40%, it uses
          earnings midway between this fiscal year and the next 12 months; for deep cyclicals, halfway to mid-cycle
          earnings. The range uses analysts&apos; lowest and highest estimates. Wall Street&apos;s own average target is
          shown beside it for comparison.</li>
        <li><strong>Intrinsic value</strong> — a conservative check that does not trust the price. 60% bear / base /
          bull cash-flow scenarios (bear grows at half the base rate, bull at one and a half times) and 40% the
          stock&apos;s own 25th, middle and 75th percentile P/E applied to the same earnings the target uses. Banks skip
          the cash-flow model, and REITs use the sector multiples and dividend model instead.</li>
        <li><strong>Margin-of-safety price</strong> — intrinsic value less 25% for steady businesses, 30% for
          moderately cyclical or growth-with-cyclical-risk ones, and 35% for deep cyclicals.</li>
        <li><strong>Cyclicality score (0–100)</strong> — from how far the company&apos;s earnings have fallen from a peak
          in the last ten years, how often they drop 20% or more in a year, and how cyclical its industry is. A single
          quarter&apos;s one-off charge is smoothed out first.</li>
        <li><strong>One-year range (the cone)</strong> — 90% and middle-half bands of likely prices a year out, from
          the stock&apos;s own volatility (half the last year, half its whole history) with fat tails, centred on the
          return investors usually expect for that much risk, after dividends. The target and intrinsic value do not
          move it. The page also shows how often this stock&apos;s past one-year moves finished inside, below and above
          its range; those years overlap, so treat it as a rough check.</li>
        <li><strong>Stale estimates</strong> — a warning when the price has moved 25% or more in three months but
          analysts&apos; estimates have barely followed.</li>
        <li><strong>The other view</strong> — shown when the price is 15% or more from intrinsic value, because investors
          can reasonably disagree with a conservative model. It works out what today&apos;s price assumes: the cash-flow
          growth it needs at the model&apos;s required return, and the return it implies at the model&apos;s growth. For
          steady, high-quality companies (return on invested capital of 15% or more, or return on equity of 20% or more when
          ROIC isn&apos;t reported; an operating margin of 20% or more unless the return on capital is already high, so
          efficient low-margin businesses like big retailers count; interest covered 8 times or more; a figure Yahoo
          doesn&apos;t report is skipped) it adds a quality-company value at the 10-year
          Treasury yield plus 1.5 points, never under 6%. Deep cyclicals don&apos;t get that lower rate; instead it
          notes the market may be pricing a boom to last, or a downturn to come. When the model says a stock is
          cheap, it shows which method makes the gap and other reasons the price might be right.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        The stock&apos;s typical P/E is rebuilt from Yahoo&apos;s past quarterly estimates, so it is approximate. If Yahoo has
        no estimates for a stock and you saved an Alpha Vantage key in Settings, its estimates are used. Each day&apos;s
        numbers are saved, with the default assumptions only, so the targets can be checked against what happened a
        year later.
      </p>

      <h3 style={h3}>The Verdict Banner</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The banner compares the current price to the intrinsic value above (the sector-multiple blend when there isn&apos;t one) and reads <strong>Undervalued</strong>{' '}
        (more than 15% below fair value), <strong>Fairly Valued</strong> (within ±15%), or{' '}
        <strong>Overvalued</strong>. <strong>Margin of safety</strong> is the discount to fair value — positive
        is a cushion, negative means you're paying a premium. <strong>Confidence</strong> (high / medium / low)
        tells you how much to trust the number — see the accuracy section below.
      </p>

      <h3 style={h3}>Sector Multiples Cross-Check</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The older method stays further down as a cross-check, and as the intrinsic value for companies the methods
        above don&apos;t suit. Up to five methods are computed where the data allows, then blended into one value (the
        surviving low–high range is shown beside it):
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li><strong>Discounted cash flow (≈45% weight)</strong> — projects free cash flow forward, with the
          growth rate <em>fading</em> from the stage-1 rate down to the terminal rate over the horizon, adds a
          Gordon-growth terminal value, discounts it all to today, and bridges to equity value with net cash.
          Carries the most weight when free cash flow is positive; for banks and no-cash-flow names it drops
          out and the multiples carry the estimate.</li>
        <li><strong>Fair forward P/E, P/B, P/S</strong> — a conservative sector "fair" multiple applied to
          forward EPS, book value per share, and sales per share.</li>
        <li><strong>Dividend discount model</strong> — for dividend payers, the present value of the growing
          future dividend stream (Gordon model).</li>
      </ul>

      <h3 style={h3}>Editable DCF Assumptions</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The DCF is pre-filled with the same starting points the scenarios use: growth from analysts&apos; next-year
        revenue or earnings growth (2–25%, at most 5% for deep cyclicals), a discount rate from the cost of equity
        (CAPM on a beta pulled a third of the way to 1, kept between 8% and 13%), 2.5% terminal growth and a 10-year
        horizon. Free cash flow starts from the latest year, or the average year when the latest looks like a one-off,
        grown by analysts&apos; expected earnings growth; deep cyclicals start from the lower of the latest and average
        year. Your edits also drive the base scenario.
        These are <em>starting points, not gospel</em>. Edit any of the four inputs and press{' '}
        <strong>Recompute</strong> to run bull/bear scenarios; the blended value and verdict update live. This
        is the single most useful habit on this screen — see how far the fair value moves when you nudge the
        growth or discount rate, because that swing <em>is</em> the uncertainty.
      </p>

      <h3 style={h3}>Outlier Exclusion &amp; Confidence</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The methods don't always agree. A method that lands wildly out of line with the others — e.g. a sector
        price/sales multiple applied to a very-low-margin company — is flagged <strong>"excluded — outlier"</strong>{' '}
        and dropped from the blend so one wild estimate can't drag the result. The{' '}
        <strong>Confidence</strong> label then reflects how tightly the <em>surviving</em> methods agree:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li><strong>High</strong> — the methods cluster tightly; the fair value is relatively trustworthy.</li>
        <li><strong>Medium</strong> — the methods show meaningful spread; sanity-check before acting.</li>
        <li><strong>Low</strong> — the methods disagree a lot; treat the fair value as a rough signal only and
          lean on the ratio scorecard and your own judgment.</li>
      </ul>

      <h3 style={h3}>The Ratio Scorecard</h3>
      <div style={{ marginBottom: '1rem' }}>
        <img src="./help-screenshots/stock-valuation/ratio-scorecard.jpg" alt="Stock Valuation ratio scorecard: valuation multiples, profitability, financial health, and risk-adjusted returns with section grades and per-metric badges" style={imgStyle} />
      </div>
      <p style={{ marginBottom: '0.75rem' }}>
        Separate from the valuation verdict (is it <em>cheap</em>?), the scorecard grades whether it's a{' '}
        <em>good</em> business (and a safe one). Any ratio Yahoo omits but that can be derived from the
        financial statements is computed (FCF yield, debt ratio, interest coverage, payout/PEG/ROE/ROA
        fallbacks). Each metric is colour-graded against a sector benchmark or standard threshold, and each
        section gets its own score:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li><strong>Valuation multiples</strong> — forward P/E, PEG, P/B, P/S, FCF yield, dividend payout vs. the sector.</li>
        <li><strong>Profitability &amp; returns</strong> — return on invested capital, ROE, ROA, and operating/net/gross margins.</li>
        <li><strong>Financial health</strong> — debt/equity, debt ratio, interest coverage, current ratio.</li>
        <li><strong>Risk-adjusted returns</strong> — Sharpe, Sortino, Calmar, and Omega ratios over ~3 years of daily prices.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Each metric has its own <strong>"How to read these"</strong> drop-down on the screen with plain-English
        explanations.
      </p>

      <h3 style={h3}>How Accurate Is This? (Please read)</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Be honest with yourself about what this is: a <strong>model</strong>, not a price target. It is only as
        good as the data it's fed and the assumptions behind it, and small assumption changes move the answer a
        lot. Specifically:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li><strong>Garbage in, garbage out.</strong> Everything comes live from Yahoo Finance. Stale, missing,
          or quirky figures flow straight through. If a number on the page looks wrong, it probably is.</li>
        <li><strong>The DCF is assumption-sensitive.</strong> The fair value can swing 30–50% from a couple of
          points of growth or discount rate. The auto-filled growth (capped at 20%) is often too optimistic for
          mature companies whose near-term growth is elevated off a depressed base — always Recompute with a
          rate you actually believe.</li>
        <li><strong>Accounting quirks break individual methods.</strong> Companies with negative book equity
          (heavy buybacks/leverage) produce a negative or meaningless Price/Book and ROE; thin-margin firms
          break Price/Sales. The model excludes gross outliers, but it can't repair distorted inputs.</li>
        <li><strong>It's a snapshot, not a forecast of the business.</strong> It doesn't know about lawsuits,
          a pipeline, a turnaround, or a secular decline — only the trailing numbers.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Worked example — Altria (MO), above.</strong> The screen shows a fair value of about $180 vs a
        $73 price — a tempting "59% undervalued." But notice the warning signs working together: Confidence is
        only <strong>Medium</strong>, the methods span roughly $18 to $230, Return on Equity reads −198% and
        Price/Book is negative (Altria has <em>negative shareholder equity</em> from years of buybacks and
        debt), and the headline is dominated by a DCF running a 20% growth rate — implausible for a company
        with declining cigarette volumes. Drop the growth to something realistic (say 2–4%) and Recompute, and
        that $180 falls sharply. The model isn't lying to you — the Medium-confidence flag and the red
        profitability rows are it telling you <em>not</em> to take the headline at face value.
      </p>

      <h3 style={h3}>How Confidence Affects Accuracy</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Treat Confidence as the screen's own honesty meter about the fair value:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li><strong>High confidence</strong> — independent methods landed close together. The fair value is
          worth taking seriously, though it's still an estimate.</li>
        <li><strong>Medium confidence</strong> — the methods spread out. Use the fair value as a ballpark, not a
          number; cross-check the scorecard and Recompute with your own assumptions.</li>
        <li><strong>Low confidence</strong> — the methods badly disagree (often with one already excluded as an
          outlier). The single fair-value figure is close to meaningless on its own — lean on the scorecard, the
          per-method range, and your own read of the business instead.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        A useful rule of thumb: the wider the per-method range and the lower the confidence, the more the
        verdict is a <em>conversation starter</em> rather than an answer. A confident verdict that lines up with
        a strong scorecard is the strongest signal this screen produces; a low-confidence verdict that conflicts
        with the scorecard is a flag to dig deeper, not a green light.
      </p>

      <p style={{ marginBottom: '0.75rem', color: 'var(--p-9aa7b8)', fontSize: '0.9rem' }}>
        Data is fetched live from Yahoo Finance. The DCF treats free cash flow as firm-level and the discount
        rate as a CAPM cost of equity (not a full WACC) — pragmatic simplifications you can override. This is
        decision support and an educational tool, <strong>not investment advice</strong>. Always do your own
        research before you act on a figure.
      </p>
    </div>
  )
}
