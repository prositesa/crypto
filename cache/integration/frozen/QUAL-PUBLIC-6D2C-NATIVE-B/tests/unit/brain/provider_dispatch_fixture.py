"""Cache-only fake transport seam using the existing catalog/wire/role routing.

Owner: provider-dispatch-root-scope-01a16039, existing B1/B6/B7/B13-B15 tasks.
Readiness is supplied by its future trusted ProviderBook owner. Observations of
installed/login/version mechanisms never create READY. This is no ProviderBook,
catalog, real adapter, credential access or B2 validated tradingdecision.

The successful result is B1 transport data only. A real application must still
ground its answer against the original request/evidencepack in B2. Cache module
placement is not an actual import/grant/deployment decision. No clock is read.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import NoReturn, Protocol

from pydantic import TypeAdapter

from trader_domain.brain_catalog import ProviderId, Role, VendorPlan
from trader_domain.brain_ensemble import RoleRouting, SeatState
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    CallUsage,
    ProviderStatusReport,
    UtcNs,
)

_UTC = TypeAdapter(UtcNs)
_CODES = frozenset(
    {
        "INPUT",
        "STATUS",
        "ADAPTER",
        "IDENTITY",
        "NOT_BOUND",
        "REQUEST",
        "DEADLINE",
        "RESULT",
        "CHRONOLOGY",
    }
)


class ProviderContractError(ValueError):
    """A cache-private fixed refusal, never a product/provider state transition."""

    __slots__ = ("code",)

    def __init__(self, code: str) -> None:
        self.code = code if type(code) is str and code in _CODES else "INPUT"
        super().__init__("provider contract refused: " + self.code)


class ProviderAdapter(Protocol):
    """Normalized transport only; tests supply in-memory fakes, never real CLIs."""

    def status(self) -> ProviderStatusReport: ...

    def call(self, request: BrainCallRequest) -> BrainCallResult: ...


def _refuse(code: str) -> NoReturn:
    raise ProviderContractError(code)


def _mapping(value: object) -> bool:
    return type(value) is dict or type(value) is MappingProxyType


def _native_bool(value: object) -> bool:
    return type(value) is bool


def _states(states: Mapping[ProviderId, SeatState]) -> dict[ProviderId, SeatState]:
    if not _mapping(states):
        _refuse("INPUT")
    captured = {}
    for provider, state in states.items():
        if (
            type(provider) is not ProviderId
            or type(state) is not SeatState
            or not _native_bool(state.ready)
            or (state.plan is not None and type(state.plan) is not VendorPlan)
        ):
            _refuse("INPUT")
        captured[provider] = SeatState(state.ready, state.plan)
    return captured


def _routing(routing: RoleRouting) -> RoleRouting:
    if type(routing) is not RoleRouting or not _mapping(routing.chains):
        _refuse("INPUT")
    captured = {}
    for role, chain in routing.chains.items():
        if (
            type(role) is not Role
            or type(chain) is not tuple
            or any(type(p) is not ProviderId for p in chain)
        ):
            _refuse("INPUT")
        captured[role] = chain
    forecasts = routing.forecasters
    if forecasts is not None and (
        type(forecasts) is not frozenset or any(type(p) is not ProviderId for p in forecasts)
    ):
        _refuse("INPUT")
    return RoleRouting(captured, forecasts)


def _request(value: BrainCallRequest) -> BrainCallRequest:
    if type(value) is not BrainCallRequest:
        _refuse("REQUEST")
    # Do not model_dump untrusted constructed/mutated DTOs: its serialization
    # warnings may print offered values. Read only this exact native model's
    # known fields, then strict-validate a detached native dictionary.
    return BrainCallRequest.model_validate(
        {name: getattr(value, name) for name in BrainCallRequest.model_fields}, strict=True
    )


def _result(value: BrainCallResult) -> BrainCallResult:
    if type(value) is not BrainCallResult or type(value.usage) is not CallUsage:
        _refuse("RESULT")
    fields = {name: getattr(value, name) for name in BrainCallResult.model_fields}
    fields["usage"] = {name: getattr(value.usage, name) for name in CallUsage.model_fields}
    return BrainCallResult.model_validate(fields, strict=True)


def observe(provider: ProviderId, adapter: ProviderAdapter) -> ProviderStatusReport:
    """Revalidate an observation; never compute or promote readiness from it."""
    result = method = offered = snapshot = None
    code = "INPUT"
    try:
        if type(provider) is ProviderId:
            code = "ADAPTER"
            method = adapter.status
            offered = method()
            code = "STATUS"
            if type(offered) is ProviderStatusReport:
                snapshot = ProviderStatusReport.model_validate(
                    {name: getattr(offered, name) for name in ProviderStatusReport.model_fields},
                    strict=True,
                )
                code = "IDENTITY"
                if snapshot.provider_id is provider:
                    result = snapshot
    except Exception:  # noqa: BLE001 -- No offered model, output or foreign text in errors.
        result = None
    finally:
        del provider, adapter
        method = offered = snapshot = None
    if result is None:
        _refuse(code)
    return result


def role_chain(
    role: Role, routing: RoleRouting, states: Mapping[ProviderId, SeatState]
) -> tuple[ProviderId, ...]:
    """Delegate only after exact-native readiness and routing snapshots."""
    result = policy = ready = None
    try:
        if type(role) is Role:
            policy, ready = _routing(routing), _states(states)
            result = policy.chain(role, ready)
    except Exception:  # noqa: BLE001 -- Policy/input exceptions become one closed contract code.
        result = None
    finally:
        del role, routing, states
        policy = ready = None
    if result is None:
        _refuse("INPUT")
    return result


def dispatch_role_once(
    role: Role,
    routing: RoleRouting,
    states: Mapping[ProviderId, SeatState],
    bindings: Mapping[ProviderId, ProviderAdapter],
    requests: Mapping[ProviderId, BrainCallRequest],
    *,
    now_utc_ns: int,
) -> BrainCallResult | None:
    """One selected firstseat, one call, no implicit retry/fallback/repair."""
    result = chain = provider = adapter = prepared = offered = method = checked = None
    expected_request = expected_account = expected_model = deadline = now = None
    valid_empty = False
    code = "INPUT"
    try:
        now = _UTC.validate_python(now_utc_ns, strict=True)
        chain = role_chain(role, routing, states)
        if not chain:
            valid_empty = True
        elif _mapping(bindings) and _mapping(requests):
            provider = chain[0]
            code = "NOT_BOUND"
            if provider in bindings and provider in requests:
                adapter = bindings[provider]
                code = "REQUEST"
                prepared = _request(requests[provider])
                if prepared.role is role:
                    expected_request, expected_account, expected_model = (
                        prepared.request_id,
                        prepared.account_id,
                        prepared.model_id,
                    )
                    deadline = prepared.deadline_utc_ns
                    code = "DEADLINE"
                    if now < deadline:
                        code = "ADAPTER"
                        method = adapter.call
                        offered = method(prepared)
                        code = "RESULT"
                        checked = _result(offered)
                        code = "IDENTITY"
                        if (
                            checked.provider_id is provider
                            and checked.request_id == expected_request
                            and checked.account_id == expected_account
                            and checked.model == expected_model
                        ):
                            code = "CHRONOLOGY"
                            if now <= checked.started_utc_ns <= checked.received_utc_ns <= deadline:
                                result = checked
    except Exception:  # noqa: BLE001 -- Refuse transport text and validation context safely.
        result = None
    finally:
        del role, routing, states, bindings, requests, now_utc_ns
        chain = provider = adapter = prepared = offered = method = checked = None
        expected_request = expected_account = expected_model = deadline = now = None
    if result is None and not valid_empty:
        _refuse(code)
    return result
