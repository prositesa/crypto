"""Pure selection for the existing SINGLE, MULTI and DISCUSSION settings.

The caller captures routes from the same Runtime and plan facts from its
AccountBook, as DiscussionEngine already does. These immutable values are DATA,
not admission receipts: Runtime still rechecks every actual role/model before
debit. No account, activation, readiness fact or financial exception is created.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Literal

from trader.agent.brain.routing import DecisionRoute, ForecastRoute
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import EnsemblePolicy, RoleRouting, SeatState

type EnsembleModeName = Literal["SINGLE", "MULTI", "DISCUSSION"]
type EnsembleHoldReason = Literal[
    "ENSEMBLE_MODE_UNKNOWN", "ENSEMBLE_FORECAST_UNAVAILABLE", "ENSEMBLE_SINGLE_SCOPE_UNAVAILABLE"
]


@dataclass(frozen=True, slots=True)
class EnsembleModeHold:
    """The selection lacks an actual applicable route; no model answer is implied."""

    reason: EnsembleHoldReason


@dataclass(frozen=True, slots=True)
class EnsembleSelection:
    """Frozen mode derivation over original route/model metadata.

    ``configured_policy`` remains the actual HUMAN value. SINGLE and MULTI derive
    one analysis round in ``effective_policy``; they do not rewrite that setting,
    reduce min_ok or change any deadline, risk veto or quorum rule. DISCUSSION
    returns the exact original policy, routing and forecast tuple.
    """

    mode: EnsembleModeName
    configured_policy: EnsemblePolicy
    effective_policy: EnsemblePolicy
    routing: RoleRouting
    forecast_routes: tuple[ForecastRoute, ...]
    decision_routes: Mapping[Role, tuple[DecisionRoute, ...]]
    single_provider: ProviderId | None = None


def _same_scope(forecast: ForecastRoute, decision: DecisionRoute) -> bool:
    return (
        decision.provider_id is forecast.provider_id
        and decision.account_id == forecast.account_id
        and decision.activation_sha256 == forecast.activation_sha256
        and decision.context_generation == forecast.context_generation
    )


def _single_routes(
    forecast: ForecastRoute,
    routing: RoleRouting,
    decisions: Mapping[Role, tuple[DecisionRoute, ...]],
    states: Mapping[ProviderId, SeatState],
) -> dict[Role, tuple[DecisionRoute, ...]]:
    provider = forecast.provider_id
    return {
        role: tuple(route for route in routes if _same_scope(forecast, route))
        if provider in routing.chains.get(role, ()) and routing.eligible(provider, role, states)
        else ()
        for role, routes in decisions.items()
    }


def select_ensemble_mode(
    mode: str,
    *,
    routing: RoleRouting,
    policy: EnsemblePolicy,
    forecast_routes: tuple[ForecastRoute, ...],
    decision_routes: Mapping[Role, tuple[DecisionRoute, ...]],
    seat_states: Mapping[ProviderId, SeatState],
) -> EnsembleSelection | EnsembleModeHold:
    """Select from actual configured FINAL order, never Runtime tuple order.

    ``mode`` is the existing configuration enum's .value or its closed string,
    avoiding any dependency from the agent into config. ``seat_states`` is the
    existing exact-account AccountBook plan projection, not a readiness input
    from an external frame. In SINGLE the selected forecast and every role use
    the same account/activation/generation; models remain specific to each role.

    One provider can supply FINAL, RISK and a SIDE under the existing quorum.
    Neither this selector nor a mode grants a vote, waives RISK or supplies a
    missing side. A later missing/changed fact is handled by normal admission.
    """
    if mode not in {"SINGLE", "MULTI", "DISCUSSION"}:
        return EnsembleModeHold("ENSEMBLE_MODE_UNKNOWN")
    if not forecast_routes:
        return EnsembleModeHold("ENSEMBLE_FORECAST_UNAVAILABLE")
    decisions = MappingProxyType(dict(decision_routes))
    if mode == "DISCUSSION":
        return EnsembleSelection("DISCUSSION", policy, policy, routing, forecast_routes, decisions)
    one_round = replace(policy, debate_rounds=1)
    if mode == "MULTI":
        return EnsembleSelection("MULTI", policy, one_round, routing, forecast_routes, decisions)

    forecasts = {route.provider_id: route for route in forecast_routes}
    for provider in routing.chains.get(Role.FINAL, ()):
        forecast = forecasts.get(provider)
        if (
            forecast is None
            or (routing.forecasters is not None and provider not in routing.forecasters)
            or not routing.eligible(provider, Role.FINAL, seat_states)
        ):
            continue
        selected = _single_routes(forecast, routing, decisions, seat_states)
        if not (
            selected.get(Role.FINAL)
            and selected.get(Role.RISK)
            and (selected.get(Role.BULL) or selected.get(Role.BEAR))
        ):
            continue
        frozen_routing = RoleRouting(
            chains={role: (provider,) if selected.get(role) else () for role in routing.chains},
            forecasters=frozenset({provider}),
        )
        return EnsembleSelection(
            "SINGLE",
            policy,
            one_round,
            frozen_routing,
            (forecast,),
            MappingProxyType(selected),
            provider,
        )
    return EnsembleModeHold("ENSEMBLE_SINGLE_SCOPE_UNAVAILABLE")
