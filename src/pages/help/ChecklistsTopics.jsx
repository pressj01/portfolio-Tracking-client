import { HelpScreenshot } from './shared'
import { fundVerdictBands } from '../../utils/gradingPreferences'

export function StockBuyingChecklistHelp() {
  return (
    <div>
      <h2>Stock Checklist</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Stock Checklist scores an individual stock on both fundamental and technical analysis,
        then blends the two into a single reading. Fundamentals are graded <strong>relative to the
        stock's sector</strong> — a "cheap" utility P/E is different from a "cheap" technology P/E — while
        technicals use standard chart indicators. It is built for individual companies; use the ETF and CEF
        evaluators for funds.
      </p>

      <HelpScreenshot
        src="./help-screenshots/stock-buying-checklist/stock-checklist.png"
        alt="Stock Checklist deep dive for Coca-Cola (KO) with the fundamental, technical and blended readings and the criteria cards"
        caption="A deep dive on a public stock; no portfolio data is used."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Two Modes</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Deep Dive</strong> — Type one ticker for a full scorecard: a Fundamental composite, a
          Technical composite, a blended verdict, and eight expandable criteria cards. If you enter a fund
          ticker a warning is shown, but the technical analysis still runs.</li>
        <li><strong>Scan a List</strong> — Enter several tickers (or pick your portfolio or watchlist) to score
          them all at once in a sortable table. In this mode each stock is graded against the live median of
          its sector <em>within the batch you scanned</em>.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Automatic Fund Filtering</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The Scan tab automatically detects and skips funds so they don't appear alongside stocks or receive
        misleading fundamental scores. The following types are filtered out:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }}>
        <li><strong>ETFs &amp; mutual funds</strong> — detected from Yahoo Finance's quote type.</li>
        <li><strong>Closed-end funds (CEFs)</strong> — detected from the fund's description, even when Yahoo
          reports them as equities (e.g. FSCO, PDI).</li>
        <li><strong>Business Development Companies (BDCs)</strong> — similarly detected from the description
          (e.g. HTGC, BXSL, ARCC).</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Skipped tickers appear in an amber banner below the scan results with their type listed, so nothing
        silently disappears. REITs are <em>not</em> filtered — they file standard company financials and
        can be graded as stocks.
      </p>
      <p style={{ marginBottom: '0.75rem', color: 'var(--p-9aa7b8)', fontSize: '0.9rem' }}>
        For skipped tickers, use the dedicated evaluators: <strong>Non Income ETF Checklist Evaluator</strong> for broad
        ETFs, <strong>Option-Income ETF Evaluator</strong> for covered-call/put-write funds, and
        <strong>CEF Checklist</strong> for closed-end funds and BDCs.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Fundamental Criteria</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Valuation</strong> — P/E, forward P/E, PEG, P/B, P/S, and EV/EBITDA versus the sector (lower is better).</li>
        <li><strong>Profitability</strong> — Net, operating, and gross margins plus return on equity and assets.</li>
        <li><strong>Growth &amp; Earnings</strong> — Revenue and earnings growth, positive EPS, and recent earnings beats.</li>
        <li><strong>Balance-Sheet Health</strong> — Debt/equity, current ratio, and (for payers) the dividend payout ratio.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Technical Criteria</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Trend</strong> — Price versus the 50- and 200-day moving averages, including the golden/death cross.</li>
        <li><strong>Momentum</strong> — MACD (12/26/9) and RSI (14).</li>
        <li><strong>Oscillators</strong> — Slow stochastic and the Awesome Oscillator.</li>
        <li><strong>Volume &amp; Range</strong> — On-balance-volume trend, volume vs. its 20-day average, and where price sits in its 52-week range.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>The Blended Verdict</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The Fundamental and Technical composites are combined (60% fundamental / 40% technical by default) into a
        reading of <strong>Strong reading</strong>, <strong>Favorable reading</strong>, <strong>Mixed reading</strong>, or <strong>Low reading</strong>.
        Keeping the two scores separate is deliberate: it lets you spot a great company with poor entry timing,
        or a hot chart on a weak business, instead of hiding that distinction in one number.
      </p>
      <p style={{ marginBottom: '0.75rem', color: 'var(--p-9aa7b8)', fontSize: '0.9rem' }}>
        Data is fetched live from Yahoo Finance. This is decision support, not investment advice.
      </p>
    </div>
  )
}

export function ETFBuyingChecklistHelp() {
  return (
    <div>
      <h2>Non Income ETF Checklist Evaluator</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Non Income ETF Checklist Evaluator grades any broad-market, sector, dividend, or specialty ETF across
        seven structured criteria. It fetches live data for the ticker, scores each criterion Pass / Warn / Fail,
        rolls them up into a composite reading, and lists higher-scoring peers when the fund falls short.
        It is designed for standard (non-option-income) ETFs — use the Option-Income ETF Evaluator for
        covered-call and put-write funds.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Two Modes</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li>
          <strong>Deep Dive</strong> — Type one ticker for a full scored breakdown: seven criteria cards,
          a composite score, a checklist reading, and higher-scoring peers from the same strategy group.
        </li>
        <li>
          <strong>Scan a List</strong> — Evaluate multiple ETFs at once in a sortable ranking table.
          Check <em>My holdings</em> and/or <em>My watchlist</em> to pull tickers automatically, or paste
          extra tickers into the text box. The scanner evaluates <strong>ETFs only</strong> — option-income
          ETFs and CEFs are automatically separated and redirected to their own evaluator. Results include
          Yield, Expense Ratio, Total Return, Composite score, and all five risk-adjusted ratio columns.
        </li>
      </ul>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/etf-buying-checklist-evaluator/etf_checklist_top.jpg" alt="Non Income ETF Checklist Evaluator top — ticker lookup, verdict card, and criteria" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>The Seven Criteria</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li>
          <strong>1. Strategy Fit</strong> — Does the fund's index, sector, or mandate match your intended exposure?
          Avoids duplicating a strategy you already hold and flags non-obvious category mismatches.
          Informational only — not scored.
        </li>
        <li>
          <strong>2. Expense Ratio</strong> — Scores Pass (≤ your threshold), Warn, or Fail (above threshold).
          Broad market ETFs should be well under 0.10%; sector and specialty funds under 0.50%.
          Thresholds are fully adjustable.
        </li>
        <li>
          <strong>3. Fund Size &amp; Liquidity</strong> — Checks AUM and average daily dollar volume. Funds under $100M
          face elevated closure risk; thin trading increases implicit transaction costs.
        </li>
        <li>
          <strong>4. Performance vs. Peers</strong> — Compares 3Y and 5Y average annual total returns against the
          category peer group from the scanner cache. Funds too new for a 3Y return receive an info badge.
        </li>
        <li>
          <strong>5. Risk / Beta</strong> — Evaluates 3-year beta. Near 1.0 is normal. Above 1.5 flags elevated
          market sensitivity; very low beta (&lt; 0.3) may indicate a niche strategy with limited growth potential.
        </li>
        <li>
          <strong>6. Yield Sustainability</strong> — Only scored when the fund yields above 2%. Checks whether the
          yield exceeds the fund's long-term total return, which would imply NAV erosion.
        </li>
        <li>
          <strong>7. Risk-Adjusted Return Profile</strong> — A bundled criterion that folds five quantitative
          risk ratios into one scored criterion (see <em>Risk-Adjusted Scoring</em> below). Computed from the
          fund's full dividend-adjusted price history and excluded from the composite when fewer than ~250
          trading days (~1 year) of data exist. When sufficient history is present the score joins the composite
          on equal footing with the other criteria.
        </li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Risk-Adjusted Scoring</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Criterion 7 bundles five standard risk-adjusted return ratios into a single 0–100 score. The ratios
        are computed on the <strong>dividend-adjusted (total-return) price series</strong> so
        high-distribution funds are not penalized twice — NAV erosion is already captured by Criterion 6.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Sharpe Ratio</strong> — excess return above the risk-free rate divided by total volatility
          (standard deviation). Measures how much return you get per unit of risk taken.
          &gt; 1.0 is solid; &gt; 1.5 is excellent. Default weight: 10%.</li>
        <li><strong>Sortino Ratio</strong> — like Sharpe but only penalizes <em>downside</em> deviation,
          ignoring upside volatility which isn't harmful. More meaningful than Sharpe for income investors.
          &gt; 1.0 is good; &gt; 2.0 is excellent. Default weight: 15%.</li>
        <li><strong>Calmar Ratio</strong> — annualized return divided by maximum drawdown. Answers: "how
          efficiently does the fund recover from its worst drop?" &gt; 0.5 is acceptable; &gt; 1.5 is
          excellent. Default weight: 20%.</li>
        <li><strong>Omega Ratio</strong> — probability-weighted ratio of gains above zero to losses below
          zero. Captures the entire return distribution, not just volatility. &gt; 1.2 is decent; &gt; 2.0
          is strong. Default weight: 15%.</li>
        <li><strong>Ulcer Index</strong> — measures the <em>depth and duration</em> of drawdowns, not just
          the maximum. A fund that drops 20% and recovers quickly scores better than one that lingers in a
          10% drawdown for months. Lower is better: &lt; 3 is excellent, &lt; 7 is good, &gt; 12 is
          high-pain. Default weight: 25%.</li>
        <li><strong>Max Drawdown</strong> — the largest peak-to-trough decline in the history window.
          Default weight: 10%. The remaining 5% goes to down-capture ratio when a benchmark is available.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem', color: 'var(--p-9aa7b8)', fontSize: '0.9rem' }}>
        The weighted composite of these sub-scores produces the Risk criterion's 0–100 number. A score of
        80+ earns a PASS badge; 50–79 earns WARN; below 50 earns FAIL. When fewer than ~250 trading
        days (~1 year) of history exist the criterion shows an info badge and is excluded from the
        composite average so new funds are never penalised for being young.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Composite Score &amp; Verdict</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The composite is the simple average of all <em>scored</em> criteria (criteria with a numeric score —
        informational and insufficient-data criteria are excluded). Verdict thresholds: composite ≥ {fundVerdictBands().strongScore} with
        at most {fundVerdictBands().strongMaxFails} failing criteria → <strong>Strong reading</strong>; ≥ {fundVerdictBands().moderateScore} with at most {fundVerdictBands().moderateMaxFails} fails → <strong>Partial reading</strong>;
        otherwise → <strong>Low reading</strong>.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/etf-buying-checklist-evaluator/etf-buy-checklist-bottom.jpg" alt="Non Income ETF Checklist Evaluator bottom — smart alternatives and threshold editor" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Higher-scoring peers</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        When the evaluated fund scores poorly, a higher-scoring peers section lists ETFs in the same
        strategy group that score higher on the composite. Each alternative shows the specific improvements
        (lower expense ratio, better total return, larger fund, etc.).
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Customizing Thresholds</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Each scoreable criterion has an inline threshold editor under its card. Adjust Pass/Warn/Fail
        boundaries to match your standards — e.g. tightening the expense ratio to 0.05% for core
        holdings or relaxing the AUM floor for a niche strategy. Thresholds are saved in browser local
        storage and persist between sessions. Use <strong>Reset thresholds to defaults</strong> at the
        top of the page to restore factory settings.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>When to Use It</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li>Use this evaluator for any ETF that is not primarily an option-income or covered-call fund.</li>
        <li>Use the <strong>Option-Income ETF Evaluator</strong> for JEPI, XYLD, QYLD, SPYI, and similar covered-call or put-write ETFs — they have different criteria, especially around NAV erosion and track record.</li>
        <li>Use the <strong>CEF Checklist Evaluator</strong> (CEF's menu) for closed-end funds, which add discount/premium, leverage, and distribution-sustainability dimensions not relevant to ETFs.</li>
      </ul>
    </div>
  )
}

export function OptionIncomeETFHelp() {
  return (
    <div>
      <h2>Option-Income ETF Evaluator</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Option-Income ETF Evaluator is built specifically for covered-call, put-write, and other
        option-overlay ETFs — funds like JEPI, XYLD, QYLD, SPYI, QQQI, and the YieldMax single-stock
        option series. Standard ETF metrics (PE ratio, category peer return) tell you little about these
        funds; what matters is whether the high yield is sustainable, whether NAV is eroding, whether the
        strategy justifies the fee, and whether the fund has a long enough track record to evaluate.
        A bundled risk-adjusted-return criterion has been added so you can see the full drawdown and
        volatility picture alongside the income-specific checks.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Two Modes</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li>
          <strong>Deep Dive</strong> — Type one option-income ETF ticker for a full scorecard: eight
          criteria cards, a composite score, an overall reading, and higher-scoring peers drawn from ~150
          curated option-income peers. The underlying strategy (S&amp;P 500, Nasdaq 100, single stock, etc.)
          is auto-detected to filter alternatives appropriately.
        </li>
        <li>
          <strong>Scan a List</strong> — Evaluate your option-income holdings and watchlist entries in one
          pass. Check <em>My holdings</em> and/or <em>My watchlist</em>, paste additional tickers if needed,
          then click <strong>Scan</strong>. The scanner evaluates <strong>option-income ETFs only</strong> —
          plain ETFs, CEFs, and stocks are automatically separated and shown in a "skipped" panel with a
          pointer to the correct evaluator. Results are ranked in a sortable table showing Yield, NAV/yr,
          Expense Ratio, Composite score, a Risk bundle score, and individual ratio columns
          (Sharpe / Sortino / Calmar / Omega / Ulcer).
        </li>
      </ul>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/option-income-etf-evaluator/option-income-etf-evaluator-top.jpg" alt="Option-Income ETF Evaluator top — ticker lookup, underlying strategy, and criteria" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>The Eight Criteria</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li>
          <strong>1. Strategy Fit</strong> — Confirms the fund is an option-income product and that its strategy
          (covered call vs. put-write vs. collar, index vs. single-stock) aligns with your goals.
          Informational only — not scored.
        </li>
        <li>
          <strong>2. Yield Sustainability</strong> — Compares the distribution yield against the fund's
          long-term total return (5Y → 3Y → annualised full-history CAGR, in that order). A gap under
          ~2 pp is normal for option-income; above 4 pp signals the high yield is partly funded by
          returning your own capital rather than genuine option premium income.
        </li>
        <li>
          <strong>3. Expense Ratio</strong> — Option-income ETFs are inherently costlier than index ETFs
          due to strategy complexity. Under 0.50% is competitive; above 0.75% needs strong justification.
          Thresholds are fully adjustable.
        </li>
        <li>
          <strong>4. Fund Size &amp; Liquidity</strong> — AUM and daily dollar volume. Many option-income ETFs
          launched in 2020–2023 and are still small. Funds under $100M face real closure risk; thin trading
          means worse fills on your orders.
        </li>
        <li>
          <strong>5. Total Return</strong> — Checks whether the fund's long-term total return meets a
          minimum floor (default 7% annualised). A high yield that is not also delivering reasonable total
          return means the income trade-off isn't paying off.
        </li>
        <li>
          <strong>6. NAV Trend</strong> — Compares the annualised share-price (price-only) trend against
          annualised total return. A fund whose share price chronically declines while paying a high yield
          is funding the distribution from your capital (return of capital), not from income. At-the-money
          covered-call funds (e.g. QYLD) cap nearly all upside; out-of-the-money writers (e.g. QQQI, SPYI)
          retain more upside and hold NAV better over full cycles.
        </li>
        <li>
          <strong>7. Track Record</strong> — Fund age and manager pedigree. Funds under 3 years have no
          full market-cycle track record. Funds under 1 year are speculative. Established fund families
          (JPMorgan, Global X, Amplify, NEOS) have deeper resources for complex strategies.
        </li>
        <li>
          <strong>8. Risk-Adjusted Return Profile</strong> — A bundled criterion folding five quantitative
          ratios into one score (see <em>Risk-Adjusted Scoring</em> below). This is computed on the
          <strong> dividend-adjusted total-return series</strong> — not the price-only series — so
          high-distribution funds are not penalised twice for NAV erosion that Criterion 6 already
          captures. Excluded from the composite when fewer than ~250 trading days of data exist.
        </li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Risk-Adjusted Scoring</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Criterion 8 bundles five risk-adjusted return ratios into a single 0–100 score displayed both
        in the criterion card and as a <strong>Risk</strong> column in the Scan a List table. The ratios
        are computed server-side from the fund's full price history, not estimated from recent volatility.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Sharpe Ratio</strong> — excess return per unit of total volatility. &gt; 1.0 is solid;
          &gt; 1.5 is excellent. Weight in composite: 10%.</li>
        <li><strong>Sortino Ratio</strong> — like Sharpe but only penalises <em>downside</em> deviation,
          ignoring upside swings that aren't harmful. More meaningful than Sharpe for income portfolios.
          &gt; 1.0 is good; &gt; 2.0 is excellent. Weight: 15%.</li>
        <li><strong>Calmar Ratio</strong> — annualised return divided by maximum drawdown. Measures
          recovery efficiency: "how much return do you get per point of worst-case loss?" &gt; 0.5 is
          acceptable; &gt; 1.5 is strong. Weight: 20%.</li>
        <li><strong>Omega Ratio</strong> — probability-weighted ratio of all gains above zero to all losses
          below zero. Captures the full return distribution, not just its standard deviation. &gt; 1.2
          is decent; &gt; 2.0 is strong. Weight: 15%.</li>
        <li><strong>Ulcer Index</strong> — measures the <em>depth and duration</em> of drawdowns together,
          not just the single worst drop. A fund that dips 20% and recovers in a month scores far better
          than one that languishes in a 10% drawdown for years. Lower is better: &lt; 3 is excellent,
          &lt; 7 is good, &gt; 12 is high-pain. Weight: 25%.</li>
        <li><strong>Max Drawdown</strong> — peak-to-trough decline over the history window. Weight: 10%.
          The remaining 5% goes to down-capture ratio when a benchmark is available.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem', color: 'var(--p-9aa7b8)', fontSize: '0.9rem' }}>
        Composite thresholds: ≥ 80 → PASS · 50–79 → WARN · &lt; 50 → FAIL. Funds with fewer than ~250
        trading days (~1 year) of history show an info badge and are excluded from the composite so new
        funds are never scored as failures for being young.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Why One Bundled Criterion?</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Sharpe, Sortino, Calmar, Omega, and Ulcer are highly correlated — a fund that scores well on one
        tends to score well on all five. Treating them as five separate criteria would let the risk
        dimension crowd out the income-specific checks (yield sustainability, NAV erosion, track record)
        that are the whole point of this evaluator. One bundled criterion keeps the balance right.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/option-income-etf-evaluator/option-income-etf-evaluator-bottom.jpg" alt="Option-Income ETF Evaluator bottom — verdict, smart alternatives, and threshold editor" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Composite Score &amp; Verdict</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The composite is the simple average of all scored criteria (criteria with a numeric score;
        informational and insufficient-data criteria are excluded). Composite ≥ {fundVerdictBands().strongScore} with at most {fundVerdictBands().strongMaxFails} failing
        criteria → <strong>Strong reading</strong>; ≥ {fundVerdictBands().moderateScore} with at most {fundVerdictBands().moderateMaxFails} fails → <strong>Partial reading</strong>;
        otherwise → <strong>Low reading</strong>.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Underlying Strategy Detection</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The evaluator auto-detects what the fund writes options on — S&amp;P 500, Nasdaq 100, Russell 2000,
        a single stock, gold/commodity, or a fixed-income underlying — and shows this at the top of the
        results. The alternatives section uses this to restrict suggestions to funds tracking the same
        type of underlier.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Higher-scoring peers</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        When the fund scores below the passing threshold, the peer list shows option-income funds that
        clear all quality checks and target the same underlying. You can filter by underlying, set a target
        yield or minimum yield floor, and the list is re-ranked automatically. Single-stock option funds
        (e.g. YieldMax) are sorted to the bottom and labelled "higher risk" unless the fund you evaluated
        is itself single-stock.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Customizing Thresholds</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        All seven scoreable criteria have inline threshold editors. Adjust them to match your personal
        tolerance. Settings are saved in browser local storage and persist between sessions. Click
        <strong> Reset thresholds to defaults</strong> at the top of the page to restore factory settings.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>When to Use It</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li>Use this evaluator for any ETF that primarily generates income from selling options (covered calls, puts, collars).</li>
        <li>Use the <strong>Non Income ETF Checklist Evaluator</strong> for standard index, sector, or dividend ETFs without an option-overlay strategy.</li>
        <li>Use the <strong>CEF Checklist Evaluator</strong> (CEF's menu) for closed-end funds, which add discount/premium and leverage dimensions.</li>
      </ul>
    </div>
  )
}

export function CEFBuyingChecklistHelp() {
  return (
    <div>
      <h2>CEF Checklist Evaluator</h2>
      <p style={{ marginBottom: '1rem' }}>
        The CEF Checklist Evaluator grades a closed-end fund across eight criteria — including the
        discount/premium to NAV, leverage level, distribution sustainability, liquidity, and a bundled
        risk-adjusted-return criterion that captures how the fund behaves across the full drawdown cycle.
        It fetches live data from CEF Connect, scores each criterion Pass / Warn / Fail, produces a
        composite verdict, and suggests alternatives when the fund falls short.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Two Modes</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li>
          <strong>Deep Dive</strong> — Type a CEF ticker for a full scored breakdown. Data is sourced from
          CEF Connect (price, NAV, discount/premium, leverage, distribution rate, NAV return history).
          Eight criteria are scored with Pass / Warn / Fail badges and an expandable "What to check"
          section for each. Alternatives are listed at the bottom, narrowed to the same sector or strategy
          theme when the app can detect one.
        </li>
        <li>
          <strong>Scan a List</strong> — Evaluate multiple CEFs at once from a sortable ranking table.
          Check <em>My holdings</em> and/or <em>My watchlist</em> to pull tickers automatically, or paste
          additional tickers into the text box. Alternatively, enable <em>Entire CEF universe</em> to browse
          the whole market — this is mutually exclusive with holdings/watchlist (those checkboxes are disabled
          while it is on), since it is a browse-the-category operation rather than a check-what-I-own one.
          Because the universe holds several hundred funds (currently ~360), you must narrow it with the
          <strong> CEF category</strong> and/or <strong>CEF strategy</strong> dropdowns that appear. These
          are the same Morningstar groupings used on the Closed CEF Information page (Municipal, Covered Call,
          High Yield, Single Country Equity, and so on). Only the chosen slice is scanned, producing a focused,
          rankable list. The scanner evaluates <strong>CEFs only</strong> — option-income ETFs, plain ETFs,
          and stocks are automatically separated and redirected to their own evaluator. Results show Yield,
          Premium/Discount, Composite score, a Risk bundle score, and individual ratio columns.
        </li>
      </ul>
      <p style={{ marginBottom: '0.75rem', color: 'var(--p-9aa7b8)', fontSize: '0.9rem' }}>
        <strong>CEF detection note:</strong> Yahoo Finance frequently labels closed-end funds as ordinary
        equities. The scanner uses the CEF Connect universe as the authoritative CEF list so funds like
        ADX, BST, and PDI are correctly identified even though Yahoo calls them stocks.
      </p>

      <div style={{ marginBottom: '1.5rem', marginTop: '1rem' }}>
        <img src="./help-screenshots/cef/cef_evaluator.jpg" alt="CEF Checklist Evaluator top — ticker lookup, CEF header data, and criteria" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>The Eight Criteria</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li>
          <strong>1. Strategy Fit &amp; Mandate</strong> — Does the fund's stated mandate (bond, equity,
          option-overlay, multi-asset) match your timeline and risk tolerance? Flags yield vs. total
          return mix — a 15% yield funded by return-of-capital is very different from 8% from net
          investment income. Informational only — not scored.
        </li>
        <li>
          <strong>2. Distribution Sustainability</strong> — Compares the distribution rate on NAV against
          the fund's long-term NAV total return (5Y preferred, 3Y fallback). Managed-distribution policies
          that pay out more than the portfolio earns will gradually erode NAV. UNII per share (Undistributed
          Net Investment Income) and earnings-based coverage are factored in when reported. Scores Pass when
          income covers the distribution; Warn or Fail when the gap implies NAV consumption.
        </li>
        <li>
          <strong>3. Discount / Premium to NAV</strong> — The unique CEF characteristic. Current discount vs.
          the 52-week average and 1-year z-score. A discount wider than the fund's own history is more
          attractive; a premium above 5% leaves no margin of safety and means you're paying more than the
          portfolio is worth. Both the threshold and warn band are adjustable.
        </li>
        <li>
          <strong>4. Leverage</strong> — Regulatory leverage is capped at 50% for bond funds and 33% for
          equity funds. Funds near those limits have less cushion in falling markets. The type of leverage
          (preferred shares vs. credit facility vs. reverse repos) behaves differently under stress.
          Scores Pass at moderate leverage, Warn as it approaches limits.
        </li>
        <li>
          <strong>5. Expense Ratio</strong> — Total expense including management fees, administration, and
          the interest cost of leverage. CEF fees are structurally higher than ETFs due to active management
          and leverage. A higher-fee fund must deliver superior NAV return to justify it. Adjustable.
        </li>
        <li>
          <strong>6. Manager Quality / NAV Performance</strong> — NAV total return isolates the manager's
          stock-picking and income generation from discount/premium movement, and compares it to the
          category median over 3Y and 5Y. Sponsor reputation, manager tenure, and distribution discipline
          are qualitative signals factored in here.
        </li>
        <li>
          <strong>7. Liquidity</strong> — A single trade should not exceed ~10–20% of average daily volume,
          otherwise you move the market against yourself. Wider bid-ask spreads in thin funds increase
          implicit transaction costs. Limit orders are one way to control those costs. Adjustable volume floor.
        </li>
        <li>
          <strong>8. Risk-Adjusted Return Profile</strong> — A bundled criterion folding five quantitative
          risk ratios (Sharpe, Sortino, Calmar, Omega, Ulcer) into one score (see <em>Risk-Adjusted
          Scoring</em> below). Computed from the fund's full dividend-adjusted price history. Excluded from
          the composite when fewer than ~250 trading days (~1 year) of data exist.
        </li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Risk-Adjusted Scoring</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Criterion 8 bundles five risk ratios into a single 0–100 score displayed both in the criterion
        card and as a <strong>Risk</strong> column in the Scan a List table.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Sharpe Ratio</strong> — excess return per unit of total volatility.
          &gt; 1.0 is solid; &gt; 1.5 is excellent. Weight: 10%.</li>
        <li><strong>Sortino Ratio</strong> — like Sharpe but only penalises downside volatility.
          &gt; 1.0 is good; &gt; 2.0 is excellent. Weight: 15%.</li>
        <li><strong>Calmar Ratio</strong> — annualised return ÷ maximum drawdown. Measures recovery
          efficiency. &gt; 0.5 is acceptable; &gt; 1.5 is strong. Weight: 20%.</li>
        <li><strong>Omega Ratio</strong> — probability-weighted ratio of all gains to all losses.
          Captures the full return distribution. &gt; 1.2 is decent; &gt; 2.0 is strong. Weight: 15%.</li>
        <li><strong>Ulcer Index</strong> — depth and <em>duration</em> of drawdowns. A fund that dips
          20% briefly scores better than one lingering in a 10% drawdown for years. Lower is better:
          &lt; 3 excellent, &lt; 7 good, &gt; 12 high-pain. Weight: 25%.</li>
        <li><strong>Max Drawdown</strong> — peak-to-trough decline. Weight: 10%. Down-capture
          ratio gets the remaining 5% when a benchmark is available.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem', color: 'var(--p-9aa7b8)', fontSize: '0.9rem' }}>
        The sub-scores are weighted and averaged to a 0–100 composite. ≥ 80 → PASS · 50–79 → WARN
        · &lt; 50 → FAIL. Funds with fewer than ~250 trading days get an info badge and are excluded
        from the composite — new funds are never scored as failures for being young.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Composite Score &amp; Verdict</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The composite is the simple average of all scored criteria (informational and
        insufficient-data criteria are excluded). Verdict: composite ≥ {fundVerdictBands().strongScore} with at most {fundVerdictBands().strongMaxFails} failing
        criteria → <strong>Strong reading</strong>; ≥ {fundVerdictBands().moderateScore} with at most {fundVerdictBands().moderateMaxFails} fails → <strong>Partial
        reading</strong>; otherwise → <strong>Low reading</strong>.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/cef/cef_evaluator_bottom.jpg" alt="CEF Checklist Evaluator bottom — verdict card, alternatives, and threshold editors" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Higher-Scoring Peers</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The peer section lists CEFs that score higher on the same checklist, for comparison and research only — it is not a recommendation to switch funds.
        When the fund name, strategy, or category indicates a recognizable theme — such as infrastructure,
        utilities, energy/MLP/midstream, real estate, municipal bonds, preferreds, senior loans, covered-call
        income, technology, health care, or emerging markets — the peer list is narrowed to that theme first.
        For example, an infrastructure CEF is compared with other infrastructure CEFs instead of every broad
        global-income CEF in the same Morningstar category.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        If the app cannot detect a specific theme, or if too few same-theme peers are available, it falls back
        to the broader CEF category so the peer list still has enough funds to compare.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Customizing Thresholds</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Five criteria have inline threshold editors: Distribution Sustainability gap, Discount/Premium
        bounds, Leverage level, Expense Ratio cutoffs, and Liquidity (volume minimums). Thresholds are
        saved in browser local storage and persist between sessions. Click <strong>Reset thresholds
        to defaults</strong> at the top of the page to restore factory settings.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>CEF-Specific Tips</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>Always use limit orders</strong> — market orders in thinly traded CEFs can result in significantly worse fills than the displayed price.</li>
        <li><strong>Check Section 19(a) notices</strong> — published monthly by most CEFs, they break down how much of each distribution is income vs. return of capital.</li>
        <li><strong>Watch z-scores over time</strong> — a fund's current discount only becomes a buy signal when it's wider than its own historical average, not just because it's at a discount.</li>
        <li><strong>Scan all your CEFs in one pass</strong> — use Scan a List with "My holdings" to rank every CEF you own by composite score and risk profile. Sorts by any column.</li>
        <li><strong>Explore a whole CEF category</strong> — enable "Entire CEF universe" and pick a category or strategy (e.g. Covered Call or Municipal) to rank that slice of the market head-to-head, even funds you don't yet own. A very large slice is capped at the scan limit, so it shows the first batch.</li>
        <li>Use the <strong>CEFs &amp; Income ETFs: A Guide</strong> page (CEF's menu) for a full educational walkthrough of the CEF structure, discount mechanics, and how CEFs compare to covered-call ETFs.</li>
      </ul>
    </div>
  )
}
