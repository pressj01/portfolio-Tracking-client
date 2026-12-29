import { useEffect, useRef, useState } from 'react'

// Mounts its children, and so whatever they fetch, only once the section
// scrolls near the screen; it then stays mounted. Settings opened with every
// card loading at once: SnapTrade alone asked for its accounts on every visit
// (about 8 seconds against SnapTrade) for a card halfway down the page.
//
// minHeight keeps the page about its final length while sections wait, so
// the scroll bar and links to sections below behave.
const MARGIN_PX = 600

function isNearScreen(element) {
  const rect = element.getBoundingClientRect()
  const height = window.innerHeight || document.documentElement.clientHeight
  return rect.bottom >= -MARGIN_PX && rect.top <= height + MARGIN_PX
}

export default function LazySection({ children, minHeight = 180, label }) {
  const holder = useRef(null)
  const [shown, setShown] = useState(false)

  useEffect(() => {
    const element = holder.current
    if (shown || !element) return undefined
    const check = () => { if (isNearScreen(element)) setShown(true) }
    check()
    // A scroll check as well as the observer: the observer only reports on a
    // painted frame, which a hidden or background window may never draw.
    const observer = typeof window.IntersectionObserver === 'function'
      ? new window.IntersectionObserver(entries => {
        if (entries.some(entry => entry.isIntersecting)) setShown(true)
      }, { rootMargin: `${MARGIN_PX}px 0px` })
      : null
    observer?.observe(element)
    window.addEventListener('scroll', check, { capture: true, passive: true })
    window.addEventListener('resize', check, { passive: true })
    return () => {
      observer?.disconnect()
      window.removeEventListener('scroll', check, { capture: true })
      window.removeEventListener('resize', check)
    }
  }, [shown])

  if (shown) return children
  return <div ref={holder} className="card lazy-section" style={{ minHeight }} aria-busy="true" aria-label={label} />
}
