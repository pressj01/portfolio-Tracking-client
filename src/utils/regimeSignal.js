// Signal strength for the Regime Quadrants tab: how far each map's NOW point
// sits from the quadrant borders, whether it has stayed in its quadrant, and
// whether the economic-data and market-price maps agree. The result drives the
// "Signal Strength" card and the badges on the two maps.

// Distance bands, in robust Z-score units (the same scale as the FRED cards).
export const STRENGTH_BANDS = { moderate: 0.5, strong: 1.0 }

export function classifyQuadrant(growth, inflation) {
  if (growth > 0 && inflation <= 0) return 1
  if (growth > 0 && inflation > 0) return 2
  if (growth <= 0 && inflation > 0) return 3
  return 4
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

// Robust spread (median absolute deviation scaled to match a standard
// deviation), so one crash week does not shrink every other reading.
export function robustScale(values) {
  const clean = (values || []).filter(v => Number.isFinite(v))
  if (clean.length < 10) return null
  const m = median(clean)
  const mad = median(clean.map(v => Math.abs(v - m)))
  const scale = 1.4826 * mad
  return scale > 0 ? scale : null
}

export function strengthLevel(distance) {
  if (!Number.isFinite(distance)) return null
  if (distance >= STRENGTH_BANDS.strong) return 'strong'
  if (distance >= STRENGTH_BANDS.moderate) return 'moderate'
  return 'weak'
}

// The quadrant depends on both axes, so the reading is only as safe as the
// axis closest to its border.
export function sideStrength({ growth, inflation, growthScale = 1, inflationScale = 1, recentQuadrants = [] }) {
  if (!Number.isFinite(growth) || !Number.isFinite(inflation) || !growthScale || !inflationScale) return null
  const growthDistance = Math.abs(growth) / growthScale
  const inflationDistance = Math.abs(inflation) / inflationScale
  const distance = Math.min(growthDistance, inflationDistance)
  const quadrant = classifyQuadrant(growth, inflation)
  const held = recentQuadrants.filter(q => q === quadrant).length
  return {
    quadrant,
    distance,
    growthDistance,
    inflationDistance,
    weakerAxis: growthDistance <= inflationDistance ? 'growth' : 'inflation',
    level: strengthLevel(distance),
    held,
    window: recentQuadrants.length,
    persistent: recentQuadrants.length > 0 && held === recentQuadrants.length,
  }
}

const rank = { weak: 0, moderate: 1, strong: 2 }

// econ may be null (no FRED key); then the verdict rests on market prices only.
export function signalVerdict(econ, market) {
  if (!market) return null
  if (!econ) {
    if (market.level === 'strong' && market.persistent) return { key: 'strong', label: 'Strong signal' }
    if (rank[market.level] >= 1) return { key: 'moderate', label: 'Moderate signal' }
    return { key: 'weak', label: 'Weak signal' }
  }
  const aligned = econ.quadrant === market.quadrant
  const bothClear = rank[econ.level] >= 1 && rank[market.level] >= 1
  if (aligned && bothClear && econ.persistent && market.persistent) {
    return { key: 'strong', label: 'Strong signal', aligned }
  }
  if (aligned && (rank[econ.level] >= 1 || rank[market.level] >= 1)) {
    return { key: 'moderate', label: 'Moderate signal', aligned }
  }
  if (!aligned && rank[market.level] >= 1 && market.persistent && econ.level === 'weak') {
    return { key: 'turn', label: 'Possible turn', aligned }
  }
  if (!aligned && bothClear) {
    return { key: 'conflict', label: 'Conflicting signals', aligned }
  }
  return { key: 'weak', label: 'Weak signal', aligned }
}
