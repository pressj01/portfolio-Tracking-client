import React, { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react'
import Plot from '../components/ThemedPlot'
import { useDialog } from '../components/DialogProvider'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useTheme } from '../context/ThemeContext'
import { chartTheme } from '../utils/chartTheme'
import { formatMoney } from '../utils/money'
import {
  carryOverNote,
  copyChangeNote,
  readCarrySelection,
  readExcludedCarryTargets,
  rememberCarrySelection,
  rememberExcludedCarryTargets,
  seedCarrySelections,
} from '../utils/cashFlowCarryOver'

const FREQUENCIES = [
  ['one_time', 'One time'],
  ['weekly', 'Weekly'],
  ['biweekly', 'Every two weeks'],
  ['monthly', 'Monthly'],
  ['quarterly', 'Quarterly'],
  ['semiannual', 'Twice a year'],
  ['annual', 'Annual'],
]

const EXPENSE_CATEGORIES = [
  'Housing', 'Utilities', 'Trash', 'HOA', 'Food', 'Transportation', 'Insurance', 'Healthcare',
  'Debt', 'Taxes', 'Personal', 'Entertainment', 'Travel', 'Giving', 'Subscriptions', 'Cell Phone',
  'Pet Care', 'Home Maintenance', 'Pest Control', 'Childcare', 'Other',
]

const INCOME_CATEGORIES = [
  'Employment', 'Pension', 'Social Security', 'Annuity', 'Rental',
  'Business', 'Other',
]

const SCENARIOS = [
  { key: 'bullish', label: 'Bull', color: '#00c853', detail: 'Distribution growth plus positive market movement' },
  { key: 'neutral', label: 'Neutral', color: '#f9a825', detail: 'Current distributions plus moderate market movement' },
  { key: 'bearish', label: 'Bear', color: '#e05555', detail: 'A larger market decline with a smaller distribution reduction' },
]

function currentMonth() {
  return localDateKey().slice(0, 7)
}

function localDateKey(date = new Date()) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function shiftIsoDate(value, days) {
  if (!value) return ''
  const [year, month, day] = value.split('-').map(Number)
  const date = new Date(Date.UTC(year, month - 1, day))
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

function blankItem(kind, month = currentMonth()) {
  return {
    kind,
    name: '',
    amount: '',
    category: '',
    frequency: 'monthly',
    start_date: `${month}-01`,
    end_date: '',
    // Deliberately blank. Defaulting the due date to the 1st of the viewed
    // month meant every bill anchored to the 1st unless someone noticed and
    // changed it, which then drives every future occurrence and pay-by date.
    due_date: '',
    pay_date: '',
    essential: kind === 'expense',
    tax_rate_pct: kind === 'income' ? 0 : '',
    medicare_deduction: '',
    annual_change_pct: '',
    notes: '',
    active: true,
  }
}

function money(value, digits = 0) {
  return formatMoney(value, { digits, zeroIfInvalid: true })
}

// This month's totals are exact sums of the entry table, which lists cents, and
// Retirement Readiness reads the same figures to the cent. Rounding them to whole
// dollars made one number look like two. Multi-year projections stay whole-dollar
// -- they are modelled, not counted.
const exact = value => money(value, 2)

function movementCopy(value, subject) {
  const number = Number(value || 0)
  if (Math.abs(number) < 0.05) return `${subject} stay about the same`
  return `${subject} ${number > 0 ? 'rise' : 'fall'} ${Math.abs(number).toFixed(1)}%`
}

function statusCopy(status) {
  if (status === 'income_covered') return { label: 'All bills covered by income', tone: 'good' }
  if (status === 'funded_from_principal') return { label: 'Some shares must be sold', tone: 'warn' }
  return { label: 'Portfolio runs out', tone: 'bad' }
}

function SummaryTile({ label, value, sub, detail, tone = '' }) {
  return (
    <div className={`cf-summary-tile ${tone ? `cf-tone-${tone}` : ''}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      {sub && <small>{sub}</small>}
      {detail && <small className="cf-summary-detail">{detail}</small>}
    </div>
  )
}

function CarryOverField({ carry, selected, onToggle, excluded, onToggleExcluded, scopeName, isAggregate }) {
  if (!carry) return null
  if (carry.source_profile_id == null) {
    return (
      <small className="cf-carry-note">
        {isAggregate
          ? 'Expenses added to an aggregate stay here. Add it from one of your own portfolios to carry it over.'
          : `${scopeName} is marked Test / non-owned, so its expenses stay here. You can change that in Manage Portfolios.`}
      </small>
    )
  }
  if (!carry.targets.length) return null
  const open = carry.targets.filter(target => target.state === 'open')
  const visible = open.filter(target => !excluded.includes(target.profile_id))
  const shared = carry.targets.filter(target => target.state === 'shared')
  const borrowed = carry.targets.filter(target => target.state === 'borrowed')
  return (
    <details className="cf-carry" open>
      <summary className="cf-carry-summary">
        Also add to your other portfolios <span>({selected.length} selected)</span>
      </summary>
      <div className="cf-carry-content">
        {visible.length > 0 && (
          <div className="cf-carry-options" role="group" aria-label="Portfolios to copy this expense to">
            {visible.map(target => (
              <label key={target.profile_id}>
                <input
                  type="checkbox"
                  checked={selected.includes(target.profile_id)}
                  onChange={() => onToggle(target.profile_id)}
                />
                <span>{target.name}</span>
              </label>
            ))}
          </div>
        )}
        {shared.length > 0 && (
          <small>Already show this plan&apos;s entries: {shared.map(target => target.name).join(', ')}.</small>
        )}
        {borrowed.length > 0 && (
          <small>
            Follow another plan, so add it there:{' '}
            {borrowed.map(target => `${target.name} (${target.source_label})`).join(', ')}.
          </small>
        )}
        {open.length > 0 && (
          <details className="cf-carry-manage">
            <summary>Manage portfolio list</summary>
            <ul>
              {open.map(target => {
                const action = excluded.includes(target.profile_id) ? 'Restore' : 'Remove'
                return (
                  <li key={target.profile_id}>
                    <span>{target.name}</span>
                    <button
                      type="button"
                      aria-label={action + ' ' + target.name}
                      onClick={() => onToggleExcluded(target.profile_id)}
                    >
                      {action}
                    </button>
                  </li>
                )
              })}
            </ul>
          </details>
        )}
        <small>
          Only portfolios marked User-owned in Manage Portfolios are eligible. Your selections are remembered.
          When you later edit or delete a copy, you choose which of the others change with it.
        </small>
      </div>
    </details>
  )
}

function CopyCheckboxes({ copies, selected, onToggle }) {
  return (
    <div className="cf-carry-options">
      {copies.map(copy => (
        <label key={copy.id}>
          <input
            type="checkbox"
            checked={selected.includes(copy.id)}
            onChange={() => onToggle(copy.id)}
          />
          <span>{copy.name}</span>
        </label>
      ))}
    </div>
  )
}

function LinkedCopiesField({ copies, selected, onToggle }) {
  if (!copies?.length) return null
  return (
    <fieldset className="cf-carry">
      <legend>Also update the copies in</legend>
      <CopyCheckboxes copies={copies} selected={selected} onToggle={onToggle} />
      <small>
        Only what you change here is copied, so anything set differently in another portfolio stays as it is.
        Untick a portfolio to leave its copy alone.
      </small>
    </fieldset>
  )
}

const COPY_ACTIONS = {
  delete: {
    title: 'Delete',
    message: 'This permanently deletes the expense and its payment history. Use "Save off" instead if you may need it again.',
    legend: 'Also delete the copies in',
    confirm: 'Delete',
    busy: 'Deleting...',
  },
  save_off: {
    title: 'Save off',
    message: 'It will be removed from expense totals but kept under Saved expenses so it can be restored later.',
    legend: 'Also save off the copies in',
    confirm: 'Save off',
    busy: 'Saving...',
  },
  restore: {
    title: 'Restore',
    message: 'It will count in expense totals again.',
    legend: 'Also restore the copies in',
    confirm: 'Restore',
    busy: 'Restoring...',
  },
}

function LinkedCopiesDialog({ choice, selected, onToggle, onCancel, onConfirm, busy }) {
  const titleId = useId()
  if (!choice) return null
  const action = COPY_ACTIONS[choice.action]
  return (
    <div className="dialog-overlay" role="presentation" onMouseDown={event => {
      if (event.target === event.currentTarget && !busy) onCancel()
    }}>
      <div className="dialog-box cf-move-box cf-copy-box" role="dialog" aria-modal="true" aria-labelledby={titleId}>
        <h3 id={titleId}>{action.title} &quot;{choice.item.name}&quot;</h3>
        <p>{action.message}</p>
        <fieldset className="cf-carry">
          <legend>{action.legend}</legend>
          <CopyCheckboxes copies={choice.item.linked_copies} selected={selected} onToggle={onToggle} />
          <small>Untick a portfolio to leave its copy alone.</small>
        </fieldset>
        <div className="dialog-buttons">
          <button type="button" className="btn btn-secondary" onClick={onCancel} disabled={busy}>Cancel</button>
          <button
            type="button"
            className={`btn ${choice.action === 'delete' ? 'btn-danger' : 'btn-primary'}`}
            onClick={onConfirm}
            disabled={busy}
          >
            {busy ? action.busy : action.confirm}
          </button>
        </div>
      </div>
    </div>
  )
}

function ItemEditor({ kind, value, onChange, onSubmit, onCancel, saving, extra = null }) {
  // Per-instance ids: Split View can mount this page in both panes, and a
  // label or datalist pointing at a repeated id resolves to the other pane's
  // field.
  const uid = useId()
  const [detailsOpen, setDetailsOpen] = useState(kind === 'income')
  const isEdit = Boolean(value.id)
  const detailsLabel = kind === 'income'
    ? 'Dates, taxes, Medicare and notes'
    : 'Dates, taxes, inflation and notes'
  const categories = kind === 'expense' ? EXPENSE_CATEGORIES : INCOME_CATEGORIES
  const set = (field, next) => onChange({ ...value, [field]: next })
  const setDueDate = next => onChange({
    ...value,
    due_date: next,
    pay_date: shiftIsoDate(next, -2),
  })

  useEffect(() => {
    if (isEdit) setDetailsOpen(true)
  }, [isEdit])

  return (
    <form className="cf-item-editor" onSubmit={onSubmit}>
      {/* Due date sits out here rather than in the details drawer: it anchors
          every future occurrence, and behind a collapsed toggle it silently
          kept whatever the view month defaulted to. */}
      <div className={`cf-quick-fields${kind === 'expense' ? ' cf-has-due' : ''}`}>
        <label className="cf-grow">
          <span>{kind === 'expense' ? 'What do you spend money on?' : 'Income source'}</span>
          <input
            value={value.name}
            onChange={e => set('name', e.target.value)}
            placeholder={kind === 'expense' ? 'Mortgage, groceries, medication...' : 'Pension, salary, rental income...'}
            maxLength={120}
            required
          />
        </label>
        <label>
          <span>Amount</span>
          <div className="cf-money-input">
            <b>$</b>
            <input
              type="number"
              min="0"
              step="0.01"
              value={value.amount}
              onChange={e => set('amount', e.target.value)}
              placeholder="0.00"
              required
            />
          </div>
        </label>
        <label>
          <span>Frequency</span>
          <select value={value.frequency} onChange={e => set('frequency', e.target.value)}>
            {FREQUENCIES.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        {kind === 'expense' && (
          <label>
            <span>Due date</span>
            <input type="date" value={value.due_date || ''} onInput={e => setDueDate(e.target.value)} required />
          </label>
        )}
        <label>
          <span>Category <em>optional</em></span>
          <input
            list={`${uid}-cf-${kind}-categories`}
            value={value.category}
            onChange={e => set('category', e.target.value)}
            placeholder="Choose or type"
          />
          <datalist id={`${uid}-cf-${kind}-categories`}>
            {categories.map(category => <option key={category} value={category} />)}
          </datalist>
        </label>
        <button type="submit" className="btn btn-primary cf-save-item" disabled={saving}>
          {saving ? 'Saving...' : isEdit ? 'Save changes' : kind === 'expense' ? 'Add expense' : 'Add income'}
        </button>
      </div>

      {extra}

      <button
        type="button"
        className="cf-details-toggle"
        onClick={() => setDetailsOpen(open => !open)}
      >
        {detailsOpen ? 'Hide details' : detailsLabel}
      </button>

      {detailsOpen && (
        <div className={kind === 'income' ? 'cf-detail-fields cf-income-details' : 'cf-detail-fields'}>
          {/* Pay by is not `required`: it fills itself in from the due date,
              and a blank required field inside the collapsed drawer would
              block submit with an error the browser cannot even show. */}
          {kind === 'expense' && (
            <label>
              <span>Pay by <em>defaults 2 days early</em></span>
              <input type="date" value={value.pay_date || ''} onInput={e => set('pay_date', e.target.value)} />
            </label>
          )}
          <label>
            <span>{value.frequency === 'one_time' ? 'Active on' : 'Active from'}</span>
            <input type="date" value={value.start_date} onChange={e => set('start_date', e.target.value)} required />
          </label>
          {value.frequency !== 'one_time' && (
            <label>
              <span>Stop after <em>optional</em></span>
              <input type="date" value={value.end_date || ''} onChange={e => set('end_date', e.target.value)} />
            </label>
          )}
          <label>
            <span>Annual change % <em>optional</em></span>
            <input
              type="number"
              min="-100"
              max="100"
              step="0.1"
              value={value.annual_change_pct ?? ''}
              onChange={e => set('annual_change_pct', e.target.value)}
              placeholder={kind === 'expense' ? 'Use plan inflation' : '0'}
            />
          </label>
          {kind === 'income' ? (
            <>
              <label>
                <span>Estimated tax %</span>
                <input
                  type="number"
                  min="0"
                  max="95"
                  step="0.1"
                  value={value.tax_rate_pct ?? ''}
                  onChange={e => set('tax_rate_pct', e.target.value)}
                />
              </label>
              {/* Toggle and amount share one grid cell so the row layout is
                  the same whether or not the amount is showing. */}
              <div className="cf-medicare-field">
                <label
                  className="cf-medicare-toggle"
                  title="Medicare is normally withheld only from Social Security, Railroad Retirement and some pensions"
                >
                  <input
                    type="checkbox"
                    checked={medicareApplies(value)}
                    onChange={e => set('medicare_on', e.target.checked)}
                  />
                  <span>Medicare deduction <em>per payment</em></span>
                </label>
                {medicareApplies(value) ? (
                  <div className="cf-money-input">
                    <b aria-hidden="true">$</b>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={value.medicare_deduction || ''}
                      onChange={e => set('medicare_deduction', e.target.value)}
                      placeholder="0.00"
                      aria-label="Medicare deduction per payment"
                    />
                  </div>
                ) : (
                  <small className="cf-medicare-off">Not deducted. Tick if this payment has Medicare withheld.</small>
                )}
              </div>
            </>
          ) : (
            <label className="cf-check-field">
              <input type="checkbox" checked={Boolean(value.essential)} onChange={e => set('essential', e.target.checked)} />
              <span>Essential expense</span>
            </label>
          )}
          {kind === 'income' && isSocialSecurity(value.category) && !hasAnnualChange(value) && (
            <div className="cf-field-hint" role="note">
              <span>
                Social Security usually rises each year with a cost-of-living adjustment. With Annual change %
                left blank, projections hold this income flat while expenses grow.
              </span>
              <button type="button" className="btn btn-secondary" onClick={() => set('annual_change_pct', '2.5')}>
                Use 2.5%
              </button>
            </div>
          )}
          <label className="cf-notes-field">
            <span>Notes <em>optional</em></span>
            <input value={value.notes || ''} onChange={e => set('notes', e.target.value)} maxLength={1000} />
          </label>
          {isEdit && (
            <button type="button" className="btn btn-secondary" onClick={onCancel}>Cancel editing</button>
          )}
        </div>
      )}
    </form>
  )
}

// Per-table row order and sort choice, remembered on this computer.
const ROW_ORDER_KEY = 'cash_flow_row_order_v1'

function readRowOrderPrefs(key) {
  try {
    const all = JSON.parse(window.localStorage.getItem(ROW_ORDER_KEY)) || {}
    const entry = all[key]
    return entry && typeof entry === 'object' ? entry : {}
  } catch {
    return {}
  }
}

function writeRowOrderPrefs(key, entry) {
  try {
    const all = JSON.parse(window.localStorage.getItem(ROW_ORDER_KEY)) || {}
    all[key] = entry
    window.localStorage.setItem(ROW_ORDER_KEY, JSON.stringify(all))
  } catch {
    // Storage unavailable: the order still applies for this session.
  }
}

const FREQUENCY_RANK = Object.fromEntries(FREQUENCIES.map(([value], index) => [value, index]))

// How many times a year each frequency happens, divided by 12. One-time items
// have no steady monthly cost, so they are left out of per-month figures.
const MONTHLY_FACTOR = {
  weekly: 52 / 12,
  biweekly: 26 / 12,
  monthly: 1,
  quarterly: 1 / 3,
  semiannual: 1 / 6,
  annual: 1 / 12,
}

// Expenses: what the bill costs per month on average. Income: take-home per month.
function monthlyEquivalent(item) {
  const factor = MONTHLY_FACTOR[item.frequency]
  if (factor == null) return null
  const base = item.kind === 'income' ? item.net_amount : item.amount
  return (Number(base) || 0) * factor
}

// Look-ahead colours: three clearly different hues, also used by the category bars.
const ESSENTIAL_COLOR = '#e8833a'
const OPTIONAL_COLOR = '#5b8def'
const INCOME_COLOR = '#2bb673'

const isSocialSecurity = category => /social\s*security/i.test(String(category || ''))

// Medicare premiums are withheld at the source only from Social Security,
// Railroad Retirement and some pensions (e.g. federal annuities). Portfolio
// withdrawals, wages, rent and the like never have Medicare taken out, so the
// deduction field is hidden for them unless the user switches it on.
const isMedicareCategory = category =>
  isSocialSecurity(category) || /pension|railroad/i.test(String(category || ''))

// `medicare_on` is a form-only flag: true/false once the user flips the toggle,
// otherwise derived from the category or an amount already saved on the item.
const medicareApplies = item => (
  item.medicare_on ?? (isMedicareCategory(item.category) || Number(item.medicare_deduction) > 0)
)
const hasAnnualChange = item => item.annual_change_pct !== null && item.annual_change_pct !== undefined && item.annual_change_pct !== ''

const SORT_COLUMNS = {
  essential: { label: 'Essential', type: 'number', value: item => (item.essential ? 0 : 1) },
  monthly: { label: 'Per month', type: 'number', value: item => monthlyEquivalent(item) ?? -1 },
  name: { label: 'Name', type: 'text', value: item => item.name || '' },
  category: { label: 'Category', type: 'text', value: item => item.category || 'Uncategorized' },
  frequency: { label: 'Frequency', type: 'number', value: item => FREQUENCY_RANK[item.frequency] ?? 99 },
  start_date: { label: 'Active from', type: 'text', value: item => item.start_date || '' },
  due: { label: 'Due date', type: 'text', value: item => item.current_due_date || '9999' },
  pay: { label: 'Pay by', type: 'text', value: item => item.current_pay_date || '9999' },
  amount: { type: 'number', value: item => Number(item.amount) || 0 },
  tax: { label: 'Tax rate', type: 'number', value: item => Number(item.tax_rate_pct) || 0 },
  after_tax: { label: 'After tax', type: 'number', value: item => Number(item.after_tax_amount) || 0 },
  medicare: { label: 'Medicare', type: 'number', value: item => Number(item.medicare_deduction) || 0 },
  net: { label: 'Take-home', type: 'number', value: item => Number(item.net_amount) || 0 },
  paid: {
    label: 'Paid',
    type: 'number',
    // Missed payments first, then unpaid, then paid, then nothing due.
    value: item => (item.overdue_due_dates?.length ? -1 : item.current_due_date ? (item.paid ? 1 : 0) : 2),
  },
}

function applyCustomOrder(items, order) {
  if (!order?.length) return items
  const rank = new Map(order.map((id, index) => [String(id), index]))
  return items
    .map((item, index) => ({ item, index }))
    .sort((a, b) => {
      const ra = rank.has(String(a.item.id)) ? rank.get(String(a.item.id)) : Infinity
      const rb = rank.has(String(b.item.id)) ? rank.get(String(b.item.id)) : Infinity
      // New items (not yet in the saved order) keep their original position at the end.
      return ra === rb ? a.index - b.index : ra - rb
    })
    .map(entry => entry.item)
}

function SortHeader({ column, label, sort, onSort, className }) {
  const active = sort?.key === column
  const arrow = active ? (sort.dir === 'asc' ? '▲' : '▼') : '↕'
  return (
    <th
      className={[className, 'cf-sortable', active ? 'cf-sorted' : ''].filter(Boolean).join(' ')}
      aria-sort={active ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none'}
    >
      <button
        type="button"
        onClick={() => onSort(column)}
        title={active
          ? (sort.dir === 'asc' ? 'Sorted ascending — click for descending' : 'Sorted descending — click to return to your custom order')
          : `Sort by ${label}`}
      >
        {label}
        <span className="cf-sort-arrow" aria-hidden="true">{arrow}</span>
      </button>
    </th>
  )
}

function ItemTable({
  kind,
  items,
  orderKey,
  onEdit,
  onDelete,
  onTogglePaid,
  onMove,
  onSaveOff,
  onRestore,
  onHistory,
  emptyMessage = null,
  saved = false,
  readOnly = false,
}) {
  const frequencyLabel = Object.fromEntries(FREQUENCIES)
  const storageKey = `${orderKey || 'default'}|${kind}|${saved ? 'saved' : 'active'}`
  const [prefs, setPrefs] = useState(() => readRowOrderPrefs(storageKey))
  const [prefsKey, setPrefsKey] = useState(storageKey)
  const [dragId, setDragId] = useState(null)
  const [dropTarget, setDropTarget] = useState(null)

  // Switching plans swaps in that plan's remembered order.
  if (prefsKey !== storageKey) {
    setPrefsKey(storageKey)
    setPrefs(readRowOrderPrefs(storageKey))
  }

  const updatePrefs = next => {
    setPrefs(next)
    writeRowOrderPrefs(storageKey, next)
  }

  const sort = prefs.sort && SORT_COLUMNS[prefs.sort.key] ? prefs.sort : null
  const customRows = useMemo(() => applyCustomOrder(items, prefs.order), [items, prefs.order])
  const rows = useMemo(() => {
    if (!sort) return customRows
    const column = SORT_COLUMNS[sort.key]
    const factor = sort.dir === 'desc' ? -1 : 1
    return [...customRows].sort((a, b) => {
      const va = column.value(a)
      const vb = column.value(b)
      const cmp = column.type === 'number'
        ? va - vb
        : String(va).localeCompare(String(vb), undefined, { sensitivity: 'base', numeric: true })
      return cmp * factor
    })
  }, [customRows, sort])

  // Header clicks cycle: ascending → descending → back to your custom order.
  const onSort = key => {
    let nextSort
    if (sort?.key !== key) nextSort = { key, dir: 'asc' }
    else if (sort.dir === 'asc') nextSort = { key, dir: 'desc' }
    else nextSort = null
    updatePrefs({ ...prefs, sort: nextSort })
  }

  // Reordering starts from what is on screen, so a sorted view can be fine-tuned
  // by hand; the result becomes the custom order and the column sort is cleared.
  const moveRow = (id, toIndex) => {
    const ids = rows.map(item => item.id)
    const from = ids.findIndex(x => String(x) === String(id))
    if (from < 0) return
    const clamped = Math.max(0, Math.min(ids.length - 1, toIndex))
    if (clamped === from && !sort) return
    const [moved] = ids.splice(from, 1)
    ids.splice(clamped, 0, moved)
    updatePrefs({ order: ids, sort: null })
  }

  const resetOrder = () => updatePrefs({})

  const totals = useMemo(() => {
    let monthly = 0
    let essential = 0
    let oneTime = 0
    for (const item of items) {
      const value = monthlyEquivalent(item)
      if (value == null) {
        oneTime += 1
        continue
      }
      monthly += value
      if (item.essential) essential += value
    }
    return { monthly, essential, oneTime }
  }, [items])

  const canReorder = !readOnly && rows.length > 1
  const hasCustomOrder = Boolean(prefs.order?.length) || Boolean(sort)

  const onDragStart = (event, item) => {
    setDragId(item.id)
    event.dataTransfer.effectAllowed = 'move'
    try { event.dataTransfer.setData('text/plain', String(item.id)) } catch { /* ignore */ }
    const row = event.currentTarget.closest('tr')
    if (row && event.dataTransfer.setDragImage) event.dataTransfer.setDragImage(row, 16, row.offsetHeight / 2)
  }
  const onDragOver = (event, index) => {
    if (dragId == null) return
    event.preventDefault()
    event.dataTransfer.dropEffect = 'move'
    const rect = event.currentTarget.getBoundingClientRect()
    const after = event.clientY > rect.top + rect.height / 2
    const slot = after ? index + 1 : index
    if (dropTarget !== slot) setDropTarget(slot)
  }
  const onDrop = event => {
    event.preventDefault()
    if (dragId != null && dropTarget != null) {
      const from = rows.findIndex(item => String(item.id) === String(dragId))
      moveRow(dragId, dropTarget > from ? dropTarget - 1 : dropTarget)
    }
    setDragId(null)
    setDropTarget(null)
  }
  const onDragEnd = () => {
    setDragId(null)
    setDropTarget(null)
  }
  const onHandleKey = (event, item, index) => {
    if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
      event.preventDefault()
      moveRow(item.id, index + (event.key === 'ArrowUp' ? -1 : 1))
      const handle = event.currentTarget
      requestAnimationFrame(() => handle.focus())
    }
  }

  if (!items.length) {
    return (
      <div className="cf-empty">
        {emptyMessage || (kind === 'expense'
          ? 'No expenses yet. Add the first bill above—the category is optional.'
          : 'No additional income added. Portfolio income is included automatically.')}
      </div>
    )
  }

  // Columns before "Per month" and after it, so the totals row lines up.
  const leadColumns = (canReorder ? 1 : 0) + 4 + (kind === 'expense' ? 2 : 0) + 1 + (kind === 'income' ? 4 : 0)
  const trailColumns = 1 + (kind === 'expense' ? 1 + (saved ? 0 : 1) : 0)

  return (
    <>
    {(canReorder || hasCustomOrder) && (
      <div className="cf-order-bar">
        <span>
          {sort
            ? `Sorted by ${SORT_COLUMNS[sort.key].label || (kind === 'income' ? 'Amount entered' : 'Amount')} (${sort.dir === 'asc' ? 'ascending' : 'descending'}).`
            : prefs.order?.length ? 'Showing your custom order.' : 'Click a column heading to sort.'}
          {canReorder && ' Drag ⠿ to arrange rows.'}
        </span>
        {hasCustomOrder && (
          <button type="button" onClick={resetOrder}>Reset order</button>
        )}
      </div>
    )}
    <div className="cf-table-wrap">
      <table className="cf-table">
        <thead>
          <tr>
            {canReorder && <th className="cf-drag-col" aria-label="Reorder" />}
            <SortHeader column="name" label="Name" sort={sort} onSort={onSort} />
            <SortHeader column="category" label="Category" sort={sort} onSort={onSort} />
            <SortHeader column="frequency" label="Frequency" sort={sort} onSort={onSort} />
            <SortHeader column="start_date" label="Active from" sort={sort} onSort={onSort} />
            {kind === 'expense' && <SortHeader column="due" label="Due date" sort={sort} onSort={onSort} />}
            {kind === 'expense' && <SortHeader column="pay" label="Pay by" sort={sort} onSort={onSort} />}
            <SortHeader
              column="amount"
              label={kind === 'income' ? 'Amount entered' : 'Amount'}
              sort={sort}
              onSort={onSort}
              className="cf-num"
            />
            {kind === 'income' && (
              <>
                <SortHeader column="medicare" label="Medicare" sort={sort} onSort={onSort} className="cf-num" />
                <SortHeader column="tax" label="Tax rate" sort={sort} onSort={onSort} className="cf-num" />
                <SortHeader column="after_tax" label="After tax" sort={sort} onSort={onSort} className="cf-num" />
                <SortHeader column="net" label="Take-home" sort={sort} onSort={onSort} className="cf-num" />
              </>
            )}
            <SortHeader
              column="monthly"
              label={kind === 'income' ? 'Take-home / mo' : 'Per month'}
              sort={sort}
              onSort={onSort}
              className="cf-num"
            />
            {kind === 'expense' && (
              <SortHeader column="essential" label="Essential" sort={sort} onSort={onSort} className="cf-center" />
            )}
            {kind === 'expense' && !saved && (
              <SortHeader column="paid" label="Paid" sort={sort} onSort={onSort} className="cf-center" />
            )}
            <th aria-label="Actions" />
          </tr>
        </thead>
        <tbody onDrop={canReorder ? onDrop : undefined}>
          {rows.map((item, index) => {
            const rowClass = [
              String(dragId) === String(item.id) ? 'cf-dragging' : '',
              dragId != null && dropTarget === index ? 'cf-drop-before' : '',
              dragId != null && dropTarget === index + 1 && index === rows.length - 1 ? 'cf-drop-after' : '',
            ].filter(Boolean).join(' ')
            return (
              <tr
                key={item.id}
                className={rowClass || undefined}
                onDragOver={canReorder ? event => onDragOver(event, index) : undefined}
              >
                {canReorder && (
                  <td className="cf-drag-col">
                    <span
                      className="cf-drag-handle"
                      role="button"
                      tabIndex={0}
                      draggable
                      onDragStart={event => onDragStart(event, item)}
                      onDragEnd={onDragEnd}
                      onKeyDown={event => onHandleKey(event, item, index)}
                      aria-label={`Move ${item.name}. Use the up and down arrow keys to reorder.`}
                      title="Drag to reorder (or focus and use ↑ / ↓)"
                    >⠿</span>
                  </td>
                )}
                <td>
                  <strong>{item.name}</strong>
                  {item.notes && <small>{item.notes}</small>}
                  {!readOnly && item.linked_copies?.length > 0 && (
                    <small className="cf-linked-copies">
                      Also in {item.linked_copies.map(copy => copy.name).join(', ')}
                    </small>
                  )}
                  {kind === 'income' && !saved && isSocialSecurity(item.category) && !hasAnnualChange(item) && (
                    <small className="cf-hint-inline" title="Edit this income and set Annual change % (about 2.5% is typical) so projections include cost-of-living increases.">
                      No yearly increase set
                    </small>
                  )}
                </td>
                <td>{item.category || 'Uncategorized'}</td>
                <td>{frequencyLabel[item.frequency] || item.frequency}</td>
                <td>{item.start_date}</td>
                {kind === 'expense' && <td className="cf-date">{item.current_due_date || 'Complete'}</td>}
                {kind === 'expense' && <td className="cf-date">{item.current_pay_date || '—'}</td>}
                <td className="cf-num"><strong>{money(item.amount, 2)}</strong></td>
                {kind === 'income' && (
                  <>
                    <td className="cf-num">{item.medicare_deduction ? exact(item.medicare_deduction) : '—'}</td>
                    <td className="cf-num">{Number(item.tax_rate_pct || 0).toFixed(1)}%</td>
                    <td className="cf-num">{exact(item.after_tax_amount)}</td>
                    <td className="cf-num"><strong>{exact(item.net_amount)}</strong></td>
                  </>
                )}
                <td className="cf-num">
                  {monthlyEquivalent(item) == null
                    ? <span className="cf-muted-dash" title="One-time items have no steady monthly cost">One time</span>
                    : exact(monthlyEquivalent(item))}
                </td>
                {kind === 'expense' && (
                  <td className="cf-center">
                    {item.essential
                      ? <span className="cf-essential-mark" title="Essential expense">✓</span>
                      : <span className="cf-muted-dash" title="Optional expense">—</span>}
                  </td>
                )}
                {kind === 'expense' && !saved && (
                  <td className="cf-center">
                    {item.current_due_date ? (
                      <input
                        type="checkbox"
                        checked={Boolean(item.paid)}
                        disabled={readOnly}
                        onChange={e => onTogglePaid(item, e.target.checked)}
                        title={readOnly
                          ? 'Borrowed from another plan — mark it paid there'
                          : `Mark the bill due ${item.current_due_date} as paid`}
                      />
                    ) : (
                      <span className="cf-muted-dash" title="No remaining occurrence">—</span>
                    )}
                    {item.overdue_due_dates?.length > 0 && (
                      <button
                        type="button"
                        className="cf-missed-badge"
                        onClick={() => onHistory?.(item)}
                        title={`Missed: ${item.overdue_due_dates.join(', ')}`}
                      >
                        {item.overdue_due_dates.length} missed
                      </button>
                    )}
                  </td>
                )}
                <td className="cf-actions">
                  {readOnly ? (
                    <>
                      {kind === 'expense' && onHistory && (
                        <button type="button" onClick={() => onHistory(item)}>History</button>
                      )}
                      <span className="cf-muted-dash" title="Borrowed from another plan — edit it there">Borrowed</span>
                    </>
                  ) : (
                    <>
                      {!saved && <button type="button" onClick={() => onEdit(item)}>Edit</button>}
                      {kind === 'expense' && onHistory && (
                        <button type="button" onClick={() => onHistory(item)}>History</button>
                      )}
                      {onMove && <button type="button" onClick={() => onMove(item)}>Move</button>}
                      {!saved && onSaveOff && (
                        <button type="button" onClick={() => onSaveOff(item)}>Save off</button>
                      )}
                      {saved && onRestore && (
                        <button type="button" onClick={() => onRestore(item)}>Restore</button>
                      )}
                      <button type="button" className="cf-delete" onClick={() => onDelete(item)}>Delete</button>
                    </>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
        <tfoot>
          <tr className="cf-total-row">
            <td colSpan={leadColumns}>
              <strong>Total</strong>
              <small>
                {rows.length} {rows.length === 1 ? 'item' : 'items'}
                {kind === 'expense' && ` · Essential ${exact(totals.essential)} / mo`}
                {totals.oneTime > 0 && ` · ${totals.oneTime} one-time not included`}
              </small>
            </td>
            <td className="cf-num"><strong>{exact(totals.monthly)}</strong></td>
            <td colSpan={trailColumns} />
          </tr>
        </tfoot>
      </table>
    </div>
    </>
  )
}

function BackupPanel({
  itemCount,
  borrowed,
  busy,
  note,
  errors,
  mode,
  onModeChange,
  fileName,
  onFileChange,
  onExport,
  onImport,
  inputRef,
  disabled,
}) {
  return (
    <section className="cf-entry-panel cf-backup-panel">
      <div className="cf-section-head">
        <div>
          <span className="cf-section-kicker">Backup</span>
          <h2>Save or restore this plan</h2>
          <small className="cf-rollover-note">
            Every expense you type in lives only in this app&apos;s database. Download a copy after you change anything you would not want to re-enter.
          </small>
        </div>
        <strong>{itemCount} saved {itemCount === 1 ? 'entry' : 'entries'}</strong>
      </div>

      <div className="cf-backup-grid">
        <div className="cf-backup-card">
          <h3>Download a copy</h3>
          <div className="cf-backup-actions">
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onExport('json')}
              disabled={disabled || Boolean(busy)}
            >
              {busy === 'json' ? 'Preparing...' : 'Download backup (.json)'}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => onExport('csv')}
              disabled={disabled || Boolean(busy)}
            >
              {busy === 'csv' ? 'Preparing...' : 'Download spreadsheet (.csv)'}
            </button>
          </div>
          <ul className="cf-backup-facts">
            <li>
              <b>.json</b> is the full backup: expenses, additional income, saved-off entries,
              paid checkmarks, per-month edits and the assumptions below.
            </li>
            <li>
              <b>.csv</b> opens in Excel for reviewing or bulk editing. Entries only—paid history
              and assumptions are not in it.
            </li>
          </ul>
        </div>

        <form className="cf-backup-card" onSubmit={onImport}>
          <h3>Restore from a file</h3>
          {borrowed ? (
            <p className="cf-backup-blocked">
              This plan borrows its entries from another selection, so they are read-only here.
              Switch to that selection to import.
            </p>
          ) : (
            <>
              <label className="cf-backup-file">
                <span>Backup file <em>.json or .csv</em></span>
                <input
                  ref={inputRef}
                  type="file"
                  accept=".json,.csv,application/json,text/csv"
                  onChange={onFileChange}
                  disabled={disabled || Boolean(busy)}
                />
              </label>
              <div className="cf-backup-modes">
                <label>
                  <input
                    type="radio"
                    name="cf-import-mode"
                    value="add"
                    checked={mode === 'add'}
                    onChange={() => onModeChange('add')}
                  />
                  <span>
                    <b>Add to this plan</b>
                    Keeps what is here. Entries that already match are skipped.
                  </span>
                </label>
                <label>
                  <input
                    type="radio"
                    name="cf-import-mode"
                    value="replace"
                    checked={mode === 'replace'}
                    onChange={() => onModeChange('replace')}
                  />
                  <span>
                    <b>Replace everything</b>
                    Deletes this plan&apos;s entries first, then loads the file. A .json backup also
                    restores the saved assumptions.
                  </span>
                </label>
              </div>
              <button
                type="submit"
                className="btn btn-primary"
                disabled={disabled || Boolean(busy) || !fileName}
              >
                {busy === 'import' ? 'Importing...' : 'Import file'}
              </button>
              {fileName && <small className="cf-backup-filename">Selected: {fileName}</small>}
            </>
          )}
        </form>
      </div>

      {note && <div className="cf-backup-note">{note}</div>}
      {errors.length > 0 && (
        <div className="cf-backup-errors">
          <strong>Nothing was imported. Fix these entries and try again:</strong>
          <ul>{errors.map((message, index) => <li key={index}>{message}</li>)}</ul>
        </div>
      )}
    </section>
  )
}

function formatPaidAt(value) {
  if (!value) return ''
  // SQLite CURRENT_TIMESTAMP is UTC without a zone marker.
  const parsed = new Date(`${String(value).replace(' ', 'T')}Z`)
  return Number.isNaN(parsed.getTime()) ? String(value) : parsed.toLocaleDateString()
}

function PaymentHistoryDialog({ item, readOnly, busyDate, onMarkPaid, onClose }) {
  if (!item) return null
  const missed = item.overdue_due_dates || []
  const history = item.payment_history || []
  return (
    <div className="dialog-overlay" role="presentation" onMouseDown={event => {
      if (event.target === event.currentTarget) onClose()
    }}>
      <div className="dialog-box cf-move-box cf-history-box" role="dialog" aria-modal="true" aria-labelledby="cf-history-title">
        <h3 id="cf-history-title">Payment history: {item.name}</h3>
        {missed.length > 0 ? (
          <>
            <p>
              These due dates from the last 90 days passed without being checked off.
              {readOnly && ' This bill is borrowed from another plan, so mark them paid there.'}
            </p>
            <ul className="cf-history-list cf-history-missed">
              {missed.map(dueDate => (
                <li key={dueDate}>
                  <span>Due <strong>{dueDate}</strong></span>
                  {!readOnly && (
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => onMarkPaid(item, dueDate)}
                      disabled={busyDate === dueDate}
                    >
                      {busyDate === dueDate ? 'Saving...' : 'Mark paid'}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p>No missed payments. Bills count as missed once you have checked off at least one payment for them.</p>
        )}
        <strong className="cf-history-heading">Recently paid</strong>
        {history.length ? (
          <ul className="cf-history-list">
            {history.map(entry => (
              <li key={entry.due_date}>
                <span>Due {entry.due_date}</span>
                <small>Checked off {formatPaidAt(entry.paid_at)}</small>
              </li>
            ))}
          </ul>
        ) : (
          <p>Nothing has been checked off for this bill yet.</p>
        )}
        <div className="dialog-buttons">
          <button type="button" className="btn btn-primary" onClick={onClose} autoFocus>Close</button>
        </div>
      </div>
    </div>
  )
}

function MoveCashFlowItemDialog({
  item,
  profiles,
  aggregates,
  sourceName,
  targetDestination,
  onTargetChange,
  onCancel,
  onMove,
  moving,
}) {
  if (!item) return null
  const itemType = item.kind === 'income' ? 'additional income' : 'expense'
  return (
    <div className="dialog-overlay" role="presentation" onMouseDown={event => {
      if (event.target === event.currentTarget && !moving) onCancel()
    }}>
      <div className="dialog-box cf-move-box" role="dialog" aria-modal="true" aria-labelledby="cf-move-title">
        <h3 id="cf-move-title">Move {itemType} to another account</h3>
        <p>
          <strong>{item.name}</strong> will be removed from {sourceName} and added to the destination
          account&apos;s monthly cash-flow plan. Its dates, notes, saved status, and any payment history will move with it.
          {item.linked_copies?.length > 0 && ' It stops being linked to its copies, which stay where they are.'}
        </p>
        <label>
          <span>Destination account</span>
          <select value={targetDestination} onChange={event => onTargetChange(event.target.value)} autoFocus>
            <option value="">Choose an account...</option>
            {profiles.length > 0 && (
              <optgroup label="Individual accounts">
                {profiles.map(profile => (
                  <option key={`profile:${profile.id}`} value={`profile:${profile.id}`}>{profile.name}</option>
                ))}
              </optgroup>
            )}
            {aggregates.length > 0 && (
              <optgroup label="Aggregate accounts">
                {aggregates.map(aggregate => (
                  <option key={`aggregate:${aggregate.id}`} value={`aggregate:${aggregate.id}`}>
                    {aggregate.name}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
          <small>No account is selected automatically.</small>
        </label>
        <div className="dialog-buttons">
          <button type="button" className="btn btn-secondary" onClick={onCancel} disabled={moving}>Cancel</button>
          <button type="button" className="btn btn-primary" onClick={onMove} disabled={!targetDestination || moving}>
            {moving ? 'Moving...' : `Move ${item.kind === 'income' ? 'income' : 'expense'}`}
          </button>
        </div>
      </div>
    </div>
  )
}

function ScenarioOutcome({ result, horizonYears, surplusMode }) {
  if (!result) return <div className="cf-outcome cf-outcome-empty">Run the simulation</div>
  const status = statusCopy(result.status)
  const portfolioChange = Number(result.ending_portfolio || 0) - Number(result.starting_portfolio || 0)
  const finalMonth = result.series?.[result.series.length - 1]
  const finalMonthlyDistributions = Number(finalMonth?.portfolio_income_gross || 0)
  return (
    <div className={`cf-outcome cf-tone-${status.tone}`}>
      <span className="cf-status-pill">{status.label}</span>
      <small className="cf-outcome-label">Portfolio value after {horizonYears} years</small>
      <strong>{money(result.ending_portfolio)}</strong>
      <small>{Number(result.ending_value_retained_pct || 0).toFixed(0)}% of the starting {money(result.starting_portfolio)}</small>
      <small className="cf-outcome-highlight">
        Portfolio {portfolioChange >= 0 ? 'growth' : 'decrease'}: {money(Math.abs(portfolioChange))}
      </small>
      <small className="cf-outcome-highlight">
        Final distributions: {money(finalMonthlyDistributions)}/month · {money(finalMonthlyDistributions * 12)}/year gross
      </small>
      {result.ending_cash > 0
        ? <small>Cash reserve after {horizonYears} years: {money(result.ending_cash)}</small>
        : surplusMode === 'reinvest' && <small>Unused income was reinvested in more shares</small>}
      {result.depletion_month
        ? <em>Portfolio reaches $0 in year {(result.depletion_month / 12).toFixed(1)}</em>
        : result.principal_drawn > 0
          ? <em>Shares sold to cover shortfalls: {money(result.principal_drawn)}</em>
          : <em>No shares sold to pay bills</em>}
    </div>
  )
}

export default function CashFlowSustainability() {
  const pf = useProfileFetch()
  const {
    selection,
    profileQueryString,
    currentProfileName,
    isAggregate,
    profileId,
    profiles,
    aggregateId,
    aggregates,
  } = useProfile()
  const { isDark } = useTheme()
  const dialog = useDialog()
  const ct = chartTheme(isDark)

  const [plans, setPlans] = useState([])
  const [planId, setPlanId] = useState(null)
  // Which scope planId was loaded for. `selection` is not the discriminator:
  // it reads 'a:1' from the first render while the request scope is still
  // profile 1, so the query string is what actually flips.
  const [planScope, setPlanScope] = useState(null)
  const [items, setItems] = useState([])
  const [sourceOptions, setSourceOptions] = useState([])
  const [sourcePlan, setSourcePlan] = useState(null)
  const [borrowed, setBorrowed] = useState(false)
  const [carry, setCarry] = useState(null)
  const [carrySelected, setCarrySelected] = useState([])
  const [carryExcluded, setCarryExcluded] = useState(readExcludedCarryTargets)
  const [carryNote, setCarryNote] = useState('')
  const [editCopySelected, setEditCopySelected] = useState([])
  const [copyChoice, setCopyChoice] = useState(null)
  const [copyChoiceSelected, setCopyChoiceSelected] = useState([])
  const [copyChoiceBusy, setCopyChoiceBusy] = useState(false)
  const [settings, setSettings] = useState(null)
  const [summary, setSummary] = useState(null)
  const [simulation, setSimulation] = useState(null)
  const [month, setMonth] = useState(currentMonth())
  const [expenseDraft, setExpenseDraft] = useState(blankItem('expense'))
  const [incomeDraft, setIncomeDraft] = useState(blankItem('income'))
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [simLoading, setSimLoading] = useState(false)
  const [essentialsOnly, setEssentialsOnly] = useState(() => {
    try { return window.localStorage.getItem('cash_flow_essentials_only') === '1' } catch { return false }
  })
  const [overdueOnly, setOverdueOnly] = useState(false)
  const [historyItemId, setHistoryItemId] = useState(null)
  const [historyBusyDate, setHistoryBusyDate] = useState(null)
  const [error, setError] = useState('')
  const [calendarDay, setCalendarDay] = useState(localDateKey())
  const [moveItem, setMoveItem] = useState(null)
  const [moveTargetDestination, setMoveTargetDestination] = useState('')
  const [movingItem, setMovingItem] = useState(false)
  const [backupBusy, setBackupBusy] = useState('')
  const [backupNote, setBackupNote] = useState('')
  const [backupErrors, setBackupErrors] = useState([])
  const [importMode, setImportMode] = useState('add')
  const [importFileName, setImportFileName] = useState('')
  const importInputRef = useRef(null)
  const expenseEditorRef = useRef(null)
  const incomeEditorRef = useRef(null)

  const apiJson = useCallback(async (path, options) => {
    const response = await pf(path, options)
    const data = await response.json()
    if (!response.ok || data.error) throw new Error(data.error || 'Request failed')
    return data
  }, [pf])

  const loadSummary = useCallback(async (activePlanId, activeMonth = month) => {
    if (!activePlanId) return
    const data = await apiJson(`/api/cash-flow/summary?plan_id=${activePlanId}&month=${activeMonth}`)
    setSummary(data.summary)
  }, [apiJson, month])

  // The selection resolves to profile 1 for one render before the aggregate
  // list loads, so a plan id from the old scope can still be in flight against
  // the new one (a guaranteed 404). Only the newest load may write.
  const planRequestRef = useRef(0)

  const loadPlanData = useCallback(async (activePlanId) => {
    if (!activePlanId) return
    const token = planRequestRef.current + 1
    planRequestRef.current = token
    setLoading(true)
    setError('')
    try {
      const [itemData, settingData, sourceData, carryData] = await Promise.all([
        apiJson(`/api/cash-flow/items?plan_id=${activePlanId}`),
        apiJson(`/api/cash-flow/settings?plan_id=${activePlanId}`),
        apiJson(`/api/cash-flow/plan-sources?plan_id=${activePlanId}`),
        // A convenience must not take the budget down with it: if this fails,
        // the boxes are hidden and the expense simply stays in this portfolio.
        apiJson(`/api/cash-flow/carry-targets?plan_id=${activePlanId}`).catch(() => null),
      ])
      if (planRequestRef.current !== token) return
      setItems(itemData.items || [])
      setSettings(settingData.settings)
      setBorrowed(Boolean(itemData.read_only))
      setSourceOptions(sourceData.sources || [])
      setSourcePlan(sourceData.plan || null)
      setCarry(carryData)
      setCarrySelected(
        carryData?.source_profile_id != null
          ? readCarrySelection(carryData.source_profile_id, carryData.targets)
          : [],
      )
      await loadSummary(activePlanId)
      setSimulation(null)
    } catch (err) {
      if (planRequestRef.current !== token) return
      setError(err.message)
    } finally {
      if (planRequestRef.current === token) setLoading(false)
    }
  }, [apiJson, loadSummary])

  // Household bills belong to a person, not an account, so a plan can borrow
  // another plan's entries instead of duplicating them.
  const changeSource = useCallback(async (nextSourceId) => {
    if (!planId) return
    setLoading(true)
    setError('')
    try {
      await apiJson(`/api/cash-flow/plans/${planId}/source`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source_plan_id: nextSourceId || null }),
      })
      await loadPlanData(planId)
    } catch (err) {
      setError(err.message)
      setLoading(false)
    }
  }, [apiJson, planId, loadPlanData])

  useEffect(() => {
    setLoading(true)
    setError('')
    // Plans belong to one scope, so the previous selection's plan id must not
    // survive the switch — every effect keyed on planId would fire against the
    // new scope and 404 before the real id arrives.
    setPlanId(null)
    setPlanScope(null)
    setCarry(null)
    setCarrySelected([])
    apiJson('/api/cash-flow/plans')
      .then(data => {
        const nextPlans = data.plans || []
        setPlans(nextPlans)
        setPlanId(nextPlans[0]?.id || null)
        setPlanScope(profileQueryString)
      })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false))
  }, [apiJson, profileQueryString])

  useEffect(() => {
    if (planId && planScope === profileQueryString) loadPlanData(planId)
  }, [planId, planScope, profileQueryString, loadPlanData, calendarDay])

  useEffect(() => {
    setCarryNote('')
  }, [planId])

  useEffect(() => {
    const timer = window.setInterval(() => {
      const nextDay = localDateKey()
      setCalendarDay(previous => previous === nextDay ? previous : nextDay)
    }, 60_000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    if (planId && planScope === profileQueryString) {
      loadSummary(planId, month).catch(err => setError(err.message))
      // Only "Active from" follows the viewed month. Due date stays whatever
      // was typed — or empty — so switching months cannot quietly re-anchor a
      // bill to the 1st.
      setExpenseDraft(prev => prev.id ? prev : { ...prev, start_date: `${month}-01` })
      setIncomeDraft(prev => prev.id ? prev : { ...prev, start_date: `${month}-01` })
    }
  }, [month, planId, loadSummary])

  const saveItem = async (kind, event) => {
    event.preventDefault()
    const { medicare_on: _medicareOn, ...rawDraft } = kind === 'expense' ? expenseDraft : incomeDraft
    // With the Medicare toggle off, clear any amount so it stops being deducted.
    const draft = kind === 'income' && !medicareApplies(incomeDraft)
      ? { ...rawDraft, medicare_deduction: '' }
      : rawDraft
    setSaving(true)
    setError('')
    setCarryNote('')
    try {
      const isEdit = Boolean(draft.id)
      const excluded = new Set([...carryExcluded, ...readExcludedCarryTargets()])
      const carryTo = kind === 'expense' && !isEdit
        ? carrySelected.filter(id => !excluded.has(id))
        : []
      const copies = kind === 'expense' && isEdit
        ? (draft.linked_copies || []).filter(copy => editCopySelected.includes(copy.id))
        : []
      const data = await apiJson(
        isEdit ? `/api/cash-flow/items/${draft.id}` : '/api/cash-flow/items',
        {
          method: isEdit ? 'PUT' : 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            ...draft,
            plan_id: planId,
            carry_to: carryTo,
            copy_ids: copies.map(copy => copy.id),
          }),
        },
      )
      if (carryTo.length) {
        seedCarrySelections(carry.source_profile_id, carryTo)
        setCarryNote(carryOverNote(data.carried))
      } else if (copies.length) {
        setCarryNote(copyChangeNote('updated in', copies, data.copies, data.changed))
      }
      if (kind === 'expense') setExpenseDraft(blankItem('expense', month))
      else setIncomeDraft(blankItem('income', month))
      await loadPlanData(planId)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  const toggleCarryExcluded = profileId => {
    const next = carryExcluded.includes(profileId)
      ? carryExcluded.filter(id => id !== profileId)
      : [...carryExcluded, profileId]
    rememberExcludedCarryTargets(next)
    setCarryExcluded(next)
    setCarrySelected(current => current.filter(id => id !== profileId))
  }

  const toggleCarry = profileId => {
    const next = carrySelected.includes(profileId)
      ? carrySelected.filter(id => id !== profileId)
      : [...carrySelected, profileId]
    setCarrySelected(next)
    rememberCarrySelection(carry.source_profile_id, next)
  }

  const openCopyChoice = (action, item) => {
    setCopyChoice({ action, item })
    setCopyChoiceSelected(item.linked_copies.map(copy => copy.id))
  }

  const removeItem = async (item, copies = []) => {
    setError('')
    setCarryNote('')
    try {
      const data = await apiJson(`/api/cash-flow/items/${item.id}`, {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ copy_ids: copies.map(copy => copy.id) }),
      })
      if (copies.length) setCarryNote(copyChangeNote('deleted from', copies, data.copies))
      await loadPlanData(planId)
    } catch (err) {
      setError(err.message)
    }
  }

  const deleteItem = async item => {
    if (item.linked_copies?.length) {
      openCopyChoice('delete', item)
      return
    }
    const confirmed = await dialog.confirm(
      item.kind === 'expense'
        ? `Permanently delete "${item.name}" and its payment history?\n\nUse "Save off" instead if you may need this expense again.`
        : `Permanently delete "${item.name}" from additional income?\n\nUse "Save off" instead if you may need this income again.`,
    )
    if (confirmed) await removeItem(item)
  }

  const setItemActive = async (item, active, copies = []) => {
    setSaving(true)
    setError('')
    setCarryNote('')
    try {
      const data = await apiJson(`/api/cash-flow/items/${item.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...item,
          active,
          plan_id: planId,
          copy_ids: copies.map(copy => copy.id),
        }),
      })
      if (copies.length) {
        setCarryNote(copyChangeNote(active ? 'restored in' : 'saved off in', copies, data.copies, data.changed))
      }
      if (item.kind === 'expense' && expenseDraft.id === item.id) {
        setExpenseDraft(blankItem('expense', month))
      }
      if (item.kind === 'income' && incomeDraft.id === item.id) {
        setIncomeDraft(blankItem('income', month))
      }
      await loadPlanData(planId)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  const saveOffItem = async item => {
    if (item.linked_copies?.length) {
      openCopyChoice('save_off', item)
      return
    }
    const label = item.kind === 'income' ? 'additional income' : 'expense'
    const confirmed = await dialog.confirm(
      `Save off "${item.name}"?\n\nIt will be removed from ${label} totals but kept under Saved ${label} so it can be restored later.`,
    )
    if (confirmed) await setItemActive(item, false)
  }

  const restoreItem = item => {
    if (item.linked_copies?.length) openCopyChoice('restore', item)
    else setItemActive(item, true)
  }

  const closeCopyChoice = () => {
    if (!copyChoiceBusy) setCopyChoice(null)
  }

  const toggleCopyChoice = copyId => {
    setCopyChoiceSelected(current => (
      current.includes(copyId) ? current.filter(id => id !== copyId) : [...current, copyId]
    ))
  }

  const confirmCopyChoice = async () => {
    const { action, item } = copyChoice
    const copies = item.linked_copies.filter(copy => copyChoiceSelected.includes(copy.id))
    setCopyChoiceBusy(true)
    try {
      if (action === 'delete') await removeItem(item, copies)
      else await setItemActive(item, action === 'restore', copies)
      setCopyChoice(null)
    } finally {
      setCopyChoiceBusy(false)
    }
  }

  const openMoveItem = item => {
    setMoveItem(item)
    setMoveTargetDestination('')
  }

  const closeMoveItem = () => {
    if (movingItem) return
    setMoveItem(null)
    setMoveTargetDestination('')
  }

  const confirmMoveItem = async () => {
    if (!moveItem || !moveTargetDestination) return
    const [targetScopeType, targetScopeId] = moveTargetDestination.split(':')
    if (!['profile', 'aggregate'].includes(targetScopeType) || !targetScopeId) return
    setMovingItem(true)
    setError('')
    try {
      await apiJson(`/api/cash-flow/items/${moveItem.id}/move`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          target_scope_type: targetScopeType,
          target_scope_id: Number(targetScopeId),
        }),
      })
      if (moveItem.kind === 'expense' && expenseDraft.id === moveItem.id) {
        setExpenseDraft(blankItem('expense', month))
      }
      if (moveItem.kind === 'income' && incomeDraft.id === moveItem.id) {
        setIncomeDraft(blankItem('income', month))
      }
      setMoveItem(null)
      setMoveTargetDestination('')
      await loadPlanData(planId)
    } catch (err) {
      setError(err.message)
    } finally {
      setMovingItem(false)
    }
  }

  const editItem = item => {
    if (item.kind === 'expense') {
      setExpenseDraft({ ...item })
      setEditCopySelected((item.linked_copies || []).map(copy => copy.id))
    } else {
      setIncomeDraft({ ...item })
    }
    // Bring the editor for this row's table into view. A fixed page offset
    // only ever reached the expense editor and left income edits off screen.
    const editorRef = item.kind === 'expense' ? expenseEditorRef : incomeEditorRef
    requestAnimationFrame(() => {
      editorRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    })
  }

  const clearImportFile = () => {
    if (importInputRef.current) importInputRef.current.value = ''
    setImportFileName('')
  }

  const downloadBackup = async format => {
    if (!planId) return
    setBackupBusy(format)
    setBackupNote('')
    setBackupErrors([])
    setError('')
    try {
      const response = await pf(`/api/cash-flow/export?plan_id=${planId}&format=${format}`)
      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        throw new Error(data.error || 'Export failed')
      }
      const disposition = response.headers.get('Content-Disposition') || ''
      const match = disposition.match(/filename=([^;]+)/)
      const filename = match
        ? match[1].trim().replace(/^"|"$/g, '')
        : `cash-flow-backup.${format}`
      const blob = await response.blob()
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = filename
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(link.href)
      setBackupNote(`Saved ${filename} to your downloads folder.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setBackupBusy('')
    }
  }

  const importBackup = async event => {
    event.preventDefault()
    const file = importInputRef.current?.files?.[0]
    if (!planId || !file) return
    if (importMode === 'replace') {
      const confirmed = await dialog.confirm(
        `Replace this plan with "${file.name}"?\n\n` +
        `${items.length} ${items.length === 1 ? 'entry' : 'entries'} in this plan—including saved-off entries, ` +
        'paid history and per-month edits—will be deleted first, then the file is loaded. This cannot be undone.',
      )
      if (!confirmed) return
    }
    setBackupBusy('import')
    setBackupNote('')
    setBackupErrors([])
    setError('')
    try {
      const form = new FormData()
      form.append('file', file)
      form.append('plan_id', String(planId))
      form.append('mode', importMode)
      const response = await pf('/api/cash-flow/import', { method: 'POST', body: form })
      const data = await response.json()
      if (!response.ok || data.error) {
        setBackupErrors(data.errors || [])
        throw new Error(data.error || 'Import failed')
      }
      clearImportFile()
      const parts = [`Imported ${data.imported} ${data.imported === 1 ? 'entry' : 'entries'} from ${file.name}.`]
      if (data.replaced) parts.push(`${data.replaced} previous ${data.replaced === 1 ? 'entry was' : 'entries were'} replaced.`)
      if (data.skipped) parts.push(`${data.skipped} already in this plan ${data.skipped === 1 ? 'was' : 'were'} skipped.`)
      if (data.payments_restored) parts.push(`${data.payments_restored} paid ${data.payments_restored === 1 ? 'mark' : 'marks'} restored.`)
      if (data.overrides_restored) parts.push(`${data.overrides_restored} per-month ${data.overrides_restored === 1 ? 'edit' : 'edits'} restored.`)
      if (data.settings_restored) parts.push('Saved assumptions restored.')
      setBackupNote(parts.join(' '))
      setExpenseDraft(blankItem('expense', month))
      setIncomeDraft(blankItem('income', month))
      await loadPlanData(planId)
    } catch (err) {
      setError(err.message)
    } finally {
      setBackupBusy('')
    }
  }

  const saveSettings = async () => {
    if (!settings) return
    setSaving(true)
    setError('')
    try {
      const data = await apiJson('/api/cash-flow/settings', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...settings, plan_id: planId }),
      })
      setSettings(data.settings)
      await loadSummary(planId)
      setSimulation(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  const runSimulation = async (essentials = essentialsOnly) => {
    setSimLoading(true)
    setError('')
    try {
      const data = await apiJson('/api/cash-flow/simulate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          plan_id: planId,
          start_month: month,
          horizon_years: settings?.horizon_years || 20,
          essentials_only: essentials,
        }),
      })
      setSimulation(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setSimLoading(false)
    }
  }

  const expenses = useMemo(() => items.filter(item => item.kind === 'expense' && item.active), [items])
  const savedExpenses = useMemo(() => items.filter(item => item.kind === 'expense' && !item.active), [items])
  const incomes = useMemo(() => items.filter(item => item.kind === 'income' && item.active), [items])
  const savedIncomes = useMemo(() => items.filter(item => item.kind === 'income' && !item.active), [items])
  const moveDestinationProfiles = useMemo(
    () => profiles.filter(profile => isAggregate || Number(profile.id) !== Number(profileId)),
    [profiles, isAggregate, profileId],
  )
  const moveDestinationAggregates = useMemo(
    () => aggregates.filter(aggregate => !isAggregate || Number(aggregate.id) !== Number(aggregateId)),
    [aggregates, isAggregate, aggregateId],
  )
  const changeEssentialsOnly = next => {
    setEssentialsOnly(next)
    try { window.localStorage.setItem('cash_flow_essentials_only', next ? '1' : '0') } catch { /* ignore */ }
    // A stress test already on screen is re-run so it matches what the summary shows.
    if (simulation) runSimulation(next)
  }
  const overdueExpenses = useMemo(
    () => expenses.filter(item => item.overdue_due_dates?.length),
    [expenses],
  )
  const essentialCount = useMemo(() => expenses.filter(item => item.essential).length, [expenses])
  const historyItem = useMemo(
    () => items.find(item => item.id === historyItemId) || null,
    [items, historyItemId],
  )
  const markMissedPaid = useCallback(async (item, dueDate) => {
    setHistoryBusyDate(dueDate)
    try {
      const data = await apiJson(`/api/cash-flow/items/${item.id}/payments/${dueDate}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ paid: true }),
      })
      setItems(current => current.map(row => row.id === item.id ? data.item : row))
    } catch (err) {
      setError(err.message)
    } finally {
      setHistoryBusyDate(null)
    }
  }, [apiJson])
  const togglePaid = useCallback(async (item, paid) => {
    if (!item.current_due_date) return
    try {
      const data = await apiJson(`/api/cash-flow/items/${item.id}/payments/${item.current_due_date}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ paid }),
      })
      setItems(current => current.map(row => row.id === item.id ? data.item : row))
    } catch (err) {
      setError(err.message)
    }
  }, [apiJson])
  const resultMap = useMemo(() => {
    const map = {}
    for (const result of simulation?.results || []) {
      map[`${result.scenario}:${result.include_additional_income ? 'with' : 'without'}`] = result
    }
    return map
  }, [simulation])
  const scenarioDetail = useCallback(scenario => {
    const assumptions = simulation?.scenario_assumptions?.[scenario.key]
    if (!assumptions) return scenario.detail
    const marketReturn = assumptions.year_one_market_return_pct ?? assumptions.year_one_total_return_pct
    return `Year 1: ${movementCopy(assumptions.year_one_income_change_pct, 'distributions')}; ${movementCopy(marketReturn, 'holding prices')}`
  }, [simulation])
  const scenarioMix = simulation?.scenario_assumptions?.neutral?.mix || []

  const chartData = useMemo(() => {
    if (!simulation?.results) return []
    const colorByScenario = Object.fromEntries(SCENARIOS.map(row => [row.key, row.color]))
    return simulation.results.map(result => {
      const yearly = result.series.filter((_, index) => index === 0 || (index + 1) % 12 === 0)
      const withIncome = result.include_additional_income
      return {
        x: yearly.map((_, index) => index),
        y: yearly.map(row => row.portfolio),
        type: 'scatter',
        mode: 'lines',
        name: `${SCENARIOS.find(s => s.key === result.scenario)?.label} - ${withIncome ? 'with other income' : 'portfolio only'}`,
        line: {
          color: colorByScenario[result.scenario],
          width: withIncome ? 3 : 2,
          dash: withIncome ? 'solid' : 'dot',
        },
        hovertemplate: 'Year %{x}<br>Portfolio: $%{y:,.0f}<extra></extra>',
      }
    })
  }, [simulation])

  // "Essentials only" swaps every expense figure for the essential subset.
  const viewExpenses = essentialsOnly ? (summary?.essential_expenses || 0) : (summary?.expenses || 0)
  const gap = (essentialsOnly ? summary?.essential_surplus_shortfall : summary?.surplus_shortfall) || 0
  const covered = essentialsOnly ? summary?.essential_covered : summary?.covered
  const coverageRatio = essentialsOnly ? summary?.essential_coverage_ratio : summary?.coverage_ratio
  const coverageTone = covered ? 'good' : 'bad'
  const grossLeftover = (summary?.portfolio_monthly_income_gross || 0)
    + (summary?.additional_income_gross || 0)
    - viewExpenses
  const grossLeftoverTone = grossLeftover >= 0 ? 'good' : 'bad'
  const scheduledExpenses = (summary?.items || []).filter(item => item.kind === 'expense')
  const scheduledExpenseCount = (essentialsOnly
    ? scheduledExpenses.filter(item => item.essential)
    : scheduledExpenses).length
  const expenseWord = essentialsOnly ? 'essential expense' : 'expense'
  const coverageLabel = coverageRatio == null
    ? `No ${expenseWord}s entered`
    : `${(coverageRatio * 100).toFixed(0)}% of ${expenseWord}s covered`
  const portfolioRequired = essentialsOnly
    ? summary?.essential_portfolio_required
    : summary?.portfolio_required
  const normalizedRequired = essentialsOnly
    ? summary?.normalized_essential_portfolio_required
    : summary?.normalized_portfolio_required

  const outlook = useMemo(() => {
    const rows = summary?.outlook || []
    const portfolioNet = Number(summary?.portfolio_monthly_income_net) || 0
    return rows.map(row => {
      const [year, monthNumber] = row.month.split('-').map(Number)
      const label = new Date(year, monthNumber - 1, 1).toLocaleDateString(undefined, { month: 'short', year: '2-digit' })
      const essential = Number(row.essential_expenses) || 0
      const total = Number(row.expenses) || 0
      const income = portfolioNet + (Number(row.additional_income_net) || 0)
      const counted = essentialsOnly ? essential : total
      return { month: row.month, label, essential, optional: Math.max(0, total - essential), income, gap: income - counted }
    })
  }, [summary, essentialsOnly])
  const tightMonths = outlook.filter(row => row.gap < -0.005)
  // Plain-language reading of the chart: averages, the leftover, and the
  // dearest month, so nobody has to eyeball twelve near-identical bars.
  const outlookStory = useMemo(() => {
    if (!outlook.length) return null
    const n = outlook.length
    const avgIncome = outlook.reduce((sum, row) => sum + row.income, 0) / n
    const counted = row => (essentialsOnly ? row.essential : row.essential + row.optional)
    const avgExpenses = outlook.reduce((sum, row) => sum + counted(row), 0) / n
    const dearest = outlook.reduce((best, row) => (counted(row) > counted(best) ? row : best), outlook[0])
    const optionalTotal = outlook.reduce((sum, row) => sum + row.optional, 0)
    const essentialTotal = outlook.reduce((sum, row) => sum + row.essential, 0)
    return {
      avgIncome,
      avgExpenses,
      avgLeftover: avgIncome - avgExpenses,
      dearest,
      dearestAmount: counted(dearest),
      allEssential: essentialTotal > 0 && optionalTotal < 0.005,
      noneEssential: essentialTotal < 0.005 && optionalTotal > 0,
    }
  }, [outlook, essentialsOnly])
  // The arithmetic behind the story, so each headline figure can be traced back
  // to the entry tables and settings. Income sources are listed for the first
  // month only; later months can differ when an income starts or ends.
  const outlookSources = useMemo(() => {
    if (!outlook.length || !summary) return null
    const n = outlook.length
    const counted = row => (essentialsOnly ? row.essential : row.essential + row.optional)
    const additionalAvg = (summary.outlook || [])
      .reduce((sum, row) => sum + (Number(row.additional_income_net) || 0), 0) / n
    const portfolioGross = Number(summary.portfolio_monthly_income_gross) || 0
    const portfolioNet = Number(summary.portfolio_monthly_income_net) || 0
    return {
      portfolioAnnual: Number(summary.portfolio_annual_income) || 0,
      portfolioGross,
      portfolioNet,
      portfolioTaxPct: portfolioGross > 0
        ? (1 - portfolioNet / portfolioGross) * 100
        : Number(settings?.portfolio_tax_pct) || 0,
      accountCount: Number(summary.portfolio_profile_count) || 0,
      incomeItems: (summary.items || [])
        .filter(item => item.kind === 'income')
        .map(item => ({ name: item.name, gross: Number(item.amount) || 0, net: Number(item.net_amount) || 0 })),
      additionalThisMonth: Number(summary.additional_income_net) || 0,
      additionalAvg,
      first: outlook[0],
      firstAmount: counted(outlook[0]),
      last: outlook[n - 1],
      lastAmount: counted(outlook[n - 1]),
      inflationPct: Number(settings?.expense_inflation_pct) || 0,
      months: n,
    }
  }, [outlook, summary, settings, essentialsOnly])
  const outlookChart = useMemo(() => {
    if (!outlook.length) return []
    const labels = outlook.map(row => row.label)
    const hasOptional = outlook.some(row => row.optional > 0.005)
    const hasEssential = outlook.some(row => row.essential > 0.005)
    const traces = []
    if (hasEssential) {
      traces.push({
        type: 'bar',
        name: 'Essential expenses',
        x: labels,
        y: outlook.map(row => row.essential),
        marker: { color: ESSENTIAL_COLOR },
        hovertemplate: 'Essential expenses: $%{y:,.0f}<extra></extra>',
      })
    }
    if (hasOptional) {
      traces.push({
        type: 'bar',
        name: essentialsOnly ? 'Non-essential (not counted)' : 'Non-essential expenses',
        x: labels,
        y: outlook.map(row => row.optional),
        marker: { color: OPTIONAL_COLOR, opacity: essentialsOnly ? 0.3 : 1 },
        hovertemplate: 'Non-essential expenses: $%{y:,.0f}<extra></extra>',
      })
    }
    traces.push({
      type: 'scatter',
      mode: 'lines+markers',
      name: 'Income after tax',
      x: labels,
      y: outlook.map(row => row.income),
      customdata: outlook.map(row => {
        const spent = row.income - row.gap
        const change = spent - (outlook[0].income - outlook[0].gap)
        return [
          row.gap >= 0 ? 'Left over' : 'Short by',
          Math.abs(row.gap),
          spent,
          row === outlook[0]
            ? 'matches the Expenses table'
            : `${change >= 0 ? '+' : '-'}$${Math.abs(change).toLocaleString(undefined, { maximumFractionDigits: 0 })} vs ${outlook[0].label}`,
        ]
      }),
      line: { color: INCOME_COLOR, width: 3 },
      marker: { size: 7 },
      hovertemplate: 'Income after tax: $%{y:,.0f}<br>'
        + `${essentialsOnly ? 'Essential expenses' : 'Expenses'} counted: $%{customdata[2]:,.0f} (%{customdata[3]})<br>`
        + '<b>%{customdata[0]}: $%{customdata[1]:,.0f}</b><extra></extra>',
    })
    return traces
  }, [outlook, essentialsOnly])
  const categoryBreakdown = useMemo(() => {
    const months = (summary?.outlook || []).length || 1
    const totals = new Map()
    for (const row of summary?.outlook || []) {
      for (const entry of row.items || []) {
        if (entry.kind !== 'expense') continue
        if (essentialsOnly && !entry.essential) continue
        const key = entry.category || 'Uncategorized'
        const current = totals.get(key) || { category: key, total: 0, essential: 0 }
        current.total += Number(entry.amount) || 0
        if (entry.essential) current.essential += Number(entry.amount) || 0
        totals.set(key, current)
      }
    }
    const list = [...totals.values()]
      .map(row => ({ ...row, monthly: row.total / months, essentialMonthly: row.essential / months }))
      .sort((a, b) => b.monthly - a.monthly)
    const grand = list.reduce((sum, row) => sum + row.monthly, 0)
    return { list, grand, max: list[0]?.monthly || 0 }
  }, [summary, essentialsOnly])

  // Runway: how long the portfolio plus cash reserve could cover the typical
  // monthly gap between expenses and other take-home income if distributions
  // stopped entirely. Deliberately blunt — no growth, no taxes on sales.
  const runwayAssets = (Number(summary?.portfolio_value) || 0) + (Number(settings?.starting_cash) || 0)
  const runwayYears = normalizedRequired > 0 ? runwayAssets / (normalizedRequired * 12) : null
  const runwayValue = !summary
    ? '—'
    : runwayYears == null
      ? 'Covered'
      : runwayYears >= 100 ? '100+ years' : `${runwayYears.toFixed(1)} years`

  return (
    <div className="page cf-page">
      <div className="cf-page-head">
        <div>
          <span className="cf-eyebrow">Monthly planning</span>
          <h1>Cash Flow &amp; Sustainability</h1>
          <p>Save every expense once, include optional outside income, and test whether the selected portfolio can carry the plan.</p>
        </div>
        <div className="cf-head-controls">
          {plans.length > 1 && (
            <label>
              <span>Plan</span>
              <select value={planId || ''} onChange={e => setPlanId(Number(e.target.value))}>
                {plans.map(plan => <option key={plan.id} value={plan.id}>{plan.name}</option>)}
              </select>
            </label>
          )}
          <label>
            <span>View month</span>
            <input type="month" value={month} onChange={e => setMonth(e.target.value)} />
          </label>
        </div>
      </div>

      <div className="cf-source-note">
        <strong>Portfolio source:</strong> {currentProfileName}{isAggregate ? ' aggregate' : ''}. Portfolio income is loaded automatically; the entries below are only expenses and non-portfolio income.
      </div>

      {(sourceOptions.length > 0 || borrowed) && (
        <div className="cf-source-note cf-borrow-note">
          <label>
            <strong>Bills &amp; income source:</strong>{' '}
            <select
              value={sourcePlan?.source_plan_id || ''}
              onChange={e => changeSource(e.target.value ? Number(e.target.value) : null)}
              disabled={loading}
            >
              <option value="">This selection&apos;s own entries</option>
              {sourceOptions.map(option => (
                <option key={option.id} value={option.id}>
                  {option.label} — {option.name} ({option.item_count} entries)
                </option>
              ))}
            </select>
          </label>
          {borrowed && (
            <span>
              {' '}Showing <strong>{sourcePlan?.source_plan_name}</strong> from{' '}
              <strong>{sourcePlan?.source_scope_type === 'aggregate' ? 'an aggregate' : 'another portfolio'}</strong>.
              These entries are read-only here — switch to that selection to edit them.
              Assumptions below (horizon, tax, cash reserve) stay with {currentProfileName}.
            </span>
          )}
        </div>
      )}

      {error && <div className="cf-error">{error}</div>}

      <div className="cf-summary-guide" role="note">
        <strong>How to read these totals</strong>
        <span><b>Income</b> cards are before expenses. <b>Leftover</b> cards subtract this month's expenses. Gross amounts are before tax; after-tax amounts are the estimated spendable amounts.</span>
      </div>

      <div className="cf-expense-mode">
        <div className="cf-segmented" role="group" aria-label="Expenses counted">
          <button type="button" aria-pressed={!essentialsOnly} onClick={() => changeEssentialsOnly(false)}>
            All expenses
          </button>
          <button type="button" aria-pressed={essentialsOnly} onClick={() => changeEssentialsOnly(true)}>
            Essentials only
          </button>
        </div>
        <span>
          {essentialsOnly
            ? essentialCount
              ? `Counting only the ${essentialCount} expense${essentialCount === 1 ? '' : 's'} marked essential — what the plan needs if every optional bill were cut. The stress test below uses the same setting.`
              : 'No expenses are marked essential yet. Open an expense with Edit and tick "Essential expense" in its details.'
            : `Counting every expense. ${essentialCount} of ${expenses.length} are marked essential — switch to see whether those alone are covered.`}
        </span>
      </div>

      <section className="cf-summary">
        <SummaryTile
          label={essentialsOnly ? 'Essential expenses this month' : 'Expenses this month'}
          value={exact(viewExpenses)}
          sub={essentialsOnly
            ? `Of ${exact(summary?.expenses)} total scheduled`
            : 'Bills scheduled in the selected month'}
          detail={`${scheduledExpenseCount} scheduled ${expenseWord}${scheduledExpenseCount === 1 ? '' : 's'}`}
        />
        <SummaryTile
          label="Portfolio income (gross)"
          value={exact(summary?.portfolio_monthly_income_gross)}
          sub="Before tax; expenses not deducted"
          detail={summary?.portfolio_profile_count > 1 ? `${summary.portfolio_profile_count} linked accounts` : 'Portfolio income only'}
        />
        <SummaryTile
          label="Portfolio income (after tax)"
          value={exact(summary?.portfolio_monthly_income_net)}
          sub={`After ${Number(settings?.portfolio_tax_pct || 0).toFixed(0)}% tax; expenses not deducted`}
          detail="Portfolio income only"
        />
        <SummaryTile
          label={grossLeftover >= 0 ? 'Gross leftover' : 'Gross shortfall'}
          value={exact(Math.abs(grossLeftover))}
          sub="Before tax; after expenses"
          detail="Gross portfolio + gross other income − expenses"
          tone={grossLeftoverTone}
        />
        <SummaryTile
          label={gap >= 0 ? 'After-tax leftover' : 'After-tax shortfall'}
          value={exact(Math.abs(gap))}
          sub="Spendable income after expenses"
          detail={coverageLabel}
          tone={coverageTone}
        />
        <SummaryTile
          label="Other income (take-home)"
          value={exact(summary?.additional_income_net)}
          sub="Non-portfolio income only"
          detail={incomes.length ? 'After estimated tax and Medicare' : 'No other income entered'}
        />
        <SummaryTile
          label="Runway if distributions stopped"
          value={runwayValue}
          sub={runwayYears == null
            ? `Other take-home income covers the typical month's ${expenseWord}s`
            : `Portfolio + cash reserve (${money(runwayAssets)}) ÷ ${exact(normalizedRequired)} a month`}
          detail="Typical month's gap after other income; ignores growth and taxes on sales"
          tone={runwayYears == null || runwayYears >= 25 ? 'good' : runwayYears >= 10 ? 'warn' : 'bad'}
        />
      </section>

      <div className={`cf-answer cf-answer-${coverageTone}`}>
        <span>{covered ? 'YES' : 'NOT YET'}</span>
        <div>
          <strong>
            {covered
              ? `Income covers ${month}'s ${expenseWord}s${gap > 0 ? ` with ${exact(gap)} left over.` : '.'}`
              : `Income is short by ${exact(Math.abs(gap))} for ${month}'s ${expenseWord}s.`}
          </strong>
          <small>
            Portfolio-only funding need: {exact(portfolioRequired)} this month.
            Twelve-month normalized need: {exact(normalizedRequired)}.
          </small>
        </div>
      </div>

      {outlook.length > 0 && (
        <section className="cf-entry-panel cf-outlook-panel">
          <div className="cf-section-head">
            <div>
              <span className="cf-section-kicker">Look ahead</span>
              <h2>Next 12 months</h2>
            </div>
            <strong>
              {tightMonths.length
                ? `${tightMonths.length} month${tightMonths.length === 1 ? '' : 's'} where ${expenseWord}s exceed income`
                : `Income covers ${expenseWord}s every month`}
            </strong>
          </div>
          {outlookStory && (
            <div className="cf-outlook-story">
              <p>
                In a typical month you take in about <b className="cf-story-income">{money(outlookStory.avgIncome)}</b> after
                tax (green line) and spend about{' '}
                <b className="cf-story-expense">{money(outlookStory.avgExpenses)}</b>
                {essentialsOnly ? ' on essentials' : ''} (bars), leaving{' '}
                {outlookStory.avgLeftover >= 0
                  ? <b className="cf-story-good">{money(outlookStory.avgLeftover)} a month to spare</b>
                  : <b className="cf-story-bad">a shortfall of {money(Math.abs(outlookStory.avgLeftover))} a month</b>}.
                {' '}The most expensive month is <b>{outlookStory.dearest.label}</b> at {money(outlookStory.dearestAmount)}.
                {' '}Hover over a month to see what is left over.
              </p>
              {outlookStory.allEssential && (
                <p className="cf-story-hint">
                  Every expense is marked essential, so the bars are a single color. To see which spending is optional,
                  click <b>Edit</b> on a bill and untick <b>Essential expense</b> in its details.
                </p>
              )}
              {outlookStory.noneEssential && (
                <p className="cf-story-hint">
                  No expense is marked essential yet, so the bars are all blue. Tick <b>Essential expense</b> on the bills you could not cut.
                </p>
              )}
            </div>
          )}
          {outlookSources && (
            <details className="cf-outlook-math">
              <summary>Where these numbers come from</summary>
              <div className="cf-outlook-math-grid">
                <div>
                  <strong>Income after tax — {exact(outlookStory.avgIncome)}/mo average</strong>
                  <ul>
                    <li>
                      <span>
                        Portfolio distributions
                        {outlookSources.accountCount > 1 ? ` (${outlookSources.accountCount} linked accounts)` : ''}
                      </span>
                      <b>{exact(outlookSources.portfolioAnnual)}/yr</b>
                    </li>
                    <li className="cf-math-step">
                      <span>÷ 12, per month before tax</span>
                      <b>{exact(outlookSources.portfolioGross)}</b>
                    </li>
                    <li className="cf-math-step">
                      <span>− {outlookSources.portfolioTaxPct.toFixed(1)}% portfolio tax</span>
                      <b>{exact(outlookSources.portfolioNet)}</b>
                    </li>
                    {outlookSources.incomeItems.length > 0 && (
                      <>
                        <li>
                          <span>Additional income, net this month</span>
                          <b>{exact(outlookSources.additionalThisMonth)}</b>
                        </li>
                        {outlookSources.incomeItems.map(item => (
                          <li key={item.name} className="cf-math-step">
                            <span>{item.name}</span>
                            <b>
                              {exact(item.net)}
                              {Math.abs(item.net - item.gross) >= 0.005 ? ` net of ${exact(item.gross)}` : ''}
                            </b>
                          </li>
                        ))}
                      </>
                    )}
                    <li className="cf-math-total">
                      <span>This month ({outlookSources.first.label})</span>
                      <b>{exact(outlookSources.portfolioNet + outlookSources.additionalThisMonth)}</b>
                    </li>
                    {Math.abs(outlookSources.additionalAvg - outlookSources.additionalThisMonth) >= 0.5 && (
                      <li className="cf-math-step">
                        <span>
                          Additional income averages {exact(outlookSources.additionalAvg)}/mo over the
                          {' '}{outlookSources.months} months, which is why the typical month differs from this one.
                        </span>
                      </li>
                    )}
                  </ul>
                </div>
                <div>
                  <strong>
                    {essentialsOnly ? 'Essential expenses' : 'Expenses'} — {exact(outlookStory.avgExpenses)}/mo average
                  </strong>
                  <ul>
                    <li>
                      <span>{outlookSources.first.label} bar — the Expenses table total, with nothing added</span>
                      <b>{exact(outlookSources.firstAmount)}</b>
                    </li>
                    {outlookSources.inflationPct > 0 ? (
                      <li className="cf-math-step">
                        <span>
                          Each later month adds your {outlookSources.inflationPct.toFixed(1)}% yearly expense inflation,
                          compounded monthly
                        </span>
                      </li>
                    ) : (
                      <li className="cf-math-step">
                        <span>Expense inflation is set to 0%, so every month matches the table.</span>
                      </li>
                    )}
                    <li>
                      <span>{outlookSources.last.label} bar, the last month shown</span>
                      <b>{exact(outlookSources.lastAmount)}</b>
                    </li>
                    <li className="cf-math-total">
                      <span>Those {outlookSources.months} months averaged — the figure in the sentence above</span>
                      <b>{exact(outlookStory.avgExpenses)}</b>
                    </li>
                  </ul>
                </div>
              </div>
            </details>
          )}
          <div className="cf-outlook-grid">
            <div className="cf-outlook-chart">
              <Plot
                data={outlookChart}
                layout={{
                  paper_bgcolor: ct.paper,
                  plot_bgcolor: ct.plot,
                  font: { color: ct.font, size: 11 },
                  barmode: 'stack',
                  xaxis: { gridcolor: ct.grid, type: 'category' },
                  yaxis: { title: { text: 'Per month', font: { size: 11 } }, tickprefix: '$', tickformat: ',.0f', gridcolor: ct.grid, rangemode: 'tozero' },
                  legend: { orientation: 'h', y: -0.18 },
                  margin: { l: 65, r: 15, t: 15, b: 60 },
                  height: 300,
                  hovermode: 'x unified',
                }}
                config={{ responsive: true, displaylogo: false }}
                style={{ width: '100%' }}
              />
              {tightMonths.length > 0 && (
                <p className="cf-outlook-note">
                  Short months:{' '}
                  {tightMonths.map(row => `${row.label} (${exact(Math.abs(row.gap))})`).join(', ')}.
                  {' '}Uses today&apos;s portfolio income; bills include your inflation settings.
                </p>
              )}
            </div>
            <div className="cf-category-breakdown">
              <strong>Where the money goes</strong>
              <small>
                Each category averaged over the same 12 months as the chart{essentialsOnly ? ' (essentials only)' : ''},
                so the {outlookSources?.inflationPct > 0 ? `${outlookSources.inflationPct.toFixed(1)}% yearly inflation makes these ` : ''}
                figures sit slightly above this month&apos;s Expenses table.
                The percentage is each category&apos;s share of the total.
              </small>
              {categoryBreakdown.list.length ? (
                <ul>
                  {categoryBreakdown.list.map(row => (
                    <li key={row.category}>
                      <div className="cf-category-label">
                        <span>{row.category}</span>
                        <b>{exact(row.monthly)}</b>
                        <em>{categoryBreakdown.grand > 0 ? `${((row.monthly / categoryBreakdown.grand) * 100).toFixed(0)}%` : ''}</em>
                      </div>
                      <div className="cf-category-bar" aria-hidden="true">
                        <span
                          className="cf-category-bar-essential"
                          style={{ width: `${categoryBreakdown.max ? (row.essentialMonthly / categoryBreakdown.max) * 100 : 0}%` }}
                        />
                        <span
                          className="cf-category-bar-other"
                          style={{ width: `${categoryBreakdown.max ? ((row.monthly - row.essentialMonthly) / categoryBreakdown.max) * 100 : 0}%` }}
                        />
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="cf-muted-dash">No {expenseWord}s in the next 12 months.</p>
              )}
              {!essentialsOnly && categoryBreakdown.list.length > 0 && (
                <small className="cf-category-legend">
                  <span className="cf-legend-essential" /> Essential <span className="cf-legend-other" /> Non-essential
                </small>
              )}
            </div>
          </div>
        </section>
      )}

      <section className="cf-entry-panel">
        <div className="cf-section-head">
          <div>
            <span className="cf-section-kicker">Outflows</span>
            <h2>Expenses</h2>
            <small className="cf-rollover-note">Paid checks follow each due date and advance automatically after it passes.</small>
          </div>
          <strong>{exact(summary?.expenses)} in {month}</strong>
        </div>
        {!borrowed && (
          <div ref={expenseEditorRef} className="cf-editor-anchor">
          <ItemEditor
            kind="expense"
            value={expenseDraft}
            onChange={setExpenseDraft}
            onSubmit={event => saveItem('expense', event)}
            onCancel={() => setExpenseDraft(blankItem('expense', month))}
            saving={saving}
            extra={expenseDraft.id ? (
              <LinkedCopiesField
                copies={expenseDraft.linked_copies}
                selected={editCopySelected}
                onToggle={copyId => setEditCopySelected(current => (
                  current.includes(copyId) ? current.filter(id => id !== copyId) : [...current, copyId]
                ))}
              />
            ) : (
              <CarryOverField
                carry={carry}
                selected={carrySelected}
                onToggle={toggleCarry}
                excluded={carryExcluded}
                onToggleExcluded={toggleCarryExcluded}
                scopeName={currentProfileName}
                isAggregate={isAggregate}
              />
            )}
          />
          </div>
        )}
        {carryNote && <div className="cf-backup-note" role="status">{carryNote}</div>}
        {loading ? <div className="cf-empty">Loading expenses...</div> : (
          <>
            {overdueExpenses.length > 0 && (
              <div className="cf-overdue-bar" role="status">
                <span>
                  <b>{overdueExpenses.length} bill{overdueExpenses.length === 1 ? '' : 's'}</b> with missed payments in the last 90 days.
                </span>
                <label>
                  <input type="checkbox" checked={overdueOnly} onChange={e => setOverdueOnly(e.target.checked)} />
                  Show only these
                </label>
              </div>
            )}
            <ItemTable
              kind="expense"
              items={overdueOnly && overdueExpenses.length ? overdueExpenses : expenses}
              orderKey={planId}
              onEdit={editItem}
              onDelete={deleteItem}
              onTogglePaid={togglePaid}
              onMove={openMoveItem}
              onSaveOff={saveOffItem}
              onHistory={item => setHistoryItemId(item.id)}
              readOnly={borrowed}
            />
            {savedExpenses.length > 0 && (
              <details className="cf-saved-expenses">
                <summary>
                  <strong>Saved expenses ({savedExpenses.length})</strong>
                  <span>Not included in monthly totals. Open to restore, move, or permanently delete.</span>
                </summary>
                <ItemTable
                  kind="expense"
                  items={savedExpenses}
                  orderKey={planId}
                  onDelete={deleteItem}
                  onMove={openMoveItem}
                  onRestore={restoreItem}
                  saved
                  readOnly={borrowed}
                />
              </details>
            )}
          </>
        )}
      </section>

      <section className="cf-entry-panel cf-income-panel">
        <div className="cf-section-head">
          <div>
            <span className="cf-section-kicker">Optional inflows</span>
            <h2>Additional income</h2>
          </div>
          <strong>{exact(summary?.additional_income_net)} net in {month}</strong>
        </div>
        {!borrowed && (
          <div ref={incomeEditorRef} className="cf-editor-anchor">
            <ItemEditor
              kind="income"
              value={incomeDraft}
              onChange={setIncomeDraft}
              onSubmit={event => saveItem('income', event)}
              onCancel={() => setIncomeDraft(blankItem('income', month))}
              saving={saving}
            />
          </div>
        )}
        {loading ? <div className="cf-empty">Loading income...</div> : (
          <>
            <ItemTable
              kind="income"
              items={incomes}
              orderKey={planId}
              onEdit={editItem}
              onDelete={deleteItem}
              onMove={openMoveItem}
              onSaveOff={saveOffItem}
              readOnly={borrowed}
            />
            {savedIncomes.length > 0 && (
              <details className="cf-saved-expenses">
                <summary>
                  <strong>Saved additional income ({savedIncomes.length})</strong>
                  <span>Not included in income totals. Open to restore, move, or permanently delete.</span>
                </summary>
                <ItemTable
                  kind="income"
                  items={savedIncomes}
                  orderKey={planId}
                  onDelete={deleteItem}
                  onMove={openMoveItem}
                  onRestore={restoreItem}
                  saved
                  readOnly={borrowed}
                />
              </details>
            )}
          </>
        )}
      </section>

      <BackupPanel
        itemCount={items.length}
        borrowed={borrowed}
        busy={backupBusy}
        note={backupNote}
        errors={backupErrors}
        mode={importMode}
        onModeChange={setImportMode}
        fileName={importFileName}
        onFileChange={event => setImportFileName(event.target.files?.[0]?.name || '')}
        onExport={downloadBackup}
        onImport={importBackup}
        inputRef={importInputRef}
        disabled={!planId || loading}
      />

      <PaymentHistoryDialog
        item={historyItem}
        readOnly={borrowed}
        busyDate={historyBusyDate}
        onMarkPaid={markMissedPaid}
        onClose={() => setHistoryItemId(null)}
      />
      <MoveCashFlowItemDialog
        item={moveItem}
        profiles={moveDestinationProfiles}
        aggregates={moveDestinationAggregates}
        sourceName={currentProfileName}
        targetDestination={moveTargetDestination}
        onTargetChange={setMoveTargetDestination}
        onCancel={closeMoveItem}
        onMove={confirmMoveItem}
        moving={movingItem}
      />

      <LinkedCopiesDialog
        choice={copyChoice}
        selected={copyChoiceSelected}
        onToggle={toggleCopyChoice}
        onCancel={closeCopyChoice}
        onConfirm={confirmCopyChoice}
        busy={copyChoiceBusy}
      />

      <section className="cf-sim-panel">
        <div className="cf-section-head cf-sim-head">
          <div>
            <span className="cf-section-kicker">Forward stress test</span>
            <h2>Is the portfolio sustainable?</h2>
            <p>
              Every run compares bull, neutral, and bear markets both with and without your additional income.
              {essentialsOnly && <b className="cf-sim-mode"> Charging essential expenses only.</b>}
            </p>
          </div>
          <button className="btn btn-primary" onClick={() => runSimulation()} disabled={simLoading || !items.length}>
            {simLoading ? 'Running six projections...' : 'Run sustainability test'}
          </button>
        </div>

        {settings && (
          <div className="cf-settings">
            <label>
              <span>Horizon</span>
              <div><input type="number" min="1" max="50" value={settings.horizon_years} onChange={e => setSettings({ ...settings, horizon_years: e.target.value })} /><b>years</b></div>
            </label>
            <label>
              <span>Expense inflation</span>
              <div><input type="number" min="-10" max="30" step="0.1" value={settings.expense_inflation_pct} onChange={e => setSettings({ ...settings, expense_inflation_pct: e.target.value })} /><b>%</b></div>
            </label>
            <label>
              <span>Portfolio income tax</span>
              <div><input type="number" min="0" max="95" step="0.1" value={settings.portfolio_tax_pct} onChange={e => setSettings({ ...settings, portfolio_tax_pct: e.target.value })} /><b>%</b></div>
            </label>
            <label>
              <span>Starting cash reserve</span>
              <div><b>$</b><input type="number" min="0" step="100" value={settings.starting_cash} onChange={e => setSettings({ ...settings, starting_cash: e.target.value })} /></div>
            </label>
            <label>
              <span>Unused income after bills</span>
              <select value={settings.surplus_mode} onChange={e => setSettings({ ...settings, surplus_mode: e.target.value })}>
                <option value="reinvest">Reinvest by buying more shares</option>
                <option value="cash">Keep as cash reserve</option>
              </select>
            </label>
            <button className="btn btn-secondary" onClick={saveSettings} disabled={saving}>Save assumptions</button>
          </div>
        )}

        {simulation && (
          <div className="cf-results-guide">
            <strong>What this projection is doing</strong>
            <p>
              It starts with {currentProfileName}&apos;s {money(simulation.portfolio?.value)} portfolio,
              producing {money(simulation.portfolio?.annual_income)} per year
              ({money((simulation.portfolio?.annual_income || 0) / 12)} per month before tax) at its current
              {' '}{Number(simulation.portfolio?.distribution_yield_pct || 0).toFixed(2)}% distribution rate.
            </p>
            <p>
              Distributions are cash paid by the holdings; market value is the changing price of those holdings.
              The model changes them separately and does not subtract a distribution from the portfolio value a second time.
            </p>
            <p>
              <b>All bills covered by income</b> means distributions and the income allowed in that column paid every
              projected bill for all {simulation.horizon_years} years—no shares were sold.
              {settings?.surplus_mode === 'reinvest'
                ? ' Any income left after bills buys more shares, increasing the projected portfolio and its future distributions.'
                : ' Income left after bills is kept in the projected cash reserve under your current setting.'}
            </p>
          </div>
        )}

        <div className="cf-scenario-grid">
          <div className="cf-grid-label" />
          <div className="cf-grid-colhead">
            <strong>Portfolio + additional income</strong>
            <span>Includes distributions and your saved Social Security or other income</span>
          </div>
          <div className="cf-grid-colhead">
            <strong>Portfolio distributions only</strong>
            <span>Excludes Social Security and every other additional-income entry</span>
          </div>
          {SCENARIOS.map(scenario => (
            <React.Fragment key={scenario.key}>
              <div className="cf-scenario-label" style={{ '--scenario-color': scenario.color }}>
                <strong>{scenario.label}</strong>
                <small>{scenarioDetail(scenario)}</small>
              </div>
              <ScenarioOutcome result={resultMap[`${scenario.key}:with`]} horizonYears={simulation?.horizon_years || settings?.horizon_years} surplusMode={settings?.surplus_mode} />
              <ScenarioOutcome result={resultMap[`${scenario.key}:without`]} horizonYears={simulation?.horizon_years || settings?.horizon_years} surplusMode={settings?.surplus_mode} />
            </React.Fragment>
          ))}
        </div>

        {scenarioMix.length > 0 && (
          <div className="cf-model-note">
            <div>
              <strong>Why distributions change differently from market prices</strong>
              <span>
                Each holding is grouped by how it produces income. In a bear market, the model reduces distributions
                according to that holding type, generally by less than its market-price decline. The percentages at right
                show how much each group contributes to this portfolio&apos;s income and value.
              </span>
            </div>
            <div className="cf-model-mix">
              {scenarioMix.map(row => (
                <span key={row.key}>
                  <b>{row.label}</b>
                  {Number(row.income_pct || 0).toFixed(0)}% of income · {Number(row.value_pct || 0).toFixed(0)}% of value
                </span>
              ))}
            </div>
          </div>
        )}

        {chartData.length > 0 && (
          <div className="cf-chart">
            <Plot
              data={chartData}
              layout={{
                paper_bgcolor: ct.paper,
                plot_bgcolor: ct.plot,
                font: { color: ct.font },
                title: { text: 'Projected Portfolio Balance', font: { size: 16 } },
                xaxis: { title: 'Year', gridcolor: ct.grid },
                yaxis: { title: 'Portfolio Value ($)', tickprefix: '$', tickformat: ',.0f', gridcolor: ct.grid },
                legend: { orientation: 'h', y: -0.2 },
                margin: { l: 75, r: 25, t: 50, b: 95 },
                height: 430,
                hovermode: 'x unified',
              }}
              config={{ responsive: true, displaylogo: false }}
              style={{ width: '100%' }}
            />
          </div>
        )}
      </section>
    </div>
  )
}
