"""B7 privileged factory bound by L8 production_ports, not a second Core factory.

Actual CoreUID1001/group/paths are required. Missing IMAGE brainrun provisioning,
compiled CLI tree pins, human account/model activation or SAFE BOX charter owner
remain explicit unavailable capabilities. No secret/vault/DB or provider call.
"""

from __future__ import annotations

import grp
import json
import os
import stat
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild, PackBuilder, PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError
from trader.agent.brain.settings import BrainSettings, ProviderBudget
from trader.config.brain_keys import (
    AI_EARLY_CADENCE_S,
    AI_MAX_CONCURRENT_CALLS,
    CALL_CAP_KEYS,
    MIN_GAP_KEYS,
    MODEL_KEYS,
    PACK_BAR_KEYS,
    PARALLEL_KEYS,
    RAMP_KEYS,
)
from trader.config.keys import PROVIDER_ENABLED_KEYS, default_registry
from trader.config.secret_scan import looks_like_secret
from trader.config.settings import Settings
from trader.marketdata.session import MarketHub
from trader.sys.service.brain_market import HubFacts
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.server import BRAIN_PARENT_MODE, REQUEST_TIMEOUT_S, BrainServer
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_specs import SPECS
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from trader.config.registry import Key
    from trader_domain.clock import Clock
    from trader_domain.clock_service import OwnedExchangeTime

_CORE_UID = 1001
_BRAIN_SOCKET = Path("/run/trader-brain/brain.sock")
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_PRIVATE_MODE = 0o700


class BrainLog(Protocol):
    def emit(self, event: str, **fields: str | int | None) -> None: ...


class BrainServicePort(Protocol):
    async def start(self) -> None: ...
    async def close(self) -> None: ...


class BrainFactory(Protocol):
    def __call__(self, settings: Settings, clock: Clock, log: BrainLog) -> BrainServicePort: ...


def _value[T](settings: Settings, key: Key[T]) -> T:
    value = settings.get(key)
    # Reuse actual registry strict validation even for a mutated internal snapshot.
    return cast("T", default_registry().parse_value(key, json.dumps(value)))


def snapshot(settings: Settings) -> tuple[BrainSettings, dict[tuple[ProviderId, str], str]]:
    if type(settings) is not Settings:
        raise RuntimeRefusedError("NATIVE_SETTINGS_REQUIRED")
    budgets = []
    for provider in MIN_GAP_KEYS:
        caps = [
            _value(settings, CALL_CAP_KEYS[(provider, period)])
            for period in ("max_calls_hour", "max_calls_5h", "max_calls_day")
        ]
        week_key = CALL_CAP_KEYS[(provider, "max_calls_week")]
        week = None if settings.get_optional(week_key) is None else _value(settings, week_key)
        hour, five_hours, day = caps
        budgets.append(
            ProviderBudget(
                provider,
                hour,
                five_hours,
                day,
                week,
                _value(settings, MIN_GAP_KEYS[provider]),
                _value(settings, RAMP_KEYS[provider]),
                _value(settings, PARALLEL_KEYS[provider]),
            )
        )
    enabled = frozenset(
        provider
        for provider, key in zip(ProviderId, PROVIDER_ENABLED_KEYS, strict=True)
        if _value(settings, key)
    )
    if not enabled <= frozenset(MIN_GAP_KEYS):
        raise RuntimeRefusedError("PROVIDER_BUDGET_UNAVAILABLE")
    models = {
        (provider, role): _value(settings, key)
        for (provider, role), key in MODEL_KEYS.items()
        if settings.get_optional(key) is not None
    }
    return BrainSettings(
        tuple(budgets),
        enabled,
        _value(settings, AI_MAX_CONCURRENT_CALLS),
        _value(settings, AI_EARLY_CADENCE_S),
        REQUEST_TIMEOUT_S * 1000,
    ), models


def _private_child(parent: Path, name: str) -> Path:
    if parent.resolve(strict=True) != parent:
        raise RuntimeRefusedError("BRAIN_STATE_PATH_REFUSED")
    descriptor = os.open(parent, _DIRECTORY)
    try:
        held = os.fstat(descriptor)
        if not stat.S_ISDIR(held.st_mode) or held.st_uid != _CORE_UID or held.st_mode & 0o022:
            raise RuntimeRefusedError("BRAIN_STATE_OWNER_REFUSED")
        with suppress(FileExistsError):
            os.mkdir(name, _PRIVATE_MODE, dir_fd=descriptor)
        child = os.open(name, _DIRECTORY, dir_fd=descriptor)
        try:
            actual = os.fstat(child)
            if (
                not stat.S_ISDIR(actual.st_mode)
                or actual.st_uid != _CORE_UID
                or stat.S_IMODE(actual.st_mode) != _PRIVATE_MODE
            ):
                raise RuntimeRefusedError("BRAIN_STATE_OWNER_REFUSED")
            current = (parent / name).lstat()
            if (current.st_dev, current.st_ino) != (actual.st_dev, actual.st_ino):
                raise RuntimeRefusedError("BRAIN_STATE_PATH_REFUSED")
            os.fsync(descriptor)
        finally:
            os.close(child)
    finally:
        os.close(descriptor)
    return parent / name


def _native_group() -> int:
    if os.geteuid() != _CORE_UID:
        raise RuntimeRefusedError("NATIVE_CORE_UID_REQUIRED")
    try:
        group = grp.getgrnam("brainrun").gr_gid
    except KeyError:
        raise RuntimeRefusedError("NATIVE_BRAINRUN_GROUP_REQUIRED") from None
    if group not in {*os.getgroups(), os.getegid()}:
        raise RuntimeRefusedError("NATIVE_BRAINRUN_MEMBERSHIP_REQUIRED")
    parent = _BRAIN_SOCKET.parent
    if parent.resolve(strict=True) != parent:
        raise RuntimeRefusedError("NATIVE_BRAIN_SOCKET_PARENT_REQUIRED")
    info = parent.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != _CORE_UID
        or info.st_gid != group
        or stat.S_IMODE(info.st_mode) != BRAIN_PARENT_MODE
    ):
        raise RuntimeRefusedError("NATIVE_BRAIN_SOCKET_PARENT_REQUIRED")
    return group


class BrainService:
    def __init__(
        self,
        runtime: BrainRuntime,
        server: BrainServer,
        journal: BrainJournal,
        log: BrainLog,
        *,
        packs: PackStore | None = None,
    ) -> None:
        self.runtime, self.server = runtime, server
        self._journal, self._log = journal, log
        self._packs = packs
        self._closed = False
        self.pack_builder: PackBuilder | None = None
        self._exchange_time: OwnedExchangeTime | None = None

    def bind_market(
        self, hub: object, policy: PackPolicy, exchange_time: OwnedExchangeTime
    ) -> None:
        if self.pack_builder is not None or self._closed:
            raise RuntimeRefusedError("MARKET_ALREADY_BOUND_OR_CLOSED")
        # Native type check belongs to privileged composition, not a caller True.
        if type(hub) is not MarketHub:
            raise RuntimeRefusedError("NATIVE_MARKET_HUB_REQUIRED")
        self.pack_builder = PackBuilder(HubFacts(hub), policy)
        self._exchange_time = exchange_time

    def build_current_pack(self, symbols: tuple[str, ...]) -> PackBuild:
        if self._closed or self._exchange_time is None:
            raise RuntimeRefusedError("EXCHANGE_CLOCK_OWNER_UNAVAILABLE")
        reading = self._exchange_time.corrected_utc_ns()
        if type(reading) is not int or not 0 <= reading <= MAX_INT64:
            raise RuntimeRefusedError("EXCHANGE_CLOCK_READING_REFUSED")
        return self.build_pack(reading // NS_PER_MS, symbols)

    def build_pack(self, as_of_exch_ms: int, symbols: tuple[str, ...]) -> PackBuild:
        if self._closed or self.pack_builder is None or self._packs is None:
            raise RuntimeRefusedError("PACK_OWNER_UNAVAILABLE")
        result = self.pack_builder.build(as_of_exch_ms, symbols)
        if result.pack is not None:
            self._packs.put(result.pack)
        return result

    async def start(self) -> None:
        try:
            await self.runtime.start()
            await self.server.start()
            self._log.emit("brain", state="LINK_LISTENING", provider_readiness="UNVERIFIED")
        except BaseException:
            await self.close()
            raise

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.pack_builder = None
        self._exchange_time = None
        try:
            await self.runtime.close()
        finally:
            try:
                await self.server.close()
            finally:
                try:
                    if self._packs is not None:
                        self._packs.close()
                finally:
                    self._journal.close()


def production_brain(settings: Settings, clock: Clock, log: BrainLog) -> BrainService:
    group = _native_group()
    policy, models = snapshot(settings)
    brain_directory = _private_child(settings.bootstrap.data_path(), "brain")
    directory = _private_child(brain_directory, "journal")
    journal = BrainJournal.open(directory, clock, state_digest=provider_state_digest)
    packs = None
    try:
        packs = PackStore(_private_child(brain_directory, "packs"))
        runtime = BrainRuntime(
            journal, clock, policy, SPECS, models, prompt_guard=looks_like_secret, charter_hash=None
        )
        server = BrainServer(runtime, path=_BRAIN_SOCKET, socket_gid=group)
        return BrainService(runtime, server, journal, log, packs=packs)
    except BaseException:
        try:
            if packs is not None:
                packs.close()
        finally:
            journal.close()
        raise


def bind_market(
    service: BrainService, settings: Settings, hub: object, exchange_time: OwnedExchangeTime
) -> None:
    service.bind_market(
        hub,
        PackPolicy(tuple(_value(settings, key) for key in PACK_BAR_KEYS.values())),
        exchange_time,
    )
