import { createContext, useContext, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import { labelVersion, subscribeLabels } from '../utils/securityLabels'
import { useProfile } from '../context/ProfileContext'
import { privacyDefaults, privacyFormatter, protectDisplay, readPrivacyOptions } from '../utils/privacy'

const key = 'portfolio.privacyMode'
const optionsKey = key + '.options'
const choices = {
  accounts: 'Account names and identifiers',
  tickers: 'Ticker symbols',
  companies: 'Company and fund names',
  money: 'Balances and currency amounts',
  quantities: 'Share quantities and other plain numbers',
  percentages: 'Percentages and yields',
  inputs: 'Text and number fields',
  charts: 'Plotly chart tooltips and toolbar',
  alerts: 'Desktop notifications',
}
const Privacy = createContext(null)
const noLabels = () => 0

export function PrivacyMode({ children }) {
  const { profiles, aggregates } = useProfile()
  const [options, setOptions] = useState(() => {
    try { return readPrivacyOptions(localStorage.getItem(optionsKey)) } catch { return privacyDefaults }
  })
  const [enabled, setEnabled] = useState(() => {
    try { return localStorage.getItem(key) === 'on' } catch { return false }
  })

  const labels = useSyncExternalStore(subscribeLabels,
    enabled && (options.tickers || options.companies) ? labelVersion : noLabels)

  useLayoutEffect(() => {
    function sync(event) {
      if (event.key === key) setEnabled(event.newValue === 'on')
      if (event.key === optionsKey) setOptions(readPrivacyOptions(event.newValue))
    }
    window.addEventListener('storage', sync)
    return () => window.removeEventListener('storage', sync)
  }, [])

  useLayoutEffect(() => {
    if (!enabled) return
    document.documentElement.dataset.privacy = Object.keys(options).filter(k => options[k]).join(' ')
    const restore = protectDisplay(document.body, privacyFormatter(profiles, aggregates, options), options)
    return () => {
      restore()
      delete document.documentElement.dataset.privacy
    }
  }, [enabled, profiles, aggregates, options, labels])

  function save(options) {
    setOptions(options)
    try { localStorage.setItem(optionsKey, JSON.stringify(options)) } catch { /* Session only */ }
  }

  function toggle() {
    setEnabled(!enabled)
    try { localStorage.setItem(key, enabled ? 'off' : 'on') } catch { /* Session only */ }
  }
  return <Privacy.Provider value={{ enabled, toggle, options, save }}>{children}</Privacy.Provider>
}

export function usePrivacyAlertsMuted() {
  const { enabled, options } = useContext(Privacy)
  return enabled && options.alerts
}

export function PrivacyToggle() {
  const { enabled, toggle, options, save } = useContext(Privacy)
  const dialog = useRef(null)
  const [draft, setDraft] = useState(options)
  const empty = !Object.values(draft).some(Boolean)
  return (
    <div className="privacy-controls" data-privacy-public="">
    <button className="btn btn-sm privacy-toggle" type="button" data-privacy-public=""
      aria-label="Privacy mode" aria-pressed={enabled} onClick={toggle}
      title={enabled ? 'Turn off privacy mode' : 'Hide the items selected in privacy settings'}>
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <path d="M2 12Q12 -3 22 12Q12 27 2 12Z" />
        <circle cx="12" cy="12" r="3" />
        {enabled && <path d="M2 2L22 22" />}
      </svg>
      {enabled ? 'Privacy on' : 'Privacy'}
    </button>
    <button className="btn btn-sm privacy-gear" type="button" title="Privacy settings"
      aria-label="Privacy settings" aria-haspopup="dialog"
      onClick={() => { setDraft(options); dialog.current.showModal() }}>⚙</button>
    <dialog ref={dialog} className="privacy-settings" aria-labelledby="privacy-heading">
      <h2 id="privacy-heading">Privacy settings</h2>
      <p>Choose what to hide when Privacy Mode is on.</p>
      {Object.entries(choices).map(([name, label]) => (
        <label key={name}>
          <input type="checkbox" checked={draft[name]}
            onChange={e => setDraft({ ...draft, [name]: e.target.checked })} />
          {label}
        </label>
      ))}
      <p>Amounts without a currency symbol count as plain numbers. Fields and desktop alerts can show private details if left unchecked.</p>
      {empty && <p role="alert">Select at least one item to hide.</p>}
      <div className="privacy-actions">
        <button type="button" className="btn btn-sm" onClick={() => setDraft(privacyDefaults)}>Reset defaults</button>
        <button type="button" className="btn btn-sm" onClick={() => dialog.current.close()}>Cancel</button>
        <button type="button" className="btn btn-primary btn-sm" disabled={empty}
          onClick={() => { save(draft); dialog.current.close() }}>Save</button>
      </div>
    </dialog>
    </div>
  )
}
