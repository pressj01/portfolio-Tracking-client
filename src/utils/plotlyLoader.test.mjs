import test from 'node:test'
import assert from 'node:assert/strict'
import { createPlotlyStandIn, loadPlotly, loadedPlotly, setPlotlyImporterForTests } from './plotlyLoader.js'

function fakeLibrary(log) {
  return {
    newPlot: (el, data) => { log.push(['newPlot', el, data]); return Promise.resolve(el) },
    react: (el, data) => { log.push(['react', el, data]); return Promise.resolve(el) },
    purge: (el) => { log.push(['purge', el]); return el },
    relayout: (el) => { log.push(['relayout', el]); return Promise.resolve(el) },
    Plots: { resize: (el) => { log.push(['resize', el]); return Promise.resolve() } },
    Fx: { hover: (el) => log.push(['hover', el]) },
    version: '9.9.9',
  }
}

function controlledImport(library) {
  let release
  const gate = new Promise((resolve) => { release = resolve })
  setPlotlyImporterForTests(() => gate.then(() => ({ default: library })))
  return () => release()
}

test('calls made before Plotly loads wait for it and run in order', async () => {
  const log = []
  const release = controlledImport(fakeLibrary(log))
  const Plotly = createPlotlyStandIn()
  assert.ok(Plotly, 'pages test `if (!window.Plotly) return`, so the stand-in must be truthy')
  const drawn = Plotly.newPlot('a', [1])
  Plotly.purge('a')
  Plotly.newPlot('a', [2])
  const resized = Plotly.Plots.resize('a')
  assert.deepEqual(log, [])
  assert.equal(loadedPlotly(), null)
  release()
  assert.equal(await drawn, 'a')
  await resized
  assert.deepEqual(log, [['newPlot', 'a', [1]], ['purge', 'a'], ['newPlot', 'a', [2]], ['resize', 'a']])
  assert.equal(Plotly.version, '9.9.9')
})

test('a replacement assigned before loading reaches the library and wraps the original', async () => {
  const log = []
  const library = fakeLibrary(log)
  const release = controlledImport(library)
  const Plotly = createPlotlyStandIn()
  // As App.jsx's theme bridge does, before Plotly has loaded.
  const original = Plotly.react.bind(Plotly)
  Plotly.react = (el, data) => original(el, data.map((n) => n * 10))
  Plotly.__patched = true
  release()
  await loadPlotly()
  // react-plotly charts call the library directly; they get the replacement too.
  await library.react('b', [1])
  await Plotly.react('c', [2])
  assert.deepEqual(log, [['react', 'b', [10]], ['react', 'c', [20]]])
  assert.equal(library.__patched, true)
  assert.equal(Plotly.__patched, true)
})

test('after loading, calls go straight to the library', async () => {
  const log = []
  const release = controlledImport(fakeLibrary(log))
  const Plotly = createPlotlyStandIn()
  release()
  await loadPlotly()
  assert.equal(Plotly.purge('d'), 'd')
  Plotly.Fx.hover('d')
  assert.deepEqual(log, [['purge', 'd'], ['hover', 'd']])
})

test('a failed load can be retried', async () => {
  let attempts = 0
  const log = []
  setPlotlyImporterForTests(() => {
    attempts += 1
    return attempts === 1 ? Promise.reject(new Error('chunk missing')) : Promise.resolve({ default: fakeLibrary(log) })
  })
  await assert.rejects(loadPlotly(), /chunk missing/)
  await loadPlotly()
  assert.equal(attempts, 2)
  assert.ok(loadedPlotly())
})
