"""sbox.db mail_identity: the one recipient, the sender and the SMTP host (task SI7; CA-04).

Owner document: .cache/si-design/PLAN.md 4.17 ("Mail identity": the recipient, the sender address
    and the SMTP host and port live in sbox.db mail_identity (versioned, hashed, with history);
    core never sets them, and mail.send fields never carry an address; set at setup through the
    root wrapper ``trader-safebox mail set``, the recipient later also on the safe-box page),
    4.8 (a recipient change sends the receipt to both the old and the new address) and the SI7
    "Must NOT": send to anyone but the address in mail_identity.

The app password is not here: it is a vault entry (no secret in sbox.db); the sender reads it at
send time. Every version is attested by its MAIL_IDENTITY ledger row, and a version the ledger does
not attest refuses the start.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Final

from trader_safebox.ledger import Ledger, LedgerKind, LedgerTx
from trader_safebox.vault.clock import Clock

SMTP_PORT: Final = 587
"""FN12: submission with STARTTLS only."""
ADDRESS: Final = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})+")
HOST: Final = re.compile(r"[a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63})+")
ACTORS: Final = frozenset({"ROOT_WRAPPER", "HUMAN_SAFEBOX"})
_TABLE: Final = (
    "CREATE TABLE IF NOT EXISTS mail_identity ("
    "version INTEGER PRIMARY KEY, sender TEXT NOT NULL, recipient TEXT NOT NULL, "
    "smtp_host TEXT NOT NULL, smtp_port INTEGER NOT NULL, sha256 TEXT NOT NULL, "
    "actor TEXT NOT NULL, at_ns INTEGER NOT NULL)"
)


class IdentityError(ValueError):
    """An address or host out of form, an actor that may not set it, or an unattested row."""


@dataclass(frozen=True, slots=True)
class Identity:
    version: int
    sender: str
    recipient: str
    smtp_host: str
    smtp_port: int
    sha256: str


def _sha(sender: str, recipient: str, host: str, port: int) -> str:
    text = json.dumps(
        {"recipient": recipient, "sender": sender, "smtp_host": host, "smtp_port": port},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _check(sender: str, recipient: str, host: str, port: int) -> None:
    if ADDRESS.fullmatch(sender) is None or ADDRESS.fullmatch(recipient) is None:
        raise IdentityError("an address out of form")
    if HOST.fullmatch(host) is None or port != SMTP_PORT:
        raise IdentityError("the SMTP host is a DNS name on port 587")


class MailIdentity:
    """Every version of the identity; the newest is in force (None before setup)."""

    def __init__(self, ledger: Ledger, clock: Clock) -> None:
        self._ledger = ledger
        self._clock = clock
        with ledger.atomic() as tx:
            tx.execute(_TABLE)
        self._current = self._attested()

    def _attested(self) -> Identity | None:
        rows = self._ledger.read(
            "SELECT version, sender, recipient, smtp_host, smtp_port, sha256 FROM mail_identity "
            "ORDER BY version"
        )
        notary = [
            (fields.get("version"), fields.get("sha256"))
            for _seq, _kind, fields in self._ledger.timeline((LedgerKind.MAIL_IDENTITY,))
        ]
        if len(rows) != len(notary):
            raise IdentityError("a mail identity without its ledger record")
        current = None
        for expected, (row, attest) in enumerate(zip(rows, notary, strict=True), start=1):
            version, sender, recipient, host, port, sha = row
            current = Identity(int(str(version)), str(sender), str(recipient), str(host),
                               int(str(port)), str(sha))  # fmt: skip
            if (
                current.version != expected
                or (version, sha) != attest
                or _sha(current.sender, current.recipient, current.smtp_host, current.smtp_port)
                != sha
            ):
                raise IdentityError("a mail identity the notary does not attest")
        return current

    def current(self) -> Identity | None:
        return self._current

    def write(  # noqa: PLR0913 - one version, every part named
        self,
        tx: LedgerTx,
        *,
        sender: str,
        recipient: str,
        smtp_host: str,
        smtp_port: int,
        actor: str,
    ) -> Identity:
        """A new version inside ``tx`` (the caller queues the receipt in the same one)."""
        if actor not in ACTORS:
            raise IdentityError("only the root wrapper or his page sets the identity")
        _check(sender, recipient, smtp_host, smtp_port)
        version = 1 if self._current is None else self._current.version + 1
        sha = _sha(sender, recipient, smtp_host, smtp_port)
        tx.execute(
            "INSERT INTO mail_identity (version, sender, recipient, smtp_host, smtp_port, sha256, "
            "actor, at_ns) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (version, sender, recipient, smtp_host, smtp_port, sha, actor,
             self._clock.now_utc_ns()),
        )  # fmt: skip
        tx.record(LedgerKind.MAIL_IDENTITY, {"version": version, "sha256": sha, "actor": actor})
        self._pending = Identity(version, sender, recipient, smtp_host, smtp_port, sha)
        return self._pending

    def committed(self) -> None:
        self._current = self._pending
