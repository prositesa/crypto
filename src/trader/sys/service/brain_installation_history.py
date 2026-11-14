"""Same-native-owner installation facts and permanent VERSION event consumption.

Journal replay is historical DATA. Only this lifetime's held native commit may
create an active acceptance, and only physical retirement may close that fact.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from inspect import getattr_static
from types import FunctionType, MethodType
from typing import TYPE_CHECKING

from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.runtime import BrainRuntime, CurrentStatusIntent, InstallationHeldError
from trader_domain.brain_records import (
    _INSTALLATION_MODEL_ORIGIN,
    _INSTALLATION_SOURCE_ORIGIN,
    InstallationObservationRecordV1,
    InstallationSourceData,
    JournalEntry,
    VersionStatusConsumptionRecordV1,
    VersionTransitionData,
    installation_source_data,
)

if TYPE_CHECKING:
    from trader.sys.service.brain import _InstallationOwner
    from trader.sys.service.brain_installation import InstallationSnapshot
    from trader.sys.service.server import BrainServer
    from trader_domain.brain_catalog import ProviderId


class InstallationHistoryError(RuntimeError):
    """Closed ownership/semantic refusal; no retained source contents in errors."""

    def __init__(self) -> None:
        super().__init__("INSTALLATION_HISTORY_UNCONFIRMED")


@dataclass(slots=True, repr=False)
class _Prefix:
    accepted: dict[str, JournalEntry]
    latest: dict[ProviderId, JournalEntry]
    retired: dict[str, JournalEntry]
    consumed: dict[str, JournalEntry]


def _observation(entry: JournalEntry) -> InstallationObservationRecordV1:
    if type(entry.record) is not InstallationObservationRecordV1:
        raise InstallationHistoryError
    return entry.record


def _source(entry: JournalEntry) -> InstallationSourceData:
    record = _observation(entry)
    if record.stage != "ACCEPTED" or record.source_json is None:
        raise InstallationHistoryError
    return installation_source_data(record.source_json, record.provider_id)


def _transition(prefix: _Prefix, provider: ProviderId) -> VersionTransitionData | None:
    candidate = prefix.latest.get(provider)
    if candidate is None or candidate.record_hash in prefix.retired:
        return None
    # A later baseline/clean transition cannot erase an older lifetime's orphan.
    if any(
        _observation(entry).provider_id is provider
        and entry.record_hash != candidate.record_hash
        and entry.record_hash not in prefix.retired
        for entry in prefix.accepted.values()
    ):
        return None
    stable = _source(candidate)
    while True:
        previous_hash = _observation(candidate).previous_accepted_record_hash
        previous = prefix.accepted.get(previous_hash) if previous_hash is not None else None
        if previous is None:
            return None
        retired = prefix.retired.get(previous.record_hash)
        if retired is None:
            return None  # A later empty process cannot complete another lifetime's orphan.
        old = _source(previous)
        if old.stable_sha256 != stable.stable_sha256:
            if old.cli_version == stable.cli_version:
                return None  # Release metadata alone is not a real CLI version change.
            return VersionTransitionData(
                provider,
                old.stable_sha256,
                stable.stable_sha256,
                previous.record_hash,
                retired.record_hash,
                candidate.record_hash,
            )
        candidate = previous  # Only the contiguous clean same-stable baseline chain.


def _consume(prefix: _Prefix, entry: JournalEntry, entries: tuple[JournalEntry, ...]) -> None:
    record = entry.record
    if type(record) is not VersionStatusConsumptionRecordV1:
        raise InstallationHistoryError
    transition = _transition(prefix, record.provider_id)
    latest = prefix.latest.get(record.provider_id)
    if transition is None or latest is None:
        raise InstallationHistoryError
    source = _source(latest)
    if (
        record.source_event_id != transition.event_id()
        or record.previous_installation_sha256 != transition.previous_installation_sha256
        or record.stable_installation_sha256 != transition.stable_installation_sha256
        or record.old_accepted_record_hash != transition.old_accepted_record_hash
        or record.old_retired_record_hash != transition.old_retired_record_hash
        or record.new_accepted_record_hash != transition.new_accepted_record_hash
        or (record.boot_id, record.time_namespace) != (source.boot_id, source.time_namespace)
        or record.source_event_id in prefix.consumed
    ):
        raise InstallationHistoryError
    book = AccountBook(entries)
    active = AccountBook.current(book, record.provider_id, record.at_utc_ns)
    account = AccountBook.account(book, record.provider_id, record.account_id)
    if (
        active is None
        or account is None
        or account.removed_utc_ns is not None
        or (active.account_id, active.record_hash, active.generation)
        != (record.account_id, record.activation_record_hash, record.context_generation)
        or account.added_hash != record.account_add_record_hash
    ):
        raise InstallationHistoryError
    prefix.consumed[record.source_event_id] = entry


def _replay(entries: tuple[JournalEntry, ...]) -> _Prefix:
    prefix = _Prefix({}, {}, {}, {})
    for index, entry in enumerate(entries):
        record = entry.record
        if type(record) is InstallationObservationRecordV1:
            if record.stage == "ACCEPTED":
                previous = prefix.latest.get(record.provider_id)
                if record.previous_accepted_record_hash != (
                    previous.record_hash if previous is not None else None
                ):
                    raise InstallationHistoryError
                prefix.accepted[entry.record_hash] = entry
                prefix.latest[record.provider_id] = entry
            else:
                accepted = (
                    prefix.accepted.get(record.accepted_record_hash)
                    if record.accepted_record_hash is not None
                    else None
                )
                if (
                    accepted is None
                    or _observation(accepted).provider_id is not record.provider_id
                    or prefix.latest.get(record.provider_id) is not accepted
                    or accepted.record_hash in prefix.retired
                ):
                    raise InstallationHistoryError
                prefix.retired[accepted.record_hash] = entry
        elif type(record) is VersionStatusConsumptionRecordV1:
            _consume(prefix, entry, entries[:index])
    return prefix


def _check_global_sources(
    native_sources: tuple[tuple[dict[str, object], str, object, object], ...],
) -> None:
    parser_namespace = installation_source_data.__globals__
    for name, source, code in _INSTALLATION_SOURCE_ORIGIN:
        if (
            parser_namespace.get(name) is not source
            or getattr(source, "__code__", None) is not code
        ):
            raise InstallationHistoryError
    for owner, name, descriptor, source, code in _INSTALLATION_MODEL_ORIGIN:
        if getattr_static(owner, name, None) is not descriptor or source.__code__ is not code:
            raise InstallationHistoryError
    for namespace, name, source, code in native_sources:
        if namespace.get(name) is not source or getattr(source, "__code__", None) is not code:
            raise InstallationHistoryError


class NativeHistory:
    """Concrete original owner binding; replay never populates _active."""

    def __init__(
        self,
        runtime: BrainRuntime,
        server: BrainServer,
        owner: _InstallationOwner,
    ) -> None:
        from trader.sys.service.brain import _InstallationOwner  # noqa: PLC0415 -- Original private owner; deferred only to break the existing import cycle.
        from trader.sys.service.server import BrainServer  # noqa: PLC0415 -- Same original server, deferred only for the existing service cycle.

        if (
            type(runtime) is not BrainRuntime
            or type(server) is not BrainServer
            or type(owner) is not _InstallationOwner
            or server.runtime is not runtime
            or runtime._installation_owner is not owner  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or server._installation is not owner  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or owner._history is not None  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
        ):
            raise InstallationHistoryError
        self.runtime, self.server, self.owner = runtime, server, owner
        self.journal, self.clock = runtime.journal, runtime.clock
        self._original = runtime, server, owner, runtime.journal, runtime.clock
        self._active: dict[ProviderId, JournalEntry] = {}
        self._failed = False
        owner._history = self  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
        NativeHistory.check_binding(self)
        try:
            self._prefix = _replay(BrainJournal.replay(self.journal))
            NativeHistory.check_binding(self)
        except BaseException:
            self._failed = True
            raise

    def check_binding(self) -> None:
        from trader.sys.service.brain import (  # noqa: PLC0415 -- Read original declaring capsules after the private service cycle initializes.
            _INSTALLATION_CLOCK_ORIGIN,
            _INSTALLATION_DEFINITIONS,
            _INSTALLATION_FUNCTIONS,
            _InstallationOwner,
        )
        from trader.sys.service.server import BrainServer  # noqa: PLC0415 -- Same original server, deferred only for the existing service cycle.

        for name, source, code in _FUNCTIONS:
            if globals().get(name) is not source or getattr(source, "__code__", None) is not code:
                raise InstallationHistoryError
        _check_global_sources(_INSTALLATION_FUNCTIONS)
        declaring, descriptor, getter, getter_code = _INSTALLATION_CLOCK_ORIGIN
        if (
            getattr_static(declaring, "clock", None) is not descriptor
            or descriptor.fget is not getter
            or getter.__code__ is not getter_code
        ):
            raise InstallationHistoryError
        for defining, name, source, code in (*_DEFINITIONS, *_INSTALLATION_DEFINITIONS):
            if getattr_static(defining, name, None) is not source or source.__code__ is not code:
                raise InstallationHistoryError
            actual = next(
                (value for value in (self, *self._original) if type(value) is defining), None
            )
            if actual is not None:
                if name in vars(actual):
                    raise InstallationHistoryError
                bound = getattr(actual, name, None)
                if (
                    type(bound) is not MethodType
                    or bound.__self__ is not actual
                    or bound.__func__ is not source
                ):
                    raise InstallationHistoryError
        runtime, server, owner, journal, clock = self._original
        if (
            type(self) is not NativeHistory
            or type(runtime) is not BrainRuntime
            or type(server) is not BrainServer
            or type(owner) is not _InstallationOwner
            or type(journal) is not BrainJournal
            or not all(
                actual is original
                for actual, original in zip(
                    (self.runtime, self.server, self.owner, self.journal, self.clock),
                    self._original,
                    strict=True,
                )
            )
            or runtime.journal is not journal
            or runtime.clock is not clock
            or runtime._installation_owner is not owner  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or server._installation is not owner  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or owner._history is not self  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or owner.runtime is not runtime
            or owner._server is not server  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
        ):
            raise InstallationHistoryError

    def _current_prefix(self) -> _Prefix:
        NativeHistory.check_binding(self)
        if self._failed:
            raise InstallationHistoryError
        try:
            prefix = _replay(BrainJournal.replay(self.journal))
        except BaseException as primary:
            try:
                NativeHistory.check_binding(self)
            except BaseException as secondary:  # noqa: BLE001 -- Retain the actual replay primary and record a changed-source secondary without source contents.
                primary.add_note("INSTALLATION_REPLAY_SOURCE:" + type(secondary).__name__)
            raise
        NativeHistory.check_binding(self)
        self._prefix = prefix
        return prefix

    def active_providers(self) -> frozenset[ProviderId]:
        NativeHistory._current_prefix(self)
        return frozenset(self._active)

    def active_matches(self, provider: ProviderId, snapshot: InstallationSnapshot) -> bool:
        prefix = NativeHistory._current_prefix(self)
        active = self._active.get(provider)
        if active is None or prefix.latest.get(provider) != active:
            return False
        source = installation_source_data(snapshot.data.decode("utf-8"), provider)
        return _source(active) == source

    def _idle(self, provider: ProviderId) -> None:
        from trader.sys.service.brain import _INSTALLATION_OPERATION_CLASS  # noqa: PLC0415 -- Original declaring class, deferred only for the existing operation/current/history cycle.

        NativeHistory.check_binding(self)
        targets = frozenset({provider})
        operations = self.runtime._account_operation_retirement  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
        if type(operations) is not _INSTALLATION_OPERATION_CLASS:
            raise InstallationHeldError
        _INSTALLATION_OPERATION_CLASS.check_provider_idle(operations, provider)
        if (
            not BrainRuntime._installation_quiescent(self.runtime, self.owner, targets)  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or BrainRuntime._installation_sessions(self.runtime, self.owner, targets)  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or not self.server.installation_retired(targets, owner=self.owner)
        ):
            raise InstallationHeldError
        self.runtime.check_context_retirement()

    def accept(self, provider: ProviderId, snapshot: InstallationSnapshot) -> JournalEntry:
        prefix = NativeHistory._current_prefix(self)
        if (
            self.owner._closed  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or self.owner._candidate is not snapshot  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or provider not in snapshot.specs
            or self.runtime._specs[provider] != snapshot.specs[provider]  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or provider not in self.runtime._installation_holds  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or provider in self._active
        ):
            raise InstallationHistoryError
        NativeHistory._idle(self, provider)
        previous = prefix.latest.get(provider)
        record = InstallationObservationRecordV1(
            at_utc_ns=self.clock.now_utc_ns(),
            provider_id=provider,
            stage="ACCEPTED",
            source_json=snapshot.data.decode("utf-8"),
            source_sha256=sha256(snapshot.data).hexdigest(),
            previous_accepted_record_hash=previous.record_hash if previous is not None else None,
            accepted_record_hash=None,
        )
        try:
            entry = BrainJournal.append(self.journal, record)
            NativeHistory.check_binding(self)
            NativeHistory._idle(self, provider)
            self._active[provider] = entry
            NativeHistory._current_prefix(self)
        except BaseException:
            self._failed = True
            raise
        else:
            return entry

    def retire(self, provider: ProviderId) -> None:
        NativeHistory._current_prefix(self)
        active = self._active.get(provider)
        if active is None:
            return  # Never adopt/retires another lifetime's replayed orphan.
        NativeHistory._idle(self, provider)
        record = InstallationObservationRecordV1(
            at_utc_ns=self.clock.now_utc_ns(),
            provider_id=provider,
            stage="RETIRED",
            source_json=None,
            source_sha256=None,
            previous_accepted_record_hash=None,
            accepted_record_hash=active.record_hash,
        )
        try:
            BrainJournal.append(self.journal, record)
            NativeHistory.check_binding(self)
            NativeHistory._idle(self, provider)
            del self._active[provider]
            NativeHistory._current_prefix(self)
        except BaseException:
            self._failed = True
            raise

    def source_transition(self, provider: ProviderId) -> VersionTransitionData | None:
        prefix = NativeHistory._current_prefix(self)
        active = self._active.get(provider)
        if self.owner._closed or active is None or prefix.latest.get(provider) != active:  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            raise InstallationHistoryError
        return _transition(prefix, provider)

    def transition(self, provider: ProviderId) -> VersionTransitionData | None:
        transition = NativeHistory.source_transition(self, provider)
        if transition is None or transition.event_id() in self._prefix.consumed:
            return None
        return transition

    def consume(self, record: VersionStatusConsumptionRecordV1) -> JournalEntry:
        prefix = NativeHistory._current_prefix(self)
        transition = NativeHistory.transition(self, record.provider_id)
        if transition is None or transition.event_id() != record.source_event_id:
            raise InstallationHistoryError
        # Semantic validation precedes the only actual append, which fsyncs before return.
        candidate = JournalEntry.seal(BrainJournal.replay(self.journal)[-1].record_hash, record)
        _consume(prefix, candidate, BrainJournal.replay(self.journal))
        try:
            entry = BrainJournal.append(self.journal, record)
            NativeHistory._current_prefix(self)
        except BaseException:
            self._failed = True  # Unknown append outcome is permanent HOLD, never a refund.
            raise
        else:
            return entry

    def check_consumption(self, record: VersionStatusConsumptionRecordV1) -> None:
        prefix = NativeHistory._current_prefix(self)
        entry = prefix.consumed.get(record.source_event_id)
        if entry is None or entry.record != record:
            raise InstallationHistoryError

    def check_operation(self, intent: CurrentStatusIntent) -> VersionStatusConsumptionRecordV1:
        prefix = NativeHistory._current_prefix(self)
        intent.__post_init__()
        transition = NativeHistory.source_transition(self, intent.provider_id)
        if transition is None:
            raise InstallationHistoryError
        entry = prefix.consumed.get(transition.event_id())
        if entry is None or type(entry.record) is not VersionStatusConsumptionRecordV1:
            raise InstallationHistoryError
        record = entry.record
        operation = intent.operation
        if (
            record.operation_id,
            record.context_ref,
            record.context_sha256,
            record.observed_installation_sha256,
            record.issued_mono_ns,
            record.expires_mono_ns,
        ) != (
            intent.operation_id,
            intent.context_ref,
            intent.context_sha256,
            intent.observed_installation_sha256,
            intent.issued_mono_ns,
            intent.expires_mono_ns,
        ) or (
            record.provider_id,
            record.purpose,
            record.account_id,
            record.account_add_record_hash,
            record.activation_record_hash,
            record.context_generation,
            record.start_nonce,
            record.boot_id,
            record.time_namespace,
            record.stable_installation_sha256,
        ) != (
            operation.provider,
            operation.purpose,
            operation.account_id,
            operation.account_add_record_hash,
            operation.activation_record_hash,
            operation.context_generation,
            operation.start_nonce,
            operation.boot_id,
            operation.time_namespace,
            operation.stable_installation_sha256,
        ):
            raise InstallationHistoryError
        return record


_DEFINITIONS = tuple(
    (owner, name, source, source.__code__)
    for owner, names in (
        (_Prefix, ("__init__",)),
        (
            NativeHistory,
            (
                "__init__",
                "check_binding",
                "_current_prefix",
                "active_providers",
                "active_matches",
                "_idle",
                "accept",
                "retire",
                "source_transition",
                "transition",
                "consume",
                "check_consumption",
                "check_operation",
            ),
        ),
        (BrainJournal, ("append", "replay")),
        (AccountBook, ("__init__", "account", "current", "_at")),
    )
    for name in names
    if isinstance(source := getattr_static(owner, name), FunctionType)
)


_FUNCTIONS = tuple(
    (name, source, getattr(source, "__code__", None))
    for name in (
        "_Prefix",
        "_check_global_sources",
        "_observation",
        "_source",
        "_transition",
        "_consume",
        "_replay",
        "installation_source_data",
        "InstallationObservationRecordV1",
        "VersionStatusConsumptionRecordV1",
        "VersionTransitionData",
        "NativeHistory",
        "BrainJournal",
        "BrainRuntime",
        "AccountBook",
        "sha256",
    )
    for source in (globals()[name],)
)
