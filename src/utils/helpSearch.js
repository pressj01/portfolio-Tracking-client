import { matchQuery } from './commandPalette.js'

export function plainTextFromHtml(html) {
  return String(html || '')
    .replace(/<script[\s\S]*?<\/script>/gi, ' ')
    .replace(/<style[\s\S]*?<\/style>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/\s+/g, ' ')
    .trim()
}

export function helpSnippet(text, query, radius = 70) {
  const source = String(text || '').trim()
  if (!source) return ''
  const token = String(query || '').trim().toLowerCase().split(/\s+/).find(Boolean)
  const idx = token ? source.toLowerCase().indexOf(token) : -1
  if (idx < 0) return source.length > radius * 2 ? `${source.slice(0, radius * 2)}…` : source
  const start = Math.max(0, idx - radius)
  const end = Math.min(source.length, idx + token.length + radius)
  return `${start > 0 ? '…' : ''}${source.slice(start, end)}${end < source.length ? '…' : ''}`
}

export function searchHelpTopics(query, topics = []) {
  const q = String(query || '').trim()
  if (!q) return []
  const hits = []
  for (const topic of topics) {
    const fields = [topic.label, topic.group, String(topic.id || '').replace(/-/g, ' '), topic.text]
    const combined = matchQuery(q, fields)
    if (!combined.matched) continue
    const title = matchQuery(q, [topic.label, topic.group, String(topic.id || '').replace(/-/g, ' ')])
    hits.push({
      ...topic,
      score: combined.score + (title.matched ? title.score + 40 : 0),
      snippet: helpSnippet(topic.text || topic.label, q),
    })
  }
  hits.sort((a, b) => b.score - a.score || a.label.localeCompare(b.label))
  return hits
}
