

export function GeneralScannerHelp() {
  return (
    <div>
      <h2>General Scanner</h2>
      <p style={{ marginBottom: '1rem' }}>
        The General Scanner is a Finviz-style screener for stocks and ETFs. It lets you work from a saved universe,
        pull in one-off tickers without saving them, switch between descriptive, fundamental, technical, and ETF views,
        and then filter or sort the cached data server-side.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/general-scanner/Screenshot 2026-05-09 125140.jpg" alt="General Scanner interface" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Saved Universe vs Ad Hoc Pulls</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>Saved Universe</strong> — this is your persistent scanner list. Refresh Data and Force Refresh work against this saved universe.</li>
        <li><strong>Pull Stocks or ETFs Without Saving Them</strong> — use this box to type tickers such as <code>AAPL MSFT QQQ SPYI</code> and screen them temporarily without adding them to the saved universe.</li>
        <li><strong>Pull Now</strong> fetches scanner data for just the tickers you entered and shows that temporary subset.</li>
        <li><strong>Back to Saved Universe</strong> returns the page to your normal saved scanner universe.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Views</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>Descriptive</strong> — basic company or ETF identity fields such as ticker, company, sector, industry, country, market cap, price, and volume.</li>
        <li><strong>Fundamental</strong> — valuation and quality fields such as P/E, forward P/E, PEG, dividend yield, margin, ROE, debt/equity, and beta.</li>
        <li><strong>Technical</strong> — price, change, moving averages, RSI, MACD, stochastic, 52-week levels, and volume.</li>
        <li><strong>ETF</strong> — ETF-specific fields such as strategy, cap size, category, expense ratio, AUM, and dividend yield.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Refresh Buttons</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>Refresh Data</strong> updates scanner prices and cached fields for the saved universe using the existing cache where possible.</li>
        <li><strong>Force Refresh</strong> re-fetches ticker info from Yahoo Finance and is the best choice after adding a lot of new tickers or when classifications look stale.</li>
        <li>If you were on a temporary ad hoc pull, refresh switches you back to the saved universe so you do not stay stuck on a tiny temporary subset.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Filters and Signals</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>Signal</strong> presets include Top Gainers, Top Losers, New High, New Low, Most Active, Unusual Volume, Overbought, Oversold, and several SMA-based setups.</li>
        <li><strong>Active filter chips</strong> appear above the results table and can be removed one at a time.</li>
        <li><strong>Market Cap</strong> is mainly meaningful for stocks. In ETF context, the scanner ignores the stock market-cap range filter so ETF screens are not accidentally narrowed by stock-only sizing rules.</li>
        <li><strong>ETF Strategy</strong> lets you screen option-income, bonds, preferred, BDC, CEF, and other ETF groups from the ETF classification data in cache.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Universe Management</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>Universe</strong> opens the saved ticker list so you can add or remove names manually.</li>
        <li><strong>Reset to Defaults</strong> replaces your current saved scanner universe with the built-in default stock and ETF list and clears cached scanner data. The app now requires typed confirmation before it runs.</li>
        <li><strong>Save as Defaults</strong> writes the current universe to the local defaults file so that universe can be reused later.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Tips</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li>If a screen looks unexpectedly small, check the active filter chips first. A leftover Type, ETF Strategy, Signal, or Market Cap filter is usually the reason.</li>
        <li>For large updates to the universe, use <strong>Force Refresh</strong> after adding the new names.</li>
        <li>The results table header is fixed while you scroll so you can keep column labels visible on long result sets.</li>
      </ul>
    </div>
  )
}

export function BuySellHelp() {
  return (
    <div>
      <h2>Technical Readings</h2>
      <p style={{ marginBottom: '1rem' }}>
        Technical Readings aggregates technical and risk readings for
        all your portfolio holdings and watchlist tickers in one place. It shows an overall
        signal verdict for each position and breaks it down by individual indicator, so you can
        quickly spot which holdings are flashing warning signs and which ones look strong.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/buy-sell-signals/Screenshot 2026-05-09 103926.jpg" alt="Technical Readings" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Signal Summary Badges</h3>
      <p style={{ marginBottom: '1rem' }}>
        At the top, four badges show total counts: Bullish, Bearish, Neutral, and TOTAL tickers analyzed.
        A timestamp shows when the data was last refreshed. Click <strong>Refresh</strong> to re-fetch
        the latest prices and recalculate all signals.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Treemap</h3>
      <p style={{ marginBottom: '1rem' }}>
        A color-coded treemap visualizes all holdings simultaneously. Each rectangle's size represents
        the position's dollar value in your portfolio — larger rectangles are bigger positions.
        Color indicates the overall reading: green for Bullish, red for Bearish, orange for Neutral.
        This gives an instant visual sense of whether most of your portfolio value is in bullish or
        bearish territory. Hover over any rectangle to see the ticker and signal details.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Signal Detail Table</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A scrollable table below the treemap lists every ticker with all 18 signal columns.
        Click any column header to sort. All columns:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Ticker</strong> — Symbol.</li>
        <li><strong>Name</strong> — Fund or company name (truncated).</li>
        <li><strong>Type</strong> — Asset type (ETF, Stock, etc.).</li>
        <li><strong>Source</strong> — Colored badge: Portfolio, Sectors, or Watchlist.</li>
        <li><strong>Overall</strong> — Majority-vote signal across all indicators.</li>
        <li><strong>AO</strong> — Awesome Oscillator signal.</li>
        <li><strong>AO Value</strong> — Raw numeric AO value.</li>
        <li><strong>AO Dir</strong> — Direction: Rising ↑, Falling ↓, or Flat →.</li>
        <li><strong>RSI</strong> — RSI signal with numeric value.</li>
        <li><strong>MACD</strong> — MACD signal.</li>
        <li><strong>SMA 50</strong> — 50-day SMA signal with % distance from price.</li>
        <li><strong>SMA 200</strong> — 200-day SMA signal with % distance from price.</li>
        <li><strong>Sharpe</strong> — Risk-adjusted return ratio.</li>
        <li><strong>Sortino</strong> — Downside-risk-adjusted return.</li>
        <li><strong>NAV Ratio</strong> — Benchmark-adjusted NAV erosion ratio. Lower is better; blank means the holding was not an eligible NAV test candidate or lacked enough data.</li>
        <li><strong>NAV Signal</strong> — Bullish, Neutral, or Bearish from the saved NAV bands. High severity is forced above the Bearish ratio, or by the saved price-decline and share-deficit overrides.</li>
        <li><strong>NAV Erosion</strong> — Low/Medium/High probability using the same expanded severity rule.</li>
        <li><strong>Portfolio $</strong> — Market value of this position (blank for watchlist tickers).</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li><strong>Scan the treemap</strong> for a quick visual — are most large positions green or red?</li>
        <li><strong>Check summary badges</strong> to see the overall signal balance across your portfolio.</li>
        <li><strong>Sort the table by "Overall"</strong> to group Bearish readings together and review them.</li>
        <li><strong>Sort by "NAV Erosion"</strong> to surface high-risk income funds that may be eroding your capital.</li>
        <li><strong>Sort by "NAV Ratio"</strong> to see which funds are underperforming their benchmark after accounting for distributions.</li>
        <li><strong>Cross-reference with Portfolio $</strong> — a Bearish reading on a large position is a larger share of the portfolio than the same reading on a small one.</li>
        <li>Click <strong>Refresh</strong> regularly (or after market close) to update signals with the latest data.</li>
      </ol>
    </div>
  )
}

export function SingleStrategyHelp() {
  return (
    <div>
      <h2>Single Strategy Scanner</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Single Strategy Scanner runs a focused technical setup across a saved list of tickers.
        It is built for quick repeat scans using the same rules over and over.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/scanner/Screenshot 2026-05-09 125056.jpg" alt="Single Strategy Scanner results" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Ticker List and Saved Settings</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Ticker chips</strong> — add tickers one at a time, then remove them with the × button.</li>
        <li><strong>Saved list</strong> — the page loads and saves your scanner ticker list to the backend, so it is ready next time you open it.</li>
        <li><strong>Saved thresholds</strong> — SMA proximity and stochastic settings are remembered locally.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Scan Rules</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Trend filter</strong> — 50 SMA must be at or above the 175 SMA.</li>
        <li><strong>SMA proximity</strong> — price must be within the selected percentage band around the 175 SMA.</li>
        <li><strong>Stochastic band</strong> — Slow Stochastic %K must fall within your selected range.</li>
        <li><strong>Daily or Weekly</strong> — switching timeframe changes the available lookback periods and reruns the scan after your first manual run.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Results</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Sortable table</strong> — shows ticker, signal, close, SMAs, stochastic reading, and distance from the 175 SMA.</li>
        <li><strong>Chart modal</strong> — click a ticker in the results to open a chart with the scanner indicators for the selected timeframe and period.</li>
      </ul>
    </div>
  )
}
