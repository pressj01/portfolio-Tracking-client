"""Which broker account each portfolio imports from, so a file for the wrong
account is stopped before it changes anything.

Schwab names the account in every single-account export: a positions file
starts with "Positions for account <name> ...123 as of ...", and a transactions
file is saved as "<name>_XXX123_Transactions_<date>.csv". Only those last
digits are kept -- never a full account number. The first import of an
account into a portfolio links the two (table ``broker_accounts``, migration
12). After that, a file for an account linked to another portfolio, or a file
for a different account than the portfolio's own, is refused unless the user
confirms it, which moves the link.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

_FIRST_LINE = re.compile(r"for account\s+(?P<label>.*?)\s*\.{3}\s*(?P<ref>\d{3,4})\b", re.IGNORECASE)
_FILE_NAME = re.compile(r"(?:^|[_\- ])X{2,}(?P<ref>\d{3,4})(?=[_\- .])", re.IGNORECASE)
_SINGLE_ACCOUNT_FORMATS = {"schwab": "schwab", "schwab_transactions": "schwab"}


def account_from_file(fmt, filename, path=None):
    """{broker, ref, label, found_in} for a single-account broker export, or None."""
    broker = _SINGLE_ACCOUNT_FORMATS.get(str(fmt or "").strip().lower())
    if not broker:
        return None
    first = ""
    if path:
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as handle:
                first = handle.readline()
        except OSError:
            first = ""
    match = _FIRST_LINE.search(first.replace('"', " "))
    if match:
        label = re.sub(r"\s+", " ", match.group("label")).strip()
        return {"broker": broker, "ref": match.group("ref"), "label": label or None, "found_in": "first line"}
    name = str(filename or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    match = _FILE_NAME.search(name)
    if match:
        label = name[:match.start()].replace("_", " ").strip(" -") or None
        return {"broker": broker, "ref": match.group("ref"), "label": label, "found_in": "file name"}
    return None


def _profile_name(conn, profile_id):
    row = conn.execute("SELECT name FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    return (row[0] if row else None) or f"portfolio {profile_id}"


def _broker_name(broker):
    return {"schwab": "Schwab"}.get(broker, str(broker or "").title())


def check(conn, profile_id, account):
    """None when the file may go into this portfolio, else a mismatch for the
    preview's ``account_match`` (matched False, message, overridable)."""
    if not account:
        return None
    broker, ref = account["broker"], account["ref"]
    try:
        row = conn.execute("SELECT profile_id FROM broker_accounts WHERE broker = ? AND account_ref = ?",
                           (broker, ref)).fetchone()
        own = [r[0] for r in conn.execute(
            "SELECT account_ref FROM broker_accounts WHERE broker = ? AND profile_id = ? AND account_ref != ?",
            (broker, profile_id, ref))]
    except Exception:          # table not there yet: nothing to compare against
        return None
    target = _profile_name(conn, profile_id)
    name = _broker_name(broker)
    linked = int(row[0]) if row else None
    if linked is not None and linked != int(profile_id):
        other = _profile_name(conn, linked)
        message = (f"This file is for {name} account ...{ref}, which you import into {other}, "
                   f"but {target} is selected. Switch to {other} before importing.")
        return {"matched": False, "reason": "broker_account_linked_elsewhere", "message": message,
                "overridable": True, "file_account": ref, "linked_profile": other}
    if own:
        accounts = ", ".join(f"...{r}" for r in own)
        message = (f"{target} imports from {name} account {accounts}, but this file is for account ...{ref}. "
                   f"Check that you picked the right file.")
        return {"matched": False, "reason": "broker_account_changed", "message": message,
                "overridable": True, "file_account": ref, "linked_profile": None}
    return None


def remember(conn, profile_id, account):
    """Link the file's account to this portfolio. A portfolio keeps one account
    per broker, so confirming a different one replaces the old link."""
    if not account:
        return
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    try:
        conn.execute("DELETE FROM broker_accounts WHERE broker = ? AND profile_id = ? AND account_ref != ?",
                     (account["broker"], profile_id, account["ref"]))
        conn.execute(
            """INSERT INTO broker_accounts (broker, account_ref, profile_id, label, first_seen, last_seen)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(broker, account_ref) DO UPDATE SET
                   profile_id = excluded.profile_id,
                   label = COALESCE(excluded.label, broker_accounts.label),
                   first_seen = CASE WHEN broker_accounts.profile_id = excluded.profile_id
                                     THEN broker_accounts.first_seen ELSE excluded.first_seen END,
                   last_seen = excluded.last_seen""",
            (account["broker"], account["ref"], int(profile_id), account.get("label"), now, now))
        conn.commit()
    except Exception:
        pass
