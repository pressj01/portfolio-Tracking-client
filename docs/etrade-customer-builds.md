# E*TRADE options data and customer builds

E*TRADE's API agreement allows an **Individual** key for the developer's own,
non-commercial use. Offering the feature to customers needs an approved
**Vendor** key. Until then it works only when the app runs from source, and no
customer build contains it. Importing E*TRADE files is separate and always on.

## What keeps it out

| Where | How |
|---|---|
| `backend/etrade.py` | Refuses to load in a packaged app, whatever was bundled |
| `scripts/build-backend.ps1`, `backend/backend.spec`, both jobs in `.github/workflows/build-installer.yml` | Exclude the `etrade` and `routes.etrade` modules |
| `src/features.js` | `ETRADE_DATA` is false in `vite build`, which drops the Settings card and help |
| `backend/test_etrade_customer_builds.py`, `.github/workflows/tests.yml` | Fail if any of the above is undone |

## Before turning it on

1. Have the Vendor key approved by E*TRADE, in writing.
2. Change the sign-in to use the Vendor key. Today each user enters an Individual key.
3. Get each customer's written acknowledgement first and keep the records for at
   least five years after the agreement ends (section 4.5 of the agreement).
4. Check the market data agreements that apply to customers' use.
5. Remove the exclusions and the check in `etrade.py`, set `ETRADE_DATA` to
   `true`, and update the tests listed above.
