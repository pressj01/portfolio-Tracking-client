# SnapTrade Personal (owner's copy only)

A read-only view of the **Owner's Schwab accounts** through SnapTrade, built
from SnapTrade's "Build with AI" guide
(https://docs.snaptrade.com/docs/build-with-ai.md).

A SnapTrade **Personal** API key stands for its owner. SnapTrade does not allow
it in an app given to anyone else, so this is **never distributed**: it works
only when the app runs from source. Offering anything like it to customers
would need SnapTrade OAuth or a Commercial key, a different design.

## Setup

1. Sign up at https://dashboard.snaptrade.com/signup, turn on two-factor
   sign-in, and connect Schwab there.
2. Get a Personal key at https://dashboard.snaptrade.com/api-key.
3. Install the SDK for the Python that runs the backend (it is deliberately not in
   `backend/requirements.txt`):

   ```
   py -m pip install snaptrade-python-sdk
   ```

4. Start the app from source, open **Settings → SnapTrade**, paste the Client ID
   and Consumer Key, save, and turn on **Connect to SnapTrade automatically**.

## Which accounts it uses

Only Schwab accounts in Owner. A SnapTrade account is used when it is on a Schwab
connection **and** its masked number ends with the last digits a Schwab import
recorded for a portfolio that is included in Owner (`broker_accounts` joined
to `profiles.include_in_owner`). Every Schwab link is checked, not only Owner's: if the
number also matches a portfolio outside Owner (Owner recorded `111`, Adam `2111`,
account `...2111`), the account is refused. Everything else is skipped before its
balances or positions are requested, and keeps working exactly as before:

- other brokerages (Fidelity, E*TRADE, Shear, Interactive Brokers, ...);
- Schwab portfolios outside Owner, such as **Adam** and **Kayden**;
- Schwab accounts the app has never imported a file for.

## Prices: backup only

Tiingo (when chosen in Settings) and Yahoo stay the price source. During a
price refresh, SnapTrade is asked only about holdings that neither could
price, and only for Owner's Schwab portfolios. Schwab's price then goes on
that holding's own row; the same ticker in any other portfolio, including
Adam and Kayden, keeps its gap. The refresh message lists what was priced this
way, and Data Health records the SnapTrade "as of" date as the price date.

A SnapTrade price is not used when:

- the connection is broken, or SnapTrade's data is more than 4 days old;
- the position is an option, a future or a bond (their prices are not per unit);
- the price is not in USD.

If SnapTrade cannot be reached, the refresh carries on exactly as before.
A refresh writes nothing else: quantities, cash, dividends and imports are
unchanged, and Schwab file imports work as before for every portfolio.

## Sync from Schwab: share counts and cash, after review

**Settings → Sync from Schwab** (`backend/snaptrade_sync.py`, routes
`GET /api/snaptrade/sync` and `POST /api/snaptrade/sync/apply`) compares Schwab's
share counts and USD cash with the same Owner Schwab portfolios. It is manual:
nothing is checked on a schedule, and nothing is written until the user ticks
changes and confirms.

- A different share count sets the holding's quantity the way a share-count
  edit in Holdings does: cost per share stays, total cost follows the shares, and
  the DRIP baseline restarts. No transaction is written or changed.
- When the portfolio's last Schwab file import is newer than SnapTrade's data,
  the import wins: the difference is shown and cannot be applied.
- A ticker only Schwab has is added only when ticked, at Schwab's cost per share
  (refused when that cost does not fit the price). A ticker only the app has is
  removed only when ticked, as a positions file that no longer lists it would;
  its transactions are kept. Nothing is removed when Schwab returns no positions.
- Options, futures, bonds, shorts and non-USD positions are left to the file imports.
- Apply reads SnapTrade again under a lock and writes only what that fresh read
  still shows. The request names tickers; the numbers it echoes are only compared,
  never written. A backup is taken first, and all writes are one transaction.

## What keeps it out of customer builds

| Where | How |
|---|---|
| `backend/snaptrade_personal.py`, `backend/snaptrade_sync.py` | Refuse to load in a packaged app (`sys.frozen`) |
| `scripts/build-backend.ps1`, `backend/backend.spec`, both jobs in `.github/workflows/build-installer.yml` | Exclude `snaptrade_personal`, `snaptrade_sync`, `routes.snaptrade` and `snaptrade_client` |
| `backend/requirements.txt` | Does not list `snaptrade-python-sdk` |
| `src/features.js` | `SNAPTRADE_DATA` is false in `vite build`, which drops both Settings cards |
| `backend/test_snaptrade_personal.py`, `backend/test_snaptrade_sync.py`, `.github/workflows/tests.yml` | Fail if any of the above is undone |
| `AGENTS.md` | Tells every AI model working in the repository the same rules |

## Rules

- Read-only toward SnapTrade: accounts, balances, positions and connections. No
  order, trade or connection-changing endpoint. The only writes are to this app's
  database: backup prices, and share counts and cash the user chose to sync.
- Backup prices only: never replace a provider's price, never price a holding
  outside Owner's Schwab portfolios, and store only the price on that row.
- No `registerSnapTradeUser`, `userId` or `userSecret`: Personal keys don't use them.
- The Client ID and Consumer Key are stored only in the local database. The
  browser side never receives the Consumer Key; errors and logs never contain it.
- Responses become small view models and are not stored. If one account fails,
  the others still show and the failure is reported. No made-up values.
- Amounts use the currency SnapTrade reports. The "as of" time shown is
  SnapTrade's `data_freshness`; "Retrieved" is when the app asked.
- If the key is ever exposed, rotate it in the SnapTrade dashboard.
