"""Declarative FN0 admin-verb permission pins; no handlers or payload schemas.

The 34 verbs, peer UIDs, confirmation forms and settings namespaces are exactly those
of .cache/p17-design/PLAN.md section 4.4. Complex manual-order payload schemas require
separate producer contracts and are deliberately not invented here.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class AdminVerb(StrEnum):
    MARKET_WATCH = "market.watch"
    MARKET_UNWATCH = "market.unwatch"
    MARKET_CANDLES = "market.candles"
    ACCOUNT_INCOME = "account.income"
    ACCOUNT_EQUITY_SERIES = "account.equity_series"
    SETTINGS_VIEW = "settings.view"
    ARCHIVE_STATUS = "archive.status"
    TAPE_STATUS = "tape.status"
    LIVE_LADDER_FREEZE = "live.ladder.freeze"
    LIVE_LADDER_STEP_DOWN = "live.ladder.step_down"
    LIVE_LADDER_UNFREEZE = "live.ladder.unfreeze"
    ORDERS_MANUAL_PREVIEW = "orders.manual.preview"
    ORDERS_MANUAL_SUBMIT = "orders.manual.submit"
    ORDERS_MANUAL_AMEND = "orders.manual.amend"
    ORDERS_MANUAL_CANCEL = "orders.manual.cancel"
    ORDERS_MANUAL_CLOSE = "orders.manual.close"
    ORDERS_MANUAL_PROTECT = "orders.manual.protect"
    FASTPATH_OFF = "fastpath.off"
    FASTPATH_ON = "fastpath.on"
    NOTIFY_LIST = "notify.list"
    NOTIFY_ACK = "notify.ack"
    NOTIFY_TEST = "notify.test"
    SETTINGS_SET = "settings.set"
    SECURITY_STATUS = "security.status"
    AUDIT_TAIL = "audit.tail"
    AUDIT_VERIFY = "audit.verify"
    RELEASE_STATUS = "release.status"
    GUARD_STATUS = "guard.status"
    OUTAGE_LIST = "outage.list"
    DRILLS_STATUS = "drills.status"
    SYSTEM_RELEASE_ACTIVATE = "system.release.activate"
    SYSTEM_RELEASE_ROLLBACK = "system.release.rollback"
    BACKUP_EXPORT = "backup.export"
    WIZARD_STATUS = "wizard.status"


class Confirmation(StrEnum):
    NONE = "none"
    ONE_CLICK = "one click"
    ONE = "one"
    TYPED = "typed"
    CONFIRMATION_SHEET = "confirmation sheet"
    TIGHTEN_ONE_LOOSEN_TYPED = "tighten one; loosen typed"
    TYPED_VERSION = "typed version string"


ALLOWED_PEERS: Final = frozenset({0, 1002, 1003})
ALLOWED_KINDS: Final = frozenset(
    {
        "lease (at most 2 symbols, 60 s)",
        "read, DATA lane, capped",
        "read",
        "read (dry_run, no reservation)",
        "read (sealed)",
        "risk-reducing",
        "authority",
        "manual trade (full chain)",
        "ack",
        "admin",
    }
)


@dataclass(frozen=True, slots=True)
class VerbSpec:
    kind: str
    peers: frozenset[int]
    confirmation: Confirmation

    def __post_init__(self) -> None:
        if type(self.kind) is not str or self.kind not in ALLOWED_KINDS:
            raise ValueError("an exact plan verb kind is required")
        if type(self.peers) is not frozenset or not self.peers:
            raise TypeError("a non-empty frozenset of peer UIDs is required")
        if any(type(peer) is not int or peer not in ALLOWED_PEERS for peer in self.peers):
            raise ValueError("only the plan's root, portal and tape peer UIDs are admitted")
        if type(self.confirmation) is not Confirmation:
            raise TypeError("a native confirmation kind is required")


def _row(kind: str, peers: tuple[int, ...], confirmation: Confirmation) -> VerbSpec:
    return VerbSpec(kind, frozenset(peers), confirmation)


VERB_SPECS: Final = MappingProxyType(
    {
        AdminVerb.MARKET_WATCH: _row(
            "lease (at most 2 symbols, 60 s)", (1002,), Confirmation.NONE
        ),
        AdminVerb.MARKET_UNWATCH: _row(
            "lease (at most 2 symbols, 60 s)", (1002,), Confirmation.NONE
        ),
        AdminVerb.MARKET_CANDLES: _row(
            "read, DATA lane, capped", (1002,), Confirmation.NONE
        ),
        AdminVerb.ACCOUNT_INCOME: _row("read", (0, 1002), Confirmation.NONE),
        AdminVerb.ACCOUNT_EQUITY_SERIES: _row("read", (0, 1002), Confirmation.NONE),
        AdminVerb.SETTINGS_VIEW: _row("read", (0, 1002), Confirmation.NONE),
        AdminVerb.ARCHIVE_STATUS: _row("read", (0, 1002, 1003), Confirmation.NONE),
        AdminVerb.TAPE_STATUS: _row("read", (0, 1002, 1003), Confirmation.NONE),
        AdminVerb.LIVE_LADDER_FREEZE: _row(
            "risk-reducing", (0, 1002, 1003), Confirmation.ONE_CLICK
        ),
        AdminVerb.LIVE_LADDER_STEP_DOWN: _row(
            "risk-reducing", (0, 1002), Confirmation.ONE
        ),
        AdminVerb.LIVE_LADDER_UNFREEZE: _row(
            "authority", (0, 1002), Confirmation.TYPED
        ),
        AdminVerb.ORDERS_MANUAL_PREVIEW: _row(
            "read (dry_run, no reservation)", (1002,), Confirmation.NONE
        ),
        AdminVerb.ORDERS_MANUAL_SUBMIT: _row(
            "manual trade (full chain)", (1002,), Confirmation.CONFIRMATION_SHEET
        ),
        AdminVerb.ORDERS_MANUAL_AMEND: _row(
            "manual trade (full chain)", (1002,), Confirmation.CONFIRMATION_SHEET
        ),
        AdminVerb.ORDERS_MANUAL_CANCEL: _row(
            "risk-reducing", (1002,), Confirmation.ONE
        ),
        AdminVerb.ORDERS_MANUAL_CLOSE: _row(
            "risk-reducing", (0, 1002), Confirmation.ONE
        ),
        AdminVerb.ORDERS_MANUAL_PROTECT: _row(
            "risk-reducing", (1002,), Confirmation.ONE
        ),
        AdminVerb.FASTPATH_OFF: _row(
            "risk-reducing", (0, 1002, 1003), Confirmation.ONE_CLICK
        ),
        AdminVerb.FASTPATH_ON: _row("authority", (0, 1002), Confirmation.TYPED),
        AdminVerb.NOTIFY_LIST: _row("read", (1002,), Confirmation.NONE),
        AdminVerb.NOTIFY_ACK: _row("ack", (1002,), Confirmation.NONE),
        AdminVerb.NOTIFY_TEST: _row("admin", (1002,), Confirmation.ONE),
        AdminVerb.SETTINGS_SET: _row(
            "admin", (0, 1002), Confirmation.TIGHTEN_ONE_LOOSEN_TYPED
        ),
        AdminVerb.SECURITY_STATUS: _row("read", (0, 1002), Confirmation.NONE),
        AdminVerb.AUDIT_TAIL: _row("read", (0, 1002), Confirmation.NONE),
        AdminVerb.AUDIT_VERIFY: _row("read", (0, 1002), Confirmation.NONE),
        AdminVerb.RELEASE_STATUS: _row("read", (0, 1002, 1003), Confirmation.NONE),
        AdminVerb.GUARD_STATUS: _row("read", (0, 1002, 1003), Confirmation.NONE),
        AdminVerb.OUTAGE_LIST: _row("read", (0, 1002, 1003), Confirmation.NONE),
        AdminVerb.DRILLS_STATUS: _row("read", (0, 1002, 1003), Confirmation.NONE),
        AdminVerb.SYSTEM_RELEASE_ACTIVATE: _row(
            "authority", (1002,), Confirmation.TYPED_VERSION
        ),
        AdminVerb.SYSTEM_RELEASE_ROLLBACK: _row(
            "authority", (1002,), Confirmation.TYPED_VERSION
        ),
        AdminVerb.BACKUP_EXPORT: _row("read (sealed)", (1002,), Confirmation.ONE),
        AdminVerb.WIZARD_STATUS: _row("read", (0, 1002), Confirmation.NONE),
    }
)

SETTINGS_SET_NAMESPACES: Final = frozenset(
    {"notify.", "ui.", "bench.", "runtime.dash.sse.", "runtime.dash.stale_ms."}
)
FORBIDDEN_SETTINGS_NAMESPACES: Final = frozenset(
    {"risk.limits.", "learn.", "brain.", "phase.", "sec.", "exec.", "protect.", "promo."}
)


def require_settings_namespace(namespace: str) -> str:
    """Return an allowed settings prefix, never a broader write authority."""
    if type(namespace) is not str or namespace not in SETTINGS_SET_NAMESPACES:
        raise ValueError("settings namespace is outside the FN0 pin")
    return namespace


if set(VERB_SPECS) != set(AdminVerb):
    raise RuntimeError("admin verb pin coverage differs from the plan")
