"""Closed current-STATUS query codec bound only to the actual Core Runtime/producer."""

from __future__ import annotations

import re
from dataclasses import asdict
from inspect import getattr_static
from types import FunctionType, MethodType
from typing import cast

from trader.agent.brain.runtime import BrainRuntime, CurrentStatusIntent
from trader.sys.service.brain_status_current import CoreStatusCurrentProducer
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_wire import AccountStatusCheckV1, AccountStatusCheckV2
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES

_CAP = 4096
_NONCE = re.compile(r"[0-9a-f]{32}", re.ASCII)
_REQUEST = "brain.status-current.request.v1"
_REPLY = "brain.status-current.reply.v1"
_CURRENT_REQUEST = "brain.status-current.request.v2"
_CURRENT_REPLY = "brain.status-current.reply.v2"
_CURRENT_DENIED = "brain.status-current.denied.v2"


_IDENTITY_FIELDS = frozenset(
    [
        "provider_id",
        "account_id",
        "session_id",
        "operation_id",
        "context_sha256",
        "runner_uid",
        "cli_version",
        "tree_sha256",
        "start_nonce",
        "boot_id",
        "time_namespace",
        "release",
        "installation_sha256",
        "measured_mono_ns",
        "expires_mono_ns",
    ]
)

_CURRENT_IDENTITY_FIELDS = (_IDENTITY_FIELDS - {"session_id"}) | {
    "purpose",
    "account_add_record_hash",
    "activation_record_hash",
    "context_generation",
    "stable_installation_sha256",
    "observed_installation_sha256",
}


def _require(*, condition: bool) -> None:
    if not condition:
        raise ValueError("STATUS_CURRENT_RPC_REFUSED")


class StatusCurrentQuery:
    def __init__(self, runtime: BrainRuntime, producer: CoreStatusCurrentProducer) -> None:
        _require(
            condition=type(runtime) is BrainRuntime and type(producer) is CoreStatusCurrentProducer
        )
        _require(condition=producer._runtime is runtime)  # noqa: SLF001 -- Fixed concrete owner.
        self._runtime, self._producer = runtime, producer

    def query(self, data: bytes) -> bytes:
        _require(condition=type(data) is bytes and 0 < len(data) <= _CAP)
        return self._query(data)

    def _query(self, data: bytes) -> bytes:
        value = loads_strict(data)
        _require(condition=type(value) is dict and canonical_bytes(value) == data)
        body = cast("dict[str, object]", value)
        _require(condition=set(body) == {"format", "provider_id", "start_nonce", "nonce", "check"})
        if body["format"] == _CURRENT_REQUEST:
            return self._query_current(body)
        _require(condition=body["format"] == _REQUEST and type(body["provider_id"]) is str)
        for key in ("nonce", "start_nonce"):
            _require(
                condition=type(body[key]) is str
                and _NONCE.fullmatch(cast("str", body[key])) is not None
            )
        provider = ProviderId(cast("str", body["provider_id"]))
        check = AccountStatusCheckV1.model_validate(body["check"], strict=True)
        session = self._runtime.runner_session(provider)
        intent = self._runtime.pending_status(session, check.session_id)
        if intent is None:
            raise ValueError("STATUS_CURRENT_RPC_REFUSED")
        _require(
            condition=(
                intent.account_id,
                intent.operation_id,
                intent.context_sha256,
                intent.start_nonce,
            )
            == (check.account_id, check.operation_id, check.context_sha256, body["start_nonce"])
        )
        identity = self._producer.current(session, intent)
        facts = asdict(identity)
        _require(condition=set(facts) == _IDENTITY_FIELDS)
        facts["provider_id"] = identity.provider_id.value
        facts["release"] = loads_strict(identity.release)
        result = canonical_bytes({"format": _REPLY, "nonce": body["nonce"], "identity": facts})
        self._producer.revalidate(identity)
        _require(condition=0 < len(result) <= _CAP)
        return len(result).to_bytes(FRAME_HEADER_BYTES, "big") + result

    def _query_current(self, body: dict[str, object]) -> bytes:
        _require(condition=type(body["provider_id"]) is str)
        for key in ("nonce", "start_nonce"):
            _require(
                condition=type(body[key]) is str
                and _NONCE.fullmatch(cast("str", body[key])) is not None
            )
        provider = ProviderId(cast("str", body["provider_id"]))
        check = AccountStatusCheckV2.model_validate(body["check"], strict=True)
        denied = self._denied(provider, cast("str", body["start_nonce"]), check)
        if denied is not None:
            result = canonical_bytes(
                {
                    "format": _CURRENT_DENIED,
                    "nonce": body["nonce"],
                    "provider_id": provider.value,
                    "start_nonce": body["start_nonce"],
                    "check": check.model_dump(mode="json", warnings="error"),
                }
            )
            _require(
                condition=self._denied(provider, cast("str", body["start_nonce"]), check) is denied
            )
            _require(condition=0 < len(result) <= _CAP)
            return len(result).to_bytes(FRAME_HEADER_BYTES, "big") + result
        session = BrainRuntime.runner_session(self._runtime, provider)
        intent = BrainRuntime.pending_current_status(self._runtime, session, check.operation_id)
        if intent is None:
            raise ValueError("STATUS_CURRENT_RPC_REFUSED")
        _require(
            condition=(
                intent.account_id,
                intent.operation_id,
                intent.context_sha256,
                intent.start_nonce,
            )
            == (check.account_id, check.operation_id, check.context_sha256, body["start_nonce"])
        )
        identity = CoreStatusCurrentProducer.current_startup(self._producer, session, intent)
        facts = asdict(identity)
        _require(condition=set(facts) == _CURRENT_IDENTITY_FIELDS)
        facts["provider_id"] = identity.provider_id.value
        facts["release"] = loads_strict(identity.release)
        result = canonical_bytes(
            {"format": _CURRENT_REPLY, "nonce": body["nonce"], "identity": facts}
        )
        CoreStatusCurrentProducer.revalidate_startup(self._producer, identity)
        _require(condition=0 < len(result) <= _CAP)
        return len(result).to_bytes(FRAME_HEADER_BYTES, "big") + result

    def _denied(
        self, provider: ProviderId, start_nonce: str, check: AccountStatusCheckV2
    ) -> CurrentStatusIntent | None:
        for owner, name, source, code in _DENIAL_SOURCES:
            _require(
                condition=getattr_static(owner, name, None) is source and source.__code__ is code
            )
        for owner, name, source, _code in _DENIAL_SOURCES:
            instance = self._runtime if owner is BrainRuntime else self._producer
            _require(condition=name not in vars(instance))
            method = getattr(instance, name, None)
            _require(
                condition=type(method) is MethodType
                and method.__self__ is instance
                and method.__func__ is source
            )
        BrainRuntime._current_owner(self._runtime)  # noqa: SLF001 -- Same defining source capsule before any producer helper/namespace resolution.
        return CoreStatusCurrentProducer.denied_startup(
            self._producer, provider, start_nonce, check
        )


_DENIAL_SOURCES = tuple(
    (owner, name, source, source.__code__)
    for owner, name in (
        (BrainRuntime, "_current_owner"),
        (BrainRuntime, "current_status_denied"),
        (CoreStatusCurrentProducer, "denied_startup"),
    )
    for source in (getattr_static(owner, name),)
    if type(source) is FunctionType
)
