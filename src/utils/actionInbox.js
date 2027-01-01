export function reviewSnapshot(data) {
  const rows = [...data.items, ...data.deferred_items].filter(item => item.priority !== 'success')
  return { at: Date.now(), rows: rows.map(({ id, title, detail, impact, priority }) =>
    ({ id, title, detail, impact, priority })) }
}

export function changesSince(data, saved) {
  const current = [...data.items, ...data.deferred_items]
  if (!saved) return { changed: new Map(), cleared: [] }
  const previous = new Map(saved.rows.map(row => [row.id, row]))
  const changed = new Map()
  for (const item of current) {
    if (item.priority === 'success') continue
    const prior = previous.get(item.id)
    if (!prior || ['priority', 'impact', 'title', 'detail'].some(key => prior[key] !== item[key])) {
      changed.set(item.id, prior || null)
    }
  }
  const stillKnown = new Set([...current, ...data.completed_items].map(row => row.id))
  return { changed, cleared: saved.rows.filter(row => !stillKnown.has(row.id)) }
}

// Every word typed must appear somewhere in the item: its title, detail, kind,
// tickers or button text, ignoring case. "cshi thesis" finds CSHI's thesis item.
export function matchesSearch(item, query, kindLabel = '') {
  const words = String(query || '').toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return true
  const text = [item.title, item.detail, item.kind, kindLabel, item.ticker, ...(item.tickers || []), item.cta]
    .filter(Boolean).join(' ').toLowerCase()
  return words.every(word => text.includes(word))
}
