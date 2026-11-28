"""Original native PAPER configuration load, borrowed from ONE runtime worker.

The actual Core history and compiler result are retained DATA. A load is not an
activation: only the separate original paper.db FULL publication can make the
native configuration owner ACTIVE. No Memory account or replacement pool exists.
"""

from __future__ import annotations

import weakref
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from trader.admin.ctl.virtual_account import (
    _NativePaperConfiguration,
    _seed_config,
)
from trader.config.keys import default_registry
from trader.config.rows import ConfigRow
from trader.config.settings import Settings
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.store.audit_db import AuditHead, AuditLog
from trader.store.repos.configuration import NativeConfigurationRepository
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
    from collections.abc import Callable

    from trader.risk.native_paper import NativePaperRiskRepository
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ConfigurationGeneration, ExecutionStoreRuntime
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.virtual_account import VirtualAccountConfig


def _settings_value_identity(settings: Settings) -> bytes:
    """Canonical envelope of the ORIGINAL registry value-codec bytes.

    Settings include legitimate nonfinancial floats as well as strict Decimal,
    enum and sequence keys. They are not Risk record values. Retain each key's
    original typed JSON codec, then hash its opaque text and type name; no float
    is passed to the financial canonicalizer or converted by a new codec here.
    """
    if type(settings) is not Settings:
        raise TypeError("original Settings required for configuration identity")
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
    return canonical_bytes(values)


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


@dataclass(frozen=True, slots=True)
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

    def __init__(self, runtime: NativePaperRuntime) -> None:
        store = runtime.require_opened_configuration_store()
        self._closed = False

        def capture(owner: WriterThread, writer: WriterConnection) -> _ConfigurationOrigin:
            if owner.settings.path.parent != Path(runtime._settings.bootstrap.paths.data_dir):  # noqa: SLF001 -- Original bootstrap and actual Core owner must describe the same graph.
                raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_BOOTSTRAP_STORE_MISMATCH")
            before = store.configuration_generation(writer)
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
            after = store.configuration_generation(writer)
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
                or store.configuration_generation(writer) != before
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

        self._origin = store.startup_call(capture)

    def check_capture(self) -> None:
        """The current actual runtime/load lifetime; no SQL here."""
        origin = self._origin
        if (
            self._closed
            or origin.runtime.require_opened_configuration_store() is not origin.store
            or origin.runtime._configuration_load is not self  # noqa: SLF001 -- Exact actual startup return, not an alternate load.
            or origin.compiled.stage != "LOADED"
            or origin.compiled.bundle is not None
            or origin.compiled.account is not None
            or origin.compiled.genesis is not None
            or origin.compiled.alive is not True
        ):
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_LIFETIME_CHANGED")
        origin.runtime.require_started_repository()

    def fee_selection(self) -> PaperFeeSelection:
        self.check_capture()
        return copy_paper_fee_selection(self._origin.selection)

    def bootstrap_profile_data(self, *, deadline_ns: int) -> PaperBootstrapProfileData:
        """Compare the genuine loaded configuration before GR1/Risk initialization.

        This off-loop read does not call or replace the started-gated accessors.
        Only the original completed constructor and still-current Core load can
        answer; the returned record is DATA, not a financial or startup receipt.
        """
        origin = self._origin
        if (
            self._closed
            or origin.runtime.require_opened_configuration_store() is not origin.store
            or origin.runtime._configuration_load is not self  # noqa: SLF001 -- Original actual load, never a donated source.
            or origin.compiled.stage != "LOADED"
            or origin.compiled.bundle is not None
            or origin.compiled.account is not None
            or origin.compiled.genesis is not None
            or origin.compiled.alive is not True
        ):
            raise PaperConfigurationUnavailable("PAPER_PROFILE_CONFIGURATION_LIFETIME_CHANGED")
        origin.runtime.require_current_metadata()
        observed = origin.store.observe_configuration(origin.generation, deadline_ns=deadline_ns)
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
            _seed_config(origin.settings, origin.compiled.rows, RiskBook.PAPER),
        )
        origin.runtime.require_current_metadata()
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
        return self._origin.runtime.require_started_repository()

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
        observed = origin.store.observe_configuration(origin.generation, deadline_ns=deadline_ns)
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
            before = origin.store.configuration_generation(writer)
            if owner is not origin.owner or before != origin.generation:
                raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_GENERATION_UNAVAILABLE")
            rows = writer.query("SELECT row_hash FROM audit_log WHERE seq=?", (sequence,))
            if rows != [(row_hash,)] or origin.store.configuration_generation(writer) != before:
                raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_AUDIT_ORIGIN_CHANGED")

        origin.store.startup_call(prefix)
        self.check_generation(deadline_ns=deadline_ns)

    def close(self) -> None:
        """Local withdrawal only; the borrowed runtime owns physical job retirement."""
        self._closed = True


def _make_configuration_construction() -> Callable[[NativePaperRuntime], NativePaperConfiguration]:
    # Consume the runtime's one actual load attempt, including failed loads. This
    # does not register/authenticate returned sources or their in-process fields.
    attempts: weakref.WeakKeyDictionary[NativePaperRuntime, bool] = weakref.WeakKeyDictionary()

    def construct(runtime: NativePaperRuntime) -> NativePaperConfiguration:
        if runtime in attempts:
            raise PaperConfigurationUnavailable("PAPER_CONFIGURATION_LOAD_ALREADY_ATTEMPTED")
        attempts[runtime] = True
        return NativePaperConfiguration(runtime)

    return construct


_CONSTRUCT_CONFIGURATION = _make_configuration_construction()
# Plain callable aliases used by the profile's real configuration comparison.
_BOOTSTRAP_PROFILE_DATA = NativePaperConfiguration.bootstrap_profile_data
_SETTINGS_VALUE_IDENTITY = _settings_value_identity
