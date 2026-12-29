import test from 'node:test'
import assert from 'node:assert/strict'

import {
  DEFAULT_MENU_ORDER,
  MENU_PRESETS,
  NAVIGATION_ITEMS,
  matchingMenuPreset,
  menuIdForPath,
  normalizeHiddenIds,
  normalizeMenuOrder,
  orderMenuItems,
  PROTECTED_MENU_IDS,
  splitViewNavigationGroups,
  TOP_LEVEL_SCOPE_ID,
  visibleNavigation,
} from './menuConfig.js'

test('a partial saved order keeps known IDs and appends new menu items', () => {
  const normalized = normalizeMenuOrder({
    options: ['option-greeks', 'obsolete-item', 'option-dashboard', 'option-greeks'],
  })

  assert.deepEqual(normalized.options.slice(0, 2), ['option-greeks', 'option-dashboard'])
  assert.equal(normalized.options.includes('obsolete-item'), false)
  assert.equal(new Set(normalized.options).size, DEFAULT_MENU_ORDER.options.length)
  assert.deepEqual(
    normalized.options.slice(2),
    DEFAULT_MENU_ORDER.options.filter(id => !['option-greeks', 'option-dashboard'].includes(id)),
  )
})

test('invalid saved values fall back to the built-in order', () => {
  const normalized = normalizeMenuOrder({ options: 'not-an-array' })

  assert.deepEqual(normalized.options, DEFAULT_MENU_ORDER.options)
})

test('top-level navigation is returned in the customized order', () => {
  const custom = normalizeMenuOrder({
    [TOP_LEVEL_SCOPE_ID]: ['admin', 'dashboard'],
  })
  const ordered = orderMenuItems(NAVIGATION_ITEMS, TOP_LEVEL_SCOPE_ID, custom)

  assert.deepEqual(ordered.slice(0, 2).map(item => item.id), ['admin', 'dashboard'])
  assert.equal(ordered.length, NAVIGATION_ITEMS.length)
})

test('normalizeHiddenIds drops protected, unknown, and duplicate ids', () => {
  const hidden = normalizeHiddenIds([
    'options',
    'dashboard',
    'menu-control',
    'not-a-page',
    'options',
    'dividend-compare',
  ])
  assert.deepEqual(hidden, ['options', 'dividend-compare'])
  assert.equal(hidden.some(id => PROTECTED_MENU_IDS.has(id)), false)
})

test('income tracker preset hides the Options menu and keeps Dashboard', () => {
  const preset = MENU_PRESETS.find(item => item.id === 'income-tracker')
  const menus = visibleNavigation({}, preset.hidden)
  assert.equal(menus.some(menu => menu.id === 'options'), false)
  assert.equal(menus.some(menu => menu.id === 'dashboard'), true)
  assert.equal(menus.some(menu => menu.id === 'admin'), true)
  assert.equal(matchingMenuPreset(preset.hidden), 'income-tracker')
  assert.equal(matchingMenuPreset([...preset.hidden, 'watchlist']), null)
})

test('hiding every page in a dropdown removes the dropdown', () => {
  const menus = visibleNavigation({}, ['stock-buying-checklist', 'etf-buying-checklist', 'option-income-etf-evaluator'])
  assert.equal(menus.some(menu => menu.id === 'checklists'), false)
})

test('menuIdForPath maps routes, query strings, and CEF detail pages', () => {
  assert.equal(menuIdForPath('/'), 'dashboard')
  assert.equal(menuIdForPath('/performance?tab=lots'), 'growth')
  assert.equal(menuIdForPath('/closed-cef-info/AGD'), 'closed-cef-information')
  assert.equal(menuIdForPath('/div-calendar'), 'dividend-calendar')
  assert.equal(menuIdForPath('/distributions'), 'distributions')
})

test('Health of Data is available in Admin with an existing saved menu order', () => {
  const admin = visibleNavigation({ admin: ['settings', 'help'] }, []).find(item => item.id === 'admin')
  const page = admin.items.find(item => item.label === 'Health of Data')
  assert.equal(page.path, '/health-of-data')
  assert.equal(menuIdForPath(page.path), 'health-of-data')
})

test('Distributions is visible under Portfolio and selectable in Split View', () => {
  const portfolio = visibleNavigation({}, []).find(item => item.id === 'portfolio')
  assert.ok(portfolio.items.some(item => item.id === 'distributions' && item.path === '/distributions'))
  const groups = splitViewNavigationGroups({}, [])
  assert.ok(groups.find(group => group.group === 'Portfolio').pages.some(item => item.id === 'distributions'))
})

test('Split View groups follow customized menu order and parent visibility', () => {
  const custom = normalizeMenuOrder({
    [TOP_LEVEL_SCOPE_ID]: ['admin', 'portfolio', 'dashboard'],
    admin: ['settings', 'import'],
    portfolio: ['growth', 'holdings', 'split-view'],
  })
  const groups = splitViewNavigationGroups(custom, ['options', 'cefs', 'holdings'])

  assert.deepEqual(groups.slice(0, 3).map(group => group.group), ['Admin', 'Portfolio', 'Main'])
  assert.deepEqual(groups[0].pages.slice(0, 2).map(page => page.id), ['settings', 'import'])
  assert.equal(groups.some(group => group.group === 'Options'), false)
  assert.equal(groups.some(group => group.group === "CEF's"), false)
  assert.deepEqual(groups[1].pages.map(page => page.id), [
    'growth',
    ...custom.portfolio
      .filter(id => !['growth', 'holdings', 'split-view'].includes(id)),
  ])
  assert.equal(groups.flatMap(group => group.pages).some(page => page.id === 'split-view'), false)
})

test('Markets menu holds Your Financial News, Market Snapshot, Macro History and Commodities, also in Split View', () => {
  const markets = visibleNavigation({}, []).find(item => item.id === 'markets')
  assert.deepEqual(markets.items.map(item => item.id), ['financial-news', 'market-snapshot', 'macro-history', 'commodities'])
  assert.equal(menuIdForPath('/financial-news'), 'financial-news')
  assert.equal(menuIdForPath('/macro-history'), 'macro-history')
  assert.equal(menuIdForPath('/commodities'), 'commodities')
  const group = splitViewNavigationGroups({}, []).find(g => g.group === 'Markets')
  assert.deepEqual(group.pages.map(page => page.path), ['/financial-news', '/market-snapshot', '/macro-history', '/commodities'])
  const analysis = visibleNavigation({}, []).find(item => item.id === 'analysis')
  assert.equal(analysis.groups.flatMap(g => g.items).some(item => item.id === 'market-snapshot'), false)
})

test('Portfolio has one Performance hub and one Income health hub instead of separate pages', () => {
  const portfolio = visibleNavigation({}, []).find(item => item.id === 'portfolio')
  const ids = portfolio.items.map(item => item.id)
  for (const gone of ['time-machine', 'total-return', 'gains-losses']) assert.equal(ids.includes(gone), false, gone)
  const performance = portfolio.items.find(item => item.path === '/performance')
  assert.equal(performance.label, 'Performance')
  assert.deepEqual(performance.tabs.map(tab => tab.id), ['dollars', 'vs-market', 'total-return', 'attribution', 'opportunity-cost', 'lots', 'time-machine'])
  const income = portfolio.items.find(item => item.id === 'income-health')
  assert.equal(income.path, '/income-health')
  assert.equal(income.tabs.length, 7)
  assert.equal(menuIdForPath('/performance?tab=lots'), 'growth')
  assert.equal(menuIdForPath('/income-health?tab=health'), 'income-health')
  const analysis = visibleNavigation({}, []).find(item => item.id === 'analysis')
  assert.equal(analysis.groups.flatMap(g => g.items).some(item => item.id === 'income-concentration'), false)
})
