import { Link } from 'react-router-dom'
import GradePeriodHelp from '../../components/GradePeriodHelp'
import { HelpScreenshot } from './shared'

export function DecisionJournalHelp() {
  return <div>
    <h2>Investment Decision Journal</h2>
    <p>Choose Portfolio → Investment Decision Journal and select New decision. Enter the capital involved in USD, your reasoning, expectations and a review date. Entries leave holdings and trades unchanged.</p>
    <HelpScreenshot
      src="./help-screenshots/decision-journal/decision-journal.png"
      alt="Investment Decision Journal with a sale moved to uninvested cash and a trade group marked Successful, each with Trade details, Rationale, Expectations and a review date"
      caption="Two decisions: a sale to cash and a group of trades in one ticker, with example dates. Amounts, tickers and notes are hidden with Privacy Mode."
    />
    <p>Owner shows decisions for included accounts. Trade and position drafts use their source account. For manual decisions or older Owner entries, choose Save in account when creating or editing a decision. Changes and deletions apply in both views. Aggregate journals stay separate.</p>
    <p>To review a ticker across multiple dates, choose From portfolio records, search for the ticker and select Group trades on a row for the desired account. Uncheck any trades outside the decision. The first selected trade sets the decision date. Edit / review → Reload all trades brings in later imports for review before saving. Group results include imported reinvestment purchases, recorded fees and estimated distributions.</p>
    <p>Compare outcomes models a purchase against holding cash, a sale against keeping the security, or a replacement against the original ticker. Both paths start with the same amount. The comparison uses closing prices on or before each calendar milestone, with fractional shares. Cash earns no interest. Prices must be in USD.</p>
    <p>From portfolio records starts an editable draft. Transactions supply individual prices and quantities. Positions use current shares and average cost, which may represent several trades. Pair a same-day purchase and sale in one account for a replacement. Confirm the dates and amounts before saving.</p>
    <p>Choose Enter total to enter proceeds directly. Blank prices use the decision date’s close or the preceding session. Calculate from shares multiplies each price by its quantity. For a replacement the smaller side keeps the difference in cash, so both start with equal capital. Uninvested cash earns no interest and is separate from your account cash.</p>
    <p>For a short sale, enter the shares sold short and sale price. Add the date and price when you cover the full position. Results deduct the cost to cover and distributions owed. Borrow costs and interest are excluded.</p>
    <p>For an option, link an existing Option Trades record or enter a single call or put manually. Buy to open pays the premium. Sell to open receives it. Enter the option price per share separately from the underlying share price. Manual trades use the specified contract multiplier. Record the closing premium and date to calculate realized profit or loss after fees. Use zero for a worthless expiration. Linked trades track completed legs in the ledger, excluding open contract values and resulting stock positions.</p>
    <p>Turn reinvestment off to hold distributions as cash. With reinvestment on, each distribution buys shares at the ex-date close. Both totals already include distributions. Payment timing, taxes and fees may differ. A missing required price leaves the comparison unavailable.</p>
    <p>Filter by Due for review to find outstanding decisions. Use Edit / review to add your findings, mark the review complete or schedule another date.</p>
  </div>
}

export function AskPortfolioHelp() {
  return <div>
    <h2>Ask Your Portfolio</h2>
    <p>Under Portfolio → Ask Your Portfolio, type a question in plain English, such as which holdings pay the most income, how concentrated a category is, or which positions are below cost. The answer comes from a summary of the portfolio selected at the top of the app.</p>
    <p><strong>Claude, ChatGPT and Grok.</strong> The page has a tab for each: Claude (Anthropic), ChatGPT (OpenAI) and Grok (xAI). Each tab needs that company&apos;s own API key and keeps its own conversation, so you can ask the same question on two tabs and compare. Above the question box, choose the <strong>Model</strong> and the <strong>Effort</strong>. Higher effort lets the model think longer before answering: slower and more expensive, and worth it for harder questions. The Effort list shows only the levels the chosen model accepts; <em>None</em> (offered by some ChatGPT and Grok models) answers without reasoning. Each tab remembers your last choice, and every answer is labeled with the model and effort that produced it.</p>
    <p><strong>Search the web.</strong> Below the Model and Effort lists, tick <strong>Search the web</strong> to let the assistant look up public information your portfolio summary does not have, such as news, distribution announcements, recent price or payout changes, and fund details. It is off until you turn it on, and each tab remembers the setting. When it is on, the assistant decides whether a question needs a search (at most 5 searches a question), still takes your own holdings, values and income from the portfolio summary only, and lists the pages it used under <strong>Sources from the web</strong> below the answer. Select a source to open it in your browser. Answers that searched are labeled <em>searched the web</em>, and their sources are saved with the conversation. The searches run on the company&apos;s own servers (Anthropic, OpenAI or xAI): the app itself never opens those pages.</p>
    <p><strong>Saved conversations.</strong> Every conversation is saved automatically, whichever tab you ask on, as soon as its first question is answered. The <strong>Conversations</strong> list beside the tabs shows the selected portfolio&apos;s saved conversations, the most recently used first, each with its first question (or the name you gave it), when it was last used, its tab, the model that last answered and how many messages it has. Search by title, or show one tab&apos;s conversations only.</p>
    <HelpScreenshot src="./help-screenshots/ask-portfolio/conversations.png" alt="Ask Your Portfolio with the Conversations list on the left and a reopened Claude conversation, with its earlier questions, answers and the question box ready for a follow-up" caption="A reopened conversation (sample questions and figures). Type below it to keep asking about the same topic." />
    <ul>
      <li><strong>Bring one back up</strong> by clicking it: the page switches to its tab and shows the whole conversation, with the question box ready.</li>
      <li><strong>Keep asking.</strong> A follow-up is sent with that conversation&apos;s earlier questions and answers, so the answer builds on them. It is then added to the conversation, which moves to the top of the list. A long conversation sends its latest 20 messages; every earlier one stays saved and shown.</li>
      <li><strong>Same assistant and model.</strong> A conversation continues on the tab it started on, and the Model and Effort lists switch to the ones that last answered it. You can change them before asking; a model that is no longer offered falls back to the tab&apos;s default. New conversation goes back to the tab&apos;s own choice.</li>
      <li><strong>If that key was removed,</strong> the conversation still opens and can be read, but follow-ups need the key again: add it in Settings and the conversation picks up where it left off. A question asked without a key is not added to it.</li>
      <li><strong>New conversation</strong> starts a fresh one on the current tab. The one you were in stays saved.</li>
      <li><strong>Rename</strong> one with the pencil button; press Enter to save or Escape to cancel.</li>
      <li><strong>Delete</strong> one with its × button, tick several and choose <strong>Delete selected</strong>, or choose <strong>Delete all</strong> to remove every saved conversation for this portfolio. The app asks before deleting, and deleted conversations cannot be brought back.</li>
    </ul>
    <HelpScreenshot src="./help-screenshots/ask-portfolio/delete-confirm.png" alt="Two conversations ticked in the Conversations list and a confirmation asking to delete 2 saved conversations, with Cancel and OK" caption="Deleting asks first. Cancel keeps them." />
    <ul>
      <li>Each portfolio and aggregate keeps its own conversations, and deleting a portfolio deletes them too. A question that fails is not saved.</li>
      <li>Conversations are stored only in this app&apos;s database on this computer, and in its backups. API keys and the portfolio summary are not stored with them. Nothing saved is sent anywhere unless you continue that conversation.</li>
    </ul>
    <p><strong>Setting up.</strong> Add a key for each tab you want to use under Settings → Ask Your Portfolio (Claude), (ChatGPT) or (Grok). Each card links to its company&apos;s API keys page and lists the steps: sign in to the developer console (separate from a claude.ai, ChatGPT or Grok subscription), add credits under Billing, create a key and paste it in. <Link to="/help?topic=ask-portfolio-keys">Ask Your Portfolio: API Keys</Link> walks through each company step by step and explains the error messages. Keys are checked with their company, stored only in this app&apos;s database on this computer, and each is sent only to its own company. Questions are billed to that company&apos;s account.</p>
    <p><strong>What it costs.</strong> Each question sends the instructions and the portfolio summary, a few thousand tokens for a large portfolio, plus that tab&apos;s conversation so far. Most of the cost is the answer, including the thinking done before answering, so the model and effort you choose matter most. List prices per million input / output tokens in December 2026 (each company&apos;s pricing page has the current ones):</p>
    <ul>
      <li><strong>Claude:</strong> Haiku 5.5 from $0.10 / $0.50, Sonnet 5.6 $2 / $10, Opus 5.6 $4 / $20, Fable 5.2 $8 / $40.</li>
      <li><strong>ChatGPT:</strong> GPT-6 Luna $0.10 / $0.50, GPT-6.1 Terra $1 / $5, GPT-6.2 Sol $2 / $10, GPT-6.3 Astra $8 / $40.</li>
      <li><strong>Grok:</strong> Grok 4.3 $1.25 / $2.50, Grok 4.7 $2 / $6.</li>
      <li>As a guide, a typical answer at Medium effort is 1,000 to 3,000 output tokens: about $0.01 to $0.03 on Sonnet 5.6 or GPT-6.2 Sol, and two to four times that on Fable 5.2 or GPT-6.3 Astra. High, Extra high and Max can use many times more.</li>
      <li>Short questions and new conversations cost less. Long conversations cost more, because each follow-up sends every earlier question and answer again. New conversation starts fresh.</li>
      <li><strong>Search the web</strong> costs extra: each search is billed on top of the question, and the pages it reads count as input tokens. Anthropic and OpenAI list web search at $10 per 1,000 searches (about $0.01 each) in December 2026. See xAI&apos;s pricing page for Grok. Leave it off for questions about your own holdings.</li>
      <li>Each company&apos;s console shows the exact charge for each request.</li>
    </ul>
    <p><strong>What is sent.</strong> Nothing is sent until you ask. Each question sends the chosen tab&apos;s company the summary (portfolio name, totals, and for each holding its ticker, name, category, shares, value, cost, estimated income, yield, payment frequency, dividend dates and DRIP setting) and the conversation so far. Account numbers, transactions and notes are not included. With Search the web on, the company&apos;s search service also receives the search terms the model writes; the model is told to search for public facts only and never to put your values, share counts or income in a search. Switching portfolios shows that portfolio&apos;s own saved conversations; New conversation starts a fresh one.</p>
    <p><strong>Limits.</strong> Unless Search the web is on, the model sees only that summary: no price or payout history, news or tax lots. Web results can be out of date or wrong too, so check the sources it lists. It says when a question needs data it does not have and names the screen that has it. Answers are educational, not advice, and can be wrong, so check important figures on the app&apos;s own screens. Privacy Mode masks amounts in answers like everywhere else.</p>
  </div>
}

const keyHeading = { color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }
const keyList = { paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '0.75rem' }
const external = (href, text) => <a href={href} target="_blank" rel="noreferrer">{text}</a>

export function AskPortfolioKeysHelp() {
  return <div>
    <h2>Ask Your Portfolio: API Keys</h2>
    <p>Each tab of Ask Your Portfolio uses your own API key from that company: an Anthropic key for Claude, an OpenAI key for ChatGPT and an xAI key for Grok. You only need a key for the tabs you want to use. Questions are billed to your account with that company, usually from credits you buy in advance.</p>
    <p><strong>A chat subscription is not an API key.</strong> A claude.ai, ChatGPT or Grok/X subscription does not include API access. Each company has a separate developer console with its own sign-in and billing, and the key comes from there.</p>

    <h3 style={keyHeading}>Claude (Anthropic)</h3>
    <p style={{ marginBottom: '0.5rem' }}><strong>Get a key</strong></p>
    <ol style={keyList}>
      <li>Open the {external('https://platform.claude.com/keys/api-keys', 'Claude Console API keys page')}. The link is also on the Settings card. Anthropic&apos;s {external('https://platform.claude.com/docs/en/get-api-key', 'step-by-step guide')} has screenshots.</li>
      <li>Sign in, or create a Console account. It is separate from claude.ai.</li>
      <li>Add credits under <strong>Billing</strong>. $5 is enough to try it.</li>
      <li>On the API keys page, choose <strong>Create key</strong>. If it asks where your code runs, choose <strong>Somewhere else</strong>.</li>
      <li>Link the key to <strong>yourself</strong> and scope it to <strong>one workspace</strong>, not the whole organization. Use a regular API key, not an Admin key.</li>
      <li>Copy the key. It starts with <code>sk-ant-</code> and is shown only once.</li>
    </ol>

    <h3 style={keyHeading}>ChatGPT (OpenAI)</h3>
    <p style={{ marginBottom: '0.5rem' }}><strong>Get a key</strong></p>
    <ol style={keyList}>
      <li>Open the {external('https://platform.openai.com/api-keys', 'OpenAI Platform API keys page')}. The link is also on the Settings card.</li>
      <li>Sign in, or create a Platform account. It is separate from a ChatGPT Plus or Pro subscription.</li>
      <li>Add credits under <strong>Billing</strong>. $5 is enough to try it.</li>
      <li>Choose <strong>Create new secret key</strong>, give it a name such as Portfolio Tracker, and keep the default project and permissions.</li>
      <li>Copy the key. It starts with <code>sk-</code> (often <code>sk-proj-</code>) and is shown only once.</li>
    </ol>

    <h3 style={keyHeading}>Grok (xAI)</h3>
    <p style={{ marginBottom: '0.5rem' }}><strong>Get a key</strong></p>
    <ol style={keyList}>
      <li>Open the {external('https://console.x.ai', 'xAI Console')}. The link is also on the Settings card.</li>
      <li>Sign in, or create a Console account. It is separate from a Grok or X Premium subscription.</li>
      <li>Add credits under <strong>Billing</strong>. $5 is enough to try it.</li>
      <li>Open <strong>API Keys</strong> and choose <strong>Create API key</strong>. If the form lets you limit which models the key can use, allow Grok 4.3 and Grok 4.7, or leave it unrestricted.</li>
      <li>Copy the key. It starts with <code>xai-</code> and is shown only once.</li>
    </ol>

    <h3 style={keyHeading}>Add the key to the app</h3>
    <ol style={keyList}>
      <li>Open <strong>Settings</strong> and scroll to <strong>Ask Your Portfolio (Claude)</strong>, <strong>(ChatGPT)</strong> or <strong>(Grok)</strong>.</li>
      <li>Paste the key into the key box on that card.</li>
      <li>Optionally choose <strong>Test key</strong>. The app makes one free request to that company to check the key; a green message means it was accepted. Testing does not save it.</li>
      <li>Choose <strong>Save</strong> (for example <strong>Save OpenAI key</strong>). The key is checked again and saved. The box then shows only the start and end of the key.</li>
      <li>Open <strong>Portfolio → Ask Your Portfolio</strong>, pick that tab, then choose a <strong>Model</strong> and an <strong>Effort</strong> and ask a question.</li>
    </ol>
    <ul style={keyList}>
      <li><strong>Replace a key</strong>: paste the new one and save. <strong>Remove</strong> deletes the saved copy and turns that tab off.</li>
      <li><strong>Where keys are kept</strong>: only in this app&apos;s database on this computer. Each key is sent only to its own company, and the app never shows it in full again.</li>
      <li><strong>Keep it private</strong>: treat a key like a password and never paste it into email or chat. If one leaks, delete it in that company&apos;s console and create a new one.</li>
      <li><strong>Control spending</strong>: buying credits in advance caps what you can spend. Turn off automatic reloading in the console&apos;s billing settings if you want a hard limit.</li>
    </ul>

    <h3 style={keyHeading}>If a key does not work</h3>
    <ul style={keyList}>
      <li><strong>&ldquo;That does not look like an … API key&rdquo;</strong>: the text pasted is not a key, or it belongs to another company. Check the start: <code>sk-ant-</code> for Claude, <code>sk-</code> for ChatGPT, <code>xai-</code> for Grok.</li>
      <li><strong>&ldquo;… did not accept this key&rdquo;</strong>: part of the key was cut off when copying, or it was deleted or expired. Create a new key. For Claude, make sure it is not an Admin key.</li>
      <li><strong>&ldquo;… is scoped to the whole organization&rdquo;</strong> (Claude): create a new key scoped to one workspace.</li>
      <li><strong>&ldquo;… has no credits left&rdquo;</strong>: add credits under Billing in that company&apos;s console.</li>
      <li><strong>&ldquo;… not allowed to use the chosen model&rdquo; or &ldquo;does not offer the chosen model&rdquo;</strong>: pick another model on the tab, or check the key&apos;s project, workspace or model limits in the console.</li>
      <li><strong>&ldquo;… is limiting requests&rdquo;</strong>: wait a minute and ask again. New accounts have low limits that rise with use.</li>
      <li><strong>&ldquo;Could not reach …&rdquo;</strong>: check the internet connection, and any firewall or VPN that blocks the app.</li>
      <li><strong>&ldquo;Web search is not available for this API key&rdquo;</strong> (Claude): an admin of the Anthropic organization turned web search off. It can be turned back on under Capabilities in the Claude Console. Otherwise, turn off Search the web.</li>
      <li><strong>&ldquo;… could not search the web with this model or effort level&rdquo;</strong> (ChatGPT, Grok): pick another model or a higher effort level, or turn off Search the web.</li>
    </ul>
  </div>
}

export function TimeMachineHelp() {
  return <div>
    <h2>Portfolio Time Machine</h2>
    <p>Open Portfolio → Performance, choose the <strong>Time machine</strong> tab, and choose a date. The page rebuilds share counts from today by undoing later buys and sells, then prices those shares with the close on that date or the prior session. Later splits are reversed so the share count and price match that day. Allocation, cost basis, recorded distributions, a reconstructed income forecast and concentration are shown for the same date.</p>
    <p>Choose a second date to compare holdings value, income and holdings. Added, removed and resized positions are listed. Cash is shown only for today, because past cash balances are not stored as a daily history. Total-value change is omitted when either date has no cash figure.</p>
    <p>The income forecast uses the last payment recorded on or before the chosen date and the shares held on that payment’s ex-date. A saved calendar forecast is used only when it was captured on or before that date. Missing prices, imported share counts with no earlier trade, and incomplete cost lots are listed under Missing or reconstructed records.</p>
    <HelpScreenshot
      src="./help-screenshots/time-machine/time-machine.png"
      alt="Time machine tab of Performance with the As of and Compare with dates, the selected date's holdings, cash, total, cost basis and income figures, the saved forecast and the income forecast from payments known on that date"
      caption="Privacy Mode hides the tickers and amounts here."
    />
  </div>
}

export function MonthlyReportHelp() {
  return <div>
    <h2>Monthly Portfolio Report</h2>
    <p>Open the report from Portfolio. It starts with the last complete month. Use the arrows or month picker to review earlier periods. This month compares results to date with the full prior month.</p>
    <HelpScreenshot
      src="./help-screenshots/monthly-report/monthly-report.png"
      alt="Monthly Portfolio Report for November 2026: headline figures, the Month in review table against October, Forecast vs. receipts, Options results, and the top contributors and detractors"
      caption="The top of a monthly report. Below these sections come the payout changes and next month's priorities. Amounts, percentages and tickers are hidden with Privacy Mode."
    />
    <p>Opening value is the prior trading month’s last close. A missing boundary value or gaps in imported activity can prevent performance calculations. Worst drawdown uses the available flow-adjusted valuations.</p>
    <p>Recorded income excludes estimates. A forecast saved partway through a month is compared only with payments after it was saved. The projected monthly rate uses the regular payout frequency and shares held at each date. It can change even when no cash arrived that month.</p>
    <p>Save report keeps one snapshot per month and portfolio in local device storage. Replace saved copy overwrites it. Print / PDF opens the print dialog. Choose a PDF destination to keep a separate file.</p>
  </div>
}

export function HoldingsHelp() {
  return (
    <div>
      <h2>Holdings</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Holdings page is the central place to view, add, edit, and delete positions in your portfolio.
        It displays a sortable table with frozen columns (Ticker, Description, Category, Shares) and scrollable
        data columns for prices, gains, dividends, and reinvestment info. You can manage positions in two ways:
        <strong> directly</strong> (setting shares and price manually) or <strong>via transactions</strong>
        (recording BUY/SELL lots that automatically calculate the position).
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/holdings/holdings-page.jpg" alt="Holdings page full view showing table and controls" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Detailed Views and Features</h3>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/holdings/complete-holdings-table.jpg" alt="Holdings table overview" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      {/* ── Table Overview ──────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Table Overview</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Sorting</strong> — Click any column header to sort ascending/descending. An arrow indicates the active sort.</li>
        <li><strong>Frozen columns</strong> — Ticker, Description, Category, and Shares stay visible as you scroll horizontally.</li>
        <li><strong>Totals row</strong> — The footer sums share and dollar columns (Shares, Cost Basis, Value, Gain/Loss, income, dividends, realized G/L). Percentage columns are recomputed from those totals rather than adding the percents: G/L % is total gain ÷ total cost, YOC is estimated annual income ÷ cost, Yield is estimated annual income ÷ current value, and % Acct should total about 100%. Per-share prices (Price Paid, Current, Div/Share) are left blank because summing them is not meaningful.</li>
        <li><strong>Shared Performance Date Range</strong> — The same 1D / 7D / 1M / 3M / 6M / YTD / 1Y / 2Y / 3Y / 5Y–10Y / <em>All Market</em> / <em>Open G/L</em> / Custom control used on Total Return, Gains &amp; Losses, Growth, and the Dashboard. A year range longer than the portfolio&apos;s history is grayed out. Changing it on any of those screens updates the others. <strong>Open G/L</strong> is current open-position cost-basis G/L and matches Holdings; <strong>All Market</strong> is the time-weighted tracker replay from the first recorded trade.</li>
        <li><strong>TR/Und</strong> — Fund total return divided by its underlying&apos;s total return over the Shared Performance Date Range, both with distributions reinvested. Changing the range recomputes it. 100% means the fund matched its underlying. The underlying is the fund&apos;s documented exposure (SOXX for CHPY), not the NAV benchmark box. When the underlying fell or rose less than 2%, the cell shows the gap in points instead of a ratio. If the ETF has not been around long enough for that window, the cell is N/A and the hover explains when its history starts. Blank for stocks, BDCs, mortgage REITs, skipped funds, and Open G/L. Available from Columns. A red <strong>&#9660; Over-distributing</strong> badge under the ratio means the fund paid out more than its total return over the range. Payouts = total return &minus; NAV change (published NAV when verified, otherwise market price), so paying out more than it earned is the same as its NAV ending lower. A small drop counts as break-even: the margin is a rate per year scaled to the range you are viewing (default 3 pts/yr, so 1.5 points on 6M, 3 on 1Y, 15 on 5Y, never below 1 point or one of the fund&apos;s payments, so an ex-dividend drop at either end of a short range does not count). Change it under <strong>Over-distribution threshold</strong> on the Dashboard or in Settings; the Dashboard panel previews which holdings would gain or lose the badge; 1&ndash;5 pts/yr is the accurate range, and 2&ndash;3 suits most income funds. A fund&apos;s NAV falls with its market whatever it pays out, so when the underlying fell and the fund&apos;s own total return kept up with it, a grey <strong>Fell with market</strong> note appears instead; a fund that did worse than its falling market stays red. These margins grow with the square root of the range (1 point over a year, 0.5 over 3M, 2.2 over 5Y), and keeping up also allows 5% of a big market fall. The hover gives the month-by-month count of months the fund paid out and its price still fell, (shown for context; it does not change the badge) and says what the NAV column found: it can disagree, because it asks whether the fund kept less capital than its reference after the same payouts, month after month, not whether it paid out more than it earned.</li>
        <li><strong>Gain/Loss and G/L %</strong> — Follow the shared range. Three different measurements exist, and screens that share a measurement use the same number:
          <ul>
            <li><strong>Portfolio Price Return</strong> (YTD / 1Y / All Totals, Growth Price Return, Total Return cards, Dashboard PrRtn footer, Gains &amp; Losses period cards) — every lot held during the range, including lots already sold.</li>
            <li><strong>Open lots only</strong> (each Holdings row, Total Return table rows and Open lots only footer) — current holdings. Sold lots are left out, so this total can differ from Portfolio Price Return.</li>
            <li><strong>Open Position G/L</strong> (Open G/L) — current value minus the selected cost basis for shares you still hold. With Broker-adjusted basis and the same quote, this is the broker-comparable unrealized G/L.</li>
          </ul>
        </li>
        <li><strong>DRIP checkbox</strong> — Toggle dividend reinvestment directly in the table without opening the edit form. When enabled, all future dividends are automatically reinvested as new shares at the ex-dividend date using historical prices. The Holdings page and Historical Dividend History page will automatically calculate the reinvested shares and show the DRIP status.</li>
        <li><strong>Expand lot details</strong> — Click the small arrow (&#9654;) next to a ticker. <strong>Open lots</strong> shows only shares still held, with per-lot cost basis, market value, G/L $, and G/L %. <strong>Transaction history</strong> retains the complete editable buy, sell, and dividend audit trail. Click a column heading in either view to sort it; click again to reverse the order.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/holdings/drip-setting.jpg" alt="DRIP setting in Holdings table" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <p style={{ fontSize: '0.9rem', color: 'var(--p-aaa)', marginTop: '0.5rem' }}>The DRIP checkbox appears in the Holdings table and can be toggled directly without opening the edit form. When enabled, dividends are automatically reinvested into additional shares using historical prices from the payment date.</p>
      </div>

      {/* ── % Reinvested Card ─────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>% Reinvested Card (Income Summary)</h3>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/holdings/Updated-holdings.jpg" alt="Holdings income summary cards including % Reinvested" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <p style={{ fontSize: '0.9rem', color: 'var(--p-aaa)', marginTop: '0.5rem' }}>
          The income summary above the table now includes a <strong>% Reinvested</strong> card alongside
          Est. Monthly Income, Mo$ Reinvested, and Mo$ Not Reinvested.
        </p>
      </div>

      <p style={{ marginBottom: '0.75rem' }}>
        The Holdings page now shows four income summary cards above the table:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Est. Monthly Income</strong> — total estimated monthly income across all displayed holdings.</li>
        <li><strong>Mo$ Reinvested</strong> — the dollar portion of monthly income being reinvested (DRIP on).</li>
        <li><strong>Mo$ Not Reinvested</strong> — the portion being taken as cash (DRIP off).</li>
        <li><strong style={{ color: 'var(--pos-muted)' }}>% Reinvested</strong> — the income-weighted fraction being reinvested: Mo$ Reinvested ÷ Est. Monthly Income × 100. This updates <strong>live</strong> as you toggle DRIP checkboxes in the table, so you can immediately see the portfolio-level impact of any change.</li>
      </ul>

      <p style={{ marginBottom: '0.75rem' }}>
        <strong>How % Reinvested is calculated.</strong> The percentage is <em>income-weighted</em>, not a
        simple count of how many holdings have DRIP on. A holding with $500/mo income counts far more than
        one with $10/mo. For the Owner portfolio, where a single ticker may be held across multiple
        sub-accounts (some reinvesting, some not), the per-ticker reinvested amount is derived from the
        sub-account DRIP ratios rather than a binary 100%/0% — so the number accurately reflects a partial
        reinvestment mix across accounts. The same metric appears on the Dashboard and seeds the default
        Reinvest % on the Reinvestment Impact page.
      </p>

      <p style={{ marginBottom: '0.75rem' }}>
        <strong>DRIP toggle accuracy.</strong> Toggling the DRIP checkbox on a holding that is only
        partially reinvested (e.g. a ticker held in three accounts where only one reinvests) no longer
        snaps the displayed split to 100%/0%. The toggle flips the flag immediately for responsiveness,
        then silently re-fetches the authoritative split from the backend so the income cards and % Reinvested
        always reflect the true per-account ratio rather than a fabricated all-or-nothing value.
      </p>

      {/* ── Toolbar Buttons ─────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Toolbar Buttons</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Refresh Prices &amp; Divs</strong> - Fetches the latest prices, dividend amounts, ex-div dates, pay dates, and dividend frequency from Yahoo Finance for the currently selected Holdings scope. Individual accounts refresh only themselves; Owner refreshes its included source accounts; Aggregate refreshes its configured member accounts. Refresh requests are coordinated across Dashboard and Holdings, so if one refresh is already running, the next request waits for it instead of starting a second overlapping refresh.</li>
        <li><strong>Latest Refresh Result</strong> - After Refresh Prices &amp; Divs finishes, a temporary result section appears near the top of the Holdings screen. Each account card shows:
          <ul style={{ paddingLeft: '1.25rem', lineHeight: '1.7', marginTop: '0.25rem' }}>
            <li><strong>Month-to-date payable distributions</strong> — total estimated cash from holdings with expected pay dates from the first day of the refresh month through the refresh date.</li>
            <li><strong>Post-refresh accrual estimate</strong> — estimated dividends earned between the previous refresh timestamp and this refresh.</li>
            <li><strong>Holding dividend fields changed</strong> — how many holdings had metadata (dividend/share, ex-date, pay date, frequency, YTD, current-month income) updated.</li>
            <li><strong>Payment history</strong> — how many payment rows were recorded (new), updated (amount changed), or already existed (skipped).</li>
            <li><strong>Distribution ticker chips</strong> — the tickers included in the month-to-date payable total, with their estimated dollar amounts.</li>
          </ul>
        </li>
        <li><strong>DRIP during refresh</strong> - If a holding has DRIP turned on, Refresh Prices &amp; Divs can simulate reinvested dividends from the holding's import/purchase date using Yahoo dividend history and closing prices. When that succeeds, the holding's share count, shares from dividends, cash reinvested, estimated annual income, approximate monthly income, and estimated payment amount can all increase. The simulation starts after the import/purchase date, so newly bought shares are not credited with dividends from before you owned them. This updates the Holdings row only; it does not create BUY transactions or rewrite transaction-lot history.</li>
        <li><strong>Post-Refresh Accrual Estimate</strong> - The accrual cards summarize estimated dividends earned since the previous refresh for each account. If the app can identify pay-date events in that window, the count is labeled as payments since refresh. These cards also appear on page load before you run a new refresh, so you can always see the running accrual.</li>
        <li><strong>Dividend history tracking</strong> - When the refresh finds an expected payment for the current month through the refresh date, it can write an estimated payment row into Dividend History using source <code>refresh_estimate</code>. If a broker dividend import later brings in the actual payment for the same ticker, account, and date, the actual broker row replaces the refresh estimate instead of creating a duplicate. Dividend repair ignores <code>refresh_estimate</code> rows when rebuilding actual payment totals, so estimates do not get counted as imported broker actuals.</li>
        <li><strong>Div Src filter</strong> (dropdown, left of Refresh) — Filters the holdings table by the source of each row's dividend actuals. Options: <em>All</em>, <em>Imported actuals</em> (any broker-sourced payment data — Schwab, Fidelity, E*Trade, Robinhood, Snowball, or generic imports), individual brokers, <em>Snapshot</em> (lifetime totals preserved from a Snowball migration), <em>Yahoo</em> (fallback filled from Yahoo history), <em>Mixed</em> (aggregate rows whose members have different sources), and <em>No source</em> (holdings with no dividend data yet). The selected source is also shown in the new <strong>Div Src</strong> column in the table.</li>
        <li><strong>Dividend repair mode</strong> (dropdown, right of Refresh) — Chooses which data sources the next repair run is allowed to use:
          <ul style={{ paddingLeft: '1.25rem', lineHeight: '1.7', marginTop: '0.25rem' }}>
            <li><em>Imported actuals + Yahoo</em> (default) — Use imported broker dividend payments where available; fall back to Yahoo history for tickers with no imported payments. Dividend dates, pay dates, current amount, and frequency are also refreshed from Yahoo metadata and supported official issuer sites when available. Snowball snapshots are preserved.</li>
            <li><em>Imported actuals only</em> — Use only imported broker payments. Tickers with no imported payments get their dividend fields cleared to "No source". Snowball snapshots are preserved. Refresh-estimated rows are ignored.</li>
            <li><em>Yahoo only</em> — Ignore imported broker payments and rebuild every row from Yahoo history. Dividend metadata can still be improved by supported official issuer sites. Snowball snapshots are <strong>not</strong> preserved in this mode.</li>
          </ul>
        </li>
        <li><strong>Preview Div Repair</strong> — Runs the selected repair mode in dry-run form and opens a preview modal showing, per sub-account, how many holdings would be updated from each source (Schwab / Fidelity / Snowball / E*Trade / Robinhood / Other / Snapshot / Yahoo / No source) plus totals. The Dates/Amounts count shows holdings whose current dividend metadata would be refreshed; Official shows how many of those came from supported issuer sites. Nothing is written until you confirm with <strong>Apply Repair</strong>; a database backup is taken automatically before writes. Closing the modal (Escape, clicking outside, the × button, or Cancel) discards the preview. Switching the active portfolio also clears any in-flight preview so you can't apply it against a different scope by accident.</li>
        <li><strong>DRIP Matrix</strong> — (Owner only) Opens a matrix view showing DRIP on/off status for every ticker across all sub-accounts.
          You can toggle DRIP per ticker per account directly from this modal. Each cell shows a checkbox and the share count
          held in that account. The Owner column shows the aggregate DRIP status and DRIP-eligible share count.
          A stats bar at the top displays <strong>Total Annual Income</strong>, <strong>DRIP Income</strong> (the portion
          being reinvested), and <strong>% Reinvested</strong> — these update live as you toggle checkboxes.
          Use the filter box to search for specific tickers. Click "Sync to Owner" to push changes to the Owner portfolio.
          When only some accounts have DRIP on for a ticker, the Owner uses only those accounts' shares for DRIP reinvestment
          calculations — not the full aggregate share count.</li>
        <li><strong>Sync DRIP from Accounts</strong> — (Owner only) Syncs DRIP flags from sub-accounts to the Owner portfolio.
          DRIP is turned on if <em>any</em> sub-account has it on, and off only if <em>all</em> sub-accounts have it off.
          Also calculates the DRIP-eligible share count for each ticker — if a ticker is held in multiple accounts
          but only some have DRIP enabled, only those accounts' shares count toward DRIP reinvestment in simulations.</li>
        <li><strong>Transaction History</strong> — Every trade across your positions, closed ones included, with a Status column: Open, Closed position, or <strong>No sale on file</strong>. That last status means shares were bought and never sold in the ledger, yet the account no longer holds them, so they show up in neither Holdings nor realized gains (for example after a closed position&apos;s history was deleted and only the older buys were re-imported). A banner names each one with a button to add the missing sale; adding it, or re-importing the broker file that has it, clears the flag. Leftover fractions under 0.01 share from rounded DRIP buys still count as closed.</li>
        <li><strong>+ Add Holding</strong> — Opens the Add/Edit form to create a new position directly (no transaction). Use this when you want to manually enter shares, price, and dividend information without recording individual BUY/SELL lots.</li>
        <li><strong>+ Add/Edit via Transaction</strong> — Opens the Transaction modal to add a brand-new ticker by recording a BUY transaction. Use this when you want the system to track your cost basis and transaction history for future capital gains calculations and lot tracking.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/holdings/add-holding.jpg" alt="Add Holding form" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <p style={{ fontSize: '0.9rem', color: 'var(--p-aaa)', marginTop: '0.5rem' }}>The Add Holding form allows you to quickly create a new position by entering the ticker, company name, category, number of shares, current price, and dividend information directly. This creates a "direct" position without transaction-lot tracking.</p>
      </div>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/holdings/add-transaction.jpg" alt="Add Transaction form" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <p style={{ fontSize: '0.9rem', color: 'var(--p-aaa)', marginTop: '0.5rem' }}>The Add Transaction form records a BUY transaction, establishing cost basis and creating a transaction lot that can later be sold (SELL) for capital gains tracking. This method provides full transaction history and lot-level cost tracking.</p>
      </div>

      {/* ── Record the opening lot ──────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>
        &quot;Record the opening lot&quot; — shares your history does not account for
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Open a ticker&apos;s <strong>Transactions</strong> and you may see an amber panel saying a
        number of shares here are not accounted for by any transaction, with a
        <strong> Record the opening lot</strong> button. This is what it means and what the button
        does.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Why the gap exists</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Two records describe the same position and they can disagree. A <strong>Positions</strong>
        import sets the share count your broker reports. A <strong>Transactions</strong> import
        supplies the buys and sells. Broker exports are usually bounded — two years, or since you
        opened online access — so the purchase that started a long-held position often is not in
        the file. Replay those transactions from zero and you end up owning fewer shares than the
        broker says, sometimes a negative number.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The performance screens already cope with this. They work backward from the saved share
        count and assume an opening lot big enough to make the arithmetic land on it, dated the day
        before the first transaction on record. That assumption is invisible, carries no purchase
        price, and is why Total Return places an orange warning on Start Value: part of the value
        depends on shares inferred from the saved holding rather than a visible transaction. The
        warning means the ledger is incomplete; it does <strong>not</strong> by itself mean the displayed
        Start Value is too high or otherwise wrong.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>What the button does</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        It writes that assumption into your ledger as an ordinary <strong>BUY</strong>, so the thing
        the app was quietly assuming becomes a row you can see, sort, edit, and delete. Specifically:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Shares</strong> — exactly the shortfall: your saved quantity minus what the buys
          and sells net to. Afterwards the ledger arrives at the share count your broker reports.
        </li>
        <li>
          <strong>Date</strong> — the day before the earliest transaction on record, the same date
          the performance replay was already assuming. It does not claim to be the real purchase
          date; it is the latest date the shares must already have existed.
        </li>
        <li>
          <strong>Price</strong> — that day&apos;s closing price, looked up from market history.
          <strong> This is an estimate, not a broker figure.</strong> The panel says so before you
          click, and the note on the created row repeats it.
        </li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>What changes, and what does not</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Your share count does not move.</strong> The lot is sized to match the quantity
          already on record, so the position is unchanged after the rollup.</li>
        <li><strong>Your broker cost basis is left alone.</strong> The basis the Positions import
          supplied is preserved rather than replaced by one derived from the estimated price.</li>
        <li><strong>Realized gains can change, and that is the point.</strong> Sales that had no
          purchase to draw from were reporting no gain, or their whole proceeds as profit. Once the
          opening lot exists they have lots to consume and recalculate correctly.</li>
        <li><strong>The warning clears.</strong> Nothing is being inferred any more, so the amber ⚠
          on Total Return&apos;s Start Value disappears for that ticker. The Start Value can remain the
          same because the replay was already pricing those inferred shares.</li>
      </ul>

      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        <strong>What the repair guarantees — and what it cannot:</strong> it guarantees only that the
        completed BUY/SELL ledger nets to the saved share count. It cannot prove that the saved count,
        every transaction, the estimated opening date or purchase price, the range&apos;s Start Price, or
        the resulting Start Value is correct. <strong>Start Price</strong> is the market observation at
        the range boundary; the estimated price written on the opening BUY is a separate cost-basis
        input and does not replace Start Price. A recent Start Value can nevertheless be reconstructed
        without the entire lifetime history when the current share count and every buy, sell, transfer,
        and split from the selected start through today are complete. If the gap came from a duplicate
        sale or another missing transaction, correct that row instead of recording an opening lot.
      </div>

      <p style={{ marginBottom: '0.75rem' }}>
        From Owner or an Aggregate, the button identifies the underlying account but will not write.
        Select that account first. After a successful repair, the confirmation shows the estimated
        opening-lot price and transaction-derived average cost before and after. A repair opened from
        Total Return then returns to Total Return.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Correcting it later</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The created row is a normal transaction with <strong>Edit</strong> and <strong>Del</strong>
        beside it. If you find the real confirmation — an old statement, a different export — edit
        the date, share count, and price to match and everything downstream recalculates. If you
        decide you did not want it, delete it and you are back where you started. The row&apos;s note
        begins <em>[Estimated opening lot]</em> so it is always identifiable as the app&apos;s figure
        rather than your broker&apos;s.
      </p>

      <div className="alert alert-info" style={{ marginBottom: '1.25rem' }}>
        <strong>When the button does not appear:</strong> if the buys and sells already account for
        every share, there is nothing to record. There is also a case where the open-lot cut-off
        hides purchases from a prior cycle, so the performance replay invents shares even though
        the full ledger already balances. Recording a lot there would add shares that already
        exist, so the panel stays hidden and Total Return does not flag Start Value — the warning
        is only shown when recording the lot would actually close the gap.
      </div>

      {/* ── Maintenance Actions in Detail ───────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Maintenance Actions in Detail</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The four maintenance buttons in the toolbar (<strong>Refresh Prices &amp; Divs</strong>,
        <strong> Preview Div Repair</strong>, <strong>DRIP Matrix</strong>, and
        <strong> Sync DRIP from Accounts</strong>) handle different jobs. Use the right one for the right
        problem — they overlap in places but are <em>not</em> interchangeable.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1rem', marginBottom: '0.4rem' }}>Refresh Prices &amp; Divs</h4>
      <p style={{ marginBottom: '0.5rem' }}>
        <strong>What it does.</strong> Calls Yahoo Finance for every ticker currently held in the active
        portfolio scope and updates the holdings table with the latest:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.7', marginBottom: '0.5rem' }}>
        <li><em>Current price</em> — used to recompute Current Value, Gain/Loss, and any yield/coverage metric.</li>
        <li><em>Dividend per share, frequency, ex-div date, pay date</em> — refreshes the forward-looking distribution metadata used by Estimated Annual Income, Approx Monthly Income, and the Dividend Calendar.</li>
        <li><em>DRIP share growth</em> — for holdings with DRIP turned on, refresh uses dividend history and close prices to estimate reinvested shares since the import/purchase date. If new DRIP shares are found, the holding's share count and income estimates are recalculated from the larger share balance. The replay starts after the import/purchase date, so a holding bought after an ex-dividend date is not credited with that already-missed distribution. This affects the Holdings row and payment estimates, but does not add transaction-lot records.</li>
        <li><em>Accrued income since last refresh</em> — the gap between the previous refresh timestamp and now is used to estimate dividends earned per holding, surfaced in the Latest Refresh Result and Post-Refresh Accrual Estimate cards.</li>
        <li><em>Estimated payment rows on payable distributions</em> — if a holding's expected pay date falls from the start of the current month through the refresh date, an estimate row is written into Dividend History with source <code>refresh_estimate</code>. The holding must also have been owned before the ex-dividend date; if the purchase date is on or after the ex-date, no payment row is created and any stale refresh estimate for that missed payment is removed. A later broker import for the same ticker/account/date overwrites an eligible estimate with the actual payment, so estimates never double-count.</li>
      </ul>
      <p style={{ marginBottom: '0.5rem' }}>
        <strong>Scope.</strong> A single profile refreshes only itself. Owner refreshes its included source
        accounts. Aggregate refreshes its configured member accounts. Owner-level fields are then
        recomputed from those sources.
      </p>
      <p style={{ marginBottom: '0.5rem' }}>
        <strong>When to use.</strong>
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.7', marginBottom: '0.75rem' }}>
        <li>Routinely — at least once a day or whenever you want current prices, gains, and yields.</li>
        <li>After market close, to capture payable distributions through the refresh date as estimated payment rows.</li>
        <li>Before running Technical Readings, NAV Erosion screens, or rebalancing — these depend on fresh prices and yields.</li>
        <li>Before exporting reports or showing portfolio numbers to someone else.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        <strong>What it does <em>not</em> do.</strong> It does not rewrite historical broker dividend payments,
        and it does not change DRIP flags or share counts. For those, use Preview Div Repair or
        Sync DRIP / DRIP Matrix.
      </p>

      <div className="alert alert-info" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>Ex-date eligibility:</strong> For current dividend fields and refresh-created payment estimates,
        the app checks purchase date against ex-dividend date. If you bought a fund after the ex-date but before
        the pay date, the row can still show forward monthly/annual income for future payments, but the missed
        payment is not counted as received, reinvested, YTD income, or DRIP shares.
      </div>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/holdings/refresh-data.jpg" alt="Refresh Prices and Dividends" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <p style={{ fontSize: '0.9rem', color: 'var(--p-aaa)', marginTop: '0.5rem' }}>The "Refresh Prices & Divs" button fetches the latest market data from Yahoo Finance for all holdings. The Latest Refresh Result section shows a summary of what was updated: current prices, dividend amounts, DRIP shares, accrued income since the last refresh, and estimated upcoming payment rows added to your dividend history.</p>
      </div>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1rem', marginBottom: '0.4rem' }}>Preview Div Repair</h4>
      <p style={{ marginBottom: '0.5rem' }}>
        <strong>What it does.</strong> Runs the dividend-repair engine in <em>dry-run</em> mode using the
        repair mode you've selected in the dropdown next to it. It rebuilds each holding's dividend
        snapshot fields (current div/share, frequency, ex/pay dates, YTD distributions, total dividends
        received, source label) from the chosen authoritative sources, then opens a modal showing exactly
        what would change before anything is written.
      </p>
      <p style={{ marginBottom: '0.5rem' }}>
        <strong>Repair modes</strong> determine which sources are allowed:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.7', marginBottom: '0.5rem' }}>
        <li><em>Imported actuals + Yahoo</em> (default) — Use broker-imported payments where available; fall back to Yahoo history for tickers with no imported payments. Snowball snapshots are preserved. Refresh estimates are ignored.</li>
        <li><em>Imported actuals only</em> — Strictly use broker payments. Tickers with no imported payments are cleared to "No source". Snowball snapshots preserved.</li>
        <li><em>Yahoo only</em> — Ignore all broker payments and rebuild every row from Yahoo. Snowball snapshots are <strong>not</strong> preserved in this mode.</li>
      </ul>
      <p style={{ marginBottom: '0.5rem' }}>
        The preview modal shows, per sub-account, how many holdings would be updated from each source
        (Schwab / Fidelity / Snowball / E*Trade / Robinhood / Other / Snapshot / Yahoo / No source), plus
        how many would have their dates/amounts metadata refreshed and how many came from supported
        official issuer sites. Nothing is written until you click <strong>Apply Repair</strong>; an
        automatic database backup is taken before the write. Closing the modal (Escape, ×, Cancel, or
        clicking outside) discards the preview, and switching the active portfolio also clears it so you
        can't apply a preview against the wrong scope.
      </p>
      <p style={{ marginBottom: '0.5rem' }}>
        <strong>When to use.</strong>
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.7', marginBottom: '0.5rem' }}>
        <li>Right after a broker dividend-history import (Schwab, Fidelity, E*Trade, Robinhood) so historical totals reflect the imported payments instead of stale estimates or Yahoo guesses.</li>
        <li>When YTD Divs, Total Divs Received, or "Paid For Itself" look wrong on one or more tickers.</li>
        <li>When the <strong>Div Src</strong> column shows "No source", "Mixed", or "Yahoo" for a ticker you know you have broker actuals for.</li>
        <li>After migrating from Snowball, to merge Snowball lifetime snapshots with subsequent broker imports without losing the historical baseline.</li>
        <li>Periodically (monthly is reasonable) to keep dividend frequency, ex/pay dates, and current div/share aligned with each issuer's latest declarations.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Always preview first.</strong> Apply Repair rewrites dividend snapshot fields and Dividend
        History — review the per-account counts in the preview to confirm the source mix matches your
        expectations, then apply. The pre-repair backup lets you restore from the Import page if the
        result is not what you wanted.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1rem', marginBottom: '0.4rem' }}>DRIP Matrix (Owner only)</h4>
      <p style={{ marginBottom: '0.5rem' }}>
        <strong>What it does.</strong> Opens a per-ticker × per-account grid of DRIP checkboxes covering
        every holding across every sub-account that's included in Owner. Each cell shows the share count
        held in that account next to its DRIP toggle, so you can see <em>which</em> shares are reinvesting
        and which are not. The Owner column on the right shows the aggregate DRIP status and the
        DRIP-eligible share count derived from the sub-accounts.
      </p>
      <p style={{ marginBottom: '0.5rem' }}>
        A live stats bar at the top shows <strong>Total Annual Income</strong>,
        <strong> DRIP Income</strong> (the dollar portion of distributions being reinvested), and
        <strong> % Reinvested</strong>. These update as you toggle checkboxes so you can see the
        income-reinvestment impact of any change before committing.
      </p>
      <p style={{ marginBottom: '0.5rem' }}>
        Each toggle writes immediately to the underlying sub-account's <code>reinvest</code> flag. Boxes also update
        on their own from the newest evidence (a broker positions file or whether the latest payment was reinvested);
        hover a box to see which. The Owner column notes how many accounts reinvest, e.g. <em>2/5 accounts</em>.
        Click <strong>Sync to Owner</strong> inside the modal (or use the toolbar's
        <strong> Sync DRIP from Accounts</strong> button afterwards) to propagate those changes into
        Owner's <code>reinvest</code> flags and partial DRIP-eligible share counts.
      </p>
      <p style={{ marginBottom: '0.5rem' }}>
        <strong>When to use.</strong>
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.7', marginBottom: '0.5rem' }}>
        <li>When you want to see, in one view, exactly which accounts are reinvesting which tickers — useful before running Income Simulation, Income Growth, or Technical Readings.</li>
        <li>When changing DRIP at your broker — mirror the change here account-by-account so simulations match real-world cash flow.</li>
        <li>When a ticker is held in several accounts and only some have DRIP on, and you want simulations to reinvest only the DRIP-eligible share count instead of the full aggregate.</li>
        <li>To audit DRIP coverage — the % Reinvested stat tells you what fraction of total annual income is actually being compounded.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Filter box</strong> narrows the grid to a single ticker or partial symbol — useful in
        portfolios with many holdings.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1rem', marginBottom: '0.4rem' }}>Sync DRIP from Accounts (Owner only)</h4>
      <p style={{ marginBottom: '0.5rem' }}>
        <strong>What it does.</strong> Recomputes Owner's per-ticker DRIP flags and DRIP-eligible share
        counts from the current state of the included sub-accounts, using these rules:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.7', marginBottom: '0.5rem' }}>
        <li>Owner's <code>reinvest</code> is set to <strong>Y</strong> if <em>any</em> sub-account has DRIP on for that ticker, and <strong>N</strong> only if <em>all</em> sub-accounts have it off.</li>
        <li>If <em>all</em> accounts holding the ticker have DRIP on, Owner's DRIP-eligible share count is left blank and simulations use the full aggregate share count.</li>
        <li>If <em>only some</em> accounts have DRIP on, Owner stores the partial DRIP-eligible share count (sum of shares from the DRIP-on accounts only), and simulations reinvest only that subset.</li>
      </ul>
      <p style={{ marginBottom: '0.5rem' }}>
        After the sync, Owner's holdings and dividend tables are repopulated so downstream calculations
        pick up the new flags immediately.
      </p>
      <p style={{ marginBottom: '0.5rem' }}>
        <strong>When to use.</strong>
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.7', marginBottom: '0.5rem' }}>
        <li>After importing a broker positions file that came in with its own DRIP flags — push those into Owner so aggregate views and simulations reflect them.</li>
        <li>After toggling DRIP on individual sub-accounts (via the row checkbox or the DRIP Matrix) when you didn't already click "Sync to Owner" inside the matrix modal.</li>
        <li>When Owner's DRIP column or income simulations look out of step with what your broker statements show — this is the cheapest way to reconcile.</li>
        <li>Before running Owner-level Income Sim or Income Growth scenarios where DRIP behavior materially affects the projection.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Difference vs. DRIP Matrix.</strong> The DRIP Matrix is the editor — it lets you change
        DRIP per ticker per account. Sync DRIP from Accounts is the propagator — it doesn't change any
        sub-account, it only rolls the current sub-account state up into Owner. Use the matrix to make
        changes; use Sync (or the matrix's "Sync to Owner" button) to publish them to Owner.
      </p>

      {/* ── Row Actions ─────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Row Action Buttons</h3>
      <p style={{ marginBottom: '0.5rem' }}>Each row in the table has three action buttons:</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Edit</strong> — Opens the Add/Edit form pre-filled with the holding's current data.</li>
        <li><strong>Txn</strong> — Opens the Transaction modal for that ticker, showing existing lots and a form to add more.</li>
        <li><strong>Del</strong> — Deletes the holding (with confirmation dialog). This removes the holding and all its transactions.</li>
      </ul>

      {/* ── Adding a Holding (Direct) ──────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Adding a Holding (Direct — No Transaction)</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Use this method when you just want to record a position without tracking individual purchase lots.
      </p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li><strong>Click "+ Add Holding"</strong> in the toolbar.</li>
        <li>
          <strong>Enter the Ticker</strong> symbol and either press Tab or click "Lookup".
          The app calls Yahoo Finance to auto-fill Description, Current Price, Dividend/Share, Frequency, and Ex-Div Date.
        </li>
        <li>
          <strong>Fill in the Position section:</strong>
          <ul style={{ paddingLeft: '1.5rem', marginTop: '0.25rem' }}>
            <li><em>Shares</em> (required) — total number of shares.</li>
            <li><em>Price Paid</em> — your average cost per share.</li>
            <li><em>Current Price</em> — auto-filled from lookup, or override manually.</li>
            <li><em>Purchase Date</em> — when the position was opened (used as the DRIP simulation start date).</li>
          </ul>
        </li>
        <li>
          <strong>Review Dividend Info:</strong> Div/Share, Frequency, DRIP toggle, Ex-Div Date, and Pay Date
          are pre-filled from the lookup. Adjust as needed.
        </li>
        <li>
          <strong>Optionally fill Dividend Tracking fields:</strong> Dividends Paid, YTD Divs, Total Divs Received.
          "Paid For Itself" is auto-calculated (Total Divs Received / Purchase Value).
        </li>
        <li>
          <strong>Select a Category</strong> from the dropdown (categories are managed on the Categories page).
        </li>
        <li><strong>Click "Add"</strong> to save. The holding appears in the table immediately.</li>
      </ol>

      {/* ── Adding via Transaction ─────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Adding a Holding via Transaction</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Use this method when you want to track individual purchase lots. The position (shares, price paid, cost basis)
        is calculated automatically from the sum of your transaction lots.
      </p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li><strong>Click "+ Add/Edit via Transaction"</strong> in the toolbar.</li>
        <li>
          <strong>Enter the Ticker</strong> and click "Lookup" (or tab out). The app fetches market data and pre-fills
          Description, Price Per Share, Dividend info, etc.
        </li>
        <li>
          <strong>Select a Category</strong> from the dropdown.
        </li>
        <li>
          <strong>Fill in the transaction details:</strong>
          <ul style={{ paddingLeft: '1.5rem', marginTop: '0.25rem' }}>
            <li><em>Date</em> — the transaction date.</li>
            <li><em>Shares</em> (required) — number of shares bought.</li>
            <li><em>Price Per Share</em> — price paid per share for this lot.</li>
            <li><em>Fees</em> — any transaction fees (defaults to 0).</li>
            <li><em>Notes</em> — optional notes for this lot.</li>
          </ul>
        </li>
        <li>
          <strong>Click "Add Transaction"</strong>. The ticker is created with the position calculated from this lot.
          A success message confirms the action.
        </li>
        <li>
          You can <strong>add more lots</strong> immediately by filling in the form again and clicking "Add Transaction" —
          the position updates cumulatively.
        </li>
        <li><strong>Click "Close"</strong> when done.</li>
      </ol>

      <div className="alert alert-info" style={{ marginTop: '1rem', marginBottom: '1.5rem' }}>
        <strong>Transaction-managed positions:</strong> Once a ticker has transactions, the Shares, Price Paid, and Purchase Date
        fields in the Edit form become read-only (grayed out). You must use the Txn modal to change the position. This prevents
        the manual values from going out of sync with the transaction history.
      </div>

      {/* ── Editing a Holding ──────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Editing a Holding</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Click the "Edit" button in the row's Actions column to open the edit form.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The form opens pre-filled with all current values. The Ticker field is locked (you cannot rename a ticker — delete and re-add instead).
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>One-time distribution</strong> — tick this for a payout that will not repeat, such as a large year-end
        capital-gain distribution. Without it, a fund whose only payment on record is one big payout reads as an annual
        payer, and that payout is projected forward as a huge yield. When ticked, the payment stays in income received
        but is left out of every forward estimate: annual and monthly income, yields, Dividend Analysis, the Dashboard,
        projections and the dividend calendar. The flag applies to every account holding the fund, and the table marks
        its Div/Share with a <strong>1×</strong> badge. A newly declared payment still shows on the calendar.
      </p>
      <div className="alert alert-info" style={{ marginTop: '1rem', marginBottom: '1.5rem' }}>
        Clicking the ticker name (blue link) in the table instead opens the Security Research sheet for that
        ticker — a quick lookup of NAV trend, distribution coverage, checklist score, and closure risk. It doesn't
        edit the holding.
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>Without Transactions</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        All fields are editable. Change shares, price paid, dividends, category, or any other field and click "Update".
        Calculated fields (Cost Basis, Gain/Loss, Est. Annual Dividend, Paid For Itself) update automatically.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/holdings/edit-holding-simple.jpg" alt="Edit holding without transactions" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <p style={{ fontSize: '0.9rem', color: 'var(--p-aaa)', marginTop: '0.5rem' }}>When editing a "direct" holding (one without transaction lots), all fields are editable. You can update shares, price paid, dividend information, category, and DRIP status directly. Calculated fields like Cost Basis and Gain/Loss update automatically.</p>
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>With Transactions</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        If the ticker has transaction lots, the Position fields (Shares, Price Paid, Purchase Date) are grayed out
        and show a blue info banner: <em>"Shares, Price Paid, and Purchase Date are managed by transactions.
        Use the Txn button to add or edit lots."</em> All other fields (Dividend info, Category, DRIP, tracking fields) remain editable.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/holdings/edit-holding-with-lots.jpg" alt="Edit holding with transactions" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <p style={{ fontSize: '0.9rem', color: 'var(--p-aaa)', marginTop: '0.5rem' }}>When editing a holding with transaction lots, the Position fields (Shares, Price Paid, Purchase Date) are locked and grayed out because they are calculated from your transaction history. You can still edit dividend information, category, and DRIP status. Use the "Txn" button to modify the transaction lots themselves.</p>
      </div>

      {/* ── Managing Transactions ──────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Managing Transactions on an Existing Holding</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Click the "Txn" button on any row to open the Transaction modal for that ticker.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Viewing Existing Lots</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The top of the modal shows a table of all recorded transactions: Type (BUY/SELL), Date, Shares, Price,
        Fees, Cost/Proceeds, Realized G/L, and Notes.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Adding a BUY Transaction</h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Ensure "BUY" is selected (green button at the top of the form).</li>
        <li>Enter Date, Shares (required), Price Per Share, Fees, and Notes.</li>
        <li>Click "Add via Transaction". The position recalculates (total shares increase, weighted average price updates).</li>
      </ol>

      <h4 style={{ marginTop: '0.75rem', marginBottom: '0.4rem' }}>Adding a SELL Transaction</h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Click "SELL" (red button) to switch the form to sell mode.</li>
        <li>Enter Shares Sold (required), Price Per Share, Fees, and Notes.</li>
        <li>Leave the lot mode on <strong>FIFO</strong> to let the app consume your oldest open buy lots automatically, or switch to <strong>Specific Lots</strong> to choose exactly which buy lots are being sold. Each lot row has an <strong>All</strong> checkbox that fills in that lot&apos;s full remaining shares; unticking it puts back what you typed before. Shares Sold adds up the lots you pick.</li>
        <li>Click "Add via Transaction". The position recalculates (shares decrease). A realized gain/loss is calculated using the selected lot allocation, or FIFO if no specific lots are chosen.</li>
      </ol>

      <h4 style={{ marginTop: '0.75rem', marginBottom: '0.4rem' }}>Editing a Transaction</h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Click "Edit" on any transaction row in the table.</li>
        <li>The form populates with that transaction's data. The heading changes to "EDIT TRANSACTION".</li>
        <li>Make your changes and click "Edit via Transaction".</li>
        <li>Click "Cancel Edit" if you want to discard changes and return to add mode.</li>
      </ol>

      <h4 style={{ marginTop: '0.75rem', marginBottom: '0.4rem' }}>Deleting a Transaction</h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Click "Del" on the transaction row.</li>
        <li>The transaction is removed and the position recalculates immediately.</li>
      </ol>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Manage Transactions Without Leaving the Holdings Table</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The expanded transaction panel is the quickest way to maintain a holding&apos;s ledger. Click the small
        triangle beside its ticker, then work directly in the panel that opens below the holding. This is the
        same transaction history used to calculate the holding&apos;s shares, average cost, open lots, and realized gain/loss.
      </p>

      <HelpScreenshot
        src="./help-screenshots/holdings/transaction-table-actions.png"
        alt="Expanded BLOX transaction table highlighting the Edit and Delete buttons, the same-day order arrows, and the collapsible transaction-table help"
        caption="Expanded transaction table: Edit and Delete are at the left of each row; the numbered ↑ and ↓ controls change the order of eligible same-day trades."
      />

      <h4 style={{ marginBottom: '0.4rem' }}>Add a transaction from the expanded panel</h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Expand the ticker and click <strong>+ Add Transaction</strong> at the upper right of the panel.</li>
        <li>Choose the account that owns the holding, then choose <strong>Buy / Sell</strong> or <strong>Dividend payment</strong>.</li>
        <li>For a buy or sell, enter the date, shares, price per share, fees, and optional notes. A sell can use FIFO or specific open lots.</li>
        <li>Save the entry. The expanded table refreshes and the Holding row recalculates automatically.</li>
      </ol>
      <p style={{ marginBottom: '0.75rem' }}>
        A cash dividend and a reinvestment are separate events: record the cash as a dividend payment, then record the
        reinvested shares as a BUY when you need the lot in the ledger.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Change or remove a transaction</h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Click <strong>Edit</strong> in the row&apos;s Actions column to open that exact transaction in the editor.</li>
        <li>Change the date, shares, price, fees, notes, transaction type, or sell-lot allocation as needed, then save. The ledger and calculated position refresh.</li>
        <li>Click <strong>Delete</strong> only when the ledger event should be removed. This deletes the selected transaction, not the entire holding.</li>
      </ol>

      <h4 style={{ marginBottom: '0.4rem' }}>Move a same-day trade into broker execution order</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        When two or more BUY or SELL events have the <strong>same account and date</strong>, their row shows a number
        and <strong>↑</strong>/<strong>↓</strong> buttons in <strong>Same-day Order</strong>. Use the arrows to match the
        order on the broker confirmation. Each move immediately reruns FIFO matching and cost-basis calculations.
        The first row cannot move earlier and the last row cannot move later. <strong>Only trade</strong> means there is
        nothing else on that date to reorder; <strong>N/A</strong> means the row is a dividend payment, which does not
        change FIFO order. To move a trade to a different date, use <strong>Edit</strong> and change its Date rather than the arrows.
      </p>

      {/* ── Deleting a Holding ─────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Deleting a Holding</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Click the "Del" button on the holding's row.</li>
        <li>A confirmation dialog appears: "Delete TICKER?"</li>
        <li>Click OK to confirm. The holding and all its transactions are permanently removed.</li>
      </ol>

      <div className="alert alert-info" style={{ marginTop: '1rem', marginBottom: '1.5rem' }}>
        <strong>Aggregate view:</strong> When viewing the aggregate portfolio, edits apply to the portfolio that holds
        the largest position for each ticker. The page displays a banner reminding you of this behavior.
      </div>

      {/* ── Inline Expand ──────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Viewing Transaction Lots Inline</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        You don't need to open the Txn modal just to <em>view</em> lots. Click the small triangle (&#9654;) to the left
        of any ticker to expand an inline sub-table showing all transaction lots for that holding — including Type,
        Date, Shares, Price, Fees, Cost/Proceeds, Unrealized G/L, Realized G/L, and Notes.
        Click the triangle again (&#9660;) to collapse.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        If a ticker was loaded by a positions import but does not yet have matching transaction lots recorded,
        the inline area shows a message that no transaction lots are recorded yet. History-only imports for other
        tickers do not appear under unrelated holdings.
      </p>

      {/* ── DRIP Simulation ────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>How the DRIP Flag Works</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Setting DRIP to <strong>Y</strong> on a holding does <em>not</em> automatically add shares in real
        time. Instead, every time you run <strong>Refresh Prices &amp; Divs</strong>, the app runs a
        simulation that estimates how many shares your dividends would have purchased since your last broker
        import. This keeps the share count and income projections accurate between imports without requiring
        you to log every DRIP lot manually.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1rem', marginBottom: '0.4rem' }}>What the simulation does</h4>
      <p style={{ marginBottom: '0.5rem' }}>
        Starting from your <strong>base quantity</strong> (the share count as of your last broker import)
        and <strong>import date</strong>, the simulation walks forward through every dividend-per-share
        event in Yahoo Finance history up to today:
      </p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2', marginBottom: '0.75rem' }}>
        <li>Calculates the gross dividend for the current running share count at that date.</li>
        <li>Divides by the closing price on that date to compute new shares purchased.</li>
        <li>Adds those shares to the running count — so later dividends are paid on the larger balance (compounding).</li>
      </ol>
      <p style={{ marginBottom: '0.75rem' }}>
        After the simulation, the app updates these fields on the holding:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Shares</strong> — base quantity plus all simulated DRIP shares earned since import.</li>
        <li><strong>Shares Bought From Dividend</strong> — total DRIP shares earned in the simulation window.</li>
        <li><strong>Total Cash Reinvested</strong> — dollar value of dividends converted into shares.</li>
        <li><strong>YTD Divs / Current Month Income</strong> — computed from actual per-share dividend events × running share count, so they compound correctly with DRIP shares. Once an account&apos;s payments have been imported, <strong>YTD Divs</strong> instead adds up the payments recorded this year, under every ticker the fund has had, plus the refresh&apos;s estimates of payments made since the last import. An estimate of a payment that is already recorded is not counted twice.</li>
        <li><strong>Estimated Annual Income</strong> — recalculated from the DRIP-adjusted share count, so income projections grow as shares accumulate.</li>
      </ul>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1rem', marginBottom: '0.4rem' }}>Why the simulated count will drift from your broker</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The simulation uses Yahoo Finance dividend history and closing prices — not your broker's actual
        reinvestment records. Brokers sometimes use NAV or a slightly different price for DRIP purchases,
        apply fractional-share rounding differently, or execute reinvestment on a different date.
        Over time these small differences accumulate, and the simulated share count will diverge from what
        your brokerage statement shows.
      </p>

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1rem', marginBottom: '0.4rem' }}>Keeping it accurate</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Re-import broker positions periodically.</strong> A positions import sets <code>base_quantity</code>
            to your real broker share count and resets <code>import_date</code> to today. The simulation
            then restarts clean from your actual balance, eliminating accumulated drift.</li>
        <li><strong>Monthly is usually enough.</strong> For most dividend frequencies the simulation
            stays close between imports; weekly payers or high-compounding portfolios may drift a little
            more quickly and benefit from more frequent position imports.</li>
        <li><strong>Turning DRIP off</strong> immediately clears the simulated DRIP shares and reverts
            the share count back to <code>base_quantity</code> on the next refresh.</li>
      </ul>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1.5rem' }}>
        <strong>Tax lots:</strong> The DRIP simulation does not create BUY transaction records. If you
        need individual DRIP lots for cost-basis tracking or the Annual Tax Report, import your broker's
        transaction history — each DRIP reinvestment will appear as a BUY lot with the correct date and price.
      </div>
    </div>
  )
}

export function ReinvestmentImpactHelp() {
  const heading = { color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }
  const subheading = { color: 'var(--accent-2)', marginTop: '1rem', marginBottom: '0.4rem' }
  const list = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }
  return (
    <div>
      <h2>Reinvestment Impact</h2>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Reinvestment Impact</strong> shows how reinvesting distributions (DRIP) has grown your income, and
        how it could keep compounding. It has three tabs. <strong>Historical</strong> uses your recorded payments.
        <strong> Projection</strong> simulates future income. <strong>Price Impact</strong> tests what a sudden price
        drop or rally does to income. Income figures use the same estimate as the Dashboard, so the two screens agree.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Every tile, chart and table has an <strong>ⓘ</strong>. Hover it for the exact definition.
      </p>

      <h3 style={heading}>Choosing what to analyze</h3>
      <ul style={list}>
        <li><strong>Use a Portfolio Builder model</strong> - run every tab on a model from Portfolio Builder (from any
          account) instead of the selected portfolio. See <em>Using a Builder model</em> below.</li>
        <li><strong>Scope</strong> - the whole portfolio, or one ticker. A ticker you have sold can still be the scope
          when you pick it from a table; it shows as <em>closed</em>.</li>
        <li><strong>Categories</strong> - limit the page to one or more categories or sub-categories. Hidden while a
          single ticker is in scope.</li>
        <li><strong>Scoped to</strong> - the chip at the top right names the current scope. Select
          <strong> ✕ Whole Portfolio</strong> to clear the ticker and category filters.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        The bar under the controls shows the scope&apos;s <strong>DRIP setting</strong>: the share of estimated income
        set to reinvest, split into monthly DRIP and cash dollars, plus the estimated annual income. For a fund held in
        several accounts it adds how many accounts have DRIP on. <strong>Last 3 full mo actual</strong> is what was
        really reinvested over the last three completed months.
      </p>

      <h3 style={heading}>Historical tab</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Pairs each recorded payment with the <strong>[DRIP]</strong> purchase it paid for, so it can tell reinvested
        income from cash. A [DRIP] purchase with no matching payment row (from before your payment history was
        imported) still counts as a distribution.
      </p>
      <ul style={list}>
        <li><strong>Granularity</strong> - Annual, Monthly or Weekly bars.</li>
        <li><strong>Window</strong> - how far back to look. Annual offers 5, 10 or 20 years; Monthly 2, 3, 5 or 10
          years; Weekly 3, 6, 12 or 24 months.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/reinvestment-impact/historical.png"
        alt="Reinvestment Impact Historical tab with the DRIP setting bar, controls, five summary tiles and the Distributions Over Time chart"
        caption="Historical tab for the whole portfolio: the DRIP setting bar, the summary tiles, and Distributions Over Time with the 0% DRIP line and the running total. Dollar amounts and share counts are blurred."
      />

      <h4 style={subheading}>Summary tiles</h4>
      <ul style={list}>
        <li><strong>Window Distributions</strong> - everything paid in the window for this scope.</li>
        <li><strong>Window % Reinvested</strong> - the share of those payments that actually bought shares. Underneath:
          the DRIP and cash dollars, and <em>Now set to</em>, today&apos;s DRIP setting for the scope.</li>
        <li><strong>DRIP Shares Bought</strong> - shares bought by reinvesting during the window. If some were sold
          since, the line underneath shows how many are still held and what they are worth today.</li>
        <li><strong>Extra Earned from DRIP</strong> - distributions paid on the shares that reinvesting bought: income
          you would not have had by taking cash. Underneath, compared with what the window would have paid with
          nothing reinvested.</li>
        <li><strong>Est. Annual Income</strong> - the forward estimate for the holdings in scope, the same as the
          Dashboard&apos;s Est. Annual Income. <em>Realized</em> is what was actually paid over the recent period it
          names.</li>
      </ul>

      <h4 style={subheading}>Charts</h4>
      <ul style={list}>
        <li><strong>Distributions Over Time</strong> - total paid each period. Green bars are recorded payments, blue
          bars are modeled from market history where there are no payment records, and teal is both. A faded last
          bar is a period still in progress. Hover a bar to see how much was reinvested, taken as cash, and earned by
          earlier DRIP shares. The dotted line is what the same periods would have paid with nothing reinvested since
          the window began. The orange line (right axis) is the running total received.</li>
        <li><strong>Distribution Paid per Share</strong> (one ticker in scope) - what a single share paid in each
          period, so it shows whether the fund raised or cut its payout regardless of how many shares you own. Months
          with five weekly payments read higher than four-payment months.</li>
        <li><strong>DRIP Shares Purchased Over Time</strong> - purple bars are shares bought each period by
          reinvesting; the orange line (right axis) is the running total. Shares sold later still count here.</li>
        <li><strong>What Drove Payout Changes</strong> - splits each change in payouts into four causes:
          <ul style={{ paddingLeft: '1.25rem', lineHeight: '1.7', marginTop: '0.25rem' }}>
            <li><span style={{ color: 'var(--pos)' }}>Green</span> - more shares from DRIP.</li>
            <li><span style={{ color: 'var(--p-a855f7)' }}>Purple</span> - shares bought or sold for cash, including new positions.</li>
            <li><span style={{ color: 'var(--p-38bdf8)' }}>Blue</span> - the fund changing its per-share payout.</li>
            <li><span style={{ color: 'var(--p-f59e0b)' }}>Orange</span> - share and rate changes landing in the same period.</li>
          </ul>
          <strong>Cumulative</strong> adds the changes up from the window start; <strong>Period-over-Period</strong>
          compares each period with the one before. A fund&apos;s first period has nothing to compare with, so its
          starting payout is not attributed.</li>
      </ul>

      <h4 style={subheading}>Panels and table (whole portfolio or categories)</h4>
      <ul style={list}>
        <li><strong>Largest Per-Share Payout Rate Shifts</strong> - the funds whose per-share payout changed the most
          in dollars: each change in the per-share payout times the shares held before it. ▲ raises, ▼ cuts.</li>
        <li><strong>Cash Distributions Not Currently Reinvesting</strong> - open holdings where at least one account
          takes cash, with the cash paid in the window (payments with no matching [DRIP] purchase). A fund reinvesting
          in some accounts shows its current DRIP share.</li>
        <li><strong>Top Contributors in Window</strong> - the funds that paid the most, with Distributions, Window
          Reinv % (share actually reinvested), DRIP Shares, Extra from DRIP, and Current DRIP Setting (On, Off,
          Partial with the accounts that have it on, or Closed position).</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>Click a ticker in any panel, or a table row, to scope the page to that fund.</p>

      <h3 style={heading}>Break-Even Check (one ticker)</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        When one ticker is in scope, every tab shows how far the position is from what you paid. The header lists the
        cost basis, current market value, distributions collected, and value plus distributions.
      </p>
      <ul style={list}>
        <li><strong>Price Only (Unrealized)</strong> - market value against cost.</li>
        <li><strong>Total Return (With Distributions)</strong> - market value plus distributions collected, against
          cost. An income fund often clears this even while its price is below cost.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Above cost, each leg shows how far above. Below cost, it shows the dollar gap, the price gain needed to
        recover, or the DRIP shares at today&apos;s price that would close the gap, with roughly how long that takes
        reinvesting 100% of the fund&apos;s estimated distributions at a flat price. A position too far down to recover
        says so instead. Builder models have no cost basis, so they never show this panel.
      </p>

      <h3 style={heading}>Projection tab</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Simulates income forward from the Dashboard&apos;s Est. Annual Income for the holdings in scope, and compares
        reinvesting with taking every distribution as cash. One-time special distributions are left out of the
        starting estimate.
      </p>
      <HelpScreenshot
        src="./help-screenshots/reinvestment-impact/projection.png"
        alt="Reinvestment Impact Projection tab with Horizon, Market Scenario, Reinvest % shortcuts, four summary tiles and the Projected Monthly Income chart"
        caption="Projection over 5 years in the Neutral scenario: the solid line reinvests at the current setting, the dashed line reinvests nothing, and the shaded wedge is the difference. Dollar amounts and share counts are blurred."
      />
      <ul style={list}>
        <li><strong>Horizon</strong> - 1, 3, 5, 10 or 20 years. Up to 5 years the chart shows months; longer, years.</li>
        <li><strong>Market Scenario</strong> - Bullish, Neutral or Bearish (see below).</li>
        <li><strong>Reinvest %</strong> - the share of each distribution that buys new shares. The shortcuts under the
          box fill it in: <strong>Setting</strong> is your current DRIP setting (the Dashboard&apos;s Est. %
          Reinvested), <strong>Actual 3mo</strong> is what was really reinvested over the last three completed months,
          and <strong>All</strong> is 100%.</li>
        <li><strong>Monthly Add ($)</strong> - a fixed amount invested every month, spread across holdings by value.</li>
      </ul>
      <ul style={list}>
        <li><strong>Current Annual Income</strong> - today&apos;s estimate, the simulation&apos;s starting point.</li>
        <li><strong>Projected in N yr</strong> - annual income at the end of the horizon, at your Reinvest % and
          Monthly Add, in the chosen scenario.</li>
        <li><strong>Gain from Reinvesting</strong> - that projected income minus the same holdings with nothing
          reinvested and nothing added.</li>
        <li><strong>N yr Income Change</strong> - projected annual income against today&apos;s.</li>
      </ul>
      <ul style={list}>
        <li><strong>Projected Income</strong> - the solid line reinvests (and adds); the dashed line reinvests
          nothing and adds nothing. The shaded wedge between them is what compounding adds.</li>
        <li><strong>Projected Share Count by Scenario</strong> - shares held over time in all three scenarios. For a
          whole portfolio this adds shares of funds with different prices, so pick one ticker for a meaningful curve.</li>
      </ul>

      <h4 style={subheading}>The market scenarios</h4>
      <ul style={list}>
        <li><strong>Neutral</strong> - distributions grow about 1% a year and prices about 3%.</li>
        <li><strong>Bullish</strong> - distributions grow about 4% a year and prices about 8%.</li>
        <li><strong>Bearish</strong> - over the first year distributions fall 35% and prices 25%, then both recover
          at the bullish rates from that lower base. Cheaper prices in the downturn let reinvested dollars buy more
          shares.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        No yield ceiling is applied: high-yield option-income funds and CEFs follow the scenario path at their current
        payout rather than being cut back.
      </p>

      <h3 style={heading}>Price Impact tab</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Applies an instant price change to every holding in scope, then shows today&apos;s income after it and what
        reinvesting at the new price builds over the horizon.
      </p>
      <HelpScreenshot
        src="./help-screenshots/reinvestment-impact/price-impact.png"
        alt="Reinvestment Impact Price Impact tab at a -20% price shock with the price slider, six summary tiles and the Immediate Income by Portfolio Price Shock chart"
        caption="Price Impact at a -20% shock: immediate income after the drop, income in 5 years after reinvesting at the lower price, and the immediate-income curve across every shock. Dollar amounts and share counts are blurred."
      />
      <ul style={list}>
        <li><strong>Price Change</strong> - from -60% to +100%, with the slider, the number box, or the quick
          buttons. Horizon, Reinvest % and Monthly Add work as on Projection.</li>
      </ul>
      <ul style={list}>
        <li><strong>Price Shock</strong> - the change you chose, and the scope&apos;s market value before and after.</li>
        <li><strong>Immediate Monthly</strong> and <strong>Immediate Annual</strong> - income right after the price
          change, before any reinvesting. The base value underneath is today&apos;s income.</li>
        <li><strong>Monthly in N yr</strong> and <strong>Annual in N yr</strong> - income at the end of the horizon,
          reinvesting at your Reinvest % (and adding your Monthly Add) at the new price.</li>
        <li><strong>N yr Reinvest Lift</strong> - how much higher income is at the end of the horizon than right
          after the price change: what compounding at the new price adds.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Income does not move one-for-one with price. Open <strong>How the Price Impact model works</strong> on the page
        for the sensitivities used: a payout moves by a fraction of the price change, largest for option-income funds
        (35% of a drop, 20% of a rise), then CEFs, BDCs and fixed income (20% / 10%), and least for declared stock
        dividends (10% / 5%).
      </p>
      <ul style={list}>
        <li><strong>Immediate Income by Portfolio Price Shock</strong> - monthly (left axis) and annual (right axis)
          income across the whole -60% to +100% range. The dotted line marks your choice.</li>
        <li><strong>Year-N Annual Income vs. Immediate Payout Across Price Shocks</strong> - green is annual income at
          the end of the horizon after reinvesting; dashed is the immediate payout with nothing reinvested. A drop lowers
          today&apos;s payout, but each reinvested dollar buys more shares, so the green line falls less.</li>
        <li><strong>Projected Monthly Income Trajectory</strong> - month by month at the price change you chose,
          reinvesting (solid) against nothing reinvested (dashed).</li>
        <li><strong>Top Income Contributors at Adjusted Price</strong> - each holding&apos;s price and shocked price,
          the income sensitivity applied, end shares, projected annual income, and the compounding lift. Click a row to
          scope to that fund.</li>
      </ul>

      <h3 style={heading}>Using a Builder model</h3>
      <p style={{ marginBottom: '1rem' }}>
        A model was never bought, so it has no payment records. Its history is modeled instead: each fund&apos;s actual
        past distributions on the shares the model buys today, with every payment reinvested at that day&apos;s close
        from the start of the window. Funds that began trading after the window started pay only part of it, and funds
        with no market history are left out; the note above the tabs names them. Projection and Price Impact start
        from the model&apos;s estimated income, modeled as if every distribution is reinvested. Models have no DRIP
        settings or cost basis, so the Break-Even Check does not appear.
      </p>
    </div>
  )
}

export function CategoriesHelp() {
  return (
    <div>
      <h2>Categories</h2>
      <p style={{ marginBottom: '1rem' }}>
        Categories let you group your holdings into meaningful buckets — such as "High Yield", "Growth",
        "Covered Call ETFs", or "REITs" — so you can see how your portfolio is allocated at a glance.
        Each category tracks its actual allocation percentage and dollar value, and you can optionally set
        a <strong>target allocation</strong> to see how close your real allocation is to your plan.
        This helps you make informed rebalancing decisions and ensures your portfolio stays aligned with your investment strategy.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Categories can also contain <strong>sub-categories</strong>. Use them when a category is still the right
        top-level bucket, but you want a finer breakdown inside it — for example splitting an income category into
        option-income ETFs, BDCs, REITs, or preferreds. Those sub-categories are not just labels on this page:
        the portfolio analysis pages that expose a Categories filter can now filter by individual sub-categories too.
      </p>

      {/* ── Page Layout ──────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Page Layout</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The Categories page is split into three main areas:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Summary Strip (top)</strong> — Shows how many holdings are allocated vs. total,
          total allocated dollar value and percentage, total portfolio value, estimated monthly income
          with portfolio yield, weekly dividend exposure (percentage of portfolio value in weekly-payer funds),
          and the running total of target allocations set across all categories.
          Below the numbers is a colored <strong>allocation bar</strong> that visualizes each category's
          share of the portfolio. Hovering over a segment shows the category name and percentage.
          Any unallocated value appears as a gray segment labeled "Unallocated".
        </li>
        <li>
          <strong>Target Assistant (optional panel)</strong> — Appears when any category has a target
          allocation set. Suggests optimized target percentages based on current allocation, income yield,
          risk flags, and your constraints. See <em>Target Assistant</em> section below.
        </li>
        <li>
          <strong>Category Cards (left panel)</strong> — One card per category showing the category name,
          number of tickers, its share of the portfolio (labeled <em>% of portfolio</em>), dollar value,
          projected monthly income, a small progress bar, and a Quality score (when the Target Assistant is active).
          Cards are expandable to show the individual tickers inside. If a category has sub-categories, the
          card also shows a sub-category count badge and expands into nested sub-category rows. The
          <strong> ▲ ▼</strong> buttons beside each name move it up or down the list.
        </li>
        <li>
          <strong>Unallocated Assets (right panel, sticky)</strong> — Lists all tickers that haven't been
          assigned to any category. These are shown as clickable pill-shaped buttons. This panel stays
          visible as you scroll through categories.
        </li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Read the page from top to bottom: confirm everything is allocated, review the colored allocation mix,
        choose an assistant mode, tune the limits, then inspect the suggested target table before saving targets
        or building trades.
      </p>

      {/* ── Color Coding ──────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Allocation Color Coding</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        When a category has a target allocation set, the percentage and progress bar are color-coded:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><span style={{ color: 'var(--pos-bright)', fontWeight: 600 }}>Green</span> — Within 3% of target (on track).</li>
        <li><span style={{ color: 'var(--amber)', fontWeight: 600 }}>Yellow</span> — 3–8% away from target (slightly off).</li>
        <li><span style={{ color: 'var(--neg)', fontWeight: 600 }}>Red</span> — More than 8% away from target (needs attention).</li>
        <li><span style={{ color: 'var(--accent-bright)', fontWeight: 600 }}>Blue</span> — No target set (informational only).</li>
      </ul>

      {/* ── Creating a Category ───────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Creating a Category</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li><strong>Click "+ New Category"</strong> in the top-right corner.</li>
        <li>
          <strong>Enter a Name</strong> (required, up to 100 characters) — e.g., "High Yield", "Growth", "Bonds".
        </li>
        <li>
          <strong>Set a Target Allocation %</strong> (optional) — enter the percentage of your portfolio
          you want this category to represent (e.g., 25.0). This enables the color-coded tracking
          described above. Leave blank if you just want to group tickers without a specific target.
        </li>
        <li><strong>Click "Create"</strong>. The category card appears in the left panel, initially empty.</li>
      </ol>

      {/* ── Creating Sub-categories ───────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Creating Sub-categories</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Sub-categories live inside a parent category, and sub-categories can hold their own sub-categories, as
        many levels deep as you need (for example Metals › Gold › Miners › Juniors). They let you keep the same
        top-level allocation target while organizing the holdings inside that bucket more precisely.
      </p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li><strong>Expand a category</strong> by clicking its card header.</li>
        <li>Click <strong>"+ Sub-category"</strong> in the expanded category controls to add one directly under the category,
          or click <strong>"+ Sub"</strong> on any sub-category row to add one inside it.</li>
        <li>Enter a name such as "Preferreds", "REITs", "Gold", "Covered Calls", or any label that fits your portfolio.
          Names only have to be different from the others at the same level, so two branches can each have a "Tech".</li>
        <li>Click <strong>"Create"</strong>. The new sub-category appears under its parent, which opens so you can see it.</li>
      </ol>
      <p style={{ marginBottom: '1rem' }}>
        The parent category owns the portfolio target. A sub-category can have its own target, entered as a
        percentage of whatever it sits in (the category, or the sub-category above it). Every sub-category, at any
        depth, shows its dollar value, its share of the portfolio, its share of the category, its share of each
        sub-category above it, and projected monthly income. All of these count everything nested inside it.
      </p>

      {/* ── Assigning Tickers ─────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Assigning Tickers to a Category or Sub-category</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        There are two ways to assign unallocated tickers to a category. When a sub-category is expanded, the same
        click-to-assign workflow targets that sub-category instead of the parent category.
      </p>
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/categories/category-cards-unallocated-assets.jpg" alt="Category cards and Unallocated Assets panel" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <p style={{ fontSize: '0.9rem', color: 'var(--p-aaa)', marginTop: '0.5rem' }}>
          Category cards are the working area for organizing holdings. The number badge beside each category name shows how many tickers are assigned, the blue bar shows its current portfolio weight, and the right side shows Quality, allocation percentage, and dollar value. The Unallocated Assets panel on the right is the source list for tickers that still need a category.
        </p>
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>Method 1: Quick Assign (One at a Time)</h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li><strong>Expand a category</strong> by clicking its card header (the row with the name and percentage).</li>
        <li>
          The card highlights with a blue border, and the Unallocated Assets panel shows a green message:
          <em> "Click a ticker to assign to the selected category"</em>.
        </li>
        <li>
          <strong>Click any ticker pill</strong> in the Unallocated panel. It is immediately assigned to the
          expanded category or sub-category — no confirmation needed. The category's count, value, and allocation
          update instantly.
        </li>
      </ol>

      <h4 style={{ marginTop: '0.75rem', marginBottom: '0.4rem' }}>Method 2: Bulk Assign (Multiple Tickers)</h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>
          <strong>Make sure no category is expanded</strong> (collapse any open card by clicking its header again).
        </li>
        <li>
          <strong>Select tickers</strong> in the Unallocated panel by clicking their pills. Selected pills
          highlight with a blue border. Use "Select all" or "Deselect" links at the top of the panel for convenience.
        </li>
        <li>
          A row of <strong>category buttons</strong> appears below the selection:
          <em> "Assign X selected to:"</em> followed by a button for each category.
        </li>
        <li>
          <strong>Click the target category button</strong>. All selected tickers are assigned at once,
          and the selection clears.
        </li>
      </ol>

      <h4 style={{ marginTop: '0.75rem', marginBottom: '0.4rem' }}>Moving Tickers Between Sub-categories</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        After a category has sub-categories, the expanded ticker table includes a <strong>Sub-category</strong>
        dropdown for each holding. Use it to move a ticker into another sub-category or back to
        <em> no sub-category</em> while keeping it inside the same parent category.
      </p>

      {/* ── Unassigning Tickers ────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Unassigning Tickers</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        To remove a ticker from a category (returning it to the Unallocated panel):
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Single Ticker</h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li><strong>Expand the category</strong> by clicking its card header.</li>
        <li>
          In the expanded ticker table, click the <strong>&times; button</strong> on the right side of the
          ticker's row. The ticker moves back to Unallocated immediately.
        </li>
      </ol>

      <h4 style={{ marginTop: '0.75rem', marginBottom: '0.4rem' }}>All Tickers in a Category</h4>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li><strong>Expand the category.</strong></li>
        <li>
          Click <strong>"Unassign All"</strong> in the button row at the top-right of the expanded area.
          All tickers in that category are moved back to Unallocated at once.
        </li>
      </ol>

      {/* ── Managing Sub-categories ───────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Managing Sub-categories</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Rename</strong> — open the sub-category's parent, then click <strong>Edit</strong> on the sub-category row.</li>
        <li><strong>Delete</strong> — click <strong>Delete</strong> on the sub-category row. Any sub-categories inside it are deleted too, and all of their holdings move up one level, into the deleted sub-category's parent. They never leave the category.</li>
        <li><strong>Unclassified holdings</strong> — if a category has sub-categories, any ticker that belongs to the parent but not to a sub-category appears under <strong>Not in a sub-category</strong>. Likewise, a sub-category with sub-categories inside it lists the holdings sitting in it directly under <strong>Directly in …</strong>. Use the dropdown beside the ticker to place it at any level.</li>
      </ul>

      {/* ── Sync from Accounts (Owner) ────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Sync from Accounts (Owner only)</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Each account keeps its own categories. On the Owner portfolio, <strong>Sync from Accounts…</strong> brings
        Owner&apos;s categories in line with the accounts included in Owner. It first shows what will change, including
        any holdings the accounts disagree on, and saves nothing until you click <strong>Sync Owner</strong>.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Categories and sub-categories</strong> — any the accounts use that Owner lacks are added, nested the same way. Names match without regard to capitals, so <em>Metals</em> and <em>metals</em> are one category.</li>
        <li><strong>Targets</strong> — a category&apos;s Owner target becomes the value-weighted average of the accounts&apos; targets, the same figure as the <strong>Weighted Owner Guide</strong> column in Subaccount Target Reference. An account without that category counts as 0%. A sub-category&apos;s target is the share of the accounts&apos; money aimed at its parent that they aim at it.</li>
        <li><strong>Holdings</strong> — each holding goes into the category and sub-category used by the account that holds the most of it.</li>
        <li><strong>Nothing is deleted.</strong> Owner categories no account uses keep their own targets and holdings, and holdings no account has assigned stay where they are.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Run it again after you change categories in an account. When nothing differs, it says Owner already matches.
      </p>

      {/* ── Ordering ──────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Ordering Categories and Sub-categories</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Order by</strong> menu above the category cards sets how both levels are listed:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>My order</strong> — the order you set. Click <strong>▲</strong> or <strong>▼</strong> beside a category to move it up or down the list, or beside a sub-category to move it among the others at the same level. The order is saved straight away, and the Dashboard&apos;s category menu and the category filters on other pages follow it.</li>
        <li><strong>Name</strong>, <strong>Value</strong>, or <strong>Income</strong> — sorts categories, and the sub-categories at every level inside them, alphabetically or largest first. Your own order is kept; switch back to My order to see it or change it.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        The choice is remembered on this computer.
      </p>

      {/* ── Editing a Category ────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Editing a Category</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li><strong>Expand the category</strong> by clicking its card header.</li>
        <li>Click the <strong>"Edit"</strong> button in the top-right of the expanded area.</li>
        <li>The modal opens pre-filled with the current name and target allocation.</li>
        <li>Make your changes and click <strong>"Update"</strong>.</li>
      </ol>

      {/* ── Deleting a Category ───────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Deleting a Category</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li><strong>Expand the category</strong> by clicking its card header.</li>
        <li>Click the <strong>"Delete"</strong> button in the top-right of the expanded area.</li>
        <li>
          A confirmation dialog appears: <em>"Delete category 'Name'? Tickers will become unallocated."</em>
        </li>
        <li>
          Click OK to confirm. The category is removed and all its tickers move back to the Unallocated panel.
          No holdings are deleted — only the category grouping is removed.
        </li>
      </ol>

      {/* ── Target Assistant ──────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Target Assistant</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The Target Assistant appears automatically when at least one category has a target allocation set.
        It analyzes the current allocation, income yield, weekly-payer exposure, and NAV risk flags for
        each category and proposes optimized target percentages with plain-language rationale.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Mode Buttons</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Three preset modes are shown as cards at the top of the assistant panel. Click any card to switch the active mode:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Balanced</strong> — blends allocation quality with income preservation and drift reduction.</li>
        <li><strong>Preserve income</strong> — prioritizes keeping projected monthly income at or above the income floor.</li>
        <li><strong>Reduce target drift</strong> — prioritizes minimizing the total dollar distance from category targets, even if that means accepting slightly lower income.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Each card previews the projected monthly income, income floor status (Met or Short by $X), a combined quality score, and total dollar moves required.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Suggestion Table</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The main table shows one row per category with:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Current</strong> — actual allocation percentage today.</li>
        <li><strong>Target</strong> — your manually set target (if any).</li>
        <li><strong>Suggested</strong> — the assistant's recommended target for the active mode (green).</li>
        <li><strong>Yield</strong> — category's current income yield.</li>
        <li><strong>Weekly</strong> — percentage of the category's value in weekly-paying funds.</li>
        <li><strong>Quality</strong> — a composite score (0–100) based on the suggested allocation's portfolio-level impact from NAV risk, single-holding exposure, income concentration, weekly-payer exposure, yield sustainability, and recent return. Green ≥ 78, yellow ≥ 60, red below 60. The main drivers appear below the score.</li>
        <li><strong>$ To Suggested</strong> — dollar amount that would need to move to reach the suggested target (green = buy more, red = trim).</li>
        <li><strong>Reason</strong> — plain-language explanation of why the suggestion moved up or down.</li>
      </ul>
      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/categories/target-assistant-suggestion-table.jpg" alt="Target Assistant suggested target table with Quality scores and dollar moves" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <p style={{ fontSize: '0.9rem', color: 'var(--p-aaa)', marginTop: '0.5rem' }}>
          Use the suggestion table as the final review before saving target changes. The Suggested column shows the assistant's proposed target weight, $ To Suggested estimates how much would need to move, and Reason explains why the category is being increased or trimmed. Click a Quality score to see which tickers are contributing to the score, including income concentration, weekly-payer exposure, high-yield reliance, NAV monitors, or confirmed high NAV ratio.
        </p>
      </div>

      <h4 style={{ marginBottom: '0.4rem' }}>Quality Scores</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The Quality score is a 0-100 portfolio-impact score for the category at its suggested allocation.
        It does not judge a category in isolation; it asks how much that category would affect the whole portfolio
        if you used the suggested target.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Strong, 78-100</strong> — the category has a clean or manageable portfolio impact under the suggested target.</li>
        <li><strong>Watch, 60-77</strong> — the category is acceptable, but one or more exposures deserve attention before saving the targets.</li>
        <li><strong>Risky, below 60</strong> — the category has enough concentration, income, weekly-payer, yield, NAV, or return risk to review carefully.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        The small text under the score names the main category-level drivers. Click the score to open the ticker
        drilldown. In that detail view, <strong>NAV monitor</strong> means the ticker is watched for NAV erosion;
        it is not a warning by itself, especially when the NAV ratio is low such as 0.00. <strong>High NAV ratio</strong>
        means the benchmark-adjusted NAV erosion ratio is above the high-risk threshold and is being treated as a
        confirmed quality concern.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Constraint Sliders</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Six sliders let you tune the assistant's suggestions without leaving the page:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Minimum acceptable monthly income</strong> — the income floor the assistant must not drop below. Defaults to the portfolio's current monthly income on first load.</li>
        <li><strong>Max category %</strong> — caps any single category's suggested allocation.</li>
        <li><strong>Max high-yield category %</strong> — a tighter cap applied to categories the assistant classifies as income-heavy or yield-chasing buckets.</li>
        <li><strong>Max allowed drift</strong> — limits how far the suggested target can move from the current allocation in percentage points.</li>
        <li><strong>Minimum anchor allocation</strong> — raises the floor for any category named "Anchor" (useful for core holdings you always want to be the largest bucket).</li>
        <li><strong>Income growth priority</strong> — 0–100 slider; higher values tilt suggestions toward higher-yielding categories.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Projected Income Summary</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the sliders, the assistant shows projected monthly income after applying the suggested targets,
        the income floor, current vs. projected portfolio yield, and current vs. projected weekly exposure percentage.
        An income floor warning appears in red if the active mode's suggestions would breach the floor,
        along with the shortfall and the extra yield the Rebalance Wizard would need to find on replacements.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Applying Suggestions</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Apply Suggested Targets</strong> — saves the suggested percentages as the target allocation for each category (overwrites any existing targets). No navigation occurs.</li>
        <li><strong>Apply &amp; Open Rebalance</strong> — saves the suggested targets and immediately opens the Rebalance Wizard, passing the current income mode and income floor as defaults so the wizard is pre-configured to match the assistant's intent.</li>
      </ul>

      {/* ── Expanded Category View ────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Expanded Category Details</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        When you expand a category card, you see a table listing each ticker in that category. If the category has
        sub-categories, the expanded view first shows each sub-category with its holding count (including everything
        nested inside it), share of the portfolio, share of the category and of each sub-category above it, dollar
        value, and projected monthly income. Click a sub-category to open it and see the sub-categories inside it, as
        deep as they go.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The tickers sitting in a sub-category are listed with:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Ticker</strong> — The stock/ETF symbol.</li>
        <li><strong>Description</strong> — The holding's name.</li>
        <li><strong>Value</strong> — Current market value of that position.</li>
        <li><strong>Income/mo</strong> — Projected monthly income from the shares held now.</li>
        <li><strong>Freq</strong> — Dividend payment frequency. Weekly payers are highlighted in green.</li>
        <li><strong>% of Portfolio</strong> — The ticker's share of the whole portfolio value.</li>
        <li><strong>% of [category]</strong> — The ticker's share of the category's value.</li>
        <li><strong>% of [each sub-category]</strong> — One column for every sub-category level the table sits under, each headed with that sub-category's name, giving the ticker's share of it.</li>
        <li><strong>Sub-category</strong> — When sub-categories exist, a dropdown for moving the ticker within the parent category.</li>
        <li><strong>&times;</strong> — Unassign button to remove the ticker from this category.</li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        Click any column header to sort the tickers by it; click it again to reverse the order. The same sort
        applies to every category and sub-category table on the page and is remembered on this computer.
      </p>
      <p>
        If the category is empty, a hint message appears: <em>"Click a ticker on the right to assign it here"</em>,
        directing you to the Unallocated Assets panel.
      </p>
      <div className="alert alert-info" style={{ marginTop: '1rem' }}>
        <strong>Active holdings only:</strong> the Unallocated Assets panel shows only current holdings with active shares.
        Old zero-share tickers are cleaned out automatically instead of lingering in the picker.
      </div>

      {/* ── Category and Sub-category Filters ─────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Filtering by Category or Sub-category</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The same hierarchy you build here is available in portfolio analysis filters. Pages such as
        <strong> Growth</strong>, <strong>Total Return</strong>, <strong>Dividend Analysis</strong>,
        <strong> Dividend History</strong>, <strong>Reinvestment Impact</strong>, <strong>Income Sim</strong>,
        and <strong>Safe Withdrawal</strong> show a Categories dropdown when categories exist.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Select a <strong>parent category</strong> to include every holding in that category.</li>
        <li>Select one or more <strong>sub-categories</strong> to focus on only those narrower groups. Nested sub-categories are indented under their parent, and choosing a sub-category includes everything nested inside it.</li>
        <li>Selecting a whole parent category supersedes any sub-category selections inside it, so the dropdown clears those child selections automatically.</li>
        <li>Use <strong>All Holdings</strong> to clear both category and sub-category filters.</li>
      </ul>

      {/* ── Dashboard Overview ────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Dashboard Overview</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Once you define categories, a <strong>Portfolio Overview</strong> section appears on the Dashboard
        above the holdings table. It displays a <strong>donut chart</strong> on the left showing your
        category allocation visually, alongside a <strong>summary table</strong> on the right with:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Name</strong> — Category name and number of holdings.</li>
        <li><strong>Income</strong> — The category&apos;s share of the portfolio&apos;s trailing-12-month dividend income, with the dollar amount underneath.</li>
        <li><strong>Projected</strong> — What the shares held now are projected to pay: per month on top, per year below.</li>
        <li><strong>Value / Invested</strong> — Current market value and original cost basis for the category.</li>
        <li><strong>Gain</strong> — Dollar gain or loss with a percentage, color-coded green (gain) or red (loss).</li>
        <li><strong>Target</strong> — If any category has a target allocation set, a Target column appears showing the target percentage.</li>
        <li><strong>Allocation</strong> — The category&apos;s share of total portfolio value.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Drilling down:</strong> click a category row (or pick it from the <strong>Category</strong> menu)
        to see its sub-categories, then keep clicking sub-category rows to go deeper, as far as the levels go. When
        a level has nothing nested inside it, it opens to its holdings. Holdings that sit directly in a sub-category
        that also has sub-categories inside it get their own <em>Directly in …</em> row. The <strong>Sub-category</strong>
        menu lists every level (indented), plus <em>Not in a sub-category</em> and <em>All holdings in</em> the
        category. Use the <strong>↑</strong> button to go back up one level, or <strong>Clear</strong> to return to
        all categories.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        At every level the Allocation and Income columns label each percentage: the share of the portfolio
        first, then the share of the category, then the share of every sub-category above the row. The line above
        the table shows the same shares for the level you are in, with its projected monthly income. Click a
        column header to sort the table; the donut keeps its largest-first order and colors.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        If no categories have been defined yet, the overview falls back to grouping holdings by
        asset class (ETF, Equity, CEF, REIT, etc.) so you always have a high-level breakdown
        of your portfolio on the Dashboard.
      </p>

      {/* ── Tips ──────────────────────────────────────────────── */}
      <h4 style={{ marginTop: '1.25rem', marginBottom: '0.4rem' }}>Tips</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li>Categories can also be assigned when adding or editing a holding on the Holdings page — the Category dropdown there lists all categories you've created.</li>
        <li>Importing holdings that already have a Category column will auto-create categories and assign tickers during import.</li>
        <li>Use sub-categories when you want narrower filters without creating more top-level target buckets.</li>
        <li>Target allocations don't need to add up to 100% — you might intentionally leave some portfolio value uncategorized.</li>
        <li>The allocation bar at the top gives you a quick visual sense of balance without needing to read individual numbers.</li>
      </ul>
    </div>
  )
}

export function GrowthHelp() {
  return (
    <div>
      <h2>Performance</h2>
      <p style={{ marginBottom: '1rem' }}>
        Performance (Portfolio → Performance) is one page with seven tabs. It replaces the separate
        Growth, Total Return, Gains &amp; Losses and Portfolio Time Machine pages, and the Performance
        Attribution and Opportunity Cost cards that sat at the foot of Total Return. The old addresses
        still open the matching tab. The tabs share the account selector, the Shared Performance Date
        Range, and the same transaction-aware return calculation — what changes between them is the
        question being asked, and therefore the units the answer comes back in. Switching tabs never
        re-asks for a date range or a portfolio.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Dollars</strong> — What is the account worth, and does it match the broker?
          Portfolio value, cost basis, cash, open option marks, and the return expressed in
          dollars. This is the tab to reconcile against a broker statement.
        </li>
        <li>
          <strong>Vs market</strong> — Did these holdings beat the benchmark? Both return
          indexes start at 100, so the ending value is a percentage rather than a balance,
          and everything is measured against a benchmark ticker you choose.
        </li>
        <li>
          <strong>Total return</strong> — What did each holding return once price and income are
          counted together? Documented in the <strong>Total Return</strong> section.
        </li>
        <li>
          <strong>Attribution</strong> — Why did the account&apos;s value change over the range:
          deposits, income, fees or the market? A waterfall for the whole account, described under
          Performance Attribution in the <strong>Total Return</strong> section.
        </li>
        <li>
          <strong>Opportunity cost</strong> — How would the same deposits and withdrawals have done
          in a single fund or a simple blend? Also whole-account only.
        </li>
        <li>
          <strong>Gains &amp; losses</strong> — Where did the dollars come from after buys, sells, and a
          full sale plus rebuy? Documented in its own <strong>Gains &amp; Losses</strong> section.
        </li>
        <li>
          <strong>Time machine</strong> — What did the portfolio hold, earn and look like on a past
          date? Documented in the <strong>Portfolio Time Machine</strong> section.
        </li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Tracker Total Return %</strong> is the figure that crosses tab boundaries. It is
        the same transaction-aware, dividend-reinvested percentage on every tab and on Total
        Return, Dashboard, and Gains &amp; Losses, so with the same account, holdings scope, and
        date range the four should agree after the close. Separately read live quotes can differ
        intraday. Purchases and sales change what is being measured; they are never counted as
        gain or loss.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/growth/growth-tabs-current.png" alt="The Growth page showing its Dollars, Vs market, and Lots tabs" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <GrowthDollarsHelp />
      <GrowthVsMarketHelp />

      <h2 style={{ color: 'var(--accent)', marginTop: '2.5rem', paddingTop: '1.25rem', borderTop: '1px solid var(--border)' }}>Gains &amp; losses tab</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Gains &amp; losses tab is what used to be the Gains &amp; Losses page, rendered inside
        Performance. See the <strong>Gains &amp; Losses</strong> section of this help
        for the full walkthrough of realized and unrealized lots, wash sales, and the cost-basis
        reconciliation. Note that Broker Positions Gain/Loss (Schwab and Fidelity) is a
        cost-to-current figure that lives on this tab — it is not Tracker Total Return %.
      </p>
    </div>
  )
}

function GrowthVsMarketHelp() {
  return (
    <div>
      <h2 style={{ color: 'var(--accent)', marginTop: '2.5rem', paddingTop: '1.25rem', borderTop: '1px solid var(--border)' }}>Vs market tab</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Growth page's Vs market tab shows how your portfolio has performed over time compared to a benchmark.
        It tracks both <strong>price-only returns</strong> (capital gains) and <strong>total returns</strong>
        (capital gains + dividends), so you can see the full picture of your investment performance.
        The page also grades your portfolio's risk-adjusted returns using industry-standard metrics
        and provides per-ticker breakdowns via bar charts and heatmaps.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>How this ties to the other tracking pages:</strong> the <strong>Tracker Total Return %</strong>
        here uses the same transaction-aware return calculation as Total Return and the Tracker Total Return %
        card on the Dollars tab. With the same portfolio, holdings filter, and effective date range, the
        percentage should match after the close; separately read live quotes can differ intraday. Purchases
        and sales change the amount invested; they are not counted as gain
        or loss. The Dashboard holding chart uses this same calculation for that individual holding. The
        Shared Performance Date Range is remembered across every tracking screen; only a later purchase date or
        unavailable market day can make a holding&apos;s effective start later than the requested start. Every
        summary card shows the effective date range used for its metric.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/growth/vs-market-tab-current.png" alt="The Vs market tab of the Growth page" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      {/* ── Filters ────────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Filters</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Three filters at the top of the page control what data is displayed. Changing any filter
        triggers a fresh data fetch — all charts and metrics update together.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Categories</strong> — A multi-select dropdown that lets you filter holdings by category.
          By default "All Holdings" is selected, showing the entire portfolio. Check one or more top-level
          categories or sub-categories to see performance for just those groups. Selections are combined with
          OR; selecting a whole category supersedes its sub-category choices. The dropdown shows "X selected"
          when categories are active. Click outside the dropdown to close it.
        </li>
        <li>
          <strong>Benchmark</strong> — A text input defaulting to <strong>SPY</strong> (S&P 500 ETF).
          Type any ticker symbol and press Enter or click "Go" to compare your portfolio against that benchmark.
          The benchmark appears as a dotted orange line on the charts and gets its own Sharpe/Sortino scores
          in the metrics strip.
        </li>
        <li>
          <strong>Period</strong> — The shared choices are <strong>1D, 7D, 1M, 3M, 6M, YTD, 1Y, 2Y, 3Y,
          5Y through 10Y, All, Life, and Custom</strong>. A month or year preset that starts before the portfolio&apos;s first recorded trade is grayed out until the portfolio is that old; hover it to see both dates. All begins with the portfolio&apos;s first recorded trade rather than
          the benchmark&apos;s older history. Custom start and end dates are inclusive. The selected
          range controls every metric and chart on the page. <strong>Life</strong> is cost-basis G/L
          and does not produce a Portfolio Grade — see <strong>Portfolio Grade and the date range</strong> below.
        </li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Portfolio Grade and the date range</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Growth uses the same grade rules as the Dashboard. The same table is in this page&apos;s
        collapsible help under <strong>How to read the charts, metric bubbles, and filters</strong>.
      </p>
      <GradePeriodHelp />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Metrics Strip</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A row of summary cards appears below the filters:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Portfolio Grade</strong> — A letter grade (A+ through F) with a numeric score, summarizing
          overall risk-adjusted performance for the selected dates. It uses the same adjusted-price,
          current-value-weighted calculation as the Dashboard, so the two pages match when the same
          holdings and period are selected. The exact effective dates appear on the grade card.
          Blank on <strong>Life</strong>, because Life is cost-basis G/L, not a daily price series.
        </li>
        <li>
          <strong>Tracker Total Return %</strong> — The portfolio&apos;s transaction-aware, dividend-reinvested
          return over the selected period. The exact effective start and end dates appear on the card and
          directly in every chart title. This is the percentage to compare with Total Return and the Dollars tab.
        </li>
        <li>
          <strong>Portfolio Sharpe</strong> — The Sharpe ratio measures excess return per unit of total risk
          (volatility). Higher is better. Above 1.0 is generally considered good; above 2.0 is excellent.
        </li>
        <li>
          <strong>Portfolio Sortino</strong> — Similar to Sharpe but only penalizes downside volatility
          (drops), not upside. A higher Sortino means you're getting returns without excessive drawdowns.
        </li>
        <li>
          <strong>Benchmark Sharpe / Sortino</strong> — The same metrics calculated for the benchmark ticker,
          so you can directly compare your portfolio's risk-adjusted returns against the market.
        </li>
      </ul>

      {/* ── Charts ─────────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Charts</h3>

      <h4 style={{ marginBottom: '0.4rem' }}>Price-Only Chart</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        A line chart showing your portfolio's value growth based on price changes alone (no dividends).
        Values are indexed to a base of 100 at the start of the period, so you can see percentage growth
        directly. Your portfolio is the solid cyan line; the benchmark (if set) is a dotted orange line.
        If your line is above the benchmark, you're outperforming on capital gains.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Total Return Chart</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        The same format but includes dividends reinvested. This is the true measure of investment
        performance. The portfolio line is green (solid) and the benchmark is orange (dotted).
        For dividend-heavy portfolios, the gap between this chart and the price-only chart shows
        how much dividends contribute to your overall returns.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Performance by Ticker (Bar Chart)</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        A horizontal bar chart showing each ticker&apos;s total return over the period selected at the top
        of the page. This lets you quickly spot which holdings are driving that period&apos;s performance
        and which are dragging it down. The chart height scales with the number of tickers.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Performance Heatmap</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        A color-coded grid with tickers on the Y-axis and the selected period on the X-axis. Each cell
        shows the percentage return for that ticker over the exact same effective range used above.
        Colors range from <span style={{ color: 'var(--neg)' }}>red</span> (negative)
        through dark (near zero) to <span style={{ color: 'var(--p-81c784)' }}>green</span> (positive).
        This gives you an at-a-glance view of which holdings have been strong or weak in the chosen
        range. Hover over any cell to see the exact value.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>
          <strong>Start with the default view</strong> — 1Y period, SPY benchmark, all holdings.
          This gives you a baseline understanding of your portfolio's recent performance.
        </li>
        <li>
          <strong>Compare against different benchmarks</strong> — try QQQ (Nasdaq), VTI (total market),
          or a sector ETF relevant to your holdings. This shows whether your stock-picking adds value.
        </li>
        <li>
          <strong>Use category filters</strong> to isolate performance by strategy — e.g., see how your
          "High Yield" holdings perform vs. your "Growth" holdings.
        </li>
        <li>
          <strong>Switch to 5Y or All</strong> to see long-term trends. All starts at the first recorded
          portfolio activity, so benchmark history before ownership is excluded. Short-term noise smooths out
          over longer periods.
        </li>
        <li>
          <strong>Check the heatmap</strong> to identify consistently underperforming tickers that
          might be candidates for trimming or replacement.
        </li>
      </ol>
    </div>
  )
}

function GrowthDollarsHelp() {
  return (
    <div>
      <h2 style={{ color: 'var(--accent)', marginTop: '2.5rem', paddingTop: '1.25rem', borderTop: '1px solid var(--border)' }}>Dollars tab</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Dollars tab gives you a dollar-value view of your portfolio over time: how much it is worth,
        how much you have invested, and how its transaction-aware return is composed. Unlike the Growth page,
        which indexes everything to 100 for comparison, this page shows actual dollar amounts in the value
        chart and lets you switch the return chart between a percentage index and return dollars.
        It separates price return, distributions, and the combined tracker return; realized P/L and fees are
        not separate profit-source lines on this page.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Both charts and the headline cards share the same period selector and ticker filter. Each chart title
        prints its From and To dates, the return cards show their effective date range, and Start and End
        Value show the single market observation each one is taken from: a live quote when available today,
        otherwise a close. This makes intraday timing visible as you explore a range.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Comparing against your broker:</strong> End Value is your shares at the latest market observation
        (a live quote when available today, otherwise the latest close), plus your recorded cash. A broker's
        net liquidating value already includes that cash, so adding the two together
        double counts it. If the account is carrying open option contracts, they appear beneath End Value marked
        at the current bid/ask mid, along with a combined <strong>with options</strong> figure — that is the one
        to compare against net liquidating value. Short spreads mark negative because closing them costs money.
        Options live in the separate option trade ledger, have no history in this replay, and never affect the
        charts or either return card. The line is hidden entirely for an account with nothing open.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>How this ties to the other tracking pages:</strong> <strong>Tracker Total Return %</strong>
        is the common transaction-aware, dividend-reinvested percentage used by the Vs market tab and
        Total Return. It should match after the close when the portfolio, ticker scope, and effective date
        range match; separately read live quotes can differ intraday.
        The dollar charts below intentionally answer a different question: how portfolio value and dollar
        profit/loss changed, including the effect of cash invested or withdrawn. The Shared Performance Date
        Range is remembered across Dashboard, Growth, Total Return, Gains &amp; Losses, and Holdings.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/growth/dollars-tab-current.png" alt="The Dollars tab of the Growth page" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Shared Controls</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Shared Performance Date Range</strong> - Preset buttons cover 1D, 7D, 1M, 3M, 6M,
          YTD, 1Y, 2Y, 3Y, 5Y through 10Y, and All. A month or year preset that starts before the portfolio&apos;s first recorded trade is grayed out until the portfolio is that old; hover it to see both dates. Choose
          <strong> Custom</strong> to enter your own inclusive start and end dates. The selected range
          controls both charts and the summary cards. <strong>All</strong> begins with the first recorded
          trade, purchase, or import for the portfolio. The 1D window uses the previous trading session;
          the other presets use calendar dates and the close on or before the requested start.
        </li>
        <li>
          <strong>Tickers</strong> - A multi-select dropdown listing every ticker in the active portfolio.
          By default all tickers are included. Uncheck tickers to exclude them from both charts, or check
          specific ones to focus on a subset. <strong>All Tickers</strong> at the top selects or clears the
          whole list in one click, so isolating a single holding is clear-all then check that one. Nothing
          reloads while you are ticking boxes — click <strong>Apply</strong> to run the charts on the new
          selection, or <strong>Cancel</strong> (or click away) to discard the edit. Apply stays disabled
          until at least one ticker is checked. The button shows "All (N)" when nothing is excluded, or
          "X of N" when a subset is applied.
        </li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Chart 1 - Portfolio Value</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Shows the total dollar value of your portfolio over the selected period by replaying the share
        quantities actually held after each dated buy and sell, then pricing those shares at each day&apos;s
        close. The series also includes the recorded cash balance. A holding contributes only from its
        first known purchase or transaction date; the chart does not backfill recently acquired holdings
        into years before you owned them. This is not a simulated backtest.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Portfolio line (cyan)</strong> - Total market value of all held shares each day.
          A light fill beneath the line helps visualize the shape of the curve.
        </li>
        <li>
          <strong>Show cost basis</strong> - Toggle the orange dashed line showing your total invested
          amount (sum of purchase values across active tickers). Cost basis enters the timeline on each
          holding's first known ownership date. When the portfolio line is above this line you are in
          unrealized profit; below it you are at a loss.
        </li>
        <li>
          <strong>Show trades</strong> - Overlay buy and sell markers on the portfolio value line.
          Green upward triangles mark buy transactions; red downward triangles mark sells. Hover over a
          marker to see the ticker, share count, and price. Trade data comes from your imported transaction
          history. For holdings without individual transaction records, the original purchase date from
          the holdings table is used as a single buy marker.
        </li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Chart 2 - Transaction-Aware Return</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Shows the same transaction-aware return used by Total Return. Purchases and sales change the
        shares being measured after the trade date; they do not create profit or loss. The chart can be
        read in percentage units or dollars, and can optionally separate price return from distributions.
        All return series start at the selected range&apos;s opening baseline.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Profit Sources</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Price return (cyan)</strong> - Cumulative market-price gain or loss while the replayed
          holdings were owned. It excludes dividends and other distributions.</li>
        <li><strong>Distributions (orange)</strong> - Distributions actually paid during the selected range,
          using broker payment history when available and Yahoo market history as a ticker-level fallback.</li>
        <li><strong>Tracker total return (gray dotted)</strong> - The combined transaction-aware result. In
          amount mode it is price return plus distributions; in percent mode it is the shared
          dividend-reinvested Tracker Total Return %.</li>
        <li><strong>Group by the profit source</strong> - When enabled, the chart shows the three lines above.
          When disabled, it shows only the combined tracker-total-return line.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Performance Controls</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Tracker return, %</strong> - Shows the return as a percentage, matching the
          Tracker Total Return % cards on Growth and Total Return.</li>
        <li><strong>Tracker return, amount</strong> - Shows the cash-flow-adjusted dollar result and
          separates price return from distributions when source grouping is enabled.</li>
        <li><strong>Show cost basis</strong> - This is a control for Chart 1, not a second return
          calculation. It overlays the invested-cost line so you can compare portfolio value with
          the amount paid for the active holdings.</li>
        <li><strong>Show trades</strong> - This is a control for Chart 1. Green upward triangles are
          buys and red downward triangles are sells from the imported transaction history.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Tips</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Use <strong>Show cost basis</strong> to see at a glance how far portfolio value is above or
          below the recorded investment line.</li>
        <li>Switch to <strong>Tracker return, %</strong> when comparing performance with the other
          tracking pages or with portfolios of different sizes.</li>
        <li>Turn off <strong>"Group by the profit source"</strong> for a clean single-line total view,
          then turn it back on to see how much of your profit comes from dividends versus price appreciation.</li>
        <li>Use the <strong>Tickers</strong> filter to isolate a specific holding or category of holdings
          and see how their value and P&amp;L have tracked over time.</li>
        <li>Use the amount view when you want the dollar impact of price movement and distributions;
          use the percentage view when you want a timing-neutral comparison. Realized P/L and fees are
          accounted for elsewhere in the tracker and are not separate lines in this chart.</li>
      </ul>
    </div>
  )
}

export function TotalReturnHelp() {
  return (
    <div>
      <h2>Total Return Dashboard</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Total Return page gives you the complete picture of your investment performance —
        combining both capital gains (price appreciation) and dividend income into a single
        return figure. This is the most accurate measure of how your portfolio is actually doing,
        since dividends can represent a significant portion of total returns for income-focused investors.
        A page-wide broker-style date selector keeps the summary cards, holding-return chart,
        side-by-side comparison, scatter plot, and detailed holdings table on the same window.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>This is the tracker-return reference:</strong> its transaction-aware Total Return % is the
        same percentage used by Dashboard, Growth, and Gains &amp; Losses.
        Match the portfolio, holdings filter, and effective dates to reconcile the figure. Every performance
        chart title prints its From and To dates. Dollar P&amp;L views
        elsewhere can differ because
        deposits, withdrawals, and position size are meaningful in dollars but are excluded from return. The
        Shared Performance Date Range is remembered across Dashboard, Growth, Total Return, Gains &amp; Losses, and Holdings.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/total-return/total-return-current.png" alt="Current Total Return page" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      {/* ── Category Filter ─────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Category Filter</h3>
      <p style={{ marginBottom: '1rem' }}>
        If you have categories defined, a filter dropdown appears at the top. Select one or more
        top-level categories or sub-categories to narrow the summary, charts, and table to just those
        holdings. Choices are combined with <strong>OR</strong>; selecting a whole category supersedes
        its sub-category choices. "All Holdings" is the default. Changes trigger an immediate refresh
        of all data on the page.
      </p>

      {/* ── Summary Strip ───────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Performance Attribution</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Attribution</strong> tab of Performance explains why the whole account&apos;s value changed over the
        selected range, with the same Shared Performance Date Range as this tab. It shows a waterfall from the beginning value to the ending value, with one bar per reason.
      </p>
      <HelpScreenshot
        src="./help-screenshots/growth/attribution.png"
        alt="Attribution tab with the beginning value, change, investment result and ending value cards, a waterfall from beginning to ending value, and the table of sources"
        caption="Amounts are shown; Privacy Mode replaces the account name."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '1rem' }}>
        <li><strong>Measured sources</strong>: deposits, withdrawals and taxes withheld from imported broker activity; distributions actually received from the dividend ledger (estimates left out); interest earned; realized option profits from the option trade tracker; and fees and charges.</li>
        <li><strong>Market appreciation</strong> is what remains, so the bars always add up to the ending value. It is mostly the price change of your holdings, and also carries anything without its own line, such as gains on stocks you sold or the change in value of option positions still open.</li>
        <li><strong>Investment result</strong> is the change in value excluding your deposits and withdrawals.</li>
        <li>It always covers the whole account, so the Categories filter does not apply. It needs recorded daily account values and the accounts&apos; imported broker history; when that history starts later than the range, the card says the range was shortened and shows the dates it used.</li>
        <li>Unclassified activities make it provisional. Classify them with Review Unclassified Activities on the Opportunity cost tab.</li>
      </ul>
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Opportunity Cost</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Opportunity cost</strong> tab of Performance asks how the same deposits and withdrawals would have done in a single
        fund or a simple blend, over the same Shared Performance Date Range. Like Attribution, it always covers the whole account.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '1rem' }}>
        <li>Enter US-listed tickers with a weight for each, or use <strong>Equal weights</strong>; with two funds the slider sets the split. Tick <strong>Reinvest benchmark payouts</strong> to reinvest their distributions at the close, or leave it off to hold them as cash without interest.</li>
        <li><strong>Compare alternatives</strong> lists the account, each fund on its own and the blend, with time-weighted total return, distributions, maximum drawdown, ending value and how far each is above or below the account. A fund weighted 0% is compared on its own but left out of the blend.</li>
        <li>It uses the stretch where account values and broker activity overlap. Deposits buy at the chosen weights; withdrawals use cash first, then sell shares proportionally at the next close. No rebalancing, fees or taxes are simulated.</li>
        <li>Activity the app could not classify is left out and the result is marked provisional. <strong>Review Unclassified Activities</strong> lets you classify it.</li>
        <li>Save a set of funds and weights by name to reuse it with any portfolio and date range on this computer.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/growth/opportunity-cost.png"
        alt="Opportunity cost tab comparing the account with SPY, SCHD and a 50/50 blend of the two: total return, distributions, max drawdown, ending value and above or below the account"
        caption="An example blend of two public funds. Privacy Mode hides the account's figures."
      />
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Summary Strip</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A row of metric cards shows transaction-aware figures for the selected Shared Performance Date Range.
        Every card prints the effective portfolio start and end dates:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Start Value / End Value</strong> — Holdings-only market value at the effective period boundaries; cash is not included in these two cards.</li>
        <li><strong>Account Value</strong> — End Value plus recorded cash and any open option contracts, shown when reconciliation data is available. Compare this figure with a broker&apos;s net liquidating value.</li>
        <li><strong>Price Return</strong> — Dollar price movement while holdings were owned.</li>
        <li><strong>Distributions</strong> — Broker-imported cash payments by payment date when available, with Yahoo market history used only as a ticker-level fallback.</li>
        <li><strong>Total Return</strong> — Price movement plus distributions, excluding purchase and sale cash flows.</li>
        <li><strong>Tracker Total Return %</strong> — Daily time-weighted return, so deposits, purchases, and sales do not appear as performance. This is the shared percentage used by the other tracking pages.</li>
        <li><strong>SPY - period</strong> — SPY total return for its exact displayed market-observation range, shown as the benchmark card when benchmark data is available.</li>
      </ul>
      <p style={{ marginBottom: '1rem', color: 'var(--text-dim-2)', fontSize: '0.9rem' }}>
        All begins at the first defensible portfolio ownership date. Rolling periods use exact
        calendar date-to-date boundaries with the close on or before the requested start as the
        baseline, and Custom uses the inclusive dates entered by the user.
      </p>

      {/* ── Total Return Bar Chart ──────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Total Return % by Ticker Chart</h3>
      <p style={{ marginBottom: '1rem' }}>
        A horizontal bar chart showing each holding's total return percentage over the selected
        period (live from Yahoo Finance, including dividends). Bars are color-coded per ticker —
        green bars are positive, red are negative. A gold dashed vertical line marks SPY's selected-period
        return as a benchmark reference. Each ticker label is colored to match its bar.
        Hover over any bar for the exact value and effective held-period range.
      </p>

      {/* ── Performance Comparison ──────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Performance Comparison Chart</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A fully customizable line chart that lets you plot any combination of your holdings and
        external tickers side by side on a normalized scale (all lines start at 100). This is ideal
        for seeing which of your positions has outperformed, or comparing your holdings to benchmarks
        like SPY, QQQ, or sector ETFs.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Controls</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Shared Performance Date Range</strong> — The page-wide 1D, 7D, 1M, 3M, 6M, YTD, 1Y,
          2Y, 3Y, 5Y through 10Y, All, and Custom choices update the summary cards, holding-return chart,
          comparison chart, scatter chart, and holdings summary together. All starts with
          the portfolio&apos;s first recorded trade; Custom accepts inclusive start and end dates.
          Every card displays its effective dates, every chart title shows From and To dates, and each holding also lists its held-period range.
          See <strong>What the range buttons measure</strong> below for the exact start each one resolves to.
        </li>
        <li>
          <strong>Portfolio &amp; Tickers dropdown</strong> — Select <strong>Entire Portfolio</strong>,
          individual holdings, or both. Use "All" to add the portfolio and every holding at once,
          or "Clear" to deselect everything. The portfolio line is a daily time-weighted return
          reconstructed from dated BUY/SELL quantities, so purchases and sales change its weights
          without being counted as investment performance. A current position without transaction
          history begins on its saved purchase date, or its import/snapshot date when no purchase
          date is available; it is never treated as owned since the ticker's first-ever quote.
          If a broker export begins with a DRIP or sale for a position that was already open, the
          missing opening quantity is reconciled backward from the current saved share count.
        </li>
        <li>
          <strong>External Tickers</strong> — Type any ticker symbols (e.g., <em>SPY QQQ VOO</em>)
          and click "Add" to include tickers you don't own. These are fetched live from Yahoo Finance.
          Added tickers are shown as a list; click "Clear" to remove them.
        </li>
        <li>
          <strong>Return Type</strong> — Choose <strong>Total Return</strong> (full dividend
          reinvestment), <strong>Price Only</strong>, <strong>Price + Divs</strong> (distributions
          held as cash), or <strong>Both</strong> to overlay Total Return and Price Only using
          matching colors and different line styles.
        </li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        All lines are normalized to 100 so that securities with different share prices can be
        directly compared. A dashed gray baseline at 100 marks the starting value. Hover over the
        chart for a unified tooltip showing all values at a given date.
      </p>

      {/* ── What the range buttons measure ──────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>What the Range Buttons Measure</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Each button sets only the <strong>start</strong> of the window. Every range ends at the latest
        <strong> market observation</strong> — a live quote when available today, otherwise the most recent
        close — so the end date never changes between buttons; only the start moves. Return is measured
        from the close on the start date, which makes that day the
        baseline rather than the first day of gain. Hovering any button shows the same detail in a tooltip.
      </p>
      <p style={{ marginBottom: '0.5rem', color: 'var(--text-dim-2)', fontSize: '0.9rem' }}>
        Worked example for a run on <strong>Monday, August 10, 2026</strong>:
      </p>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ fontSize: '0.85rem', minWidth: '620px' }}>
          <thead>
            <tr>
              <th style={{ padding: '0.4rem 0.75rem' }}>Button</th>
              <th style={{ padding: '0.4rem 0.75rem' }}>Start</th>
              <th style={{ padding: '0.4rem 0.75rem' }}>End</th>
              <th style={{ padding: '0.4rem 0.75rem' }}>How the start is derived</th>
            </tr>
          </thead>
          <tbody>
            {[
              ['1D', '8/7/2026', '8/10/2026', 'The previous trading session, not the previous calendar day. Resolved as the last two sessions, so a Monday correctly measures back to Friday instead of to a closed Sunday market.'],
              ['7D', '8/3/2026', '8/10/2026', 'Exactly 7 calendar days back, so always the same weekday as today. Calendar days, not trading days — the window spans 5–6 closes.'],
              ['1M', '7/10/2026', '8/10/2026', 'One calendar month back on the same day of the month, clamped to the last day in shorter months (3/31 → 2/28).'],
              ['3M', '5/10/2026', '8/10/2026', 'Three calendar months back on the same day of the month, clamped the same way.'],
              ['6M', '2/10/2026', '8/10/2026', 'Six calendar months back on the same day of the month, clamped the same way.'],
              ['YTD', '1/1/2026', '8/10/2026', 'January 1 of the current year. The baseline uses the final close on or before January 1, so the first trading session of the year is included in the YTD move.'],
              ['1Y', '8/10/2025', '8/10/2026', 'One calendar year back on the same month and day. February 29 falls back to February 28.'],
              ['5Y', '8/10/2021', '8/10/2026', 'Five calendar years back on the same month and day, with the same leap-day fallback.'],
              ['All', 'First recorded trade', '8/10/2026', "The portfolio's own earliest trade, purchase, or import date — never a benchmark's older quote history."],
              ['Custom', 'Whatever you enter', 'Whatever you enter', 'Both dates are inclusive. Dates before 1/1/1970 are treated as still being typed and are not sent.'],
            ].map(([button, start, end, derivation]) => (
              <tr key={button}>
                <td style={{ padding: '0.4rem 0.75rem', fontWeight: 600 }}>{button}</td>
                <td style={{ padding: '0.4rem 0.75rem', whiteSpace: 'nowrap' }}>{start}</td>
                <td style={{ padding: '0.4rem 0.75rem', whiteSpace: 'nowrap' }}>{end}</td>
                <td style={{ padding: '0.4rem 0.75rem' }}>{derivation}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p style={{ marginTop: '0.75rem', marginBottom: '1rem', color: 'var(--text-dim-2)', fontSize: '0.9rem' }}>
        Every preset is recalculated from the current date on each request, so the windows roll forward
        on their own — a year later, 1Y on 8/10/2027 resolves to 8/10/2026. Apart from 1D, the presets
        use the close on or before the computed start, even when that start lands on a weekend or
        holiday. The longer windows absorb that baseline adjustment; 1D is resolved by trading session
        so it measures the immediately preceding session instead.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Where the Measurement Starts and What the Scale Means</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Each external ticker is measured from its <strong>first available Yahoo Finance trading value within
        the selected period</strong>. Portfolio and holding lines cannot begin before the position was
        actually owned. Each line is reset to 100. The chart is therefore a relative
        performance index—not dollars, a score, your purchase price or cost basis, or an annualized return.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>100</strong> — unchanged from the ticker's starting value.</li>
        <li><strong>120</strong> — a cumulative gain of 20% over the displayed period.</li>
        <li><strong>140</strong> — a cumulative gain of 40% over the displayed period.</li>
        <li><strong>80</strong> — a cumulative loss of 20% over the displayed period.</li>
        <li><strong>50</strong> — a cumulative loss of 50% over the displayed period.</li>
        <li><strong>0</strong> — an effective loss of 100%.</li>
      </ul>
      <p style={{ marginBottom: '1rem', color: 'var(--text-dim-2)', fontSize: '0.9rem' }}>
        The requested window limits the measurement, but a holding cannot begin before it was
        actually owned. A newer holding may therefore begin at 100 later than the portfolio or
        benchmark, and its effective dates are shown in the holdings summary. In
        <strong>Total Return</strong> mode, Yahoo's adjusted-close history accounts for
        distributions as though reinvested; <strong>Price</strong> mode shows price movement without
        distributions. Extreme drops or jumps can sometimes reflect Yahoo data or corporate actions.
      </p>

      {/* ── Scatter Chart ───────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Total Return % vs. Yield on Cost Scatter</h3>
      <p style={{ marginBottom: '1rem' }}>
        A bubble scatter chart plotting each holding&apos;s selected-period return (Y-axis) against its
        current annual yield on cost (X-axis). Use the <strong>%</strong> / currency buttons to switch
        the Y-axis between percentage return and return dollars. Bubble size represents ending position
        value and color identifies the holding&apos;s category. This chart reveals
        the relationship between income generation and capital appreciation — holdings in the
        upper-right have both strong dividends and strong price growth. Hover over any bubble to
        see the ticker and exact values.
      </p>

      {/* ── Holdings Table ──────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Holdings Table — Period Total Return Summary</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A sortable table with a selectable <strong>Positions</strong> view for the selected Shared
        Performance Date Range. <strong>Holdings</strong> shows open positions, <strong>Closed
        Positions</strong> shows sales settled in the range, and <strong>Open + Closed Positions</strong>
        combines both legs by ticker. Click any column header to sort; click again to reverse. The
        footer totals use the corresponding view&apos;s period calculation.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Ticker</strong> — The symbol. Stays visible when you scroll the table sideways, including in Split View.</li>
        <li><strong>Category</strong> — Assigned category.</li>
        <li><strong>Cost/Share</strong> — Average purchase price of the shares still held. This is the figure Schwab labels Cost/Share, not the market price at the start of the range.</li>
        <li><strong>Price at Start / Current Price</strong> — The ticker&apos;s market close on the first and last day of that holding&apos;s effective range. For YTD the start is the last session on or before Jan 1. A range that ends today uses a live quote when available. These are market prices, not cost basis.</li>
        <li><strong>Start Value / End Value</strong> — The position&apos;s market value at its effective period boundaries.</li>
        <li><strong>Price Return / Price Ret %</strong> — Price movement while the position was held; trade cash flows are excluded.</li>
        <li><strong>Distributions</strong> — Broker-imported cash payments during the held period when available, with Yahoo market history as a fallback.</li>
        <li><strong>Total Return / Total Ret %</strong> — Price movement plus distributions, with percentage return calculated as a daily time-weighted return.</li>
        <li><strong>Effective Range</strong> — The exact first and last dates used for that holding.</li>
        <li><strong>RvY</strong> — Return vs. Yield. Compares selected-period Total Ret % to the holding&apos;s current yield or yield on cost. A toggle in the column header switches between <strong>CYld</strong> and <strong>YOC</strong>; the label is <strong>Good</strong> when return exceeds the yield scaled to the same window and <strong>Poor</strong> when it does not.</li>
        <li><strong>Closed / Open + Closed views</strong> — The realized view groups sales by ticker; click the expand arrow to inspect the individual sell lots. The combined view shows open, realized, distribution, and net return columns side by side.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>
        Orange Start Value Warning and Repair
      </h3>
      <p style={{ marginBottom: '0.75rem' }}>
        An orange Start Value means the saved holding contains more shares than the complete recorded
        BUY/SELL ledger accounts for. Total Return reconciles the difference backward as an inferred
        opening lot so it can still replay performance. The flag therefore means <strong>the displayed
        value depends on incomplete transaction history</strong>; it does not automatically mean Start
        Value is overstated. For example, a broker export that begins with DRIPs and sales may simply
        omit the original purchase.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        Click the warned value to open the ticker&apos;s transactions. Use <strong>Record the opening
        lot</strong> only after confirming that an original purchase or transfer-in is missing. Owner and
        Aggregate views identify the account that owns the ledger but require you to select that account
        before writing. The created BUY uses the day before the first saved transaction and that day&apos;s
        market close as estimates; it remains editable and deletable.
      </p>
      <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
        <strong>The repair guarantees share reconciliation, not a correct Start Price or Start Value.</strong>
        It makes recorded buys minus sells equal the saved share count. It cannot validate the saved count,
        detect every duplicate or missing transaction, or prove the estimated opening date and purchase
        price. Start Price is independent market data at the selected range boundary. Start Value may remain
        unchanged because the replay was already pricing the same inferred shares; the warning clears because
        the assumption became a transaction, not because the repair independently verified the value. You do
        not need the entire lifetime history for a recent Start Value if the current share count and every
        trade, transfer, and split from that recent start through today are complete.
      </div>

      {/* ── How to Use ──────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>
          <strong>Check the summary strip first</strong> — Total Return % gives you performance for
          the selected range in a single number. Compare it with SPY over its displayed effective dates.
        </li>
        <li>
          <strong>Use the bar chart</strong> to quickly see which holdings are dragging returns over
          the selected period. Negative red bars are candidates for review.
        </li>
        <li>
          <strong>Build a comparison chart</strong> by selecting a few key holdings plus SPY and QQQ
          as external tickers. Set the period to 1Y or 5Y and switch to "Total Return" mode to see
          the true long-term performance including dividends.
        </li>
        <li>
          <strong>Use the scatter chart</strong> to find your best all-round performers — tickers
          with both high yield on cost and strong total return sit in the upper-right quadrant.
        </li>
        <li>
          <strong>Sort the table by Total Ret %</strong> to rank holdings from best to worst over
          the selected period. This helps identify underperformers worth reviewing.
        </li>
        <li>
          <strong>Compare Price Ret % vs Total Ret %</strong> in the table — a big gap between the
          two means dividends are doing a lot of the heavy lifting for that position.
        </li>
      </ol>
    </div>
  )
}

export function GainsLossesHelp() {
  return (
    <div>
      <h2>Gains & Losses</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Gains & Losses page provides a complete picture of your investment profit and loss
        across both open (unrealized) and closed (realized) positions. It separates price-only
        gain/loss from figures that include dividends, and it now separates two measurements that
        must not be confused: selected-period Tracker Total Return and lifetime cost-basis G/L.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/gains-losses/gains-losses-current.png" alt="Current Gains and Losses page" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      {/* ── Category Filter ─────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Category Filter</h3>
      <p style={{ marginBottom: '1rem' }}>
        If you have categories defined, a dropdown appears at the top. Select one or more top-level
        categories or sub-categories to filter all summary cards, tables, and charts to just those
        holdings. Choices are combined with <strong>OR</strong>; selecting a whole category supersedes
        its sub-category choices. "All Holdings" is the default.
      </p>

      <p style={{ marginBottom: '1rem' }}>
        The top navigation&apos;s <strong>Basis</strong> selector changes the lifetime cost-basis cards and
        lifetime table columns between <strong>Original cost</strong> and <strong>Broker adjusted cost</strong>
        when an adjusted figure is available. It does not change the selected-period Tracker Total Return
        calculation, which is based on the transaction-aware performance ledger.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Shared Performance Date Range</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The 1D, 7D, 1M, 3M, 6M, YTD, 1Y, 2Y, 3Y, 5Y through 10Y, All, and Custom buttons use the same saved range as
        Dashboard, Growth, and Total Return. The selected-period
        cards, the <strong>Tracker TR %</strong> holding column, and the performance charts all come from
        the exact same transaction-aware endpoint as Total Return. With the same account, holdings
        filter, and effective dates, <strong>Tracker Total Return %</strong> should match after the close.
        Separately read live quotes can differ intraday.
      </p>
      <p style={{ marginBottom: '1rem', color: 'var(--text-dim-2)', fontSize: '0.9rem' }}>
        1D means the move since the previous trading close, so Monday measures from Friday and market
        holidays are skipped. YTD uses the final close on or before January 1, so the first market session&apos;s
        move is included. Custom dates are inclusive. Hover any range button for its precise rule.
      </p>

      {/* ── Summary Cards ───────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Summary Cards</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The first strip is labeled with the active date filter (<strong>YTD</strong>, <strong>1Y</strong>,
        <strong>1M</strong>, and so on). Those cards are selected-period tracker performance: Start Value,
        End Value, Account Value when reconciliation data is available, Price Return, Distributions,
        Total Return dollars, and Tracker Total Return %. Start Value and End Value are holdings-only
        figures; Account Value adds cash and open option marks for comparison with broker net liquidating
        value. They use the same calculation as Total Return; separately read live quotes can differ
        intraday. Changing the Shared Performance Date Range retitles this strip and recomputes the cards.
        The next two rows sit under a fixed <strong>Lifetime</strong> heading and do not follow that filter:
      </p>
      <h4 style={{ marginBottom: '0.4rem' }}>Top Row — Unrealized (Open Positions)</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Total Invested</strong> — Sum of all purchase values for positions you still hold.</li>
        <li><strong>Current Value</strong> — Today's market value of those positions.</li>
        <li><strong>Unrealized Price G/L</strong> — Capital gain or loss only (Current Value minus Total Invested). Does not include dividends. Red if negative, green if positive.</li>
        <li><strong>Unrealized Total G/L</strong> — Price G/L plus all dividends received on open positions. A position can be red on price but green on total if dividends more than offset the price decline.</li>
        <li><strong>Total Profit</strong> — complete lifetime accounting: unrealized price G/L plus every recorded dividend plus realized price G/L, across both open and fully sold positions. Cash is excluded. The percent is versus cost basis. This is not the Dashboard Holdings overview <strong>Total profit</strong>, which covers open holdings only and counts dividends and realized results from when the oldest remaining lot was bought.</li>
      </ul>
      <h4 style={{ marginBottom: '0.4rem' }}>Bottom Row — Realized & Combined</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Realized Price G/L</strong> — Capital gain or loss from positions you have sold (sell proceeds minus cost basis). Sourced from SELL transactions recorded via the Holdings transaction system.</li>
        <li><strong>Realized Total G/L</strong> — Realized Price G/L plus all dividends collected on those tickers while you held them. Even a position sold at a price loss can show a positive Total G/L if enough dividends were collected.</li>
        <li><strong>Combined Price G/L</strong> — Unrealized Price G/L + Realized Price G/L. Your overall capital-only profit/loss across all positions, open and closed.</li>
        <li><strong>Combined Total G/L</strong> — Unrealized Total G/L + Realized Total G/L. This is a lifetime accounting total including all recorded dividends, not a selected-period time-weighted return.</li>
      </ul>

      {/* ── Tabs ─────────────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Data Tabs</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Three tabs let you drill into the detail behind the summary numbers. All tables are sortable
        by clicking any column header.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Unrealized Tab</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        One row per holding you currently own. Shows each position's cost basis, current value,
        and gain/loss broken into price-only and total (with dividends). Click the small arrow
        (&#9654;) beside a ticker to see what is behind the total: <strong>Open lots</strong> lists
        each purchase still held with its own cost basis, market value, and G/L, and
        <strong> Transaction history</strong> shows every buy, sell, and dividend. Both are read-only
        here and sort by any column heading; <strong>Manage transactions</strong> opens the ticker on
        the Holdings page for editing.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Ticker / Description</strong> — The holding and its name.</li>
        <li><strong>Shares</strong> — Number of shares held.</li>
        <li><strong>Price Paid</strong> — Average cost per share.</li>
        <li><strong>Curr Price</strong> — Current market price per share.</li>
        <li><strong>Invested</strong> — Total cost basis (Shares x Price Paid).</li>
        <li><strong>Curr Value</strong> — Current market value (Shares x Curr Price).</li>
        <li><strong>Price G/L</strong> — Unrealized capital gain/loss in dollars.</li>
        <li><strong>Price G/L %</strong> — Price G/L as a percentage of Invested.</li>
        <li><strong>Divs Rcvd</strong> — Total dividends received while holding this position.</li>
        <li><strong>Lifetime Total G/L / Lifetime G/L %</strong> — Cost-basis price G/L plus all recorded dividends, in dollars and as a percentage of Invested.</li>
        <li><strong>Tracker TR % / Effective Range</strong> — Transaction-aware selected-period return and the actual market dates used. Tracker TR % is the directly comparable figure.</li>
        <li><strong>RvY</strong> — Return vs. Yield. Compares Tracker TR % to the holding's dividend yield. <strong>Good</strong> (green) when total return exceeds yield; <strong>Poor</strong> (red) when yield exceeds total return. A toggle in the column header switches between <strong>CYld</strong> (current yield, default) and <strong>YOC</strong> (yield on cost). See the Dashboard help section for a full explanation.</li>
      </ul>
      <p style={{ marginBottom: '1rem', color: 'var(--text-dim-2)', fontSize: '0.9rem' }}>
        A Portfolio Total footer row sums key columns across all holdings.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Realized Tab</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Sales settled inside the selected range, sourced from SELL transactions recorded in the Holdings
        page. Rows are grouped by ticker; click the expand arrow to inspect the individual sell lots when
        a ticker has more than one sale. The group row shows the combined cost basis, proceeds, distributions,
        and gain/loss for that ticker. Sorting a column orders the individual sells under an expanded
        ticker as well as the ticker rows.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Ticker</strong> — The symbol sold.</li>
        <li><strong>Sell Date</strong> — Date the sale was executed; individual dates appear in the expanded lot details.</li>
        <li><strong>Buy Price</strong> — Average cost per share at time of purchase.</li>
        <li><strong>Sell Price</strong> — Price per share received on sale.</li>
        <li><strong>Shares</strong> — Number of shares sold.</li>
        <li><strong>Cost Basis</strong> — Total cost (Buy Price x Shares).</li>
        <li><strong>Proceeds</strong> — Total received (Sell Price x Shares).</li>
        <li><strong>Price G/L</strong> — Capital gain or loss (Proceeds minus Cost Basis).</li>
        <li><strong>Price G/L %</strong> — Price G/L as a percentage of Cost Basis.</li>
        <li><strong>Divs Rcvd</strong> — Total dividends collected on this ticker while you held it.</li>
        <li><strong>Total G/L</strong> — Price G/L + Dividends Received. Shows your true profit including income.</li>
        <li><strong>Total G/L %</strong> — Total G/L as a percentage of Cost Basis.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Combined Tab</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        One row per ticker across both open and closed positions. Shows unrealized, realized, and
        net figures side by side so you can see the full history of each ticker. The arrow beside a
        ticker opens its lots: an open position shows its open lots with the complete buy, sell and
        dividend history one click away, and a fully closed position opens straight onto that history.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Ticker / Description</strong> — The symbol and name.</li>
        <li><strong>Status</strong> — "Open" (still held), "Closed" (fully sold), or "Open + Closed" (partially sold).</li>
        <li><strong>Unreal. Price G/L</strong> — Unrealized capital gain/loss on remaining shares.</li>
        <li><strong>Unreal. Divs</strong> — Dividends received on remaining shares.</li>
        <li><strong>Unreal. Total G/L</strong> — Unrealized price G/L + unrealized dividends.</li>
        <li><strong>Real. Price G/L</strong> — Realized capital gain/loss from sold shares.</li>
        <li><strong>Real. Divs</strong> — Dividends collected while holding the sold shares.</li>
        <li><strong>Real. Total G/L</strong> — Realized price G/L + realized dividends.</li>
        <li><strong>Net Price G/L</strong> — Unrealized + Realized price G/L combined.</li>
        <li><strong>Net Divs</strong> — Total dividends across open and closed positions.</li>
        <li><strong>Net Total G/L</strong> — The bottom line: total profit/loss from this ticker including all capital gains and dividends, open and closed.</li>
      </ul>

      {/* ── Charts ───────────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Charts</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the lifetime table, the charts use the Shared Performance Date Range at the top and print
        the selected From and To dates directly in every chart title.
        Market data is fetched live, while dated buys and sells keep external cash flows from being
        counted as investment performance.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Cumulative G/L Over Time</strong> — Two area lines showing your portfolio's running
          Price Return (blue) and Tracker Total Return (green) over the selected period. The green line
          is the same index used on Total Return, shifted from a 100 baseline to a 0% baseline.</li>
        <li><strong>Price G/L vs Total G/L by Ticker</strong> — Horizontal grouped bar chart comparing
          each ticker's price-only and Tracker Total Return side by side over the shared period.</li>
        <li><strong>Winners vs Losers</strong> — Vertical bar chart ranking every ticker by Total G/L.
          Green bars are winners, red bars are losers. Sorted from highest to lowest so your best
          and worst performers are immediately visible.</li>
        <li><strong>Realized Gains Timeline</strong> — Appears only if you have sold positions. Shows
          only sales whose sell date is inside the selected performance range.</li>
      </ul>
      <p style={{ marginBottom: '1rem', color: 'var(--text-dim-2)', fontSize: '0.9rem' }}>
        Chart returns and labels are rounded to two decimals. A 500% or larger move also produces a
        percentage-outlier warning with the period dollars and lifetime G/L. This is especially important
        for failed or sub-cent securities: a quote moving from $0.00001 to $0.00010 is +900% for that
        short window even though the investment may still be down about 99% from its cost basis.
      </p>

      {/* ── How to Use ──────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>
          <strong>Check the summary cards first</strong> — Compare Price G/L to Total G/L in each
          the selected-period Tracker Total Return cards with the separately labeled lifetime G/L cards.
        </li>
        <li>
          <strong>Use the Combined tab</strong> to see each ticker's full history across both open
          and closed positions. Net Total G/L is a lifetime accounting figure, not a period return.
        </li>
        <li>
          <strong>Sort the Unrealized table by Total G/L %</strong> to find your best and worst
          lifetime cost-basis positions, or by Tracker TR % for the selected-period comparison.
        </li>
        <li>
          <strong>Compare the two bar chart series</strong> — the gap between a ticker&apos;s Price Return
          and Tracker Total Return bars is the selected-period contribution from distributions.
        </li>
        <li>
          <strong>Record sales via transactions</strong> in the Holdings page to populate the
          Realized tab. Without SELL transactions recorded, the Realized section will show $0.
        </li>
        <li>
          <strong>Use category filters</strong> to compare gains/losses across different segments
          of your portfolio (e.g., equity ETFs vs. income ETFs).
        </li>
      </ol>

      {/* ── Key Concepts ────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Key Concepts</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Price G/L vs Total G/L</strong> — Price G/L is capital appreciation only. Total G/L
          adds dividends received. For income-focused portfolios, the difference can be dramatic — a
          position down 10% on price might be up 15% on total return after years of dividends.</li>
        <li><strong>Unrealized vs Realized</strong> — Unrealized is paper profit/loss on positions
          you still hold. Realized is locked-in profit/loss from positions you have sold. Combined
          gives you the full picture.</li>
        <li><strong>Owner profile</strong> — When viewing the Owner profile, realized gains include
          SELL transactions from all sub-profiles (individual accounts), giving you the consolidated view.</li>
      </ul>
    </div>
  )
}

export function SafeWithdrawalHelp() {
  return (
    <div>
      <h2>Safe Withdrawal Amount</h2>
      <p style={{ marginBottom: '1rem' }}>
        This page compares your current estimated monthly dividend income to a configurable percent-of-cost withdrawal rule
        (default 8%). It is a quick planning view, not a Monte Carlo retirement model.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/safe-withdrawal/Screenshot 2026-05-09 101918.jpg" alt="Safe Withdrawal Rate calculator" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>What It Shows</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>N% of Cost / Week, Month, Year</strong> — withdrawal amounts at the selected percent of original cost basis.</li>
        <li><strong>Est Monthly Dividends</strong> — current estimated monthly income from the selected holdings.</li>
        <li><strong>Break-even % (Portfolio YoC)</strong> — aggregate yield on cost for the selected holdings. Any withdrawal rate above this eats into principal. The card turns <span style={{ color: 'var(--p-4ade80)' }}>green</span> when your selected percent is below break-even and <span style={{ color: 'var(--neg)' }}>red</span> when it exceeds it.</li>
        <li><strong>Yield on Cost / Current Yield</strong> — side-by-side context for each holding.</li>
        <li><strong>Sustainable flag</strong> — highlights holdings where current income meets or exceeds the selected percent-of-cost target.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Filters and Table</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Percent of Cost dropdown</strong> — pick any rate from 1% to 30% (default 8%). All column labels, row amounts, totals, and the break-even comparison recalculate live.</li>
        <li><strong>Category filter</strong> — focus the view on one or more categories. Break-even % reflects only the filtered holdings.</li>
        <li><strong>Holdings table</strong> — shows each ticker's cost basis, estimated monthly dividends, yield on cost, current yield, sustainability status, and the percent-of-cost comparison.</li>
        <li><strong>Totals row</strong> — rolls up the selected holdings so you can compare your portfolio-level income vs. the chosen benchmark.</li>
      </ul>
    </div>
  )
}

export function WatchlistHelp() {
  return (
    <div>
      <h2>Watchlist</h2>
      <p style={{ marginBottom: '1rem' }}>
        Watchlists are named lists of tickers you are researching. You can keep more than one.
        The list badged <strong>Home</strong> is the one that can also appear on the Dashboard.
        The page opens from what is already saved. Price, yield, dividend growth, and NAV
        readings fill in afterward. A blank cell means that figure is not available yet.
        It is not a zero.
      </p>

      <HelpScreenshot
        src="./help-screenshots/watchlist/empty.png"
        alt="Empty Watchlists page with a New Watchlist button"
        caption="With no lists yet, New Watchlist starts a three-step setup."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Creating a list</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Click <strong>+ New Watchlist</strong>. Name the list and, if you want, add a short description.</li>
        <li>Pick an icon and an accent color. The preview shows how the list pill will look.</li>
        <li>Search for symbols and click <strong>+ Add</strong>, or choose <strong>Skip</strong> and add them later. Then click <strong>Create</strong>.</li>
      </ol>
      <HelpScreenshot
        src="./help-screenshots/watchlist/create-name.png"
        alt="Create Watchlist step with a name and optional description"
        caption="Step 1 is the name and an optional description."
      />
      <HelpScreenshot
        src="./help-screenshots/watchlist/customize.png"
        alt="Customize step with icon choices, accent colors, and a preview of the list"
        caption="Step 2 sets the icon and color used on the list pill."
      />
      <HelpScreenshot
        src="./help-screenshots/watchlist/add-stocks.png"
        alt="Add Stocks search showing TDAQ as the TappAlpha Innovation 100 ETF"
        caption="Search resolves the ticker you typed. TDAQ is the TappAlpha Innovation 100 fund."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>The list</h3>
      <p style={{ marginBottom: '1rem' }}>
        Pills along the top switch lists. <strong>+ Add Stocks</strong> searches again.
        The pencil edits the name, description, icon, color, and whether this list is shown on Home.
        The trash can deletes the whole list after you confirm. Symbol and Name stay put while you scroll the other columns.
        Click a symbol for its one-year price and total-return chart.
      </p>
      <HelpScreenshot
        src="./help-screenshots/watchlist/list.png"
        alt="A watchlist table with symbol, price, daily change, yield, dividend growth, and actions"
        caption="The table is usable as soon as the symbols are listed. Market columns fill in after that."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Columns</h3>
      <p style={{ marginBottom: '0.5rem' }}>Click a column header to sort.</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Symbol</strong> — Ticker. Click it to open the one-year chart.</li>
        <li><strong>Name</strong> — Fund or company name.</li>
        <li><strong>Price</strong> — Latest market price.</li>
        <li><strong>Daily</strong> — Price change since the previous close.</li>
        <li><strong>Yield</strong> — Distribution yield. An official issuer rate is used when that fund publishes one. Otherwise the figure is the last year of dividends divided by price. <strong>Edit</strong> can type a manual yield, which is marked with *.</li>
        <li><strong>5Y Div Growth</strong> — Annualized growth from the last five full years of dividends. Newer funds stay blank.</li>
        <li><strong>Next Ex-Date</strong> — The next ex-dividend date still ahead of today.</li>
        <li><strong>AUM</strong> — Assets under management.</li>
        <li><strong>1Y Return</strong> — Price change from the close about one year ago to the latest close. This is a price return, and it stays on the number once that history is in. It does not fall back to zero.</li>
        <li><strong>NAV Signal</strong> — Bullish, Neutral, or Bearish from the saved NAV-erosion bands, for funds that are tested against a benchmark.</li>
        <li><strong>NAV Erosion</strong> — Low, Medium, or High probability that the income wrapper is losing price faster than its distributions justify.</li>
        <li><strong>Notes</strong> — Click the note, or use <strong>Edit</strong>, to write why you are watching the ticker.</li>
        <li><strong>Actions</strong> — <strong>Edit</strong> changes the note, a manual yield, and the NAV test settings. <strong>Remove</strong> takes the symbol off this list.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Home</h3>
      <p style={{ marginBottom: '1rem' }}>
        The Dashboard can show the Home list as a card with Symbol, Name, Price, Daily, and Yield. The card is off
        until you tick <strong>Show the watchlist on the Dashboard</strong> on this page, and while it is hidden it makes no requests,
        so it adds nothing to Dashboard load time. The card has its own <strong>Hide</strong> link.
        Editing the Home list here updates the card. If you delete the Home list, the next list takes its place.
        The card&apos;s yield is annualized from the distributions the fund actually paid, falling back to
        Yahoo&apos;s quoted yield only when there is no payment history.
      </p>
    </div>
  )
}

export function RetirementReadinessHelp() {
  return (
    <div>
      <h2>Retirement Readiness</h2>
      <p style={{ marginBottom: '1rem' }}>
        <strong>What this screen shows:</strong> after employment, pensions, Social Security, annuities, and
        other recurring income pay their share of your monthly bills, would the selected portfolio&apos;s
        <em> after-tax distributions</em> cover the remaining gap—and cover it with your selected safety
        buffer? Current Monthly Income is the imported holdings estimate. Good Market and Bear Market
        income are separate projected values under your stated assumptions. This is a monthly planning
        model, not a prediction or a withdrawal recommendation. <strong>MEPB</strong> stands for
        <strong> Monthly Expense Protection Buffer</strong>: the multiple of portfolio-paid monthly expenses
        you want income to cover as a safety margin.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Core Inputs</h3>
      <HelpScreenshot
        src="./help-screenshots/retirement-readiness/01-inputs-panel.png"
        alt="Critical Monthly Inputs, Non-Investment Monthly Inflows, and Passive Income Assumptions input panels"
        caption="All three input groups, top to bottom: Core Inputs, Non-Investment Inflows, Passive-Income Assumptions."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Monthly Expenses</strong> - how much cash you need every month to live on. This is the baseline income target. It comes from <strong>Expenses this month</strong> on Cash Flow &amp; Sustainability and updates automatically each time you open this page. You can still edit it here for a what-if; returning to the page restores the plan.</li>
        <li><strong>MEPB Ratio</strong> - your Monthly Expense Protection Buffer safety multiplier. It is applied to the expenses the <em>portfolio</em> must pay after non-investment inflows, not to total expenses. If that remainder is $4,500 and MEPB is 3, the stressed-income target is $13,500 per month.</li>
        <li><strong>Excess Withdrawn %</strong> - the share of good-market income above portfolio-paid expenses that goes into the cash reserve instead of being reinvested.</li>
        <li><strong>Excess Reinvested %</strong> - the share of that same surplus eligible for reinvestment. The two percentage controls are independent; the model removes the withdrawal share first, so entering totals above 100% does not spend more than the available surplus.</li>
        <li><strong>Cash Reserve</strong> - cash you already have set aside outside the portfolio for shortfalls or emergencies.</li>
        <li><strong>Cash Target Months</strong> - how many months of expenses you want in reserve. If expenses are $4,500 and this is 6, the target reserve is $27,000.</li>
        <li><strong>Years</strong> - how far forward the model projects income, expenses, surplus reinvestment, NAV, and cash reserve. Each year contains twelve compounding monthly steps.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Non-Investment Inflows</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Employment Income, Company Pension, Gov. Pension / Social Security, Annuities, and Other Recurring</strong> - monthly gross inflows outside the portfolio. When a Cash Flow &amp; Sustainability plan exists for the selected portfolio, the screen averages its twelve-month schedule into these boxes so quarterly and annual items are normalized.</li>
        <li><strong>Indexing Factor %</strong> - annual growth applied to those after-tax inflows as the model moves forward.</li>
        <li><strong>Inflows Tax Rate %</strong> - tax applied to the combined non-investment inflows. A connected cash-flow plan supplies its blended rate.</li>
        <li><strong>Portfolio Must Pay</strong> = max(0, monthly expenses - after-tax non-investment inflows). This is the denominator for the coverage ratios and MEPB target.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Passive-Income Assumptions</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Portfolio Book NAV</strong> - starting capital used by the projection. Zero means use the current value of the selected holdings.</li>
        <li><strong>Target Yield Good %</strong> - annual good-market distribution yield. Good-market income before tax = book NAV × target yield ÷ 12; after-tax income then applies Investment Tax %.</li>
        <li><strong>NAV Erosion %</strong> - annual amount treated as capital erosion that must be replenished. The model reserves book NAV × NAV erosion % ÷ 12 each month.</li>
        <li><strong>Bear Decline %</strong> - the one-time stress reduction to NAV for the bear snapshot. Bear NAV = book NAV × (1 - bear decline %).</li>
        <li><strong>Bear Yield %</strong> - annual yield used with the stressed NAV. In the monthly projection, bear distributions use the current projected NAV after that decline.</li>
        <li><strong>Investment Tax %</strong> - tax applied to good and bear portfolio distributions before the model calculates excess, reinvestment, or withdrawals.</li>
        <li><strong>Income Haircut %</strong> - an additional conservative reduction to bear after-tax income for distribution volatility. Bear protected income = bear income before tax × (1 - investment tax %) × (1 - income haircut %).</li>
        <li><strong>Direct Contribution</strong> - new outside money added to the portfolio every month, separate from reinvested distributions.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Projection Mechanics and Stress Case</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Expense Inflation %</strong> - annual rate at which monthly expenses increase. The model converts it to a monthly compound rate: (1 + annual inflation)<sup>1/12</sup> - 1.</li>
        <li><strong>Minimum reinvestment</strong> - not a separate input: every month it is book NAV × (NAV erosion % + positive expense inflation %) ÷ 12. It combines the reinvestment reserve for erosion with the reserve intended to preserve purchasing power against inflation.</li>
        <li><strong>Cash reserve</strong> - bear shortfalls draw down cash; good-market excess sent to cash builds it. The model does not sell portfolio shares to refill it.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>How the Monthly Projection Works</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Expenses and inflows</strong> - each month, expenses grow at the monthly inflation rate and after-tax non-investment inflows grow at the monthly indexing rate. Net expenses are never below zero.</li>
        <li><strong>Good-market surplus</strong> = max(0, good after-tax income - net expenses). The withdrawal portion first goes to cash. The remaining surplus can be reinvested, alongside the minimum reinvestment reserve, but actual reinvestment never exceeds that month&apos;s good-market income.</li>
        <li><strong>Bear shortfall</strong> = max(0, net expenses - bear after-tax income). It reduces the cash reserve up to the cash available. A bear scenario does not add cash withdrawals to NAV.</li>
        <li><strong>Book NAV</strong> increases by direct contributions and actual reinvestment. <strong>Current NAV</strong> also subtracts the monthly NAV-erosion reserve and never falls below zero. These projected values drive later months&apos; distributions.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Results, Status, and Displays</h3>
      <HelpScreenshot
        src="./help-screenshots/retirement-readiness/02-status-and-coverage.png"
        alt="Retirement Readiness header with the readiness badge and the row of coverage stat tiles including Current Monthly Income, Good and Bear Market After Tax, Cash Target, and Cash Runway"
        caption="The readiness badge (top right) and every coverage stat tile, including the redesigned Cash Runway tile."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Current Monthly Income</strong> - annual estimated distributions from the selected holdings ÷ 12. It is an imported snapshot, distinct from the target-yield projection.</li>
        <li><strong>Good / Bear Market After Tax</strong> - projected monthly income under the target-yield and bear assumptions. Bear income includes the NAV decline, tax, and income haircut.</li>
        <li><strong>Good / Bear Buffer Ratio</strong> - corresponding after-tax portfolio income ÷ portfolio-paid expenses. A value of 1.00× covers that expense remainder; a value at or above the MEPB ratio reaches the safety target.</li>
        <li><strong>Buffer Gap</strong> - max(0, MEPB target - bear protected income): the additional stressed monthly income required for the selected buffer.</li>
        <li><strong>Cash Target</strong> - monthly expenses × Cash Reserve Months. <strong>Cash Runway</strong> = current cash reserve ÷ current bear shortfall (bear-market income after tax minus portfolio-paid expenses): how long the reserve would last if that shortfall continued every month. It displays <strong>No Shortfall</strong>, with the bear-market cushion in dollars, when bear-market income already covers portfolio-paid expenses on its own — the reserve isn&apos;t being drawn down. Either way it is one input into readiness, not a standalone verdict that savings are sufficient for retirement; that judgment is the readiness badge below.</li>
        <li><strong>Readiness badge</strong> - <strong>Covered</strong> means after-tax non-investment inflows (pensions, Social Security, etc.) pay all expenses on their own, so the portfolio isn&apos;t required at all — a different condition from Cash Runway&apos;s No-Shortfall state, which is about the bear-market shortfall specifically. <strong>Ready</strong> means bear income reaches MEPB and the cash target is met (or no current bear shortfall exists). <strong>Close</strong> means the bear case or good-market case reaches MEPB. <strong>Building</strong> means bear income covers portfolio-paid expenses but not MEPB. <strong>Risky</strong> means bear income is short and current cash runway is under twelve months.</li>
      </ul>

      <HelpScreenshot
        src="./help-screenshots/retirement-readiness/03-passive-income-and-metrics.png"
        alt="Passive Income Calculations and Important Monthly Metrics panels showing the monthly formula outputs and 3-year averages"
        caption="Passive Income Calculations (left) and Important Monthly Metrics (right)."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Passive Income Calculations</strong> - shows the starting values and monthly formula outputs before the projection begins. “After Tax and Minimum Reinvestment” is the good-market income left after its planning reinvestment reserve.</li>
        <li><strong>Important Monthly Metrics</strong> - shows the present buffer math plus averages over the first 36 modeled months. “Excess After Expenses &amp; Reinvest” is income left after net expenses and minimum reinvestment; “3Y Avg Annual Withdrawals” combines projected cash transfers and portfolio-paid expenses.</li>
      </ul>

      <HelpScreenshot
        src="./help-screenshots/retirement-readiness/04-trend-and-milestones.png"
        alt="Passive Income - MEPB Trend Lines chart plotting expenses and income scenarios over the projection, next to the Milestones panel"
        caption="The trend chart (left) and Milestones (right)."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Trend lines</strong> - plots total expenses, net expenses after inflows, good after-tax income, bear after-tax income, and the MEPB target for every modeled month.</li>
        <li><strong>Milestones</strong> - the first month bear income covers net expenses, the first month it reaches MEPB, the first month cash is exhausted by a bear shortfall, and ending monthly values. “Not in horizon” means the event does not occur during the selected years.</li>
      </ul>

      <HelpScreenshot
        src="./help-screenshots/retirement-readiness/05-yearly-projection.png"
        alt="Yearly Projection table with one row per modeled year showing Book NAV, Current NAV, income, expenses, coverage ratios, and cash reserve"
        caption="Yearly Projection, the audit trail's summary view. The Monthly MEPB Projection Table beneath it isn't pictured — it runs 25 columns wide and scrolls horizontally the same way in the app."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Yearly and Monthly Projection tables</strong> - the audit trail. Yearly rows use ending monthly values for NAV, income, expenses, ratios, and cash, while annual surplus/reinvestment/cash-transfer columns are totals. The detailed table shows every monthly formula output and inserts a total row after each year.</li>
      </ul>

      <HelpScreenshot
        src="./help-screenshots/retirement-readiness/06-top-income-sources.png"
        alt="Top Income Sources table listing the largest holdings by current monthly income, with value, stress income, yield, and income share"
        caption="Top Income Sources, ranked by current monthly income."
      />
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Top Income Sources</strong> - the 15 holdings with the largest current monthly estimated distributions. Stress Income applies the overall bear-to-current-income factor, so it is an allocation aid rather than an independent ticker forecast.</li>
      </ul>
    </div>
  )
}

export function CashFlowCalendarHelp() {
  const list = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }
  const heading = { color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }
  return (
    <div>
      <h2>Cash Flow Calendar</h2>
      <HelpScreenshot
        src="./help-screenshots/cash-flow/cash-flow-calendar.png"
        alt="Cash Flow Calendar: starting cash and minimum balance, the four summary cards, the December calendar with each day's opening cash, money in, bills and closing cash, and the selected-day panel"
        caption="The calendar with an example starting balance of 10,000. Amounts are hidden with Privacy Mode, and the selected day has no bills."
      />
      <h3 style={heading}>Income Stress Test &amp; Cash Runway</h3>
      <p>Choose Test cash runway on the calendar or open it from Portfolio. Adjust a payout for one ticker or all distributions, suspend payments, pause reinvestment, add expenses or model a market decline. To use historical assumptions, run a scenario in Diversification → Stress Test and choose Send last run to Cash Flow Calendar.</p>
      <p>Runway counts complete days before the first negative closing balance. 90+ means cash stayed nonnegative throughout the forecast. Your minimum can be higher than zero. Extra cash needed is the amount that would keep every closing balance, including today’s, at or above that minimum. Monthly totals cover only dates inside the forecast. Reset scenario clears temporary changes.</p>
      <HelpScreenshot
        src="./help-screenshots/cash-flow/income-stress-test.png"
        alt="Income Stress Test with a 25% payout cut on all distributions: the Test a change panel, the Cash runway, First below minimum, Extra cash needed and Change in closing cash cards, the monthly surplus or deficit table, and the calendar"
        caption="A 25% cut to every distribution, tested against an example starting balance of 10,000. Amounts are hidden with Privacy Mode."
      />
      <p style={{ marginBottom: '1rem' }}>
        <strong>Will I have cash available when a bill is due?</strong> The calendar starts from today&apos;s
        closing cash and plays the next 90 days forward, one day at a time, adding every deposit and subtracting
        every bill on the day it happens. A month can end with a surplus even when the account runs short in the
        middle of it, because a large bill can land before the income that covers it. This screen shows that low
        point and the bills and deposits that explain it.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Help on the page:</strong> select <strong>? How this works</strong> at the top of the calendar, or
        <strong> How are these numbers calculated?</strong> at the bottom, to open a panel that explains every
        number using your own forecast, with the math written out. Select <strong>Hide help</strong> to close it.
        Whether it is open is remembered on this device.
      </p>

      <h3 style={heading}>What goes in</h3>
      <ul style={list}>
        <li><strong>Closing cash today</strong> - where the forecast starts. It is filled in from the recorded cash
          for the selected portfolio, and the line under the settings shows the date it was recorded. If cash
          distributions have been paid since that date, the line says how much, because they may not be in the
          recorded figure yet. Type your real balance if it differs; the edit is not saved.</li>
        <li><strong>Minimum balance</strong> - the cushion you never want to drop under, such as an overdraft buffer.
          It only decides which days are flagged; it does not change any amounts. It is remembered on this device
          for each portfolio.</li>
        <li><strong>Bills</strong> - unpaid bills from Cash Flow &amp; Sustainability, taken out on their
          <strong> Pay by</strong> date, not their due date. A bill whose Pay by date has passed but is still unpaid
          lands on the first day of the forecast. Bills marked paid are left out.</li>
        <li><strong>Other income</strong> - scheduled income from the same plan, after its tax and deductions.</li>
        <li><strong>Dividends</strong> - pay dates from the Dividend Calendar for positions that pay cash, less the
          plan&apos;s portfolio income tax. Reinvested (DRIP) positions are left out, account by account, because
          that money never reaches your cash. A projected date or amount is marked <strong>~</strong> as an estimate.</li>
      </ul>

      <h3 style={heading}>The four summary numbers</h3>
      <ul style={list}>
        <li><strong>Closing balance</strong> - cash left at the end of the last forecast day:
          starting cash + all money in − all money out.</li>
        <li><strong>Net cash flow</strong> - how much the balance grows or shrinks over the 90 days:
          closing balance − starting cash. Positive means more comes in than goes out.</li>
        <li><strong>Lowest balance</strong> - the smallest end-of-day balance anywhere in the forecast, and the day it
          happens. This is the number to watch. Below zero, it is roughly how much more cash you would need by that
          day to avoid going negative. Select the card to jump to that day.</li>
        <li><strong>Days below minimum</strong> - how many days end with less than your minimum balance. Each day
          counts separately, so a dip that lasts a week counts as 7. Select the card to jump to the first one.</li>
      </ul>

      <h3 style={heading}>Reading the calendar</h3>
      <ul style={list}>
        <li>Each day reads top to bottom like a receipt: <strong>opening cash</strong> (the previous day&apos;s
          closing cash), <span style={{ color: 'var(--pos)' }}>+ money in</span>,{' '}
          <span style={{ color: 'var(--neg)' }}>− bills</span>, and <strong>= closing cash</strong>, which becomes
          the next day&apos;s opening cash. The key above the calendar shows the same layout.</li>
        <li>Days with nothing scheduled show <strong>No change</strong> and carry the balance forward.</li>
        <li><strong>~</strong> next to a date means the day includes an estimate. <strong>!</strong> and a red tint
          mean the day closes below your minimum balance.</li>
        <li>Hover over a day to see its full calculation; select it to open the details panel.</li>
      </ul>

      <h3 style={heading}>The selected day panel</h3>
      <ul style={list}>
        <li><strong>Opening cash</strong> - the closing cash carried over from the day before (your starting cash on
          the first day).</li>
        <li>Each movement is labelled: a bill (with its due date), scheduled income after tax and deductions, a
          confirmed or estimated dividend after tax, or a what-if expense.</li>
        <li><strong>Closing cash</strong> - shown with its calculation, and how far below your minimum it is when it
          falls short.</li>
        <li><strong>Prior activity</strong> and <strong>Next activity</strong> jump to the nearest day with money in
          or out.</li>
      </ul>

      <h3 style={heading}>What-if scenarios</h3>
      <ul style={list}>
        <li><strong>Delay until</strong> - move a deposit or dividend to a later date to see what a late payment does.</li>
        <li><strong>Try an unexpected expense</strong> - add a one-off cost to the selected day and see its effect on
          every day after it.</li>
        <li><strong>Include estimated dividends</strong> - turn off to plan on confirmed payments only.</li>
        <li><strong>Reset scenario</strong> - puts back the recorded cash and removes every delay and what-if expense.
          Nothing on this screen changes your saved plan.</li>
      </ul>

      <h3 style={heading}>What the forecast leaves out</h3>
      <ul style={list}>
        <li>Interest, inflation, and any bills or income that are not set up in your plan.</li>
        <li>Amounts are shown in your display currency.</li>
      </ul>
    </div>
  )
}

export function CashFlowHelp() {
  return (
    <div>
      <h2>Cash Flow &amp; Sustainability</h2>
      <p style={{ marginBottom: '1rem' }}>
        Cash Flow &amp; Sustainability is the monthly planning page for matching your bills against portfolio
        distributions and any additional income you save in the app. It lets you track when bills are due,
        when you want to pay them, what has already been paid, and whether the selected portfolio can keep
        covering those bills over time.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/cash-flow/cash-flow-overview.png"
          alt="Cash Flow and Sustainability page showing monthly summary cards, expenses table with due date and pay by columns, and additional income section"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>What the top section shows</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>View month</strong> - choose the month you want to review. Totals, due dates, pay-by dates, and paid status all reflect that month.</li>
        <li><strong>Expenses This Month</strong> - total of active bills scheduled for the selected month.</li>
        <li><strong>Portfolio Income (Gross / After Tax)</strong> - the selected account or aggregate portfolio's current monthly distributions before and after the portfolio-income tax assumption.</li>
        <li><strong>Additional Income</strong> - non-portfolio income you entered here, such as Social Security, pension, or rental income.</li>
        <li><strong>Leftover cards</strong> - how much remains after bills, first before tax and then after the portfolio tax setting.</li>
        <li><strong>Status banner</strong> - quickly tells you whether the selected month's bills are covered and how much portfolio-only funding is needed.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Managing expenses</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Add expense</strong> - enter the bill name, amount, frequency, and optional category, then open the dates and notes area for the schedule details.</li>
        <li><strong>Also add to your other portfolios</strong> - tick your other portfolios before you add a new expense and the same bill is added to each of them in one step. Your ticks are remembered, and the first add also ticks the same group on those other portfolios. Only portfolios marked <strong>User-owned</strong> in Manage Portfolios take part, so test portfolios and other people&apos;s accounts you track never send or receive a bill, and aggregates stay out of it. A portfolio already using another plan as its <strong>Bills &amp; income source</strong> follows that plan instead of getting a copy.</li>
        <li><strong>Changing a carried expense</strong> - a row added this way shows <strong>Also in</strong> and the other portfolios that hold it. When you edit, save off, restore, or delete it from any of those portfolios, you choose which copies change too. An edit only copies what you changed, so an amount you set differently in one portfolio stays as it is. Paid checkmarks stay with each portfolio, and <strong>Move</strong> ends the link for the row you move. Bills you typed separately before are not linked.</li>
        <li><strong>Active from</strong> - the first month the bill should begin appearing.</li>
        <li><strong>Due date</strong> - the date the bill is due. This is fully editable.</li>
        <li><strong>Pay by</strong> - defaults to 2 days before the due date, but you can edit it to whatever reminder date you prefer.</li>
        <li><strong>Stop after</strong> - optional end date if the bill should stop automatically after a specific month.</li>
        <li><strong>Paid checkbox</strong> - tracks whether that bill occurrence has been paid. It follows the bill's due occurrence instead of blindly clearing at every month change.</li>
      </ul>

      <p style={{ marginBottom: '0.75rem' }}>
        Each expense row also includes actions for <strong>Edit</strong>, <strong>Move</strong>, <strong>Save off</strong>, and
        <strong> Delete</strong>. <strong>Move</strong> transfers the saved item to another individual account or an aggregate account.
        <strong> Save off</strong> keeps the bill in history but removes it from active monthly totals until you restore it.
      </p>

      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Sorting and arranging rows</strong> - click a column heading to sort (again for descending, a third time to return to your own order). Drag the ⠿ handle to put rows in any order you like. Both are remembered for each plan on this computer; <strong>Reset order</strong> clears them.</li>
        <li><strong>Per month</strong> - what each bill costs in an average month (an annual bill is divided by 12, a weekly bill multiplied by 52 ÷ 12). The <strong>Total</strong> row adds these up, with the essential share shown separately. One-time bills are left out of both.</li>
        <li><strong>Essential</strong> - a check means the bill is marked <strong>Essential expense</strong> in its details. Use <strong>Edit</strong> to change it.</li>
        <li><strong>Missed payments and History</strong> - once you have checked off at least one payment for a bill, any later due date in the last 90 days that passed without a check shows as <strong>missed</strong>. <strong>History</strong> lists the missed dates (with <strong>Mark paid</strong>) and recent payments. When any bill has a missed payment, a bar above the table lets you show only those bills.</li>
      </ul>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
        <strong>Why pay dates matter:</strong> some bills are due at the beginning of a month but get paid near the end of the prior month.
        The separate <strong>Due date</strong> and <strong>Pay by</strong> fields are there so you can track both the real bill deadline and
        your own payment timing.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Managing additional income</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Add income</strong> - save outside income sources like Social Security, pension, salary, or rent.</li>
        <li><strong>Tax %</strong> - each income item can carry its own tax treatment, separate from the portfolio-income tax assumption.</li>
        <li><strong>Medicare deduction per payment</strong> - under <em>Dates, taxes, Medicare and notes</em>. Medicare premiums are normally withheld only from Social Security, Railroad Retirement and some pensions, so the field sits behind a checkbox that starts ticked for those (or when an amount is already saved) and unticked otherwise. Turning it off clears the amount when you save. Income tax is figured on the payment minus Medicare, and the table lists Medicare before the tax rate in that order.</li>
        <li><strong>Annual change %</strong> - how much the income grows each year. Blank means it stays flat. Social Security normally gets a yearly cost-of-living increase, so the screen reminds you when a Social Security entry has none set and offers a 2.5% starting point.</li>
        <li><strong>Move</strong> - transfers the saved income source to another account or aggregate when you want that income tied somewhere else.</li>
        <li><strong>Save off</strong> - archives the income source without deleting it so it can be restored later.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Essentials only, the 12-month look-ahead, and runway</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>All expenses / Essentials only</strong> - the switch above the totals. <strong>Essentials only</strong> counts just the bills marked essential, in the totals, the yes/not-yet answer, the look-ahead, and the sustainability test, so you can see whether the plan holds up if every optional bill were cut.</li>
        <li><strong>Next 12 months</strong> - a month-by-month chart of expenses (essential and other) against income after tax, starting at the viewed month. Months where expenses exceed income are listed under the chart. It uses today&apos;s portfolio income.</li>
        <li><strong>Where the money goes</strong> - average monthly spending by category over the same 12 months, with the essential share of each.</li>
        <li><strong>Runway if distributions stopped</strong> - portfolio value plus your starting cash reserve, divided by the typical month&apos;s gap between expenses and other take-home income. It is a blunt worst-case number: it ignores market growth and taxes on sales.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Backing up and restoring your plan</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Everything you type on this page is stored only in this app&apos;s database, so the
        <strong> Save or restore this plan</strong> section lets you keep your own copy of it.
        Exports and imports always apply to the plan for the currently selected account or aggregate.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Download backup (.json)</strong> - the complete plan: every expense and additional-income entry, saved-off entries, paid checkmarks, per-month amount edits, and the saved assumptions. Use this file to restore the plan exactly.</li>
        <li><strong>Download spreadsheet (.csv)</strong> - the same entries in a spreadsheet you can open in Excel to review or bulk edit. It holds entries only; paid history and assumptions are not included.</li>
        <li><strong>Due date (recurring) vs Next due</strong> - the spreadsheet has both. <strong>Due date (recurring)</strong> and <strong>Pay by (recurring)</strong> are the dates the bill&apos;s schedule is anchored to, which is what gets saved and restored. <strong>Next due</strong> is the upcoming occurrence as of the moment you exported the file - the same date the expenses table shows - and it is there for reading only. Editing it has no effect on import.</li>
        <li><strong>Add to this plan</strong> - loads the file alongside what is already saved. An entry that matches one already in the plan (same type, name, frequency, amount, and start date) is skipped instead of duplicated.</li>
        <li><strong>Replace everything</strong> - deletes the plan&apos;s current entries, paid history, and per-month edits, then loads the file. A .json backup also restores the saved assumptions. You are asked to confirm first.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        A hand-edited CSV works too, as long as it has <strong>Type</strong>, <strong>Name</strong>, and <strong>Amount</strong> columns.
        Extra columns are matched by their headings, dollar signs and commas in amounts are fine, and dates can be written either
        as 2026-08-15 or 8/15/2026. Any row the importer cannot read is listed by line number and <strong>nothing at all is imported</strong>,
        so a restore never leaves a half-loaded plan behind.
      </p>
      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
        <strong>Borrowed plans:</strong> if this account borrows its bills and income from another selection, those entries are read-only here.
        You can still download a backup of what is being modelled, but importing has to be done from the selection that owns the entries.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Running the sustainability test</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The Forward Stress Test section projects whether the selected portfolio can continue paying your bills for the chosen horizon.
        You can save assumptions and run scenarios both <strong>with</strong> and <strong>without</strong> your additional income.
      </p>

      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Horizon</strong> - number of years to project.</li>
        <li><strong>Expense inflation</strong> - how quickly bills grow over time.</li>
        <li><strong>Portfolio income tax</strong> - tax rate applied to portfolio distributions in the cash-flow model.</li>
        <li><strong>Starting cash reserve</strong> - extra cash available before the model would ever need to sell shares.</li>
        <li><strong>Unused income after bills</strong> - controls what the model does with surplus cash, such as reinvesting it into more shares.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/cash-flow/cash-flow-sustainability-results.png"
          alt="Cash Flow and Sustainability forward stress test showing the assumptions area, explanation panel, and bull neutral bear scenario results"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>How to read the scenario table</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Bull / Neutral / Bear</strong> - the model tests positive, moderate, and negative market paths.</li>
        <li><strong>Portfolio + Additional Income</strong> - includes the saved outside-income entries.</li>
        <li><strong>Portfolio Distributions Only</strong> - excludes all additional-income entries so you can see what the portfolio alone can support.</li>
        <li><strong>All bills covered by income</strong> - distributions and allowed income covered every projected bill without selling shares.</li>
        <li><strong>Some shares must be sold</strong> - bills were larger than available income and reserve cash in that scenario, so the model had to draw on principal.</li>
        <li><strong>Portfolio value after X years</strong> - projected ending account value.</li>
        <li><strong>Portfolio growth</strong> - dollar change between the starting and ending portfolio value.</li>
        <li><strong>Final distributions</strong> - projected monthly and yearly gross income being generated at the end of the test.</li>
      </ul>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
        <strong>How this model works:</strong> it uses the selected portfolio's current distribution yield as the income starting point, changes
        distributions separately from market value, and reinvests surplus cash when you choose a reinvestment option. That is why the final
        income can rise even when the market path is uneven.
      </div>

      <div style={{ marginBottom: '1.5rem' }}>
        <img
          src="./help-screenshots/cash-flow/cash-flow-projected-balance-chart.png"
          alt="Projected Portfolio Balance chart comparing bull neutral and bear scenarios with and without additional income"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Projected balance chart</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The line chart shows the portfolio path over time for all six scenario combinations: bull, neutral, and bear, each with and without
        additional income. Solid lines include additional income. Dotted lines show portfolio-only results. Hover any year to compare the
        projected balances side by side.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Saved-off items and transfers</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Saved expenses</strong> and <strong>Saved additional income</strong> sections keep archived items out of the active monthly plan.</li>
        <li><strong>Restore</strong> brings a saved-off item back into the current plan.</li>
        <li><strong>Delete</strong> permanently removes it.</li>
        <li><strong>Move</strong> preserves the same saved item while changing which account or aggregate owns it.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Suggested workflow</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li>Pick the month you want to plan.</li>
        <li>Add or update all recurring bills, including due date and pay-by date.</li>
        <li>Mark bills paid as you work through the month.</li>
        <li>Add outside income sources that should count toward bill coverage.</li>
        <li>Set your stress assumptions and choose what to do with leftover income.</li>
        <li>Run the sustainability test and compare the with-income and portfolio-only columns.</li>
      </ol>
    </div>
  )
}

export function HoldingTargetsHelp() {
  return (
    <div>
      <h2>Holding Targets</h2>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Holding Targets</strong> is the ticker-level planning layer that sits between Categories and the Rebalance Wizard.
        Plan buys and sales for each holding, preview how trades would change your income and allocation, and distribute
        reallocation cash without leaving the page. Changes are what-if only — nothing executes until you act in your broker.
      </p>

      <figure style={{ margin: '0 0 1.5rem' }}>
        <img
          src="./help-screenshots/holding-targets/holding-targets-overview-plan.png"
          alt="Holding Targets overview with a loaded plan, summary cards, Reallocation Cash Pool, and Category and Pillar Breakdown"
          loading="lazy"
          decoding="async"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
        <figcaption style={{ color: 'var(--text-dim)', fontSize: '.78rem', lineHeight: 1.5, marginTop: '.4rem' }}>
          Overview: plan controls and status, scenario totals, the Reallocation Cash Pool, and the Category / Pillar Breakdown.
        </figcaption>
      </figure>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Quick-Set Controls</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Set every holding to X% of portfolio</strong> — type a percentage and click <strong>Apply</strong> to bulk-assign that weight to every holding at once. Use this as a starting point, then fine-tune individual rows in the table below.</li>
        <li><strong>Enter amounts as % / $ / Shares</strong> — sets the default unit for every Buy / Sell box and Reinvest allocation. A trade can be entered as a percentage of the whole portfolio, a dollar amount, or a number of shares. You can switch units inside an individual trade box without changing the global default.</li>
        <li><strong>Adjust all categories to a 100% portfolio</strong> — when checked, the adjusted scenario rescales all requested targets proportionally so they sum to exactly 100%, regardless of what you entered. Uncheck to keep your raw requested weights as-is.</li>
        <li><strong>Save adjusted targets</strong> — copies the currently adjusted weights into the saved plan, making the adjusted scenario the plan you see when it is loaded again.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Saved Plan Status</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Plan loaded</strong> — the tables and totals are showing your saved targets and their proposed trades.</li>
        <li><strong>Show current weights</strong> — temporarily returns the page to the live, trade-free portfolio without deleting the saved plan.</li>
        <li><strong>Load plan</strong> — reapplies a saved plan after you have switched back to current weights.</li>
        <li><strong>Discard plan</strong> — permanently removes the saved ticker targets for this portfolio view.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Summary Cards</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Portfolio / # holdings</strong> — active portfolio name and how many holdings are covered by this scenario.</li>
        <li><strong>Requested Total</strong> — sum of all your requested target weights. Shown in amber when over 100%, red when significantly over.</li>
        <li><strong>Adjusted Scenario</strong> — what the targets become after the auto-adjust rescaling (if enabled). "Every requested target × X.XXXX" shows the scaling factor applied.</li>
        <li><strong>Net Trade</strong> — estimated net cash flow if all proposed trades executed. Positive = net buy (requires new cash); zero = cash-neutral rebalance.</li>
        <li><strong>Monthly Income After</strong> — projected monthly income after all proposed trades, with the monthly and annual change vs. today.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Reallocation Cash Pool</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The cash pool lets you plan how to deploy proceeds from proposed sales into holdings you want to grow.
        It activates when a proposed sale generates proceeds and you check <strong>Reinvest</strong> beside a recipient holding in the table below.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Manual Pool Cash Available</strong> — total proceeds available to distribute after covering planned buys.</li>
        <li><strong>Allocation Entered / Cash Remaining</strong> — how much of the pool you've assigned so far and what's left.</li>
        <li><strong>Selected Recipients</strong> — count of holdings marked Reinvest that will receive distributed cash.</li>
        <li><strong>Projected Monthly / Annual Income Gain</strong> — estimated additional income from the planned cash distribution.</li>
        <li><strong>Enter the amount on each row</strong> — once a holding is checked as a recipient, an inline box appears right on that row in the table below. Type the amount you want to send it directly there — in portfolio percent, dollars, or shares depending on the global <strong>Enter amounts as</strong> toggle. A small <em>+$X/mo</em> hint shows the income that allocation would add.</li>
        <li><strong>Auto-fill</strong> — three shortcuts that populate the per-row amounts for you, so you don't have to type each one:
          <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginTop: '0.4rem' }}>
            <li><em>Equal</em> — splits the available pool evenly across all selected recipients.</li>
            <li><em>By Gap</em> — sends more to categories furthest below their target %.</li>
            <li><em>By Yield</em> — weights by distribution yield to maximize added monthly income.</li>
          </ul>
          You can fine-tune any individual row by hand after running an auto-fill.
        </li>
        <li><strong>Apply Allocation</strong> — commits the entered per-row amounts to the requested targets and refreshes the income projections.</li>
        <li><strong>Clear Selections</strong> — removes all Reinvest checkmarks and resets allocations.</li>
        <li><strong>Cash Pool ↑ / ↓</strong> — collapses or expands the cash pool panel.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Category / Pillar Breakdown Table</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The main table groups all holdings by category (and subcategory). Each category row shows a summary,
        and each holding row provides Buy and Sell controls for planning its target.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Category Plan</strong> — the category's target % from the Categories page.</li>
        <li><strong>Requested</strong> — the sum of all requested ticker weights within that category.</li>
        <li><strong>Coverage</strong> — how the requested sum compares to the Category Plan. Shown in amber/red when significantly over.</li>
        <li><strong>Adjusted</strong> — the ticker weights after the auto-adjust scaling factor is applied.</li>
        <li><strong>Current</strong> — actual current allocation % in the live portfolio.</li>
        <li><strong>Monthly Income Now / After</strong> — current monthly income and projected monthly income after proposed trades.</li>
        <li><strong>Current Value / Target Value / To Target</strong> — dollar value today, dollar value at the target weight, and the difference (red = need to sell, green = need to buy).</li>
        <li><strong>Reinvest checkbox</strong> — marks a holding as a recipient for cash-pool distribution.</li>
        <li><strong>Equal weight / Keep current buttons</strong> (category footer) — shortcuts to split the category plan equally among its holdings, or reset all holdings in the category to their current actual weights.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Per-Holding Tables</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the breakdown, each category (Anchors, Boosters, Growth, etc.) expands into its own table where you review positions and plan trades ticker by ticker.
      </p>

      <figure style={{ margin: '0 0 1.5rem' }}>
        <img
          src="./help-screenshots/holding-targets/holding-targets-category-holdings.png"
          alt="Anchors and Boosters holding tables showing shares held, requested targets, Buy and Sell controls, and projected income"
          loading="lazy"
          decoding="async"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
        <figcaption style={{ color: 'var(--text-dim)', fontSize: '.78rem', lineHeight: 1.5, marginTop: '.4rem' }}>
          Category tables: compare current shares and weights with requested targets, then open Buy or Sell for the holding you want to change.
        </figcaption>
      </figure>

      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Shares Held / Price</strong> — current shares held and the latest price per share.</li>
        <li><strong>Yield</strong> — the holding's projected forward yield (annualized distribution ÷ price). Use it as a quick reference when deciding which holdings to reallocate <em>toward</em> — higher-yield names add more monthly income per dollar moved.</li>
        <li><strong>% of category / Current %</strong> — the holding's share of its category today, and its share of the whole portfolio today.</li>
        <li><strong>Requested Target</strong> — a read-only summary of the planned position shown in portfolio percent, dollars, and total shares. Use the separate Buy / Sell controls to change it.</li>
        <li><strong>Plan Trade</strong> — click <strong>Buy</strong> or <strong>Sell</strong> to open the focused trade box beneath that holding.</li>
        <li><strong>Adjusted %</strong> — the target after the auto-adjust scaling factor is applied.</li>
        <li><strong>Buy / Sell $ &amp; Buy / Sell Shares</strong> — the trade implied by the gap between current and target, shown in both dollars and shares.</li>
        <li><strong>Monthly Income Now / +/-</strong> — current monthly income from the holding and how it would change under the proposed target.</li>
        <li><strong>Reinvest / Alloc</strong> — check to make the holding a cash-pool recipient; an inline amount box then appears for you to type its share of the pool.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Buy / Sell Trade Box</h3>
      <figure style={{ margin: '0 0 1.25rem' }}>
        <img
          src="./help-screenshots/holding-targets/holding-targets-buy-plan-editor.png"
          alt="Loaded Buy trade box for a comparison holding with the planned share amount restored"
          loading="lazy"
          decoding="async"
          style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }}
        />
        <figcaption style={{ color: 'var(--text-dim)', fontSize: '.78rem', lineHeight: 1.5, marginTop: '.4rem' }}>
          A loaded Buy plan: the existing amount is restored, the requested target and projected trade remain visible, and the result can be reviewed before applying changes.
        </figcaption>
      </figure>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Click <strong>Buy</strong> or <strong>Sell</strong> on the holding row. The action can also be changed inside the box.</li>
        <li>Choose <strong>Portfolio %</strong>, <strong>Dollars</strong>, or <strong>Shares</strong>, then enter the amount. Switching units converts the current amount rather than clearing it.</li>
        <li>Review <strong>Planned Buy / Sell</strong> and <strong>Position After Trade</strong>. A sale larger than the position is blocked.</li>
        <li>Click <strong>Apply Buy to Plan</strong> or <strong>Apply Sale to Plan</strong>. Reopening the same planned trade restores its amount and displays <strong>Current plan loaded</strong>.</li>
      </ol>
      <div className="alert alert-info" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>Requested vs. adjusted trade:</strong> when automatic 100% adjustment is enabled, the final adjusted dollar and share trade shown on the row can be proportionally different from the amount entered in the trade box.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Uncategorized Holdings</h3>
      <p style={{ marginBottom: '1rem' }}>
        Any holding that hasn't been assigned to a category on the <strong>Categories</strong> page appears in an
        <strong> Uncategorized</strong> group at the bottom. You can still set targets and use the cash pool for
        uncategorized holdings — assign them to categories later on the Categories page to track them within a pillar.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Workflow Tips</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>Use <strong>Set every holding to X%</strong> to seed all weights, then use each row's <strong>Buy</strong> or <strong>Sell</strong> box to refine individual holdings.</li>
        <li>Enable <strong>Adjust all categories to 100%</strong> so the scaled scenario always sums cleanly — watch the Coverage column to see where you're over or under within each category.</li>
        <li>When a category is over its plan, use the <strong>Equal weight</strong> shortcut in that category's header to redistribute evenly among its members.</li>
        <li>To redeploy sale proceeds, plan a <strong>Sell</strong>, then check <strong>Reinvest</strong> on destination holdings and either type each allocation inline or use an <strong>Auto-fill</strong> shortcut (Equal, By Gap, By Yield) before clicking <strong>Apply Allocation</strong>.</li>
        <li>Click <strong>Save adjusted targets</strong> when you want the proportionally adjusted scenario to replace the requested values in your saved plan.</li>
      </ol>

      <div className="alert alert-info" style={{ marginTop: '0.75rem', marginBottom: '1rem' }}>
        <strong>No trades execute here.</strong> Holding Targets is a planning and preview tool. To generate actual broker trade instructions, use the <strong>Rebalance Wizard</strong> (button in the top-right corner or the Analysis → Planning menu).
      </div>
    </div>
  )
}
