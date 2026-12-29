import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { NavLink } from 'react-router-dom'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { formatMoney, formatMoneyWhole } from '../utils/money'
import {
  useNavAssessment, invalidateNavAssessment, isNavLag, NAV_LAG_EXPLAINER,
  STRATEGY_ANSWER_OPTIONS, strategyInQuestion, useStrategyAnswer,
} from '../utils/navAssessment'
import NavReferenceEditor from '../components/NavReferenceEditor'
import { NavFindingLabel } from '../components/NavFinding'
import '../components/NavAssessment.css'
import { holdingLifetimeReturnParts } from '../utils/lifetimePerformance'
import { useColumnLayout } from '../utils/useColumnLayout'
import { insertMissingKeysAfter } from '../utils/columnLayout'
import ColumnCustomizer from '../components/ColumnCustomizer'
import {
  DEFAULT_THRESHOLD_PER_YEAR, SHORT_RANGE_FLOOR, THRESHOLD_LIMITS,
  formatGapPoints, fundUnderlyingReturn, pointsLabel, rangeYears, thresholdForYears,
} from '../utils/fundUnderlyingReturn'
import { fiveYearLoss as fiveYearLossFor, pts, thresholdAdvice, useThresholdPerYear } from '../utils/overDistributionPreference'
import OverDistributionBadge from '../components/OverDistributionBadge'
import { buildSubcategoryTree, expandSubcategorySelection, indentedName } from '../utils/categoryHierarchy'
import GradeBreakdownModal, { GradeButton } from '../components/GradeBreakdownModal'

// Each view keeps its own column order and hidden set — the views curate
// different columns, so one shared layout would fight itself.
const COLUMN_LAYOUT_KEY = view => `common_info_columns_${view}_v1`
const LOCKED_COLUMNS = ['holding']

// Today's move per ticker. Offered in every view's Columns picker but off until
// the user checks it, so they sit beside Current value and start hidden.
const DAY_CHANGE_COLUMNS = ['dayChange', 'dayChangePct']
const DAY_CHANGE_ADOPTED = [
  { key: 'dayChange', after: 'currentValue', hidden: true },
  { key: 'dayChangePct', after: 'dayChange', hidden: true },
]

// Poll the live quotes fast while the regular session trades, slowly otherwise
// (pre-market, after hours, weekends: the day's change is not moving).
const DAY_CHANGE_POLL_MS = 30000
const DAY_CHANGE_IDLE_MS = 300000

// Where a column added after a user saved their order should land. Without
// this a new column joins the end of that saved order, far from the column it
// belongs beside. Only applied to layouts the user actually saved.
const ADOPTED_COLUMNS = {
  common: [
    { key: 'trVsUnd', after: 'totalProfit' },
    ...DAY_CHANGE_ADOPTED,
  ],
  general: [
    { key: 'unrealizedGain', after: 'currentValue' },
    { key: 'unrealizedPct', after: 'unrealizedGain' },
    { key: 'beta', after: 'unrealizedPct' },
    { key: 'alpha', after: 'beta' },
    { key: 'trVsUnd', after: 'nav', hidden: true },
    ...DAY_CHANGE_ADOPTED,
  ],
  dividends: [
    { key: 'trVsUnd', after: 'nav', hidden: true },
    ...DAY_CHANGE_ADOPTED,
  ],
  returns: [
    { key: 'realizedAllTime', after: 'realizedProfit' },
    { key: 'trVsUnd', after: 'totalProfit', hidden: true },
    ...DAY_CHANGE_ADOPTED,
  ],
}

// Columns every view can add from the Columns picker, even when they are not
// in that view's default set. Common shows TR/Und; the other views hide it
// until the user checks it.
const OPTIONAL_COLUMNS = ['trVsUnd', ...DAY_CHANGE_COLUMNS]

const VIEW_COLUMNS = {
  common: [
    'holding', 'grade', 'shares', 'avgCost', 'currentPrice', 'category', 'subcategory', 'costBasis', 'currentValue', 'dividends',
    'dividendYield', 'estimatedYield', 'dividendGrowth', 'paidForItself', 'totalProfit', 'trVsUnd', 'shareOfPortfolio', 'nav',
  ],
  general: [
    'holding', 'status', 'shares', 'category', 'subcategory', 'shareOfPortfolio',
    'avgCost', 'currentPrice', 'costBasis', 'currentValue', 'unrealizedGain', 'unrealizedPct',
    'beta', 'alpha', 'nav',
  ],
  dividends: [
    'holding', 'shares', 'category', 'subcategory', 'currentValue', 'dividends', 'dividendYield',
    'estimatedYield', 'dividendGrowth', 'paidForItself', 'nextPayment', 'exDividend', 'frequency', 'nav',
  ],
  returns: [
    'holding', 'category', 'subcategory', 'costBasis', 'currentValue', 'divsReceived', 'paidForItself',
    'capitalGain', 'realizedProfit', 'realizedAllTime', 'totalProfit', 'shareOfPortfolio', 'nav',
  ],
}

const VIEW_LABELS = [
  { key: 'common', label: 'Common' },
  { key: 'general', label: 'General' },
  { key: 'dividends', label: 'Dividends' },
  { key: 'returns', label: 'Returns' },
]

const FREQ_LABELS = {
  W: 'Weekly',
  M: 'Monthly',
  Q: 'Quarterly',
  SA: 'Semiannual',
  A: 'Annual',
}

const GRADE_RANK = {
  'A+': 13,
  A: 12,
  'A-': 11,
  'B+': 10,
  B: 9,
  'B-': 8,
  'C+': 7,
  C: 6,
  'C-': 5,
  'D+': 4,
  D: 3,
  'D-': 2,
  F: 1,
}

const SUMMARY_HELP = {
  value: 'Summary card: current market value of the open holdings shown after filters. Cash is not included; Dashboard Portfolio Value is holdings plus cash. The lower line is their active cost basis.',
  totalProfit: 'Summary card: remaining-lot price gain or loss plus dividends received since the oldest remaining lot was bought plus realized gain or loss on shares trimmed from still-open tickers. The percent is that total versus invested/profit basis, not versus current value. Cash and fully sold tickers are not included. This is not the Gains & Losses Total Profit card: that one also counts tickers you have fully sold and every dividend ever recorded, so the two differ.',
  passiveIncome: 'Summary card: estimated next-12-month dividends divided by current holdings value. This is a forward yield on open holdings, not income already received and not yield on cash. The lower line is the dollar estimate.',
}

const COLUMN_HELP = {
  holding: 'Column: security name and ticker. Sold rows are marked Sold and shown with a line through the name.',
  grade: 'Column: composite grade for this ticker over the Dashboard Shared Performance Date Range. Shows a dash or N/A when the selected period cannot produce a grade.',
  status: 'Column: Open means currently held. Sold means fully sold.',
  shares: 'Column: current shares held. Sold rows show 0 because there is no open position.',
  category: 'Column: portfolio category assignment from the Categories page.',
  subcategory: 'Column: portfolio sub-category assignment from the Categories page.',
  costBasis: 'Column: amount invested in the open position. The lower line is average price per share.',
  avgCost: 'Column: average price paid per share.',
  currentValue: 'Column: current market value of the open position. The lower line is current price per share.',
  currentPrice: 'Column: current market price per share.',
  dividends: 'Column: estimated dividends for the next 12 months. The lower line is the annualized dividend per share, not the next single payment.',
  dividendYield: 'Column: upper value is current yield. Lower value is yield on cost.',
  estimatedYield: 'Column: forward yield estimate based on next-12-month dividends and current value.',
  dividendGrowth: 'Column: five-year dividend growth when available from the source data.',
  totalProfit: 'Column: current price gain or loss plus dividends received plus realized profit from sold shares. Dividends and realized profit both count from when your oldest remaining lot was bought, so an earlier position you sold out of before buying back does not carry over.',
  trVsUnd: 'Column: TR/Und is the fund total return divided by its underlying\'s total return over the Shared Performance Date Range, both with distributions reinvested and on the same dates. Changing YTD, 1Y, 5Y, or another market window recomputes it. 100% means the fund matched its underlying (QQQI vs QQQ, for example). The underlying is the fund\'s documented exposure (SOXX for CHPY, a semiconductor fund), not the NAV benchmark box; the box is used only for a fund with no known underlying. The hover says how close a match the underlying is. When the underlying fell or rose less than 2%, a ratio would flip sign or explode, so the cell shows the gap in points instead (+6.8 pts = the fund returned 6.8 points more). N/A with a hover note means the ETF has not been around long enough for that window. Blank for stocks, BDCs and mortgage REITs (companies, not funds tracking an underlying), skipped funds, and Open G/L. This is not Capture Ratio, which is upside vs downside against SPY. A red ▼ Over-distributing badge under the ratio means the fund paid out more than its total return, so its NAV fell by more than the margin for the range (3 pts/yr by default, scaled to the range length); a fund gets a grey Fell with market note instead when its underlying also fell and its total return kept up with it. See Field help for how it is calculated.',
  dayChange: 'Column: how much the share price has moved today — live price minus yesterday’s close, per share. The lower line is what that move means for your position (change × shares held). Refreshes every 30 seconds while the market is open. The footer is the whole visible portfolio’s dollar move today. Sold rows show a dash.',
  dayChangePct: 'Column: today’s price move as a percent of yesterday’s close. Refreshes every 30 seconds while the market is open. The footer is the visible portfolio’s move today as a percent of its value at yesterday’s close. Sold rows show a dash.',
  shareOfPortfolio: 'Column: the holding current value as a percentage of the visible open portfolio value. Sold rows are 0%.',
  paidForItself: 'Column: distributions received on the position you hold now, counted from when its oldest remaining lot was bought, as a percent of original cost. 100% means dividends have paid back the amount invested.',
  nav: 'Column: NAV assessment over the shared date range: published NAV where available, otherwise a price-based estimate, against the reference shown. Funds outside the reviewed list get an inferred type and reference ("auto, inferred"). Include screens the holding automatically; Include (manual) screens it against the benchmark you type in the box, even when its type was not recognized; Skip leaves it out. When the app cannot tell from the fund\'s holdings, name or category whether it sells options, the cell asks "Sells call options?". Details opens the reference guide, where the detected strategy can be corrected. A market decline or reference shortfall alone does not prove destructive erosion.',
  nextPayment: 'Column: next listed dividend payment date.',
  exDividend: 'Column: the listed ex-dividend date.',
  frequency: 'Column: dividend payment frequency.',
  divsReceived: 'Column: lifetime dividends recorded for the holding or sold transaction group.',
  unrealizedGain: 'Column: price gain or loss on the shares still held — current value minus cost basis. Dividends and realized trims are not included. Sold rows show a dash because there is no open position.',
  unrealizedPct: 'Column: unrealized gain as a percent of cost basis. Sold rows show a dash because there is no open position.',
  beta: 'Column: price-return beta over the Dashboard Shared Performance Date Range, measured against whichever of SPY or QQQ the ticker tracks most closely. 1.00 moves with that benchmark; above 1.00 amplifies it. Sold rows show a dash.',
  alpha: 'Column: annualized CAPM alpha over the Dashboard Shared Performance Date Range — return above or below what the ticker beta predicts, against the same benchmark shown in the Beta column. Positive means it beat its own risk exposure. Sold rows show a dash.',
  capitalGain: 'Column: current value minus cost basis for open holdings; proceeds minus cost for sold rows.',
  realizedProfit: 'Column: OUR realized P&L — profit or loss locked in by sales since your oldest remaining lot was bought. Sales from before that point are left out: lots you have already sold off, or an earlier position you sold out of before buying the ticker back, never color the position you hold now. Sold-out rows show every sale. Compare the Realized P&L (all-time) column, which counts every sale the way Snowball does. Hover a cell to see both numbers.',
  realizedAllTime: 'Column: SNOWBALL-STYLE realized P&L — profit or loss from every sale of this ticker, ever, whichever lots are still open and including sales made before you sold out and bought back in. Same first-in-first-out matching and the same sales as ours; only the set of sales counted differs. In a combined view (Owner or an aggregate) each row adds up the accounts that hold the ticker, so it matches those accounts\' own pages and the footer equals their footers added together. Sales made in an account that has since sold out of the ticker are left out, because that account no longer lists it; the hover names them. The footer covers tickers you still own, as Snowball does. Hover a cell to see both numbers and, in a combined view, the split by account.',
}

// Why the two realized columns can disagree on a ticker you still own, with the
// one example that makes it concrete. Kept beside the column help so the Field
// help and the header rollovers cannot drift into describing different rules.
const REALIZED_COMPARE_HELP = 'Both columns use first-in-first-out lots and the same sales. They differ only in which sales count for a ticker you still own. Ours counts sales since your oldest remaining lot was bought, so lots you have already sold off, or an earlier position you sold out of before re-buying, are left out. Snowball counts every sale of the ticker, whichever lots are still open, and its total covers only tickers you still own; a sold-out ticker\'s own row still shows its result. Example: buy in January, sell everything in March at a loss, re-buy in June and still hold. Ours shows the June position only; Snowball also carries the March loss. Commissions are inside our cost and tracked separately by Snowball, so expect a few cents per sale even when the sales match. A sale whose cost cannot be established is counted in neither.'

const REALIZED_FOOTER_TEXT = 'Open tickers only: tickers you have completely sold out of are left out of this total, as Snowball does. A sold-out ticker still shows its own result on its row.'
const REALIZED_FOOTER_HELP = {
  realizedProfit: REALIZED_FOOTER_TEXT,
  realizedAllTime: REALIZED_FOOTER_TEXT,
}

const OVER_DISTRIBUTION_HELP = 'The red ▼ Over-distributing badge under TR/Und means that over the selected range the fund paid out more than it earned. '
  + 'How it is calculated: total return = NAV change + payouts, so payouts = total return − NAV change, and paying out more than the total return is the same as the NAV ending lower. '
  + 'The NAV change uses the fund\'s published NAV when the app has verified it; otherwise its market price, and the hover says it is an estimate. '
  + 'Example: paid out 13.75% while total return was +6.36%, so NAV fell 7.39%. '
  + 'The threshold: a small NAV drop counts as break-even, so payout timing and pricing noise do not trip it. The margin is a rate per year scaled to the range you are viewing: at the default 3 pts/yr it is 1.5 points on 6M, 3 on 1Y and 15 on 5Y, and never below 1 point or below one of the fund\'s payments (from its payment frequency), so an ex-dividend drop at either end of a 1M or 3M range does not count. Switching ranges moves it with you. '
  + 'Change the rate in Over-distribution threshold below Field help, or in Settings. The Dashboard panel previews which holdings would gain or lose the badge before you apply it. 1 to 5 pts/yr is the accurate range. Below 1, noise such as a market price sitting 1–2% from NAV gets flagged; above 5, real erosion goes unflagged (a fund losing 5% of NAV a year is down about 23% after 5 years). 2–3 suits most income funds. '
  + 'Falling markets: a fund\'s NAV falls with its market whatever it pays out. A plain fund owns what its underlying tracks, a put writer also loses on its puts, and a covered-call fund owns what it writes calls on (stocks, gold, bitcoin), with the premium only cushioning part of the drop. So when the underlying named under the ratio fell and the fund\'s own total return (distributions reinvested) kept up with it, a grey Fell with market note appears instead of the red badge. A fund that did worse than its falling market stays red, and so does one that lost NAV while its market was flat or up (for a covered-call fund, where its upside is capped). '
  + 'The market margins grow with the square root of the range, as random swings do: the underlying counts as falling when it lost more than 1 point over a year (0.5 over 3M, 2.2 over 5Y, never below a quarter point), and the fund counts as keeping up when it was no further behind than that, or than 5% of the market\'s fall when the market fell hard (2.3 points when it fell 46%). '
  + 'The hover names what the fund sells (from your answer in its NAV check, its holdings, the app\'s strategy label or covered-call check, or family: every Overlay Shares fund) and gives the month-by-month count: in how many complete months it paid out and its price still fell. It also says what the NAV column found. The two can disagree because they ask different questions: the badge asks whether the fund paid out more than it earned over the range; the NAV column asks whether it kept less capital than its reference after both paid the same cash, in repeated months while the reference was flat or up. '
  + 'An Include (manual) benchmark, used only when a fund has no documented underlying, never excuses a fall: it can be unrelated to the fund. With only one payment in the range (a quarterly payer on 3M, a monthly payer on 1M) the margin is that whole payment, because ex-dividend timing cannot be told apart from over-distributing; a longer range tells you more. '
  + 'Hover the badge for this fund\'s numbers. Not shown for funds younger than the range, or for Open G/L.'

const HELP_ITEMS = [
  { kind: 'Summary card', label: 'Value', body: SUMMARY_HELP.value.replace('Summary card: ', '') },
  { kind: 'Summary card', label: 'Total profit', body: SUMMARY_HELP.totalProfit.replace('Summary card: ', '') },
  { kind: 'Summary card', label: 'Passive income', body: SUMMARY_HELP.passiveIncome.replace('Summary card: ', '') },
  { kind: 'Table column', label: 'Holding', body: COLUMN_HELP.holding.replace('Column: ', '') },
  { kind: 'Table column', label: 'Grade', body: COLUMN_HELP.grade.replace('Column: ', '') },
  { kind: 'Table column', label: 'Status', body: COLUMN_HELP.status.replace('Column: ', '') },
  { kind: 'Table column', label: 'Shares', body: COLUMN_HELP.shares.replace('Column: ', '') },
  { kind: 'Table column', label: 'Average price paid', body: COLUMN_HELP.avgCost.replace('Column: ', '') },
  { kind: 'Table column', label: 'Current share price', body: COLUMN_HELP.currentPrice.replace('Column: ', '') },
  { kind: 'Table column', label: 'Category', body: COLUMN_HELP.category.replace('Column: ', '') },
  { kind: 'Table column', label: 'Sub category', body: COLUMN_HELP.subcategory.replace('Column: ', '') },
  { kind: 'Table column', label: 'Cost basis', body: COLUMN_HELP.costBasis.replace('Column: ', '') },
  { kind: 'Table column', label: 'Current value', body: COLUMN_HELP.currentValue.replace('Column: ', '') },
  { kind: 'Table column', label: 'Dividends', body: COLUMN_HELP.dividends.replace('Column: ', '') },
  { kind: 'Table column', label: 'Dividend yield', body: COLUMN_HELP.dividendYield.replace('Column: ', '') },
  { kind: 'Table column', label: 'Estimated yield', body: COLUMN_HELP.estimatedYield.replace('Column: ', '') },
  { kind: 'Table column', label: 'Dividend growth (5Y)', body: COLUMN_HELP.dividendGrowth.replace('Column: ', '') },
  { kind: 'Table column', label: 'Total profit', body: COLUMN_HELP.totalProfit.replace('Column: ', '') },
  { kind: 'Table column', label: 'TR/Und', body: COLUMN_HELP.trVsUnd.replace('Column: ', '') },
  { kind: 'TR/Und badge', label: 'Over-distributing', body: OVER_DISTRIBUTION_HELP },
  { kind: 'Table column', label: 'Day change $', body: COLUMN_HELP.dayChange.replace('Column: ', '') },
  { kind: 'Table column', label: 'Day change %', body: COLUMN_HELP.dayChangePct.replace('Column: ', '') },
  { kind: 'Table column', label: 'Share in portfolio', body: COLUMN_HELP.shareOfPortfolio.replace('Column: ', '') },
  { kind: 'Table column', label: 'Paid for itself', body: COLUMN_HELP.paidForItself.replace('Column: ', '') },
  { kind: 'Table column', label: 'Next payment', body: COLUMN_HELP.nextPayment.replace('Column: ', '') },
  { kind: 'Table column', label: 'Ex-dividend date', body: COLUMN_HELP.exDividend.replace('Column: ', '') },
  { kind: 'Table column', label: 'Frequency', body: COLUMN_HELP.frequency.replace('Column: ', '') },
  { kind: 'Table column', label: 'Div. received', body: COLUMN_HELP.divsReceived.replace('Column: ', '') },
  { kind: 'Table column', label: 'Unrealized gain', body: COLUMN_HELP.unrealizedGain.replace('Column: ', '') },
  { kind: 'Table column', label: 'Unrealized %', body: COLUMN_HELP.unrealizedPct.replace('Column: ', '') },
  { kind: 'Table column', label: 'Beta', body: COLUMN_HELP.beta.replace('Column: ', '') },
  { kind: 'Table column', label: 'Alpha', body: COLUMN_HELP.alpha.replace('Column: ', '') },
  { kind: 'Table column', label: 'Capital gain', body: COLUMN_HELP.capitalGain.replace('Column: ', '') },
  { kind: 'Table column', label: 'Realized P&L (ours)', body: COLUMN_HELP.realizedProfit.replace('Column: ', '') },
  { kind: 'Table column', label: 'Realized P&L (all-time, Snowball-style)', body: COLUMN_HELP.realizedAllTime.replace('Column: ', '') },
  { kind: 'Ours vs Snowball', label: 'Realized P&L', body: REALIZED_COMPARE_HELP },
  { kind: 'Table column', label: 'NAV assessment', body: COLUMN_HELP.nav.replace('Column: ', '') },
]

function finite(value) {
  if (value === null || value === undefined || value === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

function num(value) {
  return finite(value) ?? 0
}

function text(value, fallback = '--') {
  return value === null || value === undefined || value === '' ? fallback : value
}

function money(value, options = {}) {
  return formatMoney(value, { fallback: '--', ...options })
}

function signedMoney(value, options = {}) {
  if (finite(value) === null) return '--'
  return formatMoney(value, { signed: true, fallback: '--', ...options })
}

function pct(value, options = {}) {
  const n = finite(value)
  if (n === null) return '--'
  const pctValue = n * 100
  const sign = options.signed && pctValue > 0 ? '+' : ''
  return `${sign}${pctValue.toLocaleString(undefined, {
    minimumFractionDigits: options.digits ?? 2,
    maximumFractionDigits: options.digits ?? 2,
  })}%`
}

function wholePct(value, options = {}) {
  return pct(value, { digits: 0, ...options })
}

function shares(value) {
  const n = finite(value)
  if (n === null) return '--'
  return n.toLocaleString(undefined, { maximumFractionDigits: 3 })
}

function latestDate(a, b) {
  if (!a) return b || ''
  if (!b) return a
  return String(a) > String(b) ? a : b
}

function growthDisplay(value) {
  const n = finite(value)
  if (n === null) return '--'
  const ratio = Math.abs(n) > 1 ? n / 100 : n
  return pct(ratio, { signed: true })
}

function valueTone(value) {
  const n = finite(value)
  if (n === null || n === 0) return ''
  return n > 0 ? 'ci-positive' : 'ci-negative'
}

function paidForItselfRatio(source, totalDivs, cost) {
  if (source && Object.prototype.hasOwnProperty.call(source, 'paid_for_itself') && source.paid_for_itself == null) {
    return null
  }
  const fromApi = finite(source?.paid_for_itself)
  if (fromApi !== null) return fromApi
  if (cost > 0) return totalDivs / cost
  return null
}

function pfiTone(value) {
  const n = finite(value)
  if (n === null) return ''
  if (n >= 1) return 'ci-positive'
  if (n >= 0.5) return 'ci-pfi-mid'
  return ''
}

function hasDefinedCategory(row) {
  const name = String(row.categoryName || '').trim()
  if (row.categoryId !== null && row.categoryId !== undefined && row.categoryId !== '') return true
  return Boolean(name && name !== 'Uncategorized' && name !== 'Sold')
}

function hasDefinedSubcategory(row) {
  const name = String(row.subcategoryName || '').trim()
  if (row.subcategoryId !== null && row.subcategoryId !== undefined && row.subcategoryId !== '') return true
  return Boolean(name)
}

// Rollover shared by both realized columns, so whichever one the user hovers
// they get the same side-by-side and the reason the two differ on this row.
function realizedCompareTitle(row) {
  const ours = num(row.realizedProfit)
  const allTime = num(row.realizedAllTime)
  const gap = allTime - ours
  const lines = [
    `Ours (since your oldest remaining lot): ${signedMoney(ours)}`,
    `Snowball-style (every sale, all-time): ${signedMoney(allTime)}`,
  ]
  if (row.sold) {
    lines.push('Sold out: both views count every sale of this ticker, so they agree.')
  } else if (Math.abs(gap) < 0.005) {
    lines.push('They agree: every sale of this ticker happened on your current position.')
  } else {
    lines.push(
      `Difference ${signedMoney(gap)}: sales made before your oldest remaining lot was bought — lots you have since sold off, or a position you sold out of and re-bought. Ours leaves those out; Snowball keeps them.`,
    )
  }
  // Only a combined view sends the per-account split. The row adds the accounts
  // that hold the ticker, so it matches their own pages. An account that has
  // sold out of it no longer lists it, and this rollover is the one place its
  // sales still show in the combined view.
  const accounts = row.sold ? [] : (row.realizedAllTimeAccounts || [])
  const holding = accounts.filter(account => account.holds)
  const soldOut = accounts.filter(account => !account.holds)
  if (holding.length > 1 || soldOut.length) {
    lines.push('All-time by account:')
    holding.forEach(account => {
      lines.push(`  ${account.account}: ${signedMoney(account.realized)}`)
    })
  }
  if (soldOut.length) {
    const soldOutTotal = soldOut.reduce((sum, account) => sum + num(account.realized), 0)
    lines.push(
      `Not counted above (${signedMoney(soldOutTotal)}): ${soldOut.length === 1 ? 'an account' : 'accounts'} in this view that ${soldOut.length === 1 ? 'has' : 'have'} sold out of ${row.ticker} and no longer ${soldOut.length === 1 ? 'lists' : 'list'} it.`,
    )
    soldOut.forEach(account => {
      lines.push(`  ${account.account}: ${signedMoney(account.realized)}`)
    })
  }
  return lines.join('\n')
}

function StackValue({ primary, secondary, tone, title }) {
  return (
    <div className="ci-stack" title={title}>
      <strong className={tone || ''}>{primary}</strong>
      <span>{secondary}</span>
    </div>
  )
}

function MetricCard({ label, value, sub, note, tone, help }) {
  return (
    <div className="summary-card ci-metric-card" title={help}>
      <div className="summary-label">{label}</div>
      <div className={`summary-value ${tone || ''}`}>{value}</div>
      {sub && <div className="summary-sub">{sub}</div>}
      {note && <div className="summary-sub">{note}</div>}
    </div>
  )
}


function flaggedTickers(rows, options, perYear) {
  return rows
    .filter(row => row.navMeta)
    .filter(row => {
      const over = fundUnderlyingReturn(row.navMeta, { ...options, thresholdPerYear: perYear, divFrequency: row.divFrequency }).overDistribution
      return Boolean(over?.counted)
    })
    .map(row => row.ticker)
}

function TickerList({ label, tickers }) {
  if (!tickers.length) return null
  const shown = tickers.slice(0, 12).join(', ')
  return <p><strong>{label}:</strong> {shown}{tickers.length > 12 ? ` and ${tickers.length - 12} more` : ''}</p>
}

// The over-distribution margin, judged on the range being viewed: what it is
// now, what a new value would make it, and which holdings that would change.
function OverDistributionThreshold({ rows, options, perYear, onChange }) {
  const [draft, setDraft] = useState(null)
  const shown = draft ?? pts(perYear)
  const typed = Number(shown)
  const valid = shown !== '' && Number.isFinite(typed)
    && typed >= THRESHOLD_LIMITS.min * 100 && typed <= THRESHOLD_LIMITS.max * 100
  const proposed = valid ? typed / 100 : perYear
  const changed = valid && Math.abs(proposed - perYear) > 1e-9
  const years = rangeYears(options.requestedStart, options.rangeEnd)
  // The range name arrives with the NAV assessment; until then say it is loading.
  const range = options.periodLabel || null
  const margin = thresholdForYears(years, perYear)
  const nextMargin = thresholdForYears(years, proposed)
  const now = useMemo(() => flaggedTickers(rows, options, perYear), [rows, options, perYear])
  const next = useMemo(() => (changed ? flaggedTickers(rows, options, proposed) : now), [rows, options, proposed, changed, now])
  const added = next.filter(ticker => !now.includes(ticker))
  const removed = now.filter(ticker => !next.includes(ticker))
  const advice = thresholdAdvice(proposed)
  const fiveYearLoss = fiveYearLossFor(proposed)
  const apply = () => { onChange(proposed); setDraft(null) }
  const reset = () => { onChange(DEFAULT_THRESHOLD_PER_YEAR); setDraft(null) }

  return (
    <details className="ci-help ci-threshold">
      <summary>
        Over-distribution threshold: {pts(perYear)} pts/yr
        {!options.lifetimeRange && (range ? ` · ${pointsLabel(margin)} on ${range}` : ' · loading the range…')}
      </summary>
      <div className="ci-threshold-body">
        <p>
          The red ▼ Over-distributing badge appears when a fund&apos;s NAV fell by more than this margin over the range you are viewing.
          The margin grows with the range: the rate per year × the range length, never below {pts(SHORT_RANGE_FLOOR)} point or one of the fund&apos;s payments,
          so one ex-dividend drop on a short range does not trip it. Switch ranges and it follows.
        </p>
        {options.lifetimeRange ? (
          <p className="ci-threshold-warn">Open G/L is not a market window, so no badge is shown. Pick a range such as 3M, YTD or 1Y to preview a change.</p>
        ) : (
          <>
            <div className="ci-threshold-controls">
              <label>
                Margin per year
                <input
                  type="number"
                  inputMode="decimal"
                  min={THRESHOLD_LIMITS.min * 100}
                  max={THRESHOLD_LIMITS.max * 100}
                  step="0.5"
                  value={shown}
                  aria-invalid={!valid}
                  onChange={event => setDraft(event.target.value)}
                  onKeyDown={event => { if (event.key === 'Enter' && changed) apply() }}
                />
                pts/yr
              </label>
              <button type="button" className="btn btn-sm" disabled={!changed} onClick={apply}>Apply</button>
              <button
                type="button"
                className="btn btn-sm"
                disabled={perYear === DEFAULT_THRESHOLD_PER_YEAR && draft == null}
                onClick={reset}
              >
                Reset to {pts(DEFAULT_THRESHOLD_PER_YEAR)}
              </button>
            </div>
            {!valid && (
              <p className="ci-threshold-warn">Enter {pts(THRESHOLD_LIMITS.min)} to {pts(THRESHOLD_LIMITS.max)} pts/yr.</p>
            )}
            <p>
              <strong>On {range || 'the selected range'}:</strong> the margin is {pointsLabel(margin)}
              {!rows.length
                ? '. Holdings are still loading, so the flag count will appear in a moment.'
                : ` and ${now.length} holding${now.length === 1 ? ' is' : 's are'} flagged.`}
              {changed && rows.length > 0 && ` At ${pts(proposed)} pts/yr it would be ${pointsLabel(nextMargin)} and ${next.length} would be flagged (${next.length >= now.length ? '+' : ''}${next.length - now.length}).`}
            </p>
            {changed && rows.length > 0 && (
              <>
                <TickerList label="Would lose the badge" tickers={removed} />
                <TickerList label="Would gain the badge" tickers={added} />
                {!added.length && !removed.length && <p>No holding changes on this range. Other ranges may differ.</p>}
              </>
            )}
            <p className={advice.tone === 'warn' ? 'ci-threshold-warn' : 'ci-threshold-ok'}>{advice.text}</p>
            <p>
              What {pts(proposed)} pts/yr lets through: a fund whose NAV shrinks just under {pts(proposed)}% a year is never flagged.
              After 5 years that is about {pts(fiveYearLoss)}% of its NAV gone, and its payouts shrink with it.
              The accurate range is {pts(THRESHOLD_LIMITS.accurateLow)}–{pts(THRESHOLD_LIMITS.accurateHigh)} pts/yr; 2–3 suits most income funds.
            </p>
            <p className="ci-muted">Saved on this computer and used on the Dashboard and Manage Holdings; also in Settings. A fund whose total return kept up with its falling market gets the grey Fell with market note instead.</p>
          </>
        )}
      </div>
    </details>
  )
}

function FieldHelp() {
  const fields = [
    ['Value', 'Current market value of the open holdings shown after filters. Cash is not included; Dashboard Portfolio Value is holdings plus cash. The lower line is their active cost basis.'],
    ['Total profit', 'Remaining-lot price gain or loss plus dividends received since the oldest remaining lot was bought plus realized gain or loss on shares trimmed from still-open tickers. The percent is that total versus invested/profit basis, not versus current value. Cash and fully sold tickers are not included. This is not the Gains & Losses Total Profit card: that one also counts tickers you have fully sold and every dividend ever recorded, so the two differ.'],
    ['Passive income', 'Estimated next-12-month dividends divided by current holdings value. This is a forward yield on open holdings, not income already received and not yield on cash. The lower line is the dollar estimate.'],
    ['Holding', 'Security name and ticker. Sold rows are marked Sold and shown with a line through the name.'],
    ['Status', 'Open means currently held. Sold means fully sold.'],
    ['Shares', 'Current shares held. Sold rows show 0 because there is no open position.'],
    ['Category / Sub category', 'Portfolio category assignment from the Categories page. Sold rows only show a category when the app can still match an assignment for that ticker.'],
    ['Cost basis', 'Amount invested in the open position. The lower line is average price per share.'],
    ['Current value', 'Current market value of the open position. The lower line is current price per share.'],
    ['Dividends', 'Estimated dividends for the next 12 months. The lower line is the annualized dividend per share, not the next single payment.'],
    ['Dividend yield', 'Upper value is current yield. Lower value is yield on cost.'],
    ['Estimated yield', 'Forward yield estimate based on next-12-month dividends and current value.'],
    ['Dividend growth (5Y)', 'Five-year dividend growth when available from the source data.'],
    ['Total profit', 'For each row, current price gain or loss plus dividends received plus realized profit from sold shares.'],
    ['Share in portfolio', 'The holding’s current value as a percentage of the visible open portfolio value. Sold rows are 0%.'],
    ['Paid for itself', 'Lifetime distributions received divided by original cost. 100% means dividends have paid back the amount invested. Blank when there is not enough purchase history to trust the percentage.'],
    ['Next payment', 'Next listed dividend payment date.'],
    ['Ex-dividend date', 'The listed ex-dividend date.'],
    ['Frequency', 'Dividend payment frequency.'],
    ['Div. received', 'Lifetime dividends recorded for the holding or sold transaction group.'],
    ['Capital gain', 'Current value minus cost basis for open holdings; proceeds minus cost for sold rows.'],
    ['Realized P&L', 'Profit or loss already locked in from shares that were sold.'],
    ['NAV', 'Benchmark-adjusted NAV erosion. Auto/Test/Skip chooses whether this ticker is tested. Type a benchmark such as QQQ, SPY, GLD, or BTC-USD to override the default.'],
  ]

  return (
    <details className="ci-help">
      <summary>Field help</summary>
      <div className="ci-help-body">
        {HELP_ITEMS.map(item => (
          <div key={`${item.kind}-${item.label}`}>
            <small>{item.kind}</small>
            <strong>{item.label}</strong>
            <span>{item.body}</span>
          </div>
        ))}
      </div>
    </details>
  )
}

function HoldingCell({ row }) {
  const letters = row.ticker.slice(0, 4)
  return (
    <div className="ci-holding-cell">
      <div className={`ci-logo ${row.sold ? 'ci-logo-sold' : ''}`}>{letters}</div>
      <div className="ci-holding-copy">
        <strong className="ci-holding-name" title={row.description || row.ticker}>
          {row.description || row.ticker}
        </strong>
        <span>
          {row.onTickerClick && !row.sold ? (
            <button type="button" className="ci-ticker-link" onClick={() => row.onTickerClick(row.ticker)}>
              {row.ticker}
            </button>
          ) : row.ticker}
          {row.sold && <em>Sold</em>}
        </span>
      </div>
    </div>
  )
}

// The table cell is a summary. The full reference guide opens in a dialog:
// rendered inside the cell it stretched every row to the editor's height.
function NavReferenceDialog({ meta, onClose }) {
  useEffect(() => {
    const onKey = event => { if (event.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return createPortal(
    <div className="modal-overlay nav-reference-overlay" onClick={onClose}>
      <div
        className="modal-content nav-reference-dialog"
        role="dialog"
        aria-modal="true"
        aria-label={`${meta.ticker} NAV reference`}
        onClick={event => event.stopPropagation()}
      >
        <NavReferenceEditor row={meta} onClose={onClose} />
      </div>
    </div>,
    document.body,
  )
}

// The backend's shared per-fund result (also shown on the NAV Erosion page
// and Screener). A Skip chosen here shows at once, before the reload.
function navCellSummary(meta, scope) {
  if (scope === 'skip' && meta.capital_status !== 'not_applicable') {
    return { label: 'Skipped', tone: 'muted', detail: 'Excluded from the NAV screen' }
  }
  return meta.finding || { label: 'Unconfirmed', tone: 'muted', detail: 'Price history unavailable' }
}

function navReferenceLine(reference) {
  const how = reference.manual ? 'your benchmark'
    : reference.automatic ? (reference.inferred ? 'auto, inferred' : 'auto')
      : reference.legs?.length ? 'chosen' : 'needs one'
  return `${reference.selected || 'No reference'} · ${how}${reference.warning ? ' · review' : ''}`
}

// Asked in the cell only when nothing automatic (reviewed list, disclosed
// option positions, fund name or category) settled the strategy.
function StrategyQuestion({ ticker, answer }) {
  const { value, choose, error } = useStrategyAnswer(ticker, answer)
  return (
    <label className="ci-nav-question" title="The app could not tell from the fund's holdings, name or category. Only funds that sell call options can be labelled covered-call eroders.">
      <span className={error ? 'nav-reference-warning' : undefined}>{error ? 'Not saved — sells calls?' : 'Sells call options?'}</span>
      <select
        aria-label={`Does ${ticker} sell call options?`}
        value={value}
        onChange={event => choose(event.target.value)}
      >
        {STRATEGY_ANSWER_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>
    </label>
  )
}

function NavCell({ row }) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(null)
  const closeEditor = useCallback(() => setEditing(false), [])
  if (row.sold) return <span className="ci-muted">—</span>
  const meta = row.navMeta
  if (!meta?.ticker) {
    return <span className="ci-muted">{row.navStatus === 'disabled' ? 'Choose a date range' : row.navStatus === 'error' ? 'Unavailable' : 'Loading…'}</span>
  }
  const scope = row.navScope || 'auto'
  const summary = navCellSummary(meta, scope)
  const price = meta.price_screen?.status === 'available' ? meta.price_screen : null
  // Inferred types can be wrong, so a holding detected as a stock or cash
  // keeps the menu: Include (manual) screens it anyway.
  const showScope = meta.capital_status !== 'not_applicable' || meta.guidance?.inferred || scope === 'test'
  const benchmark = draft ?? row.navBenchmark ?? ''
  const commitBenchmark = () => {
    if (draft != null && draft.trim().toUpperCase() !== (row.navBenchmark || '')) {
      row.onNavScope?.(row.ticker, 'test', draft)
    }
    setDraft(null)
  }
  const title = [isNavLag(summary) && NAV_LAG_EXPLAINER, summary.reason, summary.reason === price?.reason ? null : price?.reason,
    meta.reference.why].filter(Boolean).join('\n')
  const ask = scope !== 'skip' && meta.capital_status !== 'not_applicable' && strategyInQuestion(meta)
  return (
    <div className="ci-nav-cell" title={title}>
      {ask
        ? <StrategyQuestion ticker={row.ticker} answer={meta.guidance?.strategy_answer} />
        : <NavFindingLabel finding={summary} title="" />}
      <small>{summary.detail}</small>
      <div className="ci-nav-controls">
        {meta.capital_status !== 'not_applicable' && (
          <small className={`ci-nav-ref${meta.reference.warning || !meta.reference.legs?.length ? ' nav-reference-warning' : ''}`}>
            {navReferenceLine(meta.reference)}
          </small>
        )}
        {showScope && (
          <select
            aria-label={`${row.ticker} NAV assessment inclusion`}
            value={scope}
            onChange={event => row.onNavScope?.(row.ticker, event.target.value, row.navBenchmark)}
          >
            <option value="auto">Include</option>
            <option value="test">Include (manual)</option>
            <option value="skip">Skip</option>
          </select>
        )}
        {scope === 'test' && (
          <input
            aria-label={`${row.ticker} Include (manual) benchmark`}
            value={benchmark}
            placeholder={meta.reference.automatic_label || 'Ticker'}
            maxLength={20}
            onChange={event => setDraft(event.target.value.toUpperCase())}
            onBlur={commitBenchmark}
            onKeyDown={event => { if (event.key === 'Enter') event.currentTarget.blur() }}
            title="Benchmark ticker for Include (manual). Leave blank to use the automatic reference."
          />
        )}
        {meta.capital_status !== 'not_applicable' && (
          <button type="button" className="btn btn-sm" onClick={() => setEditing(true)}>Details</button>
        )}
      </div>
      {editing && <NavReferenceDialog meta={meta} onClose={closeEditor} />}
    </div>
  )
}

function buildCategoryLookup(categoryData) {
  const byTicker = new Map()
  const byName = new Map()
  const categories = categoryData?.categories || []

  categories.forEach(category => {
    byName.set(String(category.name || '').toLowerCase(), category.id)
    // Sub-categories nest to any depth: show the whole path, e.g. "Gold › Miners".
    const subById = new Map(buildSubcategoryTree(category.subcategories).ordered
      .map(node => [String(node.id), [...node.path.map(p => p.name), node.name].join(' › ')]))
    ;(category.tickers || []).forEach(ticker => {
      byTicker.set(String(ticker.ticker || '').toUpperCase(), {
        categoryId: category.id,
        categoryName: category.name,
        subcategoryId: ticker.subcategory_id ?? null,
        subcategoryName: ticker.subcategory_id != null ? subById.get(String(ticker.subcategory_id)) : null,
      })
    })
  })

  ;(categoryData?.unallocated || []).forEach(ticker => {
    byTicker.set(String(ticker.ticker || '').toUpperCase(), {
      categoryId: null,
      categoryName: 'Uncategorized',
      subcategoryId: null,
      subcategoryName: null,
    })
  })

  return { byTicker, byName }
}

function activeRow(holding, categoryLookup, totalActiveValue, dividendGrowth) {
  const ticker = String(holding.ticker || '').toUpperCase()
  const growth = dividendGrowth?.[ticker] || {}
  const lookup = categoryLookup.byTicker.get(ticker)
  const fallbackCategoryId = holding.category
    ? categoryLookup.byName.get(String(holding.category).toLowerCase()) ?? null
    : null
  const categoryName = lookup?.categoryName || holding.category || 'Uncategorized'
  const categoryId = lookup?.categoryId ?? fallbackCategoryId
  const subcategoryId = lookup?.subcategoryId ?? holding.subcategory_id ?? null
  const subcategoryName = lookup?.subcategoryName || holding.subcategory || ''

  const quantity = num(holding.quantity)
  const costBasis = num(holding.purchase_value)
  const currentValue = num(holding.current_value)
  const avgCost = quantity > 0 ? costBasis / quantity : num(holding.price_paid)
  const currentPrice = quantity > 0 ? currentValue / quantity : num(holding.current_price)
  const annualDividends = num(holding.estim_payment_per_year)
  const dividendPerShare = quantity > 0 ? annualDividends / quantity : num(holding.div)
  const currentYield = currentValue > 0 ? annualDividends / currentValue : num(holding.current_annual_yield)
  const yieldOnCost = costBasis > 0 ? annualDividends / costBasis : num(holding.annual_yield_on_cost)
  const parts = holdingLifetimeReturnParts(holding)
  const totalDivs = parts.distributions
  const realizedProfit = parts.realized
  // Older backends do not send the all-time figure; fall back to ours so the two
  // columns agree rather than the new one reading as a false zero.
  const realizedAllTime = finite(holding.realized_all_time) ?? realizedProfit
  const capitalGain = parts.gainLoss
  const capitalGainPct = costBasis > 0 ? capitalGain / costBasis : null
  const totalProfit = parts.totalReturnDollar
  const profitBasis = parts.totalReturnBasis || costBasis
  const totalProfitPct = parts.totalReturnRatio
  const shareOfPortfolio = totalActiveValue > 0 ? currentValue / totalActiveValue : 0

  return {
    id: `open-${ticker}`,
    ticker,
    description: holding.description || '',
    status: 'Open',
    sold: false,
    categoryId,
    categoryName,
    subcategoryId,
    subcategoryName,
    quantity,
    costBasis,
    avgCost,
    currentValue,
    currentPrice,
    annualDividends,
    dividendPerShare,
    currentYield,
    yieldOnCost,
    estimatedYield: currentYield,
    dividendGrowth5y: growth.div_growth_5y ?? holding.div_growth_5y ?? holding.dividend_growth_5y ?? holding.dividend_growth_pct ?? null,
    totalDivs,
    capitalGain,
    capitalGainPct,
    realizedProfit,
    realizedAllTime,
    realizedAllTimeAccounts: Array.isArray(holding.realized_all_time_accounts) ? holding.realized_all_time_accounts : [],
    totalProfit,
    totalProfitPct,
    profitBasis,
    shareOfPortfolio,
    paidForItself: paidForItselfRatio(holding, totalDivs, costBasis),
    nextPayment: holding.div_pay_date || '',
    nextPaymentEstimated: !!holding.div_pay_date_estimated,
    exDividend: holding.ex_div_date || '',
    frequency: FREQ_LABELS[String(holding.div_frequency || '').toUpperCase()] || holding.div_frequency || '--',
    divFrequency: holding.div_frequency || null,
    nav_erosion_scope: holding.nav_erosion_scope || 'auto',
    nav_benchmark_override: holding.nav_benchmark_override || '',
  }
}

function soldRows(realizedRows, openTickers, categoryLookup, dividendGrowth = {}) {
  const grouped = new Map()

  ;(realizedRows || []).forEach(row => {
    const ticker = String(row.ticker || '').toUpperCase()
    if (!ticker || openTickers.has(ticker)) return

    const current = grouped.get(ticker) || {
      id: `sold-${ticker}`,
      ticker,
      description: '',
      status: 'Sold',
      sold: true,
      categoryId: null,
      categoryName: 'Sold',
      subcategoryId: null,
      subcategoryName: '',
      quantity: 0,
      sharesSold: 0,
      costBasis: 0,
      avgCost: 0,
      currentValue: 0,
      currentPrice: 0,
      annualDividends: 0,
      dividendPerShare: 0,
      currentYield: null,
      yieldOnCost: null,
      estimatedYield: null,
      dividendGrowth5y: null,
      totalDivs: 0,
      capitalGain: 0,
      capitalGainPct: null,
      realizedProfit: 0,
      realizedAllTime: 0,
      totalProfit: 0,
      totalProfitPct: null,
      profitBasis: 0,
      shareOfPortfolio: 0,
      nextPayment: '',
      exDividend: '',
      frequency: '--',
      sellDate: '',
      proceeds: 0,
    }

    const sharesSold = num(row.shares_sold)
    const cost = num(row.cost_basis)
    const proceeds = num(row.proceeds)
    current.sharesSold += sharesSold
    current.profitBasis += cost
    current.proceeds += proceeds
    current.totalDivs += num(row.divs_received)
    current.capitalGain += num(row.price_gl)
    current.realizedProfit += num(row.price_gl)
    // A sold-out ticker has no current position to scope to: every sale counts
    // under both definitions, so the two columns agree on these rows.
    current.realizedAllTime += num(row.price_gl)
    current.totalProfit += num(row.total_gl)
    current.sellDate = latestDate(current.sellDate, row.sell_date)
    current.currentPrice = num(row.sell_price) || current.currentPrice

    grouped.set(ticker, current)
  })

  return Array.from(grouped.values()).map(row => {
    const lookup = categoryLookup.byTicker.get(row.ticker)
    const growth = dividendGrowth?.[row.ticker] || {}
    const categoryName = lookup?.categoryName || row.categoryName
    const categoryId = lookup?.categoryId ?? row.categoryId
    const subcategoryId = lookup?.subcategoryId ?? row.subcategoryId
    const subcategoryName = lookup?.subcategoryName || row.subcategoryName
    const avgCost = row.sharesSold > 0 ? row.profitBasis / row.sharesSold : 0
    return {
      ...row,
      categoryId,
      categoryName,
      subcategoryId,
      subcategoryName,
      avgCost,
      dividendGrowth5y: growth.div_growth_5y ?? row.dividendGrowth5y,
      capitalGainPct: row.profitBasis > 0 ? row.capitalGain / row.profitBasis : null,
      totalProfitPct: row.profitBasis > 0 ? row.totalProfit / row.profitBasis : null,
      paidForItself: paidForItselfRatio(null, row.totalDivs, row.profitBasis),
    }
  })
}

function dayChangeTitle(row) {
  const lines = [
    `Price ${money(row.livePrice, { digits: 4 })} vs previous close ${money(row.previousClose, { digits: 4 })}`,
  ]
  if (row.quoteTime) lines.push(`Last trade ${row.quoteTime} New York time`)
  if (row.quoteStale) lines.push('Yahoo is not answering right now; this is the last quote received.')
  return lines.join('\n')
}

function DayChangePending({ row }) {
  const label = row.dayChangeStatus === 'loading' ? 'Loading…' : '--'
  const title = row.dayChangeStatus === 'loading' ? 'Fetching today’s quote' : 'No quote available for this ticker'
  return <span className="ci-muted" title={title}>{label}</span>
}

const COLUMN_DEFS = {
  holding: {
    label: 'Holding',
    className: 'ci-holding-column',
    sortValue: row => row.ticker,
    render: row => <HoldingCell row={row} />,
  },
  grade: {
    label: 'Grade',
    sortValue: row => GRADE_RANK[row.grade] || 0,
    render: row => row.grade
      ? <GradeButton grade={row.grade} onClick={() => row.onGradeClick?.(row.ticker)} title={`Show how ${row.ticker}'s grade is calculated`} />
      : <span className="ci-muted">--</span>,
  },
  status: {
    label: 'Status',
    sortValue: row => row.status,
    render: row => <span className={`ci-status ${row.sold ? 'sold' : 'open'}`}>{row.status}</span>,
  },
  shares: {
    label: 'Shares',
    align: 'right',
    sortValue: row => row.quantity,
    render: row => <span>{shares(row.quantity)}</span>,
  },
  category: {
    label: 'Category',
    sortValue: row => row.categoryName,
    render: row => hasDefinedCategory(row) ? text(row.categoryName) : '',
  },
  subcategory: {
    label: 'Sub category',
    sortValue: row => row.subcategoryName,
    render: row => hasDefinedSubcategory(row) ? text(row.subcategoryName) : '',
  },
  costBasis: {
    label: 'Cost basis',
    align: 'right',
    sortValue: row => row.costBasis || row.profitBasis,
    render: row => (
      <StackValue
        primary={money(row.costBasis)}
        secondary={money(row.avgCost, { digits: 4 })}
      />
    ),
  },
  avgCost: {
    label: 'Average price paid',
    align: 'right',
    sortValue: row => row.avgCost,
    render: row => money(row.avgCost, { digits: 4 }),
  },
  currentValue: {
    label: 'Current value',
    align: 'right',
    sortValue: row => row.currentValue,
    render: row => (
      <StackValue
        primary={money(row.currentValue)}
        secondary={money(row.currentPrice, { digits: 4 })}
      />
    ),
  },
  currentPrice: {
    label: 'Current share price',
    align: 'right',
    sortValue: row => row.currentPrice,
    render: row => money(row.currentPrice, { digits: 4 }),
  },
  dividends: {
    label: 'Dividends',
    align: 'right',
    sortValue: row => row.annualDividends,
    render: row => (
      <StackValue
        primary={money(row.annualDividends)}
        secondary={`${money(row.dividendPerShare, { digits: 4 })}/share`}
        title="Estimated dividends for the next 12 months. The lower value is annualized dividend per share, not the next single payment."
      />
    ),
  },
  dividendYield: {
    label: 'Dividend yield',
    align: 'right',
    sortValue: row => row.currentYield ?? -1,
    render: row => (
      <StackValue
        primary={pct(row.currentYield)}
        secondary={pct(row.yieldOnCost)}
      />
    ),
  },
  estimatedYield: {
    label: 'Estimated yield',
    align: 'right',
    sortValue: row => row.estimatedYield ?? -1,
    render: row => (
      <StackValue
        primary={pct(row.estimatedYield)}
        secondary="next 12 mo"
      />
    ),
  },
  dividendGrowth: {
    label: 'Dividend growth (5Y)',
    align: 'right',
    sortValue: row => finite(row.dividendGrowth5y) ?? -999,
    render: row => <span className={valueTone(row.dividendGrowth5y)}>{growthDisplay(row.dividendGrowth5y)}</span>,
  },
  totalProfit: {
    label: 'Total profit',
    align: 'right',
    sortValue: row => row.totalProfit,
    render: row => (
      <StackValue
        primary={signedMoney(row.totalProfit)}
        secondary={pct(row.totalProfitPct, { signed: true })}
        tone={valueTone(row.totalProfit)}
      />
    ),
  },
  trVsUnd: {
    label: 'TR/Und',
    align: 'right',
    sortValue: row => finite(row.trVsUnd?.ratio) ?? -999,
    render: row => {
      const capture = row.trVsUnd || {}
      const ratio = finite(capture.ratio)
      const gap = finite(capture.gap)
      const over = capture.overDistribution
      const flag = over ? <OverDistributionBadge over={over} title={capture.note} ticker={row.ticker} /> : null
      if (ratio === null && gap === null) {
        const unavailable = capture.insufficientHistory || capture.lifetimeRange
        return (
          <div className="ci-stack" title={capture.note}>
            <span className="ci-muted">{unavailable ? 'N/A' : '--'}</span>
            {flag}
          </div>
        )
      }
      return (
        <div className="ci-stack" title={capture.note}>
          <strong className={valueTone(gap)}>{ratio === null ? formatGapPoints(gap) : pct(ratio)}</strong>
          <span>{capture.reference ? `vs ${capture.reference}` : 'vs underlying'}</span>
          {flag}
        </div>
      )
    },
  },
  dayChange: {
    label: 'Day change $',
    align: 'right',
    sortValue: row => (row.sold ? -1e15 : finite(row.dayChangePosition) ?? -1e15),
    render: row => {
      if (row.sold) return <span className="ci-muted">--</span>
      if (finite(row.dayChange) === null) return <DayChangePending row={row} />
      return (
        <StackValue
          primary={signedMoney(row.dayChange, { digits: Math.abs(row.dayChange) < 1 ? 4 : 2 })}
          secondary={`${signedMoney(row.dayChangePosition)} position`}
          tone={valueTone(row.dayChange)}
          title={dayChangeTitle(row)}
        />
      )
    },
  },
  dayChangePct: {
    label: 'Day change %',
    align: 'right',
    sortValue: row => (row.sold ? -1e15 : finite(row.dayChangePct) ?? -1e15),
    render: row => {
      if (row.sold) return <span className="ci-muted">--</span>
      if (finite(row.dayChangePct) === null) return <DayChangePending row={row} />
      return (
        <span className={valueTone(row.dayChangePct)} title={dayChangeTitle(row)}>
          {pct(row.dayChangePct, { signed: true })}
        </span>
      )
    },
  },
  shareOfPortfolio: {
    label: 'Share in portfolio',
    align: 'right',
    sortValue: row => row.shareOfPortfolio,
    render: row => pct(row.shareOfPortfolio),
  },
  paidForItself: {
    label: 'Paid for itself',
    align: 'right',
    sortValue: row => row.paidForItself ?? -1,
    render: row => (
      <span
        className={pfiTone(row.paidForItself)}
        style={{ fontWeight: finite(row.paidForItself) >= 1 ? 700 : 400 }}
        title="Lifetime distributions received as a percent of original cost"
      >
        {pct(row.paidForItself)}
      </span>
    ),
  },
  nextPayment: {
    label: 'Next payment',
    sortValue: row => row.nextPayment,
    render: row => text(`${row.nextPaymentEstimated ? '~' : ''}${row.nextPayment || ''}`),
  },
  exDividend: {
    label: 'Ex-dividend date',
    sortValue: row => row.exDividend,
    render: row => text(row.exDividend),
  },
  frequency: {
    label: 'Frequency',
    sortValue: row => row.frequency,
    render: row => text(row.frequency),
  },
  divsReceived: {
    label: 'Div. received',
    align: 'right',
    sortValue: row => row.totalDivs,
    render: row => money(row.totalDivs),
  },
  // Price gain on the shares still held. A sold row has no open position, so it
  // shows a dash rather than its realized gain under an "unrealized" heading.
  unrealizedGain: {
    label: 'Unrealized gain',
    align: 'right',
    sortValue: row => (row.sold ? 0 : row.capitalGain),
    render: row => (row.sold
      ? <span className="ci-muted">--</span>
      : <span className={valueTone(row.capitalGain)}>{signedMoney(row.capitalGain)}</span>),
  },
  unrealizedPct: {
    label: 'Unrealized %',
    align: 'right',
    sortValue: row => (row.sold ? 0 : (row.capitalGainPct ?? 0)),
    render: row => (row.sold
      ? <span className="ci-muted">--</span>
      : <span className={valueTone(row.capitalGain)}>{pct(row.capitalGainPct, { signed: true })}</span>),
  },
  // Beta and alpha are window-scoped: both come from the grades request, which
  // regresses over the Dashboard's shared performance date range. A sold row has
  // no open position to regress, and the backend only grades held tickers, so it
  // shows a dash rather than a stale figure from when it was still held.
  beta: {
    label: 'Beta',
    align: 'right',
    sortValue: row => (row.sold ? -999 : finite(row.beta) ?? -999),
    render: row => (row.sold || finite(row.beta) === null
      ? <span className="ci-muted">--</span>
      : (
        <span
          style={{ whiteSpace: 'nowrap' }}
          title={row.betaBenchmark ? `Beta vs ${row.betaBenchmark}` : 'Beta'}
        >
          {Number(row.beta).toFixed(2)}
          {row.betaBenchmark && (
            <span className="ci-bench-tag">vs {row.betaBenchmark}</span>
          )}
        </span>
      )),
  },
  alpha: {
    label: 'Alpha',
    align: 'right',
    sortValue: row => (row.sold ? -999 : finite(row.alpha) ?? -999),
    render: row => (row.sold || finite(row.alpha) === null
      ? <span className="ci-muted">--</span>
      : (
        <span
          className={valueTone(row.alpha)}
          title={row.betaBenchmark
            ? `Annualized CAPM alpha vs ${row.betaBenchmark}`
            : 'Annualized CAPM alpha'}
        >
          {pct(row.alpha, { signed: true })}
        </span>
      )),
  },
  capitalGain: {
    label: 'Capital gain',
    align: 'right',
    sortValue: row => row.capitalGain,
    render: row => (
      <StackValue
        primary={signedMoney(row.capitalGain)}
        secondary={pct(row.capitalGainPct, { signed: true })}
        tone={valueTone(row.capitalGain)}
      />
    ),
  },
  realizedProfit: {
    label: 'Realized P&L',
    align: 'right',
    sortValue: row => row.realizedProfit,
    render: row => (
      <span className={valueTone(row.realizedProfit)} title={realizedCompareTitle(row)}>
        {signedMoney(row.realizedProfit)}
      </span>
    ),
  },
  realizedAllTime: {
    label: 'Realized P&L (all-time)',
    align: 'right',
    sortValue: row => row.realizedAllTime,
    render: row => (
      <span className={valueTone(row.realizedAllTime)} title={realizedCompareTitle(row)}>
        {signedMoney(row.realizedAllTime)}
      </span>
    ),
  },
  nav: {
    label: 'NAV assessment',
    align: 'right',
    sortValue: row => row.navCoverage ?? -1,
    render: row => <NavCell row={row} />,
  },
}

const EMPTY_CATEGORY_DATA = { categories: [], unallocated: [] }

async function readJson(responsePromise) {
  const response = await responsePromise
  const data = await response.json()
  if (!response.ok || data?.error) {
    throw new Error(data?.error || 'Request failed')
  }
  return data
}

// Whichever column the user drags into the first slot is the frozen one, so the
// pin follows the layout instead of staying nailed to Holding.
function cellClass(column, index) {
  return [
    column.className,
    index === 0 ? 'ci-frozen-col' : null,
    column.align === 'right' ? 'ci-number' : null,
  ].filter(Boolean).join(' ') || undefined
}

// The footer only totals the columns that have a total. 'Totals' labels the
// first column, unless that column carries a figure of its own.
function footerValue(key, index, totals, filteredRows) {
  switch (key) {
    case 'shares': return shares(filteredRows.reduce((sum, row) => sum + row.quantity, 0))
    case 'costBasis': return money(totals.costBasis)
    case 'currentValue': return money(totals.currentValue)
    case 'dividends': return money(totals.annualIncome)
    case 'dividendYield':
    case 'estimatedYield': return pct(totals.passiveYield)
    case 'unrealizedGain': return signedMoney(totals.unrealizedGain)
    case 'unrealizedPct': return pct(totals.unrealizedPct, { signed: true })
    case 'dayChange': return signedMoney(totals.dayChange)
    case 'dayChangePct': return pct(totals.dayChangePct, { signed: true })
    case 'totalProfit': return signedMoney(totals.visibleTotalProfit)
    case 'realizedProfit': return signedMoney(totals.realizedOurs)
    case 'realizedAllTime': return signedMoney(totals.realizedAllTime)
    case 'paidForItself': return pct(totals.paidForItself)
    case 'divsReceived': return money(filteredRows.reduce((sum, row) => sum + row.totalDivs, 0))
    default: return index === 0 ? 'Totals' : ''
  }
}

/**
 * One view's table, with its own draggable column order.
 *
 * Rendered with key={view} so switching views remounts it: the layout hook
 * reads its saved order once, on mount, and a live component would otherwise
 * carry the previous view's order into the new view's storage key.
 */
function HoldingsOverviewTable({ view, columns, rows, filteredRows, totals, sortKey, sortDir, onSort, onDayChangeShown }) {
  const defaultVisible = new Set(VIEW_COLUMNS[view])
  const layout = useColumnLayout({
    storageKey: COLUMN_LAYOUT_KEY(view),
    columns,
    lockedKeys: LOCKED_COLUMNS,
    defaultLayout: allKeys => {
      const hidden = allKeys.filter(key => !defaultVisible.has(key))
      return hidden.length ? { order: allKeys, hidden } : undefined
    },
    adoptNewKeys: saved => insertMissingKeysAfter(saved, ADOPTED_COLUMNS[view] || []),
  })
  const activeColumns = layout.activeColumns
  // The panel only polls live quotes while a Day change column is on screen.
  const dayChangeShown = activeColumns.some(column => DAY_CHANGE_COLUMNS.includes(column.key))
  useEffect(() => { onDayChangeShown?.(dayChangeShown) }, [dayChangeShown, onDayChangeShown])

  return (
    <>
      <div className="holdings-column-bar">
        <span className="column-bar-hint">
          Drag any header to move that column, or use <strong>Columns</strong> to reorder and
          hide them. Each view remembers its own layout.
        </span>
        <ColumnCustomizer
          layout={layout}
          detailOf={col => (COLUMN_HELP[col.key] || '').replace('Column: ', '')}
          buttonLabel="Columns"
          hint="Drag a row to reorder, or drag a header on the table itself. Uncheck a column to hide it."
        />
      </div>
      <div className="sticky-table-wrap ci-table-wrap">
        <table className="ci-table">
          <thead>
            <tr>
              {activeColumns.map((column, index) => {
                const key = column.key
                const active = sortKey === key
                const help = COLUMN_HELP[key] || `Column: ${column.label}`
                return (
                  <th
                    key={key}
                    className={layout.dragClass(key, cellClass(column, index))}
                    onClick={() => onSort(key)}
                    title={`${help}\nClick to sort by ${column.label}.\nDrag this header to move the column.`}
                    {...layout.dragHandlers(key)}
                  >
                    <span>{column.label}</span>
                    <small>{active ? (sortDir === 'asc' ? '^' : 'v') : ''}</small>
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map(row => (
              <tr
                key={row.id}
                className={row.sold ? 'ci-row-sold' : ''}
              >
                {activeColumns.map((column, index) => (
                  <td key={column.key} className={cellClass(column, index)}>
                    {column.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
          {rows.length > 0 && (
            <tfoot>
              <tr>
                {activeColumns.map((column, index) => (
                  <td key={column.key} className={cellClass(column, index)}>
                    <strong
                      title={REALIZED_FOOTER_HELP[column.key]}
                      className={
                        column.key === 'totalProfit' ? valueTone(totals.visibleTotalProfit)
                          : column.key === 'paidForItself' ? pfiTone(totals.paidForItself)
                            : column.key === 'unrealizedGain' || column.key === 'unrealizedPct'
                              ? valueTone(totals.unrealizedGain)
                              : column.key === 'dayChange' || column.key === 'dayChangePct'
                                ? valueTone(totals.dayChange)
                              : column.key === 'realizedProfit' ? valueTone(totals.realizedOurs)
                                : column.key === 'realizedAllTime' ? valueTone(totals.realizedAllTime)
                                  : ''
                      }
                    >{footerValue(column.key, index, totals, filteredRows)}</strong>
                  </td>
                ))}
              </tr>
            </tfoot>
          )}
        </table>
        {rows.length === 0 && (
          <div className="ci-empty">No holdings match the current filters.</div>
        )}
      </div>
    </>
  )
}

export function CommonInfoPanel({
  embedded = false,
  navRange = '1Y',
  navEnabled = true,
  onTickerClick,
  onNavChange,
  tickerGrades = {},
  tickerRisk = {},
  // The Dashboard already reads /api/holdings (and re-reads it after each
  // market refresh); it passes those rows here so the page asks once. Left
  // undefined, as on the standalone page, the panel reads them itself.
  holdings: sharedHoldings,
  // Same arrangement for /api/categories/data: the Dashboard reads it for its
  // overview and passes it here. Null means its read has not finished yet.
  categoryData: sharedCategoryData,
}) {
  const pf = useProfileFetch()
  const { selection, basisMode } = useProfile()
  const holdingsShared = sharedHoldings !== undefined
  const [holdings, setHoldings] = useState(() => (Array.isArray(sharedHoldings) ? sharedHoldings : []))
  const [gainsLosses, setGainsLosses] = useState(null)
  const categoriesShared = sharedCategoryData !== undefined
  const [ownCategoryData, setCategoryData] = useState(EMPTY_CATEGORY_DATA)
  const categoryData = categoriesShared ? (sharedCategoryData || EMPTY_CATEGORY_DATA) : ownCategoryData
  const [dividendGrowth, setDividendGrowth] = useState({})
  const { data: navAssessment, error: navError } = useNavAssessment(navRange, { enabled: navEnabled })
  const navStatus = !navEnabled ? 'disabled' : navAssessment ? 'ready' : navError ? 'error' : 'loading'
  const coverageMeta = useMemo(() => Object.fromEntries((navAssessment?.results || []).map(row => [row.ticker, row])), [navAssessment])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [view, setView] = useState('common')
  const [showSold, setShowSold] = useState(false)
  const [search, setSearch] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const [subcategoryId, setSubcategoryId] = useState('')
  const [sortKey, setSortKey] = useState('totalProfit')
  const [sortDir, setSortDir] = useState('desc')
  const [gradeTicker, setGradeTicker] = useState(null)
  const closeGradeBreakdown = useCallback(() => setGradeTicker(null), [])
  const searchRef = useRef(null)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError(null)
    Promise.all([
      holdingsShared ? null : readJson(pf('/api/holdings')),
      readJson(pf('/api/gains-losses/summary')),
      categoriesShared ? null : readJson(pf('/api/categories/data')),
    ])
      .then(([holdingRows, glRows, catRows]) => {
        if (!alive) return
        if (!holdingsShared) setHoldings(Array.isArray(holdingRows) ? holdingRows : [])
        setGainsLosses(glRows || null)
        if (!categoriesShared) setCategoryData(catRows || EMPTY_CATEGORY_DATA)
      })
      .catch(err => {
        if (!alive) return
        setError(err.message || 'Failed to load holdings overview')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => { alive = false }
  }, [pf, selection, basisMode, holdingsShared, categoriesShared])

  // Take each new set of shared rows (a refresh's fresh prices) as they come.
  // Local optimistic edits (NAV scope) apply on top until the next set arrives.
  const [syncedSharedHoldings, setSyncedSharedHoldings] = useState(sharedHoldings)
  if (holdingsShared && sharedHoldings !== syncedSharedHoldings) {
    setSyncedSharedHoldings(sharedHoldings)
    setHoldings(Array.isArray(sharedHoldings) ? sharedHoldings : [])
  }

  const growthTickers = useMemo(() => {
    const tickers = new Set()
    holdings.forEach(holding => {
      const ticker = String(holding.ticker || '').trim().toUpperCase()
      if (ticker) tickers.add(ticker)
    })
    ;(gainsLosses?.realized || []).forEach(row => {
      const ticker = String(row.ticker || '').trim().toUpperCase()
      if (ticker) tickers.add(ticker)
    })
    return Array.from(tickers).sort().join(',')
  }, [holdings, gainsLosses])

  useEffect(() => {
    let alive = true
    if (!growthTickers) {
      setDividendGrowth({})
      return () => { alive = false }
    }
    readJson(pf(`/api/holdings/dividend-growth?tickers=${encodeURIComponent(growthTickers)}`))
      .then(data => {
        if (alive) setDividendGrowth(data?.growth || {})
      })
      .catch(() => {
        if (alive) setDividendGrowth({})
      })
    return () => { alive = false }
  }, [pf, growthTickers])

  // Today's move for every open ticker, for the Day change columns. One batched
  // request per poll; every 30 s while the regular session trades, every 5 min
  // otherwise, skipped while the window is hidden, and not at all unless a Day
  // change column is showing (both start hidden).
  const [dayChangeShown, setDayChangeShown] = useState(false)
  const [liveQuotes, setLiveQuotes] = useState({})
  const [liveQuotesStatus, setLiveQuotesStatus] = useState('loading')
  const [liveQuotesStale, setLiveQuotesStale] = useState(false)
  const openTickers = useMemo(() => Array.from(new Set(
    holdings.map(holding => String(holding.ticker || '').trim().toUpperCase()).filter(Boolean),
  )).sort().join(','), [holdings])

  useEffect(() => {
    if (!openTickers) {
      setLiveQuotes({})
      return undefined
    }
    if (!dayChangeShown) return undefined
    let cancelled = false
    let timer = null
    let ctrl = null
    const schedule = ms => { if (!cancelled) timer = setTimeout(poll, ms) }
    function poll() {
      if (typeof document !== 'undefined' && document.hidden) { schedule(DAY_CHANGE_POLL_MS); return }
      ctrl = new AbortController()
      pf(`/api/live-quotes?tickers=${encodeURIComponent(openTickers)}`, { signal: ctrl.signal })
        .then(response => (response.ok ? response.json() : null))
        .then(data => {
          if (cancelled) return
          const quotes = data?.quotes || {}
          if (data) {
            // Keep the last good quote for a ticker Yahoo skipped this round.
            setLiveQuotes(prev => ({ ...prev, ...quotes }))
            setLiveQuotesStale(!!data.stale)
          }
          setLiveQuotesStatus('ready')
          const trading = Object.values(quotes).some(quote => quote?.market_state === 'REGULAR')
          schedule(trading ? DAY_CHANGE_POLL_MS : DAY_CHANGE_IDLE_MS)
        })
        .catch(() => {
          if (cancelled) return
          setLiveQuotesStatus('ready')
          schedule(DAY_CHANGE_IDLE_MS)
        })
    }
    setLiveQuotesStatus('loading')
    poll()
    return () => {
      cancelled = true
      clearTimeout(timer)
      ctrl?.abort()
    }
  }, [pf, openTickers, dayChangeShown])

  const refreshCoverage = useCallback(() => invalidateNavAssessment(), [])

  const updateNavScope = useCallback((ticker, scope, benchmark = '') => {
    const navBenchmark = String(benchmark || '').trim().toUpperCase()
    let previous = null
    setHoldings(prev => prev.map(row => {
      if (row.ticker !== ticker) return row
      previous = { nav_erosion_scope: row.nav_erosion_scope, nav_benchmark_override: row.nav_benchmark_override }
      return { ...row, nav_erosion_scope: scope, nav_benchmark_override: navBenchmark }
    }))
    pf(`/api/holdings/${encodeURIComponent(ticker)}/nav-erosion-scope`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        nav_erosion_scope: scope,
        nav_benchmark_override: navBenchmark,
      }),
    })
      .then(response => readJson(Promise.resolve(response)))
      .then(() => {
        refreshCoverage()
        onNavChange?.()
      })
      .catch(() => {
        if (previous) {
          setHoldings(prev => prev.map(row => (row.ticker === ticker ? { ...row, ...previous } : row)))
        }
        setError(`Could not update ${ticker} NAV test setting.`)
      })
  }, [pf, onNavChange, refreshCoverage])

  const categoryLookup = useMemo(() => buildCategoryLookup(categoryData), [categoryData])
  const [thresholdPerYear, setThresholdPerYear] = useThresholdPerYear()
  const trUndOptions = useMemo(() => ({
    lifetimeRange: !navEnabled,
    requestedStart: navAssessment?.requested_start,
    periodLabel: navAssessment?.period_label,
    rangeEnd: navAssessment?.as_of,
  }), [navEnabled, navAssessment])

  const allRows = useMemo(() => {
    const totalActiveValue = holdings.reduce((sum, holding) => sum + num(holding.current_value), 0)
    const openRows = holdings.map(holding => activeRow(holding, categoryLookup, totalActiveValue, dividendGrowth))
    const openTickers = new Set(openRows.map(row => row.ticker))
    const closedRows = soldRows(gainsLosses?.realized, openTickers, categoryLookup, dividendGrowth)
    const withNav = (row) => {
      const ticker = row.ticker
      const meta = coverageMeta[ticker] || {}
      const risk = tickerRisk[ticker] || {}
      const quote = row.sold ? null : liveQuotes[ticker]
      const dayChange = finite(quote?.change)
      return {
        ...row,
        livePrice: finite(quote?.price),
        previousClose: finite(quote?.previous_close),
        quoteTime: quote?.time || '',
        quoteStale: liveQuotesStale,
        dayChange,
        dayChangePct: finite(quote?.change_pct),
        dayChangePosition: dayChange === null ? null : dayChange * row.quantity,
        dayChangeStatus: liveQuotesStatus,
        onTickerClick,
        onGradeClick: setGradeTicker,
        grade: tickerGrades[ticker]?.grade || null,
        beta: risk.beta ?? null,
        alpha: risk.alpha ?? null,
        betaBenchmark: risk.beta_benchmark || null,
        navScope: row.sold ? 'skip' : (row.nav_erosion_scope || meta.nav_erosion_scope || 'auto'),
        navBenchmark: row.nav_benchmark_override ?? meta.nav_benchmark_override ?? '',
        // Published NAV when verified, otherwise the price-based estimate.
        navCoverage: meta.metrics?.capital_change_rate ?? meta.price_screen?.price_change_rate,
        navMeta: meta,
        navStatus,
        onNavScope: updateNavScope,
        trVsUnd: fundUnderlyingReturn(meta, { ...trUndOptions, thresholdPerYear, divFrequency: row.divFrequency }),
      }
    }
    const rows = showSold ? [...openRows, ...closedRows] : openRows
    return rows.map(withNav)
  }, [holdings, gainsLosses, categoryLookup, dividendGrowth, showSold, coverageMeta, navStatus, trUndOptions, thresholdPerYear, onTickerClick, tickerGrades, tickerRisk, updateNavScope, liveQuotes, liveQuotesStatus, liveQuotesStale])

  const selectedCategory = useMemo(() => {
    if (!categoryId) return null
    return (categoryData.categories || []).find(category => String(category.id) === String(categoryId)) || null
  }, [categoryData, categoryId])

  // A chosen sub-category also matches holdings in the ones nested inside it.
  const subcategoryMatch = useMemo(
    () => expandSubcategorySelection(selectedCategory?.subcategories, subcategoryId ? [subcategoryId] : []),
    [selectedCategory, subcategoryId],
  )

  const filteredRows = useMemo(() => {
    const query = search.trim().toLowerCase()
    return allRows.filter(row => {
      if (categoryId && String(row.categoryId ?? '') !== String(categoryId)) return false
      if (subcategoryId && !subcategoryMatch.has(String(row.subcategoryId ?? ''))) return false
      if (!query) return true
      return (
        row.ticker.toLowerCase().includes(query) ||
        String(row.description || '').toLowerCase().includes(query) ||
        String(row.categoryName || '').toLowerCase().includes(query)
      )
    })
  }, [allRows, categoryId, subcategoryId, subcategoryMatch, search])

  // Every column this view can show, in the order the view defines it. Each one
  // carries its own key so the layout hook and the cells do not have to look it
  // back up out of COLUMN_DEFS. The user's saved order is applied downstream.
  const viewColumns = useMemo(() => {
    const hasCategory = filteredRows.some(hasDefinedCategory)
    const hasSubcategory = filteredRows.some(hasDefinedSubcategory)
    const keys = [...VIEW_COLUMNS[view]]
    OPTIONAL_COLUMNS.forEach(key => {
      if (keys.includes(key)) return
      const anchor = DAY_CHANGE_ADOPTED.find(item => item.key === key)?.after
      const at = anchor ? keys.indexOf(anchor) : -1
      if (at >= 0) keys.splice(at + 1, 0, key)
      else keys.push(key)
    })
    return keys
      .filter(key => key !== 'category' || hasCategory)
      .filter(key => key !== 'subcategory' || hasSubcategory)
      .map(key => ({ key, ...COLUMN_DEFS[key] }))
  }, [filteredRows, view])

  const sortedRows = useMemo(() => {
    const column = COLUMN_DEFS[sortKey] || COLUMN_DEFS.holding
    return [...filteredRows].sort((a, b) => {
      const av = column.sortValue ? column.sortValue(a) : a[sortKey]
      const bv = column.sortValue ? column.sortValue(b) : b[sortKey]
      if (typeof av === 'number' && typeof bv === 'number') {
        return sortDir === 'asc' ? av - bv : bv - av
      }
      const cmp = String(av ?? '').localeCompare(String(bv ?? ''), undefined, { numeric: true, sensitivity: 'base' })
      return sortDir === 'asc' ? cmp : -cmp
    })
  }, [filteredRows, sortKey, sortDir])

  const totals = useMemo(() => {
    const activeRows = filteredRows.filter(row => !row.sold)
    const currentValue = activeRows.reduce((sum, row) => sum + row.currentValue, 0)
    const costBasis = activeRows.reduce((sum, row) => sum + row.costBasis, 0)
    const annualIncome = activeRows.reduce((sum, row) => sum + row.annualDividends, 0)
    const unrealizedGain = activeRows.reduce((sum, row) => sum + row.capitalGain, 0)
    const totalProfit = activeRows.reduce((sum, row) => sum + row.totalProfit, 0)
    // Open tickers only, like Snowball's total: a sold-out ticker's own row still
    // shows its result, but it is not folded into the footer.
    const realizedOurs = activeRows.reduce((sum, row) => sum + row.realizedProfit, 0)
    const realizedAllTime = activeRows.reduce((sum, row) => sum + row.realizedAllTime, 0)
    const profitBasis = activeRows.reduce((sum, row) => sum + (row.profitBasis || row.costBasis), 0)
    // Day change over the open rows that have a quote. The percent is against
    // those rows' value at yesterday's close, so a ticker without a quote does
    // not dilute it.
    const quoted = activeRows.filter(row => finite(row.dayChangePosition) !== null && finite(row.previousClose) !== null)
    const dayChange = quoted.length ? quoted.reduce((sum, row) => sum + row.dayChangePosition, 0) : null
    const priorValue = quoted.reduce((sum, row) => sum + row.previousClose * row.quantity, 0)
    const visibleTotalProfit = filteredRows.reduce((sum, row) => sum + row.totalProfit, 0)
    const passiveYield = currentValue > 0 ? annualIncome / currentValue : null
    const profitPct = profitBasis > 0 ? totalProfit / profitBasis : null
    const pfiRows = filteredRows.filter(row => row.paidForItself != null && (row.profitBasis || row.costBasis) > 0)
    const pfiDivs = pfiRows.reduce((sum, row) => sum + row.totalDivs, 0)
    const pfiCost = pfiRows.reduce((sum, row) => sum + (row.profitBasis || row.costBasis), 0)
    const paidForItself = pfiCost > 0 ? pfiDivs / pfiCost : null
    return {
      currentValue,
      costBasis,
      annualIncome,
      unrealizedGain,
      unrealizedPct: costBasis > 0 ? unrealizedGain / costBasis : null,
      dayChange,
      dayChangePct: dayChange !== null && priorValue > 0 ? dayChange / priorValue : null,
      totalProfit,
      visibleTotalProfit,
      realizedOurs,
      realizedAllTime,
      profitBasis,
      passiveYield,
      profitPct,
      paidForItself,
    }
  }, [filteredRows])

  const handleSort = (key) => {
    if (sortKey === key) {
      setSortDir(dir => dir === 'asc' ? 'desc' : 'asc')
    } else {
      setSortKey(key)
      setSortDir(key === 'holding' ? 'asc' : 'desc')
    }
  }

  const clearFilters = () => {
    setCategoryId('')
    setSubcategoryId('')
    setSearch('')
    searchRef.current?.focus()
  }

  return (
    <div className={embedded ? 'card common-info-embed' : 'page dashboard common-info-page'} id="holdings-overview">
      <div className="ci-header">
        <div>
          <h2 className={embedded ? 'ci-embed-title' : undefined}>{embedded ? 'Holdings overview' : 'Holdings overview'}</h2>
          <p>
            {embedded
              ? 'References are selected automatically. Use Reference help on a row to inspect or change one. NAV assessments follow the shared date range above. Edit lots and DRIP on Holdings.'
              : 'Portfolio holdings with forward income, yields, total profit and sold positions. NAV references are selected automatically; use Reference help to inspect or change one.'}
          </p>
        </div>
        <div className="ci-view-tabs" aria-label="Holdings overview views">
          {VIEW_LABELS.map(item => (
            <button
              key={item.key}
              className={`tr-pbtn${view === item.key ? ' tr-pbtn-active' : ''}`}
              onClick={() => setView(item.key)}
              type="button"
            >
              {item.label}
            </button>
          ))}
          {embedded && (
            <NavLink to="/holdings" className="btn btn-secondary" style={{ fontSize: '0.78rem', padding: '0.28rem 0.65rem' }}>
              Edit on Holdings
            </NavLink>
          )}
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="summary-strip ci-summary-strip">
        <MetricCard
          label="Value"
          value={formatMoneyWhole(totals.currentValue, { fallback: '--' })}
          sub={`${formatMoneyWhole(totals.costBasis, { fallback: '--' })} cost basis`}
          note="Open holdings only — cash not included"
          help={SUMMARY_HELP.value}
        />
        <MetricCard
          label="Total profit"
          value={signedMoney(totals.totalProfit, { digits: 0 })}
          sub={`${pct(totals.profitPct, { signed: true })} vs cost basis`}
          note="Open holdings: price G/L + dividends + realized trims"
          tone={valueTone(totals.totalProfit)}
          help={SUMMARY_HELP.totalProfit}
        />
        <MetricCard
          label="Passive income"
          value={pct(totals.passiveYield)}
          sub={`${formatMoneyWhole(totals.annualIncome, { fallback: '--' })} annually`}
          note="Forward yield on holdings — cash not included"
          tone="ci-positive"
          help={SUMMARY_HELP.passiveIncome}
        />
      </div>

      <div className="ci-toolbar">
        <label className="ci-field">
          <span>Category</span>
          <select
            value={categoryId}
            onChange={event => {
              setCategoryId(event.target.value)
              setSubcategoryId('')
            }}
          >
            <option value="">All categories</option>
            {(categoryData.categories || []).map(category => (
              <option key={category.id} value={category.id}>{category.name}</option>
            ))}
          </select>
        </label>
        <label className="ci-field">
          <span>Sub category</span>
          <select
            value={subcategoryId}
            disabled={!selectedCategory?.subcategories?.length}
            onChange={event => setSubcategoryId(event.target.value)}
          >
            <option value="">All sub categories</option>
            {(selectedCategory?.subcategories || []).map(subcategory => (
              <option key={subcategory.id} value={subcategory.id}>{indentedName(subcategory)}</option>
            ))}
          </select>
        </label>
        <label className="ci-check">
          <input
            type="checkbox"
            checked={showSold}
            onChange={event => setShowSold(event.target.checked)}
          />
          <span>Show sold</span>
        </label>
        <div className="ci-search">
          <input
            ref={searchRef}
            value={search}
            onChange={event => setSearch(event.target.value)}
            placeholder="Search..."
            aria-label="Search holdings"
          />
          {(search || categoryId || subcategoryId) && (
            <button type="button" onClick={clearFilters} title="Clear filters">x</button>
          )}
        </div>
      </div>

      <FieldHelp />
      <OverDistributionThreshold
        rows={sortedRows}
        options={trUndOptions}
        perYear={thresholdPerYear}
        onChange={setThresholdPerYear}
      />

      {loading ? (
        <div className="ci-loading"><span className="spinner" /> Loading holdings overview...</div>
      ) : (
        <HoldingsOverviewTable
          key={view}
          view={view}
          columns={viewColumns}
          rows={sortedRows}
          filteredRows={filteredRows}
          totals={totals}
          sortKey={sortKey}
          sortDir={sortDir}
          onSort={handleSort}
          onDayChangeShown={setDayChangeShown}
        />
      )}

      {gradeTicker && (() => {
        const entry = tickerGrades[gradeTicker] || {}
        const description = allRows.find(row => row.ticker === gradeTicker)?.description
        const periodLabel = entry.breakdown?.period_label
        return (
          <GradeBreakdownModal
            open
            onClose={closeGradeBreakdown}
            title={`${gradeTicker}${description ? ` — ${description}` : ''} · holding grade`}
            subtitle={periodLabel ? `${periodLabel} window` : null}
            grade={entry.grade}
            breakdown={entry.breakdown}
          />
        )
      })()}
    </div>
  )
}

export default function CommonInfo() {
  return <CommonInfoPanel />
}
