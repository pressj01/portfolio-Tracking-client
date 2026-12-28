import React, { useRef, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import { clearAllDashboardCache } from '../utils/dashboardCache'
import './DatabaseBackups.css'

function Comparison({ current, backup }) {
  const before = new Map(current.profiles.map(p => [p.id, p]))
  const after = new Map(backup.profiles.map(p => [p.id, p]))
  const ids = new Set([...before.keys(), ...after.keys()])
  const count = (profile, field) => profile ? profile[field].toLocaleString() : '—'
  return (
    <>
      <table className="data-table">
        <thead><tr><th>Database totals</th><th>Current</th><th>After restore</th></tr></thead>
        <tbody>
          {['portfolios', 'holdings', 'transactions'].map(key => (
            <tr key={key}>
              <th scope="row">{key[0].toUpperCase() + key.slice(1)}</th>
              <td>{count(current, key)}</td><td>{count(backup, key)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>Counts include stored rows in hidden profiles and Owner rollups. Matching counts can still mean different data.</p>
      <h4>All affected profiles</h4>
      <div className="backup-scroll">
        <table className="data-table">
          <thead><tr><th>Profile</th><th>Change</th><th>Holdings</th><th>Transactions</th></tr></thead>
          <tbody>
            {[...ids].map(id => {
              const a = before.get(id)
              const b = after.get(id)
              return (
                <tr key={id}>
                  <th scope="row">
                    {a && b && a.name !== b.name ? a.name + ' → ' + b.name : (a || b).name} (#{id})
                  </th>
                  <td>{!b ? <strong className="backup-warning">Remove</strong> : a ? 'Replace' : 'Add'}</td>
                  {['holdings', 'transactions'].map(key => (
                    <td key={key}>{count(a, key)} → {count(b, key)}</td>
                  ))}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </>
  )
}

export default function DatabaseBackups({ backups, loadBackups }) {
  const pf = useProfileFetch()
  const dialog = useRef(null)
  const [selected, setSelected] = useState(null)
  const [preview, setPreview] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [recovery, setRecovery] = useState('')

  async function request(row, reviewId) {
    setBusy(true)
    setError('')
    try {
      const res = await pf(reviewId ? '/api/import/restore' : '/api/import/restore/preview', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename: row.filename, review_id: reviewId }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || 'Could not complete the request.')
      if (reviewId) {
        setRecovery(data.recovery)
        clearAllDashboardCache()
      } else {
        setPreview(data)
      }
    } catch (e) {
      setPreview(null)
      setError(e.message)
    } finally {
      setBusy(false)
      loadBackups()
    }
  }

  function open(row) {
    setSelected(row)
    setPreview(null)
    dialog.current.showModal()
    request(row)
  }

  return (
    <section className="card database-backups">
      <h3>Database Backups</h3>
      <p>Imports and dividend repairs save a backup first. The profile column shows what triggered the backup.
        <strong> Every restore replaces all profiles and settings.</strong></p>
      <div className="backup-scroll">
        <table className="data-table">
          <thead><tr><th>Date</th><th>Profile or event</th><th>Size</th><th>Last successful verification</th><th>Action</th></tr></thead>
          <tbody>
            {backups.map(row => (
              <tr key={row.filename}>
                <td>{row.label}</td>
                <td>{row.recovery ? 'Before restore' : row.profile_label}</td>
                <td>{row.size_mb} MB</td>
                <td>{row.last_verified ? new Date(row.last_verified).toLocaleString() : 'Not yet verified'}</td>
                <td><button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => open(row)}>Preview</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <dialog ref={dialog} aria-labelledby="restore-title" onCancel={e => {
        if (busy || recovery) e.preventDefault()
      }}>
        <h3 id="restore-title">{recovery ? 'Database restored' : 'Restore preview'}</h3>
        <p>{selected?.label} · {selected?.recovery ? 'Before restore' : selected?.profile_label}</p>
        {recovery ? (
          <>
            <p role="status">To undo this restore, preview the “Before restore” snapshot saved as <strong>{recovery}</strong>.</p>
            <button className="btn btn-primary" onClick={() => window.location.reload()}>Reload restored data</button>
          </>
        ) : (
          <>
            {error && <p role="alert" className="backup-warning">{error}</p>}
            {preview && (
              <>
                <p className="backup-verified">Integrity check passed · {new Date(preview.last_verified).toLocaleString()}</p>
                <Comparison {...preview} />
                <p><strong>Restoring replaces all profiles and settings.</strong> A verified recovery snapshot will be saved first.</p>
              </>
            )}
            <div className="backup-actions">
              {busy && <span role="status">{preview ? 'Saving snapshot and restoring…' : 'Verifying backup…'}</span>}
              <button className="btn btn-secondary" disabled={busy} onClick={() => dialog.current.close()}>Cancel</button>
              {preview && (
                <button className="btn btn-danger" disabled={busy} onClick={() => request(selected, preview.review_id)}>
                  Restore all profiles
                </button>
              )}
            </div>
          </>
        )}
      </dialog>
    </section>
  )
}
