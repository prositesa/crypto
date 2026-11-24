"""Core-owned measured STATUS identity; authenticated SafeBox delivery is separate.

No constructor DATA, desired profile, HELLO alone or exported record establishes
native authority. The fixed installation reader and current Runtime owners do.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import cast

from trader.agent.brain.runtime import BrainRuntime, Session, StatusIntent
from trader.sys.service.brain_account_context import AccountContextPublisher, ContextIdentity
from trader.sys.service.brain_installation import decode_specs, installed_snapshot
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_wire import RunnerHello
from trader_domain.canonical_json import canonical_bytes, loads_strict

_MAX_AGE_MS = 300_000


class StatusCurrentUnavailableError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("STATUS_CURRENT_UNAVAILABLE")


@dataclass(frozen=True, slots=True)
class StatusCurrent:
    """Immutable retained facts, not a transferable authorization token."""

    provider_id: ProviderId
    account_id: str
    session_id: str
    operation_id: str
    context_sha256: str
    runner_uid: int
    cli_version: str
    tree_sha256: str
    start_nonce: str
    boot_id: str
    time_namespace: str
    release: bytes
    installation_sha256: str
    measured_mono_ns: int
    expires_mono_ns: int


@dataclass(frozen=True, slots=True)
class _Owned:
    identity: StatusCurrent
    session: Session
    intent: StatusIntent
    data: bytes


class CoreStatusCurrentProducer:
    """One actual same-Runtime/publisher/Clock owner, no caller-selected reader."""

    def __init__(self, runtime: BrainRuntime, contexts: AccountContextPublisher) -> None:
        if type(runtime) is not BrainRuntime or type(contexts) is not AccountContextPublisher:
            raise StatusCurrentUnavailableError
        self._runtime, self._contexts = runtime, contexts
        self._owned: dict[ProviderId, _Owned] = {}
        self._owner()

    def _owner(self) -> None:
        if (
            self._runtime._status_contexts is not self._contexts  # noqa: SLF001 -- Exact existing Runtime owner; no new binding authority.
            or self._contexts.clock is not self._runtime.clock
            or self._contexts.journal is not self._runtime.journal
        ):
            raise StatusCurrentUnavailableError

    def _fence(self, session: Session, intent: StatusIntent) -> tuple[ContextIdentity, RunnerHello]:
        self._owner()
        if type(session) is not Session or type(intent) is not StatusIntent:
            raise StatusCurrentUnavailableError
        intent.__post_init__()
        hello = RunnerHello.model_validate(session.hello.model_dump(), strict=True)
        if (
            self._runtime.runner_session(intent.provider_id) is not session
            or session.provider_id is not intent.provider_id
            or session.peer_uid != UID_OF[intent.provider_id] + 30
            or hello.provider_id is not intent.provider_id
            or hello.start_nonce != intent.start_nonce
            or self._runtime.pending_status(session, intent.session_id) is not intent
        ):
            raise StatusCurrentUnavailableError
        return self._contexts._measured(), hello  # noqa: SLF001 -- Same bound native measurement owner as the protected STATUS file.

    def _observe(self, session: Session, intent: StatusIntent) -> tuple[StatusCurrent, bytes]:
        before, hello = self._fence(session, intent)
        snapshot = installed_snapshot(self._runtime.clock, max_age_ms=_MAX_AGE_MS)
        # The guarded reader has decoded precisely this single retained copy.
        value = cast("dict[str, object]", loads_strict(snapshot.data))
        rows = cast("list[dict[str, object]]", value["observations"])
        row = next(row for row in rows if row["provider_id"] == intent.provider_id.value)
        after, current = self._fence(session, intent)
        decode_specs(
            snapshot.data,
            now_mono_ns=self._runtime.clock.monotonic_ns(),
            boot_id=after.boot_id,
            time_namespace=after.time_namespace,
            max_age_ms=_MAX_AGE_MS,
        )
        if (
            before != after
            or hello != current
            or (value["boot_id"], value["time_namespace"])
            != (before.boot_id, before.time_namespace)
            or (row["runner_uid"], row["cli_version"], row["tree_sha256"])
            != (session.peer_uid, hello.cli_version, hello.tree_sha256)
        ):
            raise StatusCurrentUnavailableError
        return StatusCurrent(
            intent.provider_id,
            intent.account_id,
            intent.session_id,
            intent.operation_id,
            intent.context_sha256,
            session.peer_uid,
            cast("str", row["cli_version"]),
            cast("str", row["tree_sha256"]),
            hello.start_nonce,
            before.boot_id,
            before.time_namespace,
            canonical_bytes(value["release"]),
            hashlib.sha256(snapshot.data).hexdigest(),
            cast("int", row["measured_mono_ns"]),
            intent.expires_mono_ns,
        ), snapshot.data

    def current(self, session: Session, intent: StatusIntent) -> StatusCurrent:
        """Bind measured code to the exact actual pending operation and HELLO."""
        try:
            result, data = self._observe(session, intent)
            self._owned[result.provider_id] = _Owned(result, session, intent, data)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError, StopIteration):
            raise StatusCurrentUnavailableError from None
        else:
            return result

    def revalidate(self, identity: StatusCurrent) -> None:
        """Re-read native custody/freshness and require this owner's exact record."""
        try:
            if type(identity) is not StatusCurrent:
                raise StatusCurrentUnavailableError
            owned = self._owned.get(identity.provider_id)
            if owned is None or owned.identity is not identity:
                raise StatusCurrentUnavailableError
            current, data = self._observe(owned.session, owned.intent)
            if current != identity or data != owned.data:
                raise StatusCurrentUnavailableError
        except (OSError, ValueError, RuntimeError, KeyError, TypeError, StopIteration):
            raise StatusCurrentUnavailableError from None
