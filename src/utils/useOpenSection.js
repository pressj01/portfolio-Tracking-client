// One-section-at-a-time pages (Macro History, Commodities). Opening a section
// closes the one that was open; clicking the open one closes it, leaving all
// closed. The open section lives in the address (?section=credit, or
// ?section=none with all closed) so it survives a reload; with none given,
// ``defaultId`` opens.
import { useEffect, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'

export const CLOSED_SECTION = 'none'

// ``knownIds`` (once the page knows its sections) turns an unknown ?section=
// back into the default. Returns ``active`` (null when all are closed),
// ``toggle(id)`` and ``headerRef(id)`` for each section's heading element.
export default function useOpenSection(defaultId, knownIds) {
  const [searchParams, setSearchParams] = useSearchParams()
  const headerRefs = useRef({})
  const userOpened = useRef(false)

  const asked = searchParams.get('section')
  const active = asked === CLOSED_SECTION ? null
    : (knownIds ? knownIds.includes(asked) : asked) ? asked : defaultId

  // After the user opens a section, bring its header up under the app's fixed
  // top bar if it is out of view (closing the old section can leave it above
  // the screen). scrollIntoView scrolls whatever holds the page, a Split View
  // pane included; the app's scroll-padding clears the top bar. An instant
  // jump: smooth scrolling is ignored in some windows.
  useEffect(() => {
    if (!userOpened.current || !active) return
    const header = headerRefs.current[active]
    if (!header) return
    const top = header.getBoundingClientRect().top
    if (top < 120 || top > window.innerHeight * 0.6) header.scrollIntoView({ block: 'start' })
  }, [active])

  const setSection = (target, { scroll = true } = {}) => {
    userOpened.current = scroll && target !== CLOSED_SECTION
    setSearchParams(params => {
      const next = new URLSearchParams(params)
      if (target === defaultId) next.delete('section')
      else next.set('section', target)
      return next
    }, { replace: true })
  }

  const toggle = id => setSection(id === active ? CLOSED_SECTION : id)
  // Open a section without toggling (an already-open one stays open).
  const openSection = (id, options) => { if (id !== active) setSection(id, options) }
  const headerRef = id => el => { headerRefs.current[id] = el }

  return { active, toggle, openSection, headerRef }
}
