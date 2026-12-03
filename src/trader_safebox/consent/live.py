"""His LIVE consent and every act of his that sbox notarises (task SI7; CA-01, CA-02, CA-05).

Owner document: .cache/si-design/PLAN.md task SI7 ("LIVE consent, durable, with consent_id"; "a
    Save rebinds consent.ceiling_set_sha256 in the same sbox.db transaction"; "a receipt is
    queued for every act"; "a looser Save keeps LIVE with no new GO LIVE press; a guard step-up
    keeps LIVE"; "venue.stop {Bybit} leaves halt false and live_on true"; "GO LIVE clears HALT;
    START never clears a HALT left by STOP LIVE"; "a HALT from core's peer sends the HALT e-mail
    naming the source with the 'press GO LIVE' line, and inside the watch window of a release
    that changed the halt path raises S1"), 4.5 ("GO LIVE needs a fresh OFF read on every
    connected venue; activating a venue needs a fresh OFF read on that venue"), 6.B section 4
    (sbox records the consent with consent_id, ceiling_set_sha256 and the active release sha256
    as his approved baseline; a Save rebinds the hash and never voids the lva_; "a loosening of
    his limits" means only a CeilingView whose sha256 differs from the consent record's hash; the
    venue that read ON resumes only after a fresh OFF read and his START there) and 4.4
    (venue.stop: never HALT, never voids the lva_).

``Consent`` is the one writer of his acts. Each act is ONE sbox.db transaction holding its table
rows, its hash-chained ledger rows (the notary) and its receipt in the outbox; only after the
commit does the in-memory state (and through ``subscribe`` the guard) change. Every act holds the
consent book's act lock from before its transaction until the guard has its new state, so two acts
never interleave: memory always ends in the order of sbox.db. The acts and who may send them:
- ``go_live`` (web.sock): a new consent_id bound to the ceiling set in force and the active release
  sha256; only with a fresh OFF permission read on every connected venue (G2's PermissionBook,
  bound by sbx as ``Permits``); clears HALT; starts the venues GO LIVE may start
  (consent/venues.py);
- ``save_ceilings`` (web.sock): the new ceiling version AND the consent rebinding (same
  transaction); LIVE stays on whether the Save tightens or loosens;
- ``halt`` (portal, deploy, root, core forwarding his press, web.sock): HALT and the void lva_
  (live_on false), with the URGENT HALT mail naming the source;
- ``venue_stop`` (the same peers): STOPPED/HIS_STOP; never HALT, never voids the consent;
- ``start`` (web.sock only): only on venues with a fresh OFF permission read (a venue that read ON
  needs a fresh OFF read since the ON; his START then clears that ON in G2);
- ``key_activated`` (web.sock only): the switch row and the receipt are written first; the MV22
  swap is the LAST step of that transaction (a failed swap leaves no row; a failed commit after
  the swap puts the old key back);
- ``trip`` (sbox's own human-only stops: a withdrawal permission read ON);
- ``set_recipient`` (web.sock), ``set_identity`` and ``set_phrase`` (the root wrapper): the mail
  identity with a test mail to the new address and the receipt to both addresses; the phrase with
  its ledger row and its receipt;
- ``decide_approval`` (web.sock): single use, bound to its content;
- ``queue_digest`` (sbox, once a day): the chain head of sbox.db (C29) and the gap exposure.
At start, a release whose guard constants differ from the version in force writes a
SYSTEM_RELEASE ceiling version in the same transaction that voids his LIVE consent and queues the
release notice (a new GO LIVE press binds the new hash).
"""

import json
import re
import secrets
import threading
from collections.abc import Callable, Collection, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Final, Protocol

from trader_safebox.approve.fingerprints import (
    APPROVED,
    ApprovalKind,
    Approvals,
    content_sha256,
)
from trader_safebox.approve.phrase import PhraseStore
from trader_safebox.consent.ceilings import CeilingSet, CeilingStore, Saved
from trader_safebox.consent.halt import HALT_PEERS, S1_HALT_SOURCES, HaltPeerError, halted_from
from trader_safebox.consent.permissions import PermissionBook
from trader_safebox.consent.venues import (
    WEB_PEER,
    SwitchPeerError,
    SwitchReason,
    SwitchRecord,
    VenueSwitches,
    targets,
)
from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.gate.web import Devices, require_web_lease
from trader_safebox.ledger import Ledger, LedgerError, LedgerKind, LedgerRow, LedgerTx
from trader_safebox.mail.budget import DAY_NS
from trader_safebox.mail.identity import Identity, MailIdentity
from trader_safebox.mail.queue import Outbox
from trader_safebox.mail.risk_notices import queue_total_loss_notice as queue_total_loss_alert
from trader_safebox.vault.clock import Clock
from trader_safebox.vault.filevault import CommitReceipt
from trader_safebox.vault.keys import NativePublication
from trader_safebox.wire import Venue, VenueSwitchState

CONSENT_PREFIX: Final = "cns_"
ROOT_WRAPPER: Final = "ROOT_WRAPPER"
RELEASE_SHA256: Final = re.compile(r"[0-9a-f]{64}")
DIGEST_TEMPLATE: Final = "DAILY_DIGEST"
_TABLE: Final = (
    "CREATE TABLE IF NOT EXISTS consent ("
    "id INTEGER PRIMARY KEY CHECK (id = 1), consent_id TEXT NOT NULL, live_on INTEGER NOT NULL, "
    "ceiling_set_sha256 TEXT NOT NULL, baseline_release TEXT NOT NULL, at_ns INTEGER NOT NULL)"
)


class ActPeerError(ValueError):
    """An act from a peer that may not send it."""


class ActRefusedError(ValueError):
    """An act refused before anything was written; ``code`` is the page's answer."""

    def __init__(self, code: str, venues: Collection[Venue] = ()) -> None:
        super().__init__(code)
        self.code = code
        self.venues = tuple(sorted(venues))


class Permits(Protocol):
    """G2's permission book as his acts consult it (sbx binds the guard runtime's)."""

    def go_live_ready(self) -> bool:
        """A fresh OFF read on every connected venue (and at least one connected)."""
        ...

    def start_ready(self, venue: Venue) -> bool:
        """A fresh OFF read on ``venue`` (since the ON, for a venue that read ON)."""
        ...

    def started(self, venue: Venue) -> None:
        """His START of ``venue`` committed: an ON of that venue clears in G2."""
        ...


class NoPermits:
    """No permission book bound (no guard): no read, so no GO LIVE and no START (fail closed)."""

    def go_live_ready(self) -> bool:
        return False

    def start_ready(self, venue: Venue) -> bool:
        del venue
        return False

    def started(self, venue: Venue) -> None:
        del venue


class GuardPermits:
    """The guard runtime's PermissionBook (consent/permissions.py), read under the runtime's lock
    on the guard's own time base."""

    def __init__(
        self,
        book: PermissionBook,
        *,
        lock: AbstractContextManager[object],
        now_ns: Callable[[], int],
    ) -> None:
        self._book = book
        self._lock = lock
        self._now = now_ns

    def go_live_ready(self) -> bool:
        with self._lock:
            return self._book.go_live_ready(self._now())

    def start_ready(self, venue: Venue) -> bool:
        with self._lock:
            return self._book.start_ready(venue, self._now())

    def started(self, venue: Venue) -> None:
        with self._lock:
            self._book.start(venue)

    def observed_identity(self, venue: Venue) -> str | None:
        with self._lock:
            return self._book.observed_identity(venue, self._now())

    def identity_change(self, venue: Venue) -> Mapping[str, str] | None:
        with self._lock:
            return self._book.identity_change(venue, self._now())

    def baseline(self, venue: Venue, fingerprint: str) -> None:
        with self._lock:
            self._book.baseline(venue, fingerprint)


class AccountPermits(Protocol):
    """The public-identity facet of the SAME original PermissionBook."""

    def observed_identity(self, venue: Venue) -> str | None: ...

    def identity_change(self, venue: Venue) -> Mapping[str, str] | None: ...

    def baseline(self, venue: Venue, fingerprint: str) -> None: ...


def _native_bool(value: object) -> bool:
    return type(value) is bool


class KeyActivation(Protocol):
    """Legacy in-memory activation seam; native MV22 uses durable intent/ACK below.

    ``checked`` has no effect. ``swap`` runs as the LAST step of the consent transaction (after
    the switch row and the receipt are written; it must not write the ledger): when it raises,
    nothing was swapped and every row rolls back. ``unswap`` puts back the key ``swap`` replaced
    when the transaction failed to commit after the swap."""

    def checked(self, venue: Venue) -> tuple[bool, str] | None:
        """(first connect?, masked key id), or None when no checked key is staged."""
        ...

    def swap(self, venue: Venue) -> None: ...

    def unswap(self, venue: Venue) -> None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class ConsentState:
    """The consent record: None before his first GO LIVE."""

    consent_id: str | None
    live_on: bool
    ceiling_set_sha256: str | None
    baseline_release: str | None


NO_CONSENT: Final = ConsentState(
    consent_id=None, live_on=False, ceiling_set_sha256=None, baseline_release=None
)


class Consent:
    """His LIVE consent, HALT, the venue switches, his numbers and the mail identity."""

    def __init__(  # noqa: PLR0913 - every part of the book, each explicit
        self,
        ledger: Ledger,
        clock: Clock,
        *,
        ceilings: CeilingStore,
        outbox: Outbox,
        identity: MailIdentity,
        approvals: Approvals,
        phrase: PhraseStore | None = None,
        halt_path_watched: Callable[[], bool] = lambda: False,
    ) -> None:
        self._ledger = ledger
        self._clock = clock
        self.ceilings = ceilings
        self.outbox = outbox
        self.identity = identity
        self.approvals = approvals
        self.phrase = phrase or PhraseStore(ledger)
        self._watched = halt_path_watched
        self._act = threading.RLock()
        self._lock = threading.Lock()
        self._listeners: list[Callable[[], None]] = []
        self._permits: Permits = NoPermits()
        self._accounts: AccountPermits | None = None
        self._account_baselines = self._load_account_baselines()
        with ledger.atomic() as tx:
            tx.execute(_TABLE)
            released = self._release(tx) if ceilings.release_due else None
        if released is not None:
            ceilings.committed()
        self.venues = VenueSwitches(ledger)
        self._halted = halted_from(ledger)
        self._state = self._load()

    def _release(self, tx: LedgerTx) -> Saved:
        """The SYSTEM_RELEASE version, the void lva_ and the notice, in the start transaction."""
        released = self.ceilings.release(tx)
        tx.execute("UPDATE consent SET live_on = 0 WHERE id = 1")
        self.outbox.queue(
            tx,
            "RELEASE_CONSTANTS",
            {"version": released.new.version, "old_sha256": released.old.sha256,
             "new_sha256": released.new.sha256},
        )  # fmt: skip
        return released

    def _load(self) -> ConsentState:
        rows = self._ledger.read(
            "SELECT consent_id, live_on, ceiling_set_sha256, baseline_release FROM consent"
        )
        if not rows:
            return NO_CONSENT
        consent_id, live_on, sha, baseline = rows[0]
        state = ConsentState(
            consent_id=str(consent_id),
            live_on=bool(live_on),
            ceiling_set_sha256=str(sha),
            baseline_release=str(baseline),
        )
        if state.live_on and (self._halted or sha != self.ceilings.current().sha256):
            # An unattested change of his numbers (or a HALT the row missed) voids the lva_.
            with self._ledger.atomic() as tx:
                tx.execute("UPDATE consent SET live_on = 0 WHERE id = 1")
                tx.record(
                    LedgerKind.SECURITY_EVENT,
                    {"reason": "CONSENT_UNATTESTED", "socket": "sbox.db", "verb": "consent"},
                )
            state = replace(state, live_on=False)
        return state

    # --- reads ---------------------------------------------------------------------------------

    @property
    def halted(self) -> bool:
        with self._lock:
            return self._halted

    def state(self) -> ConsentState:
        with self._lock:
            return self._state

    def live_on(self) -> bool:
        """LIVE: his consent is on and bound to the ceiling set in force (LiveGate (3))."""
        state = self.state()
        return (
            state.live_on
            and not self.halted
            and state.ceiling_set_sha256 == self.ceilings.current().sha256
        )

    def switch_state(self, venue: Venue) -> VenueSwitchState:
        return self.venues.state(venue)

    def switch_record(self, venue: Venue) -> SwitchRecord:
        return self.venues.record(venue)

    def subscribe(self, listener: Callable[[], None]) -> None:
        """Called after every committed act, under the act lock (sbox binds the guard here)."""
        self._listeners.append(listener)

    def bind_permits(self, permits: Permits) -> None:
        """G2's permission book (sbx binds the guard runtime's; until then GO LIVE and START are
        refused)."""
        with self._act:
            self._permits = permits

    def _load_account_baselines(self) -> dict[Venue, str]:
        """Restore only his original committed ACCOUNT_CHANGE decisions, in ledger order."""
        rows = self._ledger.read(
            "SELECT approval_id, content, content_sha256 FROM approval "
            "WHERE kind = ? AND state = ?",
            (ApprovalKind.ACCOUNT_CHANGE.value, APPROVED),
        )
        contents = {str(identifier): (str(content), str(sha)) for identifier, content, sha in rows}
        baselines: dict[Venue, str] = {}
        for _, fields in self._ledger.rows(LedgerKind.APPROVAL_DECIDED):
            if fields.get("decision") != APPROVED:
                continue
            stored = contents.get(str(fields.get("approval_id")))
            if stored is None:
                continue
            raw, sha = stored
            try:
                content = json.loads(raw)
            except ValueError:
                raise LedgerError("account approval unavailable") from None
            if not isinstance(content, dict) or content.get("format") != "VENUE_IDENTITY_V1":
                continue  # Other historical ACCOUNT_CHANGE content is not a key baseline.
            if (
                set(content) != {"format", "venue", "fingerprint"}
                or type(content["venue"]) is not str
                or type(content["fingerprint"]) is not str
                or not content["fingerprint"]
                or content_sha256(content) != sha
                or fields.get("content_sha256") != sha
            ):
                raise LedgerError("account approval unavailable")
            try:
                venue = Venue(content["venue"])
            except ValueError:
                raise LedgerError("account approval unavailable") from None
            baselines[venue] = content["fingerprint"]
        return baselines

    def bind_accounts(self, accounts: AccountPermits) -> None:
        """Restore approved identities into the existing book; an unread identity stays HOLD."""
        with self._act:
            self._accounts = accounts
            for venue, fingerprint in self._account_baselines.items():
                accounts.baseline(venue, fingerprint)

    def account_change(self, venue: Venue) -> Mapping[str, str] | None:
        accounts = self._accounts
        return None if accounts is None else accounts.identity_change(venue)

    def account_approve(
        self,
        venue: Venue,
        fingerprint: str,
        *,
        lease: AcceptedConnection,
        cookie: str,
        devices: Devices,
    ) -> None:
        """The current paired device approves inside the original ledger transaction."""
        require_web_lease(lease, "account.approve")
        with self._act:
            accounts = self._accounts
            if accounts is None or accounts.observed_identity(venue) != fingerprint:
                raise ActRefusedError("IDENTITY", (venue,))
            unchanged = self._account_baselines.get(venue) == fingerprint
            content = {
                "format": "VENUE_IDENTITY_V1",
                "venue": venue.value,
                "fingerprint": fingerprint,
            }
            with self._ledger.transaction() as tx:
                now = self._clock.now_utc_ns()
                devices.require_in(tx, cookie, now)
                require_web_lease(lease, "account.approve")
                if not unchanged:
                    opened = self.approvals.open(
                        tx, ApprovalKind.ACCOUNT_CHANGE, content, now_ns=now
                    )
                    self.approvals.decide(
                        tx,
                        opened.approval_id,
                        content=content,
                        shown_fingerprint=opened.fingerprint,
                        approve=True,
                        now_ns=now,
                    )
                    self.outbox.queue(
                        tx,
                        "RECEIPT_APPROVAL",
                        {
                            "approval_kind": ApprovalKind.ACCOUNT_CHANGE.value,
                            "fingerprint": opened.fingerprint,
                            "decision": APPROVED,
                        },
                    )
                # A wait or completed SQL does not preserve device or lease validity.
                devices.require_in(tx, cookie, self._clock.now_utc_ns())
                require_web_lease(lease, "account.approve")
            if unchanged:
                return
            # The guard never holds its lock across SQLite I/O. A newer observed
            # account still differs from this committed baseline and remains held.
            self._account_baselines[venue] = fingerprint
            accounts.baseline(venue, fingerprint)
            self._changed()

    def _changed(self) -> None:
        accounts = self._accounts
        if accounts is not None:
            for venue, fingerprint in self._account_baselines.items():
                accounts.baseline(venue, fingerprint)
        for listener in tuple(self._listeners):
            listener()

    def _commit(
        self,
        *,
        venues: Collection[tuple[Venue, SwitchRecord]] = (),
        halted: bool | None = None,
        state: ConsentState | None = None,
    ) -> None:
        """Memory and the guard after a commit (the caller holds the act lock)."""
        self.venues.apply(venues)
        with self._lock:
            if halted is not None:
                self._halted = halted
            if state is not None:
                self._state = state
        self._changed()

    # --- HALT and the venue switches -----------------------------------------------------------

    def halt(self, *, actor: str, peer: str, verb: str) -> None:
        """HALT and the void lva_, the URGENT HALT mail naming the source; S1 in a watch window."""
        if peer not in HALT_PEERS:
            raise HaltPeerError("halt from a peer outside the matrix")
        with self._act:
            state = self.state()
            with self._ledger.atomic() as tx:
                tx.record(LedgerKind.HALT, {"actor": actor, "peer": peer, "verb": verb})
                tx.execute("UPDATE consent SET live_on = 0 WHERE id = 1")
                self.outbox.queue(tx, "HALT", {"source_peer": peer, "source_verb": verb})
                if peer in S1_HALT_SOURCES and self._watched():
                    tx.record(LedgerKind.ROLLBACK_S1, {"trigger": "HALT_IN_WATCH"})
            self._commit(halted=True, state=replace(state, live_on=False))

    def venue_stop(self, target: str, *, actor: str, peer: str, verb: str) -> None:
        """His STOP of one venue or ALL: never HALT, never voids the consent."""
        if peer not in HALT_PEERS:
            raise HaltPeerError("venue.stop from a peer outside the matrix")
        with self._act:
            with self._ledger.atomic() as tx:
                changes = self.venues.stop(tx, target, actor=actor, peer=peer, verb=verb)
                self.outbox.queue(tx, "RECEIPT_VENUE_STOP", {"target": target, "source_peer": peer})
            self._commit(venues=changes)

    def start(self, target: str, *, peer: str, active: Collection[Venue]) -> int:
        """His START (web.sock): never clears HALT; only on venues with a fresh OFF permission
        read (``ActRefusedError`` PERMISSIONS names the others). Returns the venues it started."""
        if peer != WEB_PEER:
            raise SwitchPeerError("START only through web.sock")
        with self._act:
            keyed = [venue for venue in targets(target) if venue in active]
            unready = [venue for venue in keyed if not self._permits.start_ready(venue)]
            if unready:
                raise ActRefusedError("PERMISSIONS", unready)
            with self._ledger.atomic() as tx:
                changes = self.venues.start(tx, target, peer=peer, active=active)
                self.outbox.queue(
                    tx, "RECEIPT_VENUE_START", {"target": target, "started": len(changes)}
                )
            for venue in keyed:
                self._permits.started(venue)
            self._commit(venues=changes)
            return len(changes)

    def identity_approved(self, venue: Venue, identity: str) -> bool:
        """Read the original durable HUMAN baseline; observation alone never approves."""
        with self._act:
            return self._account_baselines.get(venue) == identity

    def _key_row(self, seq: int) -> LedgerRow:
        rows = self._ledger.read(
            "SELECT seq, at_ns, kind, fields, sha FROM ledger WHERE seq = ?", (seq,)
        )
        if len(rows) != 1:
            raise LedgerError("key activation row unavailable")
        number, at_ns, kind, raw, sha = rows[0]
        if (
            type(number) is not int
            or type(at_ns) is not int
            or type(kind) is not str
            or type(raw) is not str
            or type(sha) is not str
            or RELEASE_SHA256.fullmatch(sha) is None
        ):
            raise LedgerError("key activation row unavailable")
        try:
            fields = json.loads(raw)
        except ValueError:
            raise LedgerError("key activation row unavailable") from None
        if type(fields) is not dict:
            raise LedgerError("key activation row unavailable")
        return LedgerRow(number, at_ns, kind, fields, sha)

    def key_activation_latest(self, venue: Venue) -> LedgerRow | None:
        """Actual newest native intent for restart uncertainty, including no-marker failures."""
        rows = self._ledger.read(
            "SELECT seq FROM ledger WHERE kind = ? AND instr(fields, ?) > 0 "
            "AND instr(fields, ?) > 0 ORDER BY seq DESC LIMIT 1",
            (
                LedgerKind.SECURITY_EVENT.value,
                '"reason":"KEY_ACTIVATION_PENDING"',
                '"venue":"' + venue.value + '"',
            ),
        )
        if not rows:
            return None
        if type(rows[0][0]) is not int:
            raise LedgerError("key activation intent unavailable")
        row = self._key_row(rows[0][0])
        if row.fields.get("venue") != venue.value:
            raise LedgerError("key activation intent unavailable")
        return row

    def key_activation_row(self, relation: str) -> LedgerRow | None:
        """Locate only the exact native row; copied DATA is not a separate issuer."""
        if type(relation) is not str or RELEASE_SHA256.fullmatch(relation) is None:
            raise LedgerError("key activation relation unavailable")
        rows = self._ledger.read("SELECT seq FROM ledger WHERE sha = ? LIMIT 2", (relation,))
        if not rows:
            return None
        if len(rows) != 1 or type(rows[0][0]) is not int:
            raise LedgerError("key activation relation unavailable")
        row = self._key_row(rows[0][0])
        if (
            row.kind != LedgerKind.SECURITY_EVENT
            or row.fields.get("reason") != "KEY_ACTIVATION_PENDING"
        ):
            raise LedgerError("key activation relation unavailable")
        return row

    def key_activation_acknowledged(self, intent: LedgerRow) -> LedgerRow | None:
        """Read ACK from the same original Ledger; never from a cached last result."""
        token = '"intent_sha256":"' + intent.sha256 + '"'
        rows = self._ledger.read(
            "SELECT seq FROM ledger WHERE seq > ? AND kind = ? AND instr(fields, ?) > 0 "
            "ORDER BY seq LIMIT 2",
            (intent.seq, LedgerKind.SECURITY_EVENT.value, token),
        )
        found: list[LedgerRow] = []
        for result in rows:
            if type(result[0]) is not int:
                raise LedgerError("key activation ACK unavailable")
            row = self._key_row(result[0])
            if row.fields.get("reason") == "KEY_ACTIVATION_ACK":
                if row.fields.get("intent_seq") != intent.seq or row.fields.get(
                    "venue"
                ) != intent.fields.get("venue"):
                    raise LedgerError("key activation ACK unavailable")
                found.append(row)
        if len(found) > 1:
            raise LedgerError("key activation ACK ambiguous")
        return found[0] if found else None

    def key_activation_intent(  # noqa: PLR0913 -- Every native actor and original receipt input explicit.
        self,
        venue: Venue,
        *,
        identity: str,
        first: bool,
        masked_key: str,
        expected_generation: int,
        lease: AcceptedConnection,
        cookie: str,
        devices: Devices,
    ) -> LedgerRow:
        """Commit his actual paired request, without claiming a Vault effect or success mail."""
        require_web_lease(lease, "key.activate")
        if (
            type(identity) is not str
            or not identity
            or not _native_bool(first)
            or type(masked_key) is not str
            or type(expected_generation) is not int
            or expected_generation < 0
        ):
            raise ActRefusedError("KEY_NOT_CHECKED", (venue,))
        with self._act:
            accounts = self._accounts
            if (
                accounts is None
                or accounts.observed_identity(venue) != identity
                or self._account_baselines.get(venue) != identity
            ):
                raise ActRefusedError("IDENTITY", (venue,))
            with self._ledger.transaction() as tx:
                device = devices.require_in(tx, cookie, self._clock.now_utc_ns())
                require_web_lease(lease, "key.activate")
                seq = tx.record(
                    LedgerKind.SECURITY_EVENT,
                    {
                        "reason": "KEY_ACTIVATION_PENDING",
                        "venue": venue.value,
                        "identity": identity,
                        "first": first,
                        "masked_key": masked_key,
                        "expected_generation": expected_generation,
                        "device_sha256": device.sha256,
                    },
                )
                row = self._key_row(seq)
                devices.require_in(tx, cookie, self._clock.now_utc_ns())
                require_web_lease(lease, "key.activate")
                if accounts.observed_identity(venue) != identity:
                    raise ActRefusedError("IDENTITY", (venue,))
            return row

    def key_activation_ack(
        self,
        venue: Venue,
        intent: LedgerRow,
        publication: CommitReceipt | NativePublication,
        *,
        lease: AcceptedConnection,
        cookie: str,
        devices: Devices,
    ) -> LedgerRow:
        """ACK a real returned native publication; no Vault I/O holds this SQL transaction."""
        require_web_lease(lease, "key.activate")
        reconciled = isinstance(publication, NativePublication)
        if isinstance(publication, NativePublication):
            receipt = publication.receipt
            if (
                publication.relation_sha256 != intent.sha256
                or publication.generation != receipt.generation
            ):
                raise ActRefusedError("KEY_PUBLICATION_UNKNOWN", (venue,))
        else:
            receipt = publication
        if (
            type(receipt) is not CommitReceipt
            or not _native_bool(receipt.committed)
            or (not reconciled and not receipt.committed)
            or type(receipt.generation) is not int
            or receipt.generation < 0
        ):
            raise ActRefusedError("KEY_PUBLICATION_UNKNOWN", (venue,))
        with self._act:
            actual = self.key_activation_row(intent.sha256)
            if actual != intent or intent.fields.get("venue") != venue.value:
                raise ActRefusedError("KEY_PUBLICATION_UNKNOWN", (venue,))
            identity, first, masked = (
                intent.fields.get("identity"),
                intent.fields.get("first"),
                intent.fields.get("masked_key"),
            )
            if type(identity) is not str or type(first) is not bool or type(masked) is not str:
                raise LedgerError("key activation intent unavailable")
            accounts = self._accounts
            if (
                accounts is None
                or accounts.observed_identity(venue) != identity
                or self._account_baselines.get(venue) != identity
            ):
                raise ActRefusedError("IDENTITY", (venue,))
            if self.key_activation_acknowledged(intent) is not None:
                raise ActRefusedError("KEY_ALREADY_ACKNOWLEDGED", (venue,))
            with self._ledger.transaction() as tx:
                devices.require_in(tx, cookie, self._clock.now_utc_ns())
                require_web_lease(lease, "key.activate")
                changes = self.venues.key_activated(tx, venue, first=first, peer=WEB_PEER)
                self.outbox.queue(
                    tx,
                    "RECEIPT_KEY",
                    {
                        "venue": venue.value,
                        "key_act": "CONNECT" if first else "RENEW",
                        "masked_key": masked,
                    },
                )
                seq = tx.record(
                    LedgerKind.SECURITY_EVENT,
                    {
                        "reason": "KEY_ACTIVATION_ACK",
                        "venue": venue.value,
                        "intent_seq": intent.seq,
                        "intent_sha256": intent.sha256,
                        "published_generation": receipt.generation,
                        "mode": "RECONCILED" if reconciled else "PUBLISHED",
                    },
                )
                row = self._key_row(seq)
                devices.require_in(tx, cookie, self._clock.now_utc_ns())
                require_web_lease(lease, "key.activate")
                if accounts.observed_identity(venue) != identity:
                    raise ActRefusedError("IDENTITY", (venue,))
            self._commit(venues=changes)
            return row

    def key_activated(
        self,
        venue: Venue,
        *,
        first: bool,
        peer: str,
        masked_key: str,
        keys: KeyActivation | None = None,
    ) -> None:
        """key.activate after the full check (web.sock): the switch row and the receipt with the
        masked key id first; the swap of ``keys`` is the transaction's last step."""
        with self._act:
            swapped = False
            try:
                with self._ledger.atomic() as tx:
                    changes = self.venues.key_activated(tx, venue, first=first, peer=peer)
                    self.outbox.queue(
                        tx,
                        "RECEIPT_KEY",
                        {"venue": venue.value, "key_act": "CONNECT" if first else "RENEW",
                         "masked_key": masked_key},
                    )  # fmt: skip
                    if keys is not None:
                        keys.swap(venue)  # the effect, last: a failed swap rolls the rows back
                        swapped = True
            except BaseException:
                if swapped and keys is not None:
                    keys.unswap(venue)  # the rows never committed: the old key is back
                raise
            self._commit(venues=changes)

    def trip(self, venue: Venue, *, actor: str) -> None:
        """A human-only stop of sbox (only his START clears it; GO LIVE never does)."""
        with self._act:
            with self._ledger.atomic() as tx:
                changes = self.venues.trip(tx, venue, actor=actor)
            self._commit(venues=changes)

    def trip_where(self, tripping: Callable[[Venue], bool], *, actor: str) -> tuple[Venue, ...]:
        """A human-only stop of every venue ``tripping`` names that is not tripped yet. The check
        and the trip hold the act lock, so his START never interleaves with them."""
        with self._act:
            hit = tuple(
                venue
                for venue in Venue
                if self.venues.record(venue).reason is not SwitchReason.HUMAN_ONLY_TRIP
                and tripping(venue)
            )
            for venue in hit:
                self.trip(venue, actor=actor)
            return hit

    # --- GO LIVE and his numbers ---------------------------------------------------------------

    def go_live(self, *, peer: str, active: Collection[Venue], release_sha256: str) -> str:
        """His GO LIVE press: a new consent bound to the ceilings in force and the active
        release; only with a fresh OFF read on every connected venue; clears HALT."""
        if peer != WEB_PEER:
            raise ActPeerError("GO LIVE only on the safe-box page")
        if RELEASE_SHA256.fullmatch(release_sha256) is None:
            raise ActRefusedError("RELEASE")
        with self._act:
            if not self._permits.go_live_ready():
                raise ActRefusedError("PERMISSIONS")
            consent_id = CONSENT_PREFIX + secrets.token_hex(12)
            sha = self.ceilings.current().sha256
            was_halted = self.halted
            with self._ledger.atomic() as tx:
                tx.record(
                    LedgerKind.LIVE_GO,
                    {"consent_id": consent_id, "ceiling_set_sha256": sha,
                     "baseline_release": release_sha256, "halt_cleared": was_halted},
                )  # fmt: skip
                tx.execute(
                    "INSERT OR REPLACE INTO consent (id, consent_id, live_on, ceiling_set_sha256, "
                    "baseline_release, at_ns) VALUES (1, ?, 1, ?, ?, ?)",
                    (consent_id, sha, release_sha256, self._clock.now_utc_ns()),
                )
                changes = self.venues.go_live(tx, active)
                self.outbox.queue(
                    tx,
                    "RECEIPT_GO_LIVE",
                    {"ceiling_sha256": sha, "venues_started": len(changes),
                     "halt_cleared": was_halted},
                )  # fmt: skip
            self._commit(
                venues=changes,
                halted=False,
                state=ConsentState(
                    consent_id=consent_id,
                    live_on=True,
                    ceiling_set_sha256=sha,
                    baseline_release=release_sha256,
                ),
            )
            return consent_id

    def save_ceilings(self, numbers: CeilingSet, *, peer: str) -> Saved:
        """His Save (web.sock): the new version and the consent rebinding in ONE transaction."""
        if peer != WEB_PEER:
            raise ActPeerError("his numbers are saved only on the safe-box page")
        with self._act:
            state = self.state()
            with self._ledger.atomic() as tx:
                saved = self.ceilings.save(tx, numbers, consent_id=state.consent_id or "")
                self._rebind(tx, saved.new.sha256)
                self.outbox.queue(
                    tx,
                    "RECEIPT_CEILINGS",
                    {"version": saved.new.version, "old_sha256": saved.old.sha256,
                     "new_sha256": saved.new.sha256, "direction": saved.direction.value},
                )  # fmt: skip
            self.ceilings.committed()
            rebound = (
                state
                if state.consent_id is None
                else replace(state, ceiling_set_sha256=saved.new.sha256)
            )
            self._commit(state=rebound)
            return saved

    @staticmethod
    def _rebind(tx: LedgerTx, sha: str) -> None:
        """consent.ceiling_set_sha256 := the new hash (inside the ceiling_set transaction)."""
        tx.execute("UPDATE consent SET ceiling_set_sha256 = ? WHERE id = 1", (sha,))

    # --- the mail identity, his phrase, his approvals and the digest ---------------------------

    def set_identity(
        self, *, sender: str, recipient: str, smtp_host: str, smtp_port: int, actor: str
    ) -> Identity:
        """The root wrapper ``trader-safebox mail set``: a new identity and the row :180 test."""
        if actor != ROOT_WRAPPER:
            raise ActPeerError("the identity is set by the root wrapper")
        with self._act:
            old = self.identity.current()
            with self._ledger.atomic() as tx:
                new = self.identity.write(
                    tx, sender=sender, recipient=recipient, smtp_host=smtp_host,
                    smtp_port=smtp_port, actor=actor,
                )  # fmt: skip
                self.outbox.queue(tx, "TEST_MAIL", {})
                if old is not None and old.recipient != recipient:
                    self.outbox.queue(
                        tx, "RECEIPT_RECIPIENT", {"version": new.version}, also_to=old.recipient
                    )
            self.identity.committed()
            self._changed()
            return new

    def set_phrase(self, text: str, *, actor: str) -> None:
        """The root wrapper ``trader-safebox phrase``: the phrase, its ledger row (never the text)
        and its receipt (every mail carries the phrase in its first line)."""
        if actor != ROOT_WRAPPER:
            raise ActPeerError("the phrase is set by the root wrapper")
        with self._act, self._ledger.atomic() as tx:
            self.phrase.write(tx, text, actor=actor, at_ns=self._clock.now_utc_ns())
            tx.record(LedgerKind.PHRASE_SET, {"actor": actor})
            self.outbox.queue(tx, "RECEIPT_PHRASE", {})

    def set_recipient(self, recipient: str, *, peer: str) -> Identity:
        """His recipient change on the page: a test mail to the new address, then the receipt
        to both the old and the new address (CA-04)."""
        if peer != WEB_PEER:
            raise ActPeerError("the recipient is changed only on the safe-box page")
        with self._act:
            old = self.identity.current()
            if old is None:
                raise ActPeerError("the identity is set first by the root wrapper")
            with self._ledger.atomic() as tx:
                new = self.identity.write(
                    tx, sender=old.sender, recipient=recipient, smtp_host=old.smtp_host,
                    smtp_port=old.smtp_port, actor="HUMAN_SAFEBOX",
                )  # fmt: skip
                self.outbox.queue(tx, "TEST_MAIL", {})
                self.outbox.queue(
                    tx, "RECEIPT_RECIPIENT", {"version": new.version}, also_to=old.recipient
                )
            self.identity.committed()
            self._changed()
            return new

    def open_approval(self, kind: ApprovalKind, content: Mapping[str, object]) -> str:
        """A new item for him, with the APPROVAL_NEEDED mail carrying its fingerprint only."""
        with self._act:
            now = self._clock.now_utc_ns()
            with self._ledger.atomic() as tx:
                opened = self.approvals.open(tx, kind, content, now_ns=now)
                self.outbox.queue(
                    tx,
                    "APPROVAL_NEEDED",
                    {"approval_kind": kind.value, "fingerprint": opened.fingerprint,
                     "expires_utc_ns": opened.expires_ns},
                )  # fmt: skip
            return opened.approval_id

    def decide_approval(
        self,
        approval_id: object,
        *,
        content: Mapping[str, object],
        shown_fingerprint: object,
        approve: bool,
        peer: str,
    ) -> str:
        """His decision on the paired page: bound to content, single use, with its receipt."""
        if peer != WEB_PEER:
            raise ActPeerError("approvals are decided only on the safe-box page")
        with self._act:
            now = self._clock.now_utc_ns()
            with self._ledger.atomic() as tx:
                kind, decision = self.approvals.decide(
                    tx, approval_id, content=content, shown_fingerprint=shown_fingerprint,
                    approve=approve, now_ns=now,
                )  # fmt: skip
                self.outbox.queue(
                    tx,
                    "RECEIPT_APPROVAL",
                    {"approval_kind": kind.value, "fingerprint": str(shown_fingerprint),
                     "decision": decision},
                )  # fmt: skip
            return decision

    def queue_total_loss_notice(self, venue: Venue, generation: int) -> bool:
        """The selected venue's durable total-loss notice through the existing outbox owner."""
        return queue_total_loss_alert(
            self._ledger, self.outbox, self._clock, venue=venue, generation=generation
        )

    def queue_digest(self, gap_exposure_usd: Decimal) -> bool:
        """The daily digest (C29): sbox.db's chain head and the gap exposure, queued at most once
        in 24 h. True when one was queued."""
        with self._act:
            now = self._clock.now_utc_ns()
            last = self._ledger.read(
                "SELECT MAX(queued_ns) FROM outbox WHERE template_id = ?", (DIGEST_TEMPLATE,)
            )
            at = last[0][0] if last else None
            if type(at) is int and now - at < DAY_NS:
                return False
            seq, sha = self._ledger.head()
            with self._ledger.atomic() as tx:
                self.outbox.queue(
                    tx,
                    DIGEST_TEMPLATE,
                    {"sbox_head_seq": seq, "sbox_head_sha256": sha,
                     "gap_exposure_usd": format(gap_exposure_usd, "f")},
                )  # fmt: skip
            return True
