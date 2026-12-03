"""Approvals bound to their content: fingerprints, expiry, single use, the open caps (task SI7).

Owner document: .cache/si-design/PLAN.md task SI7 ("approvals: kinds, fingerprints, expiry, single
    use, at most 5 open across all kinds, of which at most 1 normal and 1 URGENT safe-box
    release"; tests "a forged, replayed or content-swapped approval is refused; a fingerprint
    mismatch is refused"; mutation "an approval not bound to content"), 4.8 ("Approvals carry no
    code by e-mail": the paired page shows the approval_id and the first 8 hex characters of
    sha256(canonical content); the e-mail shows the same non-secret fingerprint; each item is
    single use and stays approvable until its expiry, recorded on the server side) and 4.17
    (a safe-box approval expires after 30 days).

Each approval stores sha256 of its canonical content. A decision names the approval_id, the
content it believes it decides, and the fingerprint he compared; all three must match the stored
row, the row must be OPEN and unexpired, and the decision closes it in the same transaction as
its APPROVAL_DECIDED ledger row and its receipt, so it can never be used twice.
"""

import hashlib
import json
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_safebox.ledger import Ledger, LedgerKind, LedgerTransaction, LedgerTx

FINGERPRINT_HEX: Final = 8
EXPIRY_NS: Final = 30 * 86_400 * 1_000_000_000
OPEN_MAX: Final = 5
OPEN_STATE: Final = "OPEN"
APPROVED: Final = "APPROVED"
REJECTED: Final = "REJECTED"
APPROVAL_COLUMNS: Final = (
    "approval_id", "kind", "content", "content_sha256", "opened_ns", "expires_ns", "state",
    "decided_ns",
)  # fmt: skip
"""The approval table's columns: no e-mail template carries one (the frozen template test)."""
PAIRING_COLUMNS: Final = (
    "request_id", "pair_code", "source_ip", "device_label", "pre_cookie_sha256",
    "device_cookie_sha256", "phrase",
)  # fmt: skip
"""The pairing tables' columns (SI8 serves pairing; the names are fixed here for that test)."""
_TABLE: Final = (
    "CREATE TABLE IF NOT EXISTS approval ("
    "approval_id TEXT PRIMARY KEY, kind TEXT NOT NULL, content TEXT NOT NULL, "
    "content_sha256 TEXT NOT NULL, opened_ns INTEGER NOT NULL, expires_ns INTEGER NOT NULL, "
    "state TEXT NOT NULL, decided_ns INTEGER NOT NULL)"
)


class ApprovalKind(StrEnum):
    SB_RELEASE = "SB_RELEASE"
    SB_RELEASE_URGENT = "SB_RELEASE_URGENT"
    CHARTER_CORE = "CHARTER_CORE"
    ACCOUNT_CHANGE = "ACCOUNT_CHANGE"


PER_KIND_MAX: Final = {ApprovalKind.SB_RELEASE: 1, ApprovalKind.SB_RELEASE_URGENT: 1}


class ApprovalError(ValueError):
    """FORGED, REPLAYED, EXPIRED, CONTENT, FINGERPRINT or CAP."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class Opened:
    approval_id: str
    kind: ApprovalKind
    fingerprint: str
    expires_ns: int


def canonical(content: Mapping[str, object]) -> str:
    return json.dumps(dict(content), sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def content_sha256(content: Mapping[str, object]) -> str:
    return hashlib.sha256(canonical(content).encode("ascii")).hexdigest()


def fingerprint(content: Mapping[str, object]) -> str:
    """The first 8 hex characters of sha256(canonical content): shown on the page and the mail."""
    return content_sha256(content)[:FINGERPRINT_HEX]


def _rows(
    transaction: LedgerTx | LedgerTransaction,
    statement: str,
    parameters: tuple[object, ...] = (),
) -> tuple[tuple[object, ...], ...]:
    if isinstance(transaction, LedgerTransaction):
        return transaction.rows(statement, parameters)
    return tuple(transaction.execute(statement, parameters))


def _change(
    transaction: LedgerTx | LedgerTransaction,
    statement: str,
    parameters: tuple[object, ...] = (),
) -> None:
    if isinstance(transaction, LedgerTransaction):
        transaction.change(statement, parameters)
    else:
        transaction.execute(statement, parameters)


class Approvals:
    """sbox.db approval: the open items he may decide on the paired page."""

    def __init__(self, ledger: Ledger) -> None:
        self._ledger = ledger
        with ledger.atomic() as tx:
            tx.execute(_TABLE)

    def _open_counts(self, tx: LedgerTx | LedgerTransaction, now_ns: int) -> dict[str, int]:
        found = _rows(
            tx,
            "SELECT kind, COUNT(*) FROM approval WHERE state = ? AND expires_ns > ? GROUP BY kind",
            (OPEN_STATE, now_ns),
        )
        return {str(kind): int(str(count)) for kind, count in found}

    def open(
        self,
        tx: LedgerTx | LedgerTransaction,
        kind: ApprovalKind,
        content: Mapping[str, object],
        *,
        now_ns: int,
    ) -> Opened:
        """A new item inside ``tx`` (the caller queues APPROVAL_NEEDED in the same one)."""
        counts = self._open_counts(tx, now_ns)
        if sum(counts.values()) >= OPEN_MAX or counts.get(kind.value, 0) >= PER_KIND_MAX.get(
            kind, OPEN_MAX
        ):
            raise ApprovalError("CAP")
        approval_id = "apv_" + secrets.token_hex(8)
        sha = content_sha256(content)
        expires = now_ns + EXPIRY_NS
        _change(
            tx,
            "INSERT INTO approval (approval_id, kind, content, content_sha256, opened_ns, "
            "expires_ns, state, decided_ns) VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
            (approval_id, kind.value, canonical(content), sha, now_ns, expires, OPEN_STATE),
        )
        tx.record(
            LedgerKind.APPROVAL_OPENED,
            {"approval_id": approval_id, "kind": kind.value, "content_sha256": sha},
        )
        return Opened(approval_id, kind, sha[:FINGERPRINT_HEX], expires)

    def decide(
        self,
        tx: LedgerTx | LedgerTransaction,
        approval_id: object,
        *,
        content: Mapping[str, object],
        shown_fingerprint: object,
        approve: bool,
        now_ns: int,
    ) -> tuple[ApprovalKind, str]:
        """His decision inside ``tx``: bound to the stored content, single use, unexpired."""
        if type(approval_id) is not str or type(shown_fingerprint) is not str:
            raise ApprovalError("FORGED")
        found = _rows(
            tx,
            "SELECT kind, content_sha256, expires_ns, state FROM approval WHERE approval_id = ?",
            (approval_id,),
        )
        if not found:
            raise ApprovalError("FORGED")
        kind, sha, expires, state = found[0]
        if state != OPEN_STATE:
            raise ApprovalError("REPLAYED")
        if now_ns >= int(str(expires)):
            raise ApprovalError("EXPIRED")
        if content_sha256(content) != sha:
            raise ApprovalError("CONTENT")
        if shown_fingerprint != str(sha)[:FINGERPRINT_HEX]:
            raise ApprovalError("FINGERPRINT")
        decision = APPROVED if approve else REJECTED
        _change(
            tx,
            "UPDATE approval SET state = ?, decided_ns = ? WHERE approval_id = ? AND state = ?",
            (decision, now_ns, approval_id, OPEN_STATE),
        )
        tx.record(
            LedgerKind.APPROVAL_DECIDED,
            {"approval_id": approval_id, "decision": decision, "content_sha256": str(sha)},
        )
        return ApprovalKind(str(kind)), decision
