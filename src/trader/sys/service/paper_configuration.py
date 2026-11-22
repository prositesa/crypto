"""Original native PAPER configuration load, borrowed from ONE runtime worker.

The actual Core history and compiler result are retained DATA. A load is not an
activation: only the separate original paper.db FULL publication can make the
native configuration owner ACTIVE. No Memory account or replacement pool exists.
"""

from __future__ import annotations

import threading
import weakref
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, cast

from trader.admin.ctl import virtual_account as _virtual_configuration
from trader.admin.ctl.virtual_account import (
    _LOCAL_FUNCTIONS,
    _LOCAL_METHODS,
    _NativePaperConfiguration,
)
from trader.config.keys import default_registry
from trader.config.rows import ConfigRow
from trader.config.settings import Settings
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.store.audit_db import AuditHead, AuditLog
from trader.store.repos.configuration import NativeConfigurationRepository
from trader.store.runtime import (
    _PAPER_PROFILE_CONFIGURATION_GENERATION,
    _PAPER_PROFILE_OBSERVE_CONFIGURATION,
    _PAPER_PROFILE_STARTUP_CALL,
    ConfigurationGeneration,
    ExecutionStoreRuntime,
)
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.canonical_json import canonical_bytes
from trader_domain.paper_config import (
    PaperFeeSelection,
    PaperRiskSelection,
    copy_paper_fee_selection,
    copy_paper_risk_selection,
    native_paper_risk_selection_record,
    paper_fee_selection_record,
)
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader.risk.native_paper import NativePaperRiskRepository
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.virtual_account import VirtualAccountConfig


_STARTUP_CALL = _PAPER_PROFILE_STARTUP_CALL
_GENERATION = _PAPER_PROFILE_CONFIGURATION_GENERATION
_OBSERVE = _PAPER_PROFILE_OBSERVE_CONFIGURATION
_LOAD_COMPILER = next(
    function
    for kind, name, function in _LOCAL_METHODS
    if kind is _NativePaperConfiguration and name == "__init__"
)
_OPENED_STORE = NativePaperRuntime.require_opened_configuration_store
_STARTED = NativePaperRuntime.require_started_repository
_CURRENT_METADATA = NativePaperRuntime.require_current_metadata
_SOURCE_SEAL = object()
_PROFILE_SEED = cast(
    "Callable[[Settings, tuple[ConfigRow, ...], RiskBook], VirtualAccountConfig]",
    dict(_LOCAL_FUNCTIONS)["_seed_config"],
)


def _settings_value_identity(settings: Settings) -> bytes:
    """Canonical envelope of the ORIGINAL registry value-codec bytes.

    Settings include legitimate nonfinancial floats as well as strict Decimal,
    enum and sequence keys. They are not Risk record values. Retain each key's
    original typed JSON codec, then hash its opaque text and type name; no float
    is passed to the financial canonicalizer or converted by a new codec here.
    """
    if type(settings) is not Settings:
        raise TypeError("original Settings required for configuration identity")
    # SETTINGS-IDENTITY-ONCE-20261122 (measured DIAG-SERVICE4-6843ce8f-B, trader-test, the
    # default-service reopen: 10 computations, 5011 ms, max 610 ms, of the 30000 ms start bound,
    # 7 of them inside repeated profile-loan checks of the same loaded Settings). A Settings is an
    # immutable snapshot (frozen, its values a read-only mapping); its identity and codec check
    # run once per snapshot object and are reused while that same object and mapping are held.
    with _SETTINGS_IDENTITY_LOCK:
        for held, mapping, identity in _SETTINGS_IDENTITIES:
            if False and held is settings and mapping is settings.values:  # MUTANT
                return identity
    registry = default_registry()
    values: dict[str, tuple[str, str]] = {}
    for name, value in sorted(settings.values.items()):
        key = registry.resolve(name)
        raw = registry.adapter(key).dump_json(value, round_trip=True, warnings="error")
        text = raw.decode("utf-8")
        restored = registry.parse_value(key, text)
        if type(restored) is not type(value) or restored != value:
            raise PaperConfigurationUnavailable("PAPER_PROFILE_CONFIGURATION_CODEC_CHANGED")
        values[name] = key.type_name, text
    identity = canonical_bytes(values)
    with _SETTINGS_IDENTITY_LOCK:
        _SETTINGS_IDENTITIES.insert(0, (settings, settings.values, identity))
        del _SETTINGS_IDENTITIES[_SETTINGS_IDENTITY_SLOTS:]
    return identity


# Bounded: the service Settings, the loaded Core Settings and the Runtime's own load.
_SETTINGS_IDENTITY_SLOTS = 4
_SETTINGS_IDENTITY_LOCK = threading.Lock()
_SETTINGS_IDENTITIES: list[tuple[Settings, Mapping[str, object], bytes]] = []


@dataclass(frozen=True, slots=True)
class PaperBootstrapProfileData:
    """Original Core-load DATA for comparison before Risk exists; no activation."""

    store: ExecutionStoreRuntime
    generation: ConfigurationGeneration
    audit_head: AuditHead
    rows: tuple[bytes, ...]
    settings_values: bytes
    settings_versions: bytes
    publication_inputs: tuple[bytes, bytes]
    seed_inputs: VirtualAccountConfig


@dataclass(frozen=True, slots=True, weakref_slot=True)
class _ConfigurationOrigin:
    runtime: NativePaperRuntime
    store: ExecutionStoreRuntime
    owner: WriterThread
    generation: ConfigurationGeneration
    audit_head: AuditHead
    rows: tuple[bytes, ...]
    compiled: _NativePaperConfiguration
    settings: Settings
    selection: PaperFeeSelection
    risk_selection: PaperRiskSelection
    publication_inputs: tuple[bytes, bytes]


class NativePaperConfiguration:
    """ONE actual original loader invocation, without donated Settings or history."""

    def __init__(self, runtime: NativePaperRuntime, *, seal: object) -> None:
        if seal is not _SOURCE_SEAL or type(runtime) is not NativePaperRuntime:
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_ORIGINAL_RUNTIME_REQUIRED")
        if (
            NativePaperRuntime.require_opened_configuration_store is not _OPENED_STORE
            or ExecutionStoreRuntime.startup_call is not _STARTUP_CALL
            or ExecutionStoreRuntime.configuration_generation is not _GENERATION
            or ExecutionStoreRuntime.observe_configuration is not _OBSERVE
            or _NativePaperConfiguration.__init__ is not _LOAD_COMPILER
        ):
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_ORIGINAL_METHOD_CHANGED")
        store = _OPENED_STORE(runtime)
        self._closed = False

        def capture(owner: WriterThread, writer: WriterConnection) -> _ConfigurationOrigin:
            if owner.settings.path.parent != Path(runtime._settings.bootstrap.paths.data_dir):  # noqa: SLF001 -- Original bootstrap and actual Core owner must describe the same graph.
                raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_BOOTSTRAP_STORE_MISMATCH")
            before = _GENERATION(store, writer)
            repository = NativeConfigurationRepository(owner)
            captured = repository.capture()
            if captured is None:
                # None is accepted ONLY after the original owning SQL read
                # established zero rows. Verify the real full audit prefix too;
                # no HUMAN actor or configured row is fabricated for defaults.
                rows: tuple[bytes, ...] = ()
                head = AuditLog(writer, owner.clock).verify()
            else:
                if captured.owner is not owner or captured.clock is not store.clock:
                    raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_CAPTURE_FOREIGN")
                rows, head = captured.rows, captured.head
                if (
                    captured.data_version != before.data_version
                    or captured.schema_version != before.schema_version
                ):
                    raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_CAPTURE_CHANGED")
            after = _GENERATION(store, writer)
            if before != after or owner.clock is not store.clock:
                raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_CAPTURE_CHANGED")
            compiled = _NativePaperConfiguration(
                runtime._settings.bootstrap,  # noqa: SLF001 -- Same retained native bootstrap owner.
                tuple(ConfigRow.model_validate_json(raw, strict=True) for raw in rows),
                RiskBook.PAPER,
            )
            if (
                compiled.stage != "LOADED"
                or compiled.bundle is not None
                or compiled.account is not None
                or compiled.genesis is not None
                or compiled.settings.values != runtime._settings.values  # noqa: SLF001
                or compiled.settings.versions != runtime._settings.versions  # noqa: SLF001
                or _GENERATION(store, writer) != before
            ):
                raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_ORIGINAL_LOAD_CHANGED")
            return _ConfigurationOrigin(
                runtime,
                store,
                owner,
                before,
                head,
                rows,
                compiled,
                compiled.settings,
                copy_paper_fee_selection(compiled.selection),
                copy_paper_risk_selection(compiled.risk_selection),
                (
                    canonical_bytes(paper_fee_selection_record(compiled.selection)),
                    canonical_bytes(native_paper_risk_selection_record(compiled.risk_selection)),
                ),
            )

        self._origin = _STARTUP_CALL(store, capture)

    def check_capture(self) -> None:
        """Actual constructor registry and current observed runtime; no SQL here."""
        _CHECK_CONFIGURATION(self)
        origin = self._origin
        if (
            self._closed
            or NativePaperRuntime.require_current_metadata is not _CURRENT_METADATA
            or NativePaperRuntime.require_started_repository is not _STARTED
            or NativePaperRuntime.require_opened_configuration_store is not _OPENED_STORE
            or _NativePaperConfiguration.__init__ is not _LOAD_COMPILER
            or _OPENED_STORE(origin.runtime) is not origin.store
            or origin.runtime._configuration_load is not self  # noqa: SLF001 -- Exact actual startup return, not an alternate load.
            or origin.compiled.settings is not origin.settings
            or origin.compiled.stage != "LOADED"
            or origin.compiled.bundle is not None
            or origin.compiled.account is not None
            or origin.compiled.genesis is not None
            or origin.compiled.alive is not True
        ):
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_LIFETIME_CHANGED")
        _STARTED(origin.runtime)

    def fee_selection(self) -> PaperFeeSelection:
        self.check_capture()
        return copy_paper_fee_selection(self._origin.selection)

    def bootstrap_profile_data(self, *, deadline_ns: int) -> PaperBootstrapProfileData:
        """Compare the genuine loaded configuration before GR1/Risk initialization.

        This off-loop read does not call or replace the started-gated accessors.
        Only the original completed constructor and still-current Core load can
        answer; the returned record is DATA, not a financial or startup receipt.
        """
        _CHECK_CONFIGURATION(self)
        origin = self._origin
        if (
            self._closed
            or NativePaperRuntime.require_current_metadata is not _CURRENT_METADATA
            or NativePaperRuntime.require_opened_configuration_store is not _OPENED_STORE
            or ExecutionStoreRuntime.observe_configuration is not _OBSERVE
            or _NativePaperConfiguration.__init__ is not _LOAD_COMPILER
            or _virtual_configuration._seed_config is not _PROFILE_SEED  # noqa: SLF001 -- Current defining-module slot against its original census.
            or _OPENED_STORE(origin.runtime) is not origin.store
            or origin.runtime._configuration_load is not self  # noqa: SLF001 -- Original actual load, never a donated source.
            or origin.compiled.settings is not origin.settings
            or origin.compiled.stage != "LOADED"
            or origin.compiled.bundle is not None
            or origin.compiled.account is not None
            or origin.compiled.genesis is not None
            or origin.compiled.alive is not True
        ):
            raise PaperConfigurationUnavailable("PAPER_PROFILE_CONFIGURATION_LIFETIME_CHANGED")
        _CURRENT_METADATA(origin.runtime)
        observed = _OBSERVE(origin.store, origin.generation, deadline_ns=deadline_ns)
        if observed is None or observed != origin.generation:
            raise PaperConfigurationUnavailable("PAPER_PROFILE_CONFIGURATION_GENERATION_CHANGED")
        if (
            canonical_bytes(paper_fee_selection_record(origin.compiled.selection))
            != origin.publication_inputs[0]
            or canonical_bytes(native_paper_risk_selection_record(origin.compiled.risk_selection))
            != origin.publication_inputs[1]
        ):
            raise PaperConfigurationUnavailable("PAPER_PROFILE_CONFIGURATION_SELECTION_CHANGED")
        result = PaperBootstrapProfileData(
            origin.store,
            origin.generation,
            origin.audit_head,
            origin.rows,
            _SETTINGS_VALUE_IDENTITY(origin.settings),
            canonical_bytes(dict(origin.settings.versions)),
            origin.publication_inputs,
            _PROFILE_SEED(origin.settings, origin.compiled.rows, RiskBook.PAPER),
        )
        _CHECK_CONFIGURATION(self)
        _CURRENT_METADATA(origin.runtime)
        if self._closed or origin.store.clock.monotonic_ns() >= deadline_ns:  # type: ignore[redundant-expr]  # Concurrent local withdrawal during the original observation.
            raise PaperConfigurationUnavailable("PAPER_PROFILE_CONFIGURATION_OBSERVATION_EXPIRED")
        return result

    def risk_selection(self) -> PaperRiskSelection:
        self.check_capture()
        return copy_paper_risk_selection(self._origin.risk_selection)

    def historical_settings(self) -> Settings:
        """The actual original loader result; DATA only, never current permission."""
        self.check_capture()
        return self._origin.settings

    def repository(self) -> NativePaperRiskRepository:
        self.check_capture()
        return _STARTED(self._origin.runtime)

    def runtime(self) -> NativePaperRuntime:
        self.check_capture()
        return self._origin.runtime

    def publication_inputs(self) -> tuple[bytes, bytes]:
        """Actual compiler bytes prepared on its original worker, not a new cache owner."""
        self.check_capture()
        return self._origin.publication_inputs

    def configuration_audit(self) -> tuple[int, str]:
        self.check_capture()
        return self._origin.audit_head.sequence, self._origin.audit_head.row_hash

    def check_generation(self, *, deadline_ns: int) -> None:
        """Original bounded off-loop observer; missing/busy is never current approval."""
        self.check_capture()
        origin = self._origin
        if ExecutionStoreRuntime.observe_configuration is not _OBSERVE:
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_OBSERVER_CHANGED")
        observed = _OBSERVE(origin.store, origin.generation, deadline_ns=deadline_ns)
        self.check_capture()
        if observed is None or observed != origin.generation:
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_GENERATION_UNAVAILABLE")

    def check_historical_origin(self, sequence: int, row_hash: str, *, deadline_ns: int) -> None:
        """Initial-only retained loan checks the original prefix, not today's head."""
        self.check_generation(deadline_ns=deadline_ns)
        origin = self._origin
        if (
            type(sequence) is not int
            or not 0 <= sequence <= origin.audit_head.sequence
            or type(row_hash) is not str
        ):
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_AUDIT_ORIGIN_REFUSED")
        if sequence == origin.audit_head.sequence and row_hash == origin.audit_head.row_hash:
            return
        if sequence == 0:
            if row_hash != "0" * 64:
                raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_AUDIT_ORIGIN_REFUSED")
            return

        def prefix(owner: WriterThread, writer: WriterConnection) -> None:
            now = owner.clock.monotonic_ns()
            if type(now) is not int or now >= deadline_ns:
                raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_OBSERVATION_EXPIRED")
            before = _GENERATION(origin.store, writer)
            if owner is not origin.owner or before != origin.generation:
                raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_GENERATION_UNAVAILABLE")
            rows = writer.query("SELECT row_hash FROM audit_log WHERE seq=?", (sequence,))
            if rows != [(row_hash,)] or _GENERATION(origin.store, writer) != before:
                raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_AUDIT_ORIGIN_CHANGED")

        _STARTUP_CALL(origin.store, prefix)
        self.check_generation(deadline_ns=deadline_ns)

    def close(self) -> None:
        """Local withdrawal only; the borrowed runtime owns physical job retirement."""
        self._closed = True


def _make_configuration_construction() -> tuple[
    Callable[[NativePaperRuntime], NativePaperConfiguration],
    Callable[[NativePaperConfiguration], None],
]:
    completed: weakref.WeakKeyDictionary[
        NativePaperConfiguration, weakref.ReferenceType[_ConfigurationOrigin]
    ] = weakref.WeakKeyDictionary()
    attempts: weakref.WeakKeyDictionary[NativePaperRuntime, object] = weakref.WeakKeyDictionary()
    constructor = NativePaperConfiguration.__init__
    methods = MappingProxyType(
        {
            name: vars(NativePaperConfiguration)[name]
            for name in (
                "__init__",
                "check_capture",
                "check_generation",
                "close",
                "fee_selection",
                "risk_selection",
                "historical_settings",
                "repository",
                "runtime",
                "publication_inputs",
                "configuration_audit",
                "check_historical_origin",
            )
        }
    )

    def construct(runtime: NativePaperRuntime) -> NativePaperConfiguration:
        if type(runtime) is not NativePaperRuntime or runtime in attempts:
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_LOAD_ALREADY_ATTEMPTED")
        attempts[runtime] = object()
        if NativePaperConfiguration.__init__ is not constructor:
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_CONSTRUCTOR_CHANGED")
        source = NativePaperConfiguration(runtime, seal=_SOURCE_SEAL)
        completed[source] = weakref.ref(source._origin)  # noqa: SLF001 -- Original completed ctor only.
        return source

    def check(source: NativePaperConfiguration) -> None:
        if type(source) is not NativePaperConfiguration:
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_ORIGINAL_SOURCE_REQUIRED")
        if any(
            vars(NativePaperConfiguration).get(name) is not method
            for name, method in methods.items()
        ):
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_SOURCE_METHOD_CHANGED")
        witness = completed.get(source)
        if witness is None or witness() is not source._origin:  # noqa: SLF001
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_UNISSUED_SOURCE")

    return construct, check


_CONSTRUCT_CONFIGURATION, _CHECK_CONFIGURATION = _make_configuration_construction()
_NATIVE_CONFIGURATION_COMPOSITION = MappingProxyType(
    {
        "kind": NativePaperConfiguration,
        "constructor": NativePaperConfiguration.__init__,
        "check_capture": NativePaperConfiguration.check_capture,
        "check_generation": NativePaperConfiguration.check_generation,
        "close": NativePaperConfiguration.close,
        "fee_selection": NativePaperConfiguration.fee_selection,
        "risk_selection": NativePaperConfiguration.risk_selection,
        "historical_settings": NativePaperConfiguration.historical_settings,
        "repository": NativePaperConfiguration.repository,
        "runtime": NativePaperConfiguration.runtime,
        "publication_inputs": NativePaperConfiguration.publication_inputs,
        "configuration_audit": NativePaperConfiguration.configuration_audit,
        "check_historical_origin": NativePaperConfiguration.check_historical_origin,
        "construct": _CONSTRUCT_CONFIGURATION,
        "check": _CHECK_CONFIGURATION,
    }
)

# Freeze at the defining module's completed trusted load. A later consumer must
# not authenticate a replacement by reading the then-current class attribute.
_BOOTSTRAP_PROFILE_DATA = NativePaperConfiguration.bootstrap_profile_data
_SETTINGS_VALUE_IDENTITY = _settings_value_identity
