import { securityMask } from './securityLabels.js'

const MASK = '••••'

export const privacyDefaults = {
  accounts: true, money: true, quantities: true, percentages: false,
  tickers: false, companies: false,
  inputs: true, charts: true, alerts: true,
}

export function readPrivacyOptions(json) {
  const options = { ...privacyDefaults }
  try {
    const saved = JSON.parse(json)
    for (const key of Object.keys(options)) {
      if (typeof saved?.[key] === 'boolean') options[key] = saved[key]
    }
  } catch { return options }
  return Object.values(options).some(Boolean) ? options : privacyDefaults
}

// Match dates and percentage returns before bare quantities.
const tokens = /(\b\d{4}-\d\d?(?:-\d\d?)?\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|\b\d{1,2}:\d\d(?::\d\d)?\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,4}(?:,\s*\d{4})?|\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|x\b|bps\b|days?\b|months?\b|years?\b|weeks?\b|[dwmy]\b))|(?:[$£€¥]\s*[-+−]?[\d,.]+[kmbt]?|\b[a-z]*\d{4,}[a-z\d]*\b(?![.,]\d)|\b\d+(?:,\d{3})*(?:\.\d+)?[kmbt]?\b)/gi

export function privacyFormatter(profiles, aggregates, settings = privacyDefaults) {
  const hide = { ...privacyDefaults, ...settings }
  const maskSecurities = securityMask(hide)
  const aliases = new Map()
  for (const [items, prefix] of [[profiles, 'Portfolio'], [aggregates, 'Group']]) {
    items.forEach((item, i) => {
      const name = item.name?.trim().toLowerCase()
      if (name) aliases.set(name, prefix + ' ' + (i + 1))
    })
  }
  const names = [...aliases.keys()].sort((a, b) => b.length - a.length)
    .map(name => name.replace(/[.*+?^$(){}|[\]\\]/g, '\\$&'))
  const pattern = names.length
    ? new RegExp('(?<![\\p{L}\\d])(?:' + names.join('|') + ')(?![\\p{L}\\d])', 'giu')
    : null

  return (text, percentFollows = false, control = false, currencyBefore = false) => {
    function maskNumbers(value, last) {
      value = maskSecurities(value)
      return value.replace(tokens, (match, keep, index) => {
        if (/%$|bps$/i.test(match) || (last && percentFollows && index + match.length === value.trimEnd().length)) {
          return hide.percentages ? MASK : match
        }
        if (keep) return match
        const prefix = value.slice(0, index)
        if (/^[$£€¥]/.test(match) || (currencyBefore && !prefix.trim())) return hide.money ? MASK : match
        if (/^(?:[a-z]+\d{4,})/i.test(match) || /(?:account|acct|ending in|\*{2,})[\s#:.-]*$/i.test(prefix)) {
          return hide.accounts ? MASK : match
        }
        if (control && /^\d+$/.test(match) && value.trim() === match) return match
        return hide.quantities ? MASK : match
      })
    }
    if (!pattern) return maskNumbers(text, true)
    let result = ''
    let start = 0
    for (const { index, 0: name } of text.matchAll(pattern)) {
      result += maskNumbers(text.slice(start, index), false) + (hide.accounts ? aliases.get(name.toLowerCase()) : name)
      start = index + name.length
    }
    return result + maskNumbers(text.slice(start), true)
  }
}

// Keep React's latest text, including updates received while masked. Never
// replace elements or write to input values, app state or financial data.
export function protectDisplay(root, format, settings = privacyDefaults) {
  const originals = new WeakMap()
  const attributes = ['title', 'aria-label', 'data-tooltip', 'alt', 'placeholder']
  const raw = node => {
    const saved = originals.get(node)
    return saved && saved.masked === node.nodeValue ? saved.source : node.nodeValue
  }

  function protect(node, parent) {
    const source = raw(node)
    if (!source.trim()) return
    const next = node.nextSibling
    const percent = next?.nodeType === Node.TEXT_NODE && /^\s*%/.test(next.nodeValue)
    const previous = node.previousSibling
    const currency = previous?.nodeType === Node.TEXT_NODE && /[$£€¥]\s*$/.test(raw(previous))
    const field = parent.closest('[data-security]')?.dataset.security
    const hideField = field && settings[field] && node.nodeType === Node.TEXT_NODE
    const masked = hideField || (settings.accounts && parent.closest('[data-private]')) ? MASK
      : format(source, percent, parent.matches('option'), currency)
    if (masked === source) originals.delete(node)
    else originals.set(node, { source, masked })
    if (node.nodeValue !== masked) node.nodeValue = masked
  }

  function visit(node, restore = false) {
    const parent = node.nodeType === Node.TEXT_NODE ? node.parentElement : node
    if (!parent || parent.nodeType !== Node.ELEMENT_NODE) return
    if (!restore && parent.closest('style,script,textarea,[data-privacy-public]')) return
    function update(leaf) {
      if (!restore) protect(leaf, parent)
      else if (originals.has(leaf)) leaf.nodeValue = raw(leaf)
    }
    if (node !== parent) update(node)
    else {
      for (const key of attributes) {
        const attr = node.getAttributeNode(key)
        if (attr) update(attr)
      }
      for (const child of node.childNodes) visit(child, restore)
    }
  }

  const options = { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: attributes }
  const observer = new MutationObserver(records => {
    observer.disconnect()
    try {
      for (const record of records) {
        if (!root.contains(record.target)) continue
        if (record.type === 'childList') {
          for (const node of record.addedNodes) if (root.contains(node)) visit(node)
        } else if (record.type === 'attributes') {
          const attr = record.target.getAttributeNode(record.attributeName)
          if (attr && !record.target.closest('[data-privacy-public]')) protect(attr, record.target)
        } else visit(record.target)
      }
    } finally {
      observer.observe(root, options)
    }
  })
  visit(root)
  observer.observe(root, options)
  return () => {
    observer.disconnect()
    visit(root, true)
  }
}
