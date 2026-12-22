"""Ask Your Portfolio: plain-English questions answered by Claude.

The user enters their own Anthropic API key in Settings; it is stored only in
this installation's settings table and sent only to Anthropic. Each question is
one Messages API call carrying a compact summary of the selected portfolio
(holdings, values, income, yields, categories) and the conversation so far.
Nothing is sent until the user asks a question.

The anthropic package is imported when a question is asked, so an install
without it still runs; the page then says what is missing.
"""

import hashlib
from datetime import date

KEY_SETTING = "anthropic_api_key"
KEY_URL = "https://platform.claude.com/keys/api-keys"
TERMS_URL = "https://www.anthropic.com/legal/commercial-terms"
MODEL = "claude-opus-5-5"

MAX_QUESTION_CHARS = 2000
MAX_TURN_CHARS = 12000
MAX_HISTORY_MESSAGES = 20

SYSTEM_PROMPT = """You answer questions about one person's investment portfolio inside Portfolio Tracker, a desktop app for income investors.

The portfolio summary below is the only data you have. It was exported from the app when the question was asked. Use it to answer, show the figures you used, and do the arithmetic carefully. When the answer needs data the summary does not hold (price history, payout history, news, tax lots, anything after the summary's date), say so plainly and name the screen in the app that has it, if you know one: Distributions, Dividend Calendar, Cash Flow Calendar, Action Center, Sector Exposure, How does my account change if I buy this?, Portfolio Replacement Analyzer. Do not guess values.

This is education and record-keeping, not financial advice. Explain, compare and point out risks and trade-offs, but do not tell the person to buy, sell or hold a specific security. If asked what to buy or sell, describe what the data shows and the questions worth weighing instead.

Amounts are US dollars. "Income" means estimated annual distributions unless the question says otherwise; monthly figures are annual divided by 12. Keep answers short: a direct answer first, then the supporting numbers, using a small table when comparing several holdings."""


class AssistantError(Exception):
    """A problem to show the user; status is the HTTP status to answer with."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ── Key ──────────────────────────────────────────────────────────────────────

def load_key(conn):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (KEY_SETTING,)).fetchone()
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
        return AssistantError("This API key is not allowed to use the model. Check its workspace in the Claude Console.", 400)
    if isinstance(exc, anthropic.RateLimitError):
        return AssistantError("Anthropic is limiting requests for this key right now. Try again in a minute.", 429)
    if isinstance(exc, anthropic.BadRequestError):
        text = str(getattr(exc, "message", "") or "")
        if "anthropic-workspace-id" in text.lower():
            return AssistantError("This key is scoped to the whole organization. Create one scoped to a single workspace.", 400)
        if "credit balance" in text.lower():
            return AssistantError("The Anthropic account for this key has no credits left. Add credits under Billing in the Claude Console.", 400)
        return AssistantError("Anthropic could not process this question. Try rewording it.", 400)
    if isinstance(exc, anthropic.APIStatusError):
        return AssistantError(f"Anthropic answered with an error ({exc.status_code}). Try again shortly.", 502)
    if isinstance(exc, anthropic.APIConnectionError):
        return AssistantError("Could not reach Anthropic. Check the internet connection.", 502)
    return AssistantError("The question could not be sent to Anthropic.", 502)


def validate_key(key):
    """Check the key with a free request (listing models)."""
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


def ask(key, context, messages):
    """Send one question; returns {answer, model, usage, stop_reason}."""
    anthropic, client = _client(key)
    try:
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            output_config={"effort": "medium"},
            # On a policy decline, Anthropic retries on a fallback model it picks.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=[
                {"type": "text", "text": SYSTEM_PROMPT},
                # The summary is the same for every question until holdings
                # change, so cache it with the instructions in front of it.
                {"type": "text", "text": "Portfolio summary:\n\n" + context,
                 "cache_control": {"type": "ephemeral"}},
            ],
            messages=messages,
        )
    except anthropic.APIError as exc:
        raise _translate(anthropic, exc) from None

    text = "\n\n".join(b.text for b in response.content if b.type == "text").strip()
    if response.stop_reason == "refusal":
        text = "Claude declined to answer this question. Try asking it another way."
    elif response.stop_reason == "max_tokens":
        text += "\n\n(The answer was cut off because it ran long. Ask a narrower question for the rest.)"
    if not text:
        text = "Claude returned no answer. Try asking again."
    usage = response.usage
    return {
        "answer": text,
        "model": response.model,
        "stop_reason": response.stop_reason,
        "usage": {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cache_read_input_tokens": getattr(usage, "cache_read_input_tokens", 0) or 0,
        },
    }
