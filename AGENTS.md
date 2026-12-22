# Repository Agent Instructions

## Synchronize Before Editing

At the start of every coding task in this repository, before editing files:

1. Confirm the working tree is clean. If it is not clean, preserve the existing changes and resolve their ownership before synchronizing.
2. Fetch the latest `master` from `origin` with `git fetch origin master`.
3. Synchronize the working branch with `origin/master`:
   - When on `master`, use a fast-forward-only pull from `origin/master`.
   - When on a feature branch, merge `origin/master` into the feature branch before making changes.
4. If synchronization produces or would require resolving conflicts, stop and report the conflicts. Do not overwrite or discard changes made by Claude, the user, or another agent.
5. Begin editing only after the working branch includes the latest `origin/master`.


## Database Schema Changes

`backend/database.py`'s `ensure_tables_exist` is the baseline schema. Put new
schema or data changes in `backend/schema_migrations.py` as the next numbered
`Migration`: each runs once, in order, inside a savepoint, and is recorded in
the `schema_migrations` table. Never renumber or edit a migration that has
shipped; fix forward with a new one, and add a test for it.

## Backend Route Modules

`backend/app.py` is being split into route modules under `backend/routes/`
with `scripts/split_app_routes.py`; see `docs/backend-routes.md`. Inside a
route module, names app.py still owns are read as `_app.<name>`. A test that
patches a moved function must patch it on its route module, not on `app`.

## E*TRADE Data Stays Out of Customer Builds

The live E*TRADE connection (`backend/etrade.py`, `backend/routes/etrade.py`,
`src/components/ETradeSettingsCard.jsx`) is for the owner's own copy, run from
source. E*TRADE's agreement requires an approved **Vendor** key before customers
may use it, and the owner does not have one yet.

- Do not bundle it, expose it, or remove its exclusions from any installer,
  build script, workflow or release. This does not affect E*TRADE file imports.
- Do not turn it on because a key exists. Wait until the owner says E*TRADE has
  approved the Vendor key, then follow `docs/etrade-customer-builds.md`.
- Keep the code read-only: no account or order requests.

## API Keys and Secrets

Every provider key (Tiingo, FRED, Alpha Vantage, Anthropic, E*TRADE) is entered by the user
in Settings and stored only in the local database. Never put a key, secret or
token in code, tests, docs, logs, commits or error messages. Never commit,
bundle or share `portfolio.db` or its backups.
