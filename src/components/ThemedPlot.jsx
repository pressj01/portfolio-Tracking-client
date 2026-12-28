import { lazy, Suspense } from 'react'
import createPlotlyComponent from 'react-plotly.js/factory'
import { useTheme } from '../context/ThemeContext'
import { themedPlotlyLayout } from '../utils/chartTheme'
import { convertPlotlyCurrency } from '../utils/money'
import { useCurrency } from '../context/CurrencyContext'
import { keepUnifiedHoverRanked, stopRankingUnifiedHover } from '../utils/rankedUnifiedHover'
import { loadPlotly } from '../utils/plotlyLoader'

// Plotly loads after the first screen (utils/plotlyLoader.js). The chart
// component is made from it once, the first time any chart needs it.
const Plot = lazy(() => loadPlotly().then((library) => ({ default: createPlotlyComponent(library) })))

// rankUnifiedHover: list the series in an 'x unified' hover box from the
// highest value at the hovered date to the lowest, instead of in trace order.
export default function ThemedPlot({
  data,
  layout,
  themeSurface = false,
  rankUnifiedHover = false,
  onInitialized,
  onUpdate,
  onPurge,
  ...props
}) {
  const { isDark } = useTheme()
  useCurrency()
  const converted = convertPlotlyCurrency(data, layout)
  const ranked = (attach, forward) => (rankUnifiedHover
    ? (figure, graphDiv) => {
        attach(graphDiv)
        forward?.(figure, graphDiv)
      }
    : forward)
  // Until Plotly arrives, hold the box the chart will draw into.
  const placeholder = <div id={props.divId} className={props.className} style={props.style} />
  return (
    <Suspense fallback={placeholder}>
      <Plot
        {...props}
        onInitialized={ranked(keepUnifiedHoverRanked, onInitialized)}
        onUpdate={ranked(keepUnifiedHoverRanked, onUpdate)}
        onPurge={ranked(stopRankingUnifiedHover, onPurge)}
        data={converted.data}
        layout={themedPlotlyLayout(converted.layout, isDark, { surface: themeSurface })}
      />
    </Suspense>
  )
}
