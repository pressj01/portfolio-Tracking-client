// Ask Your Portfolio's saved conversations: the list's labels, search,
// selection and delete wording. The page (pages/AskPortfolio.jsx) draws them;
// the backend (backend/assistant_history.py) stores them per portfolio.

const DAY = 24 * 60 * 60 * 1000

function startOfDay(d) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
}

/** When a conversation was last used: a time today, "Yesterday", a date this year, or a full date. */
export function formatWhen(iso, now = new Date()) {
  const when = new Date(iso)
  if (Number.isNaN(when.getTime())) return ''
  const days = Math.round((startOfDay(now) - startOfDay(when)) / DAY)
  if (days === 0) return when.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
  if (days === 1) return 'Yesterday'
  if (when.getFullYear() === now.getFullYear()) {
    return when.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  }
  return when.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
}

/** Newest first, by when each was last used. */
export function sortConversations(list) {
  return [...(list || [])].sort((a, b) =>
    String(b.updated_at).localeCompare(String(a.updated_at)) || (b.id - a.id))
}

/** The conversations whose title has every word of the search, in any order. */
export function filterConversations(list, query) {
  const words = String(query || '').toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return list
  return list.filter(c => {
    const title = String(c.title || '').toLowerCase()
    return words.every(w => title.includes(w))
  })
}

/** "Claude · Sonnet 5.6 · 4 messages": which tab, which model last answered, and how long it is. */
export function conversationMeta(item, tabs, modelLabel = id => id) {
  const tab = tabs.find(t => t.id === item.provider)
  const count = Number(item.message_count) || 0
  return [
    tab?.name || item.provider,
    item.model ? modelLabel(item.model, item.provider) : '',
    `${count} message${count === 1 ? '' : 's'}`,
  ].filter(Boolean).join(' · ')
}

/** Selected ids that are still listed (a deleted or filtered-out one drops out). */
export function pruneSelection(selected, list) {
  const ids = new Set(list.map(c => c.id))
  return new Set([...selected].filter(id => ids.has(id)))
}

export function toggleSelection(selected, id) {
  const next = new Set(selected)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  return next
}

/** The confirmation shown before deleting; deleted conversations cannot be brought back. */
export function deleteConfirmMessage({ count, all = false, title = '' }) {
  const lasting = 'This cannot be undone.'
  if (all) return `Delete all ${count} saved conversation${count === 1 ? '' : 's'} for this portfolio? ${lasting}`
  if (count === 1 && title) return `Delete the conversation "${title}"? ${lasting}`
  return `Delete ${count} saved conversation${count === 1 ? '' : 's'}? ${lasting}`
}

/** Saved messages as the page holds them: role, content, the model and effort
 * that answered and, for an answer that searched the web, the pages it cited. */
export function messagesFromSaved(saved) {
  return (saved || []).map(m => ({
    role: m.role, content: m.content,
    ...(m.role === 'assistant' ? { model: m.model || '', effort: m.effort || '' } : {}),
    ...(m.role === 'assistant' && Array.isArray(m.sources) && m.sources.length ? { sources: m.sources } : {}),
  }))
}

/** The model and effort that last answered a saved conversation, to continue with by
 * default; null when no answer names one. The page falls back to the tab's own
 * default when that model or level is no longer offered. */
export function choiceFromSaved(saved) {
  const last = [...(saved || [])].reverse().find(m => m.role === 'assistant' && m.model)
  return last ? { model: last.model, effort: last.effort || '' } : null
}
