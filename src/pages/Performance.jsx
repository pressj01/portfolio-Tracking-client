import { useSearchParams } from 'react-router-dom'
import NotFinancialAdviceNotice from '../components/NotFinancialAdviceNotice'
import GainsLosses from './GainsLosses'
import Growth from './Growth'
import PortfolioGrowth2 from './PortfolioGrowth2'
import TotalReturn from './TotalReturn'
import TimeMachine from './TimeMachine'
import WholeAccountPerformance from './WholeAccountPerformance'
import {
  PERFORMANCE_TABS,
  persistPerformanceTab,
  readStoredPerformanceTab,
  resolvePerformanceTab,
} from '../utils/performanceWorkspace'

const TAB_PANELS = {
  dollars: PortfolioGrowth2,
  'vs-market': Growth,
  'total-return': TotalReturn,
  attribution: props => <WholeAccountPerformance {...props} view="attribution" />,
  'opportunity-cost': props => <WholeAccountPerformance {...props} view="opportunity-cost" />,
  lots: GainsLosses,
  'time-machine': TimeMachine,
}

export default function Performance({ pane }) {
  const [searchParams, setSearchParams] = useSearchParams()
  const params = pane ? new URLSearchParams(pane.search) : searchParams
  const tab = resolvePerformanceTab({
    searchTab: params.get('tab'),
    storedTab: readStoredPerformanceTab(),
  })
  const active = PERFORMANCE_TABS.find(item => item.id === tab) || PERFORMANCE_TABS[0]
  const Panel = TAB_PANELS[active.id]

  function selectTab(id) {
    if (pane) {
      pane.navigate('/performance?tab=' + id)
      return
    }
    persistPerformanceTab(id)
    setSearchParams({ tab: id }, { replace: true })
  }

  return (
    <div className="page dashboard workspace-page">
      <NotFinancialAdviceNotice />
      <h1 style={{ marginBottom: '0.4rem' }}>Performance</h1>
      <p className="tr-note" style={{ marginTop: 0, marginBottom: '0.85rem' }}>
        <strong>Tracker Total Return %</strong> uses the same transaction-aware calculation on
        Dollars, Vs market, Total return and Gains &amp; losses. With the same account, date range,
        and holdings scope it should match after the close; separately read live quotes can differ
        intraday. The Shared Performance Date Range carries from tab to tab. Broker Positions
        Gain/Loss (Schwab/Fidelity) is cost-to-current on the Gains &amp; losses tab, not this percentage.
      </p>
      <div className="tabs" aria-label="Performance views" style={{ marginBottom: '1rem', flexWrap: 'wrap' }}>
        {PERFORMANCE_TABS.map(item => (
          <button
            key={item.id}
            type="button"
            aria-pressed={item.id === active.id}
            className={`tab${item.id === active.id ? ' active' : ''}`}
            title={item.title}
            onClick={() => selectTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <p className="tr-note" style={{ marginTop: 0 }}>
        {active.title}
      </p>
      <Panel key={active.id} embedded />
    </div>
  )
}
