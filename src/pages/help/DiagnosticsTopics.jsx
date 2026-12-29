import { ETRADE_DATA } from '../../features'
import React from 'react'
import { Link } from 'react-router-dom'
import YieldCurveExplainer from '../../components/YieldCurveExplainer'
import { CreditStressExplainer, RecessionSignalsExplainer } from '../../components/MacroLongView'
import { HelpScreenshot } from './shared'

export function DiversificationHelp() {
  return (
    <div>
      <h2>Diversification</h2>
      <p style={{ marginBottom: '1rem' }}>
        Funds hide what you actually own. If you hold three S&amp;P 500 funds, the holdings
        screen shows three positions — but economically you own one basket of the same
        500 companies, and your real NVDA exposure is the sum across all three. This page
        opens each fund up and re-adds everything at the constituent level, so concentration
        that is invisible position-by-position becomes obvious.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How the page opens</h3>
      <HelpScreenshot
        src="./help-screenshots/diversification/as-held.png"
        alt="The Diversification page with X-Ray Funds off, showing the donut and ranked bar list of all 51 positions exactly as they are held"
        caption="X-Ray off: one slice per position, the portfolio as your broker shows it."
      />
      <p style={{ marginBottom: '1rem' }}>
        The page opens with <strong>X-Ray Funds</strong> off — your positions as you actually
        hold them, largest first, with the donut and the ranked list always agreeing on a
        slice's colour. Nothing here is looked through yet, so CHPY is simply CHPY.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>The control bar</h3>
      <HelpScreenshot
        src="./help-screenshots/diversification/controls.png"
        alt="The control bar with X-Ray Funds checked, the Economic exposure and Literal holdings buttons, and the Define funds, Resolve gaps, and Refresh all buttons"
        caption="Turning X-Ray on reveals the Synthetic funds switch. The count on Define funds is how many of your funds still have no holdings data."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>X-Ray Funds</strong> — replaces every fund with what is inside it.</li>
        <li><strong>Synthetic funds</strong> — how option-income funds report themselves; see below.</li>
        <li><strong>Define funds (n)</strong> — jumps to Fund Definitions, already filtered to the
          funds nothing could be found for. The number is that count.</li>
        <li><strong>Resolve gaps</strong> — looks up new funds and retries incomplete ones against
          their issuer's latest holdings download.</li>
        <li><strong>Refresh all</strong> — re-fetches everything. Both run in the background and
          report progress on a bar; hand-entered definitions are never overwritten.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>X-Ray Funds</h3>
      <HelpScreenshot
        src="./help-screenshots/diversification/xray-lookthrough.png"
        alt="X-Ray on: the collateral and undisclosed banners above the Look-through holdings card, where 51 positions have become 2,735 constituents led by cash collateral, Gold, and NVDA"
        caption="Same portfolio, looked through: 51 positions become 2,735 constituents, and NVDA arrives as one 3.30% slice instead of hiding inside a dozen funds."
      />
      <p style={{ marginBottom: '1rem' }}>
        Every fund is replaced by what is inside it, with identical constituents merging into a
        single slice no matter how many funds they arrived through. The two banners above the
        chart are the honesty notes — how much is fund collateral rather than exposure, and how
        much no issuer discloses. Both are explained below.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Look-through is recursive. Several income funds are really a wrapper around one
        ETF — TSPY is ~100% VOO, TDAQ ~100% QQQM — so those are expanded again into the
        companies underneath rather than being left as a fund sitting in your chart. A
        nested fund is only expanded when it is itself well covered; a thinly-covered one
        stays put, because expanding it would convert known exposure into Undisclosed.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Economic exposure vs. Literal holdings</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Option-income funds do not hold what they track. KGLD's filed holdings are three
        Treasury bills — it reaches gold through options written against that collateral.
        Read literally, a portfolio full of these funds looks like a giant cash position.
        The top of the same portfolio, in each mode, shows what that costs you:
      </p>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ flex: '1 1 340px', minWidth: 300 }}>
          <HelpScreenshot
            src="./help-screenshots/diversification/mode-economic.png"
            alt="Top constituents in Economic exposure mode: cash collateral 9.40%, Gold 3.95%, NVDA 3.30%, Bitcoin 2.41%"
            caption="Economic exposure — Gold and Bitcoin appear as themselves, collateral is 9.40%."
          />
        </div>
        <div style={{ flex: '1 1 340px', minWidth: 300 }}>
          <HelpScreenshot
            src="./help-screenshots/diversification/mode-literal.png"
            alt="The same constituents in Literal holdings mode: cash collateral 16.34%, no Gold or Bitcoin rows, and an Options and derivatives row at 2.36%"
            caption="Literal holdings — the same money reads as 16.34% collateral plus option legs."
          />
        </div>
      </div>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Economic exposure</strong> (default) — KGLD reports as Gold, BTCI as
          Bitcoin when the underlying exposure can be stated accurately.</li>
        <li><strong>Literal holdings</strong> — every fund reports exactly what it files,
          Treasury collateral and option legs included. Useful for seeing how much of the
          portfolio is really sitting in short-term paper.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Funds that genuinely hold their underlying equities (QQQI, SPYI, CHPY) are
        unaffected by this switch — their filed holdings are already correct, which is why
        NVDA, IEFA, AAPL, and MSFT hold the same weight in both pictures.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Cash, equivalents, and fund collateral</h3>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Cash &amp; equivalents</strong> is actual cash-like exposure, including
        money-market funds. <strong>Cash &amp; T-bill collateral</strong> is shown separately:
        it is held inside option or leveraged funds to back derivatives and financing, so it
        is not spendable account cash. Whenever it reaches 0.25% of the portfolio the banner
        appears and names its largest source funds. Economic mode replaces collateral only
        when the underlying exposure can be stated accurately; otherwise it remains visible
        rather than being guessed.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>The Undisclosed slice</h3>
      <p style={{ marginBottom: '1rem' }}>
        Free holdings sources often publish only a fund's largest positions. For a broad
        fund that can be a small fraction of the whole — a top-25 list covers roughly 6% of
        RSP and 18% of AVUV. Rather than rescaling the known names to 100% and overstating
        them, the unknown remainder is charted as its own grey slice, and rows such as
        <em> UTG — rest not disclosed by issuer</em> name the fund it came from.
        <strong> Every weight on this page is therefore a floor, not an estimate.</strong>{' '}
        Where a fund's issuer publishes a complete holdings file, the full list is used and
        the Undisclosed slice for that fund disappears.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The banner separates the two cases by colour, because they call for different
        responses. <strong>Grey</strong> is what the issuer will not publish — a ceiling you
        cannot do anything about. <strong>Amber</strong> is a fund with no holdings data at
        all, which is fixable: point it at a holdings source or define it by hand.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Per-fund coverage</h3>
      <HelpScreenshot
        src="./help-screenshots/diversification/fund-coverage.png"
        alt="The expanded per-fund coverage table listing fund, value, source, as-of date, basis, and coverage percentage for each of 45 funds"
        caption="Which source answered for each fund, and how much of that fund it actually covered."
      />
      <p style={{ marginBottom: '1rem' }}>
        <strong>Source</strong> is who supplied the holdings — an issuer (<code>neos</code>,
        <code> yieldmax</code>, <code>firsttrust</code>), a general source, <code>manual</code> for
        anything you entered on Fund Definitions, or <code>exposure</code> when an economic mapping
        was used instead. <strong>Basis</strong> says whether that data is the fund's literal
        filing or a mapped economic exposure. <strong>Coverage</strong> is the share of the fund
        those holdings account for: green at 95% and above, red below 50%, and a
        <em> no data — define</em> link when nothing was found at all.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Read it top-down. The table is ordered by dollar value, so a poor coverage figure in the
        first few rows distorts the chart far more than a missing small position, and those are
        the funds worth defining by hand first.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Sectors tab (Sector Exposure)</h3>
      <HelpScreenshot
        src="./help-screenshots/diversification/sector-exposure.png"
        alt="Sector Exposure tab with the weight and synthetic-fund toggles, the concentration summary and donut chart, and the list of sector weights"
        caption="The Sectors tab as a share of equities: the concentration badge and summary, the donut, and each sector&apos;s weight with the number of holdings behind it. Dollar amounts and share counts are blurred."
      />
      <p style={{ marginBottom: '0.75rem' }}>
        The menu&apos;s <strong>Sector Exposure</strong> opens this tab directly. It folds the same look-through up to the
        eleven GICS sectors and names the holdings behind every weight, so a sector you never bought directly still
        shows which funds brought it in. Closed-end funds are never placed from their own quote (Yahoo labels most of
        them Financial Services); they go through their holdings like any other fund.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Show weights as</strong> - <strong>Share of equities</strong> makes the eleven sectors add to 100%
          and reports bonds, cash, commodities and anything unclassified separately. <strong>Share of portfolio</strong>
          makes the sectors plus those non-equity buckets add to 100%.</li>
        <li><strong>Synthetic funds</strong> - <strong>Economic exposure</strong> places a fund by what it is built to
          track where that is defined (a gold fund holding T-bills counts as gold); <strong>Literal holdings</strong>
          uses what the fund actually files.</li>
        <li><strong>Resolve gaps</strong> reads sector data only for holdings that do not have it yet; <strong>Refresh
          all</strong> reads it again for every holding. The first pass on a computer takes a couple of minutes, with a
          progress bar; after that each holding&apos;s sector is cached. Securities that could not be read are listed.</li>
        <li><strong>Your current sector allocation</strong> - a Broadly spread, Somewhat concentrated or Concentrated
          badge, how many of the eleven sectors the equities touch, the largest sector, any sector carrying more than
          double an even share, and a donut chart.</li>
        <li><strong>Sector weights</strong> - one bar per sector with its percentage, dollars and number of holdings.
          Select a sector to see how much is held directly and how much comes through each fund; the fund names link to
          Security Research.</li>
        <li><strong>Outside the sector split</strong> - bonds, cash, commodities and Unclassified, which are not sectors.
          Unclassified is mostly the part of a fund its issuer does not disclose, so when it is large every sector weight
          above is a floor rather than an estimate. Positions that could not be placed at all are counted at the bottom;
          defining them on <strong>Fund Definitions</strong> feeds this tab too.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Income Concentration (on Income health)</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Where the portfolio&apos;s income actually comes from. Open Portfolio → <strong>Income health</strong> and choose the
        <strong> Income Concentration</strong> tab; it used to be the Income tab of Diversification. Holdings are weighted by
        their expected annual income instead of their value, because an income portfolio can hold 45 funds and still
        receive most of its income from eight of them.
      </p>
      <HelpScreenshot
        src="./help-screenshots/distributions/income-concentration.png"
        alt="Income Concentration tab with the annual income, half your income, top holdings and largest shared strategy cards, the Group by buttons and the income share by holding"
        caption="Privacy Mode hides the tickers and amounts here."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Summary cards</strong>: annual income, how many holdings pay half (and 80%) of it, what the top 10 pay, and the largest share of income that comes from one strategy.</li>
        <li><strong>Group by</strong> Holding, Issuer, Underlying index, Strategy, Sector, Covered-call exposure or Payment frequency. Click a row to see the holdings in it.</li>
        <li><strong>Largest</strong>, <strong>Top 3</strong> and <strong>Effective sources</strong> (1 ÷ the sum of squared shares) show how concentrated that grouping is. Ten equal sources give 10; one source paying everything gives 1.</li>
        <li><strong>Issuer</strong> is the fund company recorded for each fund, else matched from the app&apos;s issuer names, Yahoo&apos;s fund family or the provider lists, and as a last resort the fund&apos;s own name. A stock, REIT or BDC is its own issuer.</li>
        <li><strong>Underlying index</strong>, <strong>Strategy</strong> and <strong>Covered-call exposure</strong> come from the NAV assessment. <strong>Sector</strong> splits each fund&apos;s income by its sector weights, as the Sectors tab does for value.</li>
        <li>Concentration is not a verdict on its own. Pair it with Income Quality and Income at Risk to see whether the concentrated income is sustainable. The tab&apos;s <strong>How to read Income Concentration</strong> section has the details.</li>
      </ul>

      <StressTestTabHelp />
    </div>
  )
}

export function FundDefinitionsHelp() {
  return (
    <div>
      <h2>Fund Definitions</h2>
      <p style={{ marginBottom: '1rem' }}>
        Some funds cannot be opened up automatically — mutual funds in particular have no
        free constituent source, and newer ETFs often have no published page yet. This page
        lists them, largest position first, so you can fill in what they hold by hand.
        Anything you define here immediately joins the{' '}
        <strong>Diversification</strong> look-through. The <strong>How this works</strong>{' '}
        button under the page title opens a short version of this guide.
      </p>
      <HelpScreenshot
        src="./help-screenshots/fund-definitions/fund-definitions.png"
        alt="Fund Definitions page with the Funds and Holdings sources tabs, the Needs definition, Partial coverage, Hand-defined and All filters, and the fund table with value, share of portfolio, type, status and coverage"
        caption="The All filter. Privacy Mode hides the tickers and amounts."
      />

      <h3>New positions are looked up first</h3>
      <p style={{ marginBottom: '1rem' }}>
        A fund bought since the last lookup has not been checked against any source yet, so
        opening this page looks it up straight away. It shows <em data-busy-label-off="">Looking up…</em> in the
        meantime, and its Define button waits until the lookup finishes. Only a fund that still
        has no data afterwards stays in <em>Needs definition</em>. Overlay Shares funds (OVL,
        OVS, OVQ and the rest) are read from lsfunds.com this way. Each holds one index ETF
        plus SPX put spreads, so OVS opens into IJR and OVQ into QQQM.
      </p>

      <h3>Suggested definitions</h3>
      <p style={{ marginBottom: '1rem' }}>
        When nothing is on file for a fund and its name names an index (Nasdaq-100, S&amp;P 500,
        Russell 2000, small-cap, mid-cap and so on), the editor fills in an ETF tracking that index
        at 100% as a starting point. That ETF is then looked through into its own companies.
        A suggestion is <strong>not saved until you press Save</strong>, so check it against the
        fund&apos;s fact sheet first. A name that signals a tilt or a multiple of the index
        (value, growth, dividend, a sector, equal-weight, 2x, inverse) gets no suggestion.
      </p>

      <h3>The two tabs</h3>
      <ul style={{ marginBottom: '1rem' }}>
        <li><strong>Constituents</strong> — what the fund holds, as percentages of the fund.
          You do not have to account for all 100%: whatever you leave out simply stays in the
          Undisclosed slice, so entering a fund's top ten is a real improvement over nothing.
          If the fund just holds another ETF, enter that ETF's symbol at its weight. The
          look-through opens it into its companies, so the definition never goes stale.</li>
        <li><strong>Economic exposure</strong> — for funds whose filed holdings misrepresent
          them. Use this when a fund holds Treasuries and options but is economically tracking
          gold, bitcoin, or a single stock. This is what the Diversification page uses in
          Economic exposure mode.</li>
      </ul>

      <h3>Hand-entered data always wins</h3>
      <p style={{ marginBottom: '1rem' }}>
        Definitions you enter are stored separately from fetched data and are
        <strong> never overwritten by a refresh</strong>, including <em>Refresh all</em>. If
        you later want a fund resolved automatically again, clear its rows and save.
      </p>

      <h3>Filters</h3>
      <ul style={{ marginBottom: '1rem' }}>
        <li><strong>Needs definition</strong> — no constituent data at all. Start here; the
          list is ordered by dollar value, so the top rows move the chart most.</li>
        <li><strong>Partial coverage</strong> — resolved, but under 90% of the fund is known.
          Worth topping up by hand for large positions.</li>
        <li><strong>Hand-defined</strong> — everything you have already entered.</li>
      </ul>

      <h3>Holdings sources (the lookup table)</h3>
      <p style={{ marginBottom: '1rem' }}>
        The second tab lists fund families and where each one publishes its holdings.
        None of it is hardcoded — adding a family, fixing a URL, or pointing a ticker at a
        different issuer all happen here, and the next refresh picks them up. Put{' '}
        <code>{'{ticker}'}</code> or <code>{'{ticker_lower}'}</code> in the URL where the
        symbol belongs.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Format</strong> tells the app how to read what comes back:
      </p>
      <ul style={{ marginBottom: '1rem' }}>
        <li><code>neos_csv</code>, <code>ssga_xlsx</code>, <code>vanguard_json</code> — those
          issuers' specific file formats.</li>
        <li><code>generic_csv</code> — any plain CSV; columns are detected by name.</li>
        <li><code>html_table</code> — scrapes a holdings table straight off an issuer page.
          Works for Reaves (UTG), First Trust and LS Funds (Overlay Shares).</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Test</strong> fetches a fund you actually own through that issuer and reports
        how many holdings came back and what percentage they cover, so a URL can be validated
        without running a full refresh.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Some issuers build their holdings table in JavaScript (TappAlpha, Nicholas/XFUNDS,
        Cohen &amp; Steers, Aberdeen). There is no HTML table to read on those pages, so they
        need either a published CSV/XLSX file — set its URL here — or hand entry on the Funds
        tab.
      </p>
    </div>
  )
}

// Rendered at the end of DiversificationHelp: Stress Test is a tab there.
function StressTestTabHelp() {
  return (
    <div>
      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Stress Test tab</h3>
      <p style={{ marginBottom: '1rem' }}>
        The third tab on this page. What would the selected portfolio be worth, and what would it pay,
        if a past crash happened again, or if the market moved by an amount you choose? The Income Floor tab on
        Distributions links here from its own stress test, which tests a single payer cutting its distribution instead.
      </p>
      <h4 style={{ color: 'var(--accent-2)', marginTop: '1rem', marginBottom: '0.5rem' }}>Scenarios</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>2007–09 financial crisis</strong>, <strong>2020 COVID crash</strong> and <strong>2022 rate-hike bear market</strong> — each uses the S&amp;P 500&apos;s peak-to-trough window for that fall. Hover a button for the dates.</li>
        <li><strong>Custom market move</strong> — apply any S&amp;P 500 move. Pair a modest fall with a large option premium change to test a volatility spike for option-income funds.</li>
      </ul>
      <h4 style={{ color: 'var(--accent-2)', marginTop: '1rem', marginBottom: '0.5rem' }}>How each holding is moved</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Own history</strong> — the holding traded through the window, so it gets the price change it actually had.</li>
        <li><strong>Beta × S&amp;P</strong> — it didn&apos;t exist then, so its beta to SPY over the last three years of weekly returns is multiplied by the S&amp;P move. A beta of 1.4 in a −30% scenario gives −42%.</li>
        <li><strong>NAV reference history</strong> and <strong>NAV reference beta</strong> estimate a young fund&apos;s move from the underlying the NAV reference list records for it. The test uses the reference&apos;s move over the scenario dates when available, then its beta to SPY. The covered-call proxy assumes 60% of a reference gain and the full loss in a decline.</li>
        <li><strong>Assumed beta 1</strong> applies the S&amp;P move when a holding has too few prices for its own beta and lacks a usable NAV reference.</li>
        <li><strong>No price data</strong> leaves value and income steady for unpriced holdings such as bonds held by CUSIP. <strong>Cash equivalent</strong> does the same for money-market positions.</li>
        <li>Account value includes cash before and after the shock. Historical scenarios measure price changes using split-adjusted closes over the S&amp;P 500&apos;s peak-to-trough window.</li>
      </ul>
      <h4 style={{ color: 'var(--accent-2)', marginTop: '1rem', marginBottom: '0.5rem' }}>Income assumptions</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Option premium change</strong> — an option-income fund pays out roughly its price times the premium it collects. Its income moves with its price after the shock, and by this change: premiums rise when implied volatility (the VIX) spikes, which can offset part of the price fall.</li>
        <li><strong>CEF distribution change</strong> — applied to closed-end funds.</li>
        <li><strong>Dividend change</strong> — applied to everything else.</li>
        <li>Each scenario fills in default values. They are judgement calls, not measured history, so change them and press Run to test your own view.</li>
      </ul>
    </div>
  )
}

export function CorrelationHelp() {
  return (
    <div>
      <h2>Correlation Matrix</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Correlation Matrix measures how closely any set of tickers move together over a selected
        period. A correlation of <strong>+1.0</strong> means two assets move in perfect lockstep;
        <strong> −1.0</strong> means they move perfectly opposite; <strong>0</strong> means no
        relationship. Use this page to check whether your holdings are truly diversified or whether
        they'll all fall together in a downturn — a common issue in income portfolios heavily weighted
        toward similar ETF strategies.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/correlation/Screenshot 2026-05-09 120623.jpg" alt="Correlation Matrix heatmap" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Adding Tickers</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Type a ticker and click <strong>Add</strong> (or press Enter). It appears as a chip below the input.</li>
        <li>Add at least <strong>2 tickers or portfolios</strong>, or one portfolio with <strong>holdings</strong> ticked. The Run button stays disabled until then.</li>
        <li>Remove a ticker by clicking the <strong>×</strong> on its chip.</li>
        <li>Click <strong>Clear</strong> to reset everything.</li>
      </ol>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Adding Portfolios</h3>
      <p style={{ marginBottom: '1rem' }}>
        Pick an account or aggregate from <strong>+ Add portfolio…</strong>. Its chip has a <strong>holdings</strong>{' '}
        box, ticked by default: each holding gets its own row (largest position first), plus one purple row for the
        whole portfolio, so a single portfolio can be run on its own. Untick it to keep just the whole-portfolio row,
        which is tidier when comparing portfolios with each other or against SPY and TLT.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The whole-portfolio row is its current holdings weighted by today's market value (cash excluded), the same
        basket the Analytics page grades. Hover a holding's name for its weight. Under the table, each portfolio shows
        how many of its holdings had price data and what share of its value they cover. A holding with under 30 days
        of prices still counts in the portfolio row but gets no row of its own. With more than 50 rows the heatmap
        hides the numbers inside its cells; hover a cell to read it.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Period Selection</h3>
      <p style={{ marginBottom: '1rem' }}>
        Choose from 3 months, 6 months, 1 year, 2 years, 5 years, or Max. Longer periods smooth out
        short-term noise and show structural relationships. Shorter periods reveal how assets behaved
        during recent market conditions.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Results</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Correlation Heatmap</strong> — A color-coded grid. <span style={{ color: 'var(--p-81c784)' }}>Green</span> cells
          (near +1.0) mean tickers move together. <span style={{ color: 'var(--p-ef9a9a)' }}>Red</span> cells (near −1.0) mean they
          move opposite. Yellow/orange near 0 means uncorrelated. A big heatmap lists the column names along its top as
          well as its bottom.
        </li>
        <li>
          <strong>Correlation Table</strong> — The same data as a numeric matrix. Diagonal cells show 1.00 (each ticker vs itself) and are grayed out.
          The header row and the name column are frozen, as in Excel: scroll down the page and the column names stay pinned
          under the menu bar; scroll sideways (the scrollbar sits just under the column names) and the row names stay put.
        </li>
        <li>
          <strong>Hover any cell</strong> (table or heatmap) to see the two names, the value, and a plain reading of it:
          <em> Not correlated</em> (under 0.20), <em>Weakly</em> (0.20–0.39), <em>Somewhat</em> (0.40–0.69),
          <em> Strongly</em> (0.70–0.89) or <em>Very strongly correlated</em> (0.90 and up). A negative value reads the
          same way as <em>inversely</em> correlated.
        </li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Add your main income ETFs (JEPI, SCHD, QYLD, etc.) and run to see how correlated they are. High correlation between income funds means your income sources could all be hit at once in a downturn.</li>
        <li>Add your portfolio plus SPY or TLT (bonds) to see how your portfolio correlates to broad market moves. A negative correlation with TLT suggests bond exposure would help in a market selloff.</li>
        <li>Use 1Y for recent behavior and 5Y for long-term structural relationships — compare the two to spot regime changes.</li>
        <li>Target correlations below 0.7 between holdings for meaningful diversification. Anything above 0.9 means you essentially have the same asset twice.</li>
      </ol>
    </div>
  )
}

export function AnalyticsHelp() {
  const heading = { color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }
  const list = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }
  return (
    <div>
      <h2>Portfolio Analytics</h2>
      <p style={{ marginBottom: '1rem' }}>
        Portfolio Analytics grades a set of tickers over a lookback you choose. It gives the whole mix and each holding
        a letter grade for the return earned against the swings and drops taken, shows the Dashboard&apos;s NAV erosion
        result for each fund, and can model a different mix: one that favors returns, income or a blend, or the smallest
        change to your own holdings that reaches a grade such as B. Nothing is traded; every result is a model to study.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The page explains itself before the first run, and <strong>How this screen works</strong> at the top describes
        every button in detail.
      </p>

      <h3 style={heading}>The typical path</h3>
      <ol style={list}>
        <li><strong>Load Portfolio (N)</strong> adds every holding in the selected account, or type tickers and press
          <strong> Add</strong>. Select <strong>Analyze my portfolio</strong> to do both steps at once.</li>
        <li>Pick a period (1M, 3M, 6M, YTD, 1Y, 2Y, 5Y or Max) and a <strong>Bench</strong>mark (SPY by default). 1M, 3M,
          YTD and 1Y use the same calendar windows as the Dashboard, so a 1M grade here matches the Dashboard&apos;s 1M
          grade for the same holdings. After the first run, choosing a period re-runs on it.</li>
        <li>Select <strong>Analyze</strong>, then read the grade card and the per-ticker table.</li>
        <li>Optionally re-weight with the optimizers or <strong>What would it take?</strong>, or open the chart tabs.</li>
      </ol>
      <p style={{ marginBottom: '1rem' }}>
        A button that cannot run yet says why when you hover it. The re-weighting tools need at least two tickers.
        <strong> Suggested Growth / Income ETFs</strong> chips appear after Analyze when the mix leans one way; click one,
        or <strong>Add All</strong>, then Analyze again.
      </p>

      <h3 style={heading}>Reading the results</h3>
      <HelpScreenshot
        src="./help-screenshots/analytics/grade-card.png"
        alt="Portfolio Analytics grade card with the letter grade, score and the Grade Breakdown of each component"
        caption="The grade card after Analyze my portfolio: the overall grade and score, and the breakdown of each component with its weight."
      />
      <ul style={list}>
        <li><strong>Portfolio Grade and Grade Breakdown</strong> - an A+ to F grade and score, with each component&apos;s
          score and weight. The portfolio is scored on the same risk-adjusted metrics as each holding, applied to the
          blended return, plus <strong>Diversification</strong> (the effective number of holdings),
          <strong> Diversification Ratio</strong> (how much the holdings offset one another, from their correlations),
          <strong> Capture Ratio</strong> (upside capture divided by downside capture), and NAV health where erosion
          data exists. Stale, delisted or flat-lined price series score 0 rather than being rewarded for no
          volatility. Open <strong>How it&apos;s computed</strong> under the card for the thresholds and a worked
          example. Re-running on the same window gives the same scores.</li>
        <li><strong>NAV erosion</strong> - the same result the Dashboard and NAV Erosion screens show, for each fund.
          When the list matches your portfolio it is the Dashboard&apos;s assessment; otherwise the Dashboard&apos;s
          method is applied to only the tickers listed. NAV lag (a covered-call fund trailing its underlying) is shown
          but never counted as erosion.</li>
        <li><strong>Per-ticker table</strong> - grade and score, weight, Ulcer Index, Sharpe, Sortino, Calmar, Omega,
          max drawdown, up and down capture, annual price return, total return (price plus dividend yield), annual
          volatility, and the NAV result. Hover a column heading for what good and poor values look like; click it to
          sort.</li>
      </ul>

      <h3 style={heading}>Re-weighting the mix</h3>
      <ul style={list}>
        <li><strong>Optimize Returns</strong> - re-weights the listed tickers toward better return for the risk taken
          (about 60% Sharpe, 40% Sortino). Each name is capped near 40%, and one run cannot cut a current holding below
          about a quarter of its weight. Single-stock option ETFs get no model weight.</li>
        <li><strong>Optimize Income</strong> - re-weights toward higher cash yield (about 70% of the objective) while
          still scoring quality (30%). Yield is reduced by the price decline of funds flagged for NAV erosion, so a big
          distribution on a falling NAV does not win. Each holding is capped near 20%.</li>
        <li><strong>Balanced</strong> - blends the two. The <strong>Safety ↔ Income</strong> slider runs from capital
          preservation (0%) to income (100%); move it, then select Balanced again to re-run.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        In all three, funds the NAV assessment flags for erosion get a smaller maximum weight (NAV lag is not penalized),
        and the result is a <strong>Scenario: Model Allocation Changes</strong> table: whether the model would increase,
        decrease or keep each ticker, the dollar change and approximate shares at the last close, the NAV result, and the
        current and model weights. <strong>Impact Analysis</strong> compares the ratios before and after.
        <strong> Export CSV</strong> downloads the changes, and <strong>Save Snapshot</strong> keeps a few runs to
        compare under <strong>Compare Scenarios</strong>.
      </p>

      <h3 style={heading}>What would it take? (reach a grade)</h3>
      <HelpScreenshot
        src="./help-screenshots/analytics/what-would-it-take.png"
        alt="What would it take? panel with plan option cards, the current and model grade, and the holdings to add to and trim"
        caption="A What would it take? result: the option cards, the grade before and after, and the holdings to add to and trim with the income each change adds or gives up. Dollar amounts and share counts are blurred."
      />
      <p style={{ marginBottom: '0.75rem' }}>
        Pick a grade (B by default) and select <strong>What would it take?</strong>, or use the prompt under the grade
        card when the portfolio is below it. It re-weights only the holdings you already own, on the same period and
        benchmark, trimming the holdings that drag the score most and adding to the ones that lift it most. Tickers on
        the list that you do not own are left out.
      </p>
      <ul style={list}>
        <li><strong>Up to five options</strong> - the main plan, plus alternatives such as <em>Keeps income</em> (money
          moves only into holdings that pay at least as much, so estimated income does not fall), <em>Keeps</em> a
          holding the main plan trims, <em>Without adding to</em> a holding the main plan grows, and <em>Fewer
          changes</em>. Each option card shows its grade, dollars moved, income change and number of changes, and
          badges mark the one with the least moved, the fewest changes, or the most income.</li>
        <li><strong>The plan</strong> - current and model grade, the target score, the amount shifted, then each holding
          to add to or trim with the dollar amount, approximate shares, weight before and after, and the estimated
          income each change adds or gives up at the holding&apos;s current yield. It also names which grade categories
          the change lifts.</li>
        <li><strong>Limits</strong> - no holding grows past 25%. Single-stock ETFs, funds flagged for NAV erosion and
          holdings with unreliable or distressed price history can only shrink; <strong>Search limits and excluded
          holdings</strong> lists them. If the target is not reached, the plan shows the best mix tested.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        The plan describes the past window. It does not forecast future grades or include taxes and trading costs.
        <strong> View full comparison and export</strong> opens the same scenario table as the optimizers.
      </p>

      <h3 style={heading}>Chart tabs</h3>
      <ul style={list}>
        <li><strong>Risk &amp; Returns</strong> - risk vs return scatter, correlation heatmap, drawdown path, and after an
          optimization the efficient-frontier and yield-vs-risk charts.</li>
        <li><strong>Income &amp; Allocation</strong> - sector and type mix, monthly income calendar, trailing yield
          trend, and NAV vs distributions for a selected ticker.</li>
        <li><strong>Backtesting</strong> - growth of $10,000 over a period you pick, risk contribution by holding, and
          rolling Sharpe and Sortino.</li>
        <li><strong>Tools</strong> - a peer lookup for a ticker, and a What-If slider that estimates income and
          volatility if one holding&apos;s weight changes. It does not edit your portfolio.</li>
      </ul>
    </div>
  )
}

export function ConsolidationHelp() {
  return (
    <div>
      <h2>Consolidation Analysis</h2>
      <p style={{ marginBottom: '1rem' }}>
        Consolidation Analysis helps you identify redundant holdings, simulate what would happen if
        you sold one position and bought another, and understand how your holdings have performed
        across different market regimes (bull, bear, sideways, high volatility). It's a powerful
        tool for cleaning up an over-diversified portfolio where multiple holdings are doing the same thing.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The page has three tabs: <strong>Overlap Map</strong>, <strong>Consolidation Simulator</strong>,
        and <strong>Market Regime Analysis</strong>.
      </p>

      {/* Overlap Tab */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Tab 1: Overlap Map</h3>
      <HelpScreenshot
        src="./help-screenshots/consolidation/overlap-map.png"
        alt="Overlap Map with the correlation threshold, summary bar and the first cluster card showing 1-year returns, the BEST marker, shaded correlations and Simulate buttons"
        caption="The Overlap Map at the default 0.80 threshold: the summary bar and the largest cluster, with BEST on its top 1-year performer and a Simulate button on every fund. Dollar amounts and share counts are blurred."
      />
      <p style={{ marginBottom: '0.75rem' }}>
        Groups your holdings by how closely their daily total returns moved over the last year. Funds in the same
        cluster rise and fall together, so holding several of them adds little diversification.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Correlation Threshold</strong> - 0.50 to 0.95 (default 0.80). Lower catches weaker overlaps and makes more clusters; higher flags only near duplicates. After moving it, select <strong>Analyze Overlap</strong> again to regroup; until then the page says which threshold the clusters were built at.</li>
        <li><strong>Summary bar</strong> - clusters found, how many funds overlap, the dollars in clusters as a share of your holdings, and how many funds have no close match.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}><strong>Cluster cards</strong>, largest first. Each is named for what its funds track (for example Gold, Bitcoin, S&amp;P 500 or Small Cap) and shows its share of your holdings. Each fund row lists:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Shares, Value, Monthly Income and Yield</strong> - for the portfolio you are viewing. An Owner view adds up shares across its portfolios.</li>
        <li><strong>1Y Total Return</strong> - one year with distributions reinvested. <strong>BEST</strong> marks the highest full-year return in the cluster. A fund with less than a year of history shows a shorter period with <strong>*</strong> and is not ranked.</li>
        <li><strong>Correlation</strong> - the fund&apos;s average correlation with the others in its cluster. The darker the shading, the more alike: 0.95 or higher is a near duplicate, 0.90 to 0.95 very high overlap. Hover for the level.</li>
        <li><strong>Simulate → [fund]</strong> - opens the Consolidation Simulator selling this fund and buying the cluster&apos;s BEST performer (the next best if this fund is the best). The <strong>▾</strong> beside it lets you buy any other fund in the cluster or in your holdings instead, each listed with its 1-year return.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Totals</strong> row adds up value and monthly income, with the cluster&apos;s blended yield and the average of every pair&apos;s correlation. <strong>Pair correlations</strong> opens a grid of every pair in the cluster and names the closest and loosest pairs.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>No Close Match</strong> lists the funds in no cluster at your threshold, with their nearest cluster (click it to jump there) and their average correlation with that cluster. Your Overlap Map results stay in place while you visit the simulator.
      </p>

      {/* Simulator Tab */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 2: Consolidation Simulator</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Simulates what would happen if you sold one position and moved the proceeds into another.
        Shows the before/after impact on your portfolio income and value, and compares the two
        tickers' historical performance metrics.
      </p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Select the <strong>Sell</strong> ticker from your holdings dropdown, or use <strong>Simulate</strong> on the Overlap Map to fill in both tickers.</li>
        <li>Select the <strong>Buy Into</strong> ticker (can be any symbol, not just your holdings).</li>
        <li>Select a <strong>period</strong> (6M, 1Y, 2Y) for the comparison chart.</li>
        <li>Click <strong>Simulate</strong>.</li>
      </ol>
      <p style={{ marginBottom: '0.75rem' }}>Results include:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Before/After cards</strong> — Portfolio value, monthly income, and yield before and after the trade, with delta indicators.</li>
        <li><strong>Income Change highlight</strong> — Large colored display showing the income dollar and percentage change from the trade.</li>
        <li><strong>Historical Performance Comparison</strong> — Sell vs Buy: Total Return (distributions reinvested), Price Return, Volatility, Max Drawdown, and Sharpe Ratio, over the trading dates both funds share in the selected period.</li>
        <li><strong>Total Return Comparison chart</strong> — Line chart comparing both tickers' total return over the selected period, normalized to 100.</li>
      </ul>

      {/* Market Regime Tab */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 3: Market Regime Analysis</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Shows how each of your holdings has performed during different market conditions — bull runs,
        bear markets, sideways chop, and high volatility periods. This reveals which holdings are
        defensive (hold up in bear markets) and which are momentum-driven (only shine in bull markets).
      </p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Use the <strong>ticker picker</strong> to select which holdings to include (Select All / Clear All available).</li>
        <li>Choose a <strong>period</strong> (1Y, 2Y, 3Y).</li>
        <li>Click <strong>Analyze</strong>.</li>
      </ol>
      <p style={{ marginBottom: '0.75rem' }}>Results include:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Market Regime Timeline</strong> — A shaded chart showing which periods were classified as Bull (green), Bear (red), Sideways (gray), and High Volatility. Helps you understand what conditions your data covers.</li>
        <li><strong>Performance by Regime table</strong> — Each row is a ticker; columns are grouped by regime (Bull / Bear / Sideways / High Vol). Within each regime: Price Return %, Income Return %, Total Return %, and Max Drawdown %. Tickers with limited history show a warning badge (!).</li>
        <li><strong>Total Return by Regime bar chart</strong> — Grouped bars comparing all tickers across each market regime visually.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Use regime analysis to ensure you have some holdings that hold up in bear markets (low bear
        drawdown, positive bear income return) and aren't entirely dependent on bull-market conditions.
      </p>
    </div>
  )
}

export function MacroDashboardHelp() {
  return (
    <div>
      <h2>Macro Regime Dashboard</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Macro Regime Dashboard shows current macroeconomic conditions, analyzes your portfolio's
        sensitivity to macro factors, illustrates rule-based allocation comparisons, and benchmarks your income allocation.
        Its model labels and percentages are educational scenario outputs, not personalized investment advice or directions to trade.
        The tabs are grouped under Market read, Market internals and Your portfolio.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/macro-dashboard/Screenshot 2026-05-09 124729.jpg" alt="Macro Regime Dashboard" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Tab 1: Macro Conditions</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Displays the current macro regime (e.g., Stable Inflation + Stable Rates) along with alert
        badges for notable conditions like Oil Rising or Rising Volatility. Shows sparkline charts
        for key indicators: Inflation Expectations, Oil (WTI), 10-Year Yield, Short-Term Rate, VIX,
        Dollar Index, and Credit Spreads, each with 3-month trend direction and change.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/macro-dashboard/Screenshot 2026-05-09 124802.jpg" alt="Macro Conditions tab showing economic indicators" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 2: Portfolio Exposure</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Shows how your portfolio is allocated across macro sensitivity tags, and how well that mix
        lines up with current inflation, rate, and oil conditions. The header shows the
        <strong>Current Regime</strong>, a <strong>Portfolio Alignment</strong> score with a label
        (Well Positioned, Slightly Favorable, Neutral, Slightly Unfavorable, or Poorly Positioned),
        and <strong>Total Value</strong>. A bar chart breaks down portfolio value by sensitivity tag:
        Inflation Benefiting, Inflation Negative, Inflation Neutral, Rate Sensitive (Positive),
        Rate Sensitive (Negative), Rate Sensitive (Mild), Commodity Linked, Safe Haven, and Growth Equity.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Holdings Detail</strong> table lists every holding with Ticker, Description, Pillar,
        Value, % Port, Sensitivity, Source, Score, and Label. Label is Favorable, Neutral, Unfavorable,
        or Excluded. Unfavorable rows also offer a <strong>Consolidate</strong> button. A holding can
        have more than one sensitivity tag. If more than 20% of the portfolio is Unclassified, a warning
        appears above the table.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        Source shows how the tags were chosen: Override, Pillar, Category, Sector, Name, or Unclassified.
        There is no confidence score. To confirm or change a tag, use the Classifications tab.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/macro-dashboard/Screenshot 2026-05-09 124826.jpg" alt="Portfolio Exposure breakdown by macro sensitivity" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 3: Rebalancing Tilts</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Based on current macro conditions, suggests which sensitivity categories to overweight or
        underweight. Provides per-holding action recommendations (increase, hold, reduce, sell)
        to better align your portfolio with the macro environment.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/macro-dashboard/Screenshot 2026-05-09 124844.jpg" alt="Rebalancing Tilts recommendations" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 4: Income Benchmark</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Compares your portfolio's income allocation against a target benchmark split across 8 income
        categories: Covered Call, BDCs, CEFs, REITs, Preferred Stock, Dividend Growth, Commodities/Gold,
        and Bonds/Fixed Income.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Summary cards</strong> — Portfolio value, annual/monthly income, blended yield, and diversification score.</li>
        <li><strong>Bar chart</strong> — Visual comparison of actual vs. target allocation for each bucket.</li>
        <li><strong>Comparison table</strong> — Sortable columns for target %, actual %, over/under, shares, value, monthly income, yield, and $ to target. Click a bucket row to expand and see individual holdings.</li>
        <li><strong>Edit Targets</strong> — Click to customize the target allocation percentages. Targets must sum to 100%. Custom targets are saved per-profile. Use "Reset to Defaults" to revert.</li>
        <li><strong>Bucket reassignment</strong> — In an expanded bucket, use the dropdown on any holding to move it to a different bucket or exclude it from the benchmark.</li>
        <li><strong>Excluded Holdings</strong> — Holdings excluded from the benchmark appear at the bottom with a dropdown to reassign them.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/macro-dashboard/Screenshot 2026-05-09 124904.jpg" alt="Income Benchmark allocation comparison" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 5: Classifications</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Review auto-classified tags and override them for any holding. Each row shows Ticker, Description,
        Source, Current Classification, Score, and Actions.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        Auto-classification uses this fallback order. The Source column names the step that produced the tags:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Override</strong> — a tag you saved on this tab.</li>
        <li><strong>Pillar</strong> — the holding's pillar type, when it is Hedged Anchor, Anchor, Gold/Silver, Booster, Juicer, BDC, or Growth. Generic types such as ETF, Stock, Equity, Fund, CEF, or Bond are skipped.</li>
        <li><strong>Category</strong> — the fund's Yahoo Finance category.</li>
        <li><strong>Sector</strong> — the Yahoo Finance sector, if no category matched.</li>
        <li><strong>Name</strong> — words in the Yahoo Finance name, the holding description, or the ticker.</li>
        <li><strong>Unclassified</strong> — none of the steps above produced a tag.</li>
      </ul>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Filter buttons</strong> — All, Overridden, Auto-classified, or Excluded.</li>
        <li><strong>Edit</strong> — Opens a multi-select list of sensitivity tags. A holding can have more than one tag.</li>
        <li><strong>Save</strong> — Stores your selection as an override.</li>
        <li><strong>Exclude</strong> — Removes the holding from macro exposure calculations.</li>
        <li><strong>Cancel</strong> — Closes the editor without saving.</li>
        <li><strong>Revert</strong> — Appears on overridden holdings. Removes the override and returns to auto-classification.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        When you are choosing a tag, think about how the fund behaves:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Rate Sensitive (Positive)</strong> — floating-rate, bank/senior loans, and BDCs.</li>
        <li><strong>Rate Sensitive (Negative)</strong> — long bonds, preferreds, REITs, utilities, and many covered-call or option-income funds.</li>
        <li><strong>Rate Sensitive (Mild)</strong> — short-term bonds and many dividend equity funds.</li>
        <li><strong>Inflation Benefiting</strong> — TIPS, commodities, and energy.</li>
        <li><strong>Inflation Negative</strong> — long bonds, high yield, preferreds, and utilities.</li>
        <li><strong>Inflation Neutral</strong> — typical dividend or value equity.</li>
        <li><strong>Commodity Linked</strong> — oil, energy, MLPs, and broad commodities.</li>
        <li><strong>Safe Haven</strong> — gold, silver, and precious metals.</li>
        <li><strong>Growth Equity</strong> — growth and tech funds.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        The best check is the fund's own strategy or holdings. These tags then feed Portfolio Exposure
        and the Rebalancing Tilts suggestions. The Income Benchmark tab uses a different set of income
        buckets, so do not mix those up with these macro tags.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/macro-dashboard/Screenshot 2026-05-09 124932.jpg" alt="Classifications tab for macro sensitivity overrides" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 6: Regime Quadrants</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Uses a Markov Chain transition model to classify the current macroeconomic regime into one of
        four quadrants based on the direction of growth and inflation, then projects forward probabilities
        of transitioning to other regimes. Data is sourced from FRED economic indicators and market proxies.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>FRED setup:</strong> The FRED indicator and FRED-adjustment features require your own API key.
        Get one from{' '}
        <a href="https://fredaccount.stlouisfed.org/apikeys" target="_blank" rel="noreferrer">fredaccount.stlouisfed.org/apikeys</a>,
        then open <strong>Settings → FRED Economic Data</strong>, paste the key, choose <strong>Test key</strong>,
        and save it. The key stays in this device&apos;s local application database. Without a valid key, the
        dashboard keeps its market-proxy view but does not display FRED indicators or FRED-based adjustments.
      </p>
      <p style={{ marginBottom: '0.75rem', fontSize: '0.85rem', color: 'var(--text-dim)' }}>
        This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.{' '}
        Review the <a href="https://fred.stlouisfed.org/docs/api/terms_of_use.html" target="_blank" rel="noreferrer">FRED API Terms of Use</a>.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>The Four Quadrants</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Q1 Goldilocks</strong> — Growth UP + Inflation DOWN. Favors equities, tech, and growth stocks.</li>
        <li><strong>Q2 Reflation</strong> — Growth UP + Inflation UP. Favors commodities, energy, and equities.</li>
        <li><strong>Q3 Stagflation</strong> — Growth DOWN + Inflation UP. Favors gold, TIPS, and utilities.</li>
        <li><strong>Q4 Deflation</strong> — Growth DOWN + Inflation DOWN. Favors long-term bonds, cash, and defensives.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/macro-dashboard/Screenshot 2026-05-09 124944.jpg" alt="Regime Quadrants showing macro classification" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How Classification Works</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The current quadrant is determined using real economic data from FRED (Federal Reserve Economic Data):
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Both axes measure direction, not level.</strong> The question is whether growth and inflation are speeding up or slowing down, not whether they are high or low compared with history.</li>
        <li><strong>Growth</strong> — Average of five Z-scores: Industrial Production, Housing Starts and Nonfarm Payrolls (year-over-year growth now minus 3 months ago), the Unemployment Rate (3-month change, rising counts against growth) and Jobless Claims (13-week change in the 4-week average, rising counts against growth).</li>
        <li><strong>Inflation</strong> — Average of two Z-scores: CPI and Core CPI (year-over-year inflation now minus 3 months ago).</li>
        <li><strong>Leading inflation signals</strong> — 10Y breakevens, Brent crude and retail gasoline (13-week change). These move before measured CPI, so they are shown separately and only tilt the forecast; they do not set the current quadrant.</li>
        <li><strong>Z-score</strong> — The recent change measured from zero (no change), in units of its typical size since 2000. The typical size is the median absolute change, so the 2020 spike does not distort the scale. Positive = accelerating (or improving), negative = decelerating (or worsening), so the sign always matches the indicator card.</li>
        <li>If Growth Z {'>'} 0 and Inflation Z {'<'} 0 → Q1 Goldilocks. Growth Z {'>'} 0 and Inflation Z {'>'} 0 → Q2 Reflation. And so on.</li>
      </ul>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Headline vs. Forecast Starting Point</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The headline quadrant comes from FRED economic data, which is monthly. The forecast needs a long weekly
        history to learn how often each quadrant turns into another, so it is trained on market prices instead:
        stock momentum (SPY + XLI) against the TIPS-to-Treasury ratio (TIP / IEF), weekly since 2007. The forecast
        therefore starts from the quadrant those market prices show today, listed as the <strong>Transition
        Engine</strong>. When the two disagree, <strong>State Alignment</strong> reads <strong>Mixed Signal</strong>:
        the economy and markets are telling different stories, and the forecast probabilities are measured from the
        market quadrant, not the headline. FRED growth and inflation momentum, the leading inflation signals and
        stress indicators then tilt those probabilities (see below).
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        Every card and section on the page carries a small tag saying which side it comes from:{' '}
        <strong>Economic data</strong> (cyan) for the headline, or <strong>Market prices</strong> (pink) for the
        forecast. Economic data covers the Current Quadrant, the Growth and Inflation Z-Score cards, Macro
        Classification, the FRED Economic Indicators and the Economic Data Map. Market prices covers the{' '}
        <strong>Stay Next Week</strong> card, Transition Engine, the Market Growth Trend / Market Inflation Trend /
        Primary Risk chips, the Market Price Map, every forecast section, Historical Regime Distribution and Model
        Accuracy. Without a FRED key the headline
        also uses market prices, and its tags change to match. Open <strong>How to read this page</strong> under the
        classification row for a side-by-side comparison with today&apos;s readings.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>FRED Economic Indicators Card</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Shows each FRED series with its previous and current reading (in the same units), its Z-score,
        its direction (Accelerating/Decelerating or Improving/Worsening for growth and inflation;
        Rising/Falling for financial conditions and sentiment) and an extremity level (Normal, Elevated,
        or Extreme). "Elevated" means the Z-score is beyond ±1.0, "Extreme" beyond ±2.0. Growth,
        inflation and leading-inflation cards score recent change; HY spreads, the yield curve and
        consumer sentiment are still scored by level.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Economic Data Map and Market Price Map</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Two scatter plots, one per side of the page. In both, each dot is color-coded by quadrant, the
        quadrant lines cross at the origin (0,0) — upper-right is Q2 Reflation, upper-left Q3 Stagflation,
        lower-left Q4 Deflation, lower-right Q1 Goldilocks — and the diamond marked &ldquo;Now&rdquo; is
        today&apos;s reading, colored by its quadrant.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Economic Data Map</strong> (needs a FRED key) — the headline&apos;s growth and inflation composites,
          one dot per month since 2001, using exactly the same Z-scores as the Current Quadrant. A month is plotted only
          when most growth inputs and both CPI measures have a reading for it. A line traces the last 12 months into
          &ldquo;Now&rdquo;, which is today&apos;s headline and uses each indicator&apos;s latest reading even when they come
          from different months. The Z-scores are measured against each series&apos; full history, including later years,
          so this map describes the past rather than replaying what the model would have said at the time.</li>
        <li><strong>Market Price Map</strong> — every week since 2007 (about 1,000 weekly observations, the same history
          the Markov forecast is trained on). The X-axis is stock momentum (average 13-week change of SPY and XLI) and
          the Y-axis is the 13-week change in the TIPS-to-Treasury ratio (TIP / IEF).</li>
        <li><strong>How often they agree</strong> — the Economic Data Map&apos;s description shows the share of months
          since 2007 in which both maps were in the same quadrant (comparing each month with the last market week of
          that month). It has been well under half, so a Mixed Signal is common.</li>
      </ul>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Reading the Maps: Dots, Trail and NOW</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Faint dots</strong> — one per month (Economic Data Map) or week (Market Price Map) of history, colored by the quadrant it fell in.</li>
        <li><strong>White trail</strong> (Economic Data Map) — the last 12 monthly readings joined in order, ending at NOW. Hover any outlined dot for its month and scores. A trail that stays in one corner and moves away from the center is a firm regime; a trail that zig-zags across the lines near the center means the economy is between regimes.</li>
        <li><strong>NOW</strong> — today&apos;s reading. On the Economic Data Map it uses each indicator&apos;s latest value even when they come from different months, so its last step can be larger than the others.</li>
      </ul>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Which Map Is More Accurate?</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Neither, in general — they answer different questions. The <strong>Economic Data Map</strong> is better at
        describing the economy: it uses real output, jobs and price data, but that data is published weeks after each
        month and is often revised, so it confirms a regime rather than spotting one early. The <strong>Market Price
        Map</strong> is better as an early signal: prices update weekly and usually move months before the economic
        data, but they are noisier — sentiment, rate moves and sell-offs can push it into a quadrant the economy never
        reaches, and TIP / IEF is only a rough stand-in for inflation. The forecast is trained on the market map.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        A simple rule: use the market map for <strong>timing</strong>, wait for the economic map to
        <strong> confirm</strong> before a big change, and be most confident when both agree and both are well away
        from the center. Use the <strong>Backtest</strong> panel to check this against history.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Signal Strength Card and Map Badges</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the classification row, the <strong>Signal Strength</strong> card says how much weight today&apos;s
        reading deserves and what it suggests doing. Each map title also carries a <strong>Strong / Moderate / Weak
        reading</strong> badge. The rating looks at three things:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Distance from the borders</strong> — how far NOW sits from the nearest quadrant line, in Z-score units. The quadrant depends on both axes, so the axis closest to its line counts. Under 0.5 is <strong>weak</strong> (a small change could flip the quadrant), 0.5–1.0 is <strong>moderate</strong>, and 1.0 or more is <strong>strong</strong>. Market readings are divided by their own typical spread (median absolute deviation) so both maps use the same yardstick.</li>
        <li><strong>Held its quadrant</strong> — whether NOW and the two monthly readings before it (economic map), or the last four weeks (market map), were all in the same quadrant.</li>
        <li><strong>Agreement</strong> — whether the two maps show the same quadrant. Historically they agree well under half the time.</li>
      </ul>
      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>When to Act</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Strong signal → Reasonable to act</strong> — the maps agree, both readings are at least moderate, and both have held their quadrant. Tilt toward the quadrant&apos;s favored holdings in steps over a few weeks rather than all at once.</li>
        <li><strong>Moderate signal → Small steps only</strong> — the maps agree, but one reading is weak or has only just arrived. Small tilts at most; add to them only if the next update confirms.</li>
        <li><strong>Possible turn → Watch, do not act yet</strong> — market prices sit clearly and steadily in another quadrant while the economic data is near a border. Markets often move first; act only if the next one or two monthly economic updates move the same way.</li>
        <li><strong>Conflicting signals → Hold</strong> — both maps are clear of their borders but in different quadrants. There is no reliable direction until one side changes.</li>
        <li><strong>Weak signal → Hold</strong> — readings are near the borders, or the maps disagree. The quadrant could change on the next update.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Quadrant calls are about tilts, not all-in moves. These labels are an educational guide, not investment advice.
        The in-page <strong>How to read this page</strong> panel repeats these rules next to today&apos;s numbers.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Backtest</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Backtest</strong> panel below the maps checks how each map&apos;s quadrant lined up with what assets
        did next. Select <strong>Run backtest</strong>; the first run downloads full price history and takes a few
        seconds. Choose any <strong>From</strong> and <strong>To</strong> dates, or a preset (All data, Last 10, 5 or 2
        years). The available range is not fixed: it runs from the first to the last week where every input has data
        and extends automatically as new weeks and months are published. Dates outside it are moved to its edges.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Strategies</strong> — each week, hold the quadrant&apos;s favored asset for the next week (Q1 QQQ, Q2 DBC, Q3 GLD, Q4 TLT), using the Economic Data Map, the Market Price Map, or only weeks when both agree (otherwise an equal-weight mix). Compared with an equal-weight mix of the four and with SPY: annual return, total return, worst drop and volatility, plus a growth-of-$1 chart.</li>
        <li><strong>Hit rate</strong> — how often the favored asset was the best of the four over the next 1, 4 or 13 weeks (chance is 25%), split by Strong, Moderate and Weak readings and by whether the maps agreed. If Strong readings hit more often than Weak ones, the Signal Strength card is worth trusting.</li>
        <li><strong>Average return by quadrant</strong> — the average forward return of each asset after each quadrant reading, with the favored asset in bold.</li>
        <li><strong>Economic data: Revised or As first published</strong> — FRED revises payrolls, industrial production, housing starts and claims, sometimes a lot, so a backtest on today&apos;s revised values flatters the Economic Data Map: it sees numbers nobody had at the time. <em>As first published</em> rebuilds the map from each month&apos;s first-released value (FRED&apos;s ALFRED archive), scored exactly the same way. Compare the two runs: the gap is how much revisions helped. Needs a FRED key; the first-release data is cached for a day. Two simplifications remain: each Z-score is still scaled by the series&apos; whole history, and every month uses first-release values even for months that had been revised by then.</li>
        <li><strong>Limits</strong> — each economic month is used only from the end of the following month to allow for publication delays, but its Z-scores are scaled on full, revised history, so it looks somewhat better than it would have in real time. No trading costs or taxes. Past results do not guarantee future results.</li>
      </ul>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Reading the Backtest: What Am I Looking At?</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The backtest answers one question: <strong>if you had followed each map&apos;s quadrant every week, what would
        $1 have grown into?</strong> Each line on the chart is a different way of investing that $1. Open
        <strong> What am I looking at?</strong> in the backtest panel for the same guide, plus takeaways worked out for
        the date range you picked.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Economic Data Map</strong> (cyan) — follows the FRED headline quadrant.</li>
        <li><strong>Market Price Map</strong> (pink) — follows the market-price quadrant, the one the forecast uses.</li>
        <li><strong>Only when maps agree</strong> (yellow) — holds the favored asset only when both maps show the same quadrant; otherwise splits evenly across all four.</li>
        <li><strong>Equal weight of the four</strong> (gray) — ignores the quadrants and holds 25% each of QQQ, DBC, GLD and TLT. This is the &ldquo;do nothing clever&rdquo; baseline every quadrant strategy has to beat.</li>
        <li><strong>S&amp;P 500 (SPY)</strong> (purple) — buy and hold, for comparison.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>The chart.</strong> The vertical axis is the value of $1 — a line ending near 8.5 means $1 became about
        $8.50. The axis is logarithmic, so each step up is a multiple and a steady slope means steady compounding; labels
        below 1 such as 9, 8, 7 mean 0.9, 0.8, 0.7. Where lines spread apart one approach was pulling ahead; where they
        run together the choice did not matter much. Crises (2008–2009, 2020, 2022) show which approaches protected you.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>The table.</strong> <em>Annual return</em> is the average yearly growth (CAGR). <em>Total</em> is the
        whole period — +756% means $1 became about $8.56. <em>Worst drop</em> is the largest fall from a peak to a low,
        a measure of how painful the worst stretch would have been. <em>Volatility</em> is how much returns bounce around
        each year; lower is a smoother ride.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>What the full history showed</strong> (February 2006 to November 2026, when this guide was written —
        the panel recalculates for whatever range and data you have):
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Market Price Map was the standout</strong> — about the same annual return as SPY (10.8% vs 10.7%) with roughly half the worst drop (-28% vs -55%). Most of that came from 2008–2009: markets flipped to Q4 Deflation early and the strategy held Treasuries while stocks fell.</li>
        <li><strong>Economic Data Map lagged</strong> — 8.8% a year, barely above the equal-weight mix, with a deeper worst drop (-44%). It is slower, so it tends to switch after the move has happened.</li>
        <li><strong>&ldquo;Only when maps agree&rdquo; was the weakest</strong> — 7.1% a year. The maps agreed only about a third of the time, and those weeks were not especially good picks, so most of the time it sat in the equal-weight mix.</li>
        <li><strong>Equal weight set a high bar</strong> — 8.4% a year with the smoothest ride (10% volatility, -27% worst drop).</li>
        <li><strong>Picking the single best asset was close to chance</strong> — the favored asset was the best of the four only about 25–27% of the time, against 25% by luck. The market map&apos;s edge came mainly from avoiding disasters, not from picking winners.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Caveats.</strong> One event can drive the result — use <strong>Last 10 years</strong> or <strong>Last 5
        years</strong> to see whether an edge holds up without 2008. There are no trading costs or taxes, and the
        economic map uses revised data that was not available in real time, which flatters it. The practical reading:
        the market map has been most useful as a <strong>risk-off warning</strong> (step toward safety when it shows Q4
        Deflation), not as a way to pick each week&apos;s top asset. Past results do not guarantee future results; this
        is not investment advice.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>This Week's Outlook — Next Week Probabilities</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Four cards showing <strong>this week's specific</strong> probability of transitioning to each quadrant
        next week. Unlike the historical transition matrix (which shows long-run averages), these probabilities
        are adjusted for current conditions using three techniques:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Conditional matching</strong> — Filters historical transitions to only weeks with similar growth/inflation momentum direction, so the probabilities reflect periods that "looked like now."</li>
        <li><strong>FRED momentum tilts</strong> — When FRED growth or inflation is clearly moving (Z beyond ±1.0) against the market-price quadrant, the model shifts probability toward the quadrant that matches the FRED direction. Leading inflation signals (breakevens, Brent, gasoline) do the same for the inflation side when their average is beyond ±0.75. Credit spreads, the yield curve and consumer sentiment add stress tilts.</li>
        <li><strong>Historical baseline</strong> — Shown below each probability for comparison. This is the long-run average from the full transition matrix.</li>
        <li><strong>Delta arrows (▲/▼ Xpp)</strong> — The difference in percentage points between this week's adjusted probability and the historical baseline. For example, "▲ 4.0pp" means this week's probability is 4 percentage points higher than usual. On the "Stay" card, a green ▲ means conditions favor persistence; an orange ▲ on a transition card means elevated risk of moving to that quadrant.</li>
        <li><strong>Similar historical weeks</strong> — The subtitle shows how many past weeks matched current momentum conditions. More matches mean higher confidence in the adjusted probabilities.</li>
      </ul>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Historical Transition Matrix (Heatmap)</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        A 4×4 grid showing the <strong>long-run historical</strong> probability of moving from one quadrant (row) to another
        (column) in a single week. These are unadjusted averages across all observations — they do not factor
        in current conditions. Read it as: "Historically, from this row, there was an X% chance of being in
        this column next week."
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>▶ arrow</strong> — Marks the row for the current quadrant. This is the row that matters most — it shows where we might go next.</li>
        <li><strong>Numbers in parentheses</strong> — The count of times that specific transition actually occurred in the historical data. Higher counts mean more confidence in that probability.</li>
        <li><strong>Diagonal values</strong> — The "self-transition" or stickiness of each regime. High diagonal values (e.g., 85%) mean regimes tend to persist week-to-week.</li>
        <li>Compare this matrix to the "This Week's Outlook" cards above to see how current conditions shift the probabilities versus the long-run baseline.</li>
      </ul>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>4-Week Outlook Cards</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Four cards above the forward projections chart showing the probability of being in each
        quadrant at the 4-week horizon. The highest-probability quadrant is highlighted with
        a colored border. This is the quick-read summary of where things are heading.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Forward Projections (Stacked Bar Chart)</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Shows the probability distribution across all four quadrants at 1, 2, 4, 8, and 13 week
        horizons. Calculated week by week: the first weeks use this week's adjusted probabilities,
        and the adjustments fade toward the unadjusted historical matrix (to about half by week 4
        and under 10% by week 13),
        because current signals have a shelf life of weeks, not a quarter. Over longer horizons,
        probabilities converge toward the long-run historical distribution.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Uncertainty Bands</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The range under each 1-month and 2-month card, for example <strong>31% (12–55%)</strong>, is a 95% credible
        band. The transition matrix is estimated from a limited history, so its probabilities are uncertain themselves. The model
        draws 10,000 plausible matrices consistent with that history, runs the same projection (with this week's
        adjustments and the same fade) through each, and reports the middle 95% of the results. Hover a bar in the
        chart to see the band at every horizon, and <strong>most likely in X% of draws</strong>: how often that
        quadrant came out on top.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Why the history counts for less than it looks</strong> — Each weekly quadrant uses a 13-week price change, so neighbouring weeks share 12 of their 13 weeks of data. The band discounts the transition counts for that overlap, so it doesn't claim more certainty than the data supports.</li>
        <li><strong>What the band does not cover</strong> — The FRED, credit, curve and sentiment adjustments are applied as they are, so the band shows uncertainty in the historical matrix around them, not doubt about the adjustments themselves.</li>
        <li><strong>Reading it</strong> — A wide band means the history can't tell the outcomes apart well. If two quadrants' bands overlap heavily, treat them as close calls even when one headline number is higher.</li>
        <li>The headline percentages and the Brier scores are unchanged; the band is shown beside them.</li>
      </ul>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Long Run and Typical Stay (Historical Regime Distribution)</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Under each quadrant's share of past weeks, three more lines describe the transition matrix itself:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Long run</strong> — The share of weeks the matrix settles at if it runs for a very long time, with a 95% band. It is usually close to the historical share; a big gap means the history is still far from its long-run mix (for example, one long stretch dominates it).</li>
        <li><strong>Typical stay</strong> — How many weeks a stay in this quadrant usually lasts, worked out from the chance of staying another week, with a 95% band.</li>
        <li><strong>Seen</strong> — How many completed stays the weekly history actually has and their average length, for comparison. The stay still going on today isn't counted.</li>
        <li>Stays look short (a few weeks) partly because weeks near a border can flick into the next quadrant and straight back; the long-run share is less affected by that.</li>
      </ul>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Band Check (under the Brier Scores)</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Each weekly prediction is saved with its band, so the bands can be checked against what actually happened.
        One prediction can't be right or wrong about a range (the quadrant either happens or it doesn't), so the check
        looks at all the scored predictions for a horizon together: for each quadrant it compares the share of
        predictions where that quadrant actually happened with the average prediction, and with the range the bands allow
        once the luck of a limited number of predictions is added.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>✓ / ✗</strong> — Whether the realized share landed inside the range. Honest bands land inside about 95% of the time, so an occasional ✗ is expected; ✗s that keep showing up mean the bands are too narrow.</li>
        <li><strong>Replayed weeks</strong> — So the check doesn&apos;t wait months for live predictions, past weeks since about five years into the history are replayed once: each week&apos;s prediction and band are rebuilt from the quadrant labels known that week (nothing later), then scored against what followed. A replayed prediction is the market-only engine, without the FRED, credit, curve and sentiment tilts, so it mostly tests how wide the bands are. Each card says how many of its predictions are replayed and how many live. The Brier scores use live predictions only.</li>
        <li><strong>Collecting data</strong> — The check needs 8 scored predictions logged with a band. The replay runs in the background the first time the tab loads, so the check can show Collecting data until the next load.</li>
        <li><strong>Overlap</strong> — Weekly 1- and 2-month predictions overlap in time, so their outcomes move together and the range understates the real spread. Read a ✗ there as a hint, not proof.</li>
      </ul>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Markov Chain Transition Bars</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Horizontal bar chart showing 1-week transition probabilities from the current quadrant.
        The "Stay in Q{'{n}'}'" bar shows persistence probability. Other bars show the chance of
        transitioning to each alternative regime. The highest non-self transition is flagged as
        "Primary Risk" if above 25%.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Interpretation Card</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        A narrative summary that puts the numbers in context:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Regime Change badge</strong> — <strong>Regime Stable</strong> (green: high chance of staying put), <strong>Regime Change Possible</strong> (orange: moderate risk, or one FRED indicator at an extreme), or <strong>Regime Change Imminent</strong> (red: low chance of staying put, or two or more FRED indicators at extremes), followed by the headline quadrant. When market prices sit in a different quadrant from the headline, the badge is never green, and the card names the quadrant markets are pricing (where the forecast starts).</li>
        <li><strong>Growth/Inflation trends</strong> — Direction and 4-week change of the market-price measures (stock momentum and the TIP / IEF ratio), not the FRED scores.</li>
        <li><strong>Primary Risk</strong> — The most likely alternative quadrant and its weekly probability, measured from the market (Transition Engine) quadrant.</li>
        <li><strong>Likely Direction of Change</strong> — A paragraph explaining what FRED data suggests about where conditions are heading: growth and inflation momentum, leading inflation signals when they disagree with measured CPI, credit and curve stress, and sentiment.</li>
      </ul>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Asset Class Performance Table</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Shows how five asset classes actually did in each quadrant, measured from their own price history: Tech/Growth
        (QQQ), Commodities (DBC), Gold (GLD), Long-Treasuries (TLT) and Staples (XLP), with the S&amp;P 500 (SPY) as a
        reference row. Each cell is the average return in the week <em>after</em> a Friday in that market-price quadrant,
        annualized, so nothing uses information from after the signal. The current quadrant column is marked with a star.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Colors</strong> — Green is the best of the five in that quadrant, red the worst. The S&amp;P 500 row is for comparison and isn't ranked.</li>
        <li><strong>Up X% of wks</strong> — How often the asset rose in the following week.</li>
        <li><strong>Hover a cell</strong> — The 95% range of the average, volatility, number of weeks, rank, and the old rule-of-thumb rating (Best, Good, Neutral, Underperform, Low fit) for comparison.</li>
        <li><strong>How much to trust it</strong> — Weekly returns are noisy, so an average over a few hundred weeks can move a lot. If a cell's range crosses zero, the history doesn't show a reliable edge there. Quadrants are the market-price ones (the forecast's map), and the star follows the headline quadrant.</li>
        <li>If the price download fails, the table falls back to the rule-of-thumb ratings and says so.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 7: Risk Consensus</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Six readings each vote risk-on, neutral or risk-off every week - a 16-indicator scorecard, a hidden Markov model, a
        statistical jump model, the market quadrant rule (based on the ORCA rule), hedged high-yield credit (HYG minus 0.45 x IEF)
        and this dashboard&apos;s Regime Quadrants - and the consensus is their average: +0.33 or above is Risk-on, -0.33 or below
        is Risk-off, anything between is Neutral. A four-model Blend is shown beside it for comparison, with context rows
        (S&amp;P 500 participation, stocks vs credit, Fed net liquidity, VIX term structure, valuation) and a 3-year weekly strip with the S&amp;P 500 charted above it.
        <strong> Which rules have worked</strong> replays every rule with only the data known at the time and scores it against what
        the S&amp;P 500 did next. See the <strong>Risk Consensus</strong> help page for the full rules.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 8: Macro Pulse</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The monthly growth/inflation regime, trend cards for the S&amp;P 500, gold and bitcoin, a weekly market-priced
        cross-check, and the US Treasury yield curve with an explanation of curve inversion. See the <strong>Macro Pulse</strong>
        help page for details.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 9 · Trend Overlay</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A position guide for about 50 ETFs that combines the growth/inflation regime markets are confirming with each ETF&apos;s own
        volatility-adjusted trend, plus 20 years of accuracy statistics comparing its regime call with the Market Price Map and the
        Economic Data Map. <Link to="/help?topic=trend-overlay">Read the Trend Overlay guide</Link>
      </p>
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 10 · Orca</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Compares the fixed Baa-spread rule, the Orca HYG price rule and Hedged HYG. The tab shows raw and confirmed market quads,
        weekly history, a monthly PMI and core CPI check, and an S&amp;P 500 backtest. <Link to="/help?topic=orca">Read the Orca guide</Link>
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 11 · VIX</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The volatility term structure (VIX9D, VIX, VIX3M, VIX6M) now, at the prior close, a week and a month ago, with 1-year and 10-year
        percentiles. VIX ÷ VIX3M sets the state: under 0.85 calm, 0.85-0.95 normal, 0.95-1.00 flattening, 1.00 or more inverted. VIX9D 5%+ above
        VIX flags near-term stress. Lower cards show the volatility premium (VIX minus 21-day realized S&amp;P 500 volatility), the SPX 25-delta
        put-minus-call skew from the option chain nearest 30 days, the CBOE SKEW index and VVIX. The SPX skew has no free history, so the app
        logs one reading per trading day in market hours and shows its percentile after 20 days. Use the ? buttons on the tab for details.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 12 · Breadth</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        How many stocks, sectors and markets take part in the move: the share of S&amp;P 500 members above their 50- and 200-day averages,
        net 52-week highs, each sector&apos;s median member, divergence flags against the index and high-yield credit, CFTC futures positioning
        and CBOE put/call ratios, 18 country funds and the dollar, sector heat map, ratio gauges (RSP/SPY, IWM/SPY, defensives vs cyclicals) and
        cross-asset trends. Every trading day the app saves the readings for backtesting - the final row after each close, even when the tab
        is not open - and the tab&apos;s <strong>Download log (CSV)</strong> button exports them. Rows rebuilt from today&apos;s member list are
        stored separately and flagged, because they miss stocks that left the index.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 13 · Liquidity</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Tether (USDT) supply&apos;s 60-day change against bitcoin (1, 2, 3 or 10 years), with the date the current expanding or contracting run
        began; USDT, USDC and total stablecoin supply over 7, 30 and 60 days; bitcoin&apos;s average next-60-day return in each state since 2018;
        and the Fed&apos;s plumbing - net liquidity (assets minus the Treasury account minus reverse repo), bank reserves and SOFR minus IORB.
        Sources: DefiLlama, FRED (needs your key) and Yahoo. Use the ▸ notes on each card for how to read them.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 14 · Fundamentals</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A watchlist of up to 15 US-listed stocks with price, market value, P/E and forward P/E, estimated EPS growth, PEG, revenue growth, net
        margin, free-cash-flow yield, net debt / EBITDA, dividend yield, payout of earnings and of free cash flow, dividend growth and the
        52-week range. Click a column to sort and a row for a detail card with analyst estimates and revenue, EPS and dividend bars. Data comes
        from Yahoo Finance; when Tiingo is enabled in Settings its annual statements are used instead, with Yahoo filling any gaps. An optional
        Alpha Vantage key fills in analyst estimates Yahoo does not have. Each stock
        is fetched once a day and saved.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Tab 15 · Fear &amp; Greed</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Under <strong>Market internals</strong>, open <Link to="/macro-dashboard?tab=fear-greed">Fear &amp; Greed</Link> to
        see how much risk US investors are taking. Overview compares the current index with four earlier readings.
        Timeline shows the past year. Both views include the seven indicators behind the score.{' '}
        <Link to="/help?topic=fear-greed">See how to read the gauge, timeline and indicator charts.</Link>
      </p>
      <FearGreedOverviewShot />

      <h3>Options Positioning</h3>
      <p>Compare put and call walls across SPY, QQQ, IWM and DIA under Market internals.{' '}
        <Link to="/help?topic=options-positioning">Read the illustrated guide to option walls and gamma.</Link></p>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Data health</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>≡ Data health</strong> button beside the dashboard title opens a check of every source the tabs use: green = current,
        amber = older than that source normally runs or it had a problem, grey = that tab has not been opened since the app started. It also
        shows whether Tiingo, Yahoo, FRED{ETRADE_DATA && ', E*TRADE'} and Alpha Vantage are answering, the records the app saves one day at a time for backtesting (breadth log, SPX skew,
        CBOE put/call, IV rank, fundamentals) and the newest automatic database backup.
        See <Link to="/help?topic=health-of-data">Health of Data</Link> for portfolio quotes and Yahoo request counts.
      </p>
    </div>
  )
}

function FearGreedOverviewShot() {
  return (
    <HelpScreenshot
      src="./help-screenshots/macro-dashboard/fear-greed-overview.png"
      alt="Overview shows 24, Extreme Fear. The previous close was 24, compared with 33 a week ago, 35 a month ago and 43 a year ago."
      caption="December 11, 2026 example. The displayed score held at 24 since the previous close, but fell nine points over the week, moving from Fear to Extreme Fear."
    />
  )
}

export function FearGreedHelp() {
  const guide = React.useRef(null)
  React.useEffect(() => { guide.current?.scrollIntoView({ block: 'start' }) }, [])
  const heading = { color: 'var(--accent)', margin: '1.5rem 0 0.5rem' }
  const paragraph = { marginBottom: '0.85rem' }
  return (
    <div ref={guide} style={{ maxWidth: '88rem', scrollMarginTop: 'calc(var(--app-header-height, 0px) + 1rem)' }}>
      <h2>Fear &amp; Greed Index</h2>
      <p style={paragraph}>
        Open <strong>Analysis → Macro Regime Dashboard → Market internals → Fear &amp; Greed</strong>.
        The <a href="https://www.cnn.com/markets/fear-and-greed" target="_blank" rel="noreferrer">CNN Business index</a>{' '}
        combines seven measures of US market activity into a score from 0 to 100. Lower scores suggest investors
        are seeking safety. Higher scores suggest more willingness to take risks. The same score applies to every portfolio.
        It describes sentiment and cannot tell you when prices will turn.
      </p>

      <h3 style={heading}>Overview · How does today compare?</h3>
      <p style={paragraph}>
        On the <Link to="/macro-dashboard?tab=fear-greed">Overview</Link>, the needle marks the latest score.
        The highlighted band names the mood. From left to right the bands are <strong>Extreme Fear</strong>,{' '}
        <strong>Fear</strong>, <strong>Neutral</strong>, <strong>Greed</strong> and <strong>Extreme Greed</strong>.
        The four comparison numbers are earlier index levels. Subtract an earlier level from the current one to
        find the change in index points.
      </p>
      <FearGreedOverviewShot />

      <h3 style={heading}>Timeline · How long has sentiment been changing?</h3>
      <p style={paragraph}>
        Select <Link to="/macro-dashboard?tab=fear-greed&view=timeline">Timeline</Link> to follow the daily score
        over the past year. Read dates along the bottom and scores on the right. The lower shaded band marks extreme
        fear and the upper band marks extreme greed. Compare the latest dip with earlier ones to see how deep it
        was and how long it lasted.
      </p>
      <HelpScreenshot
        src="./help-screenshots/macro-dashboard/fear-greed-timeline.png"
        alt="One year of daily scores with a tooltip showing 40.14 on June 15, 2026. The latest reading is 24."
        caption="Hover over the blue line to see the date and score with decimals. The number at the top right stays on the latest reading, shown in whole points."
      />

      <h3 style={heading}>What is moving the index?</h3>
      <p style={paragraph}>
        Scroll down in either view. Each chart uses its own units and shows the latest values beside the colored dots.
        The badge gives CNN’s rating for that indicator alone. Ratings can disagree, which helps you see whether a
        change in sentiment is widespread or concentrated in one part of the market.
      </p>
      <HelpScreenshot
        src="./help-screenshots/macro-dashboard/fear-greed-indicators.png"
        alt="Market momentum is rated Extreme Fear, with the S&P 500 below its 125-day average. Stock price strength is rated Fear, with net highs at minus 7.14 percent."
        caption="In this example the S&P 500 (blue) is at 7,066.17, below its 125-day average of 7,560.12 (orange). The negative reading on the second chart means more stocks hit new lows than new highs."
      />
      <ol style={{ paddingLeft: '1.5rem', marginBottom: '1rem' }}>
        <li><strong>Market momentum.</strong> Compare the S&amp;P 500 with its 125-trading-day average. A move below the average signals weaker momentum.</li>
        <li><strong>Stock price strength.</strong> Compare new 52-week highs with lows on the New York Stock Exchange. A positive reading means highs outnumber lows.</li>
        <li><strong>Stock price breadth.</strong> The McClellan Volume Summation Index tracks volume in advancing and declining stocks. A falling line suggests sellers are gaining ground.</li>
        <li><strong>Put and call options.</strong> A rising five-day put/call ratio means more puts are trading relative to calls, often a sign of demand for downside protection.</li>
        <li><strong>Market volatility.</strong> Compare the VIX with its 50-day average. A spike above the average indicates traders expect unusually large swings in the S&amp;P 500.</li>
        <li><strong>Safe haven demand.</strong> This subtracts the 20-day return on Treasury bonds from the return on stocks. A negative gap means bonds did better.</li>
        <li><strong>Junk bond demand.</strong> A widening gap between high-yield and investment-grade bond yields means investors want more compensation for taking credit risk.</li>
      </ol>
      <p style={paragraph}>The last two charts use percentage points (pp). For example, if stocks gained 1% and bonds gained 3%, the safe haven chart would show −2 pp.</p>

      <h3 style={heading}>How fresh are the readings?</h3>
      <p>
        Check <strong>Updated</strong> for CNN’s publication time in US Eastern time. Individual indicators can update
        at different times. The app reuses a reading for ten minutes. <strong>Refresh</strong> asks CNN for a new
        reading immediately. If the request fails, a message flags the last available reading. Use <strong>Retry</strong>{' '}
        to try again.
      </p>
    </div>
  )
}

export function RiskConsensusHelp() {
  const h3 = { color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }
  const h4 = { color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }
  const ul = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }
  const p = { marginBottom: '0.75rem' }
  const th = { textAlign: 'left', padding: '4px 10px', borderBottom: '1px solid var(--border)' }
  const td = { padding: '4px 10px', borderBottom: '1px solid var(--border)', verticalAlign: 'top' }
  const shot = (file, alt, caption) => (
    <div style={{ marginTop: '0.5rem', marginBottom: '1.25rem' }}>
      <img src={`./help-screenshots/macro-dashboard/${file}`} alt={alt} style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      <p style={{ fontSize: '0.9rem', color: 'var(--text-dim-2)', marginTop: '0.5rem' }}>{caption}</p>
    </div>
  )
  return (
    <div>
      <h2>Risk Consensus</h2>
      <p style={{ marginBottom: '1rem' }}>
        Risk Consensus is a tab on the <strong>Macro Regime Dashboard</strong>. Open it with the <strong>Risk Consensus</strong> button
        at the top right of the Dashboard, or from Analysis → Macro Regime Dashboard → Risk Consensus.
        Six different ways of reading the market each cast a weekly vote - <strong>risk-on</strong>, <strong>neutral</strong> or{' '}
        <strong>risk-off</strong> - and the tab combines them into one consensus. It then shows what each reading is based on, what
        sits underneath them, three years of weekly history, and how well every rule would have worked in the past. It describes
        market conditions only; it is not a recommendation to buy, sell or change anything.
      </p>

      <h3 style={h3}>The consensus</h3>
      <p style={p}>
        Each vote counts as +1 (risk-on), 0 (neutral) or -1 (risk-off). The consensus is their average:
      </p>
      <ul style={ul}>
        <li><strong>Risk-On</strong> - average of +0.33 or higher (for example 4 on, 2 neutral).</li>
        <li><strong>Risk-Off</strong> - average of -0.33 or lower (for example 3 off, 3 neutral).</li>
        <li><strong>Neutral</strong> - anything in between, including a split such as 3 on and 3 off. &quot;Transitional / caution&quot; readings count as neutral.</li>
      </ul>
      <p style={p}>
        A reading with no data (for example the economic-data vote without a FRED key) does not vote, and the average is taken over
        the rest. The headline shows the result, how many readings agree, the score, the date it began, and whether it changed from
        last week.
      </p>

      <h3 style={h3}>The six votes</h3>
      <table style={{ width: '100%', borderCollapse: 'collapse', marginBottom: '0.75rem', fontSize: '0.9rem' }}>
        <thead><tr><th style={th}>Vote</th><th style={th}>What it reads</th><th style={th}>Rule</th></tr></thead>
        <tbody>
          <tr><td style={td}><strong>Scorecard</strong></td><td style={td}>16 indicators in five pillars - policy &amp; liquidity, credit &amp; stress, volatility, market structure, growth - each as a percentile of its last 15 years, sign-aligned so 100 = most risk-on</td><td style={td}>On at 60 or more, off at 40 or less</td></tr>
          <tr><td style={td}><strong>Hidden Markov model</strong></td><td style={td}>Weekly S&amp;P 500 return, 10-year yield change, gold return and S&amp;P realized volatility; finds Calm-Bull, Transitional and Crisis states (number of states chosen by BIC)</td><td style={td}>Calm-Bull = on, Transitional = neutral, Crisis = off; the tripwire makes an on vote neutral when the chance of being off calm is above 10% two weeks running</td></tr>
          <tr><td style={td}><strong>Jump model</strong></td><td style={td}>S&amp;P 500 return, volatility and downside-volatility features; splits history into Bull and Bear stretches with a penalty on every switch</td><td style={td}>Bear = off, Bull = on</td></tr>
          <tr><td style={td}><strong>Market quadrant rule</strong></td><td style={td}>The market-priced growth/inflation quadrant from the Regime Quadrants tab (SPY + XLI momentum vs TIP / IEF). Based on the ORCA rule (Vukovic), whose exact inputs are not public</td><td style={td}>Growth-up quadrants on, growth-down off, once held two weeks</td></tr>
          <tr><td style={td}><strong>Hedged HYG</strong></td><td style={td}>High-yield bonds with the interest-rate part hedged out (HYG minus 0.45 x IEF), so only credit risk is left</td><td style={td}>Off when its 13-week return is below -2% two weeks running; on otherwise</td></tr>
          <tr><td style={td}><strong>App regime</strong></td><td style={td}>The Regime Quadrants tab: its economic-data quadrant checked against its market-priced quadrant</td><td style={td}>Both growth-up = on, both growth-down = off, disagreement = neutral (the tab&apos;s &quot;Hold&quot;)</td></tr>
        </tbody>
      </table>
      <p style={p}>
        The market quadrant rule and the app regime both use the market-priced quadrant, so they are not fully independent. The
        Scorecard and App regime are the two votes this app adds to his four. The tab marks them <em>yours - not in his Blend</em> in the
        All models together table and <em>in your 6 only</em> on the weekly strip.
      </p>

      <h3 style={h3}>His 4-model Blend</h3>
      <p style={p}>
        Under the headline, the tab also shows a four-model Blend that uses only the HMM, the jump model, the market quadrant rule and
        Hedged HYG, combined in layers rather than averaged:
      </p>
      <ul style={ul}>
        <li><strong>Risk-off</strong> when Hedged HYG or the jump model says risk-off.</li>
        <li><strong>Caution (neutral)</strong> when the market quadrant rule says risk-off or the HMM is off calm.</li>
        <li><strong>Risk-on</strong> otherwise.</li>
      </ul>
      <p style={p}>
        It is there for comparison and does not change your consensus. The line under the headline shows its reading, which inputs
        are firing, and how often it has matched your consensus over the last three years.
      </p>
      {shot('risk-consensus-headline.png', 'Risk Consensus headline showing a Risk-off consensus with 3 of 6 agreeing, its score and start date, the vote count, the His 4-model Blend line with the inputs firing and how often it matched, the data dates and Refresh and refit button, and the Volatility, Participation and Fed net liquidity strip below',
        'The top of the tab: the consensus and how many readings agree, His 4-model Blend for comparison, and the strip of volatility, participation and liquidity.')}

      <h3 style={h3}>Reading the rest of the tab</h3>
      <h4 style={h4}>Strip across the top</h4>
      <ul style={ul}>
        <li><strong>Volatility</strong> - VIX and 3-month VIX.</li>
        <li><strong>Participation</strong> - share of today&apos;s S&amp;P 500 members above their 200-day average (the 11 sector ETFs stand in if the member list cannot be fetched), and whether equal-weight is gaining on the index.</li>
        <li><strong>Fed net liquidity</strong> - Fed assets minus the Treasury&apos;s account minus reverse repo, its 13-week change, and SOFR minus the interest on reserves rate.</li>
      </ul>
      <h4 style={h4}>All models together</h4>
      <p style={p}>One row per vote: what it uses, today&apos;s reading, since when it has voted that way, and the vote.</p>
      {shot('risk-consensus-all-models.png', 'All models together table with a row for Scorecard, Hidden Markov model, Jump model, Market quadrant rule, Hedged credit and App regime, giving each input, reading, start date and vote',
        'All models together: each vote, what it reads, today’s reading and since when it has voted that way.')}
      <h4 style={h4}>Scorecard, Hidden Markov model and Jump model cards</h4>
      <p style={p}>
        Each card has a <strong>Details</strong> link. The Scorecard details list every indicator with its latest value, date and
        15- and 25-year percentile. The HMM details show the state-count test (BIC, with fits refused when a state covers under 3% of
        weeks), each state&apos;s profile, the transition matrix, and real-time vs full-sample readings. The jump model details show how
        the switch penalty was chosen (the smallest penalty giving a median run of 26 weeks or more), each state&apos;s profile, a
        comparison with an HMM on the same features, and recent weeks.
      </p>
      {shot('risk-consensus-model-cards.png', 'Scorecard card with its 15- and 25-year scores and five pillar bars, Hidden Markov model card with its current state and the chance of each state, and Jump model card with its Bull or Bear call and switch statistics',
        'The Scorecard, Hidden Markov model and Jump model cards. Choose Details on any card for the full workings.')}
      <h4 style={h4}>Context - what&apos;s underneath the models</h4>
      <p style={p}>
        Stock participation, stocks vs credit (S&amp;P 500 change against the high-yield spread), the market-priced quadrant, Fed net
        liquidity and the VIX term structure, each with which way it leans, plus a valuation backdrop (US corporate equities against
        GDP). None of these vote.
      </p>
      {shot('risk-consensus-context.png', 'Context table listing stock participation, stocks vs credit, market-priced quadrant, Fed net liquidity and VIX term structure, each with a reading and which way it leans, and the valuation backdrop below',
        'Context: what sits underneath the models, with which way each leans. None of these vote.')}
      <h4 style={h4}>Last 3 years, week by week</h4>
      <p style={p}>
        <strong>The market chart</strong> at the top shows what the stock market did each week, drawn on exactly the same week columns as
        the votes below it, so you can look straight down from any week to see what every model said then.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Solid white line - S&amp;P 500</strong> (^GSPC) and <strong>dashed blue line - equal-weight S&amp;P 500</strong> (RSP, every
          member at the same weight, so it shows how the average stock did). Both are weekly closes shown as the % change since the first
          week on the strip, so they start together at 0% and compare how far each moved, not their prices.</li>
        <li><strong>Shaded bands - S&amp;P 500 sell-offs of 10% or more</strong>, from the peak to the lowest weekly close. The label at the
          top gives the depth (&quot;so far&quot; if the index has not yet recovered to its peak). These are the same sell-offs that
          Which rules have worked scores the models against.</li>
        <li><strong>Orange dashed line - &quot;down 10%&quot;</strong>: the first week the S&amp;P 500 closed 10% below its peak.
          <strong> Grey dotted line - &quot;low&quot;</strong>: the week of the lowest close. When both fall in the same week the tag says so. Both
          lines run down through every row of votes.</li>
        <li><strong>Reading it:</strong> a model that had turned red (risk-off) before the orange line got you out before the S&amp;P 500 was
          down 10%; one that turned green (risk-on) soon after the grey line got you back in near the low. Compare the two rows marked
          <em> hindsight</em> (Hidden Markov model, Jump model) with their real-time rows at the bottom before giving them credit.</li>
        <li><strong>Hover</strong> any week on the chart or the strip: the column is outlined top to bottom, and the line under the strip gives
          that week&apos;s date, both index levels and their change, whether it was inside a sell-off, and every model&apos;s vote.</li>
      </ul>
      <div style={{ marginBottom: '1rem' }}>
        <img src="./help-screenshots/macro-dashboard/risk-consensus-market-strip.png" alt="Risk Consensus weekly strip with the S&P 500 and equal-weight S&P 500 charted above the model votes, two shaded 10% sell-offs, and orange and grey lines running down through every row" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <p style={{ fontSize: '0.9rem', color: 'var(--text-dim-2)', marginTop: '0.5rem' }}>The market chart sits on the same week columns as the votes: look down from each shaded sell-off to see which models had already turned.</p>
      </div>
      <p style={p}>
        <strong>The vote rows:</strong> one coloured block per week: green risk-on, purple neutral, red risk-off, grey no reading.
        Point at any row&apos;s name (marked ⓘ) for a description of what it measures and how it is coloured. The rows come in three groups:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>His 4 models, then the 2 this app adds</strong> - Hidden Markov model and Jump model (both marked <em>hindsight</em>: shown
          with the whole history in view, as in the reference layout), Market quadrant rule (ORCA-based) and Hedged HYG credit are his 4.
          Scorecard and App regime are marked <em>in your 6 only</em>: this app adds them and they are not in his Blend.</li>
        <li><strong>Combined votes</strong> - <em>His Blend</em> combines his 4 models in layers: risk-off if Hedged HYG credit or the Jump
          model says risk-off, caution if the Market quadrant rule says risk-off or the Hidden Markov model has left its calm state, risk-on
          otherwise. <em>Your Consensus</em> averages all 6 models equally (+1 risk-on, 0 neutral, −1 risk-off): +0.33 or more is risk-on,
          −0.33 or less is risk-off. Both use the real-time Hidden Markov and Jump readings, not the hindsight rows.</li>
        <li><strong>Context, not votes, and the real-time readings the votes use</strong> - S&amp;P 500 stocks above their 200-day average
          (green 60%+, purple 40-60%, red under 40%), the weekly market quadrant, SPX dealer gamma (not collected - it needs options
          open-interest history), and the real-time Hidden Markov and Jump model readings. Hover a block for its week.</li>
      </ul>

      <h3 style={h3}>Which rules have worked</h3>
      <p style={p}>
        This section replays every rule - plus the Blend, your Consensus and the Regime Quadrants headline on its own - through history
        using only data known at the time, and scores it against what the S&amp;P 500 did next.
      </p>
      <ul style={ul}>
        <li><strong>No hindsight:</strong> the HMM and jump model are refit every quarter on the data up to that date; the Scorecard is read a week late because its FRED inputs publish after the week they cover; economic-data quadrants are used two months after the month they describe. The HMM&apos;s state count and the jump model&apos;s penalty are this week&apos;s choices, a small piece of hindsight.</li>
        <li><strong>Average return after each vote</strong> - the S&amp;P 500&apos;s average return over the next 13 weeks after risk-on, neutral and risk-off weeks.</li>
        <li><strong>On minus off</strong> - the gap between those, with a 90% range from resampling whole 13-week blocks of history. If the range includes zero, the gap could be luck.</li>
        <li><strong>Sell-offs of 10%+</strong> - for each fall of 10% or more: <em>Early</em> (risk-off before the index was down 10%), <em>Late</em> (risk-off only after), <em>Cautious</em> (neutral but never risk-off) or <em>Missed</em>, with the weeks of warning.</li>
        <li><strong>False alarms</strong> - risk-off stretches after which the S&amp;P 500 never fell 5% within 13 weeks.</li>
        <li><strong>Timing test</strong> - this week&apos;s vote sets next week&apos;s exposure: 100% S&amp;P 500 when on, 50% when neutral, 3-month T-bills when off, with no costs or taxes. Compared with buy-and-hold over the span every rule covers: growth, Sharpe ratio, worst drawdown, and the share of resamples in which the rule beat buy-and-hold.</li>
        <li><strong>Not clearly different / clearly behind</strong> - whether the best rule&apos;s Sharpe ratio beat this one in at least 95% of resamples.</li>
        <li><strong>Tuned on this data</strong> - the Hedged HYG -2% cut-off, the Scorecard 60/40 bands and the consensus ±0.33 bands were chosen while looking at this history, so their past results flatter them.</li>
        <li><strong>Live record</strong> - each completed week&apos;s votes are saved as the tab is used. Once a week is 4 weeks old it can be scored; this is the only record none of the rules were designed on.</li>
      </ul>
      <p style={p}>
        With only about a dozen sell-offs of 10% or more since 1990, differences between rules are hard to prove. The main thing the
        history shows is how much each rule cut drawdowns, not whether it raised returns.
      </p>
      {shot('risk-consensus-which-rules.png', 'Which rules have worked section: a table ranking every rule by its timing test with returns after each vote, sell-offs caught early or late, false alarms and switches; a growth-of-1 chart for every rule against buy-and-hold since 2007; and a table of each 10% sell-off showing whether each rule was early, late, cautious or missed',
        'Which rules have worked: the scoring table, growth of 1 for each rule against buy-and-hold, and how each rule did in every 10% sell-off.')}

      <h3 style={h3}>Data, speed and setup</h3>
      <ul style={ul}>
        <li><strong>Market data (Yahoo Finance):</strong> S&amp;P 500, 10-year yield, gold, copper, VIX and 3-month VIX, SPY, HYG, IEF, RSP, IWM, the sector ETFs, 3-month T-bill yield and today&apos;s S&amp;P 500 members (list from Wikipedia).</li>
        <li><strong>Economic data (FRED):</strong> real yield, curve, financial conditions, Fed balance sheet, corporate spreads, stress index, jobless claims, payrolls, high-yield spread, Treasury account, reverse repo, SOFR, IORB, and the equities-to-GDP series. Needs your FRED API key (Settings → FRED Economic Data); without it the FRED indicators, liquidity and the App regime vote are left out.</li>
        <li><strong>Speed:</strong> the models are fitted once per completed week (about 20 seconds the first time) and reused until the next week closes; the tab is cached for an hour. <strong>Refresh &amp; refit</strong> downloads everything again and refits. The accuracy section runs once a week (about 10 seconds).</li>
      </ul>
      <p style={{ marginBottom: '0.75rem', fontSize: '0.85rem', color: 'var(--text-dim)' }}>
        This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.
      </p>
    </div>
  )
}

export function MacroPulseHelp() {
  const h3 = { color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }
  const ul = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }
  return (
    <div>
      <h2>Macro Pulse</h2>
      <p style={{ marginBottom: '1rem' }}>
        Macro Pulse is a tab on the <strong>Macro Regime Dashboard</strong> (Analysis → Macro Regime Dashboard → Macro Pulse).
        It puts four views of the economy and markets on one page: the monthly growth/inflation regime, trend cards for stocks,
        gold and bitcoin, a weekly read of what markets are pricing, and the US Treasury yield curve. It is built only from public
        data - FRED (Federal Reserve Economic Data) and Yahoo Finance - and is refreshed at most once an hour. Everything on it is
        context: none of it votes in the Risk Consensus, and none of it is a recommendation to trade.
      </p>
      <HelpScreenshot
        src="./help-screenshots/macro-dashboard/macro-pulse.png"
        alt="Macro Pulse tab of the Macro Regime Dashboard with the growth and inflation regime, asset trend cards and the market-priced cross-check"
        caption="Public market and FRED data; nothing from your portfolio appears on this tab."
      />
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>FRED key:</strong> the regime panel, the jobless-claims and inflation inputs of the weekly cross-check, and the whole
        rates section need your FRED API key (Settings → FRED Economic Data). Without it the asset cards and the market-price
        inputs still work.
      </p>

      <h3 style={h3}>Growth / inflation regime (monthly)</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The 2×2 grid shows which quadrant the economic data is in this month, using the same FRED indicators as the Regime
        Quadrants tab, so the two tabs always agree. Both axes measure <em>direction</em>: is growth speeding up or slowing down,
        is inflation speeding up or slowing down.
      </p>
      <ul style={ul}>
        <li><strong>Goldilocks</strong> - growth accelerating, inflation decelerating.</li>
        <li><strong>Reflation</strong> - growth and inflation both accelerating.</li>
        <li><strong>Stagflation</strong> - growth decelerating, inflation accelerating.</li>
        <li><strong>Deflation</strong> - growth and inflation both decelerating.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the grid: how many growth and inflation indicators are accelerating, each axis&apos;s score, whether the quadrant
        changed from last month, and a strip of the last 24 months coloured by quadrant (hover a block for its month). The date
        in the corner is the month the latest inflation data covers - economic data arrives about a month late.
      </p>

      <h3 style={h3}>Asset trend cards</h3>
      <ul style={ul}>
        <li><strong>Bullish</strong> - price above its 50-day average, and the 50-day above the 200-day.</li>
        <li><strong>Bearish</strong> - price below its 50-day average, and the 50-day below the 200-day.</li>
        <li><strong>Neutral</strong> - the two disagree (for example a dip below the 50-day inside a longer uptrend).</li>
        <li><strong>1 mo / 3 mo</strong> - price change over one and three calendar months.</li>
        <li><strong>Volatility (21-day)</strong> - annualized swing of daily prices over the last 21 trading days, and where that sits among the last year&apos;s readings (97th percentile = more volatile than 97% of the past year).</li>
      </ul>

      <h3 style={h3}>Market-priced cross-check (weekly)</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Economic data is monthly and late. Markets reprice growth and inflation every day, so this section asks the same two
        questions of market prices each week. Each input&apos;s change over the last 13 weeks is compared with its own last 10
        years and expressed in standard deviations (σ): +1σ means a rise about one typical 13-week move larger than usual.
        Each axis averages its three inputs.
      </p>
      <ul style={ul}>
        <li><strong>Growth:</strong> initial jobless claims (4-week average, inverted - falling claims count as stronger growth), copper vs gold, consumer discretionary vs staples stocks (XLY / XLP).</li>
        <li><strong>Inflation:</strong> 10-year breakeven inflation, 5-year/5-year forward inflation expectations, and broad commodities (DBC).</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        The small map plots the last 26 weeks (newest dot in blue). The text says which quadrant markets are pricing, how many
        weeks it has held, whether it agrees with the monthly regime, and warns when an axis is near zero - then the quadrant
        call on that axis could flip on a small move. Markets often move before the monthly data confirms them, and sometimes
        reverse if it doesn&apos;t. Breakevens and DBC are oil-heavy, and breakevens drop in a liquidity scramble, so check the
        inputs, not just the dot.
      </p>

      <h3 style={h3}>Rates and the yield curve</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The one-line summary at the top combines the 2s10s slope, the type of curve move over 13 weeks, the 10-year real yield
        and Treasury volatility. The tables give each Treasury yield now, its change over 1 and 13 weeks in basis points
        (100 bp = 1 percentage point) and its percentile of the last 10 years; the two curve slopes with their state and
        percentile since 2006; and three readings under the surface. The same explanation of the charts is in the tab itself
        under <strong>What these curves mean, and why an inverted curve matters</strong>.
      </p>
      <YieldCurveExplainer />

      <h3 style={h3}>Recession signals - the long view</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the rates section, three cards show the 10-yr minus 3-month and 10-yr minus 2-yr yield curves and copper ÷ gold over
        their full histories, each with its 10, 20 and 50-year averages, a state badge, a one-line <strong>Now</strong> reading and a
        <strong> How to read it</strong> line. The same explanation is in the tab under <strong>What these charts mean</strong>.
      </p>
      <RecessionSignalsExplainer />

      <h3 style={h3}>Credit &amp; financial stress</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The last section charts the high-yield bond spread and the St. Louis and Chicago Fed financial-stress indexes in the same
        card style. The same explanation is in the tab under <strong>What these charts mean, and why credit matters when stocks fall</strong>.
      </p>
      <CreditStressExplainer />

      <h3 style={h3}>Data and timing</h3>
      <ul style={ul}>
        <li><strong>FRED:</strong> DGS3MO, DGS2, DGS5, DGS10, DGS30 (Treasury yields), DFII10 (10-year TIPS real yield), THREEFYTP10 (Kim-Wright 10-year term premium), T10YIE (10-year breakeven), T5YIFR (5y5y forward inflation), ICSA (initial jobless claims). Treasury yields are published one business day late.</li>
        <li><strong>Yahoo Finance:</strong> SPY, GLD, BTC-USD, copper and gold futures (HG=F, GC=F), XLY, XLP, DBC and the MOVE index.</li>
        <li><strong>Curve slopes</strong> are the 10-year yield minus the 2-year or 3-month yield on the same day, so they always match the yields table.</li>
        <li>The tab is cached for an hour; <strong>Refresh</strong> fetches everything again.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem', fontSize: '0.85rem', color: 'var(--text-dim)' }}>
        This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.
      </p>
    </div>
  )
}

export function TrendOverlayHelp() {
  const h3 = { color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }
  const h4 = { color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.5rem' }
  const ul = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }
  const p = { marginBottom: '0.75rem' }
  const th = { textAlign: 'left', padding: '4px 10px', borderBottom: '1px solid var(--border)' }
  const td = { padding: '4px 10px', borderBottom: '1px solid var(--border)', verticalAlign: 'top' }
  const L = { color: 'var(--pos-2, #81c784)' }
  const S = { color: 'var(--neg-2, #ef9a9a)' }
  const N = { color: 'var(--text-dim-2)' }
  const dir = v => <span style={v === 'Long' ? L : v === 'Short' ? S : N}>{v}</span>
  const shot = (file, alt, caption) => (
    <HelpScreenshot src={`./help-screenshots/trend-overlay/${file}`} alt={alt} caption={caption} />
  )
  // Mirrors BUCKETS in backend/trend_overlay.py.
  const buckets = [
    ['Broad equity (SPY, VT, Momentum, Quality)', 'Long', 'Long', 'Short', 'Short', true],
    ['Growth equity (QQQ, XLK, XLC, Growth)', 'Long', 'Long', 'Short', 'Short', true],
    ['Cyclical equity (small caps, financials, industrials, ex-US, EM)', 'Long', 'Long', 'Short', 'Short', true],
    ['Commodity equity (energy, materials, Brazil, Canada)', 'No view', 'Long', 'Long', 'Short', true],
    ['Defensive equity (staples, health care, utilities, low volatility, dividends)', 'No view', 'No view', 'Long', 'Long', true],
    ['Rate-sensitive equity (real estate)', 'Long', 'No view', 'Short', 'No view', true],
    ['Treasurys (7-10yr, 20+yr)', 'Long', 'Short', 'Short', 'Long', false],
    ['Short Treasurys (1-3yr)', 'No view', 'No view', 'No view', 'Long', false],
    ['Inflation-linked (TIPS)', 'No view', 'Long', 'Long', 'No view', false],
    ['Investment-grade credit', 'Long', 'No view', 'Short', 'No view', false],
    ['Spread credit (high yield, loans, EM bonds)', 'Long', 'Long', 'Short', 'Short', false],
    ['Commodities (broad, oil, metals, agriculture)', 'Short', 'Long', 'Long', 'Short', false],
    ['Gold', 'No view', 'Long', 'Long', 'Long', false],
    ['Silver', 'No view', 'Long', 'Long', 'Short', false],
    ['US dollar', 'Short', 'Short', 'Long', 'Long', false],
    ['Pro-cyclical currencies (euro, Australian dollar)', 'Long', 'Long', 'Short', 'Short', false],
    ['Safe-haven currency (yen)', 'Short', 'Short', 'No view', 'Long', false],
    ['Crypto (bitcoin, ether)', 'Long', 'Long', 'Short', 'Short', true],
  ]
  return (
    <div>
      <h2>Trend Overlay</h2>
      <p style={p}>
        Trend Overlay is a tab on the <strong>Macro Regime Dashboard</strong> (Analysis → Macro Regime Dashboard → Trend Overlay).
        For about 50 ETFs covering US sectors, equity factors, countries, bonds, commodities, currencies and crypto, it combines two
        readings into one position guide:
      </p>
      <ul style={ul}>
        <li><strong>The market regime</strong>: which growth/inflation quadrant markets themselves are confirming right now.</li>
        <li><strong>Each ETF&apos;s own trend</strong>: whether its price is trending up, down or neither, after allowing for how volatile it is.</li>
      </ul>
      <p style={p}>
        When the two agree, the guide shows a full position; when the trend is undecided, a half position; when they disagree,
        none. The lower half of the tab then tests how well this, and the dashboard&apos;s other regime methods, would have worked
        over the last 20 years. Everything is built from Yahoo Finance daily closing prices and is rebuilt at most once an hour
        (<strong>Refresh</strong> forces a new download). It describes conditions and history only. It is not advice to buy, sell
        or short anything.
      </p>
      <p style={p}>
        Both panels of in-page help on the tab (<em>How to read this tab</em> and <em>What these methods are</em>) start closed.
        Click them to open a short version of this page.
      </p>
      {shot('tab-guide.png', 'The How to read this tab panel, opened',
        'How to read this tab, opened: what each panel and column means, how positions are set, and the full bucket map.')}
      {shot('overview.png', 'Trend Overlay tab: market regime, regime indicators and recent position changes',
        'The top of the tab: the regime markets are confirming, the 11 indicators behind it, and the positions that changed in the last 10 sessions.')}

      <h3 style={h3}>The market regime</h3>
      <p style={p}>
        The regime is one of four quadrants. Both axes measure <em>direction</em>, not level: is growth speeding up or slowing
        down, and is inflation speeding up or slowing down?
      </p>
      <ul style={ul}>
        <li><strong>Goldilocks</strong>: growth accelerating, inflation decelerating.</li>
        <li><strong>Reflation</strong>: growth and inflation both accelerating.</li>
        <li><strong>Stagflation</strong>: growth decelerating, inflation accelerating.</li>
        <li><strong>Deflation</strong>: growth and inflation both decelerating.</li>
      </ul>
      <p style={p}>
        Rather than wait for economic reports, the tab reads the regime from prices that react to growth and inflation within
        days. Eleven indicators each get a trend state (the same trend score used for the ETFs, explained below):
      </p>
      <table style={{ borderCollapse: 'collapse', marginBottom: '1rem', fontSize: '0.9rem' }}>
        <thead><tr><th style={th}>Axis</th><th style={th}>Indicator</th><th style={th}>Why it tracks the axis</th></tr></thead>
        <tbody>
          <tr><td style={td} rowSpan={6}>Growth</td><td style={td}>S&amp;P 500 (SPY)</td><td style={td}>Stocks rise when earnings are expected to grow.</td></tr>
          <tr><td style={td}>Discretionary vs. Staples (XLY / XLP)</td><td style={td}>Spending on wants outpaces needs when the economy is strong.</td></tr>
          <tr><td style={td}>Industrials vs. Utilities (XLI / XLU)</td><td style={td}>Cyclical businesses beat steady ones in an expansion.</td></tr>
          <tr><td style={td}>Copper vs. Gold</td><td style={td}>Copper is an industrial metal; gold is a haven.</td></tr>
          <tr><td style={td}>High Yield vs. Treasurys (HYG / IEF)</td><td style={td}>Riskier borrowers do better when growth is improving.</td></tr>
          <tr><td style={td}>Small vs. Large Caps (IWM / SPY)</td><td style={td}>Smaller companies are more sensitive to the economy.</td></tr>
          <tr><td style={td} rowSpan={5}>Inflation</td><td style={td}>TIPS vs. Treasurys (TIP / IEF)</td><td style={td}>Rises when markets expect more inflation.</td></tr>
          <tr><td style={td}>Commodities (DBC)</td><td style={td}>Raw-material prices feed straight into inflation.</td></tr>
          <tr><td style={td}>Energy vs. S&amp;P 500 (XLE / SPY)</td><td style={td}>Energy leads when oil and gas prices climb.</td></tr>
          <tr><td style={td}>Treasury yields (IEF, inverted)</td><td style={td}>Falling bond prices mean rising yields, which tend to come with inflation.</td></tr>
          <tr><td style={td}>Copper</td><td style={td}>A widely used input whose price moves with demand and inflation.</td></tr>
        </tbody>
      </table>
      <ul style={ul}>
        <li><strong>Growth vote / Inflation vote</strong>: each indicator votes +1 (rising), 0 (neutral) or −1 (falling) and the votes are
          averaged, so the vote runs from −1 to +1. An axis is rising when the vote is above zero.</li>
        <li><strong>The % in each quadrant box</strong> is the share of the 11 indicators whose trend agrees with that quadrant. The highlighted
          box is the confirmed regime.</li>
        <li><strong>Confirmation</strong>: a new quadrant has to lead for 5 sessions in a row before it takes over, which filters out
          one-week wobbles. While a new quadrant is waiting, a <em>Pending</em> line shows how many of the 5 sessions it has.</li>
        <li><strong>The colored strip</strong> shows the regime at each week&apos;s close for the last two years. Hover a block for its date.</li>
        <li>The regime is also logged each trading day in the dashboard&apos;s verdict strip at the top of the page, under <em>Trend Overlay</em>,
          so you can see how long it has held and when it last changed.</li>
      </ul>

      <h3 style={h3}>The trend score</h3>
      <p style={p}>
        Each ETF (and each regime indicator) gets one number that says how strongly it is trending. The tab takes the price change over
        the last 1, 3 and 6 months and divides each by the move the fund&apos;s own recent volatility would make normal over that span.
        The three results are averaged. A score of +1 means the fund has risen about one &quot;normal move&quot; more than chance would
        explain. Dividing by volatility lets a calm bond fund and a wild crypto fund be judged on the same scale.
      </p>
      <ul style={ul}>
        <li><span style={L}>Bullish</span>: score +0.5 or higher.</li>
        <li><span style={S}>Bearish</span>: score −0.5 or lower.</li>
        <li><span style={N}>Neutral</span>: in between. A bullish or bearish trend only returns to neutral once the score crosses back through
          ±0.25, so a score sitting right on the line does not flip the trend every day.</li>
      </ul>

      <h3 style={h3}>The position tables</h3>
      {shot('position-tables.png', 'Trend Overlay position tables for the five ETF groups',
        'Five groups of ETFs. The badge on the right is the position; the date beside it is when that position started.')}
      <table style={{ borderCollapse: 'collapse', marginBottom: '1rem', fontSize: '0.9rem' }}>
        <thead><tr><th style={th}>Column</th><th style={th}>What it shows</th></tr></thead>
        <tbody>
          <tr><td style={td}>ETF</td><td style={td}>Ticker and fund name. Click the ticker for a price chart; hover the row for the full name and its bucket.</td></tr>
          <tr><td style={td}>3 mo</td><td style={td}>Price change over the last three months.</td></tr>
          <tr><td style={td}>Trend</td><td style={td}>The trend score, colored green (bullish), grey (neutral) or red (bearish).</td></tr>
          <tr><td style={td}>RSI</td><td style={td}>14-day Relative Strength Index. 70 or more (red) is stretched up, 30 or less (green) stretched down. Context only: it does not change the position.</td></tr>
          <tr><td style={td}>Regime</td><td style={td}>The direction this kind of asset is expected to trade in the current regime: Long, Short or No view.</td></tr>
          <tr><td style={td}>Position</td><td style={td}>Long · Max, Long · Half, No position, Short · Half or Short · Max.</td></tr>
          <tr><td style={td}>Since</td><td style={td}>The date (YY-MM-DD) the position last changed.</td></tr>
        </tbody>
      </table>

      <h4 style={h4}>How the position is set</h4>
      <table style={{ borderCollapse: 'collapse', marginBottom: '1rem', fontSize: '0.9rem' }}>
        <thead><tr><th style={th}>Trend</th><th style={th}>Regime says Long</th><th style={th}>Regime says Short</th><th style={th}>Regime has no view</th></tr></thead>
        <tbody>
          <tr><td style={td}>Bullish</td><td style={td}>Long · Max</td><td style={td}>No position</td><td style={td}>No position</td></tr>
          <tr><td style={td}>Neutral</td><td style={td}>Long · Half</td><td style={td}>Short · Half (No position for equities and crypto)</td><td style={td}>No position</td></tr>
          <tr><td style={td}>Bearish</td><td style={td}>No position</td><td style={td}>Short · Max</td><td style={td}>No position</td></tr>
        </tbody>
      </table>
      <p style={p}>
        &quot;Max&quot; means whatever a full position is in your own portfolio, and &quot;half&quot; is half of that. The tab never says how
        much of your portfolio that should be. Most people will only ever use the long side.
      </p>

      <h4 style={h4}>Which direction each kind of asset is expected to go</h4>
      <p style={p}>
        Every ETF belongs to a bucket, and each bucket has an expected direction in each regime. This map follows the usual
        growth/inflation playbook. It is a starting assumption, not a proven rule: the accuracy section is there to check it.
        The same table is inside <em>How to read this tab</em> on the page.
      </p>
      <table style={{ borderCollapse: 'collapse', marginBottom: '1rem', fontSize: '0.85rem' }}>
        <thead><tr><th style={th}>Bucket</th><th style={th}>Goldilocks</th><th style={th}>Reflation</th><th style={th}>Stagflation</th><th style={th}>Deflation</th></tr></thead>
        <tbody>
          {buckets.map(([name, g, r, s3, d, eq]) => (
            <tr key={name}>
              <td style={td}>{name}{eq && <span style={N}> · no half shorts</span>}</td>
              <td style={td}>{dir(g)}</td><td style={td}>{dir(r)}</td><td style={td}>{dir(s3)}</td><td style={td}>{dir(d)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h4 style={h4}>Position changes</h4>
      <p style={p}>
        The panel at the top right lists every position that changed in the last 10 sessions: date, ticker, the old position and the
        new one. A regime change usually moves many rows at once; a single row changing means that ETF&apos;s own trend crossed a line.
      </p>

      <h3 style={h3}>Accuracy over time</h3>
      <p style={p}>
        The lower half of the tab answers two questions with 20 years of history: which way of reading the regime has been most
        accurate, and whether combining the regime with each ETF&apos;s trend actually helps. Two switches at the top change the
        <strong> regime horizon</strong> (1, 4 or 13 weeks) and whether positions are <strong>Long only</strong> or <strong>Long / short</strong>.
      </p>

      <h4 style={h4}>The three regime methods</h4>
      <p style={p}>
        The dashboard has three separate ways of naming the growth/inflation quadrant. They look at different evidence at different
        speeds, so they often disagree:
      </p>
      <table style={{ borderCollapse: 'collapse', marginBottom: '1rem', fontSize: '0.88rem' }}>
        <thead>
          <tr><th style={th}></th><th style={th}>Trend Overlay regime</th><th style={th}>Market Price Map</th><th style={th}>Economic Data Map</th></tr>
        </thead>
        <tbody>
          <tr><td style={td}><strong>Where</strong></td><td style={td}>This tab</td><td style={td}>Regime Quadrants tab</td><td style={td}>Regime Quadrants tab</td></tr>
          <tr><td style={td}><strong>Evidence</strong></td><td style={td}>11 market indicators (stocks, credit, copper, gold, commodities, TIPS, yields)</td>
            <td style={td}>Two market gauges: growth = average 13-week change of SPY and XLI; inflation = 13-week change of TIP / IEF</td>
            <td style={td}>Government data from FRED: industrial production, housing starts, payrolls, jobless claims and unemployment for growth; CPI and core CPI for inflation</td></tr>
          <tr><td style={td}><strong>Updated</strong></td><td style={td}>Daily</td><td style={td}>Weekly</td><td style={td}>Monthly</td></tr>
          <tr><td style={td}><strong>Filter</strong></td><td style={td}>New quadrant must hold 5 sessions</td><td style={td}>None, so it switches most often</td>
            <td style={td}>Each month is used only from the end of the next month, when its data would actually have been published</td></tr>
          <tr><td style={td}><strong>Strength</strong></td><td style={td}>Fast, and many independent gauges have to agree</td><td style={td}>Simple and quick</td><td style={td}>Measures the real economy, not expectations</td></tr>
          <tr><td style={td}><strong>Weakness</strong></td><td style={td}>Markets can price a turn that never comes</td><td style={td}>Two inputs; whipsaws in choppy markets</td><td style={td}>Late: reports describe the past</td></tr>
          <tr><td style={td}><strong>Needs</strong></td><td style={td}>Nothing</td><td style={td}>Nothing</td><td style={td}>A FRED API key (Settings → FRED Economic Data)</td></tr>
        </tbody>
      </table>
      {shot('methods-guide.png', 'The in-page guide that explains the three regime methods',
        'The in-page guide above the scores, opened. Click "What these methods are, and how they are scored" on the tab to see it.')}

      <h4 style={h4}>How the regime calls are scored</h4>
      <p style={p}>
        Each quadrant has one favored asset: <strong>QQQ</strong> in Goldilocks, <strong>DBC</strong> (commodities) in Reflation,
        <strong> GLD</strong> (gold) in Stagflation and <strong>TLT</strong> (long Treasurys) in Deflation. Every week, each method names a
        quadrant, and the week counts as a <strong>hit</strong> when that quadrant&apos;s favored asset beats the other three over the chosen
        horizon. All methods are scored on exactly the same weeks.
      </p>
      <ul style={ul}>
        <li><strong>Hit rate vs. chance</strong>: picking one of four at random is right 25% of the time, so the edge is the hit rate minus 25 points.</li>
        <li><strong>z</strong>: how far above chance the hit rate is, allowing for overlapping 4- and 13-week windows. Below 2, the edge could easily be luck.</li>
        <li><strong>Regime changes / yr</strong>: how often the method switched quadrant. Fewer switches means fewer trades.</li>
        <li><strong>Years best</strong>: in how many calendar years this method had the highest hit rate.</li>
        <li><strong>Favored-asset CAGR / Max DD</strong>: the yearly return and worst fall from holding the method&apos;s favored asset each week.</li>
        <li><strong>Baseline</strong>: how often simply always picking the most frequent winner would have been right. If a method cannot beat it,
          its regime calls are not adding much on their own.</li>
        <li><strong>Hit rate over time</strong>: each method&apos;s trailing 52-week hit rate against the 25% chance line, to show whether an edge
          is steady or came from a few periods.</li>
        <li><strong>Hit rate by year</strong>: the best method each year is in bold; green years beat chance.</li>
      </ul>
      {shot('regime-accuracy.png', 'Section 1 of the accuracy statistics: which regime call is most accurate',
        'Section 1 compares the three regime methods on the same weeks. The sentence at the top summarizes the result.')}

      <h4 style={h4}>Does combining regime and trend help?</h4>
      <p style={p}>
        Section 2 holds every ETF in the tables at equal weight and sizes each one by four rules: the full overlay (regime + trend),
        trend only, regime only, and plain buy and hold. A position set at one day&apos;s close earns the next day&apos;s return, so no rule
        uses information it would not have had. Money not invested earns nothing in this test, which slightly understates the rules
        that sit out more often.
      </p>
      <ul style={ul}>
        <li><strong>CAGR, Volatility, Sharpe, Max DD, Calmar</strong>: yearly return, how much it swings, return per unit of swing, worst fall
          from a peak, and return per unit of worst fall.</li>
        <li><strong>Direction right</strong>: the share of positions whose direction matched the next month&apos;s move.</li>
        <li><strong>Avg invested</strong> and <strong>Changes / ETF / yr</strong>: how much of the money is working on average, and how often each
          ETF&apos;s position changes.</li>
        <li><strong>What each position went on to do</strong>: the average next-month return after each kind of position. If the positions
          carried information, returns would fall steadily from Long · Max down to Short · Max, and shorts would average below zero.</li>
      </ul>
      {shot('position-accuracy.png', 'Section 2 of the accuracy statistics: overlay vs. trend only, regime only and buy and hold',
        'Section 2: the same ETFs under four rules. Long only is selected here.')}

      <h4 style={h4}>One ETF at a time</h4>
      <p style={p}>
        Section 3 runs the same four rules on a single ETF chosen from the list, with its own growth chart and how much of the time
        each rule was long or short.
      </p>
      {shot('single-etf.png', 'Section 3: the four rules applied to one ETF',
        'Section 3: pick any ETF from the tables to see the four rules on that fund alone.')}

      <h3 style={h3}>How it fits with the other tabs</h3>
      <ul style={ul}>
        <li><strong>Regime Quadrants</strong> provides the other two regime methods (the Market Price Map and the Economic Data Map) and a forecast of
          the next quadrant.</li>
        <li><strong>Macro Pulse</strong> shows the monthly economic regime with a weekly market cross-check, and the yield curve.</li>
        <li>Disagreement between tabs is normal: a market-based reading can turn weeks or months before the economic data does, and sometimes
          turns back without the data ever following.</li>
      </ul>

      <h3 style={h3}>Limits to keep in mind</h3>
      <ul style={ul}>
        <li>The bucket map and the thresholds were chosen from the usual playbook, with hindsight of how markets have tended to behave.
          A rule that looked good in the past can stop working.</li>
        <li>Backtests ignore trading costs, taxes, bid/ask spreads and the cost of borrowing shares to short.</li>
        <li>Short positions in the tables are shown for completeness. Shorting can lose more than the amount invested.</li>
        <li>Prices come from Yahoo Finance; a missing or late price can delay a change by a day.</li>
      </ul>
    </div>
  )
}
