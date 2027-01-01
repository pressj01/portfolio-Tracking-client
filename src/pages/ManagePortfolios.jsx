import { useState, useEffect, useCallback } from 'react'
import { useProfile } from '../context/ProfileContext'
import { useDialog } from '../components/DialogProvider'
import { API_BASE } from '../config'
import { clearDashboardCacheForSelection } from '../utils/dashboardCache'
import { formatMoney } from '../utils/money'
import { isRollupImportTarget } from '../utils/importWorkflow'
import { cashRowStamp, cashRowTitle, cashDriftLine, cashDriftTitle } from '../utils/cashSnapshot'
import { joinNames, ownerCandidates, ownerMembers, ownerSetupStage } from '../utils/ownerSetup'

const BROKER_OPTIONS = [
  { value: '', label: 'Not set' },
  { value: 'schwab', label: 'Charles Schwab' },
  { value: 'etrade', label: 'E*TRADE' },
  { value: 'fidelity', label: 'Fidelity' },
  { value: 'robinhood', label: 'Robinhood' },
  { value: 'shear_group', label: 'Shear Group' },
  { value: 'interactive_brokers', label: 'Interactive Brokers' },
  { value: 'rbc', label: 'RBC Direct Investing' },
  { value: 'wells_fargo', label: 'Wells Fargo' },
  { value: 'snowball', label: 'Snowball' },
  { value: 'other', label: 'Other / Manual' },
]

const guideBox = {
  border: '1px solid var(--p-333)', borderRadius: 6, padding: '0.75rem 1rem',
  marginBottom: '1rem', fontSize: '0.9rem', color: 'var(--p-aaa)', lineHeight: 1.55,
}
const guideList = { margin: '0.45rem 0 0 1.2rem', padding: 0 }

/** Step-by-step help for the optional Owner rollup, matched to where the user is. */
function OwnerGuide({ ownerActive, profiles, onCreate }) {
  const stage = ownerSetupStage({ ownerActive, profiles })
  const members = ownerMembers(profiles).map(p => p.name)
  const candidates = ownerCandidates(profiles).map(p => p.name)
  const heading = <strong style={{ color: 'var(--text)' }}>Owner account (optional)</strong>

  if (stage === 'none') {
    return <div style={guideBox} role="region" aria-label="How to set up the Owner account">
      {heading}{' '}
      — combines several of your accounts into one view, with their holdings, income, cash and history added together.
      You don&apos;t have one yet. To set it up:
      <ol style={guideList}>
        <li>Create each brokerage account with <strong>+ New Portfolio</strong> and import that account&apos;s files into it.</li>
        <li>
          Click{' '}
          <button className="btn btn-sm" type="button" onClick={onCreate}>+ Create Owner</button>
          {' '}(also at the top right). Owner starts empty.
        </li>
        <li>In the table below, tick <strong>In Owner</strong> for each account to include. Only accounts set to <strong>User-owned</strong> can be ticked.</li>
        <li>Choose <strong>Owner</strong> in the portfolio selector at the top of the app to see the combined totals.</li>
      </ol>
    </div>
  }

  if (stage === 'empty') {
    return <div style={{ ...guideBox, borderColor: 'var(--warning, #f0ad4e)' }} role="status">
      {heading}{' '}
      — you already have an Owner (the first row below), but it doesn&apos;t include any accounts yet.
      Tick <strong>In Owner</strong> next to each account to add
      {candidates.length ? <> ({joinNames(candidates, 4)} can be added)</> : null}.
      Only accounts set to <strong>User-owned</strong> can be ticked. Then choose <strong>Owner</strong> in the portfolio selector to see the combined totals.
    </div>
  }

  return <div style={guideBox} role="status">
    {heading}{' '}
    — set up. It combines {members.length === 1 ? 'one account' : `${members.length} accounts`}: <strong style={{ color: 'var(--text)' }}>{joinNames(members)}</strong>.
    Choose <strong>Owner</strong> in the portfolio selector to see them together.
    To add or remove an account, tick or untick its <strong>In Owner</strong> box below.
    {' '}There is only one Owner, so there is nothing more to create.
  </div>
}

export default function ManagePortfolios() {
  const {
    profiles,
    refreshProfiles,
    refreshAggregates,
    aggregates,
    isAggregate,
    aggregateId,
    profileId,
    setProfileId,
    setAggregateSelection,
  } = useProfile()
  const dialog = useDialog()
  const [summary, setSummary] = useState([])
  const [ownerImportUsed, setOwnerImportUsed] = useState(false)
  const [ownerActive, setOwnerActive] = useState(false)
  const [ownerMemberCount, setOwnerMemberCount] = useState(0)
  const [editingId, setEditingId] = useState(null)
  const [editName, setEditName] = useState('')
  const [editBrokerSource, setEditBrokerSource] = useState('')
  const [editingAggId, setEditingAggId] = useState(null)
  const [editAggName, setEditAggName] = useState('')
  const [reconcileAggId, setReconcileAggId] = useState('owner') // 'owner' = use include_in_owner; else aggregate id
  const [reconciling, setReconciling] = useState(false)
  const [busyAction, setBusyAction] = useState(null)
  const [selectorPreferenceError, setSelectorPreferenceError] = useState('')
  const [editingCashId, setEditingCashId] = useState(null)
  const [editCash, setEditCash] = useState('')
  const [cashError, setCashError] = useState('')

  const loadSummary = useCallback(() => {
    fetch(`${API_BASE}/api/profiles/summary`)
      .then(r => r.json())
      .then(data => {
        const nextProfiles = (data.profiles || []).map(profile => ({
          ...profile,
          // Keep hot-reloaded frontends compatible with a backend process
          // that has not restarted yet and therefore does not emit is_owner.
          is_owner: profile.is_owner ?? Number(profile.id) === 1,
        }))
        const hasOwner = nextProfiles.some(profile => profile.is_owner)
        setSummary(nextProfiles)
        setOwnerImportUsed(data.owner_import_used || false)
        setOwnerActive(data.owner_active == null ? hasOwner : !!data.owner_active)
        setOwnerMemberCount(Number(
          data.owner_member_count
            ?? nextProfiles.filter(profile => !profile.is_owner && profile.include_in_owner).length
        ))
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    loadSummary()
  }, [loadSummary])

  const createPortfolio = async () => {
    const name = await dialog.prompt('Enter portfolio name:')
    if (!name) return
    const res = await fetch(`${API_BASE}/api/profiles`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, broker_source: '' }),
    })
    if (res.ok) {
      await refreshProfiles()
      loadSummary()
    }
  }

  const createOwner = async () => {
    const ok = await dialog.confirm(
      'Create Owner?\n\nOwner is an optional rollup, not a brokerage account. After creating it, use the Owner column to choose which regular accounts it combines.'
    )
    if (!ok) return
    const res = await fetch(`${API_BASE}/api/owner`, { method: 'POST' })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) {
      await dialog.alert(data.error || 'Could not create Owner.')
      return
    }
    await refreshProfiles()
    loadSummary()
    setProfileId('1')
  }

  const startRename = (p) => {
    setEditingId(p.id)
    setEditName(p.name)
    setEditBrokerSource(p.broker_source || '')
  }

  const saveRename = async (id) => {
    if (!editName.trim()) { setEditingId(null); return }
    const res = await fetch(`${API_BASE}/api/profiles/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: editName.trim(), broker_source: editBrokerSource }),
    })
    if (res.ok) {
      await refreshProfiles()
      loadSummary()
    }
    setEditingId(null)
  }

  // Deliberately no lock: the next broker import overwrites this without
  // asking, exactly as this overwrites the last import. Cash is the one field
  // where the broker outranks a typed figure, because a typed figure is a
  // snapshot that starts decaying the moment the next distribution settles.
  const saveCash = async (p) => {
    const raw = editCash.trim().replace(/[$,\s]/g, '')
    const value = Number(raw)
    // Negative is allowed: a margin debit is stored as negative cash, and the
    // importers already write it that way.
    if (raw === '' || !Number.isFinite(value)) {
      setCashError('Enter a cash balance, for example 1343.98 or -250.')
      return
    }
    const res = await fetch(`${API_BASE}/api/profiles/${p.id}/cash`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ cash_value: value }),
    })
    const body = await res.json().catch(() => ({}))
    if (!res.ok) {
      setCashError(body.error || 'Could not save the cash balance.')
      return
    }
    setCashError('')
    setEditingCashId(null)
    loadSummary()
  }

  const saveBrokerSource = async (p, brokerSource) => {
    const res = await fetch(`${API_BASE}/api/profiles/${p.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: p.name, broker_source: brokerSource }),
    })
    if (res.ok) {
      await refreshProfiles()
      loadSummary()
    }
  }

  // Clear, Reset, and Delete all run through one warned flow: read back exactly
  // what the action would remove, show it, then require the name typed. The
  // server re-checks the name, so nothing here can fire on a stray click.
  const ACTIONS = {
    clear: {
      verb: 'Clear',
      headline: (name, n) => `CLEAR ${n} holdings and transaction record(s) for "${name}"?`,
      empty: (name) => `"${name}" has no holdings or transaction data to clear.`,
      request: (p) => ({ url: `${API_BASE}/api/profiles/${p.id}/clear`, method: 'POST' }),
    },
    reset: {
      verb: 'Reset',
      headline: (name, n) => `PERMANENTLY DELETE all ${n} position and transaction record(s) for "${name}"?`,
      empty: (name) => `"${name}" has no positions or transactions to delete. It is already ready to import.`,
      request: (p) => ({ url: `${API_BASE}/api/profiles/${p.id}/reset`, method: 'POST' }),
    },
    delete: {
      verb: 'Delete',
      headline: (name, n) => `PERMANENTLY DELETE the portfolio "${name}" and all ${n} of its record(s)?`,
      empty: (name) => `Delete the empty portfolio "${name}"?`,
      request: (p) => ({ url: `${API_BASE}/api/profiles/${p.id}`, method: 'DELETE' }),
    },
  }

  const runDestructiveAction = async (p, scope) => {
    const action = ACTIONS[scope]
    setBusyAction(`${p.id}:${scope}`)
    try {
      const previewRes = await fetch(`${API_BASE}/api/profiles/${p.id}/data-preview?scope=${scope}`)
      const preview = await previewRes.json()
      if (!previewRes.ok) {
        await dialog.alert(preview.error || `Could not read "${p.name}" before running ${action.verb}.`)
        return
      }
      // Nothing to remove: Clear/Reset are pointless, but an empty portfolio is
      // still worth deleting, so only that one carries on to the warning.
      if (!preview.total && scope !== 'delete') {
        await dialog.alert(action.empty(p.name))
        return
      }

      const s = preview.summary || {}
      const lines = [
        ['Positions', s.positions],
        ['Transactions', s.transactions],
        ['Option trades', s.option_trades],
        ['Dividend payments', s.dividend_payments],
        ['Other linked records', s.other_records],
      ].filter(([, n]) => n > 0).map(([label, n]) => `  • ${label}: ${n}`)

      const kept = preview.preserved || []
      const warning = [
        action.headline(p.name, preview.total),
        '',
        ...(lines.length ? ['This removes:', ...lines, ''] : []),
        ...(kept.length ? ['Kept: ' + kept.join('; ') + '.', ''] : []),
        ...(preview.removes_portfolio
          ? ['The portfolio itself is removed from the selector and from any aggregates.', '']
          : []),
        'A database backup is saved first — you can restore it from the Import page.',
        'Other portfolios are not touched.',
      ].join('\n')

      if (!(await dialog.confirm(warning))) return

      const typed = await dialog.prompt(`Last check. Type the portfolio name exactly to ${action.verb.toLowerCase()} it: ${p.name}`)
      if (typed === null) return
      if (String(typed).trim() !== p.name.trim()) {
        await dialog.alert('Name did not match. Nothing was changed.')
        return
      }

      const { url, method } = action.request(p)
      const res = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirm_name: p.name }),
      })
      const data = await res.json()
      if (!res.ok) {
        await dialog.alert(data.error || `${action.verb} failed.`)
        return
      }
      clearDashboardCacheForSelection(`p:${p.id}`)
      loadSummary()
      await refreshProfiles()
      if (scope === 'delete') await refreshAggregates()
      await dialog.alert(
        `${data.message}${data.backup ? `\n\nBackup saved: ${data.backup}` : ''}`
      )
    } catch (e) {
      await dialog.alert(`${action.verb} failed: ${e.message}`)
    } finally {
      setBusyAction(null)
    }
  }

  const clearPortfolioData = (p) => runDestructiveAction(p, 'clear')
  const resetPortfolio = (p) => runDestructiveAction(p, 'reset')
  const deletePortfolio = (p) => runDestructiveAction(p, 'delete')

  const toggleIncludeInOwner = async (p) => {
    const newVal = !p.include_in_owner
    const res = await fetch(`${API_BASE}/api/profiles/${p.id}/include-in-owner`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ include: newVal }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) {
      await dialog.alert(data.error || 'Could not update Owner membership.')
      return
    }
    clearDashboardCacheForSelection('p:1')
    await refreshProfiles()
    loadSummary()
  }

  const saveSelectorPreference = async (path, options, fallbackMessage) => {
    try {
      const res = await fetch(`${API_BASE}${path}`, options)
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        setSelectorPreferenceError(data.error || `${fallbackMessage} (HTTP ${res.status})`)
        return false
      }
      setSelectorPreferenceError('')
      return true
    } catch (error) {
      setSelectorPreferenceError(`${fallbackMessage}: ${error.message}`)
      return false
    }
  }

  const saveAccountOwnership = async (p, isUserOwned) => {
    const res = await fetch(`${API_BASE}/api/profiles/${p.id}/ownership`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_user_owned: isUserOwned }),
    })
    if (res.ok) {
      clearDashboardCacheForSelection('p:1')
      await refreshProfiles()
      loadSummary()
    }
  }

  const toggleProfileSelectorVisibility = async (p) => {
    const nextVisible = !!p.hidden_from_selector
    const saved = await saveSelectorPreference(`/api/profiles/${p.id}/selector-visibility`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ visible: nextVisible }),
    }, `Could not update ${p.name} selector visibility`)
    if (saved) {
      await refreshProfiles()
      loadSummary()
      if (!isAggregate && profileId === p.id && !nextVisible) {
        const fallback = profiles.find(profile => profile.id !== p.id && !profile.hidden_from_selector)
        if (fallback) setProfileId(fallback.id)
        else if (aggregates.length) setAggregateSelection(aggregates[0].id)
      }
    }
  }

  const moveProfile = async (profileIdToMove, direction) => {
    const orderedIds = profiles.map(p => p.id)
    const index = orderedIds.indexOf(profileIdToMove)
    const target = index + direction
    if (index < 0 || target < 0 || target >= orderedIds.length) return
    ;[orderedIds[index], orderedIds[target]] = [orderedIds[target], orderedIds[index]]
    const saved = await saveSelectorPreference('/api/profiles/order', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ordered_ids: orderedIds }),
    }, 'Could not save the portfolio order')
    if (saved) {
      await refreshProfiles()
      loadSummary()
    }
  }

  // ── Aggregate CRUD ────────────────────────────────────────────────────
  const createAggregate = async () => {
    const name = await dialog.prompt('Name for the new aggregate:')
    if (!name || !name.trim()) return
    const res = await fetch(`${API_BASE}/api/aggregates`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name.trim(), member_ids: [] }),
    })
    if (res.ok) await refreshAggregates()
  }

  const startRenameAggregate = (agg) => {
    setEditingAggId(agg.id)
    setEditAggName(agg.name)
  }

  const saveAggregateName = async (aggId) => {
    if (!editAggName.trim()) { setEditingAggId(null); return }
    const res = await fetch(`${API_BASE}/api/aggregates/${aggId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: editAggName.trim() }),
    })
    if (res.ok) await refreshAggregates()
    setEditingAggId(null)
  }

  const deleteAggregate = async (agg) => {
    const ok = await dialog.confirm(`Delete aggregate "${agg.name}"? Member portfolios are not affected.`)
    if (!ok) return
    const res = await fetch(`${API_BASE}/api/aggregates/${agg.id}`, { method: 'DELETE' })
    if (res.ok) {
      await refreshAggregates()
      if (isAggregate && aggregateId === agg.id) {
        const fallback = profiles.find(profile => !profile.hidden_from_selector)
        if (fallback) setProfileId(fallback.id)
      }
    }
  }

  const toggleAggMember = async (agg, profileId) => {
    const isMember = agg.member_ids.includes(profileId)
    const nextMembers = isMember
      ? agg.member_ids.filter(id => id !== profileId)
      : [...agg.member_ids, profileId]
    const res = await fetch(`${API_BASE}/api/aggregates/${agg.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ member_ids: nextMembers }),
    })
    if (res.ok) await refreshAggregates()
  }

  const toggleAggregateSelectorVisibility = async (agg) => {
    const nextHidden = !agg.hidden_from_selector
    const saved = await saveSelectorPreference(`/api/aggregates/${agg.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ hidden_from_selector: nextHidden }),
    }, `Could not update ${agg.name} selector visibility`)
    if (saved) {
      await refreshAggregates()
      if (isAggregate && aggregateId === agg.id && nextHidden) {
        const fallback = profiles.find(profile => !profile.hidden_from_selector)
        if (fallback) setProfileId(fallback.id)
      }
    }
  }

  const moveAggregate = async (aggregateIdToMove, direction) => {
    const orderedIds = aggregates.map(agg => agg.id)
    const index = orderedIds.indexOf(aggregateIdToMove)
    const target = index + direction
    if (index < 0 || target < 0 || target >= orderedIds.length) return
    ;[orderedIds[index], orderedIds[target]] = [orderedIds[target], orderedIds[index]]
    const saved = await saveSelectorPreference('/api/aggregates/order', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ordered_ids: orderedIds }),
    }, 'Could not save the aggregate order')
    if (saved) await refreshAggregates()
  }

  // ── Owner reconciliation ─────────────────────────────────────────────
  const reconcileOwner = async () => {
    let included, label
    if (reconcileAggId === 'owner') {
      included = summary.filter(p => p.id !== 1 && p.include_in_owner)
      label = `${included.length} sub-portfolio(s) marked "Owner"`
    } else {
      const agg = aggregates.find(a => a.id === Number(reconcileAggId))
      if (!agg) {
        await dialog.alert('Selected aggregate no longer exists.')
        return
      }
      const memberSet = new Set(agg.member_ids)
      included = summary.filter(p => p.id !== 1 && memberSet.has(p.id))
      label = `aggregate "${agg.name}"`
    }
    if (included.length === 0) {
      await dialog.alert('No source portfolios found. Pick a different source or mark portfolios under "Owner".')
      return
    }
    const ok = await dialog.confirm(
      `Sync Owner from ${label}?\n\nThis will update Owner holdings to match the combined totals of: ${included.map(p => p.name).join(', ')}.`
    )
    if (!ok) return

    setReconciling(true)
    try {
      const sourceIds = included.map(p => p.id)
      const res = await fetch(`${API_BASE}/api/profiles/reconcile-owner`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source_ids: sourceIds }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || 'Sync failed')
      clearDashboardCacheForSelection('p:1')
      await dialog.alert(data.message)
      loadSummary()
    } catch (e) {
      await dialog.alert(`Error: ${e.message}`)
    } finally {
      setReconciling(false)
    }
  }

  const fmt = (v) => formatMoney(v, { zeroIfInvalid: true })
  const regularProfiles = summary.filter(p => !(p.is_owner || p.id === 1))

  return (
    <div className="page">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
        <h2>Manage Portfolios</h2>
        <div style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap', justifyContent: 'flex-end' }}>
          {!ownerActive && (
            <button className="btn" onClick={createOwner}>+ Create Owner</button>
          )}
          <button className="btn btn-primary" onClick={createPortfolio}>+ New Portfolio</button>
        </div>
      </div>

      <OwnerGuide ownerActive={ownerActive} profiles={summary} onCreate={createOwner} />

      <details className="tracker-help" style={{ marginBottom: '1.25rem' }}>
        <summary>More about the Owner account</summary>
        <div className="tracker-help-footer">
          <p>
            <strong>Owner combines its member accounts.</strong> It combines the regular brokerage
            accounts you check in the Owner column and shows their holdings, income, cash, and
            supported history together. Schwab, Fidelity, E*TRADE, Interactive Brokers, RBC Direct
            Investing, Wells Fargo, Shear Group, and manual accounts can all be members.
          </p>
          <ul>
            <li>Create each brokerage account normally and import only that account&apos;s files into it.</li>
            <li>Click <strong>Create Owner</strong> when you want the rollup (the button shows only while there is no Owner), then tick <strong>In Owner</strong> for each account to include.</li>
            <li>Only accounts whose Account Type is <strong>User-owned</strong> can be included. Test or demo accounts stay out of Owner&apos;s totals.</li>
            <li>When Owner has members, import each account&apos;s files into that account. Owner combines their balances.</li>
            <li>If Owner has no members and holds your single account, set its broker source and use the single-account import. The portfolio name does not require an All Accounts file.</li>
            <li>The Show checkbox can hide Owner from the selector without deleting it.</li>
            <li>To delete Owner, first uncheck every member. Deleting Owner never deletes its brokerage accounts.</li>
          </ul>
        </div>
      </details>

      <div
        style={{
          border: '1px solid var(--p-333)', borderRadius: '6px', padding: '0.75rem 1rem',
          marginBottom: '1.25rem', fontSize: '0.9rem', color: 'var(--p-aaa)',
        }}
      >
        <strong style={{ color: 'var(--text)' }}>The three Actions that remove data</strong>
        <ul style={{ margin: '0.5rem 0 0.5rem 1.1rem', padding: 0, lineHeight: 1.6 }}>
          <li>
            <strong style={{ color: 'var(--p-f0ad4e)' }}>Clear</strong> — empties the holdings
            and the transaction ledger behind them. <em>Keeps</em> the portfolio, option trades,
            the DRIP contribution schedule, NAV history, categories, and saved plans. Use it to
            reload from a fresh export.
          </li>
          <li>
            <strong style={{ color: 'var(--p-f0ad4e)' }}>Reset</strong> — also empties option
            trades and the DRIP contribution schedule. <em>Keeps</em> the portfolio, NAV history,
            categories, and saved plans. Use it to start an import over from scratch.
          </li>
          <li>
            <strong style={{ color: 'var(--p-ef9a9a)' }}>Delete</strong> — removes the portfolio
            itself along with everything it holds. It disappears from the portfolio selector and
            from any aggregates. Owner can be deleted after all of its members are removed; its
            brokerage accounts are not deleted.
          </li>
        </ul>
        All three take a database backup first (restore it from the Import page), warn you with
        the exact record counts, and require you to type the portfolio name before anything is
        removed. Other portfolios are never touched.
      </div>

      {selectorPreferenceError && <div className="alert alert-error">{selectorPreferenceError}</div>}

      {/* Collapsed by default, like the other screens' help. The Cash column is
          the part that surprises people: it is a dated snapshot, not a live
          balance, and the rules about what overwrites what only make sense once
          that is said out loud. */}
      <details className="tracker-help">
        <summary>How does the Cash column work?</summary>
        <p className="tracker-help-footer">
          Cash is a <strong>dated snapshot, not a live balance</strong>. A broker import writes it,
          and it then stands untouched until something writes it again. Every screen that shows it
          also shows the day it was written, because on a portfolio of weekly payers settling on
          different days something lands nearly every business day — so a figure from Tuesday can be
          hundreds of dollars light by Friday without anything being wrong.
        </p>
        <div className="tracker-help-grid">
          <section>
            <h3>Setting it by hand</h3>
            <ul>
              <li>Click the amount in the <strong>Cash</strong> column, type the balance, press Enter. Escape cancels.</li>
              <li>Negative is allowed — a margin debit is real cash owed, and the importers already store it that way.</li>
              <li>Set it on the <strong>individual account</strong>. Owner and aggregates add up their members rather than holding cash of their own, so they refuse the edit instead of stranding a figure nothing reads.</li>
            </ul>
          </section>
          <section>
            <h3>What wins: the import</h3>
            <ul>
              <li><strong>Last write wins, whoever wrote it.</strong> Your typed figure replaces the last import; the next import replaces your typed figure.</li>
              <li>There is deliberately <strong>no lock</strong>. Cash is the one field where the broker outranks you: a number you type is right for the moment you type it, while the import is right for its own day.</li>
              <li>An account the import file does not mention is left alone, so a partial import never wipes cash you entered elsewhere.</li>
            </ul>
          </section>
          <section>
            <h3>Reading the date line</h3>
            <ul>
              <li><strong>as imported 8/26 · 3 days ago</strong> — a broker import wrote it, and that is how far back.</li>
              <li><strong>entered by hand today</strong> — you typed it.</li>
              <li><strong>date unknown</strong> — the account holds cash but never recorded when the figure was written.</li>
              <li>On the account card, a total covering several accounts reports the <strong>oldest</strong> of them, since a sum is only as current as its stalest part.</li>
            </ul>
          </section>
          <section>
            <h3>&quot;+$125.60 paid since · at least $13,039.93&quot;</h3>
            <ul>
              <li>Distributions that settled <em>after</em> the balance was written, added on — what the payment ledger already knows changed.</li>
              <li>It says <strong>at least</strong> because it is a floor. Trades, option premium, fees and interest also move cash and leave no trace in that ledger, so the real balance is usually higher.</li>
              <li>Reinvested (DRIP) holdings are left out: that money bought shares instead of settling as cash, so counting it would invent money.</li>
              <li>A payment on the same day the balance was written is already inside it and is not counted twice.</li>
            </ul>
          </section>
        </div>
      </details>

      <table className="holdings-table" style={{ marginBottom: '2rem' }}>
        <thead>
          <tr>
            <th>Name</th>
            <th>Broker Source</th>
            <th>Account Type</th>
            <th style={{ textAlign: 'center' }} title="Show this portfolio in the navbar portfolio selector">Show</th>
            <th style={{ textAlign: 'center' }} title="Tick to include this account in the Owner rollup">In Owner</th>
            <th style={{ textAlign: 'right' }}>Holdings</th>
            <th
              style={{ textAlign: 'right' }}
              title="Cash as of the last broker import, or as you last entered it. The next import overwrites it."
            >Cash</th>
            <th style={{ textAlign: 'right' }}>Total Value</th>
            <th style={{ textAlign: 'right' }}>Created</th>
            <th style={{ textAlign: 'center' }}>Actions</th>
          </tr>
        </thead>
        <tbody>
          {summary.map((p, index) => (
            <tr key={p.id}>
              <td>
                {isRollupImportTarget({ profile: p, ownerSourceCount: ownerMemberCount }) ? (
                  <span title="Owner is a rollup identity and cannot be renamed">
                    <strong>Owner</strong>
                    {p.name !== 'Owner' && (
                      <small style={{ display: 'block', color: 'var(--text-dim)' }}>
                        Previously named {p.name}
                      </small>
                    )}
                  </span>
                ) : editingId === p.id ? (
                  <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
                    <input
                      className="dialog-input"
                      style={{ width: '200px', padding: '0.2rem 0.5rem' }}
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      onKeyDown={(e) => { if (e.key === 'Enter') saveRename(p.id); if (e.key === 'Escape') setEditingId(null) }}
                      autoFocus
                    />
                    <button className="btn btn-sm" onClick={() => saveRename(p.id)}>Save</button>
                    <button className="btn btn-sm" onClick={() => setEditingId(null)}>Cancel</button>
                  </div>
                ) : (
                  <span
                    style={{ cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '0.35rem', borderBottom: '1px dashed var(--accent)' }}
                    onClick={() => startRename(p)}
                    title="Click to rename"
                  >
                    {p.name}
                    <span style={{ fontSize: '0.75rem', opacity: 0.7 }} aria-hidden="true">✎</span>
                  </span>
                )}
              </td>
              <td>
                {isRollupImportTarget({ profile: p, ownerSourceCount: ownerMemberCount }) ? (
                  <span title="Owner combines brokerage accounts and is not tied to a broker">Rollup — no broker</span>
                ) : <select
                  value={editingId === p.id ? editBrokerSource : (p.broker_source || '')}
                  onChange={(e) => {
                    if (editingId === p.id) {
                      setEditBrokerSource(e.target.value)
                    } else {
                      saveBrokerSource(p, e.target.value)
                    }
                  }}
                  style={{ width: '150px' }}
                  title="Matching broker imports are authorized by this source, regardless of the portfolio name"
                >
                  {BROKER_OPTIONS.map(opt => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>}
              </td>
              <td>
                <select
                  value={p.is_user_owned ? 'owned' : 'test'}
                  disabled={!!p.is_owner}
                  onChange={(e) => saveAccountOwnership(p, e.target.value === 'owned')}
                  style={{ width: '150px' }}
                  title={p.is_owner ? 'Owner is always user-owned' : 'Classify this portfolio without deleting its data'}
                  aria-label={`Account type for ${p.name}`}
                >
                  <option value="owned">User-owned</option>
                  <option value="test">Test / non-owned</option>
                </select>
              </td>
              <td style={{ textAlign: 'center' }}>
                <input
                  type="checkbox"
                  checked={!p.hidden_from_selector}
                  onChange={() => toggleProfileSelectorVisibility(p)}
                  title="Show this portfolio in the portfolio selector"
                  aria-label={`Show ${p.name} in the portfolio selector`}
                />
              </td>
              <td style={{ textAlign: 'center' }}>
                {p.is_owner ? (
                  <span title="This is the Owner rollup">—</span>
                ) : (
                  <input
                    type="checkbox"
                    checked={!!p.include_in_owner}
                    disabled={!ownerActive || !p.is_user_owned}
                    onChange={() => toggleIncludeInOwner(p)}
                    title={
                      !ownerActive
                        ? 'Create Owner before adding accounts to it'
                        : p.is_user_owned
                          ? 'Include in Owner'
                          : 'Test / non-owned accounts cannot be included in Owner'
                    }
                  />
                )}
              </td>
              <td style={{ textAlign: 'right' }}>{p.holdings_count}</td>
              <td style={{ textAlign: 'right' }}>
                {p.is_owner ? (
                  <span title="Owner totals cash from its member accounts">—</span>
                ) : editingCashId === p.id ? (
                  <div style={{ display: 'flex', gap: '0.3rem', justifyContent: 'flex-end' }}>
                    <input
                      className="input input-sm"
                      style={{ width: '6.5rem', textAlign: 'right' }}
                      value={editCash}
                      autoFocus
                      onChange={e => setEditCash(e.target.value)}
                      onKeyDown={e => {
                        if (e.key === 'Enter') saveCash(p)
                        if (e.key === 'Escape') { setEditingCashId(null); setCashError('') }
                      }}
                      aria-label={`Cash balance for ${p.name}`}
                    />
                    <button className="btn btn-sm" onClick={() => saveCash(p)}>Save</button>
                  </div>
                ) : (
                  <button
                    className="btn btn-sm"
                    style={{ background: 'none', border: 'none', padding: 0, cursor: 'pointer' }}
                    onClick={() => {
                      setEditingCashId(p.id)
                      setEditCash(String(p.cash_value ?? 0))
                      setCashError('')
                    }}
                    title={cashRowTitle(p)}
                  >
                    {fmt(p.cash_value)}
                  </button>
                )}
                {/* The date is the point. A bare figure reads as current when it
                    is usually a few days behind, and on a book of staggered
                    weekly payers cash moves nearly every business day. */}
                <div style={{ fontSize: '0.68rem', color: 'var(--text-dim)' }}>
                  {cashRowStamp(p)}
                </div>
                {/* A floor, not a balance: it counts distributions the ledger
                    knows about and cannot see trades. Hence "at least". */}
                {cashDriftLine(p.cash_drift, p.cash_value, fmt) && (
                  <div
                    style={{ fontSize: '0.68rem', color: 'var(--text-dim)' }}
                    title={cashDriftTitle(p.cash_drift)}
                  >
                    {cashDriftLine(p.cash_drift, p.cash_value, fmt)}
                  </div>
                )}
                {editingCashId === p.id && cashError && (
                  <div style={{ fontSize: '0.68rem', color: 'var(--warn, #ffb86c)' }}>{cashError}</div>
                )}
              </td>
              <td style={{ textAlign: 'right' }}>{fmt(p.total_value)}</td>
              <td style={{ textAlign: 'right' }}>{p.created_at ? new Date(p.created_at).toLocaleDateString() : ''}</td>
              <td style={{ textAlign: 'center' }}>
                <button className="btn btn-sm" onClick={() => moveProfile(p.id, -1)} disabled={index === 0} title="Move portfolio up" aria-label={`Move ${p.name} up`}>↑</button>
                <button className="btn btn-sm" style={{ marginLeft: '0.3rem' }} onClick={() => moveProfile(p.id, 1)} disabled={index === summary.length - 1} title="Move portfolio down" aria-label={`Move ${p.name} down`}>↓</button>
                <button className="btn btn-sm" onClick={() => setProfileId(String(p.id))} title="Switch to this portfolio">Select</button>
                {!p.is_owner && (
                  <>
                    <button
                      className="btn btn-sm"
                      style={{ marginLeft: '0.5rem', borderColor: 'var(--p-f0ad4e)', color: 'var(--p-f0ad4e)' }}
                      onClick={() => clearPortfolioData(p)}
                      disabled={busyAction === `${p.id}:clear`}
                      title="Empty the holdings and transaction ledger, keeping the portfolio, option trades, and the DRIP contribution schedule"
                    >
                      {busyAction === `${p.id}:clear` ? 'Clearing…' : 'Clear'}
                    </button>
                    <button
                      className="btn btn-sm"
                      style={{ marginLeft: '0.5rem', borderColor: 'var(--p-f0ad4e)', color: 'var(--p-f0ad4e)' }}
                      onClick={() => resetPortfolio(p)}
                      disabled={busyAction === `${p.id}:reset`}
                      title="Empty holdings, the transaction ledger, option trades, and the DRIP contribution schedule, keeping the portfolio so you can import it again from scratch"
                    >
                      {busyAction === `${p.id}:reset` ? 'Resetting…' : 'Reset'}
                    </button>
                  </>
                )}
                {(!p.is_owner || ownerMemberCount === 0) && (
                  <button
                    className="btn btn-sm btn-danger"
                    style={{ marginLeft: '0.5rem' }}
                    onClick={() => deletePortfolio(p)}
                    disabled={busyAction === `${p.id}:delete`}
                    title={p.is_owner
                      ? 'Delete the empty Owner rollup; brokerage accounts are not affected'
                      : 'Remove the portfolio itself along with all of its data — it disappears from the selector and from any aggregates'}
                  >
                    {busyAction === `${p.id}:delete` ? 'Deleting…' : 'Delete'}
                  </button>
                )}
                {p.is_owner && ownerMemberCount > 0 && (
                  <button
                    className="btn btn-sm btn-danger"
                    style={{ marginLeft: '0.5rem' }}
                    disabled
                    title={`Remove ${ownerMemberCount} member account${ownerMemberCount === 1 ? '' : 's'} from Owner before deleting it`}
                  >Delete</button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {/* ── Aggregates section ───────────────────────────────────────────── */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.75rem' }}>
        <h3 style={{ margin: 0 }}>Aggregates</h3>
        <button className="btn btn-primary btn-sm" onClick={createAggregate}>+ Add Aggregate</button>
      </div>
      <p style={{ color: 'var(--p-aaa)', marginBottom: '1rem', fontSize: '0.9rem' }}>
        Define one or more virtual portfolios that combine selected real portfolios. Use the controls below to order them or hide one from the portfolio selector.
      </p>

      {regularProfiles.length === 0 ? (
        <p style={{ color: 'var(--p-888)', fontStyle: 'italic' }}>Add at least one regular portfolio to use aggregates.</p>
      ) : aggregates.length === 0 ? (
        <p style={{ color: 'var(--p-888)', fontStyle: 'italic' }}>No aggregates yet. Click "+ Add Aggregate" to create one.</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          {aggregates.map((agg, index) => (
            <div key={agg.id} style={{ border: '1px solid var(--p-333)', borderRadius: '6px', padding: '0.75rem 1rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '0.75rem', marginBottom: '0.5rem' }}>
                {editingAggId === agg.id ? (
                  <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                    <input
                      className="dialog-input"
                      style={{ width: '240px', padding: '0.3rem 0.5rem' }}
                      value={editAggName}
                      onChange={(e) => setEditAggName(e.target.value)}
                      onKeyDown={(e) => { if (e.key === 'Enter') saveAggregateName(agg.id); if (e.key === 'Escape') setEditingAggId(null) }}
                      autoFocus
                    />
                    <button className="btn btn-sm" onClick={() => saveAggregateName(agg.id)}>Save</button>
                    <button className="btn btn-sm" onClick={() => setEditingAggId(null)}>Cancel</button>
                  </div>
                ) : (
                  <span
                    style={{ cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '0.4rem', fontWeight: 600, fontSize: '1.05rem', borderBottom: '1px dashed var(--accent)' }}
                    onClick={() => startRenameAggregate(agg)}
                    title="Click to rename"
                  >
                    {agg.name}
                    <span style={{ fontSize: '0.75rem', opacity: 0.7 }} aria-hidden="true">✎</span>
                  </span>
                )}
                <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem', fontSize: '0.8rem', color: 'var(--p-aaa)', cursor: 'pointer' }} title="Show this aggregate in the portfolio selector">
                    <input type="checkbox" checked={!agg.hidden_from_selector} onChange={() => toggleAggregateSelectorVisibility(agg)} />
                    Show
                  </label>
                  <button className="btn btn-sm" onClick={() => moveAggregate(agg.id, -1)} disabled={index === 0} title="Move aggregate up" aria-label={`Move ${agg.name} up`}>↑</button>
                  <button className="btn btn-sm" onClick={() => moveAggregate(agg.id, 1)} disabled={index === aggregates.length - 1} title="Move aggregate down" aria-label={`Move ${agg.name} down`}>↓</button>
                  <button className="btn btn-sm" onClick={() => setAggregateSelection(agg.id)} title="View this aggregate">Select</button>
                  <button className="btn btn-sm btn-danger" onClick={() => deleteAggregate(agg)}>Delete</button>
                </div>
              </div>
              <div style={{ color: 'var(--p-aaa)', fontSize: '0.85rem', marginBottom: '0.4rem' }}>
                Members ({agg.member_ids.length} of {regularProfiles.length}):
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem 1rem' }}>
                {regularProfiles.map(p => (
                  <label key={p.id} style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem', fontSize: '0.9rem', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={agg.member_ids.includes(p.id)}
                      onChange={() => toggleAggMember(agg, p.id)}
                    />
                    {p.name}{p.is_user_owned ? '' : ' (test / non-owned)'}
                  </label>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {ownerActive && ownerImportUsed && (
        <div style={{ marginTop: '2rem', paddingTop: '1.5rem', borderTop: '1px solid var(--p-333)' }}>
          <h3 style={{ marginBottom: '0.5rem' }}>Sync Owner</h3>
          <p style={{ color: 'var(--p-aaa)', marginBottom: '1rem', fontSize: '0.9rem' }}>
            Update Owner (profile 1) to match the combined totals of a chosen source set. Missing tickers are added; tickers no longer in the source are removed.
          </p>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '0.75rem', flexWrap: 'wrap' }}>
            <label style={{ fontSize: '0.9rem', color: 'var(--p-ccc)' }}>Source:</label>
            <select
              value={reconcileAggId}
              onChange={(e) => setReconcileAggId(e.target.value)}
              style={{ minWidth: '240px' }}
            >
              <option value="owner">Portfolios marked "Owner" above</option>
              {aggregates.map(agg => (
                <option key={agg.id} value={agg.id}>Aggregate: {agg.name}</option>
              ))}
            </select>
          </div>
          <button
            className="btn btn-primary"
            onClick={reconcileOwner}
            disabled={reconciling}
          >
            {reconciling ? <><span className="spinner" /> Syncing...</> : 'Sync Owner'}
          </button>
        </div>
      )}
    </div>
  )
}
