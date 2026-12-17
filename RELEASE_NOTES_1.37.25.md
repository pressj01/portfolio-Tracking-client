# Portfolio Tracking Client v1.37.25

Desktop installers for Windows PC, Intel Mac, and Apple Silicon Mac, including everything merged since v1.37.24. This release fixes **template downloads**, which failed in the installed app, and makes the **generic imports** work with both Excel and CSV files. Broker Import gains a **Generic** option for accounts at brokers the app does not read directly. Distributions gains a **Forecast Accuracy** tab, Macro History gains **six charts**, and ten Help topics are brought up to date.

## Before you update

- **Windows** copies on v1.37.24 update themselves: the app offers **Restart now** or **Later** once the update has downloaded. Copies on v1.37.23 or earlier must install this version by hand once.
- **Your data is kept.** The installer leaves your database where it is, normally `%APPDATA%\Portfolio Tracking Client\portfolio.db`.
- **Macs** keep installing by hand: download the installer for your Mac below.

## Fixed: Template downloads

In the installed app, every **Download Template** button on the Import page saved a small `.json` file instead of the spreadsheet. The installer did not include the templates, so the download failed and the error message was saved as the file. The templates now ship with the app.

If a download ever fails again, the app shows the reason in a message instead of saving it as a file.

## Generic imports: Excel or CSV

**Templates in both formats.** Generic Positions and Generic Transactions each offer **Excel (.xlsx)**, the default, or **CSV (.csv)**. Both carry the same columns and sample rows, and both import the same way. The positions template now downloads as `generic_positions_template`, so it can't be confused with `generic_transactions_template`.

**Column guide.** Under the download buttons, **Column guide** explains what goes in each column, whether it is required, and gives an example. A CSV has room for the data only, so this is where CSV users find what the Excel template's Instructions tab says.

**Generic Positions**

- **CSV files import.** The file picker accepted `.csv`, but the import only read Excel files. A CSV now imports like the Excel template's first tab. "Import all tabs as separate portfolios" needs the Excel template, since a CSV holds one portfolio.
- **Preview** shows what the file will do before anything is imported: each holding as **New**, **Update** or **No change**, the shares in the file beside the shares held now, and any rows that will be skipped, with the reason.
- **Import File into <portfolio>** replaces the "Merge Portfolio" button, so it says what it does. Results and errors appear right under it.

## New: Generic in Broker Import

The **Broker** row in Broker Import has a new **Generic (Excel/CSV template)** choice for accounts at a broker not listed there. Step 1 takes the generic holdings template, with Preview. Step 2 takes the Generic Transactions template. "Automatically continue to the next step" works as it does for the other brokers.

## Fixed: Generic import problems

- **A failed import no longer locks the database.** An import that stopped partway left the database locked, so later saves could hang or report "database is locked". A failed import now saves nothing and releases the database. Holdings and their categories are saved together.
- **Dates typed in Excel.** Excel turns a typed date into a real date. A real date in **Ex-Div Date** or **Pay Date** made the whole import fail. These dates are now stored as `MM/DD/YY`, the template's own format.
- **Formatted numbers in a CSV.** Excel writes formatted cells into a CSV as text: `1,000` · `$27.50` · `(12.50)` · `5%`. A share count with a comma dropped the row without saying so, and a `$` price was replaced by today's market price. These are now read as numbers.
- **A ticker listed twice** gave a database error and imported nothing. The message now names the ticker and asks you to combine its rows. Preview flags repeated tickers before you import.
- **"Amount" is no longer read as Shares.** In the transactions template Amount means dollars, so a positions file with an Amount column could import its dollar values as share counts.
- **A title line above the header** (common in exported sheets) and **a number used as a column heading** no longer stop the import. The header row is found below a title, as the transaction importers already did.
- **A row with shares but no ticker** is skipped instead of imported as a holding called "NAN".
- **Generic Transactions dates.** A file written day/month (13/10/2026) had those rows skipped, and 10/03/2026 was read as October 3 without warning. The file's date order is now read from its own dates. A file that mixes both orders is refused, and when every date could be read either way, Preview notes that it read them month/day. Two-digit years (1/15/26) are accepted.

## New: Forecast Accuracy (Distributions)

A new **Forecast Accuracy** tab compares each month's original Dividend Calendar forecast with the distributions actually recorded, by month, ticker and fund provider. It shows the difference, accuracy, an all-time weighted score and the monthly error range.

- The Dashboard and this tab save the first forecast seen for next month for each set of accounts, so later months can be compared.
- Months with no saved forecast get an estimate from earlier receipts, with a 1–12 month lookback remembered per portfolio and a **Compare lookbacks** table.
- The **Schedule & shares** method reads each fund's weekly, monthly or quarterly pattern and scales past payments to the shares held when the month began. **Simple average** stays available. Expanding a ticker shows the inputs.

## Macro History and Macro Pulse

- **Six new Macro History charts:** GDP, households, labor, housing, inflation drivers and bank credit.
- **Macro Pulse** shows the **GDPNow** estimate and the **jobless claims** four-week average, each linking to its chart in Macro History.
- **Health of Data** tracks the Macro Regime Dashboard and Macro History feeds, with freshness checks that allow for each feed's publication schedule.

## Help and Cash Flow Calendar

- **Cash Flow Calendar** explains its numbers on the page: hints on the inputs, summary cards, calendar key and selected day, and a **How this works** panel that walks through each number using your live forecast.
- **Ten Help topics updated** to match their pages: Reinvestment Impact, Portfolio Analytics, Distribution Compare, Consolidation Analysis, Options, Holdings, Diversification, Cash Flow & Sustainability, Watchlist and the Command Palette. New screenshots have dollar amounts blurred.
- **New help:** Option Probability Calculator.
- **Option Scanner help** moved to the Options tab, and the old guides for the standalone scanners merged in August were removed. Old links to them open Option Scanner.
- **Cash Flow help** is listed under Portfolio, matching the menu.
- The General Option Scanner guides cover the expected move, matches with rules unchecked, and trading costs.
