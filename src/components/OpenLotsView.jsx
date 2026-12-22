import { useMemo, useState } from 'react'
import { formatMoney } from '../utils/money'
import { buildOpenLotMetrics } from '../utils/openLotMetrics'
import { nextLotSort, sortLotRows } from '../utils/lotTableSort'
import LotSortHeader from './LotSortHeader'

const formatMDY = value => {
  const raw = String(value || '')
  const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})$/)
  if (iso) return `${iso[2]}/${iso[3]}/${iso[1]}`
  return value
}

const OPEN_LOT_COLUMNS = [
  { key: 'account', label: 'Account', type: 'string' },
  { key: 'transaction_date', label: 'Acquired', type: 'date' },
  { key: 'shares', label: 'Shares', type: 'number' },
  { key: 'cost_per_share', label: 'Cost / Share', type: 'number' },
  { key: 'cost_basis', label: 'Cost Basis', type: 'number' },
  // Every lot is priced at the holding's one current price, so there is no
  // order to put them in. A sort arrow here would be a button that does nothing.
  { key: 'current_price', label: 'Current Price', sortable: false, tip: 'The holding’s current price. It is the same for every lot, so this column has nothing to sort.' },
  { key: 'market_value', label: 'Market Value', type: 'number' },
  { key: 'gain_loss', label: 'G/L $', type: 'number' },
  { key: 'gain_loss_pct', label: 'G/L %', type: 'number' },
  { key: 'lot_notes', label: 'Lot Notes', type: 'string' },
]

export default function OpenLotsView({ transactions, holding, profiles }) {
  const metrics = useMemo(
    () => buildOpenLotMetrics(transactions, holding),
    [transactions, holding],
  )
  const accountNames = useMemo(
    () => new Map((profiles || []).map(profile => [Number(profile.id), profile.name])),
    [profiles],
  )
  // No sort is the ledger order the lots arrive in: oldest acquisition first.
  const [sort, setSort] = useState(null)
  const rows = useMemo(() => sortLotRows(
    metrics.rows.map(row => ({
      ...row,
      account: row.source_account_name
        || accountNames.get(Number(row.profile_id))
        || `Account ${row.profile_id}`,
      lot_notes: row.raw_notes || row.notes || '',
    })),
    sort,
    OPEN_LOT_COLUMNS,
  ), [metrics, accountNames, sort])
  const basisLabel = holding?.basis_mode === 'broker_adjusted' ? 'Broker-adjusted' : 'Original'
  const pct = value => value == null
    ? '-'
    : `${Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%`
  const shares = value => Number(value || 0).toLocaleString(undefined, { minimumFractionDigits: 3, maximumFractionDigits: 6 })

  const shortfallDetails = metrics.shortfalls.map(item => {
    const { transaction } = item
    const account = transaction.source_account_name || accountNames.get(Number(transaction.profile_id))
    const event = item.is_transfer ? 'transfer out' : 'sale'
    return (
      <div key={transaction.id} style={{ marginTop: '0.35rem' }}>
        <strong>Where to look:</strong> the {formatMDY(transaction.transaction_date) || 'undated'} {event} of {shares(item.sold_shares)} shares
        {account ? ` in ${account}` : ''} is {shares(item.missing_shares)} shares more than the history recorded before it.
        A buy or dividend reinvestment on or before that date is probably missing.
      </div>
    )
  })
  const shortfallSummary = metrics.shortfalls.length > 0 && (
    <div style={{ marginTop: '0.35rem' }}>
      {metrics.shortfall_explains_gap ? 'This accounts for the whole difference. ' : 'This may account for only part of the difference. '}
      Until it is fixed, the missing shares are taken out of later buys, so a later lot can show fewer shares than you bought.
    </div>
  )

  if (metrics.rows.length === 0) {
    return (
      <div className="mh-open-lot-empty">
        No current lots are available from the recorded transactions. The Transaction history view still shows every imported event.
        {shortfallDetails}
        {shortfallSummary}
      </div>
    )
  }

  return (
    <div className="mh-open-lots">
      <div className="mh-open-lot-note">
        Current BUY lots with shares remaining. G/L uses the holding&apos;s current price and the selected <strong>{basisLabel}</strong> basis.
        {metrics.basis_adjusted && (
          <> The broker&apos;s aggregate basis adjustment is allocated proportionally across these lots so the total matches Holdings.</>
        )}
      </div>
      {!metrics.shares_match_holding && (
        <div className="mh-open-lot-warning" role="alert">
          Recorded open lots total {shares(metrics.totals.shares)} shares, but Holdings reports {shares(holding.quantity)}. Lot totals below use the recorded lots and will not be forced to the holding total.
          {shortfallDetails}
          {shortfallSummary}
        </div>
      )}
      <div className="mh-lot-scroll" role="region" aria-label={`${holding.ticker} current open lots`} tabIndex={0}>
        <table className="mh-lot-table mh-open-lot-table">
          <thead>
            <tr>
              {OPEN_LOT_COLUMNS.map(column => (
                <LotSortHeader
                  key={column.key}
                  column={column}
                  sort={sort}
                  onSort={key => setSort(current => nextLotSort(current, key))}
                />
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(row => {
              const positive = row.gain_loss >= 0
              return (
                <tr key={row.id}>
                  <td>{row.account}</td>
                  <td>{formatMDY(row.transaction_date) || '-'}</td>
                  <td>{shares(row.shares)}</td>
                  <td>{formatMoney(row.cost_per_share, { digits: 4, fallback: '-' })}</td>
                  <td>{formatMoney(row.cost_basis, { fallback: '-' })}</td>
                  <td>{formatMoney(row.current_price, { fallback: '-' })}</td>
                  <td>{formatMoney(row.market_value, { fallback: '-' })}</td>
                  <td className={positive ? 'mh-open-lot-positive' : 'mh-open-lot-negative'}>
                    {formatMoney(row.gain_loss, { fallback: '-' })}
                  </td>
                  <td className={positive ? 'mh-open-lot-positive' : 'mh-open-lot-negative'}>{pct(row.gain_loss_pct)}</td>
                  <td title={row.lot_notes || undefined}>{row.lot_notes || '-'}</td>
                </tr>
              )
            })}
          </tbody>
          <tfoot>
            <tr>
              <td colSpan={2}>Open lot total</td>
              <td>{shares(metrics.totals.shares)}</td>
              <td>{metrics.totals.shares > 0 ? formatMoney(metrics.totals.cost_basis / metrics.totals.shares, { digits: 4 }) : '-'}</td>
              <td>{formatMoney(metrics.totals.cost_basis)}</td>
              <td>{formatMoney(holding.current_price)}</td>
              <td>{formatMoney(metrics.totals.market_value)}</td>
              <td className={metrics.totals.gain_loss >= 0 ? 'mh-open-lot-positive' : 'mh-open-lot-negative'}>
                {formatMoney(metrics.totals.gain_loss)}
              </td>
              <td className={metrics.totals.gain_loss >= 0 ? 'mh-open-lot-positive' : 'mh-open-lot-negative'}>
                {pct(metrics.totals.gain_loss_pct)}
              </td>
              <td>{basisLabel} basis</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  )
}
