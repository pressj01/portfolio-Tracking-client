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

It only shows what SnapTrade returns. It does not change holdings, cash or any
import, so Schwab file imports work as before for every portfolio.

## What keeps it out of customer builds

| Where | How |
|---|---|
| `backend/snaptrade_personal.py` | Refuses to load in a packaged app (`sys.frozen`) |
| `scripts/build-backend.ps1`, `backend/backend.spec`, both jobs in `.github/workflows/build-installer.yml` | Exclude `snaptrade_personal`, `routes.snaptrade` and `snaptrade_client` |
| `backend/requirements.txt` | Does not list `snaptrade-python-sdk` |
| `src/features.js` | `SNAPTRADE_DATA` is false in `vite build`, which drops the Settings card |
| `backend/test_snaptrade_personal.py`, `.github/workflows/tests.yml` | Fail if any of the above is undone |
| `AGENTS.md` | Tells every AI model working in the repository the same rules |

## Rules

- Read-only: accounts, balances, positions and connections. No order, trade or
  connection-changing endpoint.
- No `registerSnapTradeUser`, `userId` or `userSecret`: Personal keys don't use them.
- The Client ID and Consumer Key are stored only in the local database. The
  browser side never receives the Consumer Key; errors and logs never contain it.
- Responses become small view models and are not stored. If one account fails,
  the others still show and the failure is reported. No made-up values.
- Amounts use the currency SnapTrade reports. The "as of" time shown is
  SnapTrade's `data_freshness`; "Retrieved" is when the app asked.
- If the key is ever exposed, rotate it in the SnapTrade dashboard.
