// Where the user is in setting up the optional Owner rollup, for the guide on
// Manage Portfolios. `profiles` are the /api/portfolio-summary rows.

/** 'none' (no Owner yet), 'empty' (Owner with no member accounts) or 'ready'. */
export function ownerSetupStage({ ownerActive, profiles }) {
  if (!ownerActive) return 'none'
  return ownerMembers(profiles).length ? 'ready' : 'empty'
}

/** Accounts currently combined into Owner, in table order. */
export function ownerMembers(profiles) {
  return (profiles || []).filter(p => !p.is_owner && p.include_in_owner)
}

/** Accounts that could be ticked into Owner but are not yet. */
export function ownerCandidates(profiles) {
  return (profiles || []).filter(p => !p.is_owner && !p.include_in_owner && p.is_user_owned)
}

/** "A", "A and B", "A, B and C"; past `max` names, "A, B, C, D and 3 more". */
export function joinNames(names, max = Infinity) {
  if (names.length > max) return `${names.slice(0, max).join(', ')} and ${names.length - max} more`
  if (names.length < 2) return names.join('')
  return `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`
}
