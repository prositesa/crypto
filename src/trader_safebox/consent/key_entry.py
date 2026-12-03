"""Native paired MV22 producer over the ONE existing custody/consent/IO owners.

A complete check is read-only. Durable INTENT, original Vault CAS publication
and durable ACK are separate real effects; no exception pretends they are one
transaction or proves a compensating rollback. Pending/uncertain publication
retains the old encrypted pair, actual owners and first error for recovery.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NoReturn

from trader_safebox.consent.permissions import FRESH_OFF_NS
from trader_safebox.gate.admission import AdmissionError
from trader_safebox.gate.senders import KEY_LABELS, VaultKeys
from trader_safebox.gate.web import (
    DeviceError,
    DeviceIdentity,
    Devices,
    LeaseWebHandler,
    require_web_lease,
)
from trader_safebox.guard.shell import GuardShell, KeyReadCheck, SignedGuardReader
from trader_safebox.vault.errors import InvalidApiKeyIdError, KeyMismatchError
from trader_safebox.vault.intake import IntakeRefusedError, SealedIntake
from trader_safebox.vault.keys import KeyAlgorithm
from trader_safebox.vault.prepared import PreparedKeySource
from trader_safebox.vault.scrub import Masker
from trader_safebox.wire import Venue

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader_safebox.consent.ceilings import VenueKeyIntakePolicy
    from trader_safebox.consent.live import Consent
    from trader_safebox.gate.admission import AcceptedConnection
    from trader_safebox.gate.clock import ExchangeClocks
    from trader_safebox.gate.venueio import KeyIoHold, StreamPreparation, VenueIo
    from trader_safebox.gate.weight import WeightBook
    from trader_safebox.ledger import Ledger, LedgerRow
    from trader_safebox.vault.clock import Clock
    from trader_safebox.vault.filevault import CommitReceipt
    from trader_safebox.vault.keys import HmacSigningKey, KeyManager, NativePublication, SigningKey


_MASKED_MIN = 4
_INTAKE_WINDOW_NS = 600_000_000_000


class KeyEntryError(RuntimeError):
    """Fixed outward code; underlying errors remain with their actual owner."""


def _refuse(code: str) -> NoReturn:
    raise KeyEntryError(code)


@dataclass(frozen=True, slots=True)
class KeyEntryInputs:
    """Required same registered masker and measured operation bounds; no defaults."""

    masker: Masker
    operation_timeout_ms: int
    retirement_timeout_ms: int

    def __post_init__(self) -> None:
        if type(self.masker) is not Masker or any(
            type(value) is not int or value <= 0
            for value in (
                self.operation_timeout_ms,
                self.retirement_timeout_ms,
            )
        ):
            _refuse("KEY_ENTRY_POLICY_UNAVAILABLE")


@dataclass(slots=True)
class _Candidate:
    source: PreparedKeySource
    generation: int
    first: bool
    device: DeviceIdentity
    check: KeyReadCheck | None = None
    streams: StreamPreparation | None = None
    hold: KeyIoHold | None = None
    intent: LedgerRow | None = None
    intent_attempted: bool = False
    error: BaseException | None = None
    thread: threading.Thread | None = None
    retirement_ns: int = 0
    state: str = "PREPARED"
    done: threading.Event = field(default_factory=threading.Event)

    @property
    def failed(self) -> bool:
        """Read the completed owned worker outcome after its physical join."""
        return self.error is not None


@dataclass(slots=True)
class _Limit:
    starts: list[int] = field(default_factory=list)
    failures: int = 0
    locked_until_ns: int = 0


def _venue(args: Mapping[str, object], *fields: str) -> Venue | None:
    if set(args) != {"v", *fields} or type(args.get("v")) is not str:
        return None
    try:
        return Venue(str(args["v"]))
    except ValueError:
        return None


def _masked(identifier: str) -> str:
    # The unchanged receipt's MASKED grammar. No complete identifier is exported.
    text = "".join(ch for ch in identifier if ch.isascii() and ch.isalnum())
    if len(text) < _MASKED_MIN:
        _refuse("KEY_ID")
    return text[:2] + "..." + text[-2:]


class KeyEntry:
    """Actual native owner, constructed only when all original inputs are present."""

    def __init__(  # noqa: PLR0913 -- The original production owners are explicit.
        self,
        *,
        manager: KeyManager,
        keys: VaultKeys,
        io: VenueIo,
        consent: Consent,
        ledger: Ledger,
        devices: Devices,
        shell: GuardShell,
        clocks: ExchangeClocks,
        weights: WeightBook,
        clock: Clock,
        inputs: KeyEntryInputs,
    ) -> None:
        self._manager, self._keys, self._io = manager, keys, io
        self._consent, self._ledger, self._devices = consent, ledger, devices
        self._shell, self._clocks, self._weights = shell, clocks, weights
        self._clock, self._inputs = clock, inputs
        self._lock = threading.RLock()
        self._busy: set[Venue] = set()
        self._candidates: dict[Venue, _Candidate] = {}
        self._intakes: dict[Venue, SealedIntake] = {}
        self._limits: dict[str, _Limit] = {}
        self._recovery_holds: set[Venue] = set()
        self._recovery_errors: dict[Venue, BaseException] = {}
        self._closed = False
        self._operation_errors: dict[Venue, BaseException] = {}

    def handlers(self) -> Mapping[str, LeaseWebHandler]:
        native: dict[str, LeaseWebHandler] = {
            "key.generate": self.generate,
            "key.begin": self.begin,
            "key.submit": self.submit,
            "key.check": self.check,
            "key.activate": self.activate,
            "key.cancel": self.cancel,
        }

        def guarded(handler: LeaseWebHandler) -> LeaseWebHandler:
            def answer(
                lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
            ) -> Mapping[str, object] | None:
                try:
                    return handler(lease, cookie, args)
                except (AdmissionError, DeviceError):
                    raise
                except Exception as error:  # noqa: BLE001 -- Fixed public refusal; retain actual failure locally.
                    name = args.get("v")
                    if type(name) is str:
                        try:
                            venue = Venue(name)
                        except ValueError:
                            venue = None
                        if venue is not None:
                            self._operation_errors.setdefault(venue, error)
                    return {
                        "refused": str(error)
                        if type(error) is KeyEntryError
                        else "NATIVE_KEY_OPERATION_FAILED"
                    }

            return answer

        return {verb: guarded(handler) for verb, handler in native.items()}

    def _prior_candidate(self, venue: Venue) -> None:
        previous = self._candidates.get(venue)
        if previous is not None and previous.state == "ACTIVE" and previous.done.is_set():
            self._retire(previous, self._clock.monotonic_ns())
            del self._candidates[venue]
        if venue in self._candidates or self._manager.pending_activation(KEY_LABELS[venue]):
            _refuse("KEY_CANDIDATE_RETAINED")

    def _device(self, cookie: str) -> DeviceIdentity:
        """Recheck the real device for background observation DATA, never HUMAN authority."""
        with self._ledger.transaction() as tx:
            identity = self._devices.require_in(tx, cookie, self._clock.now_utc_ns())
            self._devices.require_in(tx, cookie, self._clock.now_utc_ns())
            return identity

    def _require(self, lease: AcceptedConnection, cookie: str, verb: str) -> DeviceIdentity:
        require_web_lease(lease, verb)
        with self._ledger.transaction() as tx:
            identity = self._devices.require_in(tx, cookie, self._clock.now_utc_ns())
            require_web_lease(lease, verb)
            return identity

    def _reserve(self, venue: Venue) -> None:
        with self._lock:
            if self._closed or venue in self._busy:
                _refuse("KEY_ENTRY_BUSY")
            self._busy.add(venue)

    def _release(self, venue: Venue) -> None:
        with self._lock:
            self._busy.discard(venue)

    def _deadlines(self) -> tuple[int, int]:
        operation = self._clock.monotonic_ns() + self._inputs.operation_timeout_ms * 1_000_000
        return operation, operation + self._inputs.retirement_timeout_ms * 1_000_000

    def _submit_allowed(self, identity: DeviceIdentity) -> None:
        with self._lock:
            limit = self._limits.get(identity.sha256)
            if limit is not None and self._clock.monotonic_ns() < limit.locked_until_ns:
                _refuse("KEY_INTAKE_LOCKED")

    def _limited(self, identity: DeviceIdentity, policy: VenueKeyIntakePolicy) -> None:
        now = self._clock.monotonic_ns()
        with self._lock:
            limit = self._limits.setdefault(identity.sha256, _Limit())
            if now < limit.locked_until_ns:
                _refuse("KEY_INTAKE_LOCKED")
            # The policy explicitly names a ten-minute window, not a tuned wait.
            limit.starts[:] = [at for at in limit.starts if 0 <= now - at < _INTAKE_WINDOW_NS]
            if len(limit.starts) >= policy.max_per_10min:
                _refuse("KEY_INTAKE_RATE")
            limit.starts.append(now)

    def _intake_birth(
        self, lease: AcceptedConnection, cookie: str, verb: str
    ) -> tuple[DeviceIdentity, VenueKeyIntakePolicy]:
        require_web_lease(lease, verb)
        with self._ledger.transaction() as tx:
            identity = self._devices.require_in(tx, cookie, self._clock.now_utc_ns())
            policy = self._consent.ceilings.venue_key_intake_in(tx)
            if policy is None:
                _refuse("KEY_ENTRY_UNAVAILABLE")
            require_web_lease(lease, verb)
            self._devices.require_in(tx, cookie, self._clock.now_utc_ns())
            self._limited(identity, policy)
            return identity, policy

    def _failed_intake(
        self, lease: AcceptedConnection, cookie: str, identity: DeviceIdentity
    ) -> None:
        require_web_lease(lease, "key.submit")
        with self._ledger.transaction() as tx:
            current = self._devices.require_in(tx, cookie, self._clock.now_utc_ns())
            if current != identity:
                _refuse("KEY_DEVICE_CHANGED")
            policy = self._consent.ceilings.venue_key_intake_in(tx)
            if policy is None:
                _refuse("KEY_ENTRY_UNAVAILABLE")
            require_web_lease(lease, "key.submit")
            self._devices.require_in(tx, cookie, self._clock.now_utc_ns())
            with self._lock:
                now = self._clock.monotonic_ns()
                limit = self._limits.setdefault(identity.sha256, _Limit())
                if now < limit.locked_until_ns:
                    return  # A later already-admitted failure cannot shorten an issued lock.
                limit.failures += 1
                if limit.failures >= policy.max_failures:
                    limit.locked_until_ns = now + policy.lockout_s * 1_000_000_000
                    limit.failures = 0

    def generate(
        self, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        venue = _venue(args)
        if venue is None:
            return None
        self._require(lease, cookie, "key.generate")
        if venue not in {Venue.BINANCE, Venue.BYBIT}:
            return {"refused": "KEY_ENTRY_UNAVAILABLE"}
        self._reserve(venue)
        try:
            self._prior_candidate(venue)
            self._intake_birth(lease, cookie, "key.generate")
            algorithm = KeyAlgorithm.RSA_2048 if venue is Venue.BYBIT else KeyAlgorithm.ED25519
            generated = self._manager.generate(KEY_LABELS[venue], algorithm, staged=True)
            self._require(lease, cookie, "key.generate")
            return {"v": venue.value, "public_key": generated.public_key_pem}
        finally:
            self._release(venue)

    def begin(
        self, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        venue = _venue(args, "mode", "purpose")
        if venue is None:
            return None
        self._require(lease, cookie, "key.begin")
        if venue not in {Venue.BYBIT, Venue.OKX, Venue.KRAKEN}:
            return {"refused": "KEY_ENTRY_UNAVAILABLE"}
        self._reserve(venue)
        try:
            self._prior_candidate(venue)
            purpose = "CONNECT" if self._manager.active_kind(KEY_LABELS[venue]) is None else "RENEW"
            if args.get("mode") != "SEALED" or args.get("purpose") != purpose:
                _refuse("KEY_INTAKE_REFUSED")
            identity, policy = self._intake_birth(lease, cookie, "key.begin")
            intake = SealedIntake(
                venue.value.lower(),
                purpose,
                device_binding=bytes.fromhex(identity.sha256),
                ttl_s=policy.ttl_s,
                clock=self._clock,
                masker=self._inputs.masker,
            )
            try:
                self._require(lease, cookie, "key.begin")
            except BaseException:
                intake.close()
                raise
            with self._lock:
                previous = self._intakes.get(venue)
                self._intakes[venue] = intake
            if previous is not None:
                previous.close()
            answer: dict[str, object] = json.loads(intake.offer.encode())
            answer.pop("v")
            return {"v": venue.value, "intake": answer}
        finally:
            self._release(venue)

    def submit(  # noqa: C901, PLR0912, PLR0915 -- Preserve both original asymmetric and sealed intake lifetimes in one native route.
        self, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        identity = self._require(lease, cookie, "key.submit")
        self._submit_allowed(identity)
        venue = _venue(args, "key_id")
        sealed = False
        if venue is None:
            venue = _venue(args, "intake_id", "envelope")
            sealed = True
        if venue is None:
            self._failed_intake(lease, cookie, identity)
            return None
        self._reserve(venue)
        source: PreparedKeySource | None = None
        try:
            self._prior_candidate(venue)
            if sealed:
                with self._lock:
                    intake = self._intakes.pop(venue, None)
                envelope = args.get("envelope")
                if intake is None:
                    _refuse("KEY_INTAKE_REFUSED")
                if args.get("intake_id") != intake.offer.intake_id:
                    intake.close()
                    _refuse("KEY_INTAKE_REFUSED")
                try:
                    if type(envelope) is not str or not envelope.isascii():
                        _refuse("KEY_INTAKE_REFUSED")
                    source = PreparedKeySource.from_intake(
                        intake,
                        envelope.encode("ascii"),
                        device_binding=bytes.fromhex(identity.sha256),
                    )
                finally:
                    intake.close()
            else:
                identifier = args.get("key_id")
                if venue not in {Venue.BINANCE, Venue.BYBIT} or type(identifier) is not str:
                    self._failed_intake(lease, cookie, identity)
                    return None
                self._manager.set_api_key_id(KEY_LABELS[venue], identifier, staged=True)
                source = self._keys.prepare_staged(venue)
            if source is None:
                _refuse("KEY_PREPARE_FAILED")
            self._require(lease, cookie, "key.submit")
            candidate = _Candidate(
                source,
                self._manager.generation(),
                self._manager.active_kind(KEY_LABELS[venue]) is None,
                identity,
            )
            with self._lock:
                self._candidates[venue] = candidate
            source = None
        except (IntakeRefusedError, InvalidApiKeyIdError, KeyMismatchError):
            self._failed_intake(lease, cookie, identity)
            raise
        except KeyEntryError as error:
            if str(error) == "KEY_INTAKE_REFUSED":
                self._failed_intake(lease, cookie, identity)
            raise
        else:
            return {"v": venue.value, "job": "PREPARED"}
        finally:
            if source is not None:
                source.close()
            self._release(venue)

    def _reader(self, source: PreparedKeySource) -> SignedGuardReader:
        return SignedGuardReader(
            reader=self._io.candidate_reader(source),
            clocks=self._clocks,
            weights=self._weights,
            clock=self._clock,
        )

    def _read(self, venue: Venue, candidate: _Candidate, operation: int) -> KeyReadCheck:
        return self._shell.check_key_candidate(
            venue,
            self._reader(candidate.source),
            clock=self._clock,
            deadline_ns=operation,
        )

    def _streams(
        self, venue: Venue, candidate: _Candidate, operation: int, retirement: int
    ) -> StreamPreparation:
        streams = self._io.prepare_key_streams(
            venue,
            candidate.source,
            operation_deadline_ns=operation,
            retirement_deadline_ns=retirement,
        )
        candidate.streams, candidate.retirement_ns = streams, retirement
        streams.wait_authenticated(
            operation_deadline_ns=operation,
            retirement_deadline_ns=retirement,
        )
        return streams

    def _check_job(
        self,
        venue: Venue,
        candidate: _Candidate,
        cookie: str,
    ) -> None:
        try:
            operation, retirement = self._deadlines()
            result = self._read(venue, candidate, operation)
            candidate.check = result
            # Auth check is also genuine when independent read problems were found.
            streams = self._streams(venue, candidate, operation, retirement)
            streams.close(retirement_deadline_ns=retirement)
            candidate.streams = None
            identity = self._device(cookie)
            if identity != candidate.device:
                _refuse("KEY_DEVICE_CHANGED")
            if self._manager.generation() != candidate.generation:
                _refuse("KEY_GENERATION_CHANGED")
            with self._shell.runtime.locked():
                if result.permission is not None:
                    self._shell.runtime.permissions.offer_candidate(
                        venue,
                        result.permission,
                        result.observed_at_ns,
                    )
            candidate.state = "CHECKED" if not result.problems else "CHECK_FAILED"
        except BaseException as error:  # noqa: BLE001 -- Keep the original failure and physical owners.
            candidate.error = error
            candidate.state = "CHECK_FAILED"
        finally:
            candidate.done.set()
            self._release(venue)

    def check(
        self, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        venue = _venue(args)
        if venue is None:
            return None
        identity = self._require(lease, cookie, "key.check")
        self._reserve(venue)
        started = False
        try:
            candidate = self._candidates.get(venue)
            if candidate is None or candidate.device != identity or candidate.intent is not None:
                _refuse("KEY_NOT_PREPARED")
            if candidate.streams is not None or candidate.error is not None:
                _refuse("KEY_CANDIDATE_RETAINED")
            candidate.done.clear()
            candidate.check = None
            candidate.state = "CHECKING"
            thread = threading.Thread(
                target=self._check_job,
                args=(venue, candidate, cookie),
                name="sbox-key-check-" + venue.value,
                daemon=False,
            )
            candidate.thread = thread
            thread.start()
            started = True
            return {"v": venue.value, "job": "CHECKING"}
        finally:
            if not started:
                self._release(venue)

    def _activation_job(  # noqa: C901, PLR0912, PLR0915 -- Keep the actual cross-store effects and physical owners in one error lifetime.
        self,
        venue: Venue,
        candidate: _Candidate,
        lease: AcceptedConnection,
        cookie: str,
        *,
        operation_deadline_ns: int,
        retirement_deadline_ns: int,
    ) -> None:
        pending = False
        try:
            operation, retirement = operation_deadline_ns, retirement_deadline_ns
            result = self._read(venue, candidate, operation)
            candidate.check = result
            if (
                result.problems
                or result.permission is None
                or result.permission.fingerprint is None
            ):
                _refuse("KEY_CHECK_FAILED")
            with self._shell.runtime.locked():
                self._shell.runtime.permissions.offer_candidate(
                    venue, result.permission, result.observed_at_ns
                )
            identity = result.permission.fingerprint
            if not self._consent.identity_approved(venue, identity):
                _refuse("ACCOUNT_APPROVAL_REQUIRED")
            streams = self._streams(venue, candidate, operation, retirement)
            with self._shell.runtime.locked():
                self._shell.runtime.permissions.begin_activation(venue, self._shell.now_ns())
            pending = True
            if venue in self._recovery_holds:
                self._keys.end_handoff(venue)
                self._recovery_holds.remove(venue)
            hold = self._io.hold_key_io(
                venue, operation_deadline_ns=operation, retirement_deadline_ns=retirement
            )
            candidate.hold = hold
            problems = self._shell.key_safe_point(venue)
            if problems:
                _refuse("KEY_SAFE_POINT")
            device = self._require(lease, cookie, "key.activate")
            holder = candidate.source.key(venue)
            if device != candidate.device or holder is None:
                _refuse("KEY_DEVICE_CHANGED")
            if (
                self._clock.monotonic_ns() >= operation
                or self._manager.generation() != candidate.generation
                or not 0 <= self._shell.now_ns() - result.observed_at_ns <= FRESH_OFF_NS
            ):
                _refuse("KEY_CHECK_STALE")
            # Only the SAME original durable HUMAN baseline authorizes publication.
            candidate.intent_attempted = True
            intent = candidate.intent
            publication: NativePublication | CommitReceipt
            if intent is None:
                intent = self._consent.key_activation_intent(
                    venue,
                    identity=identity,
                    first=candidate.first,
                    masked_key=_masked(holder.api_key_id),
                    expected_generation=candidate.generation,
                    lease=lease,
                    cookie=cookie,
                    devices=self._devices,
                )
                candidate.intent = intent
                publication = self._manager.publish_activation(
                    KEY_LABELS[venue],
                    holder,
                    intent_sha256=intent.sha256,
                    expected_generation=candidate.generation,
                )
            else:
                publication = self._manager.reconcile_activation(
                    KEY_LABELS[venue],
                    holder,
                    intent_sha256=intent.sha256,
                    expected_generation=candidate.generation,
                )
            if self._consent.key_activation_acknowledged(intent) is None:
                self._consent.key_activation_ack(
                    venue, intent, publication, lease=lease, cookie=cookie, devices=self._devices
                )
            # A prior genuine ACK is not queued a second time; current lease is still required.
            self._require(lease, cookie, "key.activate")
            self._manager.finish_activation(
                KEY_LABELS[venue],
                intent_sha256=intent.sha256,
                expected_generation=publication.generation,
            )
            hold.load_published()
            hold.commit(streams)
            # The IO owner proved physical transfer; closing is now an idempotent no-op.
            streams.close(retirement_deadline_ns=retirement)
            candidate.streams, candidate.hold = None, None
            candidate.source.close()
            with self._shell.runtime.locked():
                self._shell.runtime.permissions.end_activation(venue, self._shell.now_ns())
            candidate.state = "ACTIVE"
        except BaseException as error:  # noqa: BLE001 -- No uncertain cross-store effect becomes rollback.
            candidate.error = error
            candidate.state = "ACTIVATION_UNKNOWN" if candidate.intent_attempted else "CHECK_FAILED"
            # Admission can reopen only before native loading/transfer was attempted.
            if candidate.hold is not None:
                try:
                    candidate.hold.close()
                    candidate.hold = None
                except BaseException as cleanup:  # noqa: BLE001 -- Preserve actual resource debt with primary error.
                    candidate.error = BaseExceptionGroup(
                        "native key activation retained", [error, cleanup]
                    )
            if not candidate.intent_attempted:
                with self._shell.runtime.locked():
                    if pending:
                        self._shell.runtime.permissions.abort_activation(venue)
                    self._shell.runtime.permissions.clear_candidate(venue)
        finally:
            candidate.done.set()
            self._release(venue)

    def _replay_candidate(
        self, venue: Venue, identity: DeviceIdentity, previous: _Candidate | None
    ) -> _Candidate | None:
        label = KEY_LABELS[venue]
        relation = self._manager.pending_activation(label)
        if relation is None:
            return None
        intent = self._consent.key_activation_row(relation)
        if intent is None or intent.fields.get("venue") != venue.value:
            _refuse("KEY_RECOVERY_INTENT_UNKNOWN")
        first = intent.fields.get("first")
        if type(first) is not bool:
            _refuse("KEY_RECOVERY_INTENT_UNKNOWN")
        if previous is not None:
            if not previous.done.is_set() or previous.hold is not None:
                _refuse("KEY_CANDIDATE_RETAINED")
            if previous.streams is not None:
                previous.streams.close(retirement_deadline_ns=previous.retirement_ns)
                previous.streams = None
            previous.source.close()
        kind = self._manager.active_kind(label)
        holder: SigningKey | HmacSigningKey
        if kind == "ASYMMETRIC":
            holder = self._manager.signer(label)
        elif kind == "HMAC":
            holder = self._manager.hmac_signer(
                label, base64_secret=venue is Venue.KRAKEN, require_passphrase=venue is Venue.OKX
            )
        else:
            _refuse("KEY_RECOVERY_PAIR_UNAVAILABLE")
        source = PreparedKeySource(venue=venue, holder=holder)
        result: _Candidate | None = None
        try:
            result = _Candidate(
                source,
                self._manager.generation(),
                first,
                identity,
                intent=intent,
                intent_attempted=True,
                state="CHECKED",
            )
            result.done.set()
            self._candidates[venue] = result
            return result
        finally:
            if result is None:
                source.close()

    def activate(
        self, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        venue = _venue(args)
        if venue is None:
            return None
        identity = self._require(lease, cookie, "key.activate")
        self._reserve(venue)
        operation, retirement = self._deadlines()
        started = False
        try:
            candidate = self._candidates.get(venue)
            replay = self._replay_candidate(venue, identity, candidate)
            if replay is not None:
                candidate = replay
            if (
                candidate is None
                or candidate.device != identity
                or not candidate.done.is_set()
                or candidate.state != "CHECKED"
                or candidate.error is not None
                or (replay is None and (candidate.check is None or candidate.check.problems))
            ):
                _refuse("KEY_NOT_CHECKED")
            candidate.done.clear()
            candidate.state = "ACTIVATING"
            thread = threading.Thread(
                target=self._activation_job,
                args=(venue, candidate, lease, cookie),
                kwargs={
                    "operation_deadline_ns": operation,
                    "retirement_deadline_ns": retirement,
                },
                name="sbox-key-activate-" + venue.value,
                daemon=False,
            )
            candidate.thread = thread
            thread.start()
            started = True
            remaining = max(0, retirement - self._clock.monotonic_ns()) / 1_000_000_000
            thread.join(remaining)
            if thread.is_alive():
                # No background financial operation may inherit a closed request grant.
                lease.close()
                _refuse("KEY_JOB_RETAINED")
            if candidate.failed:
                return {
                    "v": venue.value,
                    "job": candidate.state,
                    "refused": "KEY_ACTIVATION_UNKNOWN"
                    if candidate.intent_attempted
                    else "KEY_CHECK_FAILED",
                }
            return {"v": venue.value, "job": candidate.state}
        finally:
            if not started:
                self._release(venue)

    def _retire(self, candidate: _Candidate, deadline: int) -> None:
        thread = candidate.thread
        if thread is not None:
            remaining = (deadline - self._clock.monotonic_ns()) / 1_000_000_000
            if thread.is_alive() and remaining > 0:
                thread.join(remaining)
            if thread.is_alive():
                _refuse("KEY_JOB_RETAINED")
        if candidate.hold is not None:
            candidate.hold.close()
            candidate.hold = None
        if candidate.streams is not None:
            candidate.streams.close(retirement_deadline_ns=candidate.retirement_ns)
            candidate.streams = None
        candidate.source.close()

    def cancel(
        self, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        venue = _venue(args)
        if venue is None:
            return None
        identity = self._require(lease, cookie, "key.cancel")
        self._reserve(venue)
        try:
            candidate = self._candidates.get(venue)
            if candidate is not None:
                if candidate.device != identity:
                    _refuse("KEY_DEVICE_CHANGED")
                if candidate.intent_attempted and candidate.state != "ACTIVE":
                    _refuse("KEY_ACTIVATION_UNKNOWN")
                _, retirement = self._deadlines()
                self._retire(candidate, retirement)
                self._require(lease, cookie, "key.cancel")
                if candidate.state != "ACTIVE":
                    self._manager.discard_candidate(
                        KEY_LABELS[venue], expected_generation=self._manager.generation()
                    )
                del self._candidates[venue]
            else:
                self._require(lease, cookie, "key.cancel")
                self._manager.discard_candidate(
                    KEY_LABELS[venue], expected_generation=self._manager.generation()
                )
            with self._lock:
                intake = self._intakes.pop(venue, None)
            if intake is not None:
                intake.close()
            with self._shell.runtime.locked():
                self._shell.runtime.permissions.clear_candidate(venue)
            return {"v": venue.value, "job": "CANCELLED"}
        finally:
            self._release(venue)

    def recover(self) -> None:
        """Before IO/listen: inspect actual durable stores; uncertain absence is HOLD.

        A real ACK permits only completion of that recorded publication's native
        cleanup. No receipt is reconstructed, new HUMAN approval minted or old
        pair deleted on a missing/unknown ACK.
        """
        for venue in Venue:
            label = KEY_LABELS[venue]
            try:
                relation = self._manager.pending_activation(label)
                if relation is None:
                    latest = self._consent.key_activation_latest(venue)
                    if (
                        latest is None
                        or self._consent.key_activation_acknowledged(latest) is not None
                    ):
                        continue
                    with self._shell.runtime.locked():
                        self._shell.runtime.permissions.begin_activation(
                            venue, self._shell.now_ns()
                        )
                    _refuse("KEY_RECOVERY_INTENT_UNKNOWN")
                with self._shell.runtime.locked():
                    self._shell.runtime.permissions.begin_activation(venue, self._shell.now_ns())
                self._keys.begin_handoff(venue)
                self._recovery_holds.add(venue)
                intent = self._consent.key_activation_row(relation)
                if intent is None or intent.fields.get("venue") != venue.value:
                    _refuse("KEY_RECOVERY_INTENT_UNKNOWN")
                ack = self._consent.key_activation_acknowledged(intent)
                identity = intent.fields.get("identity")
                if (
                    ack is None
                    or type(identity) is not str
                    or not self._consent.identity_approved(venue, identity)
                ):
                    _refuse("KEY_RECOVERY_ACK_UNKNOWN")
                self._manager.finish_activation(
                    label,
                    intent_sha256=relation,
                    expected_generation=self._manager.generation(),
                )
                self._keys.end_handoff(venue)
                self._recovery_holds.remove(venue)
                # Actual startup guard reads/streams establish freshness again.
                with self._shell.runtime.locked():
                    self._shell.runtime.permissions.end_activation(venue, self._shell.now_ns())
            except BaseException as error:  # Keep the real uncertainty and encrypted old pair.
                self._recovery_errors[venue] = error
                if not isinstance(error, Exception):
                    raise

    def view(self, venue: Venue) -> Mapping[str, object]:
        with self._lock:
            candidate = self._candidates.get(venue)
            recovery = venue in self._recovery_errors or venue in self._recovery_holds
            if candidate is None:
                answer: dict[str, object] = {"job": "RECOVERY_UNKNOWN" if recovery else "IDLE"}
                intake = self._intakes.get(venue)
                if intake is not None:
                    offer: dict[str, object] = json.loads(intake.offer.encode())
                    offer.pop("v")
                    answer["intake"] = offer
                return answer
            result = candidate.check
            problems = [] if result is None else list(result.problems)
            if candidate.error is not None:
                problems.append("NATIVE_KEY_OPERATION_FAILED")
            return {
                "job": candidate.state,
                "problems": problems,
                "reported_expiry": None if result is None else result.reported_expiry,
                "identity": None
                if result is None or result.permission is None
                else result.permission.fingerprint,
            }

    def retirement_unconfirmed(self) -> bool:
        """Inspect actual workers/native retained owners before bootstrap key-owner cleanup."""
        with self._lock:
            candidates = tuple(self._candidates.values())
        return any(
            (candidate.thread is not None and candidate.thread.is_alive())
            or candidate.streams is not None
            or candidate.hold is not None
            for candidate in candidates
        )

    def drain(self) -> None:
        """Stop new ingress and physically join each worker before runtime IO retirement."""
        with self._lock:
            self._closed = True
            candidates = tuple(self._candidates.values())
        _, deadline = self._deadlines()
        errors: list[BaseException] = []
        for candidate in candidates:
            thread = candidate.thread
            if thread is None:
                continue
            remaining = (deadline - self._clock.monotonic_ns()) / 1_000_000_000
            if thread.is_alive() and remaining > 0:
                thread.join(remaining)
            if thread.is_alive():
                errors.append(KeyEntryError("KEY_JOB_RETAINED"))
        if errors:
            raise BaseExceptionGroup("native key jobs retained", errors)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            candidates = tuple(self._candidates.values())
            intakes, self._intakes = tuple(self._intakes.values()), {}
        _, retirement = self._deadlines()
        errors: list[BaseException] = []
        for intake in intakes:
            try:
                intake.close()
            except BaseException as error:  # noqa: BLE001 -- Independent original intake owners.
                errors.append(error)
        for candidate in candidates:
            try:
                self._retire(candidate, retirement)
            except BaseException as error:  # noqa: BLE001 -- Retain unfinished physical owner and first failure.
                errors.append(error)
        if errors:
            raise BaseExceptionGroup("native key producer retirement incomplete", errors)
