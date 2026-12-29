# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_all

nav_assets = [('nav_reference_registry.json', '.')]
curl_datas, curl_binaries, curl_hiddenimports = collect_all('curl_cffi')
a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=curl_binaries,
    datas=nav_assets + [('config.py', '.'), ('database.py', '.'), ('import_data.py', '.'), ('normalize.py', '.'), ('grading.py', '.'), ('create_template.py', '.'), ('tax_report.py', '.'), ('dividend_safety.py', '.'), ('transaction_import.py', '.'), ('portfolio_tester.py', '.'), ('options_pricing.py', '.'), ('options_api.py', '.'), ('seed', 'seed')] + curl_datas,
    hiddenimports=['flask', 'flask_cors', 'pandas', 'openpyxl', 'xlrd', 'yfinance', 'plotly', 'scipy', 'pypdf', 'sqlite3', 'statistics', 'decimal', 'config', 'market_data_provider', 'alpha_vantage', 'database', 'import_data', 'normalize', 'grading', 'create_template', 'tax_report', 'dividend_safety', 'transaction_import', 'portfolio_tester', 'options_pricing', 'options_api', 'diversification', 'account_performance', 'refresh_sessions', 'regime_uncertainty', 'regime_replay', 'schema_migrations', 'distribution_health', 'stress_scenarios', 'routes', 'routes.regime', 'routes.fear_greed', 'routes.macro_risk', 'routes.pulse', 'routes.overlay', 'routes.orca', 'routes.vix', 'routes.breadth', 'routes.liquidity', 'routes.verdicts', 'routes.macro_dashboard', 'routes.income_benchmark', 'routes.macro_overrides', 'routes.income_buckets', 'routes.benchmark_targets', 'routes.fundamentals_watchlist', 'routes.snapshot', 'routes.sp500', 'routes.health_check', 'routes.dist_compare', 'routes.dist_compare_sim', 'routes.dividend_history', 'routes.payment_ledger', 'routes.reinvestment', 'routes.dividend_comparison', 'routes.upcoming_dividends', 'routes.dividend_analysis', 'routes.drip_sync', 'routes.drip_matrix', 'routes.drip_settings', 'routes.drip_scores', 'routes.dividend_calendar', 'routes.income_summary', 'routes.dividends', 'routes.income_tracking', 'routes.payouts', 'routes.technical_scanner', 'routes.general_scanner', 'routes.scanner_universe', 'routes.etf_evaluate', 'routes.fund_scanners', 'routes.etf_screen', 'routes.nav_erosion', 'routes.nav_erosion_portfolio', 'routes.stock_checklist', 'routes.etf_providers', 'routes.saved_comparisons', 'routes.earnings_calendar', 'routes.ticker_chart', 'routes.income_growth', 'routes.income_freedom', 'routes.income_sim', 'routes.tester', 'routes.builder', 'routes.rebalance_wizard', 'routes.builder_analyze', 'routes.builder_export', 'routes.builder_import', 'routes.builder_compare', 'routes.growth_portfolio', 'routes.builder_rebalance', 'routes.consolidation_analysis', 'routes.analytics', 'routes.correlation', 'routes.analytics_income_calendar', 'routes.analytics_backtest', 'routes.analytics_yield_trend', 'routes.analytics_rolling', 'routes.analytics_nav_chart', 'routes.analytics_peers', 'routes.growth2', 'routes.holdings', 'routes.categories', 'routes.watchlist', 'routes.watchlist_io', 'routes.settings', 'routes.export_holdings', 'routes.templates', 'routes.records', 'routes.gains_losses', 'routes.tax_loss_harvest', 'routes.growth', 'routes.portfolio_summary', 'routes.data_management', 'routes.accrual', 'routes.shared_cash_flow', 'routes.profiles', 'routes.imports', 'routes.import_backup', 'routes.transaction_history_import', 'routes.transactions', 'routes.ticker_lookup', 'routes.refresh', 'routes.symbols', 'routes.trade_preview', 'trade_preview', 'routes.assistant', 'portfolio_assistant', 'anthropic', 'dividend_calendar_data', 'curl_cffi'] + curl_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['etrade', 'routes.etrade', 'snaptrade_personal', 'snaptrade_sync', 'routes.snaptrade', 'snaptrade_client'],  # docs/etrade-customer-builds.md, docs/snaptrade-personal.md
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='backend',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='backend',
)
