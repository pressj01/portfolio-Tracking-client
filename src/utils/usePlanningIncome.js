import { useEffect, useMemo, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import { withPlanningIncome } from './planningIncome.js'

// Holdings with planning income (utils/planningIncome.js) for the selected
// portfolio. Until the calendar's figures arrive, or if they can't be read, the
// rows keep their stored estimates. Pass enabled=false for rows that are not
// the selected portfolio's own (a Portfolio Builder model).
export default function usePlanningIncome(holdings, { enabled = true } = {}) {
  const pf = useProfileFetch()
  const [forward, setForward] = useState(null)
  useEffect(() => {
    if (!enabled) return undefined
    let stale = false
    pf('/api/div-calendar/forward-income')
      .then(r => (r.ok ? r.json() : null))
      .then(body => { if (!stale) setForward(body && !body.error ? body : null) })
      .catch(() => { if (!stale) setForward(null) })
    return () => { stale = true }
  }, [pf, enabled])
  return useMemo(
    () => (enabled ? withPlanningIncome(holdings, forward) : holdings),
    [holdings, forward, enabled],
  )
}
