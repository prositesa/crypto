"""His SI7 acts on web.sock and the SI7 verbs of sbox.sock (task SI7).

Owner document: .cache/si-design/PLAN.md 4.4 (web.sock's sbweb row: ceilings.save, golive, start,
    key.activate, mail.recipient.save, sb.approve, sb.reject; sbox.sock: ceilings.get for core,
    portal, sictl and deploy; mail.send for core and sictl; "NEVER on core.sock ... ceiling
    changes, live.go, ... venue START, key verbs"; root.sock's root row: phrase.set and mail.set,
    the root wrappers ``trader-safebox phrase`` and ``trader-safebox mail set``) and 4.8.

Every web.sock handler runs only after serve_web's device check, and web.sock admits only sbweb
(uid 1012, a pid in sbox's namespace), so each act here is his press on the paired page; the
consent book is told so (peer ``sbweb``) and refuses the same act from any other peer. sbox.sock's
``ceilings.get`` is the read-only mirror core keeps; nothing on sbox.sock writes his numbers.
root.sock admits only root with a pid in sbox's namespace (the wrappers at the router terminal),
so ``RootActs`` tells the book its actor is ROOT_WRAPPER.
"""

from collections.abc import Callable, Collection, Mapping
from types import MappingProxyType
from typing import Final, cast

from trader_safebox.approve.fingerprints import ApprovalError
from trader_safebox.approve.phrase import PhraseError
from trader_safebox.consent.ceilings import CeilingError, document_of, numbers_of
from trader_safebox.consent.live import (
    ROOT_WRAPPER,
    ActPeerError,
    ActRefusedError,
    Consent,
    KeyActivation,
)
from trader_safebox.consent.venues import ALL_VENUES, WEB_PEER
from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.gate.web import DeviceError, Devices, LeaseWebHandler
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.mail.identity import IdentityError
from trader_safebox.mail.templates import MailSchemaError
from trader_safebox.wire import Venue

WebHandler = Callable[[Mapping[str, object]], Mapping[str, object] | None]
RootHandler = Callable[[Mapping[str, object]], Mapping[str, object]]
SI7_WEB_VERBS: Final = frozenset(
    {"ceilings.save", "golive", "start", "key.activate", "mail.recipient.save", "sb.approve",
     "sb.reject", "account.approve"}
)  # fmt: skip
SI7_ROOT_VERBS: Final = frozenset({"mail.set", "phrase.set"})
MAIL_SET_ARGS: Final = frozenset({"sender", "recipient", "smtp_host", "smtp_port"})


class KeySwapError(RuntimeError):
    """The MV22 swap did not happen (the old key stays in force)."""


class NoKeys:
    """No MV22 activation composed: no checked key is ever staged (key.activate is refused)."""

    def checked(self, venue: Venue) -> tuple[bool, str] | None:
        del venue
        return None

    def swap(self, venue: Venue) -> None:
        del venue
        raise KeySwapError("no key activation is composed")

    def unswap(self, venue: Venue) -> None:
        del venue


def _venue(value: object, *, all_ok: bool) -> str | None:
    if type(value) is not str:
        return None
    if all_ok and value == ALL_VENUES:
        return value
    return value if value in {venue.value for venue in Venue} else None


def numbers_answer(consent: Consent) -> dict[str, object]:
    """His numbers in force (the read-only mirror; never a write)."""
    view = consent.ceilings.current()
    effective: dict[str, object] = {"brain_charter_max_bytes": consent.ceilings.charter_max_bytes()}
    policy = consent.ceilings.venue_key_intake()
    if policy is not None:
        effective["venue_key_intake"] = {
            "ttl_s": policy.ttl_s,
            "max_per_10min": policy.max_per_10min,
            "max_failures": policy.max_failures,
            "lockout_s": policy.lockout_s,
        }
    return {
        "numbers": document_of(consent.ceilings.numbers()),
        "effective": effective,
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
        activate: KeyActivation | None = None,
        devices: Devices | None = None,
    ) -> None:
        self._consent = consent
        self._active = active
        self._release = release_sha256
        self._keys: KeyActivation = activate or NoKeys()
        self._devices = devices

    def handlers(self, *, native_keys: bool = False) -> Mapping[str, WebHandler]:
        return MappingProxyType(
            {
                "ceilings.save": self.ceilings_save,
                "golive": self.golive,
                "start": self.start,
                **({} if native_keys else {"key.activate": self.key_activate}),
                "mail.recipient.save": self.recipient_save,
                "sb.approve": lambda args: self.decide(args, approve=True),
                "sb.reject": lambda args: self.decide(args, approve=False),
            }
        )

    def lease_handlers(self) -> Mapping[str, LeaseWebHandler]:
        return MappingProxyType({"account.approve": self.account_approve})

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
        """GO LIVE: refused (nothing written) without a fresh OFF permission read on every
        connected venue, or without the active release's sha256."""
        if args:
            return None
        try:
            self._consent.go_live(
                peer=WEB_PEER, active=frozenset(self._active()), release_sha256=self._release()
            )
        except ActRefusedError as refused:
            return {"refused": refused.code}
        return {"halt": self._consent.halted, "live_on": self._consent.live_on()}

    def start(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        """START: refused (nothing written) unless every venue it names that has a key holds a
        fresh OFF permission read (since the ON, for a venue that read ON)."""
        target = _venue(args.get("v"), all_ok=True)
        if set(args) != {"v"} or target is None:
            return None
        try:
            started = self._consent.start(target, peer=WEB_PEER, active=frozenset(self._active()))
        except ActRefusedError as refused:
            return {"refused": refused.code, "venues": [v.value for v in refused.venues]}
        return {"halt": self._consent.halted, "started": started, "v": target}

    def key_activate(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        """key.activate: the masked key id and the switch row and receipt before the swap; the
        swap is the last step of their transaction (a failed swap leaves no record)."""
        name = _venue(args.get("v"), all_ok=False)
        if set(args) != {"v"} or name is None:
            return None
        venue = Venue(name)
        staged = self._keys.checked(venue)
        if staged is None:
            return {"refused": "KEY_NOT_CHECKED"}
        first, masked = staged
        try:
            self._consent.key_activated(
                venue, first=first, peer=WEB_PEER, masked_key=masked, keys=self._keys
            )
        except MailSchemaError:
            return {"refused": "KEY_ID"}
        except KeySwapError:
            return {"refused": "KEY_SWAP"}
        return {"v": name, "venue_switch": self._consent.switch_state(venue).value}

    def account_approve(
        self, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        name = _venue(args.get("v"), all_ok=False)
        fingerprint = args.get("fingerprint")
        if set(args) != {"v", "fingerprint"} or name is None or type(fingerprint) is not str:
            return None
        devices = self._devices
        if devices is None:
            raise DeviceError("paired device unavailable")
        try:
            self._consent.account_approve(
                Venue(name), fingerprint, lease=lease, cookie=cookie, devices=devices
            )
        except ActRefusedError:
            return {"refused": "IDENTITY"}
        return {"v": name, "approved": True}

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


class RootActs:
    """The SI7 handlers of root.sock: the root wrappers ``trader-safebox mail set`` and
    ``trader-safebox phrase`` (an answer never echoes an address or the phrase)."""

    def __init__(self, consent: Consent) -> None:
        self._consent = consent

    def handlers(self) -> Mapping[str, RootHandler]:
        return MappingProxyType({"mail.set": self.mail_set, "phrase.set": self.phrase_set})

    def mail_set(self, args: Mapping[str, object]) -> Mapping[str, object]:
        """{sender, recipient, smtp_host, smtp_port}: a new identity, its test mail, and the
        recipient receipt to both addresses when the recipient changes."""
        port = args.get("smtp_port")
        texts = [args.get(name) for name in ("sender", "recipient", "smtp_host")]
        if set(args) != MAIL_SET_ARGS or type(port) is not int:
            return {"refused": "ARGS"}
        if any(type(text) is not str for text in texts):
            return {"refused": "ARGS"}
        sender, recipient, host = (str(text) for text in texts)
        try:
            identity = self._consent.set_identity(
                sender=sender, recipient=recipient, smtp_host=host, smtp_port=port,
                actor=ROOT_WRAPPER,
            )  # fmt: skip
        except IdentityError:
            return {"refused": "IDENTITY"}
        return {"version": identity.version}

    def phrase_set(self, args: Mapping[str, object]) -> Mapping[str, object]:
        """{text}: his phrase, its ledger row and its receipt."""
        text = args.get("text")
        if set(args) != {"text"} or type(text) is not str:
            return {"refused": "ARGS"}
        try:
            self._consent.set_phrase(text, actor=ROOT_WRAPPER)
        except PhraseError:
            return {"refused": "PHRASE"}
        return {"set": True}


class CeilingsGet:
    """sbox.sock ceilings.get: his numbers in force, read only (core's mirror)."""

    def __init__(self, consent: Consent) -> None:
        self._consent = consent

    def __call__(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        del lease
        if not payload:
            return numbers_answer(self._consent)
        if set(payload) == {"view"} and payload["view"] is True:
            return self._consent.ceilings.view_document()
        return None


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
