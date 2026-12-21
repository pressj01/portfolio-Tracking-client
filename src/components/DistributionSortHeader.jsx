/** Consistent click/keyboard sorting for tables in the Distributions workspace. */
export default function DistributionSortHeader({ column, sort, onSort, wrapLabel, className = '' }) {
  const active = sort?.key === column.key
  const button = <button type="button" className="dist-sort" onClick={() => onSort(column.key)} title={wrapLabel ? undefined : `${column.tip ? `${column.tip} ` : ''}Click to sort by ${column.label}.`}>
      <span>{column.display ?? column.label}</span><span className={`dist-sort-indicator${active ? ' is-active' : ''}`} aria-hidden="true">{active ? sort.direction === 'asc' ? '▲' : '▼' : '↕'}</span>
    </button>
  return <th scope="col" className={`${column.text ? 'dist-left' : ''} ${className}`.trim()}
    aria-sort={active ? sort.direction === 'asc' ? 'ascending' : 'descending' : 'none'}>
    {wrapLabel ? wrapLabel(button) : button}
  </th>
}
