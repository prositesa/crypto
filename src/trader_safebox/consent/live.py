"""His LIVE consent and every act of his that sbox notarises (task SI7; CA-01, CA-02, CA-05).

Owner document: .cache/si-design/PLAN.md task SI7 ("LIVE consent, durable, with consent_id"; "a
    Save rebinds consent.ceiling_set_sha256 in the same sbox.db transaction"; "a receipt is
    queued for every act"; "a looser Save keeps LIVE with no new GO LIVE press; a guard step-up
    keeps LIVE"; "venue.stop {Bybit} leaves halt false and live_on true"; "GO LIVE clears HALT;
    START never clears a HALT left by STOP LIVE"; "a HALT from core's peer sends the HALT e-mail
    naming the source with the 'press GO LIVE' line, and inside the watch window of a release
    that changed the halt path raises S1"), 6.B section 4 (sbox records the consent with
    consent_id, ceiling_set_sha256 and the active release sha256 as his approved baseline; a Save
    rebinds the hash and never voids the lva_; "a loosening of his limits" means only a
    CeilingView whose sha256 differs from the consent record's hash) and 4.4 (venue.stop: never
    HALT, never voids the lva_).

``Consent`` is the one writer of his acts. Each act is ONE sbox.db transaction holding its table
rows, its hash-chained ledger rows (the notary) and its receipt in the outbox; only after the
commit does the in-memory state (and through ``subscribe`` the guard) change. The acts and who may
send them:
- ``go_live`` (web.sock): a new consent_id bound to the ceiling set in force; clears HALT; starts
  the venues GO LIVE may start (consent/venues.py);
- ``save_ceilings`` (web.sock): the new ceiling version AND the consent rebinding (same
  transaction); LIVE stays on whether the Save tightens or loosens;
- ``halt`` (portal, deploy, root, core forwarding his press, web.sock): HALT and the void lva_
  (live_on false), with the URGENT HALT mail naming the source;
- ``venue_stop`` (the same peers): STOPPED/HIS_STOP; never HALT, never voids the consent;
- ``start`` and ``key_activated`` (web.sock only); ``trip`` (sbox's own human-only stops);
- ``set_recipient`` (web.sock) and ``set_identity`` (the root wrapper): the mail identity, with a
  test mail to the new address and the receipt to both addresses;
- ``decide_approval`` (web.sock): single use, bound to its content.
"""

import secrets
import threading
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, replace
from typing import Final

from trader_safebox.approve.fingerprints import ApprovalKind, Approvals
from trader_safebox.consent.ceilings import CeilingSet, CeilingStore, Saved
from trader_safebox.consent.halt import HALT_PEERS, S1_HALT_SOURCES, HaltPeerError, halted_from
from trader_safebox.consent.venues import WEB_PEER, SwitchRecord, VenueSwitches
from trader_safebox.ledger import Ledger, LedgerKind, LedgerTx
from trader_safebox.mail.identity import Identity, MailIdentity
from trader_safebox.mail.queue import Outbox
from trader_safebox.vault.clock import Clock
from trader_safebox.wire import Venue, VenueSwitchState

CONSENT_PREFIX: Final = "cns_"
ROOT_WRAPPER: Final = "ROOT_WRAPPER"
_TABLE: Final = (
    "CREATE TABLE IF NOT EXISTS consent ("
    "id INTEGER PRIMARY KEY CHECK (id = 1), consent_id TEXT NOT NULL, live_on INTEGER NOT NULL, "
    "ceiling_set_sha256 TEXT NOT NULL, baseline_release TEXT NOT NULL, at_ns INTEGER NOT NULL)"
)


class ActPeerError(ValueError):
    """An act from a peer that may not send it."""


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

    def __init__(
        self,
        ledger: Ledger,
        clock: Clock,
        *,
        ceilings: CeilingStore,
        outbox: Outbox,
        identity: MailIdentity,
        approvals: Approvals,
        halt_path_watched: Callable[[], bool] = lambda: False,
    ) -> None:
        self._ledger = ledger
        self._clock = clock
        self.ceilings = ceilings
        self.outbox = outbox
        self.identity = identity
        self.approvals = approvals
        self._watched = halt_path_watched
        self._lock = threading.Lock()
        self._listeners: list[Callable[[], None]] = []
        with ledger.atomic() as tx:
            tx.execute(_TABLE)
        self.venues = VenueSwitches(ledger)
        self._halted = halted_from(ledger)
        self._state = self._load()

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

    def subscribe(self, listener: Callable[[], None]) -> None:
        """Called after every committed act (sbox binds the guard's view here)."""
        self._listeners.append(listener)

    def _changed(self) -> None:
        for listener in tuple(self._listeners):
            listener()

    def _commit(
        self,
        *,
        venues: Collection[tuple[Venue, SwitchRecord]] = (),
        halted: bool | None = None,
        state: ConsentState | None = None,
    ) -> None:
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
        state = self.state()
        with self._ledger.atomic() as tx:
            tx.record(LedgerKind.HALT, {"actor": actor, "peer": peer, "verb": verb})
            tx.execute("UPDATE consent SET live_on = 0 WHERE id = 1")
            self.outbox.queue(tx, "HALT", {"source_peer": peer, "source_verb": verb})
            if peer in S1_HALT_SOURCES and self._watched():
                tx.record(LedgerKind.ROLLBACK_S1, {"trigger": "HALT_IN_WATCH"})
        voided = replace(state, live_on=False)
        self._commit(halted=True, state=voided)

    def venue_stop(self, target: str, *, actor: str, peer: str, verb: str) -> None:
        """His STOP of one venue or ALL: never HALT, never voids the consent."""
        if peer not in HALT_PEERS:
            raise HaltPeerError("venue.stop from a peer outside the matrix")
        with self._ledger.atomic() as tx:
            changes = self.venues.stop(tx, target, actor=actor, peer=peer, verb=verb)
            self.outbox.queue(tx, "RECEIPT_VENUE_STOP", {"target": target, "source_peer": peer})
        self._commit(venues=changes)

    def start(self, target: str, *, peer: str, active: Collection[Venue]) -> int:
        """His START (web.sock): never clears HALT. Returns the venues it started."""
        with self._ledger.atomic() as tx:
            changes = self.venues.start(tx, target, peer=peer, active=active)
            self.outbox.queue(
                tx, "RECEIPT_VENUE_START", {"target": target, "started": len(changes)}
            )
        self._commit(venues=changes)
        return len(changes)

    def key_activated(self, venue: Venue, *, first: bool, peer: str, masked_key: str) -> None:
        """key.activate after the full check (web.sock): the receipt carries the masked key id."""
        with self._ledger.atomic() as tx:
            changes = self.venues.key_activated(tx, venue, first=first, peer=peer)
            self.outbox.queue(
                tx,
                "RECEIPT_KEY",
                {"venue": venue.value, "kind": "CONNECT" if first else "RENEW",
                 "masked_key": masked_key},
            )  # fmt: skip
        self._commit(venues=changes)

    def trip(self, venue: Venue, *, actor: str) -> None:
        """A human-only stop of sbox (only his START clears it; GO LIVE never does)."""
        with self._ledger.atomic() as tx:
            changes = self.venues.trip(tx, venue, actor=actor)
        self._commit(venues=changes)

    # --- GO LIVE and his numbers ---------------------------------------------------------------

    def go_live(self, *, peer: str, active: Collection[Venue], release_sha256: str) -> str:
        """His GO LIVE press: a new consent bound to the ceilings in force; clears HALT."""
        if peer != WEB_PEER:
            raise ActPeerError("GO LIVE only on the safe-box page")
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
                "INSERT INTO consent (id, consent_id, live_on, ceiling_set_sha256, "
                "baseline_release, at_ns) VALUES (1, ?, 1, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
                "consent_id = excluded.consent_id, live_on = 1, "
                "ceiling_set_sha256 = excluded.ceiling_set_sha256, "
                "baseline_release = excluded.baseline_release, at_ns = excluded.at_ns",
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

    # --- the mail identity and his approvals ---------------------------------------------------

    def set_identity(
        self, *, sender: str, recipient: str, smtp_host: str, smtp_port: int, actor: str
    ) -> Identity:
        """The root wrapper ``trader-safebox mail set``: a new identity and the row :180 test."""
        if actor != ROOT_WRAPPER:
            raise ActPeerError("the identity is set by the root wrapper")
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

    def set_recipient(self, recipient: str, *, peer: str) -> Identity:
        """His recipient change on the page: a test mail to the new address, then the receipt
        to both the old and the new address (CA-04)."""
        if peer != WEB_PEER:
            raise ActPeerError("the recipient is changed only on the safe-box page")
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
