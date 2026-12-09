# Portfolio Tracking Client v1.37.23

Desktop installers for Windows PC, Intel Mac, and Apple Silicon Mac, including the updates merged since v1.37.22. The Dashboard holdings table can now show how much each holding has moved today, and share-class tickers written with a dot, such as BRK.B, now get a price.

## New: Day change columns

The Dashboard holdings table has two new columns. They are off by default: open **Columns** in any view (Common, General, Dividends or Returns), tick them, and they appear beside Current value.

- **Day change $:** how far the share price has moved today, live price minus yesterday's close, per share. The line below shows what that move means for your position (the change × shares held).
- **Day change %:** today's move as a percent of yesterday's close.

Both are shown in green or red, and either column can be sorted to put today's biggest movers at the top. Hover a cell to see the live price, the previous close and the time of the last trade. The totals row shows the dollar move of all visible holdings today, and that move as a percent of their value at yesterday's close. Sold rows show a dash.

Prices refresh every 30 seconds while the market is open and every 5 minutes outside market hours. The app fetches them only while one of the columns is turned on, and pauses while its window is hidden. All your tickers are fetched together, one Yahoo request per 50 tickers, so a large portfolio does not trip Yahoo's rate limits.

## Fixes

- **Share classes written with a dot or a space now get a price.** Tickers such as BRK.B, BF.B, HEI.A or BRK B used to find no price on Yahoo, which writes them with a hyphen (BRK-B). The app now asks Yahoo for the hyphen form wherever it fetches prices. Your stored tickers are not renamed. Exchange suffixes keep their dot, so PGDC.V (TSX Venture), VOD.L and SHOP.TO price as before.

## Installers

- Windows PC: signed x64 `.exe` installer.
- macOS Intel: x64 `.dmg` installer.
- macOS Apple Silicon: arm64 `.dmg` installer.

Mac installers are not notarized by Apple; first launch may require Open Anyway in System Settings > Privacy & Security.

**Changes since the last release:** https://github.com/pressj01/portfolio-Tracking-client/compare/v1.37.22...v1.37.23
