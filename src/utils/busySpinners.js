// Busy labels ("Saving...", "Backfilling...", "Loading holdings…") get an
// inline spinner without each of their ~200 call sites adding one. This
// watches the rendered page and marks any element whose own text starts with
// a busy verb and ends in an ellipsis; CSS draws the spinner for the mark
// ([data-busy-label]::before in index.css). React leaves attributes it does
// not render alone, so the mark survives re-renders, and it comes off when
// the text changes back ("Save").
//
// Elements that draw their own spinner (a child .spinner, or a ::before of
// their own) are left alone, as is anything inside [data-busy-label-off].

export const BUSY_ATTR = 'data-busy-label'

// The verbs the app's busy labels start with ("Refreshing...", "Looking up
// tickers…", "Saving 3 rows..."). A list rather than any -ing word, so text
// such as "Nothing…" or "Something..." never spins. Placeholder and menu text
// with an ellipsis ("Search...", "Import file…") starts with none of them, and
// help text that merely contains one does not end with it.
const BUSY_VERBS = [
  'Adding', 'Analyzing', 'Applying', 'Backfilling', 'Backtesting', 'Building', 'Calculating',
  'Calibrating', 'Capturing', 'Changing', 'Checking', 'Clearing', 'Collecting', 'Comparing',
  'Computing', 'Connecting', 'Converting', 'Copying', 'Creating', 'Deleting', 'Downloading',
  'Estimating', 'Evaluating', 'Exporting', 'Fetching', 'Finding', 'Generating', 'Grading',
  'Importing', 'Loading', 'Looking', 'Merging', 'Moving', 'Optimizing', 'Parsing', 'Preparing',
  'Previewing', 'Processing', 'Reading', 'Rebalancing', 'Rebuilding', 'Recalculating',
  'Recording', 'Refreshing', 'Reloading', 'Removing', 'Renaming', 'Repairing', 'Repricing',
  'Resetting', 'Resolving', 'Restoring', 'Retrying', 'Returning', 'Running', 'Saving', 'Scanning',
  'Scoring', 'Searching', 'Sending', 'Showing', 'Simulating', 'Starting', 'Submitting', 'Syncing',
  'Testing', 'Updating', 'Uploading', 'Validating', 'Working',
]
const BUSY_TEXT = new RegExp(`^(?:${BUSY_VERBS.join('|')})\\b[\\s\\S]{0,200}(?:\\.\\.\\.|…)$`)

const SKIPPED_TAGS = new Set(['OPTION', 'OPTGROUP', 'SELECT', 'TEXTAREA', 'SCRIPT', 'STYLE', 'TITLE'])

export function isBusyLabelText(text) {
  return BUSY_TEXT.test(String(text ?? '').trim())
}

function ownText(element) {
  let text = ''
  for (const node of element.childNodes) {
    if (node.nodeType === 3) text += node.nodeValue
  }
  return text
}

function hasOwnSpinner(element) {
  for (const child of element.children) {
    if (child.classList.contains('spinner') || child.classList.contains('spinner-inline')) return true
  }
  return false
}

// A class that already draws something before its text (the option risk
// graph's "Repricing…" readout draws its own spinner) keeps it; the busy mark
// would restyle that ::before and shift the layout. Checked only before an
// element is marked, since the mark's own ::before has content too.
function drawsOwnBefore(element) {
  if (typeof getComputedStyle !== 'function') return false
  const content = getComputedStyle(element, '::before').content
  return Boolean(content) && content !== 'none' && content !== 'normal'
}

export function refreshBusyLabel(element) {
  if (!element || element.nodeType !== 1 || SKIPPED_TAGS.has(element.tagName)) return
  const busy = isBusyLabelText(ownText(element))
    && !hasOwnSpinner(element)
    && !element.closest('[data-busy-label-off]')
  if (busy) {
    if (!element.hasAttribute(BUSY_ATTR) && !drawsOwnBefore(element)) element.setAttribute(BUSY_ATTR, '')
  } else if (element.hasAttribute(BUSY_ATTR)) {
    element.removeAttribute(BUSY_ATTR)
  }
}

function scan(node) {
  if (node.nodeType === 3) {
    refreshBusyLabel(node.parentElement)
    return
  }
  if (node.nodeType !== 1) return
  refreshBusyLabel(node)
  const walker = node.ownerDocument.createTreeWalker(node, 4 /* NodeFilter.SHOW_TEXT */)
  for (let text = walker.nextNode(); text; text = walker.nextNode()) {
    const value = text.nodeValue
    if (value && (value.includes('...') || value.includes('…'))) refreshBusyLabel(text.parentElement)
  }
}

export function installBusyLabelSpinners(root) {
  if (!root || typeof MutationObserver === 'undefined') return () => {}
  scan(root)
  const observer = new MutationObserver((mutations) => {
    for (const mutation of mutations) {
      if (mutation.type === 'characterData') {
        refreshBusyLabel(mutation.target.parentElement)
      } else {
        refreshBusyLabel(mutation.target)
        mutation.addedNodes.forEach(scan)
      }
    }
  })
  observer.observe(root, { childList: true, characterData: true, subtree: true })
  return () => observer.disconnect()
}
