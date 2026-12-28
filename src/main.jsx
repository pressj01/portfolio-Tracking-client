import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import CurrencyProvider from './context/CurrencyContext'
import AppErrorBoundary from './components/AppErrorBoundary'
import { installPendingRequestTracking } from './utils/pendingRequests'
import { rememberSecurities } from './utils/securityLabels'
import { installBusyLabelSpinners } from './utils/busySpinners'
import { createPlotlyStandIn, preloadPlotlyWhenIdle } from './utils/plotlyLoader'

// Imperative and React charts share one bundled Plotly (the backend's
// typed-array chart payloads require a current renderer). It loads after the
// first screen; until then window.Plotly holds calls and runs them once it has.
window.Plotly = createPlotlyStandIn()

// Spinners for every wait: one while any backend request is pending, and one
// beside each busy label ("Saving...") wherever it appears, dialogs included.
installPendingRequestTracking(window, rememberSecurities)
installBusyLabelSpinners(document.body)

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <AppErrorBoundary>
      <CurrencyProvider>
        <App />
      </CurrencyProvider>
    </AppErrorBoundary>
  </React.StrictMode>
)

preloadPlotlyWhenIdle()
