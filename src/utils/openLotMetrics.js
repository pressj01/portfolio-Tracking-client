const numberOrZero = value => {
  const number = Number(value)
  return Number.isFinite(number) ? number : 0
}

const buyCost = transaction => (
  Math.abs(numberOrZero(transaction.shares)) * numberOrZero(transaction.price_per_share)
  + numberOrZero(transaction.fees)
)

/**
 * Find, for each account, the first sale (or transfer out) that removes more
 * shares than the history recorded before it.
 *
 * The lot replay takes such a shortage out of later BUYs, so the lot that looks
 * wrong can be months after the entry that is actually missing. Expects the
 * ledger order the API returns; same-day order matters.
 */
export function findLotShortfalls(transactions) {
  const accounts = new Map()
  for (const transaction of Array.isArray(transactions) ? transactions : []) {
    const type = String(transaction?.transaction_type || 'BUY').toUpperCase()
    if (transaction?.record_type === 'dividend' || (type !== 'BUY' && type !== 'SELL')) continue
    const key = transaction.profile_id ?? null
    const account = accounts.get(key) || { balance: 0, shortfall: null }
    accounts.set(key, account)
    const shares = Math.abs(numberOrZero(transaction.shares))
    account.balance += type === 'BUY' ? shares : -shares
    if (type === 'SELL' && !account.shortfall && account.balance < -1e-6) {
      account.shortfall = {
        transaction,
        sold_shares: shares,
        missing_shares: -account.balance,
        is_transfer: String(transaction.raw_notes || transaction.notes || '').toLowerCase().includes('[transfer'),
      }
    }
  }
  return [...accounts.values()].map(account => account.shortfall).filter(Boolean)
}

/**
 * Build the broker-style view of the BUY lots that are still open.
 *
 * Transaction history owns the remaining shares for each lot. Holdings owns
 * the selected (original or broker-adjusted) aggregate basis. Brokers do not
 * always export their wash-sale adjustment per lot, so when the lot shares
 * reconcile to the holding we allocate any small aggregate basis difference
 * proportionally. That keeps the lot footer identical to the Holdings row.
 */
export function buildOpenLotMetrics(transactions, holding) {
  const currentPrice = numberOrZero(holding?.current_price)
  const holdingShares = numberOrZero(holding?.quantity)
  const selectedBasis = numberOrZero(holding?.purchase_value)
  const selectedCurrentValue = numberOrZero(holding?.current_value)
  const sourceRows = Array.isArray(transactions) ? transactions : []

  const rows = sourceRows
    .filter(transaction => (
      transaction?.record_type !== 'dividend'
      && String(transaction?.transaction_type || 'BUY').toUpperCase() === 'BUY'
      && numberOrZero(transaction?.shares_remaining) > 1e-9
    ))
    .map(transaction => {
      const originalShares = Math.abs(numberOrZero(transaction.shares))
      const shares = numberOrZero(transaction.shares_remaining)
      const rawBasis = originalShares > 0
        ? buyCost(transaction) * (shares / originalShares)
        : 0
      return {
        ...transaction,
        shares,
        raw_basis: rawBasis,
      }
    })
    .sort((left, right) => {
      const dateOrder = String(left.transaction_date || '').localeCompare(String(right.transaction_date || ''))
      if (dateOrder !== 0) return dateOrder
      return numberOrZero(left.id) - numberOrZero(right.id)
    })

  const lotShares = rows.reduce((sum, row) => sum + row.shares, 0)
  const rawBasis = rows.reduce((sum, row) => sum + row.raw_basis, 0)
  // A caller whose share count was rounded upstream says by how much
  // (`share_tolerance`). Without it, lots recorded to six decimals never
  // reconcile to a holding the Gains & Losses summary reports to four.
  const shareTolerance = Math.max(
    1e-6,
    Math.abs(holdingShares) * 1e-8,
    numberOrZero(holding?.share_tolerance),
  )
  const sharesMatchHolding = rows.length > 0 && Math.abs(lotShares - holdingShares) <= shareTolerance
  const missingLotShares = holdingShares - lotShares
  // An oversold history only explains lots that come up short of the holding.
  const shortfalls = missingLotShares > shareTolerance ? findLotShortfalls(sourceRows) : []
  const shortfallShares = shortfalls.reduce((sum, item) => sum + item.missing_shares, 0)
  const canUseSelectedBasis = sharesMatchHolding && selectedBasis > 0 && rawBasis > 0
  const basisScale = canUseSelectedBasis ? selectedBasis / rawBasis : 1
  const basisAdjusted = canUseSelectedBasis && Math.abs(selectedBasis - rawBasis) >= 0.005
  const rawMarketValue = lotShares * currentPrice
  const canUseSelectedCurrentValue = sharesMatchHolding && selectedCurrentValue > 0 && rawMarketValue > 0
  const marketValueScale = canUseSelectedCurrentValue ? selectedCurrentValue / rawMarketValue : 1

  const measuredRows = rows.map(row => {
    const costBasis = row.raw_basis * basisScale
    const marketValue = row.shares * currentPrice * marketValueScale
    const gainLoss = marketValue - costBasis
    return {
      ...row,
      cost_basis: costBasis,
      cost_per_share: row.shares > 0 ? costBasis / row.shares : 0,
      current_price: currentPrice,
      market_value: marketValue,
      gain_loss: gainLoss,
      gain_loss_pct: costBasis > 0 ? (gainLoss / costBasis) * 100 : null,
    }
  })

  const costBasis = measuredRows.reduce((sum, row) => sum + row.cost_basis, 0)
  const marketValue = measuredRows.reduce((sum, row) => sum + row.market_value, 0)
  const gainLoss = marketValue - costBasis

  return {
    rows: measuredRows,
    basis_adjusted: basisAdjusted,
    shares_match_holding: sharesMatchHolding,
    shortfalls,
    shortfall_explains_gap: shortfalls.length > 0
      && Math.abs(shortfallShares - missingLotShares) <= Math.max(shareTolerance, 1e-5),
    totals: {
      shares: lotShares,
      cost_basis: costBasis,
      market_value: marketValue,
      gain_loss: gainLoss,
      gain_loss_pct: costBasis > 0 ? (gainLoss / costBasis) * 100 : null,
    },
  }
}
