import { Link } from 'react-router-dom'
import { HelpScreenshot } from './shared'

export function ImportHelp() {
  return (
    <div>
      <h2>Import</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Import page opens on the <strong>Broker Import</strong> tab. The tabs, left to right, are
        <strong> Broker Import</strong>, <strong>Generic Positions</strong>, <strong>Generic Transactions</strong>,
        <strong> Positions + Transactions</strong>, and <strong>Snowball</strong>.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        On Broker Import, pick a broker and follow the checklist: <strong>Positions</strong> first, then
        <strong> Transactions</strong>. The final <strong>Refresh</strong> step is optional but recommended when
        you want the latest market prices and forward-looking dividend fields. Positions set current shares and cost basis.
        Transactions add dividends, DRIP, and lots after that snapshot exists. If this portfolio has no
        positions yet, a transaction import is blocked until you confirm that the file is complete history —
        a partial history file will otherwise rebuild share counts from those rows alone.
        <strong>Generic Positions</strong> and <strong>Generic Transactions</strong> are for spreadsheet uploads
        that are not a broker export. <strong>Positions + Transactions</strong> takes one workbook holding both —
        the <code>portfolio_with_transactions_*.xlsx</code> file the Export page produces — and restores holdings
        first, then transaction history. Its scope buttons (<strong>Both</strong>, <strong>Positions only</strong>,
        <strong> Transactions only</strong>) let you run the two halves as separate steps from the same file, which
        is the way to move a portfolio onto another computer. The <strong>Snowball</strong> tab is only for
        migrating an old Snowball export — skip it if you import from Schwab or another broker.
        Position imports support merge mode — if the portfolio already has data, existing tickers are updated and new tickers are added,
        while app-only fields (like DRIP toggles or pay dates you edited manually) are preserved unless the spreadsheet provides them.
      </p>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
        <strong>Brokerage templates:</strong> Broker Import and Generic Positions include downloadable brokerage-position templates.
        Use the matching template if you want to paste or export positions from a broker first, then import them into the app.
        The app currently provides templates for <strong>E*TRADE</strong>, <strong>Charles Schwab</strong>, <strong>Fidelity</strong>, <strong>Robinhood</strong>, <strong>Interactive Brokers</strong>, <strong>RBC Direct Investing</strong>, and <strong>Wells Fargo</strong>, plus generic holdings and generic transaction templates and a Snowball holdings migration template.
      </div>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
        <strong>App export import:</strong> Broker Import also includes
        <strong> Portfolio Export (Holdings + Transactions)</strong> under App export. Use it to round-trip a workbook exported from the app's Export page;
        the preview shows both the holdings sheets and the Transactions sheet before import.
      </div>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
        <strong>Refresh coordination:</strong> If a market-data refresh is already running from the Dashboard or Holdings page,
        Import waits for it to finish before enabling position or transaction imports. This prevents a refresh and an import
        from writing overlapping price, dividend, DRIP, or NAV data at the same time. Successful imports also clear cached
        Dashboard data so the next Dashboard load reflects the newly imported holdings and payments.
      </div>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
        <strong>Remembering your format:</strong> Broker Import opens on the broker tagged on the selected portfolio,
        or on the last format you pinned with <strong>Set as default</strong>. Preview stays disabled until a format
        is chosen. <strong>Generic Transactions</strong> and <strong>Positions + Transactions</strong> have their own
        tabs and cannot be pinned as the brokerage default.
        The saved default lives in this browser's local storage, not the database, so it does not follow you to another
        device or installation.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Brokerage Position Templates</h3>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/import/brokerage-import-tab-overview.jpg" alt="Broker Import tab first, with Positions, Transactions, and Refresh steps, broker buttons, and Schwab This account versus All Accounts" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>E*TRADE template</strong> — use this when you want a worksheet laid out for E*TRADE position data before importing. E*TRADE&apos;s own download has no security names, so the template adds a <strong>Description</strong> column; what you type there becomes the holding&apos;s description.</li>
        <li><strong>Charles Schwab (Positions) template</strong> — use this when preparing Schwab position exports or copy/paste data for import.</li>
        <li><strong>Fidelity (Positions) template</strong> — use this when preparing a Fidelity positions workbook with the exact columns the importer reads.</li>
        <li><strong>Fidelity 401(k) History template</strong> — a NetBenefits workplace-plan history CSV (Date, Investment, Transaction Type, Shares/Unit, Amount). Import it as Fidelity (Transactions); the preview asks for each fund&apos;s ticker.</li>
        <li><strong>Robinhood Holdings reference</strong> — a CSV showing the fields read from the Robinhood Holdings PDF. The actual import still expects the PDF export.</li>
        <li><strong>Robinhood Transactions template</strong> — a CSV with the exact activity columns this importer reads for buys, sells, dividends, capital gains, and ACAT share transfers.</li>
        <li><strong>Interactive Brokers (Positions) template</strong> — a sectioned Activity Statement CSV with Open Positions, cash, and instrument names in the layout IBKR actually exports.</li>
        <li><strong>Interactive Brokers (Transactions) template</strong> — a Transaction History CSV with Date, Transaction Type, Symbol, Quantity, Price, Gross Amount, and Commission.</li>
        <li><strong>RBC Direct Investing (Holdings) template</strong> — a Holdings export CSV in CAD: the balances, with the combined CAD and USD totals the import converts at, and one row per holding.</li>
        <li><strong>RBC Direct Investing (Activity) template</strong> — an Account Activity CSV with buys, sells, dividends and their reinvestments, withholding tax, and contributions.</li>
        <li><strong>Wells Fargo (Positions) template</strong> — a CSV laid out like the Portfolio Positions export: the account ending, cash and the bank deposit sweep, then one table per asset class with its own header and Total row.</li>
        <li><strong>Wells Fargo (Activity) template</strong> — a CSV laid out like the Account Activity export, with buys, sells, a dividend and its reinvestment, sweep interest, and an ACH deposit.</li>
        <li><strong>Snowball Holdings template</strong> — on the Snowball tab, for a migration-style holdings snapshot when moving from Snowball into the app.</li>
        <li><strong>Generic template</strong> — use this when your source does not match a brokerage template and you want the broadest flexible import format.</li>
        <li><strong>Generic Transactions template</strong> — use this broker-neutral Excel template (a CSV version is also offered) for one-row-per-event BUY, SELL, DIVIDEND, and DRIP history, plus the DEPOSIT, WITHDRAWAL, and share TRANSFER rows the Dashboard&apos;s Account Alpha needs.</li>
      </ul>

      <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', marginBottom: '1.5rem', marginTop: '0.5rem' }}>
        <div style={{ flex: '1 1 30%', minWidth: '200px' }}>
          <img src="./help-screenshots/import/schwab-positions-import.jpg" alt="Charles Schwab Positions import" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        </div>
        <div style={{ flex: '1 1 30%', minWidth: '200px' }}>
          <img src="./help-screenshots/import/etrade-positions-import.jpg" alt="E*TRADE Positions import" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        </div>
        <div style={{ flex: '1 1 30%', minWidth: '200px' }}>
          <img src="./help-screenshots/import/fidelity-positions-import.jpg" alt="Fidelity Positions import" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        </div>
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>What Broker Position Imports Populate</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Included:</strong> ticker, shares, cost basis / price paid, current price, current value, gain/loss, and dividend yield when the broker file provides it.</li>
        <li><strong>Schwab and Fidelity also include:</strong> description from the broker positions export.</li>
        <li><strong>Fidelity may also include:</strong> ex-dividend date, pay date, dividend-per-share, and estimated annual income when those columns are present in the workbook.</li>
        <li><strong>Fidelity (Positions) files:</strong> either the Fidelity website&apos;s Positions download or a Fidelity Trader+ positions export, saved as CSV, XLSX, or Excel 97-2003 XLS. A Trader+ export lists no cash, so importing one leaves the portfolio&apos;s cash balance as it was.</li>
        <li><strong>After import:</strong> the app recalculates derived income fields from the imported holdings data.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>What Position Imports Do Not Fully Populate</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>transaction history and tax lots</li>
        <li>dividend payment history</li>
        <li>DRIP history</li>
        <li>broker-supplied ex-dividend and pay-date history</li>
        <li>all custom categories, notes, and app-only fields</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Charles Schwab (All Accounts Positions)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>In Schwab, go to <strong>Accounts &gt; Positions</strong>, switch the account selector to <strong>All Accounts</strong>, then export to CSV or Excel.</li>
        <li>On Broker Import, choose <strong>Charles Schwab</strong>, stay on the <strong>Positions</strong> step, and click <strong>All Accounts</strong>. Dropping a file whose name contains <em>All-Accounts</em> selects this automatically unless you already chose <strong>This account</strong>. Schwab may use the All-Accounts filename even when the export contains only one account. Transactions still import one account at a time.</li>
        <li>The import lists every portfolio whose Broker Source is <strong>Charles Schwab</strong> (set on the Manage Portfolios page). Check the accounts you want this file to update. Unchecked portfolios are left alone. Use <strong>Select all</strong> or <strong>Select none</strong> to change the whole list at once.</li>
        <li>Preview splits the file into one block per Schwab account and matches each selected portfolio by name or masked account number. You can re-point a selected portfolio to a different account in the file before importing.</li>
        <li>Accounts in the file that are not mapped to a selected portfolio appear under <strong>Other accounts in this file</strong>. Skip them, point them at a portfolio, or create a new portfolio for them.</li>
        <li>Confirmed routing is remembered, so the next All-Accounts export maps itself. Option positions are shown for reconciliation but are not imported as holdings.</li>
        <li>This import can run from an aggregate view because the selected portfolio is not the import target.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Fidelity (All Accounts Positions)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Export the combined Fidelity <strong>Positions CSV, XLSX, or XLS</strong> containing the Account number and Account name columns on each holding row.</li>
        <li>On Broker Import, choose <strong>Fidelity</strong>, stay on the <strong>Positions</strong> step, and click <strong>All Accounts</strong>.</li>
        <li>The import follows the same workflow as Schwab All Accounts: select Fidelity portfolios, preview account matching, re-point accounts when needed, skip accounts, or create a new Fidelity portfolio.</li>
        <li>Holdings, cost basis, current value, cash or core money-market balances, and available dividend fields remain separated by Fidelity account.</li>
        <li>Confirmed routing is remembered for the next combined Positions export. This can also run from an aggregate view because the selected portfolio is not the import target.</li>
        <li>Fidelity transaction history remains a single-account import and should be loaded after the Positions snapshot.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Shear Group (All Accounts Positions and Activity)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Open Broker Import from <strong>Shear Portfolios</strong> (or another rollup/aggregate), choose <strong>Shear Group</strong>, and click <strong>All Accounts</strong>.</li>
        <li>On Step 1, preview and import the combined <strong>Positions.xlsx</strong>. The account-number suffix maps the file rows to Cindy_2472_Shear, Cindy_4734_Shear, Cindy_7326_Shear, and Shear_Jpresser.</li>
        <li>On Step 2, keep <strong>All Accounts</strong> selected and import the combined <strong>Activity.xlsx</strong>. It reuses the same mapping and keeps dividends, DRIP, buys, and sells separated by account.</li>
        <li>Preview lets you re-point, skip, or create a destination before anything is written. Confirmed routing is remembered for later Positions and Activity files.</li>
        <li>Refresh is not required to finish either import. Run it afterward only when you want updated quotes and dividend metadata.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Snowball tab (migration only)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Snowball is the last tab on the Import page, not a step on Broker Import. Open it only when moving an old Snowball export into this app.</li>
        <li>On that tab, choose <strong>Holdings</strong>, <strong>Categories</strong>, or <strong>Transactions</strong>.</li>
        <li>Skip the tab if you import from Schwab or another broker — those files already set holdings and history.</li>
        <li>Holdings keeps only the fields the app already supports and discards Snowball-only analytics columns.</li>
        <li>For the most accurate broker-current holdings, use Broker Import positions instead of treating Snowball as the final source of truth.</li>
      </ul>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
        <strong>Recommended workflow:</strong>
        <ol style={{ paddingLeft: '1.5rem', marginTop: '0.5rem', marginBottom: 0 }}>
          <li>On <strong>Broker Import</strong>, pick your broker and import a current <strong>Positions</strong> file for this account (Schwab, E*TRADE, Fidelity, Robinhood, Interactive Brokers, RBC Direct Investing, Wells Fargo, or Shear Group). This sets shares and cost basis. Schwab and Fidelity All Accounts are optional positions shortcuts; Shear Group All Accounts supports both its combined Positions and Activity files. Interactive Brokers uses an Activity Statement CSV rather than a flat positions table.</li>
          <li>Then import that same account&apos;s <strong>Transaction History</strong> for dividends, DRIP, lots, and realized gains. Do this after the positions snapshot so a partial history file cannot rebuild share counts.</li>
          <li>Optionally run <strong>Refresh Prices &amp; Divs</strong> last to update market data, dividend fields, and pay-date estimates. It is not required for a successful import.</li>
        </ol>
        When a Positions import has been done first, transaction imports store history without overwriting your holdings data. Snowball is on its own tab and is not a step on this path.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Reimporting Old or Partial Files</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Transaction-history files are incremental.</strong> Reimporting an older transaction file skips duplicate BUY/SELL rows that already exist for the same ticker, date, shares, and price. New rows in a later export are added.</li>
        <li><strong>Overlapping history from two sources is matched, not doubled.</strong> When Snowball history is added on top of broker history (or the other way round), the same dividend reinvestment rarely looks identical in both files: one shows the execution price, the other divides the cash by the rounded shares, and the dates can sit a day or two apart. A reinvestment of the same ticker and share count within three days counts as one when the price gap is no more than share rounding can explain. Ordinary buys and sells must still agree on date, shares, and price to the cent.</li>
        <li><strong>Dividend payments are deduped by ticker, account, and payment date.</strong> If the app previously created a refresh estimate for that date, an imported broker dividend replaces the estimate; otherwise the duplicate payment is skipped.</li>
        <li><strong>Broker Positions and Snowball Holdings imports are current snapshots.</strong> Existing tickers are updated, new tickers are inserted, and holdings missing from the imported snapshot can be removed as stale.</li>
        <li><strong>Do not use a partial Positions file to add only new holdings.</strong> Because positions imports represent the full current account, a partial file can remove holdings that are not listed in the file. Use a complete current positions export, or use Generic Positions when you want an additive/update-style holdings merge.</li>
        <li><strong>Reimporting an old Positions file can roll holdings back.</strong> It will update share counts, cost basis, values, and stale holdings to match that older file. Restore from the automatic backup if the snapshot was not the one you meant to apply.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Transaction History Imports</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The import page includes several transaction-history importers. These are different from position imports:
        they record individual BUY, SELL, and DIVIDEND events rather than setting current holdings directly. When
        present, broker deposits, withdrawals, transfers, interest, fees, taxes, and adjustments are also retained
        as separate account activity without changing the trade ledger. That activity is what lets the Dashboard
        show <strong>Account Alpha</strong>, so export every activity type for the full date range; a file filtered to
        trades or dividends only cannot supply it. Deposits and withdrawals can also be entered by hand, and a
        period with no money movements marked complete, under <strong>Deposits &amp; Withdrawals</strong> on the
        Manage Holdings screen.
      </p>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        <strong>Partial history warning:</strong> If a transaction export does not cover the full account history
        (e.g. only the last 1–2 years), imported buy/sell transactions may recalculate your share counts and cost
        basis from the transactions alone — which may not match your actual holdings. To avoid this, import a
        Positions file first (see recommended workflow above). A database backup is created automatically before
        every import and dividend repair so you can restore if needed.
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>Generic Transactions</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Open the <strong>Generic Transactions</strong> tab, then download the template as <strong>Excel</strong> (the default) or <strong>CSV</strong> and replace its sample rows.</li>
        <li>Required on every row: <strong>Date</strong> and <strong>Type</strong>. <strong>Ticker</strong> is required for every security row and left blank for DEPOSIT, WITHDRAWAL, FEE, and INTEREST.</li>
        <li>BUY, SELL, and DRIP rows also require <strong>Shares</strong> and <strong>Price Per Share</strong>. DIVIDEND, DEPOSIT, WITHDRAWAL, FEE, and INTEREST rows require <strong>Amount</strong> (older files with a <strong>Dividend Amount</strong> column still work). TRANSFER IN and TRANSFER OUT rows need a Ticker and Shares; a blank price values them at that day&apos;s close.</li>
        <li>Supported types are BUY, SELL, DIVIDEND, DRIP, DEPOSIT, WITHDRAWAL, TRANSFER IN, TRANSFER OUT, FEE, INTEREST, SPLIT, and REVERSE SPLIT. Enter amounts as positive numbers; the type decides whether money came in or went out. Fees and Notes are optional.</li>
        <li>
          <strong>Stock splits:</strong> the cost-basis ledger does not adjust for splits, so every trade has to be in post-split shares. A SPLIT row
          needs a Ticker, the split Date, and a <strong>Split Ratio</strong> of new shares per old share (<code>20:1</code> or <code>20</code>; <code>1:10</code> or <code>0.1</code> for a reverse split).
          It restates that ticker&apos;s earlier BUY, SELL, and DRIP rows in the file: shares are multiplied by the ratio and the price divided by it, so the cost is unchanged.
          Rows dated before the split are restated, as are rows on the same date listed above the SPLIT row. Dividends are left as they are. The preview reports which splits were applied.
        </li>
        <li>
          Even without a SPLIT row, the preview checks each BUY and SELL against the splits Yahoo reports. A trade dated before a split whose price looks pre-split, next to
          Yahoo&apos;s split-adjusted prices for that month (or, when Yahoo has none, the ticker&apos;s later trades), is flagged with its post-split figures: GOOGL 2 @ $2,871.49 before
          its 20-for-1 split, when that month traded near $142 in today&apos;s shares, becomes 40 @ $143.57. Nothing is converted
          unless you tick <strong>Import as&hellip;</strong> for that row; leave it unticked if the figures are already post-split. Trades entered by hand on the Holdings screen get the same
          check: the save stops with the warning, and you choose <strong>Save as</strong> the post-split figures or <strong>Keep as entered</strong>.
        </li>
        <li>DEPOSIT, WITHDRAWAL, TRANSFER IN, and TRANSFER OUT rows feed the Dashboard&apos;s <strong>Account Alpha</strong>. When a file contains any of them, its first-to-last date is treated as a complete record of money in and out, so include every one for that stretch.</li>
        <li>The importer previews the normalized events, skips transactions already imported, rolls BUY/SELL/DRIP activity into positions when appropriate, and records dividend payments and realized gains.</li>
        <li>Import one selected portfolio at a time. The same headers are also accepted in a CSV file.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Charles Schwab (Transactions)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>In Schwab, go to <strong>Accounts &gt; History</strong>, set the date range, then export to CSV.</li>
        <li>On Broker Import, choose <strong>Charles Schwab</strong> and the <strong>Transactions</strong> step.</li>
        <li>Imports: BUY, SELL, DRIP reinvestment shares, cash dividends, reinvested dividends, capital gain distributions, return of capital, and dividend adjustments.</li>
        <li>If a refresh-estimated dividend already exists for the same ticker, account, and date, the imported broker dividend replaces that estimate so Dividend History keeps the actual payment amount.</li>
        <li>DRIP reinvestments are tagged as <code>[DRIP]</code> buys.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/import/schwab-transactions-import.jpg" alt="Charles Schwab Transactions import and partial history warning" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>E*TRADE (Transactions)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>In E*TRADE, go to <strong>Accounts &gt; Transaction History</strong>, choose all transaction activity types, then download the XLSX or CSV.</li>
        <li>On Broker Import, choose <strong>E*TRADE</strong> and the <strong>Transactions</strong> step.</li>
        <li>Imports: BUY and SELL transactions, cash dividend payments, capital gain distributions, and DRIP reinvestment buys.</li>
        <li>Transfers, interest, fees, taxes, and other dated cash-only rows are retained separately as account activity when present.</li>
        <li>If a refresh-estimated dividend already exists for the same ticker, account, and date, the imported broker dividend replaces that estimate so Dividend History keeps the actual payment amount.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/import/etrade-transactions-import.jpg" alt="E*TRADE Transactions import" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>Fidelity (Transactions)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>In Fidelity, export the <strong>Transactions</strong> (Accounts History) file for a single account, as CSV, XLSX, or Excel 97-2003 XLS. A history file that covers several accounts imports only the rows of the account matched to this portfolio.</li>
        <li>On Broker Import, choose <strong>Fidelity</strong> and the <strong>Transactions</strong> step.</li>
        <li>Imports: BUY, SELL, cash dividend receipts, and DRIP reinvestment rows.</li>
        <li>If a refresh-estimated dividend already exists for the same ticker, account, and date, the imported broker dividend replaces that estimate so Dividend History keeps the actual payment amount.</li>
        <li>If the portfolio already has holdings from a positions import, the transaction import preserves those holdings and stores the Fidelity history for recordkeeping.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/import/fidelity-transactions-import.jpg" alt="Fidelity Transactions import drop zone" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>Robinhood (Positions PDF)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>In Robinhood, download your <strong>Holdings PDF</strong> from the app or website.</li>
        <li>On Broker Import, choose <strong>Robinhood</strong> and the <strong>Positions</strong> step.</li>
        <li>Imports: current positions with ticker, shares, and current value.</li>
        <li><strong>Note:</strong> Robinhood does not include cost basis in the Holdings PDF, so the current value is used as the initial cost basis. Update cost basis manually on the Holdings page or import Robinhood Transactions to build lot-level cost basis.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/import/robinhood-positions-import.jpg" alt="Robinhood Positions PDF import drop zone" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>Robinhood (Transactions)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>In Robinhood, export your <strong>Activity CSV</strong>.</li>
        <li>On Broker Import, choose <strong>Robinhood</strong> and the <strong>Transactions</strong> step.</li>
        <li>Imports: BUY, SELL, cash dividends, manufactured dividends, capital gain distributions, and ACAT share transfers.</li>
        <li>If a refresh-estimated dividend already exists for the same ticker, account, and date, the imported broker dividend replaces that estimate so Dividend History keeps the actual payment amount.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Interactive Brokers (Positions)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>In Interactive Brokers, go to <strong>Performance &amp; Reports &gt; Statements</strong>, generate an <strong>Activity Statement</strong>, and download <strong>CSV</strong>.</li>
        <li>On Broker Import, choose <strong>Interactive Brokers</strong> and the <strong>Positions</strong> step. IBKR does not have an All-Accounts importer — each file updates the selected portfolio.</li>
        <li>The file is a multi-section statement, not a flat table. The importer reads <strong>Open Positions</strong> for shares and cost basis, <strong>Cash Report</strong> for ending cash, and <strong>Financial Instrument Information</strong> for names.</li>
        <li>Preferred shares such as <em>CIM PRB</em> import as <em>CIM-PRB</em>; class shares such as <em>PBR A</em> import as <em>PBR-A</em>. CAD positions are converted to USD using the statement FX rate.</li>
        <li>Option contracts are counted for reconciliation but are not imported as holdings.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Interactive Brokers (Transactions)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>In Interactive Brokers, go to <strong>Performance &amp; Reports &gt; Transaction History</strong> and download <strong>CSV</strong>. An Activity Statement CSV is also accepted for trades and dividends.</li>
        <li>On Broker Import, choose <strong>Interactive Brokers</strong> and the <strong>Transactions</strong> step.</li>
        <li>Imports: BUY, SELL, option assignments as stock purchases, cash dividends, payment in lieu of dividends, and same-day DRIP reinvestment buys.</li>
        <li>Interest, withholding tax, fees, deposits, withdrawals, and transfers are retained separately as account activity when present. Ambiguous adjustments are marked for review; option contract rows remain excluded from the equity ledger.</li>
        <li>If a refresh-estimated dividend already exists for the same ticker, account, and date, the imported broker dividend replaces that estimate so Dividend History keeps the actual payment amount.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>RBC Direct Investing (Holdings)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>In RBC Direct Investing, open <strong>Holdings</strong> and choose <strong>Export</strong> to download the CSV.</li>
        <li>On Broker Import, choose <strong>RBC Direct Investing</strong> and the <strong>Positions</strong> step.</li>
        <li>The app keeps every amount in USD, so the export&apos;s CAD book cost, value, and cash are converted at the export&apos;s own rate (its Combined Total in CAD and in USD).</li>
        <li>Each holding imports under its <strong>US listing</strong> on Yahoo: ENB stays ENB, Cameco&apos;s CCO becomes CCJ, and Peyto&apos;s PEY becomes PEYUF. The preview suggests one per symbol only when its Yahoo price matches RBC&apos;s price in USD, because a bare Toronto symbol can be a different US security. Correct any suggestion, or leave a symbol blank to skip it; choices are remembered.</li>
        <li>Options, bonds, and GICs are not imported as holdings.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>RBC Direct Investing (Activity)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>In RBC Direct Investing, open <strong>Account Activity</strong>, choose the date range, and choose <strong>Export</strong>. RBC keeps up to 15 months, so import Holdings first.</li>
        <li>Imports: BUY, SELL, cash dividends, and DRIP reinvestments. RBC books each dividend as a cash row and a reinvestment row buying whole shares; the leftover cash stays in the account.</li>
        <li>When RBC corrects a DRIP price, it reverses the original reinvestment and books it again; the reversed one is left out.</li>
        <li>CAD amounts are converted to USD at Yahoo&apos;s USD/CAD rate on each date (or your saved USD/CAD rate if Yahoo is unavailable). A US stock traded from the CAD account uses the exchange rate RBC printed on the trade.</li>
        <li>Symbols use the same US listings as the Holdings import.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Wells Fargo (Positions)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>In WellsTrade, open <strong>Portfolio &gt; Positions</strong> and choose <strong>Export</strong>. The .xls file imports as it is; there is no need to re-save it.</li>
        <li>On Broker Import, choose <strong>Wells Fargo</strong> and the <strong>Positions</strong> step.</li>
        <li>Stocks, preferreds, ETFs, mutual funds, and closed-end funds import with Wells Fargo&apos;s Total Cost, which includes wash-sale adjustments. Preferreds written <strong>BAC.PRO</strong> import as <strong>BAC-PRO</strong>.</li>
        <li>The cash balance and the Bank Deposit Sweep set the account&apos;s cash. Options are not imported as holdings.</li>
        <li>Wells Fargo leaves a security&apos;s shares bought today out of its Total Cost until the next day. Those shares are costed at today&apos;s price; import the Activity file, or export again tomorrow, for their exact cost.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Wells Fargo (Activity)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>In WellsTrade, open <strong>Activity</strong>, choose the time period, and choose <strong>Export</strong>. Import Positions first, since the export covers a limited period.</li>
        <li>Imports: BUY, SELL (with the difference between price and net amount kept as fees), dividends, capital gains, and <strong>Reinvest Dividend</strong> rows as DRIP buys.</li>
        <li>ACH transfers, bank sweep interest, fees, and other cash rows are kept as account activity for the Dashboard&apos;s Account Alpha.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/import/robinhood-transactions-import.jpg" alt="Robinhood Transactions import drop zone" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>Snowball Transactions</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Open the <strong>Snowball</strong> tab and choose <strong>Transactions</strong>. Do not use this if you already import from Schwab or another broker.</li>
        <li>Upload a <strong>single-account CSV export</strong>. Combined or merged exports are rejected.</li>
        <li>Imports: BUY, SELL, and DIVIDEND transactions. Stock splits are applied to pre-split lots automatically.</li>
        <li>Snowball exports may not exactly match the broker's live positions — use Broker Import positions for accurate current holdings.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Portfolio Export (Holdings + Transactions)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Use the workbook exported from the <strong>Export</strong> page's <strong>Export Holdings with Transactions</strong> option.</li>
        <li>On Broker Import, open <strong>App export</strong> and choose <strong>Portfolio Export (Holdings + Transactions)</strong>.</li>
        <li>The preview shows the portfolio sheet(s) and the Transactions sheet together so you can confirm both before importing.</li>
        <li>Import restores the holdings sheets and transaction history from the same workbook in one pass.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/import/snowball-transactions-import.jpg" alt="Snowball Transactions import with automatic backup notice" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>Common Steps (All Transaction Formats)</h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2', marginBottom: '1rem' }}>
        <li>Select the correct portfolio from the navbar dropdown.</li>
        <li>Open <strong>Broker Import</strong> (or <strong>Generic Transactions</strong> / <strong>Snowball</strong> if that is the source).</li>
        <li>Pick the broker and the Transactions step (or the matching tab), then upload the file.</li>
        <li>Click <strong>Preview</strong> to parse and review the data before committing.</li>
        <li>Click <strong>Import into &lt;Portfolio&gt;</strong> to load the data.</li>
        <li>Duplicate transactions (same ticker, date, shares, price) are automatically skipped on re-import.</li>
      </ol>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Records Check</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        A missed export leaves a hole nothing else reports: holdings still come from the positions file, so the account
        looks complete while months of dividends and sales are absent. <strong>Records Check</strong>, near the bottom of
        the Import page, lists for the selected portfolio (or every portfolio):
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Periods with nothing on file</strong> — months with no trades and no broker dividends while a holding should have paid. Months with nothing expected are listed as quiet.</li>
        <li><strong>Dividend payments missing</strong> — a payer that went more than 1.6 times its usual interval (weekly, monthly, quarterly, semi-annual, annual) without a broker payment. Only dates the position was held count, so selling out and buying back later is not a gap. Older history is judged by the cadence the payer had then, and a stretch closed by one payment several times the usual size (a quarterly payment before a switch to monthly) is not a gap either.</li>
        <li><strong>Overdue</strong> — no broker payment since the last one for longer than the interval plus 10 days.</li>
        <li><strong>No broker dividends on file</strong> — a dividend payer held long enough to have paid, with no payment recorded at all.</li>
        <li><strong>Estimated, waiting for the broker</strong> — payments a price refresh estimated that no transactions import has replaced yet.</li>
        <li><strong>Paid, but missing from dividend history</strong> — distributions an import kept as account activity instead of dividends (for example Schwab&apos;s Return Of Capital or Special Dividend rows). They count as paid for the checks above, but dividend history and income totals leave them out.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        To fill a gap, export that date range from the broker and import it as transactions. Rows already on file are
        skipped, so overlapping ranges are safe. Owner and aggregate views check each member account.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Database Backups &amp; Restore</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A database backup is created automatically before every import (positions, transactions, and spreadsheet imports) and before applying dividend repair.
        The latest five backups are kept per profile, with separate histories for all-profile backups and recovery snapshots.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Backups appear in the <strong>Database Backups</strong> section at the bottom of the Import page.</li>
        <li>Choose <strong>Preview</strong> to verify the backup and compare holdings and transactions for every profile. The list shows when each backup last passed verification.</li>
        <li><strong>Restore all profiles</strong> replaces the entire database, including settings, even when the backup was triggered by one profile.</li>
        <li>The app verifies a recovery snapshot before restoring. Reload the restored data. To undo the restore, preview and restore the matching <strong>Before restore</strong> snapshot.</li>
        <li>You can navigate away and come back — backups persist across sessions.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/import/automatic-backup-notice.jpg" alt="Automatic database backup notice shown before each import" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      {/* ── Generic Upload ──────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Generic Positions</h3>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/import/generic-upload-tab.jpg" alt="Generic Positions tab showing portfolio upload and watchlist import sections" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <p style={{ marginBottom: '0.75rem' }}>
        This mode accepts any Excel or CSV file with at minimum a <strong>Ticker</strong> and <strong>Shares</strong> column.
        Missing data (prices, dividends, descriptions) is automatically enriched from Yahoo Finance.
        A downloadable generic template is available, along with brokerage templates for accounts such as E*TRADE, Schwab, and Fidelity.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Step-by-Step</h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>
          <strong>Select the correct portfolio</strong> from the navbar dropdown.
        </li>
        <li>
          <strong>Click the Generic Positions tab.</strong>
        </li>
        <li>
          <strong>(Optional) Download a template</strong> — click the download button that matches your import type.
          The generic template gives you a pre-formatted .xlsx with all supported column headers, and the brokerage templates
          give you matching columns for supported broker export/paste workflows. Fill in at least the Ticker and Shares columns. Optional columns include:
          Price Paid, Current Price, Dividend, Frequency, Ex-Div Date, Pay Date, DRIP, Category, Purchase Date,
          Dividends Paid, YTD Divs, Total Divs Received, and more.
          Use the separate <strong>Generic Transactions</strong> tab to download the transaction template, preview every event, and import it into the selected portfolio.
          <div style={{ marginBottom: '0.75rem', marginTop: '0.75rem' }}>
            <img src="./help-screenshots/import/generic-portfolio-template-download.jpg" alt="Upload Your Portfolio section with Download Template button" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
          </div>
        </li>
        <li>
          <strong>Drag & drop your file</strong> (.xlsx, .xlsm, .xls, or .csv) onto the drop zone, or click to browse.
        </li>
        <li>
          <strong>Choose single or multi-tab mode:</strong>
          <ul style={{ paddingLeft: '1.5rem', marginTop: '0.25rem' }}>
            <li><strong>Single tab (default)</strong> — the first sheet is imported into the currently selected portfolio.</li>
            <li><strong>Multi-tab</strong> — check "Import all tabs as separate portfolios". Each filled tab creates a portfolio named after the tab.</li>
          </ul>
        </li>
        <li>
          <strong>Import as Transactions (optional)</strong> — same behavior as the owner format. Creates BUY/SELL
          transactions based on the difference between imported shares and the current position.
        </li>
        <li>
          <strong>Click "Import Portfolio"</strong> (or "Merge Portfolio" if data exists). Results appear at the bottom.
        </li>
      </ol>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.4rem' }}>Supported Columns (Generic Template)</h4>
      <p style={{ marginBottom: '0.5rem', color: 'var(--text-dim-2)', fontSize: '0.9rem' }}>
        Only <strong>Ticker</strong> and <strong>Shares</strong> are required. All others are optional — Yahoo Finance fills in what it can.
      </p>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ fontSize: '0.85rem', minWidth: '500px' }}>
          <thead>
            <tr>
              <th style={{ padding: '0.4rem 0.75rem' }}>Column</th>
              <th style={{ padding: '0.4rem 0.75rem' }}>Required</th>
              <th style={{ padding: '0.4rem 0.75rem' }}>Description</th>
            </tr>
          </thead>
          <tbody>
            {[
              ['Ticker', 'Yes', 'Stock or ETF symbol (e.g., SCHD, JEPI)'],
              ['Shares', 'Yes', 'Number of shares held'],
              ['Price Paid', 'No', 'Average cost per share — used for cost basis and yield on cost'],
              ['Current Price', 'No', 'Fetched from Yahoo Finance if blank'],
              ['Dividend', 'No', 'Dividend per share per period'],
              ['Frequency', 'No', 'W (weekly), M (monthly), Q (quarterly), SA (semi-annual), A (annual)'],
              ['Ex-Div Date', 'No', 'Next ex-dividend date'],
              ['Pay Date', 'No', 'Next dividend payment date'],
              ['DRIP', 'No', 'Y or N — whether dividends are reinvested'],
              ['Category', 'No', 'Portfolio category (e.g., "High Yield", "Growth")'],
              ['Purchase Date', 'No', 'Date the position was opened — used for DRIP simulation start'],
              ['Dividends Paid', 'No', 'Total dividends received to date'],
              ['YTD Divs', 'No', 'Year-to-date dividends received'],
              ['Total Divs Received', 'No', 'Lifetime dividends received'],
            ].map(([col, req, desc]) => (
              <tr key={col}>
                <td style={{ padding: '0.4rem 0.75rem', fontWeight: req === 'Yes' ? 600 : 400 }}>{col}</td>
                <td style={{ padding: '0.4rem 0.75rem', color: req === 'Yes' ? 'var(--p-81c784)' : 'var(--text-dim-2)' }}>{req}</td>
                <td style={{ padding: '0.4rem 0.75rem' }}>{desc}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h4 style={{ marginTop: '1.25rem', marginBottom: '0.4rem' }}>Tips</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li>You can re-import the same file repeatedly — merge mode updates existing tickers and adds new ones without duplicating.</li>
        <li>If Yahoo Finance can't find a ticker, the row is still imported with whatever data you provided — you can fill in the rest manually on the Holdings page.</li>
        <li>CSV files are imported as a single portfolio (multi-tab is only for .xlsx files).</li>
        <li>The "Import as Transactions" option is ideal when you want to track individual purchase lots and calculate realized gains on sells.</li>
        <li>Refresh Prices & Divs after a large import if you want the latest prices, dividend fields, and estimated pay dates recalculated immediately.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/import/generic-upload-merge-mode-notice.jpg" alt="Generic Positions merge mode notice and Merge Portfolio button" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>
    </div>
  )
}

export function HealthOfDataHelp() {
  return (
    <div>
      <h2>Health of Data</h2>
      <p>Open <Link to="/health-of-data">Admin → Health of Data</Link> with the portfolio you want to check selected. The top section flags old prices, missing quotes, and unverified dividends. Select <strong>Show issues only</strong> to focus on warnings. Expand <strong>All affected tickers</strong> when a row has a longer list.</p>
      <p><strong>Check again</strong> rereads the app&apos;s status. <strong>Refresh Prices &amp; Divs</strong> requests new data for the selected portfolio. When a quote fails, the app keeps the saved price. Check <strong>Provider status</strong> for a cooldown before retrying. Market and news checks use the last results from their pages.</p>
      <p>If a number looks wrong, select the affected portfolio and choose <strong>Save diagnostics</strong> before restarting the app. CSV is selected by default and opens in Excel. Choose JSON from the format menu if you prefer. Either file includes the app version, recent request outcomes, available desktop events and anonymized health checks. It omits balances, account names, tickers, keys and raw log messages. Review it before sharing it with support. The app sends nothing automatically.</p>
      <p>Read <strong>Details</strong> for warning explanations. Timestamps use UTC. Dates without times refer to calendar days. <strong>Duration (ms)</strong> measures how long the app waited for response headers or for a request to stop. A cancelled request means the app asked it to stop, often when you change screens. An interrupted request stopped unexpectedly. Timeouts and network errors appear separately.</p>
      <HelpScreenshot src="./help-screenshots/health-of-data/report.png" alt="Health of Data with an account warning, provider status, and a table of Yahoo requests by feature" caption="Sample portfolio with a missing quote and a provider cooldown." />
      <h3>Holdings stored under a CUSIP</h3>
      <p>This section appears when a position is stored under its CUSIP, the 9-character security ID, instead of a ticker. That is normal for a bond: leave it. Some brokers also export a fund or stock by CUSIP. That position is kept apart from the ticker&apos;s own trades and payments, so the fund can appear twice and its payments can be estimated again. Type the ticker and select <strong>File under ticker</strong>. The app checks that Yahoo prices the ticker, moves the CUSIP&apos;s records in every account under it, and remembers the pair, so later imports store the ticker. An account that already holds the ticker in its own row is reported instead of combined.</p>
      <h3>Yahoo requests by feature</h3>
      <p>The counters start when the backend starts. <strong>Attempts</strong> counts each batch once and counts retries separately. <strong>Rate limited</strong> counts attempts Yahoo throttled. <strong>Held back</strong> counts calls skipped during cooldown. Cache hits are excluded. Outside regular hours, background polling slows, automatic IV Rank collection pauses, and failed closing-data captures wait about an hour before retrying.</p>
    </div>
  )
}

export function ExportHelp() {
  return (
    <div>
      <h2>Export</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Export page lets you download your current portfolio data as an Excel or CSV file.
        The exported format matches the Generic Positions template, and the combined workbook also includes
        a Transactions sheet so you can round-trip holdings and lot history from one file.
      </p>

      <HelpScreenshot
        src="./help-screenshots/export/export.png"
        alt="Export Portfolio Data page with the export currency choice and the holdings, watchlist and holdings with transactions export buttons"
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>How to Export</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>
          <strong>Select the portfolio</strong> you want to export using the navbar dropdown.
          The page confirms which portfolio is being exported ("Exporting from: <em>Name</em>").
        </li>
        <li>
          <strong>Click "Export to Excel"</strong> to download an <code>.xlsx</code> file, or
          <strong> "Export to CSV"</strong> for a plain comma-separated file.
          A spinner shows while the file is being generated.
        </li>
        <li>
          <strong>Export Holdings with Transactions</strong> downloads one Excel workbook with holdings sheets plus a Transactions sheet.
          Use the <strong>Portfolio Export (Holdings + Transactions)</strong> import format to restore it later.
        </li>
        <li>
          The file downloads automatically. A green success message confirms the filename.
        </li>
      </ol>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Export Currency</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Source USD</strong> preserves the database values and is the mode to use for backups and reimport.</li>
        <li><strong>Display CAD</strong> converts monetary columns using the active USD/CAD rate. Excel files include an Export Info sheet; CSV files include currency, rate source, and update-time columns.</li>
        <li>CAD exports are presentation reports and should not be reimported because their money values have already been converted.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Aggregate Mode</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        When the <strong>Aggregate</strong> portfolio is selected, the Excel export creates one sheet per
        sub-portfolio. The combined holdings + transactions export also keeps one sheet per portfolio and adds a Transactions sheet.
        To reimport it later, use the <em>Generic Positions</em> tab with
        <strong> "Import all tabs as separate portfolios"</strong> checked for the holdings-only workbook, or the
        <strong> Portfolio Export (Holdings + Transactions)</strong> format on the Import page for the combined workbook.
        The CSV export combines all portfolios into a single flat file.
      </p>

      <div className="alert alert-info" style={{ marginTop: '1rem' }}>
        <strong>Tip:</strong> Export is a great way to back up your data before a major reimport or
        before clearing a portfolio. The holdings-only Excel file is fully compatible with the Generic Positions importer,
        and the combined workbook is compatible with the Portfolio Export importer.
      </div>
    </div>
  )
}

export function PortfoliosHelp() {
  return (
    <div>
      <h2>Portfolios</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Portfolios page lets you create and manage multiple independent portfolios, control which
        ones are user-owned versus test/non-owned, choose which appear (and in what order) in the navbar selector, configure one or more Aggregate views
        that combine selected portfolios, and optionally create an Owner rollup for the brokerage
        accounts that belong to the user.
      </p>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/portfolios/manage-portfolios-overview-blurred.jpg" alt="Manage Portfolios page showing the Show/Owner columns, reorder arrows, and Aggregates section with total values blurred" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Portfolio Table</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Each row shows a portfolio's name, broker source, account type, holdings count, total value, and creation date.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Rename</strong> — click a portfolio name (underlined in blue) to edit it inline. Press Enter or click away to save.</li>
        <li><strong>Broker Source</strong> — which broker's imports are authorized to write into this portfolio, independent of its name. Matching broker imports check this field, not the portfolio name.</li>
        <li><strong>Account Type</strong> — mark the portfolio as User-owned or Test / non-owned. Test/non-owned portfolios remain selectable and keep their data, but are clearly labeled and cannot be included in Owner.</li>
        <li><strong>Show</strong> — controls whether the portfolio appears in the navbar portfolio selector. Clear it to keep a test, retired portfolio, or Owner rollup around without deleting it or cluttering the dropdown.</li>
        <li><strong>Owner checkbox</strong> — after Owner has been created, marks a regular user-owned portfolio for inclusion in that rollup. Portfolios checked here are used for Sync Owner and for calculating the DRIP/Cash income split on the Dashboard.</li>
        <li><strong>Cash</strong> — the account&apos;s cash balance, with the date it was written underneath. Click the amount to type a new one. See <em>Cash balances</em> below.</li>
        <li><strong>↑ / ↓ arrows</strong> (Actions column) — move a portfolio up or down. This sets the order portfolios appear in the navbar selector.</li>
        <li><strong>Select</strong> — switches the active portfolio in the navbar without leaving the page.</li>
        <li><strong>Clear</strong>, <strong>Reset</strong>, and <strong>Delete</strong> — the three actions that remove data. See the comparison below.</li>
        <li><strong>+ New Portfolio</strong> — creates a new, regular empty portfolio. It is shown in the selector and is not added to Owner unless you check it.</li>
        <li><strong>+ Create Owner</strong> — appears when Owner does not exist. It creates the optional rollup without creating or changing any brokerage accounts.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Cash balances</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Cash is a <strong>dated snapshot, not a live balance</strong>. A broker import writes it, and it
        then stands untouched until something writes it again. That matters more than it sounds: on a
        portfolio of weekly payers settling on different days, something lands nearly every business
        day, so a balance imported on Tuesday can be hundreds of dollars light by Friday without
        anything being broken. Every screen that shows cash therefore also shows the day it was written.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        Cash is not part of any return. Price Return and End Value measure the positions being charted,
        so cash sits outside them and is added back on the <strong>Account Value</strong> card — that is
        the figure to compare against a broker&apos;s net liquidating value, not End Value.
      </p>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.4rem' }}>Setting it by hand</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li>Click the amount in the <strong>Cash</strong> column, type the balance, and press Enter. Escape cancels.</li>
        <li>Negative values are allowed. A margin debit is real cash owed, and broker imports already store it that way.</li>
        <li>Set cash on the <strong>individual account</strong>. Owner and aggregates total their members rather than holding cash of their own, so they refuse the edit rather than stranding a figure nothing reads.</li>
      </ul>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.4rem' }}>What overwrites what</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Last write wins, whoever wrote it.</strong> A figure you type replaces the last import,
        and the next import replaces what you typed. There is deliberately no lock on cash, unlike the
        dividend cadence and per-share pins on the Holdings screen.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The reason is that cash is the one field where the broker outranks you. A number you type is
        right for the moment you type it and starts decaying as soon as the next distribution settles;
        the import is right for its own day. A lock would make the app prefer your older figure over the
        broker&apos;s newer one, which is backwards. An account that an import file does not mention is
        left alone, so a partial import never wipes cash entered on another account.
      </p>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.4rem' }}>Reading the date line</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>as imported 8/26 &middot; 3 days ago</strong> — a broker import wrote it, and that is how far back.</li>
        <li><strong>entered by hand today</strong> — you typed it.</li>
        <li><strong>date unknown</strong> — the account holds cash but has no record of when the figure was written.</li>
        <li><strong>oldest of 4 accounts</strong> — on the Account Value card, a total spanning several accounts reports the oldest of their dates, because a sum is only as current as its stalest part.</li>
      </ul>

      <h4 style={{ marginTop: '1rem', marginBottom: '0.4rem' }}>The &quot;paid since&quot; estimate</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        A stale balance also shows a line such as
        {' '}<strong>+$125.60 paid since &middot; at least $13,039.93</strong>. That is the distributions
        the payment ledger knows settled <em>after</em> the balance was written, added on.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li>It says <strong>at least</strong> because it is a floor, never the balance. Trades, option premium, fees and interest also move cash and leave no trace in the payment ledger, so the real figure is usually higher.</li>
        <li><strong>Reinvested (DRIP) holdings are excluded.</strong> That money bought shares rather than settling as cash, so counting it would invent money that never arrived.</li>
        <li>A payment settling on the same day the balance was written is already inside that balance and is not counted a second time.</li>
        <li>An account with no recorded date shows no estimate — there is no &quot;since&quot; to measure from.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Treat it as a nudge toward the right number rather than a replacement for importing. The
        reliable fix for a stale balance is a fresh broker import, or typing today&apos;s figure.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Clear vs Reset vs Delete</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Three buttons in the Actions column remove data, and they differ in how much they take.
        The short version: <strong>Clear</strong> empties the holdings and the transaction ledger
        behind them, <strong>Reset</strong> also empties option trades and the DRIP contribution
        schedule, and <strong>Delete</strong> removes the portfolio itself.
      </p>
      <div style={{ overflowX: 'auto', marginBottom: '1rem' }}>
        <table className="holdings-table" style={{ minWidth: '640px' }}>
          <thead>
            <tr>
              <th>What it removes</th>
              <th style={{ textAlign: 'center' }}>Clear</th>
              <th style={{ textAlign: 'center' }}>Reset</th>
              <th style={{ textAlign: 'center' }}>Delete</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Holdings, dividends, income tracking, DRIP config</td>
              <td style={{ textAlign: 'center', color: 'var(--p-ef9a9a)' }}>Removed</td>
              <td style={{ textAlign: 'center', color: 'var(--p-ef9a9a)' }}>Removed</td>
              <td style={{ textAlign: 'center', color: 'var(--p-ef9a9a)' }}>Removed</td>
            </tr>
            <tr>
              <td>Transactions and dividend payments</td>
              <td style={{ textAlign: 'center', color: 'var(--p-ef9a9a)' }}>Removed</td>
              <td style={{ textAlign: 'center', color: 'var(--p-ef9a9a)' }}>Removed</td>
              <td style={{ textAlign: 'center', color: 'var(--p-ef9a9a)' }}>Removed</td>
            </tr>
            <tr>
              <td>Option trades, DRIP contribution schedule</td>
              <td style={{ textAlign: 'center', color: 'var(--pos-strong)' }}>Kept</td>
              <td style={{ textAlign: 'center', color: 'var(--p-ef9a9a)' }}>Removed</td>
              <td style={{ textAlign: 'center', color: 'var(--p-ef9a9a)' }}>Removed</td>
            </tr>
            <tr>
              <td>NAV history, category definitions, manual overrides, saved plans</td>
              <td style={{ textAlign: 'center', color: 'var(--pos-strong)' }}>Kept</td>
              <td style={{ textAlign: 'center', color: 'var(--pos-strong)' }}>Kept</td>
              <td style={{ textAlign: 'center', color: 'var(--p-ef9a9a)' }}>Removed</td>
            </tr>
            <tr>
              <td>The portfolio itself (name, broker source, aggregate membership)</td>
              <td style={{ textAlign: 'center', color: 'var(--pos-strong)' }}>Kept</td>
              <td style={{ textAlign: 'center', color: 'var(--pos-strong)' }}>Kept</td>
              <td style={{ textAlign: 'center', color: 'var(--p-ef9a9a)' }}>Removed</td>
            </tr>
          </tbody>
        </table>
      </div>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Clear</strong> — use when you want to reload a portfolio from a fresh export. The transaction ledger goes with the holdings, so whatever you import next is exactly what the portfolio ends up with. That matters because a transaction import skips rows it already has on file: a ledger left in place would treat your corrected rows as duplicates, discard them, and hand back the same bad history you just fixed.</li>
        <li><strong>Reset</strong> — use when an import went wrong and you want to start that portfolio's import over from scratch. This is the one that also wipes option trades and the DRIP contribution schedule, which Clear leaves behind because no positions or transactions file rebuilds them.</li>
        <li><strong>Delete</strong> — use when you no longer want the portfolio at all. It disappears from the navbar selector and from any aggregates it belonged to. Owner can be deleted after every member has been unchecked; deleting it leaves those brokerage accounts untouched.</li>
      </ul>

      <div className="alert alert-warning" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>Nothing is removed without warning.</strong> All three buttons first read the
        portfolio and show you the exact record counts they are about to remove, list what they
        will keep, and then require you to type the portfolio name before anything happens. A
        database backup is saved first in every case — restore it from the Import page if you
        change your mind. Other portfolios are never affected.
      </div>

      <div className="alert alert-info" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>Owner and broker imports:</strong> Owner is optional and is never a broker import destination.
        Create a regular portfolio for each brokerage account, import that account&apos;s files there, then check the
        portfolios that should feed Owner. This rule also applies to the first account in a new database, preventing
        a Schwab, Fidelity, or other broker account from silently becoming Owner.
      </div>

      <div className="alert alert-info" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>Owner vs Aggregates:</strong> These are independent configurations. Owner typically represents your primary
        brokerage accounts, while an aggregate such as Combined Portfolios can include everything across all brokerages.
        For example, you might have four accounts in Owner but five in an aggregate (adding an account at a different
        brokerage). The Dashboard's DRIP$/Cash$ columns use the Owner configuration to determine which accounts' DRIP
        flags to consider.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Aggregates</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        An aggregate is a read-only virtual portfolio that combines selected real portfolios — for example
        "Combined Portfolios" for everything, or a household group like "Shear Portfolios". You can define
        more than one. Each aggregate appears in the navbar selector alongside your real portfolios once configured.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>+ Add Aggregate</strong> — creates a new empty aggregate. Click its name (underlined in blue) to rename it inline.</li>
        <li><strong>Members</strong> — check the portfolios, listed below the aggregate's name, that should be combined into it. Owner itself is never a selectable member.</li>
        <li><strong>Show</strong> — controls whether the aggregate appears in the navbar selector, the same idea as the Show column in the portfolio table above.</li>
        <li><strong>↑ / ↓ arrows</strong> — move an aggregate up or down in the navbar selector order.</li>
        <li><strong>Select</strong> — switches to viewing this aggregate.</li>
        <li><strong>Delete</strong> — removes the aggregate definition. Member portfolios and their data are not affected.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Sync Owner</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        This compatibility section appears for existing setups that previously used an Owner-format
        import. New Owner rollups update automatically from the portfolios checked <strong>Owner</strong>
        in the table above.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li>Tickers present in the source but missing from Owner are <strong>added</strong>.</li>
        <li>Tickers in Owner that no longer exist in the source are <strong>removed</strong>.</li>
        <li>Share counts are updated to match the combined totals.</li>
        <li>Pick a <strong>Source</strong>, click <strong>"Sync Owner"</strong>, and confirm the prompt to proceed.</li>
      </ul>

      <div className="alert alert-info" style={{ marginTop: '1rem' }}>
        <strong>Note:</strong> Sync Owner is a destructive update to the Owner portfolio.
        Consider exporting the Owner portfolio first if you want a backup.
      </div>
    </div>
  )
}

export function MenuControlHelp() {
  return (
    <div>
      <h2>Menu Control</h2>
      <p style={{ marginBottom: '1rem' }}>
        Menu Control lets you change the <strong>order</strong> of items in the top navigation bar —
        the top-level menus (Dashboard, Portfolio, Options, Admin, and so on), the pages listed inside
        each dropdown, and the section headings inside dropdowns that have grouped sections (currently
        just Analysis). You can also <strong>hide</strong> pages you do not use, or apply a role preset
        (Income tracker, CEF analyst, Options overlay). Hidden pages are removed from the menu and from
        Split View&apos;s page picker; they are not deleted. Open them from the command palette
        (Ctrl+K / ⌘K) or unhide them here. Dashboard, Admin, Menu Control, Settings, and Help always stay visible.
      </p>

      <HelpScreenshot
        src="./help-screenshots/menu-control/overview.png"
        alt="Menu Control page with the Menus panel on the left and the Top navigation order on the right, showing Restore Defaults, Discard Changes, and Save Changes buttons"
        caption="Pick a menu from the Menus panel on the left, then reorder its items on the right. Top navigation controls the order of the top-level menu bar itself."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Choosing a Menu</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Menus</strong> panel on the left lists every part of the navigation bar that can be reordered:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '1rem' }}>
        <li><strong>Top navigation</strong> — the order of Dashboard, Action Center, and each dropdown menu along the top bar.</li>
        <li><strong>One entry per simple dropdown</strong> (Options menu, Portfolio menu, Checklists menu, CEF's menu, Taxes menu, Admin menu) — the order of the pages listed inside that dropdown.</li>
        <li><strong>Analysis groups</strong> — Analysis is the one dropdown with section headings, so it gets its own scope for the headings themselves (Research &amp; Compare, Screeners &amp; Signals, Income &amp; NAV Risk, Portfolio Diagnostics, Planning &amp; Optimization).</li>
        <li><strong>Analysis — &lt;section name&gt;</strong> — one entry per Analysis section, for reordering just the pages inside that section.</li>
      </ul>

      <HelpScreenshot
        src="./help-screenshots/menu-control/admin-menu-scope.png"
        alt="Menu Control with Admin menu selected, showing Import, Export, ETF Provider Update, Portfolios, Menu Control, Settings, and Help in a reorderable list"
        caption="Selecting “Admin menu” shows the same pages you see in the Admin dropdown itself, including Menu Control and Help — reordering here changes the order they appear in the dropdown."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Reordering Items</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '1rem' }}>
        <li><strong>Drag</strong> a row by its <strong>⋮⋮</strong> handle (or anywhere on the row) and drop it where you want it to land.</li>
        <li><strong>Or use the ↑ / ↓ buttons</strong> on the right of each row. They're grayed out once a row is already at the top or bottom of the list.</li>
        <li>The numbered circle on the left of each row shows its current position and updates live as you move things.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Groups vs. Items Inside a Group</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Analysis is the only dropdown with sub-sections, so it needs the extra scope described above.
        Selecting <strong>"Analysis groups"</strong> reorders the section headings themselves — moving
        "Screeners &amp; Signals" above "Research &amp; Compare", for example, changes the order those
        whole sections appear in the dropdown. To reorder the pages inside one section instead, select
        that section by name (e.g. "Analysis — Screeners &amp; Signals").
      </p>

      <HelpScreenshot
        src="./help-screenshots/menu-control/analysis-groups-scope.png"
        alt="Menu Control with Analysis groups selected, showing Research & Compare, Screeners & Signals, Income & NAV Risk, Portfolio Diagnostics, and Planning & Optimization in a reorderable list"
        caption="Analysis groups reorders the five section headings inside the Analysis dropdown. Each section also has its own entry in the Menus panel for reordering the pages inside it."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Saving, Discarding, and Restoring Defaults</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '1rem' }}>
        <li><strong>Save Changes</strong> writes the current draft and immediately updates the navigation bar — no restart needed. It stays disabled until you've actually changed something.</li>
        <li><strong>Discard Changes</strong> throws away every unsaved edit — across all menus, not just the one you're viewing — and reloads the last saved order.</li>
        <li><strong>Restore Defaults</strong> resets the draft for every menu back to the app's built-in order and shows every page again, not just the one currently selected. It only changes the draft — click Save Changes afterward to actually apply it, or Discard Changes to back out.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Hiding Pages and Role Presets</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Each row has a <strong>Hide</strong> / <strong>Show</strong> button. Hide removes that page (or a whole
        dropdown, if you hide it from Top navigation) from the menu after you save. A role preset writes a
        starting hide list for Income tracker, CEF analyst, or Options overlay. You can still show individual
        pages afterward. If you open a hidden page, a banner at the top lets you put it back in the menu immediately.
      </p>

      <div className="alert alert-info" style={{ marginTop: '1rem' }}>
        <strong>Note:</strong> Menu Control is a single, app-wide setting — it isn't tied to a portfolio
        or profile. Saving here changes the navigation bar for the whole app immediately.
      </div>
    </div>
  )
}

export function CommandPaletteHelp() {
  return (
    <div>
      <h2>Command Palette</h2>
      <p style={{ marginBottom: '1rem' }}>
        The command palette jumps to a page, help topic, ticker, or action without walking the menus.
        Press <strong>Ctrl+K</strong> (⌘K on a Mac) from anywhere, or click <strong>Search</strong> in the top bar.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '1rem' }}>
        <li><strong>Pages</strong> — every screen in the app, including ones you hid from the menu. Hidden pages are labeled Hidden.</li>
        <li><strong>Help</strong> — every Help topic. Choosing one opens that topic. The Help page search also looks through the topic text.</li>
        <li><strong>Tickers</strong> — holdings and watchlist symbols. Choosing one opens the research sheet for that ticker over the page you are on, the same sheet as clicking a ticker on Holdings or the Dashboard: your position, NAV trend, distribution coverage and frequency, checklist score, closure risk and, for a closed-end fund, its discount, with links to the full research tools. Close it to carry on where you were.</li>
        <li><strong>Actions</strong> — refresh prices, open Import or Help, switch portfolio, or switch cost basis.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/command-palette/command-palette.png"
        alt="Command palette opened with Ctrl+K and a search for income listing matching pages and help topics"
      />
      <p style={{ marginBottom: '1rem' }}>
        Type any part of the name. Arrow keys move the highlight; Enter opens it; Esc closes the palette.
        Hiding a page in Menu Control only removes it from the navigation bar and Split View picker —
        the palette is how you get back to it without unhiding.
      </p>
    </div>
  )
}

export function SettingsHelp() {
  return (
    <div>
      <h2>Settings</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Settings page controls appearance and educational notices, connects your own data-provider
        keys (Tiingo for market data, Alpha Vantage for backup analyst estimates and FRED for economic data), sets how long recent prices are reused,
        lets you adjust the grading and signal formulas and the display currency, shows a data overview
        for the active portfolio, manages the Single-Stock ETF list used by the Portfolio Builder
        optimizer, and offers a nuclear "Clear All Data" option.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Appearance &amp; Educational Notices</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The small <strong>Educational information only</strong> notices below the navigation and at the
        top of analysis pages are reminders, not a requirement to read them on every visit. Select the
        <strong> ×</strong> on either notice to hide both expanded copies across the app. The choice is saved on
        this device, so they remain hidden after you return to the Dashboard or restart the application.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        To show them again, go to <strong>Settings → Appearance</strong> and check
        <strong> Show educational notice boxes</strong>. This does not change the separate first-launch
        acknowledgement, which remains a one-time confirmation. When the expanded notices are hidden, pages
        that display grades or signals retain a small gray footer: <strong>For informational purposes only. Not financial advice.</strong>
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Market Data Provider: Tiingo + Yahoo</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Yahoo Finance remains the default market-data provider. If you have your own Tiingo account,
        the <strong>Market Data Provider</strong> card lets the app prefer Tiingo for supported non-option
        price history, dividends, and stock splits while retaining Yahoo as an automatic fallback.
      </p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li>Open <strong>Settings → Market Data Provider</strong>.</li>
        <li>Enter your Tiingo API key and optionally choose <strong>Test key</strong> to validate it with Tiingo.</li>
        <li>Check <strong>Use Tiingo when available</strong>.</li>
        <li>Select <strong>Save provider</strong>. Testing a key alone does not activate Tiingo; saving the checked provider does.</li>
      </ol>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li><strong>Activation safeguard</strong> — Tiingo is used only when the checkbox is saved and the stored key has passed validation. A saved key by itself does not turn Tiingo on.</li>
        <li><strong>Hybrid fallback</strong> — If Tiingo cannot supply a symbol or field, the account reaches a plan limit, or a request fails, the app asks Yahoo for that specific data instead of leaving the screen blank. The active-provider card shows session fallback count and the latest reason.</li>
        <li><strong>Turning it off</strong> — Clear <strong>Use Tiingo when available</strong> and save. Non-option market-data requests return directly to Yahoo; you may keep the masked key for later or remove it completely with <strong>Remove Tiingo key</strong>.</li>
        <li><strong>Options are not switched</strong> — Tiingo does not provide the option chains used by this app. They come from Yahoo.</li>
        <li><strong>CEF and specialist sources</strong> — CEF Connect, SEC filings, issuer holdings, and other specialist sources do not change. Tiingo can provide the market history for supported CEFs; Yahoo fills any unsupported market-data gap.</li>
        <li><strong>Paid-plan expectations</strong> — A paid Tiingo plan should reduce quota- and entitlement-driven fallbacks for ordinary supported price-history requests. Yahoo can still be needed for unsupported symbols, indices, richer metadata, or non-entitled fundamental fields.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Your key is stored only in the local application database, is masked in Settings, and is never returned by the app's API. The key is sent to Tiingo only to authenticate the Tiingo requests you chose to make. Use <strong>Remove Tiingo key</strong> whenever you want to delete the local copy.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Alpha Vantage Analyst Estimates (API Key)</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Optional. Yahoo supplies analyst earnings and revenue estimates on the Fundamentals tab. If you save your own
        Alpha Vantage key, the app asks Alpha Vantage when Yahoo has no earnings estimate for a stock, and labels those numbers.
      </p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li>Get a free key at <a href="https://www.alphavantage.co/support/#api-key" target="_blank" rel="noreferrer">alphavantage.co/support</a>, or see the <a href="https://www.alphavantage.co/premium/" target="_blank" rel="noreferrer">paid plans</a>. The free key is enough for most people.</li>
        <li>Open <strong>Settings → Alpha Vantage Analyst Estimates</strong> and paste it in.</li>
        <li>If you pay for a plan, check <strong>This key has a paid plan</strong>.</li>
        <li>Select <strong>Save Alpha Vantage settings</strong>. The app checks the key before saving it.</li>
      </ol>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li><strong>Daily limit</strong> — A free key allows 25 requests a day. The app counts them, asks at most once a day per stock, and stops at the limit. Paid plans are not held to 25. The card and <strong>Data health</strong> show how many are used.</li>
        <li><strong>Personal use</strong> — Alpha Vantage licenses keys for personal, non-commercial use unless you arrange otherwise, so this app does not include a shared key.</li>
        <li><strong>US-listed companies</strong> — Funds, indexes and foreign listings are not looked up.</li>
        <li><strong>Your key</strong> — It is stored only in the local application database, masked in Settings and sent only to Alpha Vantage. <strong>Remove Alpha Vantage key</strong> deletes it.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>FRED Economic Data (API Key)</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        FRED (Federal Reserve Economic Data, from the Federal Reserve Bank of St. Louis) supplies the economic
        series behind several Macro Regime Dashboard features. FRED requires every user of an application to use
        their own API key, so this app does not include a shared key. The key is free.
      </p>
      <p style={{ marginBottom: '0.5rem' }}><strong>Get a key</strong></p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li>
          Go to{' '}
          <a href="https://fredaccount.stlouisfed.org/apikeys" target="_blank" rel="noreferrer">fredaccount.stlouisfed.org/apikeys</a>{' '}
          (the link is also on the Settings card).
        </li>
        <li>Create a free FRED account, or sign in to an existing one.</li>
        <li>Choose <strong>Request API Key</strong>, give a short description of how you will use it (for example, personal portfolio analysis), and accept FRED&apos;s terms.</li>
        <li>Copy the key FRED shows you. It is a 32-character string of lowercase letters and numbers.</li>
      </ol>
      <p style={{ marginBottom: '0.5rem' }}><strong>Add it to the app</strong></p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li>Open <strong>Settings → FRED Economic Data</strong>.</li>
        <li>Paste the key into <strong>Your FRED API key</strong>.</li>
        <li>Optionally choose <strong>Test key</strong>. The app asks FRED for one data point; a green message means FRED accepted the key. Testing does not save it.</li>
        <li>Choose <strong>Save FRED key</strong>. The key is checked with FRED again and saved only if FRED accepts it, so an invalid or mistyped key is never stored.</li>
      </ol>
      <div style={{ marginTop: '1rem', marginBottom: '1rem' }}>
        <img
          src="./help-screenshots/settings/fred-economic-data.png"
          alt="FRED Economic Data card in Settings with the link to get a free key, the Your FRED API key box, and the Test key and Save FRED key buttons"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
        <p style={{ fontSize: '0.9rem', color: 'var(--text-dim-2)', marginTop: '0.5rem' }}>
          The FRED Economic Data card before a key is saved. After you save one, the box shows a masked version of it and a Remove FRED key button appears.
        </p>
      </div>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li><strong>Saved key</strong> — Once saved, the box shows a masked version of the key and the note <em>A validated key is saved on this device</em>. Leave the box blank to keep it; paste a new key and save to replace it.</li>
        <li><strong>Remove FRED key</strong> — Deletes the key from this device. FRED-backed features stop until another validated key is saved.</li>
        <li><strong>Privacy</strong> — The key is stored only in this device&apos;s local application database, is never returned by the app&apos;s API, and is sent only to FRED to authenticate the requests this app makes.</li>
        <li><strong>If the key is rejected</strong> — The message shows FRED&apos;s reason. Check that the whole key was copied with no extra spaces, and that your internet connection can reach FRED.</li>
      </ul>
      <p style={{ marginBottom: '0.5rem' }}><strong>What needs the key</strong></p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li><strong>Macro Regime Dashboard</strong> — FRED economic indicators, FRED-based regime adjustments, and the Economic Data Map.</li>
        <li><strong>Risk Consensus</strong> — the economic-data (App regime) vote, the FRED indicators, and liquidity readings.</li>
        <li><strong>Macro Pulse</strong> — the regime panel, the jobless-claims and inflation inputs of the weekly cross-check, and the rates (yield curve) section.</li>
        <li><strong>Liquidity</strong> — the Fed net-liquidity, bank-reserve, and SOFR minus IORB charts.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Without a key these features show as unavailable, and the rest of the app works normally: market-price
        views from Yahoo Finance or Tiingo still load, and a vote with no FRED data is simply left out of the Risk
        Consensus average.
      </p>
      <p style={{ marginBottom: '0.75rem', fontSize: '0.85rem', color: 'var(--text-dim)' }}>
        This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.{' '}
        Review the <a href="https://fred.stlouisfed.org/docs/api/terms_of_use.html" target="_blank" rel="noreferrer">FRED API Terms of Use</a>.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Desktop Notifications</h3>
      <p>In the installed Windows app, choose <strong>Warnings Only</strong>, <strong>Warnings and Information</strong>, or <strong>Off</strong>. The app checks the selected portfolio&apos;s Action Center about every 15 minutes and announces new qualifying alerts once. Click an alert to open Action Center. Use <strong>Send a Test Notification</strong> to check whether Windows is showing them.</p>
      <HelpScreenshot src="./help-screenshots/settings/desktop-notifications.png" alt="Desktop Notifications settings showing the alert levels and Send a Test Notification button" caption="Windows desktop notification settings." />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Price Data Freshness</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Always Fetch Live</strong> asks the active provider whenever a screen needs the same price window.
        <strong> Reuse Recent Prices</strong> reuses an identical recent result for the selected number of minutes,
        reducing both Tiingo requests and Yahoo fallback requests at the cost of a potentially older displayed price.
        Clearing the price cache forces the next request to use the active provider again.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Grading &amp; Signal Formulas</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        This card exposes every number behind the portfolio and holding risk grades, the stock checklist score,
        the ETF / CEF / option-income final verdicts, and the Technical Readings vote. Each input sits in
        its own tile; open <strong>What this input changes</strong> beneath it for a definition, where the value is used,
        and what raising or lowering it does. A <strong>Screenshot guide</strong> at the top of the card shows every group
        in screen order — click an image to open it full size.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Portfolio and holding risk-grade weights</strong> — relative weights for Ulcer Index, Calmar, Omega, Sortino, Sharpe, max drawdown, and downside capture; the portfolio grade adds Capture Ratio, Diversification (effective holdings), Diversification Ratio (correlation benefit), and NAV Health.</li>
        <li><strong>Risk-metric scoring bands</strong> — the Excellent / Good / Fair / Poor boundaries (100 / 80 / 60 / 40 points) for each metric, split into higher-is-better and lower-is-better groups.</li>
        <li><strong>Letter-grade cutoffs</strong> — the minimum 0–100 score for A+ through D−; anything below D− is F. These change only the letter, not the numeric score.</li>
        <li><strong>ETF, CEF, and option-income final grade bands</strong> — composite score and maximum failed criteria for Strong reading and Partial reading. Per-criterion thresholds stay on each evaluator's cards.</li>
        <li><strong>Stock checklist</strong> — the fundamental/technical blend, criterion-group weights, sector-relative benchmark bands and their point values, technical thresholds (trend, RSI, stochastic, OBV), 52-week range bands, badge colors, and the Strong reading / Favorable reading / Mixed reading cutoffs.</li>
        <li><strong>Technical Readings</strong> — AO, RSI, SMA, and NAV thresholds, the vote share required for an Overall Bullish or Bearish reading, and each vote's relative weight.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Weights are relative: a weight of 2 counts twice as much as a weight of 1, 0 excludes the item, and the
        available weights are normalized so they never need to total 100. Nothing changes until you click
        <strong> Save grading formulas</strong>. Saving checks that bands are in order (for example, letter cutoffs descend,
        RSI Bullish is below RSI Bearish, Strong reading is above Favorable reading) and that each weight group has at least one non-zero weight;
        if anything overlaps, nothing is saved and an error appears. Formulas are stored on this device.
        <strong> Reset formulas to defaults</strong> restores the application values.
      </p>
      <div style={{ marginTop: '1rem', marginBottom: '1rem' }}>
        <img
          src="./help-screenshots/settings/grading-risk-weights.png"
          alt="Grading and Signal Formulas card showing holding risk-grade weights, each with a What this input changes link"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
        <p style={{ fontSize: '0.9rem', color: 'var(--text-dim-2)', marginTop: '0.5rem' }}>
          Each formula input sits in a labeled tile with its own expandable explanation.
        </p>
      </div>
      <div style={{ marginTop: '1rem', marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/settings/grading-signal-dashboard-2.png"
          alt="Signal Dashboard vote weights with one explanation expanded, followed by the Save grading formulas and Reset formulas to defaults buttons"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
        <p style={{ fontSize: '0.9rem', color: 'var(--text-dim-2)', marginTop: '0.5rem' }}>
          An expanded explanation, and the Save and Reset buttons at the bottom of the card.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Display Currency &amp; Exchange Rate</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        USD is the source currency stored in the database. Selecting CAD converts money displays using the cached USD/CAD rate.
        The rate panel shows its source, market date, last update time, and whether the value came from the persistent cache.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Refresh Live Rate</strong> bypasses the six-hour cache and requests the latest Yahoo Finance close.</li>
        <li><strong>Manual override</strong> replaces the effective display/export rate while retaining the latest live rate for comparison.</li>
        <li><strong>Use Live Rate</strong> clears the override and immediately returns to the cached live rate.</li>
        <li>If the live request fails, the app continues with the last saved rate and marks it stale.</li>
      </ul>
      <div style={{ marginTop: '1rem', marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/settings/display-currency-exchange-rate.png"
          alt="Display Currency settings showing USD and CAD selection, the live exchange rate, refresh control, rate dates, and manual override"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
        <p style={{ fontSize: '0.9rem', color: 'var(--text-dim-2)', marginTop: '0.5rem' }}>
          The Display Currency panel shows the active USD/CAD rate and its source, lets you refresh the live rate, and supports a manual rate override when needed.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Data Overview</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Shows three counts for the currently selected portfolio: number of <strong>Holdings</strong>,
        <strong> Dividend Records</strong>, and <strong>Income Tracking</strong> rows.
        Use this to confirm a successful import or to check whether a portfolio has data before clearing it.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Single-Stock ETFs</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Single-stock ETFs are leveraged or inverse products tied to a single underlying stock
        (e.g. NVDL, TSLL, MSFO). The Portfolio Builder optimizer suppresses increase-weight results for
        these tickers in <em>Optimize Returns</em> and <em>Balanced</em> modes unless the income
        slider is at 100%. They are still allowed when optimizing for income.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Built-in list</strong> — a pre-loaded set of known single-stock ETFs. These are read-only.</li>
        <li><strong>Your additions</strong> — tickers you've added yourself. Click the <strong>&times;</strong> next to any ticker to remove it.</li>
        <li><strong>Add tickers</strong> — type one or more ticker symbols (comma- or space-separated) into the input box and click <strong>Add</strong> or press Enter.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Clear All Data</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Permanently deletes holdings, the transaction ledger, dividends, income tracking, and payout
        data for the currently selected portfolio — the same scope as <strong>Clear</strong> on the
        Portfolios page. Option trades, the DRIP contribution schedule, NAV history, and saved plans
        are kept. Use this to start fresh before a clean reimport.
      </p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Click <strong>"Clear All Data"</strong>.</li>
        <li>A confirmation prompt appears. Click <strong>"Yes, Delete Everything"</strong> to proceed or <strong>Cancel</strong> to abort.</li>
      </ol>
      <div className="alert alert-info" style={{ marginTop: '1rem' }}>
        <strong>Tip:</strong> Export your portfolio first (Admin → Export) before clearing, so you have a backup
        you can reimport if needed.
      </div>
    </div>
  )
}

export function ETFProviderUpdateHelp() {
  return (
    <div>
      <h2>ETF Provider Update</h2>
      <p style={{ marginBottom: '1rem' }}>
        ETF Provider Update refreshes fund-level metadata (total assets, number of funds, average expense ratio)
        for a selected ETF provider by pulling the latest data from StockAnalysis.com.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Select a provider from the dropdown (e.g. YieldMax, NEOS, Global X).</li>
        <li>Review the current summary cards showing provider name, fund count, total assets, and average expense ratio.</li>
        <li>Click <strong>Update Provider</strong> to fetch the latest data. A confirmation message shows how many funds were updated or inserted.</li>
      </ul>

      <p style={{ marginBottom: '0.75rem' }}>
        Updated provider data is used by the ETF Comparer and Security Research pages for expected yield calculations
        and distribution source attribution.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Examples</h3>
      <p style={{ marginBottom: '1rem' }}>
        Here are some examples of the ETF Provider Update screen with different ETF providers:
      </p>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <p style={{ fontSize: '0.9rem', color: 'var(--text-dim-2)', marginBottom: '0.5rem', fontStyle: 'italic' }}>BlackRock provider showing 484 funds with $4.3T in assets</p>
        <img src="./help-screenshots/etf-provider-update/blackrock-example.jpg" alt="ETF Provider Update example showing BlackRock provider with fund metrics" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <p style={{ fontSize: '0.9rem', color: 'var(--text-dim-2)', marginBottom: '0.5rem', fontStyle: 'italic' }}>State Street provider showing 183 funds with $1.8T in assets</p>
        <img src="./help-screenshots/etf-provider-update/state-street-example.jpg" alt="ETF Provider Update example showing State Street provider with fund metrics" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <p style={{ fontSize: '0.9rem', color: 'var(--text-dim-2)', marginBottom: '0.5rem', fontStyle: 'italic' }}>Invesco provider showing 238 funds with $871B in assets</p>
        <img src="./help-screenshots/etf-provider-update/invesco-example.jpg" alt="ETF Provider Update example showing Invesco provider with fund metrics" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>
    </div>
  )
}

export function RealizedGainRepairHelp() {
  return (
    <div>
      <h2>Realized Gain Repair &amp; Missing Cost Basis</h2>
      <p style={{ marginBottom: '1rem' }}>
        This is a one-time cleanup for portfolios imported before the cost-basis fix, plus an
        ongoing way to supply cost information the app cannot work out on its own. It corrects
        the realized gain or loss recorded against past <strong>sales</strong>. It does not
        change what you own, what you paid for what you still hold, or any price.
      </p>

      <div className="alert alert-warning" style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
        <strong>Expect your reported realized gains to go down.</strong> The old figures were
        too high. Some sales come back with a smaller, correct gain; others end up with no gain
        at all, because the information needed to calculate one does not exist in your data.
        That is the correct result — see <em>Why some sales end up blank</em> below.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>What This Fixes</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A capital gain is the sale proceeds minus what the shares cost you. When the app could
        not establish what shares cost, it used <strong>zero</strong> — which turned the entire
        proceeds of the sale into profit. A position sold for $9,761 reported $9,761 of gain
        even if it lost money.
      </p>
      <p style={{ marginBottom: '0.5rem' }}>Three situations produced that, and all three are corrected:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Shares transferred in from another broker.</strong> A broker's activity export
          records an incoming transfer with no price, which is indistinguishable from shares that
          genuinely cost nothing. These now use the cost carried over with the position.
        </li>
        <li>
          <strong>Sales after a transfer out.</strong> Moving shares to another broker empties
          the record of what remained, so every later sale had nothing to cost against.
        </li>
        <li>
          <strong>Cash sweep and money market funds.</strong> Cash arrives in them by routes the
          activity export never files as a purchase, so the history shows far more shares sold
          than bought. A position where every recorded purchase happened at one price now uses
          that price, which is why a $1.00 sweep fund correctly reports no gain.
        </li>
      </ul>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
        <strong>Do I need to do this?</strong> Open <strong>Action Center</strong>. If a
        <strong> Recalculate realized gains</strong> item appears, sales in your data are still
        reporting their whole proceeds as profit. The item disappears once the recalculation has
        run. You can also check at any time from the Import page — see below.
      </div>

      <HelpScreenshot
        src="./help-screenshots/realized-gain-repair/action-center-item.png"
        alt="Action Center item reading Recalculate realized gains, with the count of affected sales and the tickers involved"
        caption="The Action Center raises the problem without you having to look for it, and the item clears itself once the recalculation has run."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Step 1 — Run the Recalculation</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Go to <strong>Import</strong> and find the <strong>Realized Gain Repair</strong> panel
        near the bottom of the page, just above Database Backups.
      </p>

      <HelpScreenshot
        src="./help-screenshots/realized-gain-repair/repair-panel.png"
        alt="Realized Gain Repair panel on the Import page with Check for Problems and Recalculate Realized Gains buttons and a findings summary"
        caption="Check for Problems changes nothing — it reports how many sales are affected, the amount involved, and which tickers, so you can see the scale before deciding."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Check for Problems</strong> — read-only. It reports how many sales are
          reporting their entire proceeds as profit, the dollar amount involved, and which
          tickers. Nothing is changed. If it says nothing looks outstanding, you are done.
        </li>
        <li>
          <strong>Recalculate Realized Gains</strong> — rebuilds the gain or loss on every past
          sale from your transaction history. It asks for confirmation first and takes a
          database backup before it writes anything.
        </li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Afterwards the panel reports what actually changed: how many sales were corrected, how
        much in proceeds that represented, how many now show no gain, and the name of the backup
        it saved. If a backup could not be written, it says so rather than staying silent.
      </p>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
        <strong>No input is required for this step</strong>, and it is safe to run more than
        once — it recalculates from your existing transactions and produces the same answer every
        time. Shares, prices, holdings, and specific-lot assignments are never touched; only the
        recorded gain on each sale is rewritten.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Why Some Sales End Up Blank</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A sale can only be costed against a purchase. Where a purchase was never imported, no
        cost exists to use, and the app now reports <strong>no gain</strong> rather than
        inventing one. Those sales are excluded from the totals on the Annual Tax Report instead
        of counting the whole proceeds as profit, and the report tells you how many lots and how
        much in proceeds are affected.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        This is common if you have been investing longer than the history your broker lets you
        export. A position can easily show 200 shares sold against 80 shares bought — the other
        120 were bought before the exported window begins. Step 2 is how you fill that in.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Step 2 — Supply the Missing Cost (What Input Is Needed)</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        After the recalculation, the Import panel lists every position that still needs
        attention. <strong>Click a ticker there to open it</strong> — most of these positions are
        closed, so they no longer appear on the Holdings table and this link is the way in. You
        can also open any position from <strong>Manage Holdings</strong> using its
        <strong> Txn</strong> button.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The transaction window shows a panel explaining what that position needs. There are two
        cases, and they need different information from you.
      </p>

      <HelpScreenshot
        src="./help-screenshots/realized-gain-repair/basis-gap-panel.png"
        alt="Cost basis panel in the transaction window showing the affected account, a Set cost button for a transferred-in purchase, and a Record opening lot button for the share shortfall"
        caption="Both cases on one position: a transferred-in purchase that needs a price, and a shortfall of shares with no purchase behind them. The account that owns the gap is named above them."
      />

      <h4 style={{ marginBottom: '0.4rem' }}>Case A — A transferred-in purchase with no price</h4>
      <p style={{ marginBottom: '0.5rem' }}>
        The panel offers a <strong>Set cost</strong> button naming the share count and date.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>What you must supply:</strong> <em>Price Per Share</em> — what those shares originally cost at the delivering broker.</li>
        <li><strong>Where to find it:</strong> your old broker's statement or 1099-B for that position. If your statement gives a total cost, divide it by the share count shown on the button.</li>
        <li><strong>Optional but recommended:</strong> <em>Originally Acquired</em> — the date the shares were first bought. A transfer's date is when they arrived at the new broker, but the holding period for long-term versus short-term carries over from the original purchase. Leave it blank and the transfer date is used.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Save, and every sale that drew on those shares recalculates immediately.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Case B — More shares sold than were ever bought</h4>
      <p style={{ marginBottom: '0.5rem' }}>
        There is no purchase to correct here, because the purchase was never imported. The panel
        shows the arithmetic — shares bought against shares sold and transferred out — and the
        resulting shortfall. You have two ways to resolve it:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li>
          <strong>Import the missing history</strong> (preferred when you can get it). Request a
          longer transaction history from your broker and import it on the Import page. Real
          purchase records give exact per-lot costs.
        </li>
        <li>
          <strong>Record an opening lot</strong> when the history is not available. The
          <strong> Record opening lot</strong> button pre-fills a purchase for the exact shortfall,
          dated the day before your earliest record for that position.
          <br />
          <strong>What you must supply:</strong> <em>Price Per Share</em> — your best estimate of
          the average cost of those shares. Everything else is filled in for you, and the note
          marks the row as an opening lot so you can find it later.
        </li>
      </ul>
      <div className="alert alert-warning" style={{ marginTop: '0.5rem', marginBottom: '1.25rem' }}>
        <strong>An estimated opening lot produces an estimated gain.</strong> It is far closer to
        the truth than treating the shares as free, but do not file taxes from a figure you
        estimated. Use your broker's 1099-B as the authority for tax reporting.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>One Account at a Time</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A position's transactions can span several linked accounts, but a change you make applies
        to <strong>one</strong> account. The panel therefore groups what it finds by account and
        names the owner of each gap.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>If a gap belongs to the account you have selected, the buttons appear and work.</li>
        <li>
          If it belongs to another account, the panel says <em>&ldquo;switch to this account to
          make changes&rdquo;</em> instead of offering a button. Change the account in the
          selector at the top of the screen and reopen the position.
        </li>
      </ul>
      <div className="alert alert-info" style={{ marginTop: '0.5rem', marginBottom: '1.25rem' }}>
        <strong>Why this matters:</strong> an opening lot recorded against the wrong account is
        accepted but has no effect — it joins a different account's records, where the sales you
        are trying to fix never look for it. Following the account label avoids that.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Where the Corrected Numbers Appear</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Annual Tax Report</strong> — short- and long-term totals, with unpriced lots flagged and excluded rather than counted as profit.</li>
        <li><strong>Gains &amp; Losses</strong> — the Realized tab.</li>
        <li><strong>Total Return</strong> — the Realized and Combined position views.</li>
        <li><strong>Manage Holdings</strong> — the Realized G/L column on each transaction.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>If Something Looks Wrong</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Undo everything:</strong> restore the backup taken before the recalculation, from Database Backups on the Import page.</li>
        <li><strong>A sale still shows no gain:</strong> that position still has a shortfall. Reopen it and check the panel — it names what is missing.</li>
        <li><strong>Nothing changed after recording an opening lot:</strong> it most likely went to the wrong account. Check the account named in the panel.</li>
        <li><strong>A transfer out shows no gain:</strong> that is correct. Moving shares between your own accounts is not a sale and realizes nothing.</li>
        <li><strong>A sale really did have no cost</strong> (a spinoff, or a fully written-off position): leave it. On the Action Center you can mark the item done and it will not return.</li>
      </ul>
    </div>
  )
}
