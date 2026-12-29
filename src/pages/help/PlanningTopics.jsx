import { HelpScreenshot } from './shared'

export function WhatIfHelp() {
  return <section>
    <h2>Portfolio What-If Sandbox</h2>
    <p>Under Analysis, open Planning &amp; Optimization and select Portfolio What-If Sandbox. Choose the portfolio first. Everything in the sandbox is hypothetical.</p>
    <ol>
      <li>Choose Sell % and enter a holding ticker. Use 100 for a complete sale. Add a row for each additional ticker.</li>
      <li>Use Buy USD to allocate cash. Leave yield blank to use holding or market data. An override applies only to the new purchase. Money left over stays in cash.</li>
      <li>Use Distributions to change reinvestment for the whole remaining position. Reinvestment only changes the mix between cash received and income reinvested.</li>
      <li>Set a cash reserve and stress assumptions. An extra category decline adds percentage points to the market decline. A 20% market decline plus 10 points means a 30% decline for that category.</li>
      <li>Compare portfolios to see income, quality coverage, concentration, stress loss and estimated shares. Funds without sufficient history are unscored.</li>
    </ol>
    <p>Save different names to keep multiple plans on this computer. Reload a plan and compare again to use current prices. No trades are placed or recorded.</p>
    <HelpScreenshot
      src="./help-screenshots/what-if/what-if.png"
      alt="Portfolio What-If Sandbox with a Sell % change, the cash cards, the stress assumptions and the current versus proposed portfolio comparison"
      caption="Selling a quarter of one holding. Privacy Mode hides the tickers and portfolio figures."
    />
  </section>
}

export function TradePreviewHelp() {
  return <div>
    <h2>How does my account change if I buy this?</h2>
    <p>Under Analysis → Planning &amp; Optimization, enter up to five symbols. For each purchase, enter new money, cash distributions already in your account, or both. Leave an unused field blank. Click Preview purchase to see the effect on your selected portfolio. Nothing is sold, saved or traded.</p>
    <p>Account value starts at the Dashboard’s Portfolio Value, including cash. Reinvesting distributions moves cash into shares and leaves account value unchanged. For example, $200 in new money and $300 in distributions buy $500 of shares and increase account value by $200. The preview assumes the distribution cash is already available.</p>
    <p><strong>My Rules.</strong> Every rule saved under Action Center → My Rules is checked against the portfolio now and after the purchase. <em>Would break</em> means the rule is within its limit today and would not be after buying. <em>Already broken</em> means it is over the limit either way, and <em>Would clear</em> means the purchase brings it back within the limit, for example by diluting a position that is too large. Snoozed rules are checked as if active; paused rules are not. Portfolio NAV erosion is not previewed. A new fund's ETF assets, CEF discount and latest payout cut are read the same way the Action Center reads them for funds you hold.</p>
    <p><strong>Portfolio impact.</strong> Value, annual and monthly income, yield, the largest position, top-five weight and the concentration index before and after. Automatic yields use your own income estimate for a symbol you already hold, or the Dividend Calculator's yield for a new one. Enter a yield override to test another payout rate.</p>
    <p><strong>Proposed purchases.</strong> Shares, income and the position's weight and share of income once bought, with notes when it adds to a holding, has closure risk or trades at a CEF discount or premium.</p>
    <p><strong>Sector and asset-class shift.</strong> How each sector's share of the whole portfolio moves, looking through funds to their holdings as Sector Exposure does. Symbols the app has no sector data for count as Unclassified.</p>
    <HelpScreenshot
      src="./help-screenshots/trade-preview/trade-preview.png"
      alt="How does my account change if I buy this? with one purchase entered and the portfolio impact, proposed purchase and sector shift results"
      caption="An example purchase of a public fund. Privacy Mode hides the portfolio figures."
    />
  </div>
}

export function ReplacementAnalyzerHelp() {
  return <div>
    <h2>Portfolio Replacement Analyzer</h2>
    <p>Under Analysis → Planning &amp; Optimization, choose a holding, the percentage to sell and up to five replacement symbols. Adding or removing a symbol resets the allocations to equal weights. Adjust them to total 100% and click Compare replacement.</p>
    <HelpScreenshot
      src="./help-screenshots/replacement-analyzer/replacement-analyzer.png"
      alt="Portfolio Replacement Analyzer replacing a whole position with one fund: the scenario form, the income change cards, the Portfolio impact table and Proposed purchases"
      caption="Replacing a whole position with one fund. Monthly expenses is an example figure; amounts, percentages and tickers are hidden with Privacy Mode. Below these tables, the page compares the sold position with its replacements and their underlying overlap."
    />
    <p>The comparison uses valued long holdings in the selected portfolio and assumes fractional shares at the displayed prices. Estimated realized gain uses a proportional share of the selected cost basis. No transactions are saved. Changing accounts or cost basis starts a new scenario.</p>
    <p>Use the yield override to test a different annual payout rate. Expenses start with normalized monthly expenses from Cash Flow. Coverage compares average gross monthly distributions to that amount, excluding outside income.</p>
    <p>Portfolio concentration is the sum of squared percentage weights. A single position scores 10,000. Historical returns and worst drawdown compare only the exchanged amount over shared dates. NAV payout coverage divides the change in published NAV plus distributions by distributions. A value below 100% means NAV declined over the period. Dashes indicate unavailable or inapplicable metrics.</p>
  </div>
}

export function PortfolioBuilderHelp() {
  return (
    <div>
      <h2>Portfolio Builder</h2>
      <p style={{ marginBottom: '1rem' }}>
        Portfolio Builder lets you create, name, and grade model portfolios without touching your real
        holdings. Build one from scratch, start from some or all of an account's current holdings, generate a
        strategy template, re-weight it toward a goal, and compare models side by side. Every model is graded
        with exactly the same formula as the <strong>Dashboard</strong> grade: the same calendar windows, the same
        scoring bands and weights from Settings › Grading, and the same rules for young or missing price
        histories. Copy your holdings, pick the Dashboard's period with SPY as the benchmark, and the Builder
        shows the Dashboard's grade.
      </p>

      <HelpScreenshot
        src="./help-screenshots/portfolio-builder/builder-overview.png"
        alt="Portfolio Builder with a six-fund model: starting balance, target yield, Re-weight goals, and the holdings table with fund names and yields"
        caption="A model portfolio: the sidebar of saved models and From my holdings…, the starting balance and target row, the Re-weight goals, and the holdings table with each fund's name and historical yield under its ticker."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>What's New</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Models from every account.</strong> The sidebar lists the models saved in every account, under
          each account&apos;s name, so you can open any of them whichever account is selected. The Dividend Calculator
          (<strong>From Builder</strong>) and Distributions (<strong>Test a Portfolio Builder model</strong>) list them the same way.</li>
        <li><strong>From my holdings…</strong> picks any of the selected account's holdings, at market value, to
          start a new model or add to the open one. It replaces <em>Copy my holdings</em>, which always took all of them.</li>
        <li><strong>Re-weight</strong> shifts the open model's weights toward a goal (best score, smallest drawdown,
          lowest beta, highest total return, or a balance of all four), and <strong>Original weights</strong> puts your
          amounts back.</li>
        <li><strong>Metric cards</strong> for total return, max drawdown, and beta head the report card and each
          portfolio in Compare.</li>
        <li><strong>Fund names and yield</strong> show under each ticker, with a new <strong>Yield %</strong> column.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Managing Portfolios</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Saved portfolios appear in the <strong>left sidebar</strong> with their holding count and total. Click one to open it; the Builder reopens the last one you used.</li>
        <li>The sidebar lists the models saved in <strong>every account</strong>. The selected account&apos;s models come first; when other accounts have models too, each group sits under its account&apos;s name. A model always stays saved in the account that built it, but any account can open, grade, edit, compare, export, or delete it, and the title line says <em>saved in …</em> when it belongs to another account. New portfolios, <strong>From my holdings…</strong>, imports, and <strong>Save As</strong> copies are saved in the selected account.</li>
        <li><strong>+ New Portfolio</strong> starts an empty model and asks for its starting balance. <strong>From my holdings…</strong> starts one from your real positions (see below). <strong>Import file…</strong> adds one from an Export Excel or Export CSV file, yours or one someone shared with you (see Exporting and Importing).</li>
        <li>Click the portfolio title to <strong>rename</strong> it (Enter saves, Esc cancels).</li>
        <li>Use <strong>Save As</strong> to duplicate the current portfolio under a new name, and <strong>Clear</strong> to remove every holding.</li>
        <li>Delete a portfolio with the <strong>×</strong> next to it in the sidebar.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>From My Holdings</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>From my holdings…</strong> (in the sidebar, and on the empty page) opens a list of the account
        selected in the navbar, or every account in an aggregate, with each holding's name, current market value,
        and share of the account. It lists the same positions the Dashboard grades: anything with shares and a value
        above zero.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Every holding starts ticked. Untick the ones to leave out, or use <strong>Filter tickers</strong> (it matches
          the ticker or the fund name), <strong>Select all</strong> and <strong>Select none</strong>. The line beside
          them shows how many are ticked and their dollar total.</li>
        <li><strong>New portfolio</strong> creates a model from the ticked holdings at their current market value. Give it
          a name; it defaults to the account and today's date.</li>
        <li><strong>Add to</strong> <em>the open model</em> merges the ticked holdings into the model you have open. A
          ticker that is already in the model takes the account's amount; the rest of the model is left alone.</li>
        <li>Nothing in the account changes: the model only copies tickers and dollar amounts.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/portfolio-builder/builder-from-holdings.png"
        alt="From my holdings picker listing an account's holdings with checkboxes, values and weights"
        caption="From my holdings… on a demo account: pick the tickers, then add them to the open model or create a new one."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Adding Holdings</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Type a ticker symbol and a <strong>dollar amount</strong> greater than zero, then press <strong>Add</strong> (or Enter). With a starting balance set, you can type a percent of it instead, such as <strong>25%</strong>; the dollar amount it stands for shows beside the box.</li>
        <li>Adding a ticker that is already in the portfolio asks before changing its amount.</li>
        <li>With a starting balance set, a dollar amount under 1% of it asks first, since it is usually a percent typed without its % sign: <strong>Use 3% ($450.00)</strong>, <strong>Keep $3.00</strong>, or Cancel.</li>
        <li>Each row is <strong>editable in place</strong>: click the <strong>ticker</strong> to change the symbol (the amount stays; onto a symbol already held, it offers to combine the two), the <strong>amount</strong> to type dollars or a percent of the starting balance, or the <strong>shares</strong> to type a share count, which sets the amount at the latest price. Enter or clicking away saves, Esc cancels.</li>
        <li>Remove a holding with the <strong>×</strong> button on its row.</li>
      </ol>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Grading</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The portfolio is graded automatically whenever its holdings, the period, or the benchmark change;
        <strong> Refresh</strong> re-runs it with fresh prices. Choose a period from 1M to 10Y, or
        <strong> Max</strong>, which covers the longest stretch every holding has traded. The benchmark
        (default SPY, the Dashboard's) is used for downside capture, capture ratio, beta, and the comparison line.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>The line under the toolbar shows the exact dates and number of trading days that were graded.</li>
        <li>A holding without enough history in the window shows <strong>N/A</strong> and is left out of the portfolio grade, as on the Dashboard.</li>
        <li>A holding that started trading inside the window counts as cash (0% return) before its first price, the Dashboard's convention. The page names those holdings.</li>
        <li>Symbols with no price data are listed so you can fix a typo. They are never graded F.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Holdings Table</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Ticker:</strong> the symbol, with the fund's name beside or under it and its historical yield in
          blue. Hover the yield to see where it came from.</li>
        <li><strong>Position:</strong> amount, running total, weight, shares, latest price, and <strong>Yield %</strong>.</li>
        <li><strong>Yield %</strong> is the fund's historical yield: its recent distributions annualized at their current
          cadence (a monthly payer's latest payments × 12, for example), divided by the latest price. TappAlpha funds use
          the issuer's published rate, and Yahoo's quoted yield is the last resort, because it badly understates many
          option-income funds. It is the same yield used for the income estimates and the target.</li>
        <li><strong>Grade:</strong> each holding's grade and score, computed as the Dashboard grades a holding.</li>
        <li><strong>Risk:</strong> Ulcer Index, Sharpe, Sortino, Calmar, Omega, max drawdown, downside and upside capture, and volatility. Colors follow your grading bands: green is excellent, blue good, amber fair, red poor.</li>
        <li><strong>Return:</strong> total return with distributions reinvested, the price (NAV) change alone, and the annualized return. A high yield beside a falling price is NAV erosion.</li>
        <li><strong>Income:</strong> forward yield and estimated annual and monthly income.</li>
        <li>The <strong>Portfolio</strong> row at the bottom shows the same measures for the whole model. Use the column chips to show only the risk or the return-and-income columns, and click a header to sort.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Re-weight</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Re-weight</strong> bar above the table (shown once a model has two or more holdings) moves dollars
        between the holdings you already have to push the model toward one goal. Click a goal; the amounts, weights and
        share counts change, and the grade, report card and charts update. Click another goal to try it instead; each
        goal starts from your own amounts, not from the last goal's result.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Max score:</strong> the mix with the highest portfolio grade score.</li>
        <li><strong>Min drawdown:</strong> the smallest peak-to-trough fall over the window.</li>
        <li><strong>Min beta:</strong> the least sensitivity to the benchmark.</li>
        <li><strong>Max total return:</strong> the highest total return, distributions reinvested, over the window.</li>
        <li><strong>Best overall:</strong> an even blend of the four: score, a shallow drawdown, a low beta, and total
          return, each scaled 0–1 so no one measure takes over.</li>
        <li><strong>Original weights</strong> puts back the amounts you had before the first goal you clicked.</li>
      </ul>
      <p style={{ marginBottom: '0.5rem' }}>How it works and what it won't do:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>It tries small shifts of weight from one holding to another, keeps each shift that improves the goal, and
          stops when nothing more helps, measured over the period and benchmark selected on the page, with your grading
          settings.</li>
        <li>It never adds a ticker. The total invested stays the same. No holding goes above <strong>Max per holding</strong>,
          or 40% when that box is empty.</li>
        <li><em>Min drawdown</em>, <em>Min beta</em> and <em>Best overall</em> won't give up the model's upside: a mix that
          loses more than about 2% of the total return or upside capture is skipped. <em>Best overall</em> also keeps every
          holding in the model with at least a small slice.</li>
        <li><em>Max score</em> and <em>Max total return</em> can shrink a holding to almost nothing. The ticker stays in the
          table so you can see it was squeezed out.</li>
        <li>Holdings without enough price history to grade, or without a price, keep their amounts. It needs at least two
          graded holdings.</li>
        <li>If no mix beats the current one, the bar says <em>No better mix found for that objective in this window</em>
          and nothing changes.</li>
        <li><strong>Original weights</strong> is only available until you open another model or leave the page, so check
          the result, then keep it, try another goal, or go back. Re-weighting is saved like any other edit.</li>
        <li>The best mix for the past window is not a forecast. A different period can give a very different answer, and
          shifting toward a goal can lower the yield. Compare the Yield % and income before and after.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/portfolio-builder/builder-reweight.png"
        alt="Re-weight bar with Best overall active and the holdings table after re-weighting"
        caption="Best overall on the sample model moved $3,000 from JEPQ to SCHD: the grade rose from B- (82.9) to B (84.2), and the yield fell from 5.82% to 5.50%."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Starting Balance</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Give a model the dollars it starts out with, such as $150,000: <strong>New Portfolio</strong> asks for it, or type it in <strong>Starting balance</strong> (Enter or click away to save). It is saved with the portfolio and copied by Save As. Clear the box for none.</li>
        <li>The line under the portfolio name shows how much of the balance is invested and how much is still cash.</li>
        <li>The <strong>Running Total</strong> column adds each row&apos;s amount to every row above it, in the order shown (so sorting the table changes it). It turns green on the row that fills the starting balance and red once the holdings go past it. The exports carry it in the portfolio&apos;s saved order.</li>
        <li>The holdings table ends with a <strong>Cash left</strong> row: the dollars still to invest and a bar of how much of the balance is in. It turns green when the holdings fill the balance exactly, and reads <strong>Over by</strong> in red when they go past it.</li>
        <li>Holdings can be added as a percent of the balance (type <strong>25%</strong> in the Amount box).</li>
        <li>When the holdings add up to less or more than the balance, <strong>Scale holdings</strong> multiplies every amount by the same factor so they fill it exactly. The mix, and so the yield and grade, stays the same. <strong>Undo</strong> puts the amounts back.</li>
        <li><strong>Strategies</strong> uses the starting balance as its budget, and before anything is invested the target&apos;s equivalent (for example $750 a month = 6.00% yield) is figured on the starting balance.</li>
        <li>The Excel export&apos;s Summary sheet lists the starting balance and the cash not invested.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Target Yield</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Type your income goal in <strong>Target</strong> and choose its unit: <strong>% yield</strong>, or <strong>$ / month</strong> of income (Enter or click away to save). Beside the box the page shows what it equals in the other unit on today&apos;s total, for example $5,000 a month = 6.00% yield on $1,000,000. Switching units keeps the same goal, restated. The target is saved with the portfolio and copied by Save As. Clear the box for no target.</li>
        <li>A monthly target stays a dollar amount: if you add or remove money, the yield it needs changes with the total.</li>
        <li>A line under the Add row shows where the model stands: its yield and monthly income, how far above or below the target it is, and any holding above the max per holding.</li>
        <li>When the income is below the target, <strong>Balance to target</strong> moves dollars out of the lower-yielding holdings and into the higher-yielding ones, just far enough to reach it. No holding is removed, holdings with the same yield keep their proportions to each other, and each share count follows its new amount. <strong>Undo</strong> puts the amounts back.</li>
        <li><strong>Max per holding</strong> limits how much of the portfolio Balance (and Re-weight) may put in any one holding (for example 25%). With it set, Balance never builds a holding past it, and if a holding is already over it, <strong>Apply max per holding</strong> brings it down and spreads the difference over the others, keeping as much yield as the cap allows and never dropping below the target. A cap lowers the highest yield the holdings can reach, and it needs enough holdings to hold every dollar (four holdings for a 25% cap).</li>
        <li><strong>Whole shares</strong> makes Balance buy whole shares at the latest price instead of fractional amounts. Every holding keeps at least one share, and what no share fits into is left over as cash, so the total invested drops by less than one share&apos;s price. The yield lands on the target or a little above it.</li>
        <li>A target above what the holdings can reach cannot be met by shifting dollars: the line says how high they can go, and you add a higher-yielding fund, raise the max per holding, or lower the target. A holding with no price is left untouched.</li>
        <li>A high target can concentrate the model in one or two funds. Check the grade, the largest-holding figure, and the Price Δ column after balancing: a higher yield is not a higher return.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Exporting and Importing</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Export Excel</strong> downloads a workbook with the holdings table (every column, including the fund
        name, yield and where the yield came from, plus the Portfolio row) and a Summary sheet: period, window,
        benchmark, total value, income, yield, the target as both a yield and monthly income and the gap to it, the max
        per holding, grade, and return. <strong>Export CSV</strong> downloads the holdings table alone. Both use the
        period and benchmark selected on the page, and amounts are in your display currency; a CSV exported in CAD
        marks its money columns, such as <em>Amount (CAD)</em>.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Import file…</strong> (in the sidebar, and on the empty page) reads either file back as a new model
        portfolio in the account selected in the navbar, so you can move a model between accounts or try one someone
        shared with you. It first shows what the file holds and asks for a name; nothing is saved until you confirm, and
        no existing model is changed.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Each holding comes in at its <strong>Amount</strong>; the Portfolio row is left out, and a ticker listed twice becomes one holding.</li>
        <li>An Excel file also brings the model&apos;s name, starting balance, target (as the yield or monthly income it was set as), and max per holding from its Summary sheet. A CSV carries the holdings only, and its name comes from the file name.</li>
        <li>Amounts exported in CAD are read back to US dollars: an Excel file at the rate it was exported with, a CSV at today&apos;s USD/CAD rate.</li>
        <li>The grade, yield, and income are worked out again here, for the period and benchmark you have selected, so they can differ from the numbers in the file.</li>
        <li>A file made by hand also works if it has a <strong>Ticker</strong> (or Symbol) column and an <strong>Amount</strong> column, or Shares and Price. Rows without a usable ticker or an amount above zero are left out and listed.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Report Card and Charts</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Three metric cards head the report card, the quickest read on how the model behaved over the window:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Total return:</strong> the model's return with distributions reinvested, with the benchmark's beneath
          it (for example <em>SPY +8.5%</em>).</li>
        <li><strong>Max drawdown:</strong> the deepest peak-to-trough fall in the model's value over the window.</li>
        <li><strong>Beta vs</strong> <em>the benchmark</em>: how much the model tends to move when the benchmark moves.
          1.00 moves with it, 0.64 about two-thirds as much, and above 1 more than it.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Below them, the report card shows the overall grade, each factor's measured value, its 0–100 score, letter, and
        share of the grade, plus income, total return against the benchmark, beta, and capture. NAV Health is not part
        of the portfolio grade, matching the Dashboard. The charts show cumulative total return against the benchmark,
        risk versus return for every holding, the portfolio, and the benchmark, the correlation of daily returns, and
        the portfolio's drawdown.
      </p>
      <HelpScreenshot
        src="./help-screenshots/portfolio-builder/builder-report-card.png"
        alt="Portfolio Report Card with total return, max drawdown and beta cards above the factor scores"
        caption="The report card: total return (with SPY's beneath), max drawdown and beta cards above the factor scores."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Comparing Portfolios</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Check <strong>2 or more portfolios</strong> under Compare in the sidebar.</li>
        <li>Click <strong>Compare</strong>. They are graded over the selected period and benchmark, exactly as each one's own page grades it.</li>
        <li>Each portfolio gets its own row of metric cards (total return, max drawdown, and beta) with its grade and score,
          so the headline numbers sit side by side.</li>
        <li>A radar chart shows each factor score, and the table marks the best (▲) and worst (▼) value for each measure. Monthly income is only ranked when the portfolios are the same size.</li>
      </ol>
      <HelpScreenshot
        src="./help-screenshots/portfolio-builder/builder-compare.png"
        alt="Comparison of two sample models with metric cards, a factor-score radar chart and a ranked table"
        caption="Compare: metric cards for each model, the factor-score radar, and the table with the best (▲) and worst (▼) value for each measure."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Strategies</h3>
      <p style={{ marginBottom: '1rem' }}>
        Click <strong>Strategies</strong> for allocation templates: All Weather, Income Factory, Covered Call,
        Dividend Growth, Retirement, and Growth. Choose income or growth mode, a budget, how many funds per
        asset class, and auto or manual fund selection, then <strong>Generate</strong> and apply the result to
        the open portfolio (replacing its holdings or adding to them). <strong>Compare to template</strong> shows
        how far the open portfolio sits from a template; applying it sets each asset class to its target, keeps
        the funds within a class in proportion, and removes holdings the template does not include, after
        asking first.
      </p>
    </div>
  )
}

export function PortfolioTesterHelp() {
  return (
    <div>
      <h2>Portfolio Tester</h2>
      <p style={{ marginBottom: '1rem' }}>
        Portfolio Tester runs a head-to-head historical backtest between <strong>two portfolios</strong>
        (A and B) — up to <strong>75 tickers each</strong> — with an optional benchmark, over any
        Yahoo Finance date range from <strong>6 months to 25 years</strong>. <strong>Growth</strong> mode
        compares total return, while <strong>Income</strong> mode models distribution taxes, spending,
        reinvestment, inflation, and an optional benchmark that sells shares to match the same income.
        Results include financial metrics, a head-to-head score card, and interactive growth, drawdown,
        annual-return, rolling-CAGR, residual-principal, and monthly-income charts.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/portfolio-tester/portfolio-tester-income-summary.png" alt="Portfolio Tester Income mode settings, score card, income summary, total return, and performance summary" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1rem' }}>
        <strong>How it differs from Portfolio Builder:</strong> Portfolio Builder is for designing and
        grading a single hypothetical allocation against a benchmark. Portfolio Tester is purely for
        <em> head-to-head backtesting</em>: two fully-defined portfolios run side-by-side on the same
        dates with the same settings so you can see which one would have done better.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Building Portfolio A and B</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Each side has a source toggle. <strong>Hypothetical weights</strong> keeps the original editable
        ticker-and-target-weight backtest. <strong>Actual account history</strong> uses the selected account&apos;s
        dated buys and sells and the same transaction-aware Tracker Total Return as Growth and Total Return.
        Actual mode shows the current holdings, values, and weights; its checkboxes can narrow the replay to
        selected current holdings. Use <strong>Edit holdings &amp; weights as hypothetical</strong> to copy that
        selection into the editable model when you want to assign weights that did not actually occur.
        Only one side can use actual history, and actual history is available in Growth mode.
      </p>
      <p style={{ marginBottom: '0.5rem' }}>Each portfolio card lets you build the allocation four different ways:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Type a ticker + optional weight %</strong> and click <strong>Add</strong> (or press Enter). If no weight is given, it's added at 0% and you can click Equal or Normalize to distribute.</li>
        <li><strong>Load Portfolio</strong> — replaces the hypothetical side with every current holding, weighted by current dollar value. This is an editable target-weight simulation; use <strong>Actual account history</strong> when you want dated transaction-aware performance instead.</li>
        <li><strong>Pick Tickers…</strong> — opens an inline picker showing every current holding sorted alphabetically with checkboxes. Search by ticker, use <strong>Select All</strong> / <strong>Select None</strong>, then apply:
          <ul style={{ paddingLeft: '1.25rem', marginTop: '0.25rem' }}>
            <li><strong>Replace Portfolio</strong> — overwrites this portfolio with exactly the selected tickers, weighted by current value.</li>
            <li><strong>Add to Portfolio</strong> — keeps existing holdings at their weights and merges in only the newly-picked tickers, then renormalizes to 100%.</li>
          </ul>
        </li>
        <li><strong>Load Filtered</strong> — pick a category from the dropdown (disabled if no categories are defined) to load only the subset of current holdings in that category.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Weights must sum to <strong>100%</strong> before you can run. Until they do, <strong>Run Backtest</strong>{' '}
        stays disabled and the line beside it names the portfolio that is off. The <strong>Equal</strong>,{' '}
        <strong>Normalize</strong>, and <strong>Clear</strong> buttons sit under the holdings table, next to the
        running total: Equal splits weight evenly across all tickers in the portfolio; Normalize rescales
        whatever weights you already entered so they sum to 100%; Clear empties the portfolio. You can edit
        each row's weight directly with whole numbers or decimals. The total shows green at 100%, amber when
        it is off, and gray while the portfolio is empty.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Shared Run Settings</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Start / End</strong> date inputs, plus <strong>preset buttons</strong>: 6M, 1Y, 2Y, 3Y, 4Y, 5Y, 10Y, 15Y, 20Y, 25Y. Presets set end to today and start to N years before.</li>
        <li><strong>Initial</strong> — starting investment for the backtest (default $10,000). Applied equally to both portfolios and the benchmark.</li>
        <li><strong>Benchmark checkbox + ticker</strong> — uncheck the <strong>Benchmark</strong> box to run <em>Portfolio A vs Portfolio B only</em> with no benchmark line. Check it to include a reference ticker (default <code>SPY</code>; change to <code>QQQ</code>, <code>VTI</code>, etc. as needed).</li>
        <li><strong>Rebalance</strong> — None, Monthly, Quarterly, or Annually. If set, each portfolio is rebalanced back to its target weights at that frequency.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Growth and Income Modes</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        The mode buttons change how distributions are handled and which income controls appear:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Growth</strong> — use <strong>Include dividends</strong> to choose total-return or price-only history. When <strong>Reinvest dividends</strong> is on, each distribution buys more shares on its pay date; when off, it remains cash and is reported as distributions paid.</li>
        <li><strong>Income → Spend all distributions</strong> — takes every after-tax distribution as spendable income instead of reinvesting it.</li>
        <li><strong>Income → Spend target, reinvest surplus</strong> — targets the annual <strong>Withdraw %/yr</strong> of the initial investment. The target grows by the selected inflation rate; distributions above it are reinvested and any shortfall is funded by selling shares.</li>
        <li><strong>Income → Reinvest (DRIP)</strong> — reinvests after-tax distributions into the paying holding.</li>
        <li><strong>Income → Exclude</strong> — runs a price-only comparison without distributions.</li>
        <li><strong>Dist. tax %</strong> — a blended tax rate applied to every distribution before it is spent or reinvested.</li>
        <li><strong>Inflation %</strong> — grows a target withdrawal and converts ending principal into start-date purchasing power for the <strong>Real Principal</strong> result.</li>
        <li><strong>Benchmark = sell to match income</strong> — when income is spent, makes the benchmark deliver the same net cash by selling shares. This turns the ending-principal comparison into an apples-to-apples answer to “would I have been better off just selling the index?”</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Coverage Validation (Hard Stop)</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Before simulating, the app verifies that <strong>every ticker in both portfolios has price history
        on or before the requested start date</strong>. If any are missing, the run is rejected with a red
        error banner listing each invalid ticker and the earliest date its data actually begins.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>You get two one-click fixes in the error banner:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Remove N from Portfolio A</strong> — strips the flagged tickers from A only and renormalizes A's weights.</li>
        <li><strong>Remove N from Portfolio B</strong> — same, but for B.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Each button is disabled when the corresponding portfolio has no flagged tickers. The banner
        auto-clears when neither portfolio contains any invalid ticker. You can also simply shorten
        the backtest start date so every ticker has coverage.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Head-to-Head Score Card</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        At the top of the results, eight core metrics are shown as side-by-side score cards with the
        winning value <strong>bolded in green with a ✓</strong>:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>CAGR</strong>, <strong>Total Return</strong>, <strong>Final Value</strong> — higher wins.</li>
        <li><strong>Std Dev</strong> — lower (less volatile) wins.</li>
        <li><strong>Max Drawdown</strong> — higher (less negative) wins.</li>
        <li><strong>Sharpe</strong>, <strong>Sortino</strong>, <strong>MAR / Calmar</strong> — higher wins.</li>
        <li><strong>Total Dividends</strong> — also appears when distributions are included.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        A header badge calls out the <strong>overall winner</strong> — the portfolio that won the most
        metrics — or "Tied" if they match. The score card is only meaningful when two portfolios are
        present; with one portfolio, it shows its values without a winner concept.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Income Summary</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Income mode adds a table for each portfolio and, when enabled, the sell-to-match benchmark.
        <strong> Income Taken</strong> is spendable after-tax cash; <strong>Reinvested Surplus</strong> is
        cash above a spending target that bought more shares; and <strong>Tax Paid</strong> is the modeled
        distribution tax. <strong>Residual Principal</strong> is the nominal ending balance, while
        <strong> Real Principal</strong> restates it in start-date dollars. <strong>Total Outcome</strong>
        combines residual principal and income taken. Yield on Cost and Worst 12-mo Income provide
        additional income context.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Portfolio Total Return</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the score cards, a <strong>Portfolio Total Return</strong> section shows a summary card for each portfolio
        with the total return percentage, dollar gain/loss, initial investment amount, and final value.
        Values are color-coded green (positive) or red (negative). This provides a quick at-a-glance view
        of how much each portfolio gained or lost over the backtest period.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Performance Summary Table</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Full metrics table with one row per portfolio plus (optionally) the benchmark:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>CAGR, Total Return, Std Dev, Peak Monthly DD, Max DD, Recovery Months</strong> — core return & risk.</li>
        <li><strong>Sharpe, Sortino, MAR/Calmar, Ulcer Index</strong> — risk-adjusted return ratios.</li>
        <li><strong>Beta, Alpha, Up Capture, Down Capture, Correlation</strong> — measured vs. the benchmark (shown as "—" if no benchmark is included).</li>
        <li><strong>Best Year / Worst Year</strong> — computed from complete calendar years only (partial stub years are excluded).</li>
        <li><strong>+ Months %</strong> — share of monthly returns that were positive.</li>
        <li><strong>Final $</strong> — ending portfolio value.</li>
        <li><strong>Divs Paid $</strong> — total distributions received across the run.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Charts</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Growth & Drawdown</strong> — Dual-panel chart. The top panel shows portfolio value over time starting at your Initial amount. The bottom panel shows <strong>drawdown from peak</strong> (% below the running all-time high; 0% = at peak, −20% = 20% below prior peak and not yet recovered). A gray zero-reference line anchors the drawdown panel.</li>
        <li><strong>Annual Returns</strong> — Grouped bar chart by calendar year. <strong>Only complete Jan–Dec years</strong> are shown — partial-year stubs are excluded so short runs don't get misleading bars. If your range doesn't cover a full year, the panel shows a note telling you to extend the range.</li>
        <li><strong>Rolling 1-Year CAGR</strong> — Rolling trailing-12-month return for each portfolio, useful for spotting which regime periods each strategy excelled in.</li>
        <li><strong>Residual Principal</strong> — shown when Income mode spends distributions. Every line delivered the same net income; the remaining balance shows which approach preserved more principal.</li>
        <li><strong>Monthly Dividend / Net Income</strong> — grouped monthly bars. Growth mode shows distributions received; spend-oriented Income mode shows the cash actually taken. A caption totals the distributions or net income for each portfolio.</li>
      </ul>
      <div style={{ marginBottom: '1rem' }}>
        <img src="./help-screenshots/portfolio-tester/portfolio-tester-growth-drawdown.png" alt="Portfolio Tester growth, drawdown, and annual returns charts" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>
      <div style={{ marginBottom: '1rem' }}>
        <img src="./help-screenshots/portfolio-tester/portfolio-tester-income-charts.png" alt="Portfolio Tester rolling CAGR, residual principal, and monthly net income charts" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>
      <p style={{ marginBottom: '1rem', color: 'var(--text-dim)', fontSize: '0.88rem' }}>
        All chart values are formatted to two decimal places on both hover tooltips and axis ticks.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Data Coverage Footer</h3>
      <p style={{ marginBottom: '1rem' }}>
        Below the charts, a small gray footer lists every ticker used in the run and the earliest
        Yahoo Finance date available for it. This helps you spot tickers that silently shortened the
        effective window (e.g., an ETF that launched partway through a 10-year range).
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Tips</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>To compare today&apos;s <strong>portfolio allocation</strong> against a single-fund alternative, click <strong>Load Portfolio</strong> on A and add a single ticker at 100% weight on B. To compare the account&apos;s real dated performance, choose <strong>Actual account history</strong> instead.</li>
        <li>To compare <strong>two subsets</strong> of your portfolio (e.g., income sleeve vs. growth sleeve), use <strong>Pick Tickers…</strong> on each side to cherry-pick what goes where.</li>
        <li>Use <strong>Load Filtered</strong> if you've tagged your holdings on the Categories page — e.g., compare all "Covered Call" holdings against all "Core Equity" holdings with two clicks.</li>
        <li>If a run fails validation, don't panic — use the one-click remove button or shorten the start date to get inside every ticker's coverage window.</li>
        <li>Toggle the <strong>Benchmark</strong> checkbox off when you only want a clean A-vs-B comparison without a third line cluttering the chart.</li>
      </ul>
    </div>
  )
}

export function GrowthIncomeFreedomHelp() {
  return (
    <div>
      <h2>Growth &amp; Income Freedom Simulator</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Growth &amp; Income Freedom Simulator compares two accumulation strategies while both receive
        the same starting capital, monthly contributions, simulation length, and market shocks. It can
        compare Income vs Income, Growth vs Growth, Income vs Growth, Custom vs Custom, or any mixture
        of those styles. Its purpose is to show which approach may build the most wealth, produce the
        most distribution income, withstand poor markets, or reach a financial-freedom target.
      </p>

      <div className="alert alert-info" style={{ marginBottom: '1.25rem' }}>
        <strong>Accumulation-phase rule:</strong> the core simulation makes no withdrawals. Each holding
        can reinvest 0–100% of its distributions into the security that paid them. Any portion not
        reinvested remains in the strategy as non-interest-bearing cash and is included in ending wealth.
        The optional Sustainability tests (below) run separate side-calculations on top of this result.
      </div>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/growth-income-freedom/01-strategy-setup.jpg"
          alt="Growth and Income Freedom Simulator showing the simulation length and two strategy builders with portfolio holdings"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>1. Choose the Simulation Length</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Simulation length</strong> selector is in the blue simulation-method bar above the
        strategy cards. Choose any whole year from 1 through 25. The text beneath the selector confirms
        the equivalent number of modeled months. Changing the length makes existing results stale; run
        the comparison again to calculate the new horizon.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>2. Build Strategy A and Strategy B</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Strategy name</strong> — Defaults to the imported portfolio name, but it can be edited so the result cards are easy to identify.</li>
        <li><strong>Strategy style</strong> — Labels the strategy as Income, Growth, or Custom / mixed. It never suppresses dividends or forces one portfolio-level return. When holding behavior remains on Auto, Growth style also prevents a low-yield broad equity from being treated as an income security merely because it pays a small dividend.</li>
        <li><strong>Saved portfolio</strong> — The dropdown is divided into <strong>Individual accounts</strong> and <strong>Aggregate accounts</strong>. It imports the selected account's tickers and current proportional weights.</li>
        <li><strong>Aggregate account</strong> — Combines the holdings of every member portfolio configured for that aggregate on the budgeting/Cash Flow page. Duplicate tickers are merged, and their values and annual income are summed before portfolio weights and yields are calculated.</li>
        <li><strong>Imported current value</strong> — The value displayed beside the dropdown is a reference only. The simulation starts each side with the shared <strong>Starting capital per strategy</strong>, not the imported individual or aggregate account value.</li>
        <li><strong>Entire portfolio</strong> — Includes every imported holding. The active weights are normalized to 100% for the simulation.</li>
        <li><strong>Choose individual holdings</strong> — Opens a searchable checklist. Search by ticker or security name, clear the selection, and check only the stocks or ETFs to test. The selected subset is automatically normalized to 100% while preserving its relative portfolio weights.</li>
        <li><strong>Build from tickers</strong> — Lets you assemble a strategy manually. Enter a supported ticker and select <strong>Add ticker</strong>. The lookup imports the security description, current price, current distribution yield, classification, and simulation behavior.</li>
        <li><strong>Check all / Uncheck all</strong> — Enables or disables every ticker in the strategy at once. Disabled rows remain available to recheck and are excluded from the run.</li>
        <li><strong>Equal weight</strong> — Assigns the same percentage to every enabled holding.</li>
        <li><strong>Normalize to 100%</strong> — Scales enabled weights proportionally until their total is exactly 100%.</li>
        <li><strong>Apply the same DRIP rate</strong> — Enter 0–100% and select <strong>Apply equally</strong> to assign that reinvestment percentage to every enabled holding in the strategy.</li>
        <li><strong>Clear</strong> — Removes every holding from that side and returns it to manual ticker-building mode.</li>
        <li><strong>Row checkbox</strong> — Includes or excludes one holding without deleting it. The × button permanently removes that ticker from the strategy list.</li>
        <li><strong>Weight</strong> — Controls how much of the strategy is assigned to that holding. Only enabled holdings with positive weights enter the simulation.</li>
        <li><strong>Yield</strong> — Shows the security's current annualized distribution yield from the portfolio's income estimate. Forward payout stress and yield ceilings may prevent an unusually high current yield from compounding indefinitely; the results card shows the <strong>Modeled starting yield</strong> after those ceilings.</li>
        <li><strong>DRIP</strong> — Controls the percentage of that holding&apos;s distributions that buys additional shares of the same holding. The remainder stays as cash at a modeled 0% return, so it remains part of wealth without receiving an unrequested growth assumption.</li>
        <li><strong>Fund type</strong> — The Auto choice names the type that was detected, for example <em>Auto · High-distribution options</em>. Pick another type only when you know the holding's role more accurately, such as Growth / non-income equity, diversified option income, bonds, or commodities.</li>
        <li><strong>Option structure</strong> — Shown after selecting <strong>Show option &amp; correlation overrides</strong> under the DRIP controls; the link counts any overrides already set. Identifies covered calls, short puts, short put spreads, protective put spreads, collars/buffers, or mixed options. Auto uses available fund metadata and name clues; an unspecified put spread deliberately receives no directional tail adjustment.</li>
        <li><strong>Correlation group</strong> — Also under <strong>Show option &amp; correlation overrides</strong>. Identifies the shared underlying exposure used when market history is short, such as S&amp;P 500, Nasdaq, semiconductors, bonds, gold, or crypto. Auto uses the holding's metadata and description.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>3. Enter the Shared Comparison Assumptions</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        These settings are deliberately shared so neither strategy receives a capital or contribution
        advantage.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Starting capital per strategy</strong> — The amount invested in each strategy at month zero. If it is $100,000, both Strategy A and Strategy B start with $100,000.</li>
        <li><strong>Monthly contribution per strategy</strong> — New money added separately to each strategy every month. Contributions follow the strategy's target weights and include growth holdings that pay no distributions.</li>
        <li><strong>Inflation</strong> — The assumed annual inflation rate. It converts nominal future dollars into real, today's-dollar results.</li>
        <li><strong>Freedom target</strong> — The desired monthly income or spending capacity in today's dollars. A $5,000 target means $60,000 per year of real purchasing power.</li>
        <li><strong>Estimated annual spending rate</strong> — Converts the real ending balance into an estimated annual spending capacity. For example, a 4% rate on a $1,000,000 real balance equals $40,000 per year, or about $3,333 per month. This is a reporting metric; no shares are sold and no money is withdrawn during the run.</li>
        <li><strong>Monte Carlo paths</strong> — The number of simulated market paths per scenario. 300 is faster, 500 is the standard setting, and 1,000 gives steadier percentile and probability estimates at the cost of additional run time.</li>
        <li><strong>Add a combined strategy</strong> — Adds a third result made by blending Strategies A and B. The slider controls the percentage assigned to each side, and the combined holdings are normalized before simulation.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Optional: Sustainability Tests</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A spectacular headline yield can beat a growth portfolio on a simple &quot;does income reach my
        target&quot; check even when that yield isn&apos;t realistic. Sustainability tests gate the
        <strong> Sustainable Freedom</strong> winner (see below) on whether the projected income would
        actually hold up. Toggle any combination — each one narrows the probability independently, and a
        strategy only counts as achieving Sustainable Freedom in a given simulated path if every enabled
        test passes.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Income after estimated taxes</strong> — Off by default. When enabled, projected income is haircut by a single blended tax rate (suggested 15%, editable 0–100%) before checking it against the Freedom target.</li>
        <li><strong>Payout limited by sustainable total return</strong> — Caps the income counted toward the target at the strategy's blended expected total return. Distribution yield above that implies the fund is returning capital (eroding NAV) rather than paying real income.</li>
        <li><strong>Capital stays stable after stopping DRIP</strong> — Runs a side simulation where distributions are taken as cash instead of reinvested (new contributions still buy shares). Reports the probability that ending principal still covers everything invested.</li>
        <li><strong>Dedicated withdrawal-phase simulation</strong> — Appends the chosen number of extra years (1–40, default 20) after the accumulation horizon and actually withdraws the Freedom target each month — funded by distributions first, then share sales — to see whether principal survives or depletes.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>4. Run the Comparison</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The line above <strong>Run comparison</strong> confirms the selected years, number of competing
        strategies, and three market scenarios. The button remains unavailable until both main
        strategies contain at least one enabled ticker with a positive weight. Selecting it calibrates
        the holdings and runs Bull, Neutral, and Bear simulations.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Ticker capacity</strong> — Each strategy supports up to 250 unique tickers, allowing large aggregate accounts and blended portfolios.</li>
        <li><strong>Large-run handling</strong> — Memory use grows with unique tickers × simulation months × Monte Carlo paths. Normal runs stay in memory; larger runs automatically use a temporary disk-backed return matrix and clean it up after each market scenario. Large portfolios can therefore run without an arbitrary ticker-path ceiling, although they may take longer.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>How the Simulation Works</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Every run generates correlated monthly return paths. Pairwise correlations are estimated from
        overlapping total-return history, then blended with conservative underlying-group fallbacks when
        history is short. Bear scenarios raise correlations among risk assets to reflect the way
        diversification often weakens during stress. Each holding retains its own expected return,
        volatility, payout behavior, classification, option structure, and underlying group. Available
        history is blended with longer-term assumptions so a short or unusually strong record does not
        dominate a long projection.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Neutral</strong> — Blends historical market behavior with forward strategy assumptions and represents the central long-run case.</li>
        <li><strong>Bull</strong> — Applies expansionary early conditions and then gradually fades toward the neutral assumptions.</li>
        <li><strong>Swings follow each holding&apos;s market sensitivity</strong> — Each fund type has a typical bull and bear swing. A holding takes that swing in proportion to its measured beta against the fund type&apos;s typical beta, so a T-bill-based income fund barely moves in the bear case while a leveraged or small-cap fund falls further than its fund type&apos;s average. The share is capped between 0.25× and 2×.</li>
        <li><strong>Bear</strong> — Applies an early negative shock and elevated volatility, followed by recovery and a gradual return toward neutral conditions.</li>
        <li><strong>Configurable DRIP</strong> — Each holding can reinvest 0–100% of its distribution. A bulk control applies one rate equally to all active holdings; individual rows can then be adjusted. Blended strategies use an exposure-weighted DRIP rate when the same ticker appears on both sides.</li>
        <li><strong>Growth holdings can produce income</strong> — Strategy style never discards a dividend. If a growth ETF or stock pays a distribution, the model records it as income and applies that holding&apos;s selected DRIP rate.</li>
        <li><strong>No double counting</strong> — Total return already contains the economic value of distributions. The engine separates price movement from the cash payout, reinvests only the selected portion, retains the remainder as cash, and never adds the same return twice.</li>
        <li><strong>Contributions</strong> — Monthly deposits are invested after that month's return and distribution processing, following the target weights.</li>
        <li><strong>Payout realism</strong> — Option-income funds use a NAV-linked distribution-rate model, so a stable 10% target remains approximately 10% of NAV instead of becoming an independently compounding per-share payout. Dividend-growth holdings use per-share distribution growth, while pure-growth holdings remain return-driven. Strategy-specific payout stress and yield ceilings keep extreme rates from creating an unrealistic share-count spiral. Because an option-income fund&apos;s dollars already rise and fall with its NAV, its distribution rate keeps its neutral path in every scenario; per-share payers take the scenario&apos;s dividend cut or raise directly.</li>
        <li><strong>Fund type detection</strong> — Known option-income, dividend-growth, and growth tickers are classified automatically. An unrecognized holding paying 20% or more is modeled as a high-distribution option fund rather than equity income, whose lower yield ceiling would undercount its payout. Use the per-holding Fund type menu only when the detected type needs correction.</li>
        <li><strong>Common random conditions</strong> — Both sides experience the same simulated market environment, so differences come from their holdings and weights rather than one side receiving luckier random paths.</li>
        <li><strong>No volatility return bonus</strong> — Expected total return is treated as an arithmetic expectation. The lognormal path drift includes the variance correction, so higher volatility widens the result range instead of manufacturing additional average return.</li>
        <li><strong>Limited-history uncertainty</strong> — Volatility and beta lean on a holding&apos;s own record once it has a few years of monthly history, because they are measured far more reliably than average return, which stays anchored to the fund-type assumption. Holdings with less than five years of history receive progressively wider forecast volatility. The Data quality panel flags short records, and the assumptions table shows both base and forecast volatility plus history confidence.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/growth-income-freedom/02-sustainability-tests-and-winners.jpg"
          alt="Growth and Income Freedom Simulator showing the shared assumptions with all four Sustainability tests enabled, the Bull Neutral and Bear winner overview cards, and the Wealth, Income, and Sustainable Freedom winner cards for the selected scenario"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>5. Read the Bull, Neutral, and Bear Winner Cards</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Each scenario card uses plain-language sentences to explain retirement readiness, the highest ending portfolio value, the highest monthly income, and sustainable-retirement success. When no strategy qualifies, the card says so directly instead of displaying a misleading tie. The rows below still show each strategy's median real ending value and real monthly distribution income.</li>
        <li>Values are in today's dollars after inflation. They are medians across the simulated paths, not guaranteed outcomes.</li>
        <li>Select a Bull, Neutral, or Bear card to open that scenario in the detailed results below.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>How the Three Winners Work</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The selected scenario always shows three winner cards side by side instead of one goal you have
        to pick from a dropdown:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Wealth</strong> — Selects the strategy with the highest median inflation-adjusted ending portfolio value.</li>
        <li><strong>Income</strong> — Selects the strategy with the highest median inflation-adjusted monthly distribution run rate at the final year.</li>
        <li><strong>Sustainable Freedom</strong> — Uses the percentage of paths whose ending organic income or estimated spending capacity reaches the monthly Freedom target, <em>and</em> passes every Sustainability test currently enabled (see above). With no sustainability tests enabled, this is identical to a simple income-or-spending target check.</li>
        <li><strong>Ties</strong> — Probabilities within 0.5 percentage point, or dollar results within approximately 0.5%, are declared an effective tie instead of forcing a false winner.</li>
        <li><strong>Overall scenario lead</strong> — Each card reports how many of the three market scenarios that strategy wins under its own metric.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/growth-income-freedom/03-strategy-metrics-and-charts.jpg"
          alt="Growth and Income Freedom strategy result cards showing real ending value, income, drawdown, target probabilities, and Sustainability detail, followed by the real portfolio value and real monthly distribution income charts"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>6. Read the Projected Income and Strategy Cards</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Projected monthly and annual income</strong> — Median distribution run rates at the selected final year, shown in today's purchasing power.</li>
        <li><strong>P10–P90 monthly income range</strong> — The middle 80% planning range: 10% of paths finish below P10 and 10% finish above P90.</li>
        <li><strong>Nominal income</strong> — The future-dollar amount before removing inflation. Real income is lower because it reflects future purchasing power in today's dollars.</li>
        <li><strong>Real ending value · P10–P90</strong> — Shows the median real ending balance prominently, with the downside P10 and upside P90 values beneath it.</li>
        <li><strong>Real monthly income</strong> — The distribution income the ending shares could be producing each month. It is measured while DRIP remains on; it is not withdrawn.</li>
        <li><strong>Real spending capacity</strong> — Real ending value × annual spending rate ÷ 12. It is a comparison estimate only and does not reduce the simulated portfolio.</li>
        <li><strong>Median max drawdown</strong> — The median of each path's worst flow-adjusted peak-to-trough decline. Contributions are removed from the drawdown calculation so deposits cannot hide market losses.</li>
        <li><strong>Distributions reinvested</strong> — Cumulative cash distributions generated and reinvested during the run. It can be large because it totals every payout over time; it is not added on top of total return a second time.</li>
        <li><strong>Organic income target</strong> — The percentage of paths whose final real annual distribution income is at least 12 times the monthly Freedom target. It requires no spending-rate calculation or share sales.</li>
        <li><strong>Spending target</strong> — The percentage of paths whose final real balance, multiplied by the selected spending rate, can support the annual Freedom target.</li>
        <li><strong>Sustainable freedom</strong> — Same as the Organic income / Spending target check, but also requires every enabled Sustainability test to pass. Equals the higher of the other two when no tests are enabled.</li>
        <li><strong>Not reached by the median path</strong> — The P50 income or spending-capacity path does not reach the target within the selected years. A probability can still be above zero because some stronger paths succeeded.</li>
        <li><strong>Sustainability detail</strong> — Appears on a strategy card only when at least one Sustainability test is enabled. <strong>Sustainability-adjusted income</strong> shows income after the enabled tax/payout-cap tests; <strong>Payout vs. total return</strong> flags when distribution yield exceeds the strategy's blended expected total return (implying NAV erosion); <strong>Capital stability without DRIP</strong> is the probability principal still covers everything invested after taking all distributions as cash instead of reinvesting; <strong>Withdrawal-phase survival</strong> is the probability principal doesn't run out during the extra withdrawal years while actually funding the Freedom target.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>7. Read the Charts and Finish-Line Table</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Real portfolio value chart</strong> — Plots each strategy's median inflation-adjusted value from Year 0 through the selected final year. The shaded band is the 10th-to-90th percentile range.</li>
        <li><strong>Real monthly distribution income chart</strong> — Plots the median monthly income run rate in today's dollars at each year-end while all distributions continue to be reinvested.</li>
        <li><strong>All scenarios at the finish line</strong> — Places Bull, Neutral, and Bear medians in one table for direct comparison of ending value, monthly income, monthly spending capacity, drawdown, and organic-income target probability.</li>
        <li><strong>Scenario colors</strong> — Green identifies Bull, amber identifies Neutral, and red identifies Bear. Strategy name colors match the strategy cards and chart lines.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/growth-income-freedom/04-scenario-finish-line-table.jpg"
          alt="Growth and Income Freedom all-scenarios finish-line table comparing Bull, Neutral, and Bear real ending value, income, spending, drawdown, and income target chance for each strategy"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Data Quality and Holding Assumptions</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Data quality and fallback notes</strong> — Appears when a ticker has limited history or requires a classification-based fallback. Incomplete launch years and the current partial year are excluded from per-share distribution-growth calibration. Review these warnings before relying heavily on a comparison.</li>
        <li><strong>Correlation model</strong> — Reports average normal and bear-stressed correlation, how many ticker pairs use overlapping history versus conservative fallbacks, and the strongest modeled relationships.</li>
        <li><strong>Holding assumptions used in this run</strong> — Expands into an audit table containing modeled behavior, option structure, correlation group, current yield, expected total return, forecast volatility, average correlation, the beta used (with the measured beta beneath it), the bull/bear swing that beta produces, sustainable yield ceiling, and history confidence for every ticker.</li>
        <li>A ticker with little or no history can still run using its security classification, but its estimate contains more model uncertainty than a holding with a long history.</li>
        <li>Current yields and prices are starting inputs, not promises that distributions or market values will remain unchanged.</li>
      </ul>

      <div className="alert alert-info">
        <strong>Important:</strong> these are hypothetical planning ranges, not forecasts, tax advice,
        or guarantees. Monte Carlo probabilities describe the model under its assumptions. A strategy
        can lead on income while another leads on median wealth or downside resilience, and changing
        the horizon, contribution, inflation, target, spending rate, holdings, or weights can change
        the result materially.
      </div>
    </div>
  )
}

export function RebalanceWizardHelp() {
  return (
    <div>
      <h2>Rebalance Wizard</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Rebalance Wizard generates a category-level rebalance trade list for your active portfolio,
        using your existing category targets and an income floor constraint to protect dividend income
        while moving allocations toward their targets.
        It can also be launched from the Categories page via the <strong>Target Assistant</strong>.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/rebalance-wizard/Screenshot 2026-05-09 122956.jpg" alt="Rebalance Wizard trade plan" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Settings</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Income Mode</strong> — <em>Preserve current income</em> sets the income floor to the portfolio's current monthly income. <em>Use custom floor only</em> lets you specify a different floor via the Minimum Monthly Income field.</li>
        <li><strong>Rebalance Priority</strong> — <em>Match targets while preserving income</em> prioritizes closing allocation gaps subject to the income floor. <em>Maximize income while reducing drift</em> picks higher-yielding candidates first.</li>
        <li><strong>Minimum Yield %</strong> — Optional. Buy candidates below this yield are excluded.</li>
        <li><strong>Minimum Monthly Income</strong> — Optional custom income floor. Only used in custom floor mode.</li>
        <li><strong>New Cash</strong> — Dollar amount of fresh capital to deploy. Defaults to 0 (rebalance within existing value).</li>
        <li><strong>Minimum Trade</strong> — Trades smaller than this dollar threshold are suppressed. Defaults to $100.</li>
        <li><strong>Locked Tickers</strong> — Comma-separated list of tickers that should not be sold (e.g. <code>JEPI, MAIN</code>).</li>
        <li><strong>Allow Sells</strong> — Uncheck to generate buy-only trades (useful when adding new cash without trimming existing holdings).</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Plan Summary Cards</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        After generating, summary cards show:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Current Monthly Income</strong> — income before trades.</li>
        <li><strong>Projected Monthly Income</strong> — income after all effective trades, with the delta vs current.</li>
        <li><strong>Required Income Floor</strong> — the floor the optimizer enforced.</li>
        <li><strong>Income Guardrail</strong> — Met (green) or Blocked (red). Blocked means the edited trades would drop income below the floor; exports are disabled until resolved.</li>
        <li><strong>Trade Totals</strong> — total buy dollars and total sell dollars.</li>
        <li><strong>Remaining Drift</strong> — total dollar distance from category targets after applying all trades.</li>
        <li><strong>Execution</strong> — count of trades by status (pending / reviewed / placed / filled / skipped).</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Trade List</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Each generated trade shows the action (BUY/SELL), ticker, category, dollar amount, shares, price, yield,
        monthly income delta, and cumulative portfolio yield after the trade. You can:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Switch tickers</strong> — use the dropdown on any trade to pick an alternative candidate from the same category, or type a ticker to look it up live.</li>
        <li><strong>Edit amounts</strong> — override the dollar amount, price, or yield for any trade.</li>
        <li><strong>Remove trades</strong> — click the × to suppress a trade. Removed trades count toward Remaining Drift. Click <strong>Restore Removed</strong> to undo.</li>
        <li><strong>Add manual trades</strong> — click <strong>Add Trade</strong> to insert a custom buy or sell not generated by the optimizer.</li>
        <li><strong>Mark execution status</strong> — set each trade to Reviewed, Placed, Filled, or Skipped to track progress as you work through the list in your broker.</li>
        <li><strong>Mark all reviewed</strong> — batch-sets all pending trades to Reviewed.</li>
      </ul>

      <div className="alert alert-warning" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>Income guardrail:</strong> if edited trades would drop projected monthly income below the required floor,
        the page shows a hard-block warning and disables all exports until the issue is resolved.
        Suspicious high-yield replacements (yield above 2× the portfolio average or 25%, whichever is higher) are also flagged.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Category Candidates</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Candidates</strong> section lets you set preferred tickers per category.
        Preferred tickers are ranked first when the optimizer picks buy candidates for that category.
        Drag candidates up or down to set priority order, then click <strong>Save Preferences</strong> to persist them and regenerate the plan.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Saving and Loading Plans</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Give the plan a name and click <strong>Save Plan</strong> to persist it to the database.</li>
        <li>Previously saved plans appear in the <strong>Saved Plans</strong> dropdown with projected income and status.</li>
        <li>Select a plan and click <strong>Load</strong> to restore all settings, trades, and execution state.</li>
        <li>Click <strong>Update Plan</strong> to overwrite the currently selected saved plan.</li>
        <li>Click <strong>Delete</strong> to remove the selected saved plan.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Exports</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>Export Trade List (CSV)</strong> — exports the effective trade list with action, ticker, category, shares, amount, price, yield, income delta, and reason.</li>
        <li><strong>Export Broker Ticket (CSV)</strong> — exports a broker-ready format including execution status and notes, suitable for copy/pasting into a trade journal or broker order system.</li>
        <li><strong>Export Audit JSON</strong> — exports the full plan snapshot including settings, result, trade state, and summary for archiving or debugging.</li>
      </ul>
    </div>
  )
}
