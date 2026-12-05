"""UNAPPLIED current configuration DATA capture, never HUMAN authorization.

An original authenticated SETTINGS writer registration is not available. Every
instance therefore remains UNBOUND: no bind flag, actor, audit marker, copied
receipt or serialized snapshot can change that. Root must hold its trusted H5
projection until its separate actual writer-registration composition exists.

This leaf only loads original audited rows on the same Core startup Writer job
and rechecks their native generation off-loop. It neither creates nor retires a
Store, Writer, worker, queue or financial owner. The supplied bootstrap object is
already Core-owned; this module never opens bootstrap or credential files and
never serializes or hashes the complete Settings/configuration.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from threading import Lock
from typing import TYPE_CHECKING, Literal

from pydantic import ValidationError

from trader.config.errors import ConfigError
from trader.config.ollama_settings import OLLAMA_KEYS, SettingsLocalLimits
from trader.config.rows import ConfigRow
from trader.config.settings import build_settings
from trader.store.repos.configuration import (
    ConfigurationUnavailableError,
    NativeConfigurationRepository,
)
from trader.store.writer_thread import WriterClosedError

if TYPE_CHECKING:
    from trader.config.bootstrap import BootstrapConfig
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ConfigurationGeneration, ExecutionStoreRuntime
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock


class OllamaCurrentSettingsHeldError(ValueError):
    """A fixed DATA-unavailable reason, not a denied or accepted HUMAN act."""


@dataclass(frozen=True, slots=True)
class OllamaSettingsData:
    """Only five values/versions; not an authenticated registration or grant."""

    limits: SettingsLocalLimits
    versions: tuple[tuple[str, int], ...]

    def policy_fields_data(self) -> dict[str, int]:
        """Pure DATA projection; Root must not treat this as its H5 authority."""
        return self.limits.policy_fields()


@dataclass(frozen=True, slots=True)
class _Captured:
    owner: WriterThread
    clock: Clock
    generation: ConfigurationGeneration
    data: OllamaSettingsData


class OllamaCurrentSettingsCapture:
    def __init__(self, store: ExecutionStoreRuntime, bootstrap: BootstrapConfig) -> None:
        self._store, self._bootstrap, self._clock = store, bootstrap, store.clock
        self._mutex = Lock()
        self._closed = False
        self._capturing = False
        self._captured: _Captured | None = None

    @property
    def binding(self) -> Literal["UNBOUND"]:
        """There is no authenticated writer-registration producer in this leaf."""
        return "UNBOUND"

    def _active(self, deadline_ns: int) -> None:
        with self._mutex:
            closed = self._closed
        if closed:
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_DATA_CLOSED")
        if self._store.clock is not self._clock:
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_CLOCK_CHANGED")
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_DEADLINE_REQUIRED")
        if self._clock.monotonic_ns() >= deadline_ns:
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_DEADLINE_ENDED")

    @staticmethod
    def _off_loop() -> None:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return
        raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_OFF_LOOP_REQUIRED")

    def _current_owner(self, captured: _Captured) -> None:
        # The original Store primitive checks owner/lifetime/Clock under its
        # short RAM lock, without another Writer job, financial owner or H proof.
        if not self._store._generation_current(  # noqa: SLF001 -- Original borrowed Store lifetime recheck.
            captured.owner, captured.generation.lifetime, captured.clock
        ):
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_NATIVE_OWNER_CHANGED")

    def _snapshot(
        self, owner: WriterThread, writer: WriterConnection, deadline_ns: int
    ) -> _Captured:
        self._active(deadline_ns)
        if owner.clock is not self._clock or not owner.audit_connection_is_owned(writer):
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_NATIVE_OWNER_CHANGED")
        before = self._store.configuration_generation(writer)
        original = NativeConfigurationRepository(owner).capture()
        if original is None:
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_ROWS_UNAVAILABLE")
        if original.owner is not owner or original.clock is not self._clock:
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_NATIVE_CAPTURE_CHANGED")
        try:
            rows = tuple(ConfigRow.model_validate_json(raw, strict=True) for raw in original.rows)
            settings = build_settings(self._bootstrap, rows)
            limits = SettingsLocalLimits.from_settings(settings)
        except (ConfigError, ValidationError):
            # Do not echo raw configuration/row validation input into a consumer log.
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_VALUES_UNAVAILABLE") from None
        versions = tuple((key.name, settings.version_of(key)) for key in OLLAMA_KEYS)
        if any(type(version) is not int or version < 1 for _name, version in versions):
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_ORIGINAL_VERSIONS_REQUIRED")
        after = self._store.configuration_generation(writer)
        self._active(deadline_ns)
        if after != before:
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_GENERATION_CHANGED")
        return _Captured(owner, self._clock, after, OllamaSettingsData(limits, versions))

    def capture_data(self, *, deadline_ns: int) -> OllamaSettingsData:
        """One actual startup capture; later calls only recheck that same baseline.

        startup_call retains its original unbounded startup-job contract. Checks
        before/inside/after prevent publishing expired DATA, not all native I/O
        after an accepted queue wait. No new wait, timeout or worker is invented.
        """
        self._off_loop()
        self._active(deadline_ns)
        with self._mutex:
            if self._closed:
                raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_DATA_CLOSED")
            if self._capturing:
                raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_CAPTURE_IN_PROGRESS")
            captured = self._captured
            if captured is None:
                self._capturing = True
        if captured is not None:
            return self.read_data(deadline_ns=deadline_ns)
        try:
            try:
                candidate = self._store.startup_call(
                    lambda owner, writer: self._snapshot(owner, writer, deadline_ns)
                )
            except (ConfigurationUnavailableError, WriterClosedError) as error:
                raise OllamaCurrentSettingsHeldError(
                    "OLLAMA_SETTINGS_CAPTURE_UNAVAILABLE"
                ) from error
            self._active(deadline_ns)
            self._current_owner(candidate)
            with self._mutex:
                if self._closed:
                    raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_DATA_CLOSED")
                self._captured = candidate
            return candidate.data
        finally:
            with self._mutex:
                self._capturing = False  # Only after the original startup call has returned.

    def read_data(self, *, deadline_ns: int) -> OllamaSettingsData:
        """Fresh native metadata check, not a cached current/HUMAN verdict."""
        self._off_loop()
        self._active(deadline_ns)
        with self._mutex:
            captured = self._captured
        if captured is None:
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_NOT_CAPTURED")
        if captured.clock is not self._clock or captured.owner.clock is not self._clock:
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_NATIVE_OWNER_CHANGED")
        try:
            observed = self._store.observe_configuration(
                captured.generation, deadline_ns=deadline_ns
            )
        except (WriterClosedError, ValueError) as error:
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_RECHECK_UNAVAILABLE") from error
        self._active(deadline_ns)
        if observed is None:
            # Unavailable metadata is never physical retirement or permission.
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_RECHECK_UNAVAILABLE")
        self._current_owner(captured)
        if observed != captured.generation:
            raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_GENERATION_CHANGED")
        with self._mutex:
            if self._closed or self._captured is not captured:
                raise OllamaCurrentSettingsHeldError("OLLAMA_SETTINGS_DATA_CLOSED")
        return captured.data

    def close(self) -> None:
        """Revoke only this borrowed reader; no Store/job retirement is claimed."""
        with self._mutex:
            self._closed = True
            self._captured = None
