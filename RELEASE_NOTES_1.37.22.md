# Portfolio Tracking Client v1.37.22

Desktop installers for Windows PC, Intel Mac, and Apple Silicon Mac. Risk grades on the Dashboard now show their work: click any grade to see every input and step behind it, worked out with your own numbers so you can check the grade with a calculator.

## New: see how a grade is calculated

Click a holding's grade in the Dashboard holdings table, or the **Portfolio Grade** card, to open its breakdown. It follows the calculation from start to finish:

- **The formula.** How the letter comes from a 0–100 score, how the score is a weighted average of the risk ratios, and the band rules that turn each ratio into a 0–100 sub-score, for ratios where higher is better and where lower is better.
- **Step 1: each ratio from daily prices.** Sharpe, Sortino, Calmar, Omega, Ulcer Index, Max Drawdown and Downside Capture, each shown as its formula and then with this window's numbers filled in:
  - the average and standard deviation of daily returns, and the daily risk-free rate;
  - the drawdown's peak and trough prices, with their dates;
  - the average return on SPY's up and down days, and how many of each.
- **Step 2: score each ratio.** A table with each ratio's value, its Excellent / Good / Fair / Poor bands from Settings, the band it fell in, the sub-score calculation, its weight, and sub-score × weight.
- **Step 3: combine.** The weighted sum written out term by term and divided by the total weight, then rounded to the score.
- **Step 4: the letter.** The A+ to F cutoff ladder with the grade highlighted, why the score lands there, and how many points would reach the next letter.

The **Portfolio Grade** breakdown also covers Capture Ratio, Diversification (effective holdings) and Diversification Ratio. A table lists each holding's weight and daily volatility, so the diversification figures can be checked too. The portfolio is graded as one fund: $1 invested in your holdings at their current value weights, compounded daily.

Grades that are not a normal score explain themselves:

- **N/A** says why the holding was not graded, such as too few daily closes in the selected window. An N/A is never counted as a failing grade.
- **An automatic F** names the rule that set it, such as a last price below $1.00 or a price that never moved.
- A ratio that could not be measured, or whose weight is 0 in Settings, is listed but greyed out with the reason. The remaining weights share its part of the score, and the breakdown says so. NAV Health shows as not part of the Dashboard grade.

**Copy calculation** copies all of the steps as tab-separated text, ready to paste into a spreadsheet and redo the math there.

The breakdown is built by the same code that assigns the grade, so the two always agree. It follows the period selected for the grades, and your bands, weights and cutoffs from Settings.

## Installers

- Windows PC: signed x64 `.exe` installer.
- macOS Intel: x64 `.dmg` installer.
- macOS Apple Silicon: arm64 `.dmg` installer.

Mac installers are not notarized by Apple; first launch may require Open Anyway in System Settings > Privacy & Security.

**Changes since the last release:** https://github.com/pressj01/portfolio-Tracking-client/compare/v1.37.21...v1.37.22
