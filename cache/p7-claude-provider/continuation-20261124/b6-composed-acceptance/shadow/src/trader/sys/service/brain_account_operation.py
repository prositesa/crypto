"""Genuine Core HUMAN journal account operations; native projections never caller proof.

Prototype on pending PR48. Missing preprovisioned operations category refuses.
No CLI, HOME, secret, transport identity override or directory provisioning here.
"""

from __future__ import annotations

import hashlib
import itertools
import secrets
import socket
import struct
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, cast

from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.runtime import (
    AccountOperationHeldError,
    BrainRuntime,
    RuntimeRefusedError,
    Session,
)
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_installation import (
    AccountOperationPolicySnapshot,
    InstallationUnavailableError,
    account_operation_policy_snapshot,
)
from trader.sys.service.brain_status_current import _MAX_AGE_MS
from trader_domain.brain_adminwire import AdminActionV2
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_records import (
    GENESIS_HASH,
    AccountOperationRecordV1,
    AdminVerb,
    BrainAdminRecord,
    BrainAdminRecordV2,
    JournalEntry,
    read_entry,
)
from trader_domain.brain_wire import (
    AccountOperationCancelV1,
    AccountOperationClaimV1,
    AccountOperationCompletionAckV1,
    AccountOperationCurrentV1,
    AccountOperationHistoryV1,
    AccountOperationLookupAckV1,
    AccountOperationLookupCompleteV1,
    AccountOperationLookupControlV1,
    AccountOperationLookupReportV1,
    AccountOperationReportV1,
    AccountOperationRequestV1,
    AccountOperationResultV1,
    LinkFrame,
    LinkVerb,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator


_ATTESTD_UID = 1120


def _need(condition: object) -> None:
    if not condition:
        raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")


@dataclass(frozen=True, slots=True)
class PendingAccountOperation:
    """Opaque public DATA handle; publication always rereads this owner's private state."""

    operation_id: str


@dataclass(slots=True)
class _PendingOperation:
    action: AdminActionV2
    admin: JournalEntry
    intent: JournalEntry
    account_add_record_hash: str
    session: Session
    policy: AccountOperationPolicySnapshot
    context: dict[str, object]
    last_mono_ns: int
    last: JournalEntry
    request: AccountOperationRequestV1 | None = None
    witness: bytes | None = None
    claim: JournalEntry | None = None
    revoked: bool = False
    native_retired: bool = False
    revocation_recorded: bool = False
    completion: JournalEntry | None = None
    completion_published: bool = False


class AccountOperationBudgetOwner:
    def __init__(self, runtime: BrainRuntime) -> None:
        _need(type(runtime) is BrainRuntime)
        self.runtime = runtime
        self._clock = runtime.clock

    def current(self, provider: ProviderId, purpose: str) -> AccountOperationPolicySnapshot:
        _need(self.runtime.clock is self._clock)
        try:
            snapshot = account_operation_policy_snapshot(self._clock, max_age_ms=_MAX_AGE_MS)
        except InstallationUnavailableError:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE") from None
        _need(self.runtime.clock is self._clock)
        value = cast("dict[str, object]", loads_strict(snapshot.data))
        body = cast("dict[str, object]", value["policy"])
        rows = cast("list[dict[str, object]]", body["providers"])
        row = next((row for row in rows if row["provider_id"] == provider.value), None)
        _need(row is not None and purpose in cast("list[str]", row["purposes"]))
        return snapshot


class AccountOperationOwner:
    def __init__(self, runtime: BrainRuntime, contexts: AccountContextPublisher) -> None:
        _need(type(runtime) is BrainRuntime and type(contexts) is AccountContextPublisher)
        _need(contexts.journal is runtime.journal and contexts.clock is runtime.clock)
        self.runtime, self.contexts = runtime, contexts
        self._clock, self._journal = runtime.clock, runtime.journal
        self._installation = runtime._installation_owner  # noqa: SLF001 -- Captured actual factory-bound owner, never a desired spec.
        self.budgets = AccountOperationBudgetOwner(runtime)
        self._pending: dict[str, _PendingOperation] = {}
        self._lookups: dict[
            ProviderId, tuple[Session, AccountOperationLookupControlV1, int, int]
        ] = {}
        self._closed = False
        self._recovered = False

    def _inputs(self) -> None:
        _need(
            type(self.budgets) is AccountOperationBudgetOwner
            and self.budgets.runtime is self.runtime
            and self.budgets._clock is self._clock  # noqa: SLF001 -- Same-file captured budget owner.
        )
        _need(
            self.runtime.clock is self._clock
            and self.contexts.clock is self._clock
            and self.runtime.journal is self._journal
            and self.contexts.journal is self._journal
            and self.runtime._installation_owner is self._installation  # noqa: SLF001 -- Exact captured native factory owner.
        )

    def _entries(self) -> tuple[JournalEntry, ...]:
        self._inputs()
        _need(type(self.runtime.journal) is BrainJournal)
        return tuple(
            read_entry(entry.line()) for entry in BrainJournal.replay(self.runtime.journal)
        )

    def _record(
        self,
        pending: _PendingOperation,
        stage: str,
        *,
        result: AccountOperationResultV1 | None = None,
        reason: str | None = None,
    ) -> JournalEntry:
        self._inputs()
        record = AccountOperationRecordV1.model_validate(
            {
                "at_utc_ns": self._clock.now_utc_ns(),
                "stage": stage,
                "provider_id": pending.action.provider_id,
                "account_id": pending.action.account_id,
                "purpose": pending.context["purpose"],
                "request_id": pending.action.request_id,
                "operation_id": pending.context["operation_id"],
                "admin_record_hash": pending.admin.record_hash,
                "account_add_record_hash": pending.account_add_record_hash,
                "previous_operation_record_hash": pending.last.record_hash,
                "context_sha256": None
                if pending.request is None
                else pending.request.context_sha256,
                "start_nonce": pending.session.hello.start_nonce,
                "budget_policy_sha256": pending.context["budget_policy_sha256"],
                "installation_sha256": pending.context["installation_sha256"],
                "reason": reason,
                "context_retirement": "UNCONFIRMED" if stage == "REVOKED" else None,
                "request": pending.request,
                "result": result,
            },
            strict=True,
        )
        entry = self._journal.append(record)
        pending.last = entry
        return entry

    @staticmethod
    def clean_terminal(result: AccountOperationResultV1) -> bool:
        """Closed lifecycle relation, never a caller-provided cleanup boolean."""
        positive = (
            result.disposition in {"COMPLETED", "CANCELLED"}
            and result.cleanup == "COMPLETE"
            and result.effect == ("REMOVED" if result.purpose == "REMOVE" else "SIGNED_OUT")
        )
        if positive:
            try:
                # CANCELLED preserves physical history without weakening the existing
                # full positive-evidence relation or turning it into APPLIED.
                AccountOperationResultV1.model_validate(
                    {
                        **result.model_dump(mode="python"),
                        "disposition": "COMPLETED",
                        "reason": None,
                    },
                    strict=True,
                )
            except ValueError:
                return False
            if result.phases[0].terminal.wait_status != 0:
                return False
        not_started = (
            result.disposition in {"REFUSED", "CANCELLED"}
            and result.effect == "NONE_PROVEN"
            and result.cleanup == "NOT_STARTED"
            and result.root_claim_id is None
            and result.root_claim_sha256 is None
            and not result.phases
            and result.home_outcome == "UNCHANGED"
            and (result.disposition != "CANCELLED" or result.reason == "CANCELLED")
        )
        return positive or not_started

    def check_provider_idle(self, provider: ProviderId) -> None:
        self._inputs()
        _need(not self._closed)
        if not self._recovered or any(
            p.action.provider_id is provider for p in self._pending.values()
        ):
            raise AccountOperationHeldError
        latest: dict[str, AccountOperationRecordV1] = {}
        for entry in self._entries():
            if isinstance(entry.record, AccountOperationRecordV1):
                latest[entry.record.operation_id] = entry.record
        for record in latest.values():
            if record.provider_id is provider:
                _need(record.stage == "TERMINAL" and record.result is not None)
                if record.result is None or record.request is None:
                    raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
                _need(self.clean_terminal(record.result))
                self._closed_terminal(record.request)

    def _retire_native(self, pending: _PendingOperation) -> None:
        if pending.request is not None:
            self.contexts.retire_operation(pending.request, expected=pending.witness)
            self.contexts.check_operation_retired(pending.request)
        pending.native_retired = True

    def _closed_terminal(self, request: AccountOperationRequestV1) -> JournalEntry:
        """Full native journal lineage + current absence; no mutable newer graph touched."""
        entries = self._entries()
        related = [
            entry
            for entry in entries
            if isinstance(entry.record, AccountOperationRecordV1)
            and entry.record.operation_id == request.operation_id
        ]
        stages = [cast("AccountOperationRecordV1", e.record).stage for e in related]
        _need(
            stages
            in (
                ["INTENT", "PUBLISHED", "DISPATCH_CLAIMED", "TERMINAL"],
                ["INTENT", "PUBLISHED", "DISPATCH_CLAIMED", "REVOKED", "TERMINAL"],
            )
        )
        for previous, current in itertools.pairwise(related):
            _need(
                cast("AccountOperationRecordV1", current.record).previous_operation_record_hash
                == previous.record_hash
            )
        _need(
            related[0].record_hash == request.intent_record_hash
            and related[1].record_hash == request.publication_record_hash
        )
        for entry in related:
            record = cast("AccountOperationRecordV1", entry.record)
            _need(
                all(
                    getattr(record, key) == getattr(request, key)
                    for key in (
                        "provider_id",
                        "account_id",
                        "purpose",
                        "request_id",
                        "operation_id",
                        "admin_record_hash",
                    )
                )
            )
            _need(record.stage == "INTENT" or record.start_nonce == request.start_nonce)
        publication = cast("AccountOperationRecordV1", related[1].record)
        _need(publication.context_sha256 == request.context_sha256)
        _need(
            all(
                cast("AccountOperationRecordV1", entry.record).context_sha256
                == request.context_sha256
                for entry in related[1:]
            )
        )
        _need(
            all(
                (
                    cast("AccountOperationRecordV1", entry.record).budget_policy_sha256,
                    cast("AccountOperationRecordV1", entry.record).installation_sha256,
                )
                == (publication.budget_policy_sha256, publication.installation_sha256)
                for entry in related[1:]
            )
        )
        claim = cast("AccountOperationRecordV1", related[2].record)
        terminal = cast("AccountOperationRecordV1", related[-1].record)
        _need(
            claim.request == request and terminal.request == request and terminal.result is not None
        )
        if terminal.result is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        _need(
            self.clean_terminal(terminal.result)
            and terminal.result.core_dispatch_claim_sha256 == related[2].record_hash
        )
        _need(
            all(
                getattr(terminal.result, key) == getattr(request, key)
                for key in AccountOperationRequestV1.model_fields
                if key
                not in {
                    "action",
                    "account_operation_version",
                    "boot_id",
                    "time_namespace",
                    "issued_mono_ns",
                    "expires_mono_ns",
                }
            )
        )
        ancestor = next(
            (entry for entry in entries if entry.record_hash == request.admin_record_hash), None
        )
        _need(
            ancestor is not None
            and type(ancestor.record) is BrainAdminRecord
            and cast("object", ancestor.record.actor) == "HUMAN"
            and ancestor.record.provider_id is request.provider_id
            and ancestor.record.account_id == request.account_id
            and ancestor.record.verb
            is (
                AdminVerb.ACCOUNT_REMOVE
                if request.purpose == "REMOVE"
                else AdminVerb.ACCOUNT_SIGNOUT
            )
        )
        _need(ancestor is not None and entries.index(ancestor) < entries.index(related[0]))
        first = cast("AccountOperationRecordV1", related[0].record)
        _need(
            all(
                cast("AccountOperationRecordV1", e.record).account_add_record_hash
                == first.account_add_record_hash
                for e in related
            )
        )
        addition = next(
            (entry for entry in entries if entry.record_hash == first.account_add_record_hash), None
        )
        _need(
            addition is not None
            and isinstance(addition.record, (BrainAdminRecord, BrainAdminRecordV2))
            and addition.record.verb is AdminVerb.ACCOUNT_ADD
            and addition.record.provider_id is request.provider_id
            and addition.record.account_id == request.account_id
        )
        _need(
            addition is not None
            and ancestor is not None
            and entries.index(addition) < entries.index(ancestor)
        )
        _need(
            request.operation_id
            == canonical_sha256(
                {
                    "format": "brain.account-operation.id.v1",
                    "purpose": request.purpose,
                    "provider_id": request.provider_id.value,
                    "account_id": request.account_id,
                    "request_id": request.request_id,
                    "admin_record_hash": request.admin_record_hash,
                    "account_add_record_hash": first.account_add_record_hash,
                }
            )
        )
        self.contexts.check_operation_retired(request)
        return related[-1]

    def _lookup_check(self, started: int, deadline: int) -> Callable[[], None]:
        last = started

        def check() -> None:
            nonlocal last
            self._inputs()
            _need(not self._closed and self._recovered)
            now = self._clock.monotonic_ns()
            _need(type(now) is int and last <= now < deadline)
            last = now

        check()
        return check

    def _lookup_budget(self) -> tuple[Callable[[], None], int, int]:
        """One actual Core frame budget; no per-stage renewal or effect expiry reuse."""
        self._inputs()
        frame_ms = self.runtime.settings.frame_timeout_ms
        started = self._clock.monotonic_ns()
        _need(type(frame_ms) is int and frame_ms > 0 and type(started) is int and started >= 0)
        deadline = started + frame_ms * 1_000_000
        return self._lookup_check(started, deadline), started, deadline

    @contextmanager
    def _lookup_entry(self, provider: ProviderId) -> Iterator[tuple[Callable[[], None], int, int]]:
        check, started, deadline = self._lookup_budget()
        before = self._lookups.get(provider)
        try:
            yield check, started, deadline
            check()
        except BaseException:
            current = self._lookups.get(provider)
            if current is not None and current is not before:
                del self._lookups[provider]
                self.runtime._discard_lookup_control(current[0], current[1])  # noqa: SLF001 -- Exact newly queued metadata only.
            raise

    @staticmethod
    def _lookup_rows(
        entries: Iterable[JournalEntry], check: Callable[[], None]
    ) -> Iterator[JournalEntry]:
        for entry in entries:
            check()
            yield entry
            check()

    def _lookup_entries(self, check: Callable[[], None]) -> tuple[JournalEntry, ...]:
        # replay() snapshots already recovered native objects; it does no read/decode.
        # Never use eager _entries()/verify_chain() before the budgeted parse frontier.
        check()
        snapshot = BrainJournal.replay(self._journal)
        check()
        expected = GENESIS_HASH
        entries: list[JournalEntry] = []
        for position, source in enumerate(self._lookup_rows(snapshot, check)):
            raw = source.line()
            check()
            entry = read_entry(raw, position=position)
            check()
            _need(entry.prev_hash == expected)
            entries.append(entry)
            expected = entry.record_hash
            check()
        _need(self._journal.tip == expected)
        check()
        return tuple(entries)

    def _lookup_human_anchors(
        self,
        entries: tuple[JournalEntry, ...],
        related: list[JournalEntry],
        request: AccountOperationRequestV1,
        check: Callable[[], None],
    ) -> None:
        """Budgeted original HUMAN/addition identity, not current account permission."""
        positions = {
            entry.record_hash: index
            for index, entry in enumerate(self._lookup_rows(entries, check))
        }
        ancestor = next(
            (
                entry
                for entry in self._lookup_rows(entries, check)
                if entry.record_hash == request.admin_record_hash
            ),
            None,
        )
        _need(
            ancestor is not None
            and type(ancestor.record) is BrainAdminRecord
            and cast("object", ancestor.record.actor) == "HUMAN"
            and ancestor.record.provider_id is request.provider_id
            and ancestor.record.account_id == request.account_id
            and ancestor.record.verb
            is (
                AdminVerb.ACCOUNT_REMOVE
                if request.purpose == "REMOVE"
                else AdminVerb.ACCOUNT_SIGNOUT
            )
        )
        _need(
            ancestor is not None
            and positions[ancestor.record_hash] < positions[related[0].record_hash]
        )
        first = cast("AccountOperationRecordV1", related[0].record)
        _need(
            all(
                cast("AccountOperationRecordV1", e.record).account_add_record_hash
                == first.account_add_record_hash
                for e in self._lookup_rows(related, check)
            )
        )
        addition = next(
            (
                entry
                for entry in self._lookup_rows(entries, check)
                if entry.record_hash == first.account_add_record_hash
            ),
            None,
        )
        _need(
            addition is not None
            and isinstance(addition.record, (BrainAdminRecord, BrainAdminRecordV2))
            and addition.record.verb is AdminVerb.ACCOUNT_ADD
            and addition.record.provider_id is request.provider_id
            and addition.record.account_id == request.account_id
        )
        _need(
            addition is not None
            and ancestor is not None
            and positions[addition.record_hash] < positions[ancestor.record_hash]
        )
        _need(
            request.operation_id
            == canonical_sha256(
                {
                    "format": "brain.account-operation.id.v1",
                    "purpose": request.purpose,
                    "provider_id": request.provider_id.value,
                    "account_id": request.account_id,
                    "request_id": request.request_id,
                    "admin_record_hash": request.admin_record_hash,
                    "account_add_record_hash": first.account_add_record_hash,
                }
            )
        )

    def _lookup_history(
        self,
        operation_id: str,
        check: Callable[[], None],
        entries: tuple[JournalEntry, ...] | None = None,
    ) -> tuple[AccountOperationRequestV1, JournalEntry, JournalEntry]:
        """Reconstruct historical identity from this journal, never a caller pending DTO."""
        _need(not self._closed and self._recovered)
        check()
        entries = self._lookup_entries(check) if entries is None else entries
        related = [
            entry
            for entry in self._lookup_rows(entries, check)
            if isinstance(entry.record, AccountOperationRecordV1)
            and entry.record.operation_id == operation_id
        ]
        minimum_records = 4
        _need(len(related) >= minimum_records)
        claim_record = cast("AccountOperationRecordV1", related[2].record)
        _need(claim_record.stage == "DISPATCH_CLAIMED" and claim_record.request is not None)
        if claim_record.request is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        request = AccountOperationRequestV1.model_validate_json(
            canonical_bytes(claim_record.request.model_dump(mode="json"))
        )
        check()
        stages = [
            cast("AccountOperationRecordV1", e.record).stage
            for e in self._lookup_rows(related, check)
        ]
        _need(stages[:3] == ["INTENT", "PUBLISHED", "DISPATCH_CLAIMED"])
        tail = stages[3:]
        if tail and tail[0] == "REVOKED":
            tail = tail[1:]
        _need(tail == ["TERMINAL"] or (bool(tail) and all(x == "UNKNOWN" for x in tail)))
        _need(
            all(
                cast("AccountOperationRecordV1", entry.record).result is None
                for entry in self._lookup_rows(related[3:-1], check)
            )
        )
        for previous, current in itertools.pairwise(self._lookup_rows(related, check)):
            _need(
                cast("AccountOperationRecordV1", current.record).previous_operation_record_hash
                == previous.record_hash
            )
        _need(
            related[0].record_hash == request.intent_record_hash
            and related[1].record_hash == request.publication_record_hash
        )
        for entry in self._lookup_rows(related, check):
            record = cast("AccountOperationRecordV1", entry.record)
            _need(
                all(
                    getattr(record, key) == getattr(request, key)
                    for key in (
                        "provider_id",
                        "account_id",
                        "purpose",
                        "request_id",
                        "operation_id",
                        "admin_record_hash",
                    )
                )
            )
            _need(record.stage == "INTENT" or record.start_nonce == request.start_nonce)
        publication = cast("AccountOperationRecordV1", related[1].record)
        _need(publication.context_sha256 == request.context_sha256)
        _need(
            all(
                cast("AccountOperationRecordV1", entry.record).context_sha256
                == request.context_sha256
                for entry in self._lookup_rows(related[1:], check)
            )
        )
        _need(
            all(
                (
                    cast("AccountOperationRecordV1", entry.record).budget_policy_sha256,
                    cast("AccountOperationRecordV1", entry.record).installation_sha256,
                )
                == (publication.budget_policy_sha256, publication.installation_sha256)
                for entry in self._lookup_rows(related[1:], check)
            )
        )
        claim = cast("AccountOperationRecordV1", related[2].record)
        terminal = cast("AccountOperationRecordV1", related[-1].record)
        _need(claim.request == request and terminal.request == request)
        if terminal.result is not None:
            _need(terminal.result.core_dispatch_claim_sha256 == related[2].record_hash)
            for key in (
                "provider_id",
                "account_id",
                "purpose",
                "request_id",
                "operation_id",
                "admin_record_hash",
                "intent_record_hash",
                "publication_record_hash",
                "context_sha256",
                "start_nonce",
            ):
                _need(getattr(terminal.result, key) == getattr(request, key))
        _need(terminal.stage != "TERMINAL" or terminal.result is not None)
        self._lookup_human_anchors(entries, related, request, check)
        for entry in self._lookup_rows(related[2:], check):
            row = cast("AccountOperationRecordV1", entry.record)
            _need(row.request == request)
            if row.result is not None:
                _need(row.result.core_dispatch_claim_sha256 == related[2].record_hash)
                for key in (
                    "provider_id",
                    "account_id",
                    "purpose",
                    "request_id",
                    "operation_id",
                    "admin_record_hash",
                    "intent_record_hash",
                    "publication_record_hash",
                    "context_sha256",
                    "start_nonce",
                ):
                    _need(getattr(row.result, key) == getattr(request, key))
        check()
        self.contexts.check_operation_retired(request)
        check()
        _need(bool(entries) and self._journal.tip == entries[-1].record_hash)
        check()
        return request, related[2], related[-1]

    def preflight(self, action: AdminActionV2) -> None:
        """Pure admission before HUMAN metadata effect; repeat mutable fences afterward."""
        self._inputs()
        _need(not self._closed and self._recovered)
        _need(action.account_id is not None)
        purpose = "REMOVE" if action.verb is AdminVerb.ACCOUNT_REMOVE else "LOGOUT"
        _need(action.verb in {AdminVerb.ACCOUNT_SIGNOUT, AdminVerb.ACCOUNT_REMOVE})
        self.check_provider_idle(action.provider_id)
        self.runtime.runner_session(action.provider_id)
        _need(self._installation is not None)
        if self._installation is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        self._installation.check(action.provider_id)
        self.budgets.current(action.provider_id, purpose)
        self.contexts.read_operation_current(action.provider_id, cast("str", action.account_id))
        latest: dict[str, AccountOperationRecordV1] = {}
        for entry in self._entries():
            if isinstance(entry.record, AccountOperationRecordV1):
                latest[entry.record.operation_id] = entry.record
        _need(
            not any(
                row.provider_id is action.provider_id and row.stage != "TERMINAL"
                for row in latest.values()
            )
        )

    def history(self, operation_id: str, nonce: str) -> AccountOperationHistoryV1:
        check, _started, _deadline = self._lookup_budget()
        request, claim, last = self._lookup_history(operation_id, check)
        record = cast("AccountOperationRecordV1", last.record)
        reply = AccountOperationHistoryV1(
            format="brain.account-operation.history.reply.v1",
            nonce=nonce,
            operation_id=request.operation_id,
            request=request,
            request_sha256=canonical_sha256(request.model_dump(mode="json")),
            core_dispatch_claim_sha256=claim.record_hash,
            record_hash=last.record_hash,
            stage=cast("Literal['UNKNOWN', 'TERMINAL']", record.stage),
            result=record.result,
            result_sha256=None
            if record.result is None
            else canonical_sha256(record.result.model_dump(mode="json")),
        )
        check()
        return reply

    def complete_lookup(
        self, peer: socket.socket, value: AccountOperationLookupCompleteV1, nonce: str
    ) -> AccountOperationLookupAckV1:
        check, _started, _deadline = self._lookup_budget()
        # Only the endpoint's actual UID1120 socket may submit native Root metadata.
        _need(type(peer) is socket.socket and peer.family == socket.AF_UNIX)
        _need(peer.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM)
        native = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _need(struct.unpack("3i", native)[1] == _ATTESTD_UID)
        value = AccountOperationLookupCompleteV1.model_validate_json(
            canonical_bytes(value.model_dump(mode="json"))
        )
        check()
        _need(value.nonce == nonce)
        request, claim, last = self._lookup_history(value.request.operation_id, check)
        _need(request == value.request and claim.record_hash == value.core_dispatch_claim_sha256)
        record = cast("AccountOperationRecordV1", last.record)
        _need(record.stage == "UNKNOWN")
        retained = last.record_hash != value.expected_record_hash
        if retained:
            _need(
                record.previous_operation_record_hash == value.expected_record_hash
                and record.result == value.result
            )
            previous = value.expected_record_hash
        else:
            _need(record.result is None)
            previous = last.record_hash
        # Re-read the whole prefix/native absence immediately before the synchronous append.
        fresh_request, fresh_claim, fresh = self._lookup_history(request.operation_id, check)
        _need(
            (fresh_request, fresh_claim.record_hash, fresh.record_hash)
            == (request, claim.record_hash, last.record_hash)
        )
        _need(
            peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")) == native
        )
        check()
        if not retained:
            last = self._journal.append(
                AccountOperationRecordV1.model_validate(
                    {
                        **record.body(),
                        "at_utc_ns": self._clock.now_utc_ns(),
                        "previous_operation_record_hash": previous,
                        "result": value.result,
                    },
                    strict=True,
                )
            )
        check()
        reply = AccountOperationLookupAckV1(
            format="brain.account-operation.lookup-complete.reply.v1",
            nonce=nonce,
            operation_id=request.operation_id,
            request_sha256=canonical_sha256(request.model_dump(mode="json")),
            core_dispatch_claim_sha256=claim.record_hash,
            root_claim_sha256=value.root_claim_sha256,
            root_terminal_sha256=value.root_terminal_sha256,
            result_sha256=canonical_sha256(value.result.model_dump(mode="json")),
            previous_record_hash=previous,
            record_hash=last.record_hash,
            stage="UNKNOWN",
            state="RETAINED_IDENTICAL" if retained else "COMMITTED",
        )
        check()
        return reply

    def _retained_human_identity(
        self,
        entries: tuple[JournalEntry, ...],
        records: list[JournalEntry],
        check: Callable[[], None],
    ) -> None:
        first = cast("AccountOperationRecordV1", records[0].record)
        by_hash = {
            entry.record_hash: (index, entry)
            for index, entry in enumerate(self._lookup_rows(entries, check))
        }
        human = by_hash.get(first.admin_record_hash)
        addition = by_hash.get(first.account_add_record_hash)
        intent = by_hash.get(records[0].record_hash)
        _need(human is not None and addition is not None and intent is not None)
        if human is None or addition is None or intent is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        _need(type(human[1].record) is BrainAdminRecord)
        _need(isinstance(addition[1].record, (BrainAdminRecord, BrainAdminRecordV2)))
        h = cast("BrainAdminRecord", human[1].record)
        add = cast("BrainAdminRecord | BrainAdminRecordV2", addition[1].record)
        _need(h.actor == "HUMAN")
        _need(addition[0] < human[0] < intent[0])
        _need((h.provider_id, h.account_id) == (first.provider_id, first.account_id))
        _need(
            h.verb
            is (
                AdminVerb.ACCOUNT_REMOVE if first.purpose == "REMOVE" else AdminVerb.ACCOUNT_SIGNOUT
            )
        )
        _need(add.verb is AdminVerb.ACCOUNT_ADD)
        _need((add.provider_id, add.account_id) == (first.provider_id, first.account_id))
        _need(
            first.operation_id
            == canonical_sha256(
                {
                    "format": "brain.account-operation.id.v1",
                    "purpose": first.purpose,
                    "provider_id": first.provider_id.value,
                    "account_id": first.account_id,
                    "request_id": first.request_id,
                    "admin_record_hash": first.admin_record_hash,
                    "account_add_record_hash": first.account_add_record_hash,
                }
            )
        )
        check()

    @staticmethod
    def _retained_request_binding(
        row: AccountOperationRecordV1,
        publication: JournalEntry | None,
        intent: JournalEntry,
        previous_request: AccountOperationRequestV1 | None,
    ) -> AccountOperationRequestV1 | None:
        if row.request is None:
            return previous_request
        _need(publication is not None)
        if publication is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        pub = cast("AccountOperationRecordV1", publication.record)
        request = row.request
        _need(request.intent_record_hash == intent.record_hash)
        _need(request.publication_record_hash == publication.record_hash)
        _need(
            (request.context_sha256, request.start_nonce) == (pub.context_sha256, pub.start_nonce)
        )
        _need(previous_request is None or previous_request == request)
        return request

    def _retained_semantic_prefix(
        self,
        entries: tuple[JournalEntry, ...],
        records: list[JournalEntry],
        check: Callable[[], None],
    ) -> bool:
        first = cast("AccountOperationRecordV1", records[0].record)
        _need(first.stage == "INTENT")
        actual = [
            entry
            for entry in self._lookup_rows(entries, check)
            if isinstance(entry.record, AccountOperationRecordV1)
            and entry.record.operation_id == first.operation_id
        ]
        _need(actual == records)
        self._retained_human_identity(entries, records, check)
        allowed = {
            "INTENT": {"PUBLISHED", "REVOKED", "UNKNOWN"},
            "PUBLISHED": {"DISPATCH_CLAIMED", "REVOKED", "UNKNOWN"},
            "DISPATCH_CLAIMED": {"REVOKED", "TERMINAL", "UNKNOWN"},
            "REVOKED": {"TERMINAL", "UNKNOWN"},
            "UNKNOWN": {"UNKNOWN"},
            "TERMINAL": set(),
        }
        publication: JournalEntry | None = None
        request: AccountOperationRequestV1 | None = None
        claimed = False
        previous: JournalEntry | None = None
        for entry in self._lookup_rows(records, check):
            row = cast("AccountOperationRecordV1", entry.record)
            for key in (
                "provider_id",
                "account_id",
                "purpose",
                "request_id",
                "operation_id",
                "admin_record_hash",
                "account_add_record_hash",
            ):
                _need(getattr(row, key) == getattr(first, key))
            if previous is not None:
                prior = cast("AccountOperationRecordV1", previous.record)
                _need(row.previous_operation_record_hash == previous.record_hash)
                _need(row.stage in allowed[prior.stage] and prior.result is None)
            if row.stage == "PUBLISHED":
                publication = entry
                _need(row.budget_policy_sha256 is not None and row.installation_sha256 is not None)
            if publication is not None:
                pub = cast("AccountOperationRecordV1", publication.record)
                for key in (
                    "context_sha256",
                    "start_nonce",
                    "budget_policy_sha256",
                    "installation_sha256",
                ):
                    _need(getattr(row, key) == getattr(pub, key))
            else:
                _need(row.context_sha256 is None and row.request is None)
            request = self._retained_request_binding(row, publication, records[0], request)
            if row.stage == "DISPATCH_CLAIMED":
                _need(publication is not None and request is not None)
                claimed = True
            if row.result is not None or row.stage == "TERMINAL":
                _need(claimed and request is not None)
            previous = entry
        latest = cast("AccountOperationRecordV1", records[-1].record)
        if claimed and latest.stage in {"UNKNOWN", "TERMINAL"}:
            _request, _claim, last = self._lookup_history(first.operation_id, check, entries)
            _need(last == records[-1])
            if latest.stage == "TERMINAL":
                _need(latest.result is not None and self.clean_terminal(latest.result))
        check()
        return claimed

    def _retained_lookup_action(
        self,
        action: AdminActionV2,
        *,
        check: Callable[[], None],
        started: int,
        deadline: int,
    ) -> tuple[JournalEntry, bool] | None:
        """One budgeted HUMAN replay; absence is never inferred from a partial prefix."""
        _need(type(action) is AdminActionV2)
        action = AdminActionV2.model_validate_json(canonical_bytes(action.model_dump(mode="json")))
        check()
        entries = self._lookup_entries(check)
        records = [
            entry
            for entry in self._lookup_rows(entries, check)
            if isinstance(entry.record, AccountOperationRecordV1)
            and entry.record.request_id == action.request_id
        ]
        check()
        if not records:
            return None
        first = cast("AccountOperationRecordV1", records[0].record)
        ancestor = next(
            (
                entry
                for entry in self._lookup_rows(entries, check)
                if entry.record_hash == first.admin_record_hash
            ),
            None,
        )
        _need(ancestor is not None and type(ancestor.record) is BrainAdminRecord)
        if ancestor is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        _need(cast("BrainAdminRecord", ancestor.record).actor == "HUMAN")
        _need(
            all(
                getattr(ancestor.record, key) == getattr(action, key)
                for key in ("verb", "provider_id", "account_id", "device_id")
            )
        )
        _need(action.verb in {AdminVerb.ACCOUNT_SIGNOUT, AdminVerb.ACCOUNT_REMOVE})
        _need(
            all(
                cast("AccountOperationRecordV1", entry.record).operation_id == first.operation_id
                for entry in self._lookup_rows(records, check)
            )
        )
        claimed = self._retained_semantic_prefix(entries, records, check)
        latest = cast("AccountOperationRecordV1", records[-1].record)
        if claimed and latest.stage == "UNKNOWN" and latest.result is None:
            self._schedule_lookup(action, entries, check, started, deadline)
        applied = (
            latest.stage == "TERMINAL"
            and latest.result is not None
            and latest.result.disposition == "COMPLETED"
        )
        check()
        return records[-1], applied

    def request_lookup(self, action: AdminActionV2) -> None:
        """Explicit metadata-only request; no per-stage budget or queued abort escape."""
        _need(type(action) is AdminActionV2)
        with self._lookup_entry(action.provider_id) as (check, started, deadline):
            entries = self._lookup_entries(check)
            self._schedule_lookup(action, entries, check, started, deadline)
            check()

    def _schedule_lookup(
        self,
        action: AdminActionV2,
        entries: tuple[JournalEntry, ...],
        check: Callable[[], None],
        started: int,
        deadline: int,
    ) -> None:
        _need(type(action) is AdminActionV2)
        action = AdminActionV2.model_validate_json(canonical_bytes(action.model_dump(mode="json")))
        check()
        related = [
            entry
            for entry in self._lookup_rows(entries, check)
            if isinstance(entry.record, AccountOperationRecordV1)
            and entry.record.request_id == action.request_id
        ]
        _need(bool(related))
        record = cast("AccountOperationRecordV1", related[-1].record)
        _need(
            all(
                cast("AccountOperationRecordV1", entry.record).operation_id == record.operation_id
                for entry in self._lookup_rows(related, check)
            )
        )
        request, _claim, last = self._lookup_history(record.operation_id, check, entries)
        _need(record.stage == "UNKNOWN" and record.result is None and last == related[-1])
        ancestor = next(
            (
                entry
                for entry in self._lookup_rows(entries, check)
                if entry.record_hash == request.admin_record_hash
            ),
            None,
        )
        _need(ancestor is not None and type(ancestor.record) is BrainAdminRecord)
        if ancestor is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        _need(
            all(
                getattr(ancestor.record, key) == getattr(action, key)
                for key in ("verb", "provider_id", "account_id", "device_id")
            )
        )
        session = self.runtime.runner_session(request.provider_id)
        _need(session.provider_id is request.provider_id)
        now = self._clock.monotonic_ns()
        _need(
            not any(
                queued.provider_id is session.provider_id
                and type(frame.body) is AccountOperationLookupControlV1
                for queued, frame in self.runtime._outbox  # noqa: SLF001 -- Same Core owned relay.
            )
        )
        old = self._lookups.get(session.provider_id)
        if old is not None:
            _need(now >= old[2] and now >= old[3])
            del self._lookups[session.provider_id]
        control = AccountOperationLookupControlV1(
            account_operation_version=1,
            action="LOOKUP",
            operation_id=record.operation_id,
            provider_id=session.provider_id,
            account_id=request.account_id,
            session_start_nonce=session.hello.start_nonce,
            lookup_nonce=secrets.token_hex(16),
        )
        self._lookups[session.provider_id] = (session, control, started, deadline)
        try:
            check()
            self.runtime._relay(session, LinkFrame(LinkVerb.SIGNOUT, control))  # noqa: SLF001
            check()
        except BaseException:
            current = self._lookups.get(session.provider_id)
            if current is not None and current[1] is control:
                del self._lookups[session.provider_id]
            self.runtime._discard_lookup_control(session, control)  # noqa: SLF001 -- Exact metadata queue rollback, never physical C.
            raise

    def lookup_control_remaining(
        self, session: Session, control: AccountOperationLookupControlV1
    ) -> int:
        row = self._lookups.get(control.provider_id)
        if row is None or row[0] is not session or row[1] != control:
            return 0
        now = self._clock.monotonic_ns()
        _need(row[2] <= now)
        if now >= row[3]:
            del self._lookups[control.provider_id]
            return 0
        return row[3] - now

    def observe_lookup_report(
        self, session: Session, report: AccountOperationLookupReportV1
    ) -> None:
        _need(type(report) is AccountOperationLookupReportV1)
        report = AccountOperationLookupReportV1.model_validate_json(
            canonical_bytes(report.model_dump(mode="json"))
        )
        row = self._lookups.get(report.provider_id)
        if row is None:
            return  # Late/foreign metadata never tears down unrelated current work.
        owner, control, started, deadline = row
        if owner is not session or self.runtime.runner_session(report.provider_id) is not session:
            return
        if any(
            getattr(control, key) != getattr(report, key)
            for key in (
                "operation_id",
                "provider_id",
                "account_id",
                "session_start_nonce",
                "lookup_nonce",
            )
        ):
            return
        now = self._clock.monotonic_ns()
        _need(started <= now)  # Clock rollback is a real refusal, not a renewed deadline.
        if now >= deadline:
            del self._lookups[report.provider_id]
            return
        try:
            check = self._lookup_check(started, deadline)
            _request, _claim, last = self._lookup_history(report.operation_id, check)
            record = cast("AccountOperationRecordV1", last.record)
            result_hash = (
                None
                if record.result is None
                else canonical_sha256(record.result.model_dump(mode="json"))
            )
            check()
        except RuntimeRefusedError:
            # Expected metadata admission refusal gives no success or debt retirement;
            # keep unrelated RUN/session work intact. Unexpected errors still propagate.
            return
        if (record.stage, last.record_hash, result_hash) != (
            "UNKNOWN",
            report.record_hash,
            report.result_sha256,
        ):
            return
        # Only this metadata notification is retired. No physical/Core admission debt changes.
        del self._lookups[report.provider_id]

    def retained_action(self, action: AdminActionV2) -> tuple[JournalEntry, bool] | None:
        """An identical HUMAN request may read durable outcome, never reexecute it."""
        entries = self._entries()
        records = [
            entry
            for entry in entries
            if isinstance(entry.record, AccountOperationRecordV1)
            and entry.record.request_id == action.request_id
        ]
        if not records:
            return None
        first = cast("AccountOperationRecordV1", records[0].record)
        ancestor = next(
            (entry for entry in entries if entry.record_hash == first.admin_record_hash), None
        )
        _need(ancestor is not None and type(ancestor.record) is BrainAdminRecord)
        if ancestor is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        _need(
            all(
                getattr(ancestor.record, key) == getattr(action, key)
                for key in (
                    "verb",
                    "provider_id",
                    "account_id",
                    "device_id",
                )
            )
        )
        _need(action.verb in {AdminVerb.ACCOUNT_SIGNOUT, AdminVerb.ACCOUNT_REMOVE})
        _need(
            all(
                cast("AccountOperationRecordV1", entry.record).operation_id == first.operation_id
                for entry in records
            )
        )
        latest = cast("AccountOperationRecordV1", records[-1].record)
        applied = (
            latest.stage == "TERMINAL"
            and latest.result is not None
            and latest.result.disposition == "COMPLETED"
        )
        return records[-1], applied

    def prepare(self, action: AdminActionV2, admin_entry: JournalEntry) -> PendingAccountOperation:  # noqa: PLR0915 -- One ordered native HUMAN admission and context capture.
        _need(not self._closed and self._recovered and type(action) is AdminActionV2)
        action = AdminActionV2.model_validate(action.model_dump(mode="python"), strict=True)
        entries = self._entries()
        _need(bool(entries) and type(admin_entry) is JournalEntry and entries[-1] == admin_entry)
        record = admin_entry.record
        _need(type(record) is BrainAdminRecord and record.actor == "HUMAN")
        _need(action.verb in {AdminVerb.ACCOUNT_SIGNOUT, AdminVerb.ACCOUNT_REMOVE})
        _need(
            all(
                getattr(record, key) == getattr(action, key)
                for key in (
                    "verb",
                    "provider_id",
                    "account_id",
                    "device_id",
                )
            )
        )
        provider, account = action.provider_id, action.account_id
        _need(account is not None)
        purpose = "REMOVE" if action.verb is AdminVerb.ACCOUNT_REMOVE else "LOGOUT"
        self.check_provider_idle(provider)
        prefix = AccountBook(entries[:-1])
        row = prefix.account(provider, cast("str", account))
        _need(row is not None)
        if row is not None and row.removed_utc_ns is not None:
            _need(
                purpose == "REMOVE"
                and prefix.remove_retry_completion(provider, cast("str", account)) is not None
            )
        if row is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        now_utc = self._clock.now_utc_ns()
        if purpose == "REMOVE":
            _need(
                all(
                    item is None or item.account_id != account
                    for item in (
                        prefix.current(provider, now_utc),
                        prefix.waiting(provider, now_utc),
                    )
                )
            )
        latest: dict[str, AccountOperationRecordV1] = {}
        for entry in entries:
            if isinstance(entry.record, AccountOperationRecordV1):
                latest[entry.record.operation_id] = entry.record
        _need(
            not any(
                item.provider_id is provider and item.stage != "TERMINAL"
                for item in latest.values()
            )
        )
        _need(not any(p.action.provider_id is provider for p in self._pending.values()))
        operation = canonical_sha256(
            {
                "format": "brain.account-operation.id.v1",
                "purpose": purpose,
                "provider_id": provider.value,
                "account_id": account,
                "request_id": action.request_id,
                "admin_record_hash": admin_entry.record_hash,
                "account_add_record_hash": row.added_hash,
            }
        )
        _need(
            not any(
                isinstance(entry.record, AccountOperationRecordV1)
                and entry.record.operation_id == operation
                for entry in entries
            )
        )
        intent = self._journal.append(
            AccountOperationRecordV1.model_validate(
                {
                    "at_utc_ns": self._clock.now_utc_ns(),
                    "stage": "INTENT",
                    "provider_id": provider,
                    "account_id": account,
                    "purpose": purpose,
                    "request_id": action.request_id,
                    "operation_id": operation,
                    "admin_record_hash": admin_entry.record_hash,
                    "account_add_record_hash": row.added_hash,
                    "previous_operation_record_hash": None,
                    "context_sha256": None,
                    "start_nonce": None,
                    "request": None,
                    "result": None,
                },
                strict=True,
            )
        )
        try:
            # Validate the HUMAN tip and retain INTENT before cleanup can append
            # state. The new operation is not pending while old work is retired.
            self.runtime.revoke_account_controls(provider, cast("str", account))
            previous_witness = self.contexts.read_operation_current(provider, cast("str", account))
            if previous_witness is not None:
                previous = cast("dict[str, object]", loads_strict(previous_witness))
                _need(previous.get("stage") == "TERMINAL")
                prior_request = cast("dict[str, object]", previous["request"])
                prior = [
                    entry
                    for entry in entries
                    if isinstance(entry.record, AccountOperationRecordV1)
                    and entry.record.operation_id == prior_request.get("operation_id")
                ]
                _need(
                    bool(prior)
                    and cast("AccountOperationRecordV1", prior[-1].record).stage == "TERMINAL"
                )
                prior_result = cast("AccountOperationRecordV1", prior[-1].record).result
                _need(prior_result is not None)
                if prior_result is None:
                    raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
                _need(prior_result.cleanup in {"COMPLETE", "NOT_STARTED"})
            session = self.runtime.runner_session(provider)
            installation = self.runtime._installation_owner  # noqa: SLF001 -- Actual production-bound native owner.
            _need(installation is not None)
            if installation is None:
                raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
            installation.check(provider)
            policy = self.budgets.current(provider, purpose)
            native = cast("dict[str, object]", loads_strict(policy.installation.data))
            observation = next(
                row
                for row in cast("list[dict[str, object]]", native["observations"])
                if row["provider_id"] == provider.value
            )
            _need(
                (session.peer_uid, session.hello.cli_version, session.hello.tree_sha256)
                == (
                    observation["runner_uid"],
                    observation["cli_version"],
                    observation["tree_sha256"],
                )
            )
            body = cast(
                "dict[str, object]", cast("dict[str, object]", loads_strict(policy.data))["policy"]
            )
            budget = next(
                row
                for row in cast("list[dict[str, object]]", body["providers"])
                if row["provider_id"] == provider.value
            )
            issued = self._clock.monotonic_ns()
            expires = issued + cast("int", budget["account_operation_timeout_ms"]) * 1000000
            _need(0 <= issued < expires <= MAX_INT64)
            identity = self.contexts._measured()  # noqa: SLF001 -- Same native context owner.
            _need(
                (native["boot_id"], native["time_namespace"])
                == (identity.boot_id, identity.time_namespace)
            )
            context: dict[str, object] = {
                "format": "brain.account-operation.context.v1",
                "provider_id": provider.value,
                "account_id": account,
                "request_id": action.request_id,
                "purpose": purpose,
                "operation_id": operation,
                "admin_record_hash": admin_entry.record_hash,
                "intent_record_hash": intent.record_hash,
                "start_nonce": session.hello.start_nonce,
                "account_add_record_hash": row.added_hash,
                "human_device_id": action.device_id,
                "boot_id": identity.boot_id,
                "time_namespace": identity.time_namespace,
                "issued_mono_ns": issued,
                "expires_mono_ns": expires,
                "cli_version": session.hello.cli_version,
                "tree_sha256": session.hello.tree_sha256,
                "installation_sha256": hashlib.sha256(policy.installation.data).hexdigest(),
                "budget_policy_sha256": policy.policy_sha256,
            }
            pending = _PendingOperation(
                action,
                admin_entry,
                intent,
                row.added_hash,
                session,
                policy,
                context,
                issued,
                intent,
            )
            pending.witness = previous_witness
            self._pending[operation] = pending
            return PendingAccountOperation(operation)
        except (OSError, ValueError, RuntimeError):
            self._journal.append(
                AccountOperationRecordV1.model_validate(
                    {
                        **intent.record.body(),
                        "stage": "UNKNOWN",
                        "at_utc_ns": self._clock.now_utc_ns(),
                        "previous_operation_record_hash": intent.record_hash,
                    },
                    strict=True,
                )
            )
            raise

    def _fence(self, pending: _PendingOperation) -> None:
        self._inputs()
        _need(not self._closed and not pending.revoked and pending.completion is None)
        _need(self.runtime.runner_session(pending.action.provider_id) is pending.session)
        _need(pending.session.hello.start_nonce == pending.context["start_nonce"])
        installation = self.runtime._installation_owner  # noqa: SLF001
        _need(installation is not None)
        if installation is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        installation.check(pending.action.provider_id)
        now = self._clock.monotonic_ns()
        _need(pending.last_mono_ns <= now < cast("int", pending.context["expires_mono_ns"]))
        pending.last_mono_ns = now
        identity = self.contexts._measured()  # noqa: SLF001
        _need(
            (identity.boot_id, identity.time_namespace)
            == (pending.context["boot_id"], pending.context["time_namespace"])
        )
        fresh = self.budgets.current(
            pending.action.provider_id, cast("str", pending.context["purpose"])
        )
        _need(fresh.policy_sha256 == pending.policy.policy_sha256)
        observed = cast("dict[str, object]", loads_strict(fresh.installation.data))
        _need(
            (observed["boot_id"], observed["time_namespace"])
            == (pending.context["boot_id"], pending.context["time_namespace"])
        )
        entries = self._entries()
        _need(pending.admin in entries and pending.last in entries)
        index = entries.index(pending.admin)
        _need(
            not any(
                isinstance(entry.record, BrainAdminRecord)
                and entry.record.provider_id is pending.action.provider_id
                for entry in entries[index + 1 :]
            )
        )
        if pending.request is not None:
            self.contexts.check_operation_context(pending.context, pending.request.context_sha256)
            _need(
                self.contexts.read_operation_current(
                    pending.action.provider_id, cast("str", pending.action.account_id)
                )
                == pending.witness
            )
        final = self._clock.monotonic_ns()
        _need(pending.last_mono_ns <= final < cast("int", pending.context["expires_mono_ns"]))
        pending.last_mono_ns = final
        self._inputs()

    def _witness(self, pending: _PendingOperation, stage: str) -> None:
        _need(pending.request is not None)
        if pending.request is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        value = {
            "format": "brain.account-operation.current-witness.v1",
            "request": pending.request.model_dump(mode="json"),
            "account_add_record_hash": pending.account_add_record_hash,
            "context_sha256": pending.request.context_sha256,
            "publication_record_hash": pending.request.publication_record_hash,
            "core_dispatch_claim_sha256": None
            if pending.claim is None
            else pending.claim.record_hash,
            "stage": stage,
            **{
                key: pending.context[key]
                for key in (
                    "boot_id",
                    "time_namespace",
                    "issued_mono_ns",
                    "expires_mono_ns",
                    "budget_policy_sha256",
                    "installation_sha256",
                )
            },
        }
        pending.witness = self.contexts.publish_operation_current(value, expected=pending.witness)

    def publish(self, operation_id: str) -> AccountOperationRequestV1:
        pending = self._pending[operation_id]
        self._fence(pending)
        published = self.contexts.publish_account_operation_context(pending.context)
        _need(
            published.context_ref
            == f"operations/context.{pending.action.provider_id.value}.{operation_id}.json"
        )
        # No publication selfhash cycle: retain preceding context/nonce, append,
        # then construct the RUN from the actual returned publication hash.
        record = AccountOperationRecordV1.model_validate(
            {
                **pending.intent.record.body(),
                "stage": "PUBLISHED",
                "at_utc_ns": self._clock.now_utc_ns(),
                "previous_operation_record_hash": pending.intent.record_hash,
                "context_sha256": published.context_sha256,
                "start_nonce": pending.session.hello.start_nonce,
                "budget_policy_sha256": pending.context["budget_policy_sha256"],
                "installation_sha256": pending.context["installation_sha256"],
            },
            strict=True,
        )
        publication = self._journal.append(record)
        pending.last = publication
        pending.request = AccountOperationRequestV1.model_validate_json(
            canonical_bytes(
                {
                    **{
                        name: pending.context[name]
                        for name in (
                            "provider_id",
                            "account_id",
                            "request_id",
                            "purpose",
                            "operation_id",
                            "admin_record_hash",
                            "intent_record_hash",
                            "start_nonce",
                            "boot_id",
                            "time_namespace",
                            "issued_mono_ns",
                            "expires_mono_ns",
                        )
                    },
                    "account_operation_version": 1,
                    "action": "RUN",
                    "publication_record_hash": publication.record_hash,
                    "context_sha256": published.context_sha256,
                }
            )
        )
        self._witness(pending, "PUBLISHED")
        self._fence(pending)
        self.runtime._relay(pending.session, LinkFrame(LinkVerb.SIGNOUT, pending.request))  # noqa: SLF001
        return pending.request

    def _owned(self, request: AccountOperationRequestV1) -> _PendingOperation:
        request = AccountOperationRequestV1.model_validate(
            request.model_dump(mode="python"), strict=True
        )
        pending = self._pending.get(request.operation_id)
        _need(pending is not None and pending.request == request)
        if pending is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        self._fence(pending)
        return pending

    def current(self, request: AccountOperationRequestV1, nonce: str) -> AccountOperationCurrentV1:
        pending = self._owned(request)
        installation = cast("dict[str, object]", loads_strict(pending.policy.installation.data))
        return AccountOperationCurrentV1.model_validate(
            {
                "format": "brain.account-operation.current.reply.v1",
                "nonce": nonce,
                "request": request,
                "account_add_record_hash": pending.account_add_record_hash,
                **{
                    key: pending.context[key]
                    for key in (
                        "boot_id",
                        "time_namespace",
                        "issued_mono_ns",
                        "expires_mono_ns",
                        "cli_version",
                        "tree_sha256",
                        "installation_sha256",
                        "budget_policy_sha256",
                    )
                },
                "runner_uid": UID_OF[request.provider_id] + 30,
                "cli_uid": UID_OF[request.provider_id],
                "release": installation["release"],
                "stage": "PUBLISHED" if pending.claim is None else "DISPATCH_CLAIMED",
            },
            strict=True,
        )

    def claim(self, request: AccountOperationRequestV1, nonce: str) -> AccountOperationClaimV1:
        pending = self._owned(request)
        retained = pending.claim is not None
        if not retained:
            pending.claim = self._record(pending, "DISPATCH_CLAIMED")
            self._witness(pending, "DISPATCH_CLAIMED")
        self._fence(pending)
        if pending.claim is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        return AccountOperationClaimV1(
            format="brain.account-operation.claim.reply.v1",
            nonce=nonce,
            request=request,
            core_dispatch_claim_sha256=pending.claim.record_hash,
            current=self.current(request, nonce),
            claim_state="RETAINED_IDENTICAL" if retained else "FRESH",
        )

    def complete(
        self, peer: socket.socket, result: AccountOperationResultV1, nonce: str
    ) -> AccountOperationCompletionAckV1:
        # Only the real endpoint-owned native authenticated connection supplies this.
        _need(
            type(peer) is socket.socket
            and peer.family == socket.AF_UNIX
            and peer.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM
        )
        native = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _need(struct.unpack("3i", native)[1] == _ATTESTD_UID)
        result = AccountOperationResultV1.model_validate(
            result.model_dump(mode="python"), strict=True
        )
        pending = self._pending.get(result.operation_id)
        if pending is None:
            # Completed graph eviction never reissues execution. Only the exact
            # durable native-owned outcome may be returned as retained DATA.
            history = [
                entry
                for entry in self._entries()
                if isinstance(entry.record, AccountOperationRecordV1)
                and entry.record.operation_id == result.operation_id
            ]
            _need(bool(history))
            old_request = cast("AccountOperationRecordV1", history[-1].record).request
            _need(old_request is not None)
            if old_request is None:
                raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
            last = self._closed_terminal(old_request)
            record = cast("AccountOperationRecordV1", last.record)
            _need(record.stage in {"TERMINAL", "UNKNOWN"} and record.result == result)
            _need(
                peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
                == native
            )
            return AccountOperationCompletionAckV1(
                format="brain.account-operation.complete.reply.v1",
                nonce=nonce,
                operation_id=result.operation_id,
                result_sha256=canonical_sha256(result.model_dump(mode="json")),
                completion_record_hash=last.record_hash,
                state="UNKNOWN" if record.stage == "UNKNOWN" else "RETAINED_IDENTICAL",
            )
        _need(pending.request is not None and pending.claim is not None)
        if pending.request is None or pending.claim is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        _need(
            all(
                getattr(result, name) == getattr(pending.request, name)
                for name in AccountOperationRequestV1.model_fields
                if name
                not in {
                    "action",
                    "account_operation_version",
                    "boot_id",
                    "time_namespace",
                    "issued_mono_ns",
                    "expires_mono_ns",
                }
            )
        )
        _need(result.core_dispatch_claim_sha256 == pending.claim.record_hash)
        retained = pending.completion is not None
        if retained:
            _need(pending.completion_published)
            _need(
                pending.completion is not None
                and cast("AccountOperationRecordV1", pending.completion.record).result == result
            )
        else:
            # Current positive acceptance only while actual pending owner remains
            # eligible. Late/revoked effects become UNKNOWN history, never APPLIED.
            try:
                self._fence(pending)
            except (RuntimeRefusedError, OSError, ValueError):
                stage = (
                    "TERMINAL"
                    if pending.revoked
                    and pending.native_retired
                    and result.disposition in {"CANCELLED", "REFUSED"}
                    and self.clean_terminal(result)
                    else "UNKNOWN"
                )
                pending.revoked = True
            else:
                stage = "TERMINAL"
            _need(
                peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
                == native
            )
            if not self.clean_terminal(result):
                stage = "UNKNOWN"
            self._retire_native(pending)
            pending.completion = self._record(pending, stage, result=result)
            pending.completion_published = True
            if (
                stage == "TERMINAL"
                and result.disposition == "COMPLETED"
                and result.purpose == "LOGOUT"
            ):
                self.runtime.account_operation_signed_out(pending.session, result.account_id)
        if pending.completion is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        if (
            self.clean_terminal(result)
            and cast("AccountOperationRecordV1", pending.completion.record).stage == "TERMINAL"
            and pending.native_retired
        ):
            self.contexts.check_operation_retired(pending.request)
            del self._pending[result.operation_id]
        return AccountOperationCompletionAckV1(
            format="brain.account-operation.complete.reply.v1",
            nonce=nonce,
            operation_id=result.operation_id,
            result_sha256=canonical_sha256(result.model_dump(mode="json")),
            completion_record_hash=pending.completion.record_hash,
            state=(
                "UNKNOWN"
                if cast("AccountOperationRecordV1", pending.completion.record).stage == "UNKNOWN"
                else "RETAINED_IDENTICAL"
                if retained
                else "COMMITTED"
            ),
        )

    def observe_runner_report(self, session: Session, report: AccountOperationReportV1) -> None:
        """Correlated DATA only. Financial/account effect truth comes from native completion."""
        _need(type(report) is AccountOperationReportV1)
        report = AccountOperationReportV1.model_validate(
            report.model_dump(mode="python"), strict=True
        )
        pending = self._pending.get(report.result.operation_id)
        if pending is None or pending.session is not session or pending.completion is None:
            return
        if not pending.completion_published:
            return
        entries = self._entries()
        _need(pending.completion in entries)
        record = cast("AccountOperationRecordV1", pending.completion.record)
        _need(record.result == report.result)
        # In particular UNKNOWN/uncommitted reports cannot retire cleanup debt,
        # activate an account, append a completion or authorize another operation.

    def cancel_request(self, request: AccountOperationRequestV1, reason: str) -> bool:
        """Risk-reducing cancel remains available after deadline/revocation."""
        request = AccountOperationRequestV1.model_validate(
            request.model_dump(mode="python"), strict=True
        )
        pending = self._pending.get(request.operation_id)
        if pending is None:
            self._closed_terminal(request)
            return True
        _need(pending.request == request)
        retained = pending.revoked
        self.cancel(request.operation_id, reason)
        return retained

    def cancel(self, operation_id: str, reason: str) -> None:
        pending = self._pending.get(operation_id)
        if pending is None:
            return
        pending.revoked = True  # local admission fails closed before any fallible IO
        try:
            # This retry is independent of the local revoked latch and journal health.
            self._retire_native(pending)
            if pending.completion is None and not pending.revocation_recorded:
                self._record(pending, "REVOKED", reason=reason)
                pending.revocation_recorded = True
        finally:
            if pending.request is not None:
                cancel = AccountOperationCancelV1.model_validate(
                    {
                        **pending.request.model_dump(mode="python"),
                        "action": "CANCEL",
                        "reason": reason,
                    },
                    strict=True,
                )
                self.runtime._relay(pending.session, LinkFrame(LinkVerb.SIGNOUT, cancel))  # noqa: SLF001

    def retire_provider(self, provider: ProviderId) -> None:
        for key, pending in tuple(self._pending.items()):
            if pending.action.provider_id is provider:
                self.cancel(key, "SESSION_ENDED")

    def recover(self) -> None:
        """Retire real durable lifecycles before exposing the new native endpoint.

        Never adopt a protected DTO as a live lease, reissue RUN, delete history,
        or certify cleanup. Terminal facts remain terminal; all unresolved work
        becomes UNKNOWN, including a crash between journal and witness fsync.
        """
        entries = self._entries()
        last: dict[str, JournalEntry] = {}
        for entry in entries:
            if isinstance(entry.record, AccountOperationRecordV1):
                last[entry.record.operation_id] = entry
        for original_entry in last.values():
            record = cast("AccountOperationRecordV1", original_entry.record)
            raw = self.contexts.read_operation_current(record.provider_id, record.account_id)
            request = record.request
            if raw is not None:
                witness = cast("dict[str, object]", loads_strict(raw))
                native = AccountOperationRequestV1.model_validate_json(
                    canonical_bytes(witness["request"])
                )
                if native.operation_id == record.operation_id:
                    request = native
                else:
                    other = last.get(native.operation_id)
                    _need(other is not None and isinstance(other.record, AccountOperationRecordV1))
                    if other is None or not isinstance(other.record, AccountOperationRecordV1):
                        raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
                    _need(
                        (other.record.provider_id, other.record.account_id)
                        == (record.provider_id, record.account_id)
                    )
            if request is not None:
                # Native revocation is independent of journal health; never publish a
                # made-up durable stage after a failed append.
                self.contexts.retire_operation(request, expected=raw)
                self.contexts.check_operation_retired(request)
            if record.stage not in {"TERMINAL", "UNKNOWN"}:
                self._journal.append(
                    AccountOperationRecordV1.model_validate(
                        {
                            **record.body(),
                            "at_utc_ns": self._clock.now_utc_ns(),
                            "stage": "UNKNOWN",
                            # The original revocation intent remains in its predecessor.
                            # Its stage-only fields cannot describe UNKNOWN history.
                            "reason": None,
                            "context_retirement": None,
                            "previous_operation_record_hash": original_entry.record_hash,
                            "result": None,
                        },
                        strict=True,
                    )
                )
        self._recovered = True
