// Income against spending for the Est. Annual Income card. `response` is the
// /api/cash-flow/summary body, which wraps its figures as { summary: {...} }.
// Null hides the line: no plan expenses yet, no income, or a failed read.
export function expenseCoverage(response, monthlyIncome) {
  const expenses = Number(response?.summary?.normalized_monthly_expenses)
  const income = Number(monthlyIncome)
  if (!Number.isFinite(expenses) || expenses <= 0 || !Number.isFinite(income) || income <= 0) return null
  return { expenses, pct: (income / expenses) * 100 }
}
