// The small subset of Markdown that Ask Your Portfolio answers use, parsed into
// plain data for React to render. No HTML is produced, so answer text can never
// inject markup.

const TABLE_RULE = /^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/

function cells(line) {
  return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim())
}

/** Blocks: {type: 'heading'|'p', text} | {type: 'list', ordered, items} | {type: 'table', header, rows}. */
export function parseBlocks(text) {
  const lines = String(text || '').replace(/\r\n?/g, '\n').split('\n')
  const blocks = []
  let paragraph = []
  const flush = () => {
    if (paragraph.length) blocks.push({ type: 'p', text: paragraph.join(' ') })
    paragraph = []
  }
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    const trimmed = line.trim()
    if (!trimmed) { flush(); continue }
    if (trimmed.startsWith('|') && TABLE_RULE.test(lines[i + 1]?.trim() || '')) {
      flush()
      const header = cells(trimmed)
      const rows = []
      i += 2
      while (i < lines.length && lines[i].trim().startsWith('|')) rows.push(cells(lines[i++]))
      i--
      blocks.push({ type: 'table', header, rows })
      continue
    }
    const heading = /^#{1,6}\s+(.*)$/.exec(trimmed)
    if (heading) { flush(); blocks.push({ type: 'heading', text: heading[1] }); continue }
    const item = /^(?:([-*•])|(\d+)[.)])\s+(.*)$/.exec(trimmed)
    if (item) {
      flush()
      const ordered = Boolean(item[2])
      const last = blocks.at(-1)
      if (last?.type === 'list' && last.ordered === ordered) last.items.push(item[3])
      else blocks.push({ type: 'list', ordered, items: [item[3]] })
      continue
    }
    paragraph.push(trimmed)
  }
  flush()
  return blocks
}

/** Inline pieces: [{text, bold}], splitting on **bold** markers. */
export function parseInline(text) {
  return String(text || '').split(/(\*\*[^*]+\*\*)/g).filter(Boolean)
    .map(part => part.startsWith('**') && part.endsWith('**') && part.length > 4
      ? { text: part.slice(2, -2), bold: true }
      : { text: part.replace(/`([^`]+)`/g, '$1'), bold: false })
}
