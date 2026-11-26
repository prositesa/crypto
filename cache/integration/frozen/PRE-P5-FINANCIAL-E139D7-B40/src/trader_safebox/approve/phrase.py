"""His anti-phishing phrase (task SI7; ATK-10).

Owner document: .cache/si-design/PLAN.md 4.8 (at the FIRST pairing he sets the phrase with
    ``trader-safebox phrase`` at the router terminal; it is stored only in sbox.db and never in
    any sbox.sock answer, GuardFacts or link.open; changing it uses the root wrapper) and 4.17
    ("Every e-mail sbox sends carries his anti-phishing phrase in its first line").

Only the root wrapper sets it: root.sock phrase.set calls consent/live.py ``Consent.set_phrase``,
which writes the row (``write``, refusing any other actor), its PHRASE_SET ledger row and its
receipt in one transaction. The phrase is not a credential: it lets him tell a real safe-box page
or mail from a fake one.
"""

import unicodedata
from typing import Final

from trader_safebox.ledger import Ledger, LedgerTx

PHRASE_MIN: Final = 3
PHRASE_MAX: Final = 60
ROOT_WRAPPER: Final = "ROOT_WRAPPER"
_TABLE: Final = (
    "CREATE TABLE IF NOT EXISTS phrase ("
    "id INTEGER PRIMARY KEY CHECK (id = 1), text TEXT NOT NULL, at_ns INTEGER NOT NULL)"
)


class PhraseError(ValueError):
    """A phrase out of form, or a setter other than the root wrapper."""


def _check(text: str) -> str:
    text = unicodedata.normalize("NFC", text.strip())
    if not PHRASE_MIN <= len(text) <= PHRASE_MAX:
        raise PhraseError("the phrase has 3 to 60 characters")
    if any(unicodedata.category(ch) in {"Cc", "Cf", "Zl", "Zp"} for ch in text):
        raise PhraseError("the phrase is one plain line")
    return text


class PhraseStore:
    def __init__(self, ledger: Ledger) -> None:
        self._ledger = ledger
        with ledger.atomic() as tx:
            tx.execute(_TABLE)

    def current(self) -> str | None:
        rows = self._ledger.read("SELECT text FROM phrase WHERE id = 1")
        return None if not rows else str(rows[0][0])

    def write(self, tx: LedgerTx, text: str, *, actor: str, at_ns: int) -> None:
        """The phrase inside ``tx`` (the caller records PHRASE_SET and queues the receipt)."""
        if actor != ROOT_WRAPPER:
            raise PhraseError("only the root wrapper sets the phrase")
        tx.execute(
            "INSERT OR REPLACE INTO phrase (id, text, at_ns) VALUES (1, ?, ?)",
            (_check(text), at_ns),
        )
