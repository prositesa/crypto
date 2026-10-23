"""Approval fingerprints and the pure rules of an approval item (si-design 4.8, 4.13, 4.16, 4.17).

Owner document: .cache/si-design/PLAN.md section 4.8 ("Approvals carry no code by e-mail": the
    paired page shows the approval_id and the first 8 hex characters of sha256(canonical
    content), the e-mail the same non-secret fingerprint; each item is single use and approvable
    until its expiry), 4.13 step 2 (at most 1 normal and 1 URGENT safe-box release pending; URGENT
    only from sbox's own records), 4.16 (the involvement budget), 4.17 (the approval mail expires
    after 30 days) and task SI7 ("approvals: kinds, fingerprints, expiry, single use, at most 5 open
    across all kinds, of which at most 1 normal and 1 URGENT safe-box release"; tests: a forged,
    replayed or content-swapped approval is refused, a fingerprint mismatch is refused; mutation:
    an approval not bound to content).
Filled in: the CACHE candidate SB-SI7-CACHE (2026-10-23). Not adopted.

The content of an item is bound by the FULL sha256 of its canonical bytes: the domain tag, the
kind and the canonical JSON of the content (sorted keys, no spaces, ASCII escapes; only dict with
str keys, list or tuple, str, int, bool and None; no float). The 8-hex display fingerprint is for
his eyes only and never decides anything.

``open_item`` refuses an item beyond the caps. ``decide`` takes his act as sbox receives it from
the paired page (the approval_id, the kind, APPROVE or REJECT and the sha256 of the canonical
content the page showed him) together with the content sbox recomputes from its own records now,
and refuses, in this order: a malformed input; an unknown approval_id (forged); an approval_id
already consumed (replayed); an item that is no longer open; a kind that differs; an expired item;
a fingerprint that differs from the opened one; and, for APPROVE, current content that differs
from the opened one (content swapped). REJECT is never blocked by a swap: rejecting is safe.

Not here: storage, the consumed set's persistence, the INSTALL and ROLLBACK tokens and their
signatures, REBASED re-opening (4.13 step 2), reminders, the monthly approval budget and the
device, CSRF, Host, Origin and source checks of the paired page (SI8). Pure: no I/O, no clock;
every time is passed in as UTC milliseconds.
"""

import json
import re
from dataclasses import dataclass, replace
from enum import StrEnum
from hashlib import sha256
from typing import Final

DAY_MS: Final = 86_400_000
APPROVAL_TTL_MS: Final = 30 * DAY_MS
MAX_OPEN: Final = 5
MAX_OPEN_RELEASES_PER_CLASS: Final = 1
DISPLAY_HEX: Final = 8
MAX_CANONICAL_BYTES: Final = 262_144
MAX_DEPTH: Final = 16
UINT64_MAX: Final = 2**64 - 1
INT64_MIN: Final = -(2**63)
CONTENT_DOMAIN: Final = b"trader-safebox/approval-content/v1\n"
_APPROVAL_ID: Final = re.compile(r"[0-9a-f]{32}")
_SHA256_HEX: Final = re.compile(r"[0-9a-f]{64}")

APPROVAL_TABLE_FIELDS: Final = frozenset(
    {
        "approval_id",
        "content_sha256",
        "presented_sha256",
        "canonical_content",
        "consumed",
        "consumed_ids",
        "install_token",
        "rollback_token",
        "signature",
    }
)
"""The approval-table fields that act on or identify an item: no e-mail template may carry one.
The e-mail shows only the 8-hex display fingerprint (si-design 4.8)."""


class ApprovalKind(StrEnum):
    """What he is asked to approve (si-design 4.4 web.sock sb.approve and charter.approve; Q17)."""

    SAFEBOX_RELEASE = "SAFEBOX_RELEASE"
    CHARTER_RULE = "CHARTER_RULE"
    LAPTOP_BUNDLE = "LAPTOP_BUNDLE"


class ApprovalState(StrEnum):
    """The life of an item: OPEN until his act or its expiry."""

    OPEN = "OPEN"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class ActDecision(StrEnum):
    """His answer on the paired page."""

    APPROVE = "APPROVE"
    REJECT = "REJECT"


class ApprovalRefusal(StrEnum):
    """Why an item was not opened or an act not accepted."""

    BAD_INPUT = "BAD_INPUT"
    DUPLICATE_ID = "DUPLICATE_ID"
    URGENT_NOT_ALLOWED = "URGENT_NOT_ALLOWED"
    CAP_TOTAL = "CAP_TOTAL"
    CAP_RELEASE_NORMAL = "CAP_RELEASE_NORMAL"
    CAP_RELEASE_URGENT = "CAP_RELEASE_URGENT"
    FORGED = "FORGED"
    REPLAYED = "REPLAYED"
    NOT_OPEN = "NOT_OPEN"
    KIND_MISMATCH = "KIND_MISMATCH"
    EXPIRED = "EXPIRED"
    FINGERPRINT_MISMATCH = "FINGERPRINT_MISMATCH"
    CONTENT_SWAPPED = "CONTENT_SWAPPED"


class ApprovalRefusedError(ValueError):
    """A refused item or act. The message names the reason only, never an offered value."""

    def __init__(self, reason: ApprovalRefusal) -> None:
        super().__init__(f"approval refused: {reason.value}")
        self.reason = reason


@dataclass(frozen=True, slots=True, kw_only=True)
class ApprovalItem:
    """One approval item as sbox records it."""

    approval_id: str
    kind: ApprovalKind
    urgent: bool
    content_sha256: str
    opened_utc_ms: int
    expires_utc_ms: int
    state: ApprovalState


@dataclass(frozen=True, slots=True, kw_only=True)
class ApprovalAct:
    """His act as sbox receives it from the paired page."""

    approval_id: str
    kind: ApprovalKind
    decision: ActDecision
    presented_sha256: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ApprovalOutcome:
    """An accepted act: the decided item and the consumed set that now holds its id."""

    item: ApprovalItem
    consumed: frozenset[str]


def _refused(reason: ApprovalRefusal) -> ApprovalRefusedError:
    return ApprovalRefusedError(reason)


def _uint64(value: object) -> bool:
    return type(value) is int and 0 <= value <= UINT64_MAX


def _utf8(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _canonical_scalar(value: object) -> bool:
    return (
        value is None
        or type(value) is bool
        or (type(value) is int and INT64_MIN <= value <= UINT64_MAX)
        or (type(value) is str and _utf8(value))
    )


def _canonical_value(value: object, depth: int) -> bool:
    if depth > MAX_DEPTH:
        return False
    if type(value) is list or type(value) is tuple:
        return all(_canonical_value(item, depth + 1) for item in value)
    if type(value) is dict:
        return all(type(key) is str and _utf8(key) for key in value) and all(
            _canonical_value(item, depth + 1) for item in value.values()
        )
    return _canonical_scalar(value)


def canonical_content(kind: ApprovalKind, content: dict[str, object]) -> bytes:
    """The canonical bytes the fingerprint covers: domain tag, kind, canonical JSON of content."""
    if type(kind) is not ApprovalKind or type(content) is not dict:
        raise _refused(ApprovalRefusal.BAD_INPUT)
    if not _canonical_value(content, 0):
        raise _refused(ApprovalRefusal.BAD_INPUT)
    body = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    data = CONTENT_DOMAIN + kind.value.encode("ascii") + b"\n" + body.encode("ascii")
    if len(data) > MAX_CANONICAL_BYTES:
        raise _refused(ApprovalRefusal.BAD_INPUT)
    return data


def content_sha256(kind: ApprovalKind, content: dict[str, object]) -> str:
    """The full fingerprint: the lowercase hex sha256 of ``canonical_content``."""
    return sha256(canonical_content(kind, content)).hexdigest()


def display_fingerprint(digest: str) -> str:
    """The first 8 hex characters of a full fingerprint, as the page and the e-mail show them."""
    if not _sha256_hex(digest):
        raise _refused(ApprovalRefusal.BAD_INPUT)
    return digest[:DISPLAY_HEX]


def _approval_id(value: object) -> bool:
    return type(value) is str and _APPROVAL_ID.fullmatch(value) is not None


def _sha256_hex(value: object) -> bool:
    return type(value) is str and _SHA256_HEX.fullmatch(value) is not None


def _exactly(value: object, kind: type) -> bool:
    return type(value) is kind


def _item_ok(item: object) -> bool:
    """Every field of a stored item has its exact type and shape (dataclasses check nothing)."""
    return (
        type(item) is ApprovalItem
        and _approval_id(item.approval_id)
        and _exactly(item.kind, ApprovalKind)
        and _exactly(item.urgent, bool)
        and (not item.urgent or item.kind is ApprovalKind.SAFEBOX_RELEASE)
        and _sha256_hex(item.content_sha256)
        and _uint64(item.opened_utc_ms)
        and _uint64(item.expires_utc_ms)
        and item.opened_utc_ms <= item.expires_utc_ms
        and _exactly(item.state, ApprovalState)
    )


def _act_ok(act: object) -> bool:
    return (
        type(act) is ApprovalAct
        and _approval_id(act.approval_id)
        and _exactly(act.kind, ApprovalKind)
        and _exactly(act.decision, ActDecision)
        and _sha256_hex(act.presented_sha256)
    )


def _consumed_ok(consumed: object) -> bool:
    return type(consumed) is frozenset and all(_approval_id(value) for value in consumed)


def _items_ok(items: object, now_utc_ms: int) -> bool:
    if type(items) is not tuple or not all(_item_ok(item) for item in items):
        return False
    ids = [item.approval_id for item in items]
    return len(ids) == len(set(ids)) and all(item.opened_utc_ms <= now_utc_ms for item in items)


def _open_now(items: tuple[ApprovalItem, ...], now_utc_ms: int) -> list[ApprovalItem]:
    return [
        item
        for item in items
        if item.state is ApprovalState.OPEN and now_utc_ms < item.expires_utc_ms
    ]


def _cap_refusal(
    items: tuple[ApprovalItem, ...], kind: ApprovalKind, *, urgent: bool, now_utc_ms: int
) -> ApprovalRefusal | None:
    open_now = _open_now(items, now_utc_ms)
    if len(open_now) >= MAX_OPEN:
        return ApprovalRefusal.CAP_TOTAL
    if kind is not ApprovalKind.SAFEBOX_RELEASE:
        return None
    same_class = sum(
        1
        for item in open_now
        if item.kind is ApprovalKind.SAFEBOX_RELEASE and item.urgent is urgent
    )
    if same_class < MAX_OPEN_RELEASES_PER_CLASS:
        return None
    return ApprovalRefusal.CAP_RELEASE_URGENT if urgent else ApprovalRefusal.CAP_RELEASE_NORMAL


def open_item(
    items: tuple[ApprovalItem, ...],
    consumed: frozenset[str],
    *,
    approval_id: str,
    kind: ApprovalKind,
    urgent: bool,
    content: dict[str, object],
    now_utc_ms: int,
) -> ApprovalItem:
    """A new OPEN item expiring APPROVAL_TTL_MS after ``now_utc_ms``, or ApprovalRefusedError.

    Open means state OPEN and not yet expired; at most MAX_OPEN across all kinds, of which at most
    one normal and one URGENT safe-box release. Only a safe-box release may be URGENT, and an id is
    never reused (neither an existing item's nor a consumed one)."""
    if not (
        _uint64(now_utc_ms)
        and _items_ok(items, now_utc_ms)
        and _consumed_ok(consumed)
        and _approval_id(approval_id)
        and _exactly(kind, ApprovalKind)
        and _exactly(urgent, bool)
        and now_utc_ms + APPROVAL_TTL_MS <= UINT64_MAX
    ):
        raise _refused(ApprovalRefusal.BAD_INPUT)
    digest = content_sha256(kind, content)
    if urgent and kind is not ApprovalKind.SAFEBOX_RELEASE:
        raise _refused(ApprovalRefusal.URGENT_NOT_ALLOWED)
    if approval_id in consumed or any(item.approval_id == approval_id for item in items):
        raise _refused(ApprovalRefusal.DUPLICATE_ID)
    cap = _cap_refusal(items, kind, urgent=urgent, now_utc_ms=now_utc_ms)
    if cap is not None:
        raise _refused(cap)
    return ApprovalItem(
        approval_id=approval_id,
        kind=kind,
        urgent=urgent,
        content_sha256=digest,
        opened_utc_ms=now_utc_ms,
        expires_utc_ms=now_utc_ms + APPROVAL_TTL_MS,
        state=ApprovalState.OPEN,
    )


def expire_items(items: tuple[ApprovalItem, ...], *, now_utc_ms: int) -> tuple[ApprovalItem, ...]:
    """``items`` with every OPEN item whose expiry has come marked EXPIRED (order kept)."""
    if not (_uint64(now_utc_ms) and _items_ok(items, now_utc_ms)):
        raise _refused(ApprovalRefusal.BAD_INPUT)
    return tuple(
        replace(item, state=ApprovalState.EXPIRED)
        if item.state is ApprovalState.OPEN and now_utc_ms >= item.expires_utc_ms
        else item
        for item in items
    )


def _act_refusal(
    item: ApprovalItem, act: ApprovalAct, consumed: frozenset[str], now_utc_ms: int
) -> ApprovalRefusal | None:
    """The first rule the act breaks, in the order of the module text, or None."""
    rules = (
        (item.approval_id != act.approval_id, ApprovalRefusal.FORGED),
        (act.approval_id in consumed, ApprovalRefusal.REPLAYED),
        (item.state is not ApprovalState.OPEN, ApprovalRefusal.NOT_OPEN),
        (act.kind is not item.kind, ApprovalRefusal.KIND_MISMATCH),
        (now_utc_ms >= item.expires_utc_ms, ApprovalRefusal.EXPIRED),
        (act.presented_sha256 != item.content_sha256, ApprovalRefusal.FINGERPRINT_MISMATCH),
    )
    return next((reason for broken, reason in rules if broken), None)


def decide(
    item: ApprovalItem | None,
    act: ApprovalAct,
    consumed: frozenset[str],
    *,
    current_content: dict[str, object],
    now_utc_ms: int,
) -> ApprovalOutcome:
    """Apply his act to ``item`` (None when sbox has no item with that id); see the module text.

    ``current_content`` is what sbox recomputes now from its own records for the item's kind (for
    a release, from the staged copy); it must still hash to the opened fingerprint for APPROVE."""
    if not (
        _uint64(now_utc_ms)
        and _act_ok(act)
        and _consumed_ok(consumed)
        and (item is None or (_item_ok(item) and item.opened_utc_ms <= now_utc_ms))
    ):
        raise _refused(ApprovalRefusal.BAD_INPUT)
    current = content_sha256(act.kind, current_content)
    if item is None:
        raise _refused(ApprovalRefusal.FORGED)
    refusal = _act_refusal(item, act, consumed, now_utc_ms)
    if refusal is not None:
        raise _refused(refusal)
    if act.decision is ActDecision.APPROVE and current != item.content_sha256:
        raise _refused(ApprovalRefusal.CONTENT_SWAPPED)
    state = (
        ApprovalState.APPROVED if act.decision is ActDecision.APPROVE else ApprovalState.REJECTED
    )
    return ApprovalOutcome(item=replace(item, state=state), consumed=consumed | {item.approval_id})
