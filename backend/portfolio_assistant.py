"""Ask Your Portfolio: plain-English questions answered by Claude, ChatGPT or Grok.

The user enters their own API key for each provider in Settings (Anthropic,
OpenAI, xAI); each key is stored only in this installation's settings table and
sent only to its own provider. Each question is one request, on the model and
effort level the user picked from that provider's list in PROVIDERS, carrying a
compact summary of the selected portfolio (holdings, values, income, yields,
categories) and the conversation so far. Nothing is sent until the user asks.

Web search is off unless the user turns on Search the web for a question. The
provider then runs the searches on its own servers with its built-in web search
tool (this backend never fetches a page), and the answer comes back with the
pages it cited.

Claude is called with the anthropic package (a streamed Messages API call),
imported when a question is asked, so an install without it still runs; the
page then says what is missing. OpenAI and xAI are called through their
Responses API with requests, which the backend already depends on.
"""

import hashlib
import re
from datetime import date
from urllib.parse import urlparse

import requests

KEY_SETTING = "anthropic_api_key"
KEY_URL = "https://platform.claude.com/keys/api-keys"
TERMS_URL = "https://www.anthropic.com/legal/commercial-terms"
# The models and effort levels the page offers, in the order it lists them.
# Only these are sent: an edited request cannot run another model on the key.
# All four accept all five effort levels (platform.claude.com, Effort).
MODELS = {
    "claude-haiku-5-5": "Haiku 5.5 (fastest)",
    "claude-sonnet-5-6": "Sonnet 5.6 (balanced)",
    "claude-opus-5-6": "Opus 5.6 (deeper analysis)",
    "claude-fable-5-2": "Fable 5.2 (hardest questions)",
}
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
DEFAULT_MODEL = "claude-sonnet-5-6"
DEFAULT_EFFORT = "medium"
# Server-side fallback (retry a policy decline on another model) is offered
# for these models only; Haiku 5.5 is not among its supported models.
FALLBACK_MODELS = {"claude-sonnet-5-6", "claude-opus-5-6", "claude-fable-5-2"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Thinking counts toward max_tokens, so leave room for it at high effort. It is
# a ceiling, not a target; a limit this large needs a streamed request.
MAX_TOKENS = 64000

# Every provider the page offers, keyed by the id the page sends. Each model
# lists the effort levels its provider documents for it (checked December
# 2026); only these are ever sent, so an edited request cannot run another
# model or an unsupported level on the user's key.
OPENAI_EFFORTS = ["low", "medium", "high", "xhigh", "max"]
GROK_EFFORTS = ["low", "medium", "high", "xhigh"]
PROVIDERS = {
    "anthropic": {
        "name": "Claude", "company": "Anthropic", "key_setting": KEY_SETTING,
        "key_prefix": "sk-ant-", "key_url": KEY_URL, "terms_url": TERMS_URL,
        "default_model": DEFAULT_MODEL,
        "models": {m: {"label": label, "efforts": EFFORTS, "default_effort": DEFAULT_EFFORT}
                   for m, label in MODELS.items()},
    },
    "openai": {
        "name": "ChatGPT", "company": "OpenAI", "key_setting": "openai_api_key", "caps_tool_calls": True,
        "key_prefix": "sk-", "base_url": "https://api.openai.com/v1",
        "key_url": "https://platform.openai.com/api-keys",
        "terms_url": "https://openai.com/policies/services-agreement",
        "default_model": "gpt-6.2-sol",
        # developers.openai.com/api/docs/models: Astra and Sol take low to max;
        # Terra and Luna also take none (no reasoning).
        "models": {
            "gpt-6-luna": {"label": "GPT-6 Luna (fastest)", "efforts": ["none"] + OPENAI_EFFORTS, "default_effort": "medium"},
            "gpt-6.1-terra": {"label": "GPT-6.1 Terra (fast)", "efforts": ["none"] + OPENAI_EFFORTS, "default_effort": "medium"},
            "gpt-6.2-sol": {"label": "GPT-6.2 Sol (balanced)", "efforts": OPENAI_EFFORTS, "default_effort": "medium"},
            "gpt-6.3-astra": {"label": "GPT-6.3 Astra (hardest questions)", "efforts": OPENAI_EFFORTS, "default_effort": "medium"},
        },
    },
    "xai": {
        "name": "Grok", "company": "xAI", "key_setting": "xai_api_key",
        "key_prefix": "xai-", "base_url": "https://api.grok.com/v1",
        "key_url": "https://console.x.ai",
        "terms_url": "https://x.ai/legal/terms-of-service-enterprise",
        "default_model": "grok-4.7",
        # docs.grok.com reasoning guide: Grok 4.7 takes low to xhigh and cannot
        # turn reasoning off; Grok 4.3 takes none, low and medium.
        "models": {
            "grok-4.3": {"label": "Grok 4.3 (fastest)", "efforts": ["none", "low", "medium"], "default_effort": "low"},
            "grok-4.7": {"label": "Grok 4.7 (most capable)", "efforts": GROK_EFFORTS, "default_effort": "medium"},
        },
    },
}
# Ceiling on output for OpenAI and xAI, reasoning included; not a target.
RESPONSES_MAX_OUTPUT_TOKENS = 64000

# Web search, when the user turns it on for a question. Each provider bills
# its searches on the user's own key, so they are capped per question.
# Claude's basic tool (platform.claude.com, Web search tool) is supported on
# every model listed above; OpenAI and xAI both take {"type": "web_search"}
# in the Responses API, and OpenAI caps calls with max_tool_calls.
WEB_SEARCH_MAX_USES = 5
CLAUDE_WEB_SEARCH_TOOL = {"type": "web_search_20250305", "name": "web_search", "max_uses": WEB_SEARCH_MAX_USES}
# A long search turn can pause (stop_reason pause_turn); it is continued this
# many times at most before the answer so far is returned.
MAX_PAUSE_CONTINUES = 3
MAX_SOURCES = 20

MAX_QUESTION_CHARS = 2000
MAX_TURN_CHARS = 12000
MAX_HISTORY_MESSAGES = 20

SYSTEM_PROMPT = """You answer questions about one person's investment portfolio inside Portfolio Tracker, a desktop app for income investors.

The portfolio summary below is the only data you have. It was exported from the app when the question was asked. Use it to answer, show the figures you used, and do the arithmetic carefully. When the answer needs data the summary does not hold (price history, payout history, news, tax lots, anything after the summary's date), say so plainly and name the screen in the app that has it, if you know one: Distributions, Dividend Calendar, Cash Flow Calendar, Action Center, Sector Exposure, How does my account change if I buy this?, Portfolio Replacement Analyzer. Do not guess values.

This is education and record-keeping, not financial advice. Explain, compare and point out risks and trade-offs, but do not tell the person to buy, sell or hold a specific security. If asked what to buy or sell, describe what the data shows and the questions worth weighing instead.

Amounts are US dollars. "Income" means estimated annual distributions unless the question says otherwise; monthly figures are annual divided by 12. Keep answers short: a direct answer first, then the supporting numbers, using a small table when comparing several holdings."""

# Added to the instructions only when the user turned on Search the web.
WEB_SEARCH_PROMPT = """Web search is on for this question, so you may look up public information the summary does not hold, such as news, distribution announcements, recent price or payout changes, and fund details. The summary is still the only source for this person's own holdings, share counts, values and income: never replace its figures with ones from the web. Search only when the question needs current or outside information. Say which facts came from the web and how recent they are, cite the pages you used, and say so when sources disagree or a search finds nothing useful. Search for public facts only: never put this person's values, share counts, income or other personal figures in a search query."""


class AssistantError(Exception):
    """A problem to show the user; status is the HTTP status to answer with."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ── Key ──────────────────────────────────────────────────────────────────────

def provider(provider_id):
    """The PROVIDERS entry for an id from the page; Claude when none is given."""
    info = PROVIDERS.get(provider_id or "anthropic")
    if info is None:
        raise AssistantError("Choose Claude, ChatGPT or Grok.")
    return info


def load_key(conn, provider_id="anthropic"):
    setting = provider(provider_id)["key_setting"]
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (setting,)).fetchone()
    return str(row[0] or "").strip() if row else ""


def masked(key):
    return f"{key[:7]}…{key[-4:]}" if len(key) > 16 else "saved"


def key_fingerprint(key):
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def _sdk():
    try:
        import anthropic
    except ImportError as exc:
        raise AssistantError(
            "The Anthropic library is not installed for this backend. "
            "Run: pip install -r backend/requirements.txt", 503) from exc
    return anthropic


def _client(key):
    anthropic = _sdk()
    return anthropic, anthropic.Anthropic(api_key=key, timeout=120.0, max_retries=2)


def _translate(anthropic, exc):
    """Turn an SDK error into a message for the page. Never includes the key."""
    if isinstance(exc, anthropic.AuthenticationError):
        return AssistantError(
            "Anthropic did not accept this key. Use a Developer API key from the Console's API keys page "
            "(not an Admin key), and check that it has not expired.", 400)
    if isinstance(exc, anthropic.PermissionDeniedError):
        return AssistantError("This API key is not allowed to use the chosen model. Pick another model, "
                              "or check the key's workspace in the Claude Console.", 400)
    if isinstance(exc, anthropic.RateLimitError):
        return AssistantError("Anthropic is limiting requests for this key right now. Try again in a minute.", 429)
    if isinstance(exc, anthropic.BadRequestError):
        text = str(getattr(exc, "message", "") or "")
        if "anthropic-workspace-id" in text.lower():
            return AssistantError("This key is scoped to the whole organization. Create one scoped to a single workspace.", 400)
        if "credit balance" in text.lower():
            return AssistantError("The Anthropic account for this key has no credits left. Add credits under Billing in the Claude Console.", 400)
        if "web search" in text.lower() or "web_search" in text.lower():
            return AssistantError("Web search is not available for this API key. An admin can turn it on under "
                                  "Capabilities in the Claude Console, or turn off Search the web and ask again.", 400)
        return AssistantError("Anthropic could not process this question. Try rewording it.", 400)
    if isinstance(exc, anthropic.APIStatusError):
        return AssistantError(f"Anthropic answered with an error ({exc.status_code}). Try again shortly.", 502)
    if isinstance(exc, anthropic.APIConnectionError):
        return AssistantError("Could not reach Anthropic. Check the internet connection.", 502)
    return AssistantError("The question could not be sent to Anthropic.", 502)


def validate_key(key, provider_id="anthropic"):
    """Check the key with a free request (listing models)."""
    if provider_id not in (None, "", "anthropic"):
        return _validate_responses_key(provider(provider_id), key)
    if not key.startswith("sk-ant-"):
        raise AssistantError("That does not look like an Anthropic API key (they start with sk-ant-).")
    # Anthropic documents no other prefix rules, so the test request decides.
    anthropic, client = _client(key)
    try:
        client.models.list(limit=1)
    except anthropic.APIError as exc:
        raise _translate(anthropic, exc) from None


# ── Portfolio summary ────────────────────────────────────────────────────────

def _num(value):
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if n == n else None


def _money(n):
    return "" if n is None else f"{n:,.2f}"


BASIS_LABELS = {"original": "original cost", "broker_adjusted": "broker-adjusted cost"}


def _stored_cost(row):
    return _num(row["purchase_value"])


def build_context(conn, profile_ids, scope_name, today=None, cost_of=None, basis_mode=None):
    """A compact, deterministic text summary of the selected portfolio.

    cost_of(row) gives one account row's cost in the cost-basis mode the user
    selected (the route passes app._basis_fallback_total, the same rule the
    Holdings screen uses); without it the stored purchase_value is used.
    Rows are read per account and combined here, so a ticker held in several
    accounts keeps each account's category in the category totals.
    """
    today = today or date.today()
    cost_of = cost_of or _stored_cost
    placeholders = ",".join("?" * len(profile_ids))
    rows = conn.execute(
        f"""SELECT a.*, c.name AS category_name
            FROM all_account_info a
            LEFT JOIN ticker_categories tc
                   ON tc.ticker = a.ticker AND tc.profile_id = a.profile_id
            LEFT JOIN categories c ON c.id = tc.category_id
            WHERE a.profile_id IN ({placeholders})
              AND COALESCE(a.quantity, 0) > 1e-9
              AND a.ticker IS NOT NULL AND TRIM(a.ticker) <> ''
            ORDER BY a.profile_id, a.ticker""",
        profile_ids,
    ).fetchall()

    by_ticker = {}
    by_category = {}
    for r in rows:
        ticker = str(r["ticker"]).strip().upper()
        value = _num(r["current_value"]) or 0.0
        income = _num(r["estim_payment_per_year"]) or 0.0
        cost = _num(cost_of(dict(r)))
        category = str(r["category_name"] or "").strip()
        # Category totals come from each account's own category, before the
        # accounts' positions are combined by ticker.
        v, i = by_category.get(category or "Uncategorized", (0.0, 0.0))
        by_category[category or "Uncategorized"] = (v + value, i + income)
        h = by_ticker.setdefault(ticker, {
            "ticker": ticker, "name": "", "categories": set(), "shares": 0.0,
            "value": 0.0, "cost": 0.0, "cost_known": True, "income": 0.0,
            "frequency": "", "ex_date": "", "pay_date": "", "drip": False,
        })
        h["name"] = h["name"] or str(r["description"] or "").strip()[:60]
        if category:
            h["categories"].add(category)
        h["shares"] += _num(r["quantity"]) or 0.0
        h["value"] += value
        h["income"] += income
        if cost is None:
            h["cost_known"] = False
        else:
            h["cost"] += cost
        h["frequency"] = max(h["frequency"], str(r["div_frequency"] or "").strip())
        h["ex_date"] = max(h["ex_date"], str(r["ex_div_date"] or "").strip()[:10])
        h["pay_date"] = max(h["pay_date"], str(r["div_pay_date"] or "").strip()[:10])
        h["drip"] = h["drip"] or str(r["reinvest"] or "").strip().upper() in ("Y", "YES", "1", "TRUE")

    holdings = []
    for h in by_ticker.values():
        cats = sorted(h.pop("categories"))
        h["category"] = cats[0] if len(cats) == 1 else ("Mixed: " + " / ".join(cats) if cats else "")
        if not h.pop("cost_known") or h["cost"] <= 0:
            h["cost"] = None
        holdings.append(h)
    holdings.sort(key=lambda h: (-h["value"], h["ticker"]))

    total = sum(h["value"] for h in holdings)
    income = sum(h["income"] for h in holdings)
    cost = sum(h["cost"] or 0 for h in holdings)
    lines = [
        f"Portfolio: {scope_name}",
        f"Summary date: {today.isoformat()}",
        f"Positions: {len(holdings)}",
        f"Market value: {_money(total)}",
        f"Cost basis ({BASIS_LABELS.get(basis_mode, 'as stored')}): {_money(cost)}",
        f"Unrealized gain/loss: {_money(total - cost)}" if cost else "Unrealized gain/loss: unknown",
        f"Estimated annual income: {_money(income)} (monthly {_money(income / 12)})",
        f"Income yield on value: {income / total * 100:.2f}%" if total else "Income yield on value: n/a",
    ]
    if by_category and total:
        lines += ["", "Categories, each account's position counted in its own category "
                  "(value | % of value | annual income | % of income):"]
        for name, (v, i) in sorted(by_category.items(), key=lambda kv: (-kv[1][0], kv[0])):
            share_i = f"{i / income * 100:.1f}%" if income else "n/a"
            lines.append(f"- {name} | {_money(v)} | {v / total * 100:.1f}% | {_money(i)} | {share_i}")
    lines += ["", "Holdings, largest first (ticker | name | category | shares | value | % of value | cost | "
              "gain % | annual income | % of income | yield on value | frequency | ex-date | pay date | DRIP):"]
    for h in holdings:
        gain = f"{(h['value'] / h['cost'] - 1) * 100:.1f}%" if h["cost"] else ""
        lines.append(" | ".join([
            h["ticker"], h["name"], h["category"], f"{h['shares']:,.4f}".rstrip("0").rstrip("."),
            _money(h["value"]), f"{h['value'] / total * 100:.2f}%" if total else "",
            _money(h["cost"]), gain, _money(h["income"]),
            f"{h['income'] / income * 100:.2f}%" if income else "",
            f"{h['income'] / h['value'] * 100:.2f}%" if h["value"] else "",
            h["frequency"], h["ex_date"], h["pay_date"], "yes" if h["drip"] else "no",
        ]))
    if not holdings:
        lines += ["(No holdings. The portfolio is empty or has not been imported yet.)"]
    return "\n".join(lines)


# ── Question ─────────────────────────────────────────────────────────────────

def parse_request(body):
    """Validate {question, history} into a Messages API message list."""
    if not isinstance(body, dict):
        raise AssistantError("Enter a question.")
    question = str(body.get("question") or "").strip()
    if not question:
        raise AssistantError("Enter a question.")
    if len(question) > MAX_QUESTION_CHARS:
        raise AssistantError(f"Keep the question under {MAX_QUESTION_CHARS:,} characters.")
    history = body.get("history") or []
    if not isinstance(history, list):
        raise AssistantError("The conversation could not be read. Start a new one.")
    history = history[-MAX_HISTORY_MESSAGES:]
    messages = []
    for turn in history:
        role = turn.get("role") if isinstance(turn, dict) else None
        content = turn.get("content") if isinstance(turn, dict) else None
        if role not in ("user", "assistant") or not isinstance(content, str) or not content.strip():
            raise AssistantError("The conversation could not be read. Start a new one.")
        messages.append({"role": role, "content": content[:MAX_TURN_CHARS]})
    while messages and messages[0]["role"] != "user":
        messages.pop(0)  # trimming can leave an assistant turn first
    messages.append({"role": "user", "content": question})
    return messages


def parse_choice(body, provider_id="anthropic"):
    """The model and effort level asked for; the provider's defaults when not given."""
    info = provider(provider_id)
    body = body if isinstance(body, dict) else {}
    model = body.get("model") or info["default_model"]
    if model not in info["models"]:
        raise AssistantError(f"Choose one of the listed {info['name']} models.")
    spec = info["models"][model]
    effort = body.get("effort") or spec["default_effort"]
    if effort not in spec["efforts"]:
        raise AssistantError("Choose one of the listed effort levels for this model.")
    return model, effort


def parse_web_search(body):
    """Whether the user turned on Search the web for this question (off unless exactly true)."""
    return isinstance(body, dict) and body.get("web_search") is True


def _instructions(web_search):
    return SYSTEM_PROMPT + ("\n\n" + WEB_SEARCH_PROMPT if web_search else "")


def _add_source(sources, url, title=""):
    """Keep a cited page: http(s) links only, each once, at most MAX_SOURCES."""
    if not isinstance(url, str) or not re.match(r"https?://", url, re.IGNORECASE) or len(url) > 2000:
        return
    if len(sources) >= MAX_SOURCES or any(s["url"] == url for s in sources):
        return
    title = re.sub(r"\s+", " ", str(title or "")).strip()
    if not title or title.isdigit():  # Grok titles inline citations by number
        title = urlparse(url).hostname or url
    sources.append({"url": url, "title": title[:300]})


def _block_dict(block):
    """A response content block as request content, to continue a paused turn."""
    if hasattr(block, "model_dump"):
        return block.model_dump(mode="json", exclude_none=True)
    return dict(vars(block))


_CLAUDE_PLAIN_BLOCKS = ("text", "thinking", "redacted_thinking")


def _claude_answer(blocks):
    """The answer text and the pages it cited. When Claude searched, the answer
    is the text after its last search (earlier text narrates the searching),
    and its pieces are joined as written: citations split a sentence into
    several text blocks."""
    tool_at = [i for i, b in enumerate(blocks) if b.type not in _CLAUDE_PLAIN_BLOCKS]
    if not tool_at:
        texts = [b for b in blocks if b.type == "text"]
        return "\n\n".join(b.text for b in texts).strip(), []
    texts = [b for b in blocks[tool_at[-1] + 1:] if b.type == "text"] or [b for b in blocks if b.type == "text"]
    sources = []
    for b in texts:
        for c in getattr(b, "citations", None) or []:
            if getattr(c, "type", "") == "web_search_result_location":
                _add_source(sources, getattr(c, "url", None), getattr(c, "title", ""))
    return "".join(b.text for b in texts).strip(), sources


def ask(key, context, messages, model=DEFAULT_MODEL, effort=DEFAULT_EFFORT, provider_id="anthropic",
        web_search=False):
    """Send one question; returns {answer, model, effort, usage, stop_reason, web_search, sources}."""
    if provider_id not in (None, "", "anthropic"):
        return _ask_responses(provider(provider_id), key, context, messages, model, effort, web_search)
    anthropic, client = _client(key)
    request = dict(
        model=model,
        max_tokens=MAX_TOKENS,
        output_config={"effort": effort},
        system=[
            {"type": "text", "text": _instructions(web_search)},
            # The summary is the same for every question until holdings
            # change, so cache it with the instructions in front of it.
            {"type": "text", "text": "Portfolio summary:\n\n" + context,
             "cache_control": {"type": "ephemeral"}},
        ],
        messages=messages,
    )
    if web_search:
        request["tools"] = [dict(CLAUDE_WEB_SEARCH_TOOL)]
    blocks, totals = [], {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "web_searches": 0}
    try:
        for _ in range(MAX_PAUSE_CONTINUES + 1):
            if model in FALLBACK_MODELS:
                # On a policy decline, Anthropic retries on a fallback model it picks.
                stream = client.beta.messages.stream(betas=[FALLBACK_BETA], fallbacks="default", **request)
            else:
                stream = client.messages.stream(**request)
            with stream as s:
                response = s.get_final_message()
            blocks.extend(response.content)
            usage = response.usage
            totals["input_tokens"] += usage.input_tokens
            totals["output_tokens"] += usage.output_tokens
            totals["cache_read_input_tokens"] += getattr(usage, "cache_read_input_tokens", 0) or 0
            server = getattr(usage, "server_tool_use", None)
            totals["web_searches"] += (getattr(server, "web_search_requests", 0) or 0) if server else 0
            if response.stop_reason != "pause_turn":
                break
            # A long search turn paused: send it back as it is to continue.
            request["messages"] = [*messages, {"role": "assistant", "content": [_block_dict(b) for b in blocks]}]
    except anthropic.APIError as exc:
        raise _translate(anthropic, exc) from None

    text, sources = _claude_answer(blocks)
    if response.stop_reason == "refusal":
        text, sources = "Claude declined to answer this question. Try asking it another way.", []
    elif response.stop_reason == "max_tokens":
        text += "\n\n(The answer was cut off because it ran long. Ask a narrower question for the rest.)"
    elif response.stop_reason == "pause_turn":
        text += "\n\n(The web search ran long and was stopped. Ask a narrower question for the rest.)"
    if not text.strip():
        text = "Claude returned no answer. Try asking again."
    if not web_search:
        del totals["web_searches"]
    return {
        "answer": text.strip(),
        "model": response.model,
        "effort": effort,
        "stop_reason": response.stop_reason,
        "web_search": web_search,
        "sources": sources,
        "usage": totals,
    }


# ── ChatGPT (OpenAI) and Grok (xAI) ──────────────────────────────────────────
# Both offer the same Responses API, so one request shape serves both.

def _headers(key):
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _responses_error(info, response, web_search=False):
    """Turn an error response into a message for the page. Never includes the key."""
    company = info["company"]
    try:
        error = (response.json() or {}).get("error") or {}
    except ValueError:
        error = {}
    if not isinstance(error, dict):
        error = {"message": str(error)}
    text = f"{error.get('code') or ''} {error.get('type') or ''} {error.get('message') or ''}".lower()
    status = response.status_code
    if status == 401:
        return AssistantError(f"{company} did not accept this key. Check that it was copied whole "
                              "and has not expired or been revoked.", 400)
    if "quota" in text or "credit" in text or "billing" in text:
        return AssistantError(f"The {company} account for this key has no credits left. "
                              "Add credits in its billing settings.", 400)
    if status == 403:
        return AssistantError("This API key is not allowed to use the chosen model. Pick another model, "
                              f"or check the key's project in the {company} console.", 400)
    if status == 404:
        return AssistantError(f"{company} does not offer the chosen model to this key. Pick another model.", 400)
    if status == 429:
        return AssistantError(f"{company} is limiting requests for this key right now. Try again in a minute.", 429)
    if web_search and status == 400 and ("web_search" in text or "web search" in text or "tool" in text):
        return AssistantError(f"{company} could not search the web with this model or effort level. "
                              "Pick another one, or turn off Search the web.", 400)
    if 400 <= status < 500:
        return AssistantError(f"{company} could not process this question. Try rewording it, "
                              "or choose another effort level.", 400)
    return AssistantError(f"{company} answered with an error ({status}). Try again shortly.", 502)


def _validate_responses_key(info, key):
    prefix = info["key_prefix"]
    if not key.startswith(prefix):
        raise AssistantError(f"That does not look like an {info['company']} API key (they start with {prefix}).")
    try:
        response = requests.get(f"{info['base_url']}/models", headers=_headers(key), timeout=30)
    except requests.RequestException:
        raise AssistantError(f"Could not reach {info['company']}. Check the internet connection.", 502) from None
    if not response.ok:
        raise _responses_error(info, response)


def _ask_responses(info, key, context, messages, model, effort, web_search=False):
    company = info["company"]
    body = {
        "model": model,
        "input": [{"role": "system", "content": _instructions(web_search) + "\n\nPortfolio summary:\n\n" + context},
                  *messages],
        "reasoning": {"effort": effort},
        "max_output_tokens": RESPONSES_MAX_OUTPUT_TOKENS,
        # Answer only; do not keep the conversation on the provider's servers.
        "store": False,
    }
    if web_search:
        body["tools"] = [{"type": "web_search"}]
        if info.get("caps_tool_calls"):
            body["max_tool_calls"] = WEB_SEARCH_MAX_USES
    try:
        # Reasoning at high effort can take minutes before the answer arrives.
        response = requests.post(f"{info['base_url']}/responses", headers=_headers(key), json=body,
                                 timeout=(15, 600))
    except requests.RequestException:
        raise AssistantError(f"Could not reach {company}. Check the internet connection.", 502) from None
    if not response.ok:
        raise _responses_error(info, response, web_search)
    try:
        data = response.json()
    except ValueError:
        raise AssistantError(f"{company} sent an answer that could not be read. Try again.", 502) from None

    texts, refused, sources, searches = [], False, [], 0
    for item in data.get("output") or []:
        if item.get("type") == "web_search_call":
            searches += 1
        if item.get("type") != "message":
            continue  # reasoning summaries, searches and the like
        for part in item.get("content") or []:
            if part.get("type") == "output_text" and part.get("text"):
                texts.append(part["text"])
                for note in part.get("annotations") or []:
                    if isinstance(note, dict) and note.get("type") == "url_citation":
                        _add_source(sources, note.get("url"), note.get("title"))
            elif part.get("type") == "refusal":
                refused = True
    if web_search and not sources:
        # Grok also lists every page it read; used when no inline citation was made.
        for cited in data.get("citations") or []:
            if isinstance(cited, dict):
                _add_source(sources, cited.get("url"), cited.get("title"))
            else:
                _add_source(sources, cited)
    if not web_search:
        sources = []
    text = "\n\n".join(texts).strip()
    stop_reason = "end_turn"
    if refused and not text:
        stop_reason = "refusal"
        text = f"{info['name']} declined to answer this question. Try asking it another way."
        sources = []
    elif data.get("status") == "incomplete":
        stop_reason = "max_tokens"
        text += "\n\n(The answer was cut off because it ran long. Ask a narrower question for the rest.)"
    if not text.strip():
        text = f"{info['name']} returned no answer. Try asking again."
    usage = data.get("usage") or {}
    cached = (usage.get("input_tokens_details") or {}).get("cached_tokens") or 0
    totals = {
        "input_tokens": usage.get("input_tokens") or 0,
        "output_tokens": usage.get("output_tokens") or 0,
        "cache_read_input_tokens": cached,
    }
    if web_search:
        totals["web_searches"] = searches
    return {
        "answer": text.strip(),
        "model": data.get("model") or model,
        "effort": effort,
        "stop_reason": stop_reason,
        "web_search": web_search,
        "sources": sources,
        "usage": totals,
    }
