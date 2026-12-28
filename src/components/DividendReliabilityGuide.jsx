import { reliabilityWeights } from '../utils/dividendReliability'

export default function DividendReliabilityGuide() {
  return (
    <details className="forecast-comparison" style={{ lineHeight: 1.55, maxWidth: '85ch' }}>
      <summary><strong>How scoring works</strong> · Weights, limits and an example</summary>
      <p>High means 85–100, Moderate means 65–84 and Low means 0–64. The score describes past regular payouts per share. It cannot predict the next payment.</p>
      <p><strong>Unscored</strong> means history is unavailable, the payout frequency is unknown or there are fewer than four positive regular payouts in the selected period. Special payouts do not count.</p>
      <p>Each factor earns 0–100 points. The app multiplies each by its weight, divides the sum by the weights used and rounds to the nearest whole number before applying limits.</p>
      <ul style={{ paddingLeft: '1.4rem' }}>
        <li><strong>Amount stability ({reliabilityWeights.stability}%)</strong> starts at 100 and subtracts variability. Variability is the standard deviation of payouts divided by their average, expressed as a percentage.</li>
        <li><strong>Payment consistency ({reliabilityWeights.consistency}%)</strong> is the percentage of expected payments observed. Ten payouts and two possible skips earn 10 ÷ 12 × 100, or 83.3 points.</li>
        <li><strong>Resistance to cuts ({reliabilityWeights.reductions}%)</strong> starts at 100 and subtracts both the percentage of intervals with a drop of at least 5% and the largest such drop in percentage points.</li>
        <li><strong>Timing ({reliabilityWeights.schedule}%)</strong> is the percentage of gaps between ex-dates within 20% of the expected interval. Overdue intervals count as late.</li>
        <li><strong>Forecast accuracy ({reliabilityWeights.forecast}%)</strong> starts at 100 and subtracts total absolute monthly error as a percentage of total forecast dollars. Overestimates and underestimates cannot cancel out.</li>
      </ul>
      <p><strong>Possible skips</strong> include missing and overdue payouts. The app rounds each gap to the nearest number of intervals at the latest payout frequency. A gap of three intervals suggests two skips. After the last ex-date it allows an extra quarter interval before counting a payment as overdue. A schedule change or reporting delay can look like a skip. A special payout that falls where a regular one was due, such as a year-end payout that includes the regular amount, counts as an on-time payment but its amount is left out.</p>
      <p><strong>Frequency</strong> is normally worked out from the spacing of the latest payouts in market data. <strong>Locked</strong> means you chose this ticker's frequency by hand on the Manage Holdings screen, so the score uses your choice instead. <strong>Check locked frequency</strong> appears when the market data's own listings show a different schedule; the score still uses your choice. If the fund has changed its schedule, pick the new frequency there, or clear it to let the app work it out again.</p>
      <p><strong>Omitted</strong> means the forecast carries no weight. Account forecasts need at least three completed full months in the selected period with positive saved forecasts, complete records and no trades in that ticker since capture. Portfolio Builder models always omit forecasts.</p>
      <p><strong>Example without forecasts</strong> — With 80 for stability, 100 for consistency, 70 for resistance to cuts and 100 for timing, the score is (80 × 25 + 100 × 25 + 70 × 20 + 100 × 15) ÷ 85 = 87, or High after rounding.</p>
      <p><strong>Score limits</strong> can lower that 87 to 79 for fewer than six payouts or fewer than 180 days between the first and last payout. One overdue payment caps the score at 69, and two or more cap it at 49. The lowest applicable limit wins.</p>
    </details>
  )
}
