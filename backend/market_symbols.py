import re


# Historical broker exports keep the ticker that existed on the trade date.
# These aliases represent the same security and must share one accounting lot,
# while market data is requested under the current Yahoo symbol.
_ACCOUNTING_SYMBOL_ALIASES = {
    "AITXD": "AITX",  # temporary post-reverse-split suffix
    "NYCB": "FLG",    # renamed Flagstar Financial
    "WPAY": "TOPW",   # renamed Roundhill Top WeeklyPay ETF
    "TUGN": "SEPQ",   # STF Tactical Growth & Income ETF, renamed Aug 2026
}

# Funds a broker exports by CUSIP instead of their ticker (some brokers do
# this for some ETFs). Unlike a rename above, the CUSIP is only another way of
# writing today's ticker, so imports store the ticker: one position, one row.
_BROKER_CUSIP_SYMBOLS = {
    "53656F169": "SEPQ",  # STF Tactical Growth & Income ETF
}
_ACCOUNTING_SYMBOL_ALIASES.update(_BROKER_CUSIP_SYMBOLS)

# The lists as shipped, before any pair the user saves (load_broker_cusip_symbols).
_BUILTIN_BROKER_CUSIP_SYMBOLS = dict(_BROKER_CUSIP_SYMBOLS)
_BUILTIN_ACCOUNTING_SYMBOL_ALIASES = dict(_ACCOUNTING_SYMBOL_ALIASES)

# Share classes stored the way Fidelity writes them (no separator), with the
# Yahoo spelling each is priced under.
_SHARE_CLASS_SYMBOLS = {
    "BRKA": "BRK-A",
    "BRKB": "BRK-B",
}
_SHARE_CLASS_SEPARATORS = re.compile(r"[/.\- ]")
# A share class written with a dot or a space (BRK.B, BF.B, HEI.A, BRK B):
# Yahoo spells it with a hyphen. Only classes A-C, so an exchange suffix such
# as PGDC.V (TSX Venture), VOD.L (London) or SHOP.TO is left alone.
_DOTTED_SHARE_CLASS = re.compile(r"^([A-Z]{1,5})[. ]([ABC])$")


def accounting_symbol_for_ticker(ticker):
    """Return the stable/current symbol used to join one economic position."""
    symbol = (ticker or "").strip().upper()
    return _ACCOUNTING_SYMBOL_ALIASES.get(symbol, symbol)


def stored_symbol_for_ticker(ticker):
    """The spelling a broker's symbol is stored under.

    Only a slash changes: it cannot travel in the app's per-ticker URLs, so a
    holding stored with one could not be edited, renamed, deleted or
    researched. Schwab's BRK/B is stored as Fidelity's BRKB, so a Schwab and a
    Fidelity account hold one symbol (the app prices it as BRK-B); any other
    slash becomes Yahoo's hyphen (BF/B -> BF-B).

    Every spelling without a slash is kept as written (BRK-B, BRK.B, BRK B
    included). Those already work, and databases hold them: a transaction's
    duplicate-check key includes its ticker, so respelling them would make a
    re-import of an earlier file add every such trade a second time.

    A fund exported by CUSIP (_BROKER_CUSIP_SYMBOLS) is stored under its
    ticker. _merge_broker_cusip_tickers in app.py moves the rows saved before
    this and refreshed their duplicate-check keys, so a re-import still matches.
    """
    symbol = str(ticker or "").strip().upper()
    if symbol in _BROKER_CUSIP_SYMBOLS:
        return _BROKER_CUSIP_SYMBOLS[symbol]
    if "/" not in symbol:
        return symbol
    compact = _SHARE_CLASS_SEPARATORS.sub("", symbol)
    if compact in _SHARE_CLASS_SYMBOLS:
        return compact
    return symbol.replace("/", "-")


def broker_cusip_symbols():
    """{CUSIP: ticker} for funds a broker exports by CUSIP."""
    return dict(_BROKER_CUSIP_SYMBOLS)


def load_broker_cusip_symbols(mapping):
    """Make the user's {CUSIP: ticker} pairs exactly the ones in `mapping`.

    Both dictionaries go back to the built-in lists first, so a pair the
    current database no longer has does not outlive it: restoring a backup
    from before a pair was saved must drop that pair, not keep rewriting the
    CUSIP on import.
    """
    _BROKER_CUSIP_SYMBOLS.clear()
    _BROKER_CUSIP_SYMBOLS.update(_BUILTIN_BROKER_CUSIP_SYMBOLS)
    _ACCOUNTING_SYMBOL_ALIASES.clear()
    _ACCOUNTING_SYMBOL_ALIASES.update(_BUILTIN_ACCOUNTING_SYMBOL_ALIASES)
    register_broker_cusip_symbols(mapping)


def register_broker_cusip_symbols(mapping):
    """Add {CUSIP: ticker} pairs the user chose (Health of Data), saved in the
    broker_cusip_symbols table, to the ones built in above. Imports store the
    ticker from then on and the two spellings join one position."""
    for cusip, ticker in (mapping or {}).items():
        cusip = str(cusip or "").strip().upper()
        ticker = str(ticker or "").strip().upper()
        if cusip and ticker and cusip != ticker:
            _BROKER_CUSIP_SYMBOLS[cusip] = ticker
            _ACCOUNTING_SYMBOL_ALIASES[cusip] = ticker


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

    share_class = _DOTTED_SHARE_CLASS.match(symbol)
    if share_class:
        return f"{share_class.group(1)}-{share_class.group(2)}"

    return symbol
