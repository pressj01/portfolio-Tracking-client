import { ETRADE_DATA } from '../features'

// One wording for the app, the first-launch acknowledgment, and the Gumroad product page.
export const NOT_FINANCIAL_ADVICE =
  'Portfolio Tracker is for education and personal record-keeping only. It is not financial, investment, tax, or trading advice, and it is not a recommendation to buy, sell, or hold any security or strategy. Scores, signals, checklists, grades, scans, and projections are model outputs. They do not promise profits, income, win rates, or returns. Past illustrations are not future results. You are responsible for your own decisions.'

export const NOT_FINANCIAL_ADVICE_SHORT =
  'Educational information only — not financial, investment, or trading advice, and not a recommendation to buy, sell, or hold. Scores and projections do not promise returns.'

export const NOT_FINANCIAL_ADVICE_FOOTER =
  'For informational purposes only. Not financial advice.'

export const PRIVACY_NOTE =
  'Ticker symbols and the market requests needed to price them are sent to Yahoo Finance and other public data sites. If you enable Tiingo, your Tiingo API key is sent to Tiingo only to authenticate your own requests. If you save an Alpha Vantage API key, that key and the tickers looked up there are sent to Alpha Vantage only.' + (ETRADE_DATA ? ' If you connect E*TRADE, your API key and the tickers looked up there are sent to E*TRADE only.' : '') + ' If you save an Anthropic, OpenAI or xAI API key and ask a question on that company\'s tab of Ask Your Portfolio, a summary of the selected portfolio (holdings, values, income, yields and categories) and that tab\'s conversation are sent to that company only, to answer it. If you turn on Search the web there, that company also runs web searches for the question on its own search service. Otherwise portfolio holdings, transactions, notes, and account records stay in the local database on this computer, and this app does not upload that portfolio data.'

export const ADVICE_ACK_STORAGE_KEY = 'portfolio-tracker-not-financial-advice-v1'

// The first-launch acknowledgement above remains mandatory once. This separate
// preference controls the small repeated notices shown after acknowledgement.
export const ADVICE_NOTICE_VISIBILITY_STORAGE_KEY = 'portfolio-tracker-advice-notices-v1'
