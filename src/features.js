/**
 * E*TRADE options data is left out of customer builds. E*TRADE's agreement
 * allows an Individual key for the developer's own use only; offering it to
 * customers needs an approved Vendor key.
 *
 * `npm run dev` (the owner's copy) has it. `vite build`, which every installer
 * uses, replaces this with `false` and drops the card and its help text.
 * To turn it on for customers, see docs/etrade-customer-builds.md.
 */
export const ETRADE_DATA = import.meta.env.DEV

/**
 * SnapTrade Personal (the owner's own Schwab accounts in Owner) is left out of
 * customer builds. A SnapTrade Personal key stands for its owner and must never
 * be put in an app given to anyone else.
 *
 * `npm run dev` (the owner's copy) has it. `vite build`, which every installer
 * uses, replaces this with `false` and drops the card. See docs/snaptrade-personal.md.
 */
export const SNAPTRADE_DATA = import.meta.env.DEV
