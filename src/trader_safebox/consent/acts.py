"""His SI7 acts on web.sock and the SI7 verbs of sbox.sock (task SI7).

Owner document: .cache/si-design/PLAN.md 4.4 (web.sock's sbweb row: ceilings.save, golive, start,
    key.activate, mail.recipient.save, sb.approve, sb.reject; sbox.sock: ceilings.get for core,
    portal, sictl and deploy; mail.send for core and sictl; "NEVER on core.sock ... ceiling
    changes, live.go, ... venue START, key verbs") and 4.8.

Every web.sock handler runs only after serve_web's device check, and web.sock admits only sbweb
(uid 1012, a pid in sbox's namespace), so each act here is his press on the paired page; the
consent book is told so (peer ``sbweb``) and refuses the same act from any other peer. sbox.sock's
``ceilings.get`` is the read-only mirror core keeps; nothing on sbox.sock writes his numbers.
"""

from collections.abc import Callable, Collection, Mapping
from types import MappingProxyType
from typing import Final, cast

from trader_safebox.approve.fingerprints import ApprovalError
from trader_safebox.consent.ceilings import CeilingError, document_of, numbers_of
from trader_safebox.consent.live import ActPeerError, Consent
from trader_safebox.consent.venues import ALL_VENUES, WEB_PEER
from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.mail.identity import IdentityError
from trader_safebox.mail.templates import MailSchemaError
from trader_safebox.wire import Venue

WebHandler = Callable[[Mapping[str, object]], Mapping[str, object] | None]
SI7_WEB_VERBS: Final = frozenset(
    {"ceilings.save", "golive", "start", "key.activate", "mail.recipient.save", "sb.approve",
     "sb.reject"}
)  # fmt: skip


KeyActivation = Callable[[Venue], tuple[bool, str] | None]
"""The atomic swap of a staged key that passed the full read-only check (MV22; SI4/SI8):
(first connect?, masked key id), or None when no checked key is staged for the venue."""


def _no_key(_venue: Venue) -> tuple[bool, str] | None:
    return None


def _venue(value: object, *, all_ok: bool) -> str | None:
    if type(value) is not str:
        return None
    if all_ok and value == ALL_VENUES:
        return value
    return value if value in {venue.value for venue in Venue} else None


def numbers_answer(consent: Consent) -> dict[str, object]:
    """His numbers in force (the read-only mirror; never a write)."""
    view = consent.ceilings.current()
    return {
        "numbers": document_of(consent.ceilings.numbers()),
        "sha256": view.sha256,
        "version": view.version,
    }


class ConsentActs:
    """The SI7 handlers of web.sock."""

    def __init__(
        self,
        consent: Consent,
        *,
        active: Callable[[], Collection[Venue]],
        release_sha256: Callable[[], str] = lambda: "",
        activate: KeyActivation = _no_key,
    ) -> None:
        self._consent = consent
        self._active = active
        self._release = release_sha256
        self._activate = activate

    def handlers(self) -> Mapping[str, WebHandler]:
        return MappingProxyType(
            {
                "ceilings.save": self.ceilings_save,
                "golive": self.golive,
                "start": self.start,
                "key.activate": self.key_activate,
                "mail.recipient.save": self.recipient_save,
                "sb.approve": lambda args: self.decide(args, approve=True),
                "sb.reject": lambda args: self.decide(args, approve=False),
            }
        )

    def ceilings_save(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        """{numbers, version}: version is the one he saw (a stale page is refused)."""
        numbers, seen = args.get("numbers"), args.get("version")
        if set(args) != {"numbers", "version"} or not isinstance(numbers, dict):
            return None
        if type(seen) is not int or seen != self._consent.ceilings.current().version:
            return {"refused": "STALE"}
        try:
            saved = self._consent.save_ceilings(
                numbers_of(cast("dict[str, object]", numbers)), peer=WEB_PEER
            )
        except CeilingError:
            return {"refused": "CEILINGS"}
        return {
            "direction": saved.direction.value,
            "live_on": self._consent.live_on(),
            "sha256": saved.new.sha256,
            "version": saved.new.version,
        }

    def golive(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        if args:
            return None
        self._consent.go_live(
            peer=WEB_PEER, active=frozenset(self._active()), release_sha256=self._release()
        )
        return {"halt": self._consent.halted, "live_on": self._consent.live_on()}

    def start(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        target = _venue(args.get("v"), all_ok=True)
        if set(args) != {"v"} or target is None:
            return None
        started = self._consent.start(target, peer=WEB_PEER, active=frozenset(self._active()))
        return {"halt": self._consent.halted, "started": started, "v": target}

    def key_activate(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        name = _venue(args.get("v"), all_ok=False)
        if set(args) != {"v"} or name is None:
            return None
        venue = Venue(name)
        swapped = self._activate(venue)
        if swapped is None:
            return {"refused": "KEY_NOT_CHECKED"}
        first, masked = swapped
        try:
            self._consent.key_activated(venue, first=first, peer=WEB_PEER, masked_key=masked)
        except MailSchemaError:
            return {"refused": "KEY_ID"}
        return {"v": name, "venue_switch": self._consent.switch_state(venue).value}

    def recipient_save(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        recipient = args.get("recipient")
        if set(args) != {"recipient"} or type(recipient) is not str:
            return None
        try:
            identity = self._consent.set_recipient(recipient, peer=WEB_PEER)
        except (IdentityError, ActPeerError):
            return {"refused": "RECIPIENT"}
        return {"version": identity.version}

    def decide(self, args: Mapping[str, object], *, approve: bool) -> Mapping[str, object] | None:
        content = args.get("content")
        if set(args) != {"approval_id", "content", "fingerprint"} or not isinstance(content, dict):
            return None
        try:
            decision = self._consent.decide_approval(
                args["approval_id"],
                content=cast("dict[str, object]", content),
                shown_fingerprint=args["fingerprint"],
                approve=approve,
                peer=WEB_PEER,
            )
        except ApprovalError as refused:
            return {"refused": "APPROVAL", "reason": refused.reason}
        return {"decision": decision}


class CeilingsGet:
    """sbox.sock ceilings.get: his numbers in force, read only (core's mirror)."""

    def __init__(self, consent: Consent) -> None:
        self._consent = consent

    def __call__(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        del lease
        return None if payload else numbers_answer(self._consent)


class MailSend:
    """sbox.sock mail.send {template_id, fields}: a closed CORE template, or MAIL.SCHEMA and a
    SECURITY_EVENT (core and sictl only, by the matrix and by the outbox)."""

    def __init__(self, consent: Consent, ledger: Ledger) -> None:
        self._consent = consent
        self._ledger = ledger

    def __call__(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        if set(payload) != {"template_id", "fields"}:
            return None
        try:
            queued = self._consent.outbox.submit(
                payload["template_id"], payload["fields"], role=lease.role
            )
        except MailSchemaError:
            self._ledger.record(
                LedgerKind.SECURITY_EVENT,
                {"reason": "MAIL_SCHEMA", "socket": "sbox.sock", "verb": "mail.send"},
            )
            return {"refused": MailSchemaError.code}
        return {"queued": queued}
