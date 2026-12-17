import React from 'react'
import ReactDOM from 'react-dom/client'
import bundledPlotly from 'plotly.js/dist/plotly'
import App from './App'
import CurrencyProvider from './context/CurrencyContext'
import AppErrorBoundary from './components/AppErrorBoundary'
import { installPendingRequestTracking } from './utils/pendingRequests'
import { rememberSecurities } from './utils/securityLabels'
import { installBusyLabelSpinners } from './utils/busySpinners'

// Use the same bundled Plotly version for imperative and React charts. The
// backend's typed-array chart payloads require a current Plotly renderer.
window.Plotly = bundledPlotly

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
