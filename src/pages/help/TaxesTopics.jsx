

export function AnnualTaxReportHelp() {
  return (
    <div>
      <h2>Annual Tax Report</h2>
      <p style={{ marginBottom: '1rem' }}>
        The <strong>Annual Tax Report</strong> rolls your dividend payments and sell transactions
        into an estimate of taxable activity for a single calendar year. It breaks dividends into
        qualified, ordinary, and return-of-capital buckets, and realized gains into short-term vs.
        long-term lots — presented as previews of IRS Form 1099-DIV and Form 8949. Use it to
        cross-check your broker's 1099 before filing, or to plan sales and dividend timing during
        the year.
      </p>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        <strong>Estimates only.</strong> This is a planning tool, not tax advice. Wash-sale rules
        are not applied. The 60-day qualified-dividend holding test is not enforced. ROC amounts
        come from manual overrides only. Verify every figure against your broker's 1099-DIV and
        1099-B before filing.
      </div>

      <h3 style={{ marginBottom: '0.5rem' }}>Tax-advantaged accounts</h3>
      <p style={{ marginBottom: '1rem' }}>
        If the active portfolio is flagged as a tax-advantaged account (IRA, Roth IRA, 401(k),
        HSA, or 529), the report is suppressed — dividends and gains inside those accounts are not
        reportable in the year they occur. Switch to a taxable account or the <strong>Owner</strong>{' '}
        view to see reportable activity.
      </p>

      <h3 style={{ marginBottom: '0.5rem' }}>Page layout</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        At the top, select a <strong>Tax Year</strong> from the dropdown (populated automatically
        from years that have dividend or sell data). Below the year picker, a summary strip shows
        eight headline numbers at a glance:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Qualified Dividends / Ordinary Dividends / Return of Capital / Total Dividends</strong> — dividend breakdown for the year.</li>
        <li><strong>Short-Term G/L / Long-Term G/L / Total Realized G/L</strong> — net gain or loss from sales, colored green/red.</li>
        <li><strong>Lots Sold</strong> — number of individual tax lots closed during the year.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/tax-report/tax-report-summary-form-previews.jpg" alt="Annual Tax Report summary cards and Form 1099-DIV and Form 8949 previews" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ marginBottom: '0.5rem' }}>Tabs</h3>

      <p><strong>Form Previews</strong></p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Form 1099-DIV preview</strong> — Box 1a (Total Ordinary Dividends, which
            includes both ordinary and qualified), Box 1b (Qualified Dividends subset), and Box 3
            (Nondividend Distributions / Return of Capital).</li>
        <li><strong>Form 8949 preview</strong> — Short-term and long-term rows showing total
            proceeds, cost basis, and net gain or loss. Long-term = held more than 365 days; cost
            basis comes from explicit lot allocations on each sell, falling back to FIFO.</li>
      </ul>

      <p><strong>Dividends</strong></p>
      <p style={{ marginBottom: '0.5rem' }}>
        One row per ticker with dividend activity in the selected year. Columns: Ticker, Treatment,
        Total Dividends YTD for the current year (or Total Dividends for the selected closed year),
        Qualified amount, Ordinary amount, ROC amount, and payment Count. Rows are sortable by
        clicking any column header. A <strong>★</strong> next to the treatment label means a manual
        override is in effect for that ticker and year.
      </p>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/tax-report/tax-report-dividends-overrides.jpg" alt="Annual Tax Report Dividends tab with per-ticker tax treatment overrides" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <p><strong>Realized Lots</strong></p>
      <p style={{ marginBottom: '1rem' }}>
        One row per closed lot with: Ticker, Sell Date, Buy Date (shown as <em>unmatched</em> if
        no BUY was found), Shares, Buy Price, Sell Price, Cost, Proceeds, Gain/Loss (colored
        green/red), holding Days, and Term badge (Long-Term or Short-Term).
      </p>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/tax-report/tax-report-realized-lots.jpg" alt="Annual Tax Report Realized Lots tab with closed tax lots and gain or loss detail" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>Where the numbers come from</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>Dividend totals</strong> — sum of all dividend_payment rows whose payment date
            falls in the selected year, grouped by ticker.</li>
        <li><strong>Realized gains</strong> — SELL transactions in the selected year, matched to
            BUY lots. Sells with explicit lot allocations use those; all others fall back to FIFO
            across BUY rows on or before the sell date.</li>
        <li><strong>Short-term vs. long-term</strong> — holding period of more than 365 days
            qualifies a lot as long-term.</li>
      </ul>

      <h3 style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>Tax-treatment defaults</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Each ticker is assigned a default treatment based on its asset classification:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>Qualified</strong> — common stocks, broad ETFs, ADRs, and the app's standard
            pillar categories (Anchors, Boosters, Growth, Juicers, Hedged Anchor, Gold/Silver).</li>
        <li><strong>Ordinary</strong> — REITs, BDCs, CEFs, MLPs, and preferred shares.</li>
      </ul>

      <h3 style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>Per-ticker overrides (custom split)</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        On the <strong>Dividends</strong> tab, each row has an inline split editor with a
        <strong> T</strong> total-dividend field and three dollar amount fields:{' '}
        <strong>Q</strong> (Qualified), <strong>O</strong> (Ordinary), and{' '}
        <strong>ROC</strong> (Return of Capital). The <strong>T</strong> field is locked by default;
        check the box next to it to enable edits when your broker statement total differs from the
        app's imported total. As you type amounts, the percent split is calculated automatically.
        Click <strong>Save</strong> (or press Enter) to apply the override; the row will show a ★.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li>Edit <strong>T</strong> only when the broker tax statement total differs from the app's imported dividend total.</li>
        <li>Enter any two of Q, O, and ROC; the remaining box fills with the amount needed to match T.</li>
        <li>The remaining box is based on the two most recently edited amount boxes, so you can change any field and the other one will rebalance.</li>
        <li>Example: if <strong>T</strong> is 1,645.33 and you enter O = 760.90 and ROC = 300.00, Q fills as 584.43.</li>
        <li>Turn on the <strong>%</strong> checkbox only when you need to manually adjust the calculated percentage fields.</li>
        <li>The dollar amounts must add up to T; Save is blocked if the amounts are short or over.</li>
        <li>Click <strong>Default</strong> to clear the override and revert to the asset-class rule.</li>
      </ul>
      <p style={{ marginTop: '0.5rem' }}>
        Overrides are stored per-ticker, per-year — changing 2024 does not affect 2023. There is
        no automatic ROC inference; ROC must come from a manual override, typically driven by Box 3
        of your actual 1099-DIV.
      </p>

      <h3 style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>Exports</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Four CSV downloads appear next to the year selector when data is available:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>1099-DIV CSV</strong> — Box 1a, 1b, and 3 totals for the selected year.</li>
        <li><strong>Form 8949 CSV</strong> — one row per realized lot, in IRS Form 8949 column order (description, dates, proceeds, cost, gain/loss, term).</li>
        <li><strong>Dividends CSV</strong> — per-ticker breakdown showing qualified, ordinary, ROC, and total amounts.</li>
        <li><strong>Realized Lots CSV</strong> — full per-lot detail including holding days and short/long-term classification.</li>
      </ul>

      <h3 style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>What's not included</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li>Wash-sale adjustments.</li>
        <li>The 60-day qualified-dividend holding-period test.</li>
        <li>Foreign tax credits and foreign withholding (Form 1116).</li>
        <li>Section 199A REIT dividends (Box 5 of 1099-DIV).</li>
        <li>State income taxes.</li>
        <li>Automatic ROC inference — NAV erosion overrides on the NAV Erosion page do not flow into the tax report.</li>
      </ul>
    </div>
  )
}

export function TaxLossHarvestHelp() {
  return (
    <div>
      <h2>Tax-Loss Harvest</h2>
      <p style={{ marginBottom: '1rem' }}>
        The <strong>Tax-Loss Harvest</strong> page scans every open BUY lot in your portfolio
        for unrealized losses you can realize to offset capital gains and reduce taxable income.
        Each lot is evaluated individually — so if you bought the same ticker across multiple
        dates you can harvest the losing lots while holding the profitable ones.
      </p>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        <strong>Estimates only.</strong> Wash-sale rules, cross-account household treatments,
        and "substantially identical" determinations can be complex. This tool surfaces
        candidates for review — confirm any harvest with a tax professional before trading.
      </div>

      <h3 style={{ marginBottom: '0.5rem' }}>Summary cards</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Harvestable Loss</strong> — Total unrealized loss across all wash-sale-clear candidate lots. Candidate count shown below.</li>
        <li><strong>YTD Realized</strong> — Gains and losses already booked this calendar year from SELL transactions.</li>
        <li><strong>Net After Harvest</strong> — YTD Realized plus Harvestable Loss. Shows whether harvesting would flip you to a net loss for the year.</li>
        <li><strong>Est. Tax Saved</strong> — Loss × (short-term or long-term rate + state rate), summed across clear candidates. Rates are set in <strong>Settings → Tax-Loss Harvesting Rates</strong>.</li>
        <li><strong>Blocked by Wash Sale</strong> — Loss amount in lots that are currently blocked. These will become harvestable once the 30-day window passes.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img
          src="./help-screenshots/Tax-loss/tax-loss-harvest-overview.jpg"
          alt="Tax-Loss Harvest page showing summary cards and candidate table with wash-sale status badges"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
      </div>

      <h3 style={{ marginBottom: '0.5rem' }}>Candidate table</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Each row is one BUY lot with an unrealized loss. Columns:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Ticker</strong> — The holding. Lots bought via DRIP reinvestment are tagged with a DRIP label.</li>
        <li><strong>Buy Date</strong> — The date that specific lot was purchased, which determines the holding period.</li>
        <li><strong>Account</strong> — Shown when the view spans more than one account: the account that holds the lot.</li>
        <li><strong>Shares</strong> — Open shares remaining in that lot after every earlier sale. Sales are matched to the lots they name when you picked specific lots, and otherwise oldest-first (FIFO), so a position you sold out of and later bought back only shows the shares bought since.</li>
        <li><strong>Cost/sh</strong> — Average cost per share including fees for this lot.</li>
        <li><strong>Current</strong> — Current market price from the most recent holdings refresh.</li>
        <li><strong>Unrealized $</strong> — The dollar loss at current price. Shown in red.</li>
        <li><strong>Term</strong> — <strong>ST</strong> (short-term, held ≤ 365 days) or <strong>LT</strong> (long-term, held &gt; 365 days). Determines which tax rate applies.</li>
        <li><strong>Wash</strong> — <span style={{ color: 'var(--pos)' }}>Clear</span> means no conflicting buy in the last 30 days; <span style={{ color: 'var(--neg)' }}>Wash sale → date</span> means another buy of the same ticker occurred within the window and the harvest is blocked until that date. The purchase that created a lot never blocks that same lot.</li>
        <li><strong>Tax Saved</strong> — Estimated tax saved if this lot is harvested, using your configured marginal rates.</li>
        <li><strong>Plan button</strong> — Only enabled for Clear lots. Click to add the harvest to your plan.</li>
      </ul>

      <p style={{ marginBottom: '1rem' }}>
        Click any column heading to sort by it; click it again to reverse the order. Click any row to
        expand it. The expanded panel shows <strong>replacement candidate suggestions</strong> and, for
        blocked lots, the specific BUY transactions causing the wash-sale conflict, the account each was
        bought in, and the exact date the window clears.
      </p>

      <h3 style={{ marginBottom: '0.5rem' }}>By lot or by holding</h3>
      <p style={{ marginBottom: '1rem' }}>
        <strong>By lot</strong> lists every losing purchase lot on its own row. <strong>By holding</strong> adds
        a holding's losing lots into one row — total shares, share-weighted cost, total loss and tax saved —
        with the individual lots (sortable, each with its own Plan button) behind the arrow. A holding whose
        lots are partly long-term and partly short-term shows <strong>Mixed</strong>; one where only some
        lots are wash-sale blocked shows <strong>Partly blocked</strong>.
      </p>

      <h3 style={{ marginBottom: '0.5rem' }}>Replacement candidates</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Turn <strong>Show replacement candidates</strong> off to hide them. When on, candidates are drawn
        from your own categories and swap list, from scanner funds that share the holding's strategy,
        category or industry, and from the ETF issuer listings, then scored on:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>the same kind of security (fund, closed-end fund, stock, REIT, BDC, preferred);</li>
        <li>the same category, strategy, sector or industry;</li>
        <li>shared traits such as option income, covered calls or fixed income;</li>
        <li>how close the candidate's yield is to the holding's, and the same payout frequency.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        For a holding yielding 4% or more, a candidate must be an income fund itself or pay at least half
        that yield. Tickers you already hold and funds tracking the same index (substantially identical)
        are always excluded. The reasons under each ticker show what matched. Suggestions are a starting
        point for research, not recommendations.
      </p>

      <p style={{ marginBottom: '1rem' }}>
        Use the <strong>Hide wash-sale-blocked lots</strong> checkbox to filter the table to
        actionable candidates only. Your choices of view, replacements and filter are remembered.
      </p>

      <h3 style={{ marginBottom: '0.5rem' }}>Planned tab</h3>
      <p style={{ marginBottom: '1rem' }}>
        Harvests you've planned are listed here. Each planned harvest also surfaces as a
        <strong> Needs Review</strong> item in the <strong>Action Center</strong> so it stays
        visible until you act on it. After executing the trade in your brokerage, re-import
        your transactions — the lot will close and the candidate will disappear automatically.
        Use the <strong>Remove</strong> button to dismiss a plan without executing it.
      </p>

      <h3 style={{ marginBottom: '0.5rem' }}>Wash-sale rules</h3>
      <p style={{ marginBottom: '1rem' }}>
        The IRS disallows a loss if you buy the same (or substantially identical) security
        within 30 days before or after the sale. This page checks the 30-day window looking
        backward from today against all BUY transactions for that ticker across all accounts
        in scope — including DRIP reinvestments, which count as acquisitions. A buy in any
        account blocks the loss, not just the one holding the losing lot.
      </p>

      <h3 style={{ marginBottom: '0.5rem' }}>Setting your tax rates</h3>
      <p style={{ marginBottom: '1rem' }}>
        Go to <strong>Settings → Tax-Loss Harvesting Rates</strong> and enter your marginal
        short-term rate, long-term rate, and state rate as percentages (e.g. 32, 15, 5).
        The page defaults to 32% short-term and 15% long-term until you save your own rates.
      </p>
    </div>
  )
}

export function BlendedYieldHelp() {
  return (
    <div>
      <h2>Blended Yield Calculator</h2>
      <p style={{ marginBottom: '1rem' }}>
        The <strong>Blended Yield Calculator</strong> shows the true after-tax yield of your investment portfolio
        accounting for Federal and state progressive tax brackets. It calculates what you actually <em>keep</em> from
        each fund after taxes, then blends them weighted by allocation to show your portfolio's real income.
      </p>

      <h3 style={{ marginBottom: '0.5rem' }}>Key Concepts</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>After-Tax Yield (ATY)</strong> — The yield you actually receive after paying taxes. What you keep.</li>
        <li><strong>Tax-Equivalent Yield (TEY)</strong> — What a fully taxable bond would need to yield to give you the same after-tax income. Used to compare tax-exempt funds apples-to-apples.</li>
        <li><strong>Blended Yield</strong> — Your portfolio's weighted-average tax-equivalent yield across all holdings. The single best metric to compare different allocations.</li>
        <li><strong>Six Tax Classifications</strong> — Fully Taxable, Treasury (State Exempt), Fed Exempt (Muni), Fed+State Exempt, Return of Capital (ROC), and Qualified/LTCG.</li>
      </ul>

      <h3 style={{ marginBottom: '0.5rem' }}>How to Use</h3>

      <h4 style={{ marginBottom: '0.5rem' }}>Step 1: Set Tax Profile</h4>
      <p style={{ marginBottom: '1rem' }}>
        Select your state, filing status, taxable income, and total portfolio amount.
        The calculator displays your current Federal, State, Combined, and LTCG marginal tax rates.
      </p>

      <h4 style={{ marginBottom: '0.5rem' }}>Step 2: Add Funds</h4>
      <p style={{ marginBottom: '1rem' }}>
        Enter a ticker (e.g., SGOV, JEPI, MUB, TDAQ) and click <strong>Add Fund</strong>. The calculator looks up the fund
        in its built-in database of 100+ common income funds. If found, the name, yield, and tax type fill automatically.
        If not found, you'll be prompted to enter the yield manually (saves to your browser).
      </p>

      <h4 style={{ marginBottom: '0.5rem' }}>Step 3: Load Tickers From Your Portfolio</h4>
      <p style={{ marginBottom: '1rem' }}>
        Click <strong>From Portfolio</strong> to open a picker with your current holdings. Use search to narrow the list,
        check any combination of tickers, or use <strong>Select All</strong> and <strong>Deselect All</strong> to quickly
        choose the full portfolio or clear the selection. Click <strong>Add Tickers</strong> to add the selected holdings
        with their current values as allocations.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        You can still add tickers that are not in your portfolio with the manual ticker box. Portfolio-loaded tickers and
        manually added tickers can be mixed in the same blended-yield scenario.
      </p>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img
          src="./help-screenshots/blended-yield/04-portfolio-picker.png"
          alt="Blended Yield Calculator portfolio picker with search, Select All, Deselect All, and Add Tickers controls"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
      </div>

      <h4 style={{ marginBottom: '0.5rem' }}>Step 4: Configure Each Fund</h4>
      <p style={{ marginBottom: '1rem' }}>
        For each fund card, enter:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Distribution Yield %</strong> — Annual yield (verify current yield from your broker)</li>
        <li><strong>Tax Classification</strong> — The appropriate tax type for this fund</li>
        <li><strong>Allocation % or $</strong> — Your position size (one calculates the other)</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Results update in real-time: Annual/monthly income, After-Tax Yield (ATY), Tax-Equiv Yield (TEY), and effective tax rate.
      </p>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img
          src="./help-screenshots/blended-yield/01-portfolio-setup.jpg"
          alt="Blended Yield Calculator tax profile and fund cards"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
      </div>

      <h4 style={{ marginBottom: '0.5rem' }}>Step 5: Review Portfolio Summary</h4>
      <p style={{ marginBottom: '1rem' }}>
        The <strong>Portfolio Summary</strong> shows your blended yield (TEY), after-tax yield, annual and monthly income.
        A color-coded allocation bar shows fund weights. A detailed breakdown table lists every fund with yields,
        tax rates, allocations, and income contributions.
      </p>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img
          src="./help-screenshots/blended-yield/02-portfolio-summary.jpg"
          alt="Portfolio Summary results, allocation bar, and breakdown table"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
      </div>

      <h3 style={{ marginBottom: '0.5rem' }}>Customizing Tax Brackets</h3>
      <p style={{ marginBottom: '1rem' }}>
        Click <strong>Tax Bracket Settings</strong> to expand the editor. You can customize Federal, State, and LTCG brackets
        if tax rates change. Toggle between Single and Married Filing Jointly to edit brackets for different statuses.
        Edit thresholds and rates, add/remove bracket rows, and click <strong>Save Brackets</strong> to persist to your browser.
        Click <strong>Restore 2025 Defaults</strong> to reset to 2025 tax rates.
      </p>

      <p style={{ marginBottom: '1rem' }}>
        A "Custom" badge appears when custom brackets are saved. An "Unsaved" badge appears when you've made changes
        but haven't saved yet.
      </p>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img
          src="./help-screenshots/blended-yield/03-tax-bracket-settings.jpg"
          alt="Tax Bracket Settings editor with editable Federal, LTCG, California, Arizona, and Pennsylvania brackets"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
      </div>

      <h3 style={{ marginBottom: '0.5rem' }}>Built-in Fund Database</h3>
      <p style={{ marginBottom: '1rem' }}>
        The calculator includes 100+ common income funds: Covered-Call ETFs (JEPI, XYLD, QYLD, RYLD), YieldMax single-stock
        option funds (TSLY, NVDY, CONY, PLTY, etc.), CEFs (PDI, PTY, TRIN, ARCC), BDCs, municipal bonds, Treasuries, REITs, and growth ETFs.
      </p>

      <h3 style={{ marginBottom: '0.5rem' }}>Important Notes</h3>
      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        <strong>Yields are approximate.</strong> The built-in database has approximate yields as of early 2025.
        <strong> Always verify current yields from your broker or fund provider</strong> before relying on calculations.
        Update any yield manually in the card — it saves to your browser.
      </div>

      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>State-Specific Muni Funds</strong> — CA muni funds (CMF, NKX, VCV) auto-reclassify when you switch states.</li>
        <li><strong>Pennsylvania Special Rule</strong> — PA exempts all municipal bond interest from state tax, even national muni funds.</li>
        <li><strong>Not Financial Advice</strong> — This is a calculator only. Tax situations vary widely. Consult a tax professional for your specific situation.</li>
      </ul>

      <h3 style={{ marginBottom: '0.5rem' }}>Tips</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Compare Allocations:</strong> Adjust allocation % or $ in any card to test different portfolio mixes. Find the best after-tax income for your goals.</li>
        <li><strong>Verify Tax Classifications:</strong> Wrong tax type = wrong after-tax yield. Double-check corporate bonds (Fully Taxable), Treasuries (State Exempt), national munis (Fed Exempt), and option funds (ROC).</li>
        <li><strong>Load a Partial Portfolio:</strong> Use From Portfolio to select only the holdings you want to compare, or Select All to model the whole portfolio.</li>
        <li><strong>Save Custom Brackets Once:</strong> If rates change, edit and save custom brackets once. They persist until you click Restore 2025 Defaults.</li>
        <li><strong>Manual Fund Lookup:</strong> If a ticker doesn't auto-populate, search your broker for the current yield and enter it manually. It saves with a blue ★ badge for next time.</li>
      </ul>
    </div>
  )
}
