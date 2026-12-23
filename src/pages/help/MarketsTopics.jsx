import { Link } from 'react-router-dom'
import { HelpScreenshot } from './shared'

export function FinancialNewsHelp() {
  return (
    <div>
      <h2>Your Financial News</h2>
      <p>Open <Link to="/financial-news">Markets → Your Financial News</Link> for headlines from news outlets, the Federal Reserve, and the SEC, plus Yahoo Finance feeds for selected holdings and watchlist tickers. A star identifies a story that names one of your holdings.</p>
      <HelpScreenshot src="./help-screenshots/markets/financial-news.png" alt="Financial News with headline filters, a list of tagged stories, and a selected-story preview" caption="Sample headlines with a story selected in the preview pane." />
      <p>Choose a news tab, use <strong>Filter</strong> to search by word, or click a ticker tag to focus on that symbol. Click a headline for a preview or double-click to open the publisher&apos;s article. Select <strong>Help</strong> on the news page for keyboard commands.</p>
    </div>
  )
}

export function MacroHistoryHelp() {
  return (
    <div>
      <h2>Macro History</h2>
      <p>Open <Link to="/macro-history">Markets → Macro History</Link> to see long-run economic series from FRED, including rates, credit, inflation, and financial conditions. Add a FRED key under <Link to="/settings">Settings → FRED Economic Data</Link> to load the data.</p>
      <HelpScreenshot src="./help-screenshots/markets/macro-history.png" alt="Interest rates section showing the 10-year Treasury yield, historical averages, and a time-range control" caption="Example Treasury yield chart with long-run averages." />
      <p>Expand a section and choose a chart time frame. The latest value, historical range, one-year change, and 10-, 20-, and 50-year averages use the available source history. An average only appears when the series goes back far enough. A saved-copy label means the latest fetch was unavailable.</p>
    </div>
  )
}

export function CommoditiesHelp() {
  return (
    <div>
      <h2>Commodities</h2>
      <p>Open <Link to="/commodities">Markets → Commodities</Link> and expand a category or use the commodity shortcuts to jump to a chart. Each card shows prices by market with dates, today&apos;s change for futures, changes over 6 months to 10 years, and a long-term chart.</p>
      <HelpScreenshot src="./help-screenshots/markets/commodities.png" alt="Crude oil card comparing WTI, Brent, and Dubai prices above the history chart" caption="Sample oil prices across futures markets and the World Bank monthly series." />
      <p>The sections are Energy (oil, natural gas, gasoline, heating oil and coal), Precious metals, Industrial metals (including iron ore), Grains, Fertilizers (urea, DAP, potash and phosphate rock), Softs and Livestock (beef, cattle, hogs and chicken).</p>
      <p>Futures prices are delayed. World Bank Pink Sheet prices are monthly averages. Palladium, gasoline, heating oil, cattle and hogs have no World Bank price, so their charts show about ten years of monthly futures closes. Read the date beside each market to see what the row represents. The <strong>vs</strong> column compares prices with the first priced market on the card. Choose a chart time frame to change the view.</p>
    </div>
  )
}

export function MarketSnapshotHelp() {
  const ul = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }
  const img = { maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }
  const cap = { fontSize: '0.9rem', color: 'var(--text-dim-2)', marginTop: '0.5rem', marginBottom: '1.25rem' }
  return (
    <div>
      <h2>Market Snapshot</h2>
      <p style={{ marginBottom: '1rem' }}>
        A quick look at how the market is doing today. Open <Link to="/market-snapshot">Markets → Market Snapshot</Link>,
        or use the Markets panel on the Dashboard. It covers the major indexes, the S&amp;P 500, Nasdaq 100 and Russell 2000
        futures, five overseas markets, volatility, Treasury yields from 13 weeks to 30 years, the dollar, bond and credit funds,
        gold, silver, copper, oil, natural gas, Bitcoin, Ethereum and the 11 S&amp;P 500 sectors.
      </p>
      <img src="./help-screenshots/dashboard/market-snapshot.png" alt="Market Snapshot page with the market status and refresh button, a Today summary line, and tiles for the major indexes, VIX, 10-year yield, dollar index, gold, silver, copper, crude oil, Bitcoin and the 11 sector funds, each with its price, change, intraday line and day range" style={img} />
      <p style={cap}>The top of the page: the summary line, then a tile for each market.</p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>What is on the page</h3>
      <ul style={ul}>
        <li><strong>Status</strong> (top right) - whether the stock market is open, in pre-market or after hours, or closed; the time of the
          latest S&amp;P 500 price; and <strong>Refresh</strong>. The page also refreshes itself every minute while the market is open
          and about every 15 minutes after the regular close while the window is visible.</li>
        <li><strong>Today</strong> - one line with the S&amp;P 500&apos;s change, how many of the 11 sectors are up, the best and worst
          sector, and the VIX with its change.</li>
        <li><strong>Major indexes</strong> - S&amp;P 500, Nasdaq 100 (QQQ), Dow Jones, Russell 2000 (small companies) and the
          equal-weight S&amp;P 500 (RSP), which shows how the average stock did.</li>
        <li><strong>Index futures</strong> - the front-month E-mini contracts for the S&amp;P 500, Nasdaq 100 and Russell 2000. They
          trade nearly around the clock, so before the open and after the close they show where the market is leaning.</li>
        <li><strong>Global markets</strong> - Japan (Nikkei 225), Hong Kong (Hang Seng), Europe (Euro Stoxx 50), Germany (DAX) and the
          UK (FTSE 100), each in its own currency. Asia closes before New York opens and Europe overlaps the US morning, so these show
          how the rest of the world set the tone.</li>
        <li><strong>Volatility, rates &amp; dollar</strong> - the VIX (expected volatility; it usually rises when stocks fall), the
          13-week, 5-year, 10-year and 30-year Treasury yields and the US dollar index. Reading the yields from short to long shows the
          shape of the yield curve.</li>
        <li><strong>Bonds &amp; credit</strong> - long Treasuries (TLT), investment-grade corporate bonds (LQD) and high-yield bonds (HYG).
          Bond prices move opposite to yields; high-yield bonds falling along with stocks is a sign investors are pulling back from risk.</li>
        <li><strong>Metals, energy &amp; crypto</strong> - gold, silver, copper, WTI and Brent crude oil and natural gas (front-month
          futures), Bitcoin and Ethereum.</li>
        <li><strong>S&amp;P 500 sectors</strong> - the 11 Select Sector SPDR funds, from Technology (XLK) to Real estate (XLRE).</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Reading a tile</h3>
      <ul style={ul}>
        <li><strong>Price and change</strong> - the latest price and its change since yesterday&apos;s close, in points and percent;
          green is up, red is down, and the colored edge on the left matches. Each Treasury yield is itself a percentage, so its change
          is in basis points (1 bp = 0.01 percentage point) with yesterday&apos;s yield beside it.</li>
        <li><strong>Today&apos;s line</strong> - the price every 5 minutes today. The dashed line is yesterday&apos;s close, so the line
          sitting above it means higher than yesterday. Point at the line to see the price at that time (Eastern time). Futures, the
          dollar index, Bitcoin and Ethereum trade almost around the clock, so their lines start before the 9:30 ET stock market open;
          the crypto day starts at 7 pm ET.</li>
        <li><strong>Day range</strong> - a bar from today&apos;s low (left) to its high (right); the dot is the latest price.</li>
        <li><strong>Click a tile</strong> to open its full Stock and ETF Analysis chart.</li>
      </ul>
      <img src="./help-screenshots/dashboard/market-snapshot-sectors.png" alt="Sectors ranked by today's change, with a bar for each sector running left of the center line for losses and right for gains, and its percentage change" style={img} />
      <p style={cap}>Sectors ranked by today&apos;s change: bars run left of the center line for losses and right for gains. Click a sector name for its chart.</p>
      <p style={{ marginBottom: '0.75rem', fontSize: '0.85rem', color: 'var(--text-dim)' }}>
        Prices come from Yahoo Finance; some may be delayed up to 15 minutes. If Yahoo is rate-limiting requests, the page says so
        and shows the last prices it received.
      </p>
    </div>
  )
}
