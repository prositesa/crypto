"""C5 actual Core-owned HUMAN settings projection, private file and journal binding.

The core.sock listener owns native portal identity. This owner never accepts a
caller UID, actor, authenticated flag, provider credential or authority DTO.
BRAIN_ADMIN is durable before the file and in-memory effect. A missing, stale,
tampered or uncertain materialization refuses rather than inventing a replay.
B7 account/sign-in actions follow the same order: every check is pure and runs
first, then the fsynced BRAIN_ADMIN record, then the effect (journal state, relay).
Every account-scoped record carries the terms chip shown for that account's plan;
brain.account.add journals the plan itself (record version2).
Only brain.provider.enable writes true, after the terms/account/model checks, and
no brain.roles.set may leave an enabled provider without its forecaster model.
brain.test requires its concrete Core canary owner; an absent owner still refuses.
brain.cli.activate (B10 release owner) remains unavailable. The explicit
discussion read serves only the bound, verified journal history.
"""

from __future__ import annotations

import asyncio
import fcntl
import json
import os
import stat
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator

from trader.agent.brain.accounts import (
    SWITCH_MIN_NS,
    AccountBook,
    account_id_of,
    signin_session_id_of,
)
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.readviews import BrainReadProjection, ReadViewRefusedError
from trader.agent.brain.runtime import BrainRuntime, InstallationHeldError, RuntimeRefusedError
from trader.agent.brain.settings import BrainSettings, ProviderBudget
from trader.config.brain_keys import (
    AI_BOOK,
    AI_EARLY_CADENCE_S,
    AI_EARLY_CYCLE_OFFSET_S,
    AI_EARLY_ENABLED,
    AI_EARLY_FORECAST_DEADLINE_S,
    AI_EARLY_HORIZONS_S,
    AI_EARLY_SYMBOLS,
    AI_MAX_CONCURRENT_CALLS,
    CALL_CAP_KEYS,
    DAILY_WEIGHT_H_KEYS,
    ENSEMBLE_POOL_MIN_OK,
    EPISODE_MAX_REPAIR,
    MIN_GAP_KEYS,
    MODEL_KEYS,
    P9_H_KEYS,
    PARALLEL_KEYS,
    RAMP_KEYS,
    AiBook,
)
from trader.config.errors import ConfigError
from trader.config.keys import PROVIDER_ENABLED_KEYS, default_registry
from trader.config.registry import DefaultKind
from trader.config.settings import Settings
from trader.config.vocab import AiReach, KeyClass
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_account_operation import AccountOperationOwner
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import API_KEY_PROVIDERS, ProviderId, TermsStatus, terms_of
from trader_domain.brain_ids import MAX_INT64, Sha256Hex
from trader_domain.brain_portal_view import (
    PortalDiscussionView,
    PortalLastState,
    PortalRead,
    PortalSignIn,
    PrivateProjectionRefusedError,
)
from trader_domain.brain_records import (
    GENESIS_HASH,
    AdminVerb,
    BrainAdminRecord,
    BrainAdminRecordV2,
    FinalDecisionOrigin,
    ProviderBookState,
    SwitchReason,
    read_entry,
)
from trader_domain.brain_wire import SIGNIN_FINAL_STATES, SignInStart
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from trader.agent.brain.accounts import AccountRow
    from trader.config.registry import AnyKey, Key, Registry
    from trader.sys.service.brain_canary import HumanCanaryOwner
    from trader.sys.service.brain_portal_view import BrainPortalProjection
    from trader_domain.brain_records import JournalEntry

_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_READ = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
_TEMP = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
_FILE_MODE = 0o600
_PARENT_MODE = 0o700
_MAX_BYTES = 64 * 1024
_NAME = "settings.json"
_SUPPORTED = frozenset(
    {
        AdminVerb.CYCLE_SET,
        AdminVerb.ROLES_SET,
        AdminVerb.PROVIDER_DISABLE,
        AdminVerb.PROVIDER_ENABLE,
    }
)
# ACCOUNT_ACTIVATE is deliberately absent: only BrainAdmin._activate writes it.
_GENERIC_ACTIONS = frozenset(
    {
        AdminVerb.ACCOUNT_ADD,
        AdminVerb.ACCOUNT_REMOVE,
        AdminVerb.ACCOUNT_SIGNOUT,
        AdminVerb.SIGNIN_START,
        AdminVerb.SIGNIN_CANCEL,
    }
)
# Settings verbs after which an enabled provider must still name its forecaster model.
_MODEL_BOUND = frozenset({AdminVerb.PROVIDER_ENABLE, AdminVerb.ROLES_SET})
_SWITCH_TARGET_STATES = frozenset({ProviderBookState.OK, ProviderBookState.OK_WARN})
_UNUSABLE_STATES = frozenset(
    {ProviderBookState.DISABLED, ProviderBookState.NOT_INSTALLED, ProviderBookState.UNAVAILABLE}
)
_V1_CODES = frozenset(
    {
        "CAPABILITY_UNAVAILABLE",
        "STALE_SETTINGS",
        "SETTINGS_REFUSED",
        "PENDING_OR_BROKEN",
        "CALLS_BUSY",
    }
)
_RUNTIME_CODES: MappingProxyType[str, aw.RefusalCodeV2] = MappingProxyType(
    {
        "CONFIGURATION_CALLS_BUSY": "CALLS_BUSY",
        "RUNNER_UNAVAILABLE": "RUNNER_UNAVAILABLE",
        "SIGNIN_REFUSED": "SIGNIN_REFUSED",
        "ACCOUNT_CONTEXT_UNAVAILABLE": "PENDING_OR_BROKEN",
        "LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED": "PENDING_OR_BROKEN",
    }
)
_CANARY_CODES: MappingProxyType[str, aw.RefusalCodeV2] = MappingProxyType(
    {
        "CANARY_OWNER_UNAVAILABLE": "CAPABILITY_UNAVAILABLE",
        "CANARY_SETTINGS_UNAVAILABLE": "SETTINGS_REFUSED",
        "CANARY_CALLS_BUSY": "CALLS_BUSY",
        "PROVIDER_DISABLED": "ACCOUNT_REFUSED",
        "ACTIVE_ACCOUNT_REQUIRED": "ACCOUNT_REFUSED",
        "CONFIGURED_MODEL_REQUIRED": "MODEL_REQUIRED",
        "SIGNED_IN_CONTEXT_REQUIRED": "SIGNIN_REFUSED",
        "STATUS_OPERATION_IN_PROGRESS": "CALLS_BUSY",
        "INSTALLATION_UNAVAILABLE": "RUNNER_UNAVAILABLE",
    }
)
_LEGACY_CYCLE_KEYS = (
    AI_EARLY_ENABLED,
    AI_EARLY_CADENCE_S,
    AI_MAX_CONCURRENT_CALLS,
    *CALL_CAP_KEYS.values(),
    *MIN_GAP_KEYS.values(),
    *PARALLEL_KEYS.values(),
    *RAMP_KEYS.values(),
)
_CYCLE_KEYS = (
    *_LEGACY_CYCLE_KEYS,
    AI_EARLY_SYMBOLS,
    AI_EARLY_CYCLE_OFFSET_S,
    AI_EARLY_FORECAST_DEADLINE_S,
    AI_EARLY_HORIZONS_S,
    EPISODE_MAX_REPAIR,
    ENSEMBLE_POOL_MIN_OK,
    *DAILY_WEIGHT_H_KEYS,
)
_LEGACY_ALLOWED = MappingProxyType(
    {key.name: key for key in (*_LEGACY_CYCLE_KEYS, *MODEL_KEYS.values(), *PROVIDER_ENABLED_KEYS)}
)
_ALLOWED = MappingProxyType(
    {key.name: key for key in (*_CYCLE_KEYS, AI_BOOK, *MODEL_KEYS.values(), *PROVIDER_ENABLED_KEYS)}
)
_sync = os.fsync
_write = os.write


class SettingsRefusedError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("BRAIN_SETTINGS_REFUSED")


class ActionRefusedError(ValueError):
    """A pure precheck refusal: nothing was journaled and no effect happened."""

    def __init__(self, code: aw.RefusalCodeV2) -> None:
        super().__init__(code)
        self.code: aw.RefusalCodeV2 = code


class _DocumentV1(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", revalidate_instances="always"
    )
    v: int = Field(strict=True, ge=1, le=1)
    generation: int = Field(strict=True, ge=1, le=MAX_INT64)
    record_hash: Sha256Hex
    base_sha256: Sha256Hex
    values: tuple[aw.SettingChange, ...] = Field(max_length=128)

    @field_validator("values")
    @classmethod
    def sorted_unique(cls, values: tuple[aw.SettingChange, ...]) -> tuple[aw.SettingChange, ...]:
        keys = tuple(row.key for row in values)
        if keys != tuple(sorted(set(keys))):
            raise ValueError("canonical settings order")
        return values


class _DocumentV2(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", revalidate_instances="always"
    )
    v: int = Field(strict=True, ge=2, le=2)
    generation: int = Field(strict=True, ge=1, le=MAX_INT64)
    record_hash: Sha256Hex
    base_sha256: Sha256Hex
    values: tuple[aw.SettingChangeV2, ...] = Field(max_length=128)

    @field_validator("values")
    @classmethod
    def sorted_unique(
        cls, values: tuple[aw.SettingChangeV2, ...]
    ) -> tuple[aw.SettingChangeV2, ...]:
        keys = tuple(row.key for row in values)
        if keys != tuple(sorted(set(keys))):
            raise ValueError("canonical settings order")
        return values

    journal_base_revision: int = Field(strict=True, ge=1, le=2)


def _value[T](settings: Settings, key: Key[T], *, registry: Registry | None = None) -> T:
    selected = default_registry() if registry is None else registry
    value = settings.get(key)
    # Every read still enters the actual registry's strict native value validator.
    return cast("T", selected.parse_value(key, json.dumps(value)))


def snapshot(settings: Settings) -> tuple[BrainSettings, dict[tuple[ProviderId, str], str]]:
    """A fresh validated code registry per public snapshot, not per value."""
    return _snapshot(settings, registry=default_registry())


def _snapshot(
    settings: Settings, *, registry: Registry
) -> tuple[BrainSettings, dict[tuple[ProviderId, str], str]]:
    if type(settings) is not Settings:
        raise RuntimeRefusedError("NATIVE_SETTINGS_REQUIRED")
    budgets = []
    for provider in MIN_GAP_KEYS:
        caps = [
            _value(settings, CALL_CAP_KEYS[provider, period], registry=registry)
            for period in ("max_calls_hour", "max_calls_5h", "max_calls_day")
        ]
        week_key = CALL_CAP_KEYS[provider, "max_calls_week"]
        week = (
            None
            if settings.get_optional(week_key) is None
            else _value(settings, week_key, registry=registry)
        )
        hour, five_hours, day = caps
        budgets.append(
            ProviderBudget(
                provider,
                hour,
                five_hours,
                day,
                week,
                _value(settings, MIN_GAP_KEYS[provider], registry=registry),
                _value(settings, RAMP_KEYS[provider], registry=registry),
                _value(settings, PARALLEL_KEYS[provider], registry=registry),
            )
        )
    enabled = frozenset(
        (
            provider
            for provider, key in zip(ProviderId, PROVIDER_ENABLED_KEYS, strict=True)
            if _value(settings, key, registry=registry)
        )
    )
    if not enabled <= frozenset(MIN_GAP_KEYS):
        raise RuntimeRefusedError("PROVIDER_BUDGET_UNAVAILABLE")
    models = {
        (provider, role): _value(settings, key, registry=registry)
        for (provider, role), key in MODEL_KEYS.items()
        if settings.get_optional(key) is not None
    }
    return (
        BrainSettings(
            tuple(budgets),
            enabled,
            _value(settings, AI_MAX_CONCURRENT_CALLS, registry=registry),
            _value(settings, AI_EARLY_CADENCE_S, registry=registry),
            5 * 1000,
        ),
        models,
    )


def _scope(revision: int) -> Mapping[str, AnyKey]:
    if type(revision) is not int or revision not in {1, 2}:
        raise SettingsRefusedError
    return _LEGACY_ALLOWED if revision == 1 else _ALLOWED


def _overrides(
    values: tuple[aw.SettingChange | aw.SettingChangeV2, ...],
    *,
    registry: Registry,
    revision: int = 2,
) -> dict[str, aw.SettingValueV2]:
    allowed = _scope(revision)
    result: dict[str, aw.SettingValueV2] = {}
    for row in values:
        key = allowed.get(row.key)
        if key is None or key.cls is not KeyClass.H:
            raise SettingsRefusedError
        rule = registry.rule_for(key.name)
        if rule is None or rule.ai_reach is not AiReach.NEVER:
            raise SettingsRefusedError
        if row.value is None:
            if key.default.kind is not DefaultKind.OPTIONAL_UNSET:
                raise SettingsRefusedError
        else:
            native = registry.parse_value(key, json.dumps(row.value))
            if key in DAILY_WEIGHT_H_KEYS:
                raw = registry.adapter(key).dump_json(native, warnings="error")
                aw.SettingChangeV2.model_validate_json(
                    canonical_bytes({"key": row.key, "value": loads_strict(raw)}), strict=True
                )
            else:
                aw.SettingChangeV2.model_validate({"key": row.key, "value": native}, strict=True)
        # Enable rows are booleans only; the registry check keeps never-true providers
        # false, and BrainAdmin._changes lets only brain.provider.enable write true.
        if key in PROVIDER_ENABLED_KEYS and type(row.value) is not bool:
            raise SettingsRefusedError
        result[row.key] = row.value
    return result


def _merged(
    base: Settings, values: tuple[aw.SettingChange | aw.SettingChangeV2, ...], *, registry: Registry
) -> Settings:
    if type(base) is not Settings:
        raise SettingsRefusedError
    current = dict(base.values)
    for name, value in _overrides(values, registry=registry).items():
        if value is None:
            current.pop(name, None)
        else:
            current[name] = value
    result = Settings(base.bootstrap, MappingProxyType(current), base.versions)
    _snapshot(result, registry=registry)  # same actual native validators for every value
    return result


def _rows(values: dict[str, aw.SettingValueV2]) -> tuple[aw.SettingChangeV2, ...]:
    return tuple(
        aw.SettingChangeV2.model_validate({"key": name, "value": values[name]}, strict=True)
        for name in sorted(values)
    )


def _scalar_rows(values: dict[str, aw.SettingValueV2]) -> tuple[aw.SettingChange, ...]:
    return tuple(
        aw.SettingChange.model_validate({"key": name, "value": values[name]}, strict=True)
        for name in sorted(values)
    )


def _effective(
    base: Settings,
    values: tuple[aw.SettingChange | aw.SettingChangeV2, ...],
    *,
    registry: Registry,
    revision: int = 2,
) -> dict[str, aw.SettingValueV2]:
    allowed = _scope(revision)
    _overrides(values, registry=registry, revision=revision)
    merged = _merged(base, values, registry=registry)
    result: dict[str, aw.SettingValueV2] = {}
    for name, key in allowed.items():
        if (key is AI_BOOK or key in DAILY_WEIGHT_H_KEYS) and not any(
            row.key == name for row in values
        ):
            continue  # Existing settings bytes and hashes exclude the unset book.
        value = merged.get_optional(key)
        if value is not None:
            if key in DAILY_WEIGHT_H_KEYS:
                raw = registry.adapter(key).dump_json(value, warnings="error")
                value = registry.parse_value(key, raw.decode("utf-8"))
                raw = registry.adapter(key).dump_json(value, warnings="error")
                value = loads_strict(raw)
            else:
                value = registry.parse_value(key, json.dumps(value))
        result[name] = aw.SettingChangeV2.model_validate(
            {"key": name, "value": value}, strict=True
        ).value
    return result


def _private(info: os.stat_result) -> bool:
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.geteuid()
        and stat.S_IMODE(info.st_mode) == _FILE_MODE
        and info.st_nlink == 1
    )


def _require(*, condition: bool) -> None:
    if not condition:
        raise SettingsRefusedError


def _load_document(body: bytes, *, registry: Registry) -> _DocumentV1 | _DocumentV2:
    raw = loads_strict(body)
    if type(raw) is not dict or type(raw.get("v")) is not int:
        raise SettingsRefusedError
    document: _DocumentV1 | _DocumentV2
    if raw["v"] == 1:
        document = _DocumentV1.model_validate_json(body, strict=True)
    elif raw["v"] == aw.PRIVATE_ADMIN_READER_REVISION:
        document = _DocumentV2.model_validate_json(body, strict=True)
    else:
        raise SettingsRefusedError
    _require(condition=canonical_bytes(document.model_dump(mode="python")) == body)
    _overrides(document.values, registry=registry, revision=document.v)
    return document


def _write_all(fd: int, body: bytes) -> None:
    offset = 0
    while offset < len(body):
        written = _write(fd, body[offset:])
        if written <= 0:
            raise OSError("settings write refused")
        offset += written


def _abort_check(abort: Callable[[], None] | None) -> None:
    if abort is not None:
        abort()  # Abort only; callback return values never validate any state.


class SettingsFile:
    """One actual FD/flock owner; file acknowledgement follows file+directory fsync.

    The private brain directory is supplied by the native Core factory. A unit
    directory under uid1000 proves mechanics only, not IMAGE CoreUID provisioning.
    Failed publication latches; reopen must bind exact file to the journal before
    any setting can be used. No rollback/truncate/repair/secret read occurs.
    """

    def __init__(self, directory: Path, journal: BrainJournal, base: Settings) -> None:
        if (
            type(journal) is not BrainJournal
            or type(base) is not Settings
            or not directory.is_absolute()
        ):
            raise SettingsRefusedError
        # Code-key schemas are immutable for this owner. Build/validate them once;
        # still parse every value on every transaction. No process-global cache.
        self._registry = default_registry()
        self._path = directory
        self._journal = journal
        self._base = Settings(
            base.bootstrap,
            MappingProxyType(dict(base.values)),
            MappingProxyType(dict(base.versions)),
        )
        self._base_digest = canonical_sha256(self.effective_values(()))
        self._legacy_base_digest = canonical_sha256(
            _effective(self._base, (), registry=self._registry, revision=1)
        )
        self._journal_base_revision = 2
        self._fd: int | None = None
        self._broken = False
        self._sequence = 0
        self.document: _DocumentV1 | _DocumentV2 | None = None
        self._body: bytes | None = None
        self._identity: tuple[int, int] | None = None
        try:
            self._fd = os.open(directory, _DIRECTORY)
            self._parent()
            fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            body, identity = self._read()
            if body is not None:
                self.document = _load_document(body, registry=self._registry)
                self._journal_base_revision = (
                    self.document.journal_base_revision
                    if isinstance(self.document, _DocumentV2)
                    else 1
                )
            self._body, self._identity = body, identity
            self.check()
            _sync(self._fd)
        except BaseException:
            self.close()
            raise

    @property
    def base_digest(self) -> str:
        return self._base_digest

    @property
    def values(self) -> tuple[aw.SettingChange | aw.SettingChangeV2, ...]:
        return () if self.document is None else self.document.values

    @property
    def digest(self) -> str:
        return canonical_sha256(
            _effective(
                self._base, self.values, registry=self._registry, revision=self.storage_revision
            )
        )

    @property
    def current_digest(self) -> str:
        return canonical_sha256(self.effective_values(self.values))

    @property
    def storage_revision(self) -> Literal[1, 2]:
        return 1 if isinstance(self.document, _DocumentV1) else 2

    @property
    def generation(self) -> int:
        return 0 if self.document is None else self.document.generation

    @property
    def record_hash(self) -> str:
        return GENESIS_HASH if self.document is None else self.document.record_hash

    def effective_values(
        self, values: tuple[aw.SettingChange | aw.SettingChangeV2, ...]
    ) -> dict[str, aw.SettingValueV2]:
        return _effective(self._base, values, registry=self._registry)

    def cycle_values(self) -> dict[str, aw.SettingValueV2]:
        """Actual HUMAN code-key inputs used by the original cycle, with the same owner."""
        self.check()
        values = self.effective_values(self.values)
        for key in P9_H_KEYS:
            raw = self._registry.adapter(key).dump_json(self._base.get(key), warnings="error")
            self._registry.parse_value(key, raw.decode("utf-8"))
            row = aw.SettingChangeV2.model_validate_json(
                canonical_bytes({"key": key.name, "value": loads_strict(raw)}), strict=True
            )
            values[key.name] = row.value
        return values

    def current_paper_origin(self) -> FinalDecisionOrigin | None:
        """Capture the original checked HUMAN setting without deriving live capability."""
        self.check()
        if self.generation == 0 or not any(
            row.key == AI_BOOK.name and row.value == AiBook.PAPER.value for row in self.values
        ):
            return None
        return FinalDecisionOrigin(
            settings_generation=self.generation,
            settings_record_hash=self.record_hash,
            settings_sha256=self.current_digest,
        )

    def preview(
        self, values: tuple[aw.SettingChange | aw.SettingChangeV2, ...]
    ) -> tuple[BrainSettings, dict[tuple[ProviderId, str], str]]:
        return _snapshot(
            _merged(self._base, values, registry=self._registry), registry=self._registry
        )

    def validate_values(self, values: tuple[aw.SettingChange | aw.SettingChangeV2, ...]) -> None:
        _overrides(values, registry=self._registry)

    def validate_base(self, base: Settings) -> None:
        _require(
            condition=canonical_sha256(_effective(base, (), registry=self._registry))
            == self._base_digest
        )

    def _parent(self) -> int:
        fd = self._fd
        if fd is None or self._broken or self._path.resolve(strict=True) != self._path:
            raise SettingsRefusedError
        held, current = os.fstat(fd), self._path.lstat()
        if (
            (held.st_dev, held.st_ino) != (current.st_dev, current.st_ino)
            or not stat.S_ISDIR(held.st_mode)
            or held.st_uid != os.geteuid()
            or stat.S_IMODE(held.st_mode) != _PARENT_MODE
        ):
            raise SettingsRefusedError
        return fd

    def _read(self) -> tuple[bytes | None, tuple[int, int] | None]:
        fd = self._parent()
        try:
            opened = os.open(_NAME, _READ, dir_fd=fd)
        except FileNotFoundError:
            return None, None
        try:
            before = os.fstat(opened)
            if not _private(before) or not 0 < before.st_size <= _MAX_BYTES:
                raise SettingsRefusedError
            body = os.read(opened, _MAX_BYTES + 1)
            after = os.fstat(opened)
            current = os.stat(_NAME, dir_fd=fd, follow_symlinks=False)
            identity = before.st_dev, before.st_ino
            if (
                len(body) != before.st_size
                or len(body) > _MAX_BYTES
                or (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
                != (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
                or (current.st_dev, current.st_ino) != identity
                or not _private(after)
                or not _private(current)
            ):
                raise SettingsRefusedError
            _sync(opened)
            return body, identity
        finally:
            os.close(opened)

    def check(self, *, abort: Callable[[], None] | None = None) -> None:
        _abort_check(abort)
        self._parent()
        _abort_check(abort)
        if self._read() != (self._body, self._identity):
            raise SettingsRefusedError
        _abort_check(abort)
        last = None
        count = 0
        previous = (
            self._legacy_base_digest if self._journal_base_revision == 1 else self._base_digest
        )
        entries = BrainJournal.replay(self._journal)
        _abort_check(abort)
        for entry in entries:
            _abort_check(abort)
            raw = entry.line()
            _abort_check(abort)
            native = read_entry(raw)
            _abort_check(abort)
            record = native.record
            if type(record) is BrainAdminRecord and record.verb in _SUPPORTED:
                if record.before_sha256 != previous:
                    raise SettingsRefusedError
                last = native
                count += 1
                previous = record.after_sha256
        if last is None:
            if self.document is not None:
                raise SettingsRefusedError
        elif (
            self.document is None
            or self.document.base_sha256
            != (self._legacy_base_digest if self.storage_revision == 1 else self._base_digest)
            or (self.document.record_hash, self.document.generation, self.digest)
            != (last.record_hash, count, previous)
        ):
            raise SettingsRefusedError
        _abort_check(abort)

    def publish(
        self, values: tuple[aw.SettingChange | aw.SettingChangeV2, ...], record_hash: str
    ) -> None:
        """Only BrainAdmin calls this after append. Failures cannot acknowledge effect."""
        fd = self._parent()
        document = _DocumentV2(
            v=2,
            generation=self.generation + 1,
            record_hash=record_hash,
            base_sha256=self._base_digest,
            values=_rows({row.key: row.value for row in values}),
            journal_base_revision=self._journal_base_revision,
        )
        body = canonical_bytes(document.model_dump(mode="python"))
        if len(body) > _MAX_BYTES:
            raise SettingsRefusedError
        self.validate_values(values)
        self._sequence += 1
        name = f".settings.{os.getpid()}.{self._sequence}"
        opened: int | None = None
        owned: tuple[int, int] | None = None
        try:
            opened = os.open(name, _TEMP, _FILE_MODE, dir_fd=fd)
            info = os.fstat(opened)
            owned = info.st_dev, info.st_ino
            os.fchmod(opened, _FILE_MODE)
            _write_all(opened, body)
            _sync(opened)
            self._parent()
            _require(condition=self._read() == (self._body, self._identity))
            temp = os.stat(name, dir_fd=fd, follow_symlinks=False)
            _require(condition=(temp.st_dev, temp.st_ino) == owned and _private(temp))
            os.replace(name, _NAME, src_dir_fd=fd, dst_dir_fd=fd)
            _sync(fd)
            _require(condition=self._read() == (body, owned))
            self.document, self._body, self._identity = document, body, owned
            self.check()
        except BaseException:
            self._broken = True
            raise
        finally:
            if opened is not None:
                os.close(opened)
            try:
                left = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                if owned == (left.st_dev, left.st_ino):
                    os.unlink(name, dir_fd=fd)

    def close(self) -> None:
        fd, self._fd = self._fd, None
        if fd is not None:
            os.close(fd)


def _shown_terms(row: AccountRow) -> TermsStatus | None:
    """The terms chip the portal shows for this account now: its plan's register row.

    A version1 add journaled no plan, and a plan the register no longer lists has no
    row: what was shown at the add is then all there is (brain.provider.enable refuses
    that second case itself). Shown, never a gate on its value (AP-40).
    """
    register = None if row.plan is None else terms_of(row.provider_id, row.plan)
    return row.terms_status if register is None else register.status


@dataclass(frozen=True, slots=True, repr=False)
class SignInObservation:
    """One private projection and its original nonsecret row wake; no browser queue."""

    as_of_utc_ns: int
    signin: PortalSignIn | None
    changed: asyncio.Event
    terminal: bool
    code_submissions: int


@dataclass(frozen=True)
class _PortalBinding:
    projection: BrainPortalProjection

    @classmethod
    def of(
        cls, projection: BrainPortalProjection, runtime: BrainRuntime, files: SettingsFile
    ) -> _PortalBinding:
        """Composition: the projection must read this admin's runtime and settings file."""
        if (
            projection._runtime is not runtime  # noqa: SLF001 -- Same actual projection/runtime owner.
            or projection._files is not files  # noqa: SLF001 -- Same actual settings resource owner.
        ):
            raise PrivateProjectionRefusedError
        value = cls(projection)
        value.check()
        return value

    def check(self) -> None:
        self.projection._check()  # noqa: SLF001 -- Preserve actual resource and coherent configuration validation.

    def read(
        self, request: aw.AdminPortalReadV2 | aw.AdminPortalSnapshotReadV2
    ) -> aw.AdminPortalStateV2 | aw.AdminPortalSnapshotStateV2:
        self.check()
        provider_state: PortalLastState | None = None
        try:
            if isinstance(request, aw.AdminPortalSnapshotReadV2):
                view, provider_state = self.projection.read_snapshot(request.query)
            else:
                view = self.projection.read(request.query)
        except BaseException as primary:
            try:
                self.check()
            except (
                OSError,
                ValueError,
                TypeError,
                SettingsRefusedError,
                JournalBrokenError,
                RuntimeRefusedError,
            ):
                BaseException.add_note(primary, "PRIVATE_SOURCE_POSTCHECK_REFUSED")
            raise
        self.check()
        if isinstance(request, aw.AdminPortalSnapshotReadV2):
            return aw.AdminPortalSnapshotStateV2(
                v=2,
                request_id=request.request_id,
                verb="brain.reply",
                projection="private-portal/v2",
                query=request.query,
                view=view,
                provider_state=provider_state,
            )
        return aw.AdminPortalStateV2(
            v=2,
            request_id=request.request_id,
            verb="brain.reply",
            projection="private-portal/v1",
            query=request.query,
            view=view,
        )

    def signin_observation(self, request: aw.AdminSignInSubscribeV2) -> SignInObservation:
        # Capture BEFORE the synchronous source read. Mutation rotates and sets this event.
        changed = self.projection._runtime.signin_changed(request.session_id)  # noqa: SLF001 -- The bound original runtime owns this scoped wake.
        self.check()
        view = self.projection.read(
            PortalRead(
                provider_id=request.provider_id,
                account_id=request.account_id,
                session_id=request.session_id,
            )
        )
        self.check()
        code_submissions = self.projection._runtime.signin_code_submissions(  # noqa: SLF001 -- Same exact original row as the synchronous scoped projection.
            request.provider_id, request.account_id, request.session_id
        )
        if changed is None or code_submissions is None:
            raise ActionRefusedError("SIGNIN_REFUSED")
        signin = self.projection.signin_display(view.signin)
        return SignInObservation(
            view.as_of_utc_ns,
            signin,
            changed,
            signin is None or signin.state in SIGNIN_FINAL_STATES,
            code_submissions,
        )


class BrainAdmin:
    """Synchronous event-loop transaction: native portal listener is its sole IPC caller."""

    def __init__(
        self,
        base: Settings,
        runtime: BrainRuntime,
        files: SettingsFile,
        *,
        contexts: AccountContextPublisher | None = None,
    ) -> None:
        if type(runtime) is not BrainRuntime or type(files) is not SettingsFile:
            raise SettingsRefusedError
        if contexts is not None and (
            type(contexts) is not AccountContextPublisher
            or contexts.clock is not runtime.clock
            or contexts.journal is not runtime.journal
        ):
            raise SettingsRefusedError
        self._runtime, self._files = runtime, files
        self._contexts = contexts
        self._account_operations: AccountOperationOwner | None = None
        self._cycle_wake: Callable[[], None] | None = None
        self._portal: _PortalBinding | None = None
        self._discussion: BrainReadProjection | None = None
        self._canary: HumanCanaryOwner | None = None
        self._canary_event: asyncio.Event | None = None
        files.validate_base(base)
        files.check()
        runtime.configure(*files.preview(files.values))

    def bind_cycle_wake(self, wake: Callable[[], None]) -> None:
        """Core composition only; notification conveys no context/peer authority."""
        if self._cycle_wake is not None or not callable(wake):
            raise SettingsRefusedError
        self._cycle_wake = wake

    def bind_canary_event(self, event: asyncio.Event) -> None:
        """Settings notification only; it carries no account or launch authority."""
        if type(event) is not asyncio.Event or self._canary_event is not None:
            raise SettingsRefusedError
        self._canary_event = event

    def bind_portal_projection(self, projection: BrainPortalProjection) -> None:
        """Bind the one actual projection after the original settings configure."""
        if self._portal is not None:
            raise PrivateProjectionRefusedError
        self._portal = _PortalBinding.of(projection, self._runtime, self._files)

    def bind_discussion_projection(self, projection: BrainReadProjection) -> None:
        """Bind the single discussion projection seeded from this owner's verified journal."""
        if self._discussion is not None or type(projection) is not BrainReadProjection:
            raise PrivateProjectionRefusedError
        tail, _, _ = self._runtime.journal.tail_from(
            projection.entry_count, projection.source_tip_hash
        )
        if tail:
            raise PrivateProjectionRefusedError
        self._discussion = projection

    def bind_canary(self, owner: HumanCanaryOwner) -> None:
        from trader.sys.service.brain_canary import HumanCanaryOwner  # noqa: PLC0415 -- Concrete same-package binding after BrainAdmin/SettingsFile finish importing.

        if self._canary is not None or type(owner) is not HumanCanaryOwner:
            raise SettingsRefusedError
        HumanCanaryOwner.check_binding(owner, self._runtime, self._files, self._contexts)
        self._canary = owner

    def _state(self, request_id: str, *, version: int, applied: bool = False) -> aw.AdminReply:
        self._files.check()
        values = self._files.effective_values(self._files.values)
        if version == 1:
            if any(type(value) is tuple for value in values.values()):
                return self._refused(request_id, "CAPABILITY_UNAVAILABLE", version=version)
            return aw.AdminState(
                v=1,
                request_id=request_id,
                verb="brain.reply",
                state="APPLIED" if applied else "CURRENT",
                generation=self._files.generation,
                settings_sha256=self._files.current_digest,
                journal_hash=self._files.record_hash,
                values=_scalar_rows(values),
                dispatch_capability="UNVERIFIED",
            )
        return aw.AdminStateV2(
            v=2,
            request_id=request_id,
            verb="brain.reply",
            state="APPLIED" if applied else "CURRENT",
            generation=self._files.generation,
            settings_sha256=self._files.current_digest,
            journal_hash=self._files.record_hash,
            values=_rows(values),
            dispatch_capability="UNVERIFIED",
            storage_revision=self._files.storage_revision,
            settings_revision=2,
        )

    def _changes(
        self, request: aw.AdminWrite | aw.AdminWriteV2
    ) -> tuple[aw.SettingChange | aw.SettingChangeV2, ...]:
        current = {row.key: row.value for row in self._files.values}
        if request.verb in {AdminVerb.PROVIDER_DISABLE, AdminVerb.PROVIDER_ENABLE}:
            if request.provider_id is None or request.changes:
                raise ValueError("SETTINGS_INPUT_REFUSED")
            key = PROVIDER_ENABLED_KEYS[list(ProviderId).index(request.provider_id)]
            current[key.name] = request.verb is AdminVerb.PROVIDER_ENABLE
        else:
            if not request.changes:
                raise ValueError("SETTINGS_INPUT_REFUSED")
            if request.verb is AdminVerb.CYCLE_SET:
                if request.provider_id is not None:
                    raise ValueError("SETTINGS_INPUT_REFUSED")
                allowed = {key.name for key in _CYCLE_KEYS}
                if isinstance(request, aw.AdminWriteV2):
                    allowed.add(AI_BOOK.name)
            else:
                if request.provider_id is None:
                    raise ValueError("SETTINGS_INPUT_REFUSED")
                allowed = {
                    key.name
                    for (provider, _role), key in MODEL_KEYS.items()
                    if provider is request.provider_id
                }
            for row in request.changes:
                if row.key not in allowed:
                    raise ValueError("SETTINGS_INPUT_REFUSED")
                current[row.key] = row.value
        values = _rows(current)
        try:
            self._files.validate_values(values)
        except SettingsRefusedError:
            # This validation is pure and precedes any journal/file/runtime effect.
            # Private file checks elsewhere still latch PENDING_OR_BROKEN.
            raise ValueError("SETTINGS_INPUT_REFUSED") from None
        return values

    def _test_request(self, native: aw.AdminWriteV2) -> aw.AdminReply:
        from trader.sys.service.brain_canary import HumanCanaryOwner  # noqa: PLC0415 -- Same concrete service owner, not an IPC callback or permission DTO.

        owner = self._canary
        if owner is None:
            raise ActionRefusedError("CAPABILITY_UNAVAILABLE")
        if native.provider_id is None or native.changes:
            raise ActionRefusedError("SETTINGS_REFUSED")
        try:
            SettingsFile.check(self._files)
            if native.if_settings_sha256 != self._files.current_digest:
                raise ActionRefusedError("STALE_SETTINGS")
            target = HumanCanaryOwner.prepare(owner, native.provider_id)
        except RuntimeRefusedError as error:
            code = _CANARY_CODES.get(error.code)
            if code is None:
                raise
            raise ActionRefusedError(code) from None
        row = AccountBook.of(self._runtime.journal).account(native.provider_id, target.account_id)
        if row is None or row.removed_utc_ns is not None:
            raise ActionRefusedError("ACCOUNT_REFUSED")
        record = BrainAdminRecord(
            at_utc_ns=self._runtime.clock.now_utc_ns(),
            verb=AdminVerb.TEST,
            actor="HUMAN",
            device_id=native.device_id,
            provider_id=native.provider_id,
            account_id=target.account_id,
            before_sha256=self._files.current_digest,
            after_sha256=self._files.current_digest,
            terms_status=_shown_terms(row),
            switch_reason=None,
            code_chars=None,
        )
        entry = self._runtime.journal.append(record)
        HumanCanaryOwner.submit(owner, entry)
        return self._state(native.request_id, version=native.v, applied=True)

    def _write_request(self, native: aw.AdminWrite | aw.AdminWriteV2) -> aw.AdminReply:
        if native.verb not in _SUPPORTED:
            return self._refused(native.request_id, "CAPABILITY_UNAVAILABLE", version=native.v)
        self._files.check()
        if native.if_settings_sha256 != self._files.current_digest:
            return self._refused(native.request_id, "STALE_SETTINGS", version=native.v)
        values = self._changes(native)
        effective = self._files.effective_values(values)
        if native.v == 1 and any(type(value) is tuple for value in effective.values()):
            return self._refused(native.request_id, "CAPABILITY_UNAVAILABLE", version=native.v)
        after = canonical_sha256(effective)
        if after == self._files.current_digest:
            return self._state(native.request_id, version=native.v)
        policy, models = self._files.preview(values)
        self._runtime.check_configuration(policy, models)
        account, terms = None, None
        if native.verb is AdminVerb.PROVIDER_ENABLE and native.provider_id is not None:
            account, terms = self._enable_terms(native.provider_id)
        if (
            native.verb in _MODEL_BOUND
            and native.provider_id in policy.enabled
            and (native.provider_id, "forecaster") not in models
        ):
            # Section 5.4: set before enable, and never unset while enabled.
            raise ActionRefusedError("MODEL_REQUIRED")
        record = BrainAdminRecord(
            at_utc_ns=self._runtime.clock.now_utc_ns(),
            verb=native.verb,
            actor="HUMAN",
            device_id=native.device_id,
            provider_id=native.provider_id,
            account_id=account,
            before_sha256=self._files.digest,
            after_sha256=after,
            terms_status=terms,
            switch_reason=None,
            code_chars=None,
        )
        entry = self._runtime.journal.append(record)
        self._files.publish(values, entry.record_hash)
        self._runtime.configure(policy, models)
        if self._canary_event is not None:
            self._canary_event.set()
        if self._cycle_wake is not None:
            self._cycle_wake()
        return self._state(native.request_id, version=native.v, applied=True)

    def _enable_terms(self, provider: ProviderId) -> tuple[str, TermsStatus]:
        """The terms chip of the active account's plan, read from the register NOW.

        A provider whose active account has no register row (no account, a legacy
        activation without brain.account.add, a removed account, a plan the register
        no longer lists) cannot be enabled (brain plan B7). The chip is shown, never
        a gate on its value (AP-40).
        """
        book = AccountBook.of(self._runtime.journal)
        active = book.current(provider, self._runtime.clock.now_utc_ns())
        row = None if active is None else book.account(provider, active.account_id)
        if row is None or row.removed_utc_ns is not None or row.terms_status is None:
            raise ActionRefusedError("TERMS_RECORD_REQUIRED")
        if row.plan is None:
            # A version1 add journaled no plan: its add-time chip is all that was shown.
            return row.account_id, row.terms_status
        register = terms_of(provider, row.plan)
        if register is None:
            raise ActionRefusedError("TERMS_RECORD_REQUIRED")
        return row.account_id, register.status

    def _lookup_accounts_digest(self, abort: Callable[[], None]) -> str:
        abort()
        book = AccountBook.of(self._runtime.journal, abort=abort)
        value = book.digest(abort=abort)
        abort()
        return value

    def _lookup_action_reply(
        self,
        native: aw.AdminActionV2,
        terminal: JournalEntry,
        *,
        applied: bool,
        abort: Callable[[], None],
    ) -> aw.AdminActionStateV2:
        reply = aw.AdminActionStateV2(
            v=2,
            request_id=native.request_id,
            verb="brain.action",
            action=native.verb,
            state="APPLIED" if applied else "DEFERRED",
            journal_hash=terminal.record_hash,
            accounts_sha256=self._lookup_accounts_digest(abort),
            provider_id=native.provider_id,
            account_id=native.account_id,
            session_id=None,
            effective_utc_ns=terminal.record.at_utc_ns if applied else None,
        )
        abort()
        return reply

    def _lookup_replay(self, native: aw.AdminActionV2) -> aw.AdminActionStateV2 | None:
        owner = self._account_operations
        if owner is None:
            raise ActionRefusedError("CAPABILITY_UNAVAILABLE")
        with owner._lookup_entry(native.provider_id) as (check, started, deadline):  # noqa: SLF001 -- Same bound Core purpose owner, not a caller proof.
            self._files.check(abort=check)
            retained = owner._retained_lookup_action(  # noqa: SLF001 -- Same one captured budget through full native prefix.
                native, check=check, started=started, deadline=deadline
            )
            check()
            if retained is None:
                return None
            terminal, applied = retained
            reply = self._lookup_action_reply(native, terminal, applied=applied, abort=check)
            check()
            return reply

    def _action_reply(
        self,
        native: aw.AdminActionV2 | aw.AdminSignInCodeV2,
        action: AdminVerb,
        entry_hash: str,
        *,
        account: str | None,
        session_id: str | None,
        effective: int | None,
        deferred: bool = False,
    ) -> aw.AdminActionStateV2:
        return aw.AdminActionStateV2(
            v=2,
            request_id=native.request_id,
            verb="brain.action",
            action=action,
            state="DEFERRED" if deferred else "APPLIED",
            journal_hash=entry_hash,
            accounts_sha256=AccountBook.of(self._runtime.journal).digest(),
            provider_id=native.provider_id,
            account_id=account,
            session_id=session_id,
            effective_utc_ns=effective,
        )

    def _action_target(
        self, native: aw.AdminActionV2, book: AccountBook, now: int
    ) -> tuple[str, TermsStatus | None, str | None]:
        """Pure prechecks of a generic action: (account, terms shown, sign-in session)."""
        runtime, provider = self._runtime, native.provider_id
        if native.verb is AdminVerb.ACCOUNT_ADD:
            register = None if native.plan is None else terms_of(provider, native.plan)
            if provider in API_KEY_PROVIDERS or register is None:
                raise ActionRefusedError("TERMS_RECORD_REQUIRED")
            return account_id_of(provider, runtime.journal.tip), register.status, None
        session_id = native.session_id
        if native.verb is AdminVerb.SIGNIN_CANCEL and session_id is not None:
            account = runtime.signin_account(provider, session_id)
        elif native.account_id is not None:
            account = native.account_id
        else:
            raise ActionRefusedError("ACCOUNT_REFUSED")
        row = book.account(provider, account)
        if row is None or (
            row.removed_utc_ns is not None
            and not (
                native.verb is AdminVerb.ACCOUNT_REMOVE
                and book.remove_retry_completion(provider, account) is not None
            )
        ):
            raise ActionRefusedError("ACCOUNT_REFUSED")
        terms = _shown_terms(row)
        if native.verb is AdminVerb.ACCOUNT_REMOVE:
            # The history stays forever; an account in effect or waiting cannot leave.
            bound = (book.current(provider, now), book.waiting(provider, now))
            if account in {row.account_id for row in bound if row is not None}:
                raise ActionRefusedError("ACCOUNT_REFUSED")
        elif native.verb is AdminVerb.ACCOUNT_SIGNOUT:
            runtime.runner_session(provider)
        elif native.verb is AdminVerb.SIGNIN_START:
            runtime.check_signin_start(provider)
            session_id = signin_session_id_of(provider, account, runtime.journal.tip)
        return account, terms, session_id

    def _publish_signin_context(
        self,
        native: aw.AdminActionV2,
        entry: JournalEntry,
        *,
        session_id: str,
        mint_tip: str,
    ) -> None:
        contexts, runtime = self._contexts, self._runtime
        if contexts is None:
            # Component-only compositions cannot launch an account through
            # production attestd, which independently requires this context.
            return
        provider, account = native.provider_id, native.account_id
        if account is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        row = AccountBook.of(runtime.journal).account(provider, account)
        account_add = (
            None
            if row is None
            else next(
                (
                    record
                    for record in runtime.journal.replay()
                    if record.record_hash == row.added_hash
                ),
                None,
            )
        )
        if account_add is None:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")
        # Mutable installation admission is not a publication-I/O failure.
        runner = runtime.check_signin_start(provider)
        try:
            contexts.publish_login(
                SignInStart(session_id=session_id, account_id=account),
                runner,
                account_add,
                entry,
                mint_tip=mint_tip,
            )
        except (OSError, ValueError, RuntimeError):
            runtime.refuse_configuration()
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE") from None

    def bind_account_operations(self, owner: AccountOperationOwner) -> None:
        if (
            type(owner) is not AccountOperationOwner
            or owner.runtime is not self._runtime
            or owner.contexts is not self._contexts
            or self._account_operations is not None
        ):
            raise SettingsRefusedError
        self._account_operations = owner

    def _action(self, native: aw.AdminActionV2) -> aw.AdminReply:  # noqa: C901, PLR0912 -- Durable metadata, retained outcome and physical DEFERRED ordering.
        if native.verb is AdminVerb.SIGNIN_START:
            self._runtime.check_account_operation_idle(native.provider_id)
        if native.verb is AdminVerb.ACCOUNT_ACTIVATE:
            return self._activate(native)
        if native.verb not in _GENERIC_ACTIONS:
            raise ActionRefusedError("CAPABILITY_UNAVAILABLE")
        runtime, provider = self._runtime, native.provider_id
        physical = native.verb in {AdminVerb.ACCOUNT_SIGNOUT, AdminVerb.ACCOUNT_REMOVE}
        if physical and self._account_operations is not None:
            reply = self._lookup_replay(native)
            if reply is not None:
                return reply
        self._files.check()
        if physical and self._account_operations is None:
            raise ActionRefusedError("CAPABILITY_UNAVAILABLE")
        if physical and self._account_operations is not None:
            self._account_operations.preflight(native)
        now = runtime.clock.now_utc_ns()
        book = AccountBook.of(runtime.journal)
        if native.verb is not AdminVerb.SIGNIN_CANCEL:
            runtime.check_context_retirement()
        mint_tip = runtime.journal.tip
        account, terms, session_id = self._action_target(native, book, now)
        candidate: BrainAdminRecord | BrainAdminRecordV2 = BrainAdminRecord(
            at_utc_ns=now,
            verb=native.verb,
            actor="HUMAN",
            device_id=native.device_id,
            provider_id=provider,
            account_id=account,
            before_sha256=GENESIS_HASH,
            after_sha256=GENESIS_HASH,
            terms_status=terms,
            switch_reason=None,
            code_chars=None,
        )
        if native.verb is AdminVerb.ACCOUNT_ADD:
            # The vendor plan of each account lives in the brain journal (brain plan B0).
            candidate = BrainAdminRecordV2.model_validate(
                {**candidate.model_dump(mode="python", exclude={"kind", "v"}), "plan": native.plan},
                strict=True,
            )
        record = candidate.model_copy(
            update={
                "before_sha256": book.digest(),
                "after_sha256": book.with_record(candidate).digest(),
            }
        )
        entry = runtime.journal.append(type(record).model_validate(record.body(), strict=True))
        # Effects only after the durable record; each is synchronous on this event loop.
        if native.verb is AdminVerb.ACCOUNT_ADD:
            runtime.set_account_state(provider, account, ProviderBookState.NEW)
        elif physical:
            operations = self._account_operations
            if operations is None:
                raise ActionRefusedError("CAPABILITY_UNAVAILABLE")
            pending = operations.prepare(native, entry)
            operations.publish(pending.operation_id)
        elif native.verb is AdminVerb.SIGNIN_START and session_id is not None:
            self._publish_signin_context(native, entry, session_id=session_id, mint_tip=mint_tip)
            try:
                runtime.signin_start(session_id, provider, account)
            except InstallationHeldError:
                # A successful publication owns this SID, but no START/view was
                # created. Revoke only its permit; this certifies no CLI cleanup.
                if self._contexts is not None:
                    runtime.retire_unstarted_signin(provider, session_id)
                raise
        elif native.verb is AdminVerb.SIGNIN_CANCEL and session_id is not None:
            runtime.signin_cancel(provider, session_id)
        runtime.check_context_retirement()
        return self._action_reply(
            native,
            native.verb,
            entry.record_hash,
            account=account,
            session_id=session_id,
            effective=None if physical else now,
            deferred=physical,
        )

    def _activate(self, native: aw.AdminActionV2) -> aw.AdminReply:
        """The ONLY writer of ACCOUNT_ACTIVATE; C13 rules, never a ledger reset."""
        self._files.check()
        self._runtime.check_account_operation_idle(native.provider_id)
        runtime, provider = self._runtime, native.provider_id
        account, reason = native.account_id, native.switch_reason
        if account is None or reason is None:
            raise ActionRefusedError("ACCOUNT_REFUSED")
        now = runtime.clock.now_utc_ns()
        book = AccountBook.of(runtime.journal)
        row = book.account(provider, account)
        current, waiting = book.current(provider, now), book.waiting(provider, now)
        last = book.last_recorded(provider)
        if row is None or row.removed_utc_ns is not None:
            raise ActionRefusedError("ACCOUNT_REFUSED")
        if waiting is None and current is not None and current.account_id == account:
            raise ActionRefusedError("ACCOUNT_REFUSED")
        if (
            last is not None
            and reason is not SwitchReason.BLOCKED
            and now - last.recorded_utc_ns < SWITCH_MIN_NS
        ):
            raise ActionRefusedError("SWITCH_TOO_SOON")
        runtime.book.rebuild()
        state = runtime.book.state_record(provider, account)
        if last is None:
            # The first activation switches away from nothing (C13 governs switches).
            if state is not None and state.state in _UNUSABLE_STATES:
                raise ActionRefusedError("ACCOUNT_REFUSED")
        elif state is None or state.state not in _SWITCH_TARGET_STATES:
            raise ActionRefusedError("ACCOUNT_REFUSED")
        candidate = BrainAdminRecord(
            at_utc_ns=now,
            verb=AdminVerb.ACCOUNT_ACTIVATE,
            actor="HUMAN",
            device_id=native.device_id,
            provider_id=provider,
            account_id=account,
            before_sha256=GENESIS_HASH,
            after_sha256=GENESIS_HASH,
            terms_status=_shown_terms(row),
            switch_reason=reason,
            code_chars=None,
        )
        after = book.with_record(candidate)
        recorded = after.last_recorded(provider)
        if recorded is None:
            raise JournalBrokenError
        record = candidate.model_copy(
            update={"before_sha256": book.digest(), "after_sha256": after.digest()}
        )
        entry = runtime.journal.append(BrainAdminRecord.model_validate(record.body(), strict=True))
        runtime.account_switched(provider)
        effective = recorded.effective_utc_ns
        return self._action_reply(
            native,
            AdminVerb.ACCOUNT_ACTIVATE,
            entry.record_hash,
            account=account,
            session_id=None,
            effective=effective,
            deferred=effective != now,
        )

    def _signin_code(self, native: aw.AdminSignInCodeV2) -> aw.AdminReply:
        """The code reaches the runner PTY from memory; the journal keeps its length only."""
        self._files.check()
        runtime, provider = self._runtime, native.provider_id
        account = runtime.check_signin_code(provider, native.session_id, native.code)
        book = AccountBook.of(runtime.journal)
        row = book.account(provider, account)
        if row is None or row.removed_utc_ns is not None:
            raise ActionRefusedError("ACCOUNT_REFUSED")
        digest = book.digest()
        entry = runtime.journal.append(
            BrainAdminRecord(
                at_utc_ns=runtime.clock.now_utc_ns(),
                verb=AdminVerb.SIGNIN_CODE,
                actor="HUMAN",
                device_id=native.device_id,
                provider_id=provider,
                account_id=account,
                before_sha256=digest,
                after_sha256=digest,
                terms_status=_shown_terms(row),
                switch_reason=None,
                code_chars=len(native.code),
            )
        )
        runtime.signin_code(provider, native.session_id, native.code)
        return self._action_reply(
            native,
            AdminVerb.SIGNIN_CODE,
            entry.record_hash,
            account=account,
            session_id=native.session_id,
            effective=entry.record.at_utc_ns,
        )

    def _discussion_read(self, request: aw.AdminDiscussionReadV2) -> aw.AdminDiscussionStateV2:
        projection = self._discussion
        if projection is None:
            raise ActionRefusedError("CAPABILITY_UNAVAILABLE")
        try:
            tail, count, tip = self._runtime.journal.tail_from(
                projection.entry_count, projection.source_tip_hash
            )
            projection.extend(tail)
            view = projection.discussion_view(limit=request.query.limit)
            if (view.source_entry_count, view.source_tip_hash) != (count, tip):
                raise PrivateProjectionRefusedError
            wire_view = PortalDiscussionView.model_validate(view, from_attributes=True, strict=True)
        except (ReadViewRefusedError, ValueError):
            raise ActionRefusedError("CAPABILITY_UNAVAILABLE") from None
        return aw.AdminDiscussionStateV2(
            v=2,
            request_id=request.request_id,
            verb="brain.reply",
            projection="private-discussion/v1",
            query=request.query,
            view=wire_view,
        )

    def _private_read(
        self,
        request: aw.AdminPortalReadV2 | aw.AdminPortalSnapshotReadV2 | aw.AdminDiscussionReadV2,
    ) -> aw.AdminReply:
        if isinstance(request, aw.AdminDiscussionReadV2):
            return self._discussion_read(request)
        if self._portal is None:
            raise ActionRefusedError("CAPABILITY_UNAVAILABLE")
        return self._portal.read(request)

    def _dispatch(self, native: aw.AdminRequest) -> aw.AdminReply:
        if isinstance(native, aw.AdminSignInSubscribeV2):
            # Stream lifetime belongs to the native listener, never a scalar admin response.
            raise ActionRefusedError("CAPABILITY_UNAVAILABLE")
        if isinstance(
            native, (aw.AdminPortalReadV2, aw.AdminPortalSnapshotReadV2, aw.AdminDiscussionReadV2)
        ):
            return self._private_read(native)
        if isinstance(native, (aw.AdminRead, aw.AdminReadV2)):
            if native.verb != "brain.status":
                raise ActionRefusedError("CAPABILITY_UNAVAILABLE")
            return self._state(native.request_id, version=native.v)
        if isinstance(native, aw.AdminActionV2):
            return self._action(native)
        if isinstance(native, aw.AdminSignInCodeV2):
            return self._signin_code(native)
        if native.verb is AdminVerb.TEST:
            if type(native) is not aw.AdminWriteV2:
                raise ActionRefusedError("CAPABILITY_UNAVAILABLE")
            return self._test_request(native)
        return self._write_request(native)

    def handle(self, request: aw.AdminRequest) -> aw.AdminReply:
        # Fresh native codec re-enters all nested validators; no existing-instance shortcut.
        native = aw.decode_request(aw.encode_request(request))
        try:
            return self._dispatch(native)
        except ActionRefusedError as error:
            return self._refused(native.request_id, error.code, version=native.v)
        except RuntimeRefusedError as error:
            return self._refused(
                native.request_id,
                _RUNTIME_CODES.get(
                    error.code,
                    "SETTINGS_REFUSED"
                    if isinstance(native, (aw.AdminWrite, aw.AdminWriteV2))
                    else "ACCOUNT_REFUSED",
                ),
                version=native.v,
            )
        except (ConfigError, ValueError, TypeError):
            return self._refused(native.request_id, "SETTINGS_REFUSED", version=native.v)
        except (OSError, SettingsRefusedError, JournalBrokenError):
            self._runtime.refuse_configuration()
            return self._refused(native.request_id, "PENDING_OR_BROKEN", version=native.v)

    def signin_observation(
        self, request: aw.AdminSignInSubscribeV2
    ) -> SignInObservation | aw.AdminRefusedV2:
        """Fresh original projection checks for the native listener's already-decoded request."""
        native = request
        if not isinstance(native, aw.AdminSignInSubscribeV2):
            raise ActionRefusedError("CAPABILITY_UNAVAILABLE")
        if self._portal is None:
            return aw.AdminRefusedV2(
                v=2,
                request_id=native.request_id,
                verb="brain.refused",
                code="CAPABILITY_UNAVAILABLE",
            )
        code: aw.RefusalCodeV2
        try:
            return self._portal.signin_observation(native)
        except ActionRefusedError as error:
            code = error.code
        except RuntimeRefusedError as error:
            code = _RUNTIME_CODES.get(error.code, "ACCOUNT_REFUSED")
        except (ConfigError, ValueError, TypeError):
            code = "SETTINGS_REFUSED"
        except (OSError, SettingsRefusedError, JournalBrokenError):
            self._runtime.refuse_configuration()
            code = "PENDING_OR_BROKEN"
        return aw.AdminRefusedV2(v=2, request_id=native.request_id, verb="brain.refused", code=code)

    @staticmethod
    def _refused(
        request_id: str, code: aw.RefusalCodeV2, *, version: int
    ) -> aw.AdminRefused | aw.AdminRefusedV2:
        if version == 1:
            # A private version1 reader knows only its five codes.
            legacy = cast("aw.RefusalCodeV1", code if code in _V1_CODES else "SETTINGS_REFUSED")
            return aw.AdminRefused(v=1, request_id=request_id, verb="brain.refused", code=legacy)
        return aw.AdminRefusedV2(v=2, request_id=request_id, verb="brain.refused", code=code)

    def close(self) -> None:
        self._files.close()
