// Plotly is most of the app's JavaScript (about 4.6 MB built), and the first
// screen, the Dashboard, draws no Plotly chart. Loading it with the rest of the
// app made every start parse it before anything showed. It now loads on its
// own: in the background once the first screen is up, or as soon as a chart
// asks for it.
//
// Pages draw charts through window.Plotly, so window.Plotly is a stand-in from
// the start. A call made before Plotly has loaded waits for it and runs then,
// in the order the calls were made. Anything assigned to window.Plotly (the
// theme bridge in App.jsx replaces newPlot and react) is also applied to the
// real library once it loads, as it was when window.Plotly was the library
// itself, so react-plotly charts keep those replacements too.

const DEFERRED = ['newPlot', 'react', 'purge', 'relayout', 'restyle', 'toImage', 'downloadImage', 'extendTraces', 'update', 'addTraces', 'deleteTraces']
const DEFERRED_GROUPS = { Plots: ['resize'], Fx: ['hover', 'unhover'] }

let plotly = null
let loading = null
const originals = {}
const assigned = {}

let importPlotly = () => import('plotly.js/dist/plotly')

// Tests load a stand-in library instead of the real one, which needs a browser.
export function setPlotlyImporterForTests(importer) {
  importPlotly = importer
  plotly = null
  loading = null
  for (const key of Object.keys(originals)) delete originals[key]
  for (const key of Object.keys(assigned)) delete assigned[key]
}

export function loadPlotly() {
  if (!loading) {
    loading = importPlotly().then((module) => {
      const library = module.default || module
      for (const name of DEFERRED) {
        if (typeof library[name] === 'function') originals[name] = library[name].bind(library)
      }
      Object.assign(library, assigned)
      plotly = library
      return library
    })
    // A failed load (a missing chunk after an update) can be retried.
    loading.catch(() => { loading = null })
  }
  return loading
}

export function loadedPlotly() {
  return plotly
}

function deferred(name) {
  return (...args) => {
    if (plotly) return originals[name](...args)
    return loadPlotly().then(() => originals[name](...args))
  }
}

function deferredGroup(group, names) {
  const calls = {}
  for (const name of names) {
    calls[name] = (...args) => (plotly
      ? plotly[group][name](...args)
      : loadPlotly().then((library) => library[group][name](...args)))
  }
  return calls
}

const groups = Object.fromEntries(Object.entries(DEFERRED_GROUPS).map(([group, names]) => [group, deferredGroup(group, names)]))
const calls = Object.fromEntries(DEFERRED.map((name) => [name, deferred(name)]))

export function createPlotlyStandIn() {
  return new Proxy({}, {
    get(_target, prop) {
      if (Object.prototype.hasOwnProperty.call(assigned, prop)) return assigned[prop]
      if (plotly) {
        if (Object.prototype.hasOwnProperty.call(calls, prop)) return calls[prop]
        const value = plotly[prop]
        return typeof value === 'function' ? value.bind(plotly) : value
      }
      if (Object.prototype.hasOwnProperty.call(calls, prop)) return calls[prop]
      if (Object.prototype.hasOwnProperty.call(groups, prop)) return groups[prop]
      return undefined
    },
    set(_target, prop, value) {
      assigned[prop] = value
      if (plotly) plotly[prop] = value
      return true
    },
    has(_target, prop) {
      return Object.prototype.hasOwnProperty.call(assigned, prop)
        || Object.prototype.hasOwnProperty.call(calls, prop)
        || Object.prototype.hasOwnProperty.call(groups, prop)
        || (plotly != null && prop in plotly)
    },
  })
}

// Start loading once the browser is idle after the first screen, so the first
// chart a user opens rarely has to wait.
export function preloadPlotlyWhenIdle(win = window) {
  const start = () => { loadPlotly().catch(() => {}) }
  if (typeof win.requestIdleCallback === 'function') win.requestIdleCallback(start, { timeout: 3000 })
  else win.setTimeout(start, 1500)
}
