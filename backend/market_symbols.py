import re


# Historical broker exports keep the ticker that existed on the trade date.
# These aliases represent the same security and must share one accounting lot,
# while market data is requested under the current Yahoo symbol.
_ACCOUNTING_SYMBOL_ALIASES = {
    "AITXD": "AITX",  # temporary post-reverse-split suffix
    "NYCB": "FLG",    # renamed Flagstar Financial
    "WPAY": "TOPW",   # renamed Roundhill Top WeeklyPay ETF
}

# Share classes stored the way Fidelity writes them (no separator), with the
# Yahoo spelling each is priced under.
_SHARE_CLASS_SYMBOLS = {
    "BRKA": "BRK-A",
    "BRKB": "BRK-B",
}
_SHARE_CLASS_SEPARATORS = re.compile(r"[/.\- ]")


def accounting_symbol_for_ticker(ticker):
    """Return the stable/current symbol used to join one economic position."""
    symbol = (ticker or "").strip().upper()
    return _ACCOUNTING_SYMBOL_ALIASES.get(symbol, symbol)


def stored_symbol_for_ticker(ticker):
    """The spelling a broker's symbol is stored under.

    Brokers disagree on share classes: Fidelity writes BRKB, Schwab BRK/B,
    Robinhood BRK.B, Yahoo BRK-B. Berkshire is stored as Fidelity's BRKB
    whatever the broker wrote, so one stock is one symbol across accounts; the
    app prices it as BRK-B. Any other slash becomes Yahoo's hyphen (BF/B ->
    BF-B): a slash cannot travel in the app's per-ticker URLs, so a holding
    stored with one could not be edited, renamed, deleted or researched.
    """
    symbol = str(ticker or "").strip().upper()
    compact = _SHARE_CLASS_SEPARATORS.sub("", symbol)
    if compact != symbol and compact in _SHARE_CLASS_SYMBOLS:
        return compact
    return symbol.replace("/", "-")


def accounting_aliases_for_ticker(ticker):
    """Return every stored symbol that belongs to the same accounting lot."""
    canonical = accounting_symbol_for_ticker(ticker)
    aliases = [canonical]
    aliases.extend(
        alias for alias, target in _ACCOUNTING_SYMBOL_ALIASES.items()
        if target == canonical
    )
    return tuple(dict.fromkeys(aliases))


def yahoo_symbol_for_ticker(ticker):
    """Convert common broker ticker spellings to Yahoo Finance symbols."""
    symbol = accounting_symbol_for_ticker(ticker)
    if symbol in _SHARE_CLASS_SYMBOLS:
        return _SHARE_CLASS_SYMBOLS[symbol]

    preferred = re.match(r"^([A-Z]+)-?PR([A-Z])$", symbol)
    if preferred:
        return f"{preferred.group(1)}-P{preferred.group(2)}"

    return symbol
