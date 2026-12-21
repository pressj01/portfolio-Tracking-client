import { useId, useRef } from 'react'
import './DistributionRating.css'

const definitions = {
  covered: 'Total return matched or exceeded payouts over the main measurement period, with no other warning that triggers Watch or Uncovered.',
  unknown: 'There is too little price or payout history to assign a rating.',
  watch: 'Watch flags a potential payout problem. Possible triggers include total return below payouts, a yearly drop of at least 5% in payouts per share, or a cut to a normally steady payout in the past 24 months. For closed-end funds, paying out more net investment income than earned (negative UNII) also qualifies. Uncovered takes priority.',
  uncovered: 'The fund’s total return covered less than half its payouts over the longest period measured, or it paid at least 20% less per share in the last 12 months than in the previous 12 months. Either condition triggers Uncovered.',
}

export default function DistributionRating({ status, label }) {
  return <DistributionTerm definition={definitions[status]}>{label || status.charAt(0).toUpperCase() + status.slice(1)}</DistributionTerm>
}

export function DistributionTerm({ definition, children, heading }) {
  const id = useId()
  // Older Electron builds ignore anchor-scope. A unique name keeps each
  // definition next to its own trigger even in a long, scrolling table.
  const anchor = '--rating-' + id.replace(/[^a-zA-Z0-9_-]/g, '')
  const tip = useRef(null)
  if (!definition) return children

  // A native popover stays above the scrolling Dashboard list and fund table.
  return <span style={{ '--rating-anchor': anchor }} className={heading ? 'distribution-rating distribution-heading' : 'distribution-rating'}
    onPointerEnter={e => { if (e.pointerType === 'mouse') tip.current.showPopover() }}
    onPointerLeave={e => {
      if (e.pointerType === 'mouse' && !e.currentTarget.matches(':has(:focus-visible)')) tip.current.hidePopover()
    }}>
    {heading && children}
    <button type="button" aria-label={heading ? 'Define ' + heading : undefined} popoverTarget={id} aria-describedby={id}
      onFocus={e => { if (e.target.matches(':focus-visible')) tip.current.showPopover() }}
      onBlur={() => tip.current.hidePopover()}
    >{heading ? '\u24d8' : children}</button>
    <span id={id} ref={tip} role="tooltip" popover="auto">{definition}</span>
  </span>
}
