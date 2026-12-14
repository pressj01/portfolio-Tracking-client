# Portfolio Tracker improvements, December 14, 2026

These five proposals came from reviewing the Distributions, Cash Flow, Action
Center, Options and portfolio research workflows. The rankings and effort
estimates are for planning.

| Priority | Improvement | Where it belongs | User value | Estimated effort |
| --- | --- | --- | --- | --- |
| 1 | Income Change Analyzer | Portfolio → Distributions, new tab | Very high | Medium |
| 2 | Portfolio Guardrails | Action Center → My Rules | Very high | Medium |
| 3 | Cash Flow Calendar | Portfolio, new screen | Very high | Medium–high |
| 4 | Investment Decision Journal | Portfolio, new screen | High | Medium–high |
| 5 | Options Assignment Calendar | Options, new screen | High | Medium–high |

## 1. Income Change Analyzer

Implemented in Portfolio → Distributions → Income Change Analyzer.
See the [sample comparison](../public/help-screenshots/distributions/distributions-income-changes.png).

**Why did my projected monthly income change?** Compare two dates in a
waterfall chart. Separate purchases, reinvested distributions (DRIP), payout
increases, payout cuts and sales. Select a category to see the tickers
responsible. Use the shares owned at the time of each change, including
positions that have since been sold.

For example, starting at $8,500 a month, purchases add $350, DRIP adds $125,
raises add $85, cuts subtract $210 and sales subtract $150. The new estimate
is $8,700 a month.

## 2. Portfolio Guardrails

Implemented in Action Center → My Rules. Rules are saved separately for each
portfolio and aggregate. Choose Action Center alerts or My Rules only.

**Which changes deserve my attention?** Let each user configure Action Center
rules, severity, notification preferences and snooze periods. Extend the
existing checks for concentration and allocation drift.

Example rules could flag a holding over 8% of portfolio value, one fund
providing over 12% of income, a payout cut over 10%, or monthly income below
$8,000. Other candidates include ETF asset size, a closed-end fund's discount
and a worsening NAV erosion assessment. These thresholds are illustrative.

## 3. Cash Flow Calendar

Implemented in Portfolio → Cash Flow Calendar.

**Will I have cash available when a bill is due?** Combine starting cash,
dividend pay dates, other income and expenses into a rolling 90-day calendar.
Show the daily balance, distinguish estimated payments from confirmed ones,
exclude reinvested dividends and highlight days below a chosen minimum.
Let users try a delayed payment or an unexpected expense.

A month can end with a $500 surplus even when the account is $800 short on
the 12th. Link the low point to the bills and deposits that explain it.

## 4. Investment Decision Journal

**How did my decisions turn out?** Attach a reason, investment thesis,
expected income and return, reasons to reconsider, and a review date to a
purchase or sale. Review outcomes after 30, 90, 180 and 365 days.

For a fund replacement, compare the actual result with keeping the original
investment over the same period. Include both price changes and distributions.
Group outcomes by decision type to reveal patterns over time.

## 5. Options Assignment Calendar

**What would change if my open options were assigned?** Group positions by
account and expiration. Compare potential put assignment cash requirements
with available cash, show shares committed to calls and flag overlapping
commitments. Include upcoming ex-dividend dates for covered calls.

Let users change the assumed underlying prices and preview the resulting
portfolio allocation and estimated distribution income. Keep hypothetical
outcomes separate from recorded trades.
