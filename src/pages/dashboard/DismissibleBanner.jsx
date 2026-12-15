import { useEffect, useRef, useState } from 'react'

// A warning banner the user can hide and re-open. `signature` identifies the
// current situation (e.g. the set of at-risk tickers or stale accounts). Most
// warnings open until dismissed; especially verbose warnings can opt into a
// compact initial state with `initiallyCollapsed`.
export default function DismissibleBanner({ storageKey, signature, collapsedContent, initiallyCollapsed = false, expandToken = 0, children }) {
  const [dismissedSig, setDismissedSig] = useState(() => {
    if (typeof window === 'undefined') return initiallyCollapsed ? signature : null
    try {
      const storedSignature = window.localStorage.getItem(storageKey)
      if (initiallyCollapsed && storedSignature !== signature) return signature
      return storedSignature
    } catch {
      return initiallyCollapsed ? signature : null
    }
  })
  const hide = () => {
    try { window.localStorage.setItem(storageKey, signature) } catch {}
    setDismissedSig(signature)
  }
  // A caller asking to see the details (Needs attention) opens the banner.
  const seenExpandToken = useRef(expandToken)
  useEffect(() => {
    if (!expandToken || expandToken === seenExpandToken.current) return
    seenExpandToken.current = expandToken
    try { window.localStorage.removeItem(storageKey) } catch {}
    setDismissedSig(null)
  }, [expandToken, storageKey])
  const show = () => {
    try { window.localStorage.removeItem(storageKey) } catch {}
    setDismissedSig(null)
  }
  if (signature && signature === dismissedSig) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '1rem', padding: '0.35rem 0.7rem', fontSize: '0.8rem', color: 'var(--text-dim)', border: '1px solid var(--border)', borderRadius: 6 }}>
        {collapsedContent}
        <button
          type="button"
          onClick={show}
          aria-label="Show warning details"
          style={{ background: 'transparent', border: 'none', cursor: 'pointer', color: 'var(--accent-bright)', fontWeight: 600, textDecoration: 'underline', padding: 0, fontSize: '0.8rem' }}
        >
          Show details
        </button>
      </div>
    )
  }
  return (
    <div className="alert alert-warning" style={{ marginBottom: '1rem', position: 'relative' }}>
      <button
        type="button"
        onClick={hide}
        title="Hide this warning (it returns on its own if the situation changes)"
        aria-label="Hide warning"
        style={{ position: 'absolute', top: '0.5rem', right: '0.6rem', background: 'transparent', border: 'none', cursor: 'pointer', color: 'var(--text-dim)', fontSize: '1.1rem', lineHeight: 1, padding: '0.15rem 0.35rem' }}
      >
        ✕
      </button>
      <div style={{ paddingRight: '1.5rem' }}>
        {children}
      </div>
    </div>
  )
}
