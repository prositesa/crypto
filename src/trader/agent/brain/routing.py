"""B8 route metadata and original-context preparation port; no caller readiness flag.

Only BrainRuntime constructs current routes from its actual owned session,
activation, model, canary and budget facts; submit rechecks them before debit.
These frozen values and PreparedGroundedContext are data, not authentication or
SAFE BOX authority. Production retains a missing preparer until SI6 owns it.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol

from pydantic import TypeAdapter

from trader.agent.brain.prompts import CompiledBrainCall
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_context import PreparedGroundedContext
from trader_domain.brain_ensemble import SeatState
from trader_domain.brain_ids import MAX_INT64, AccountId, ModelId, Sha256Hex
from trader_domain.brain_pack import EvidencePack

if TYPE_CHECKING:
    from trader.agent.brain.accounts import AccountBook
    from trader_domain.brain_records import RecordedClockObservationV1

DISCUSSION_SEAT_ROLES: Final = (Role.BULL, Role.BEAR, Role.RISK, Role.FINAL)

_ACCOUNT = TypeAdapter(AccountId)
_MODEL = TypeAdapter(ModelId)
_SHA = TypeAdapter(Sha256Hex)


@dataclass(frozen=True, slots=True)
class ForecastRoute:
    provider_id: ProviderId
    account_id: str
    model_id: str
    activation_sha256: str
    context_generation: int
    effective_cadence_s: int

    def __post_init__(self) -> None:
        if type(self.provider_id) is not ProviderId:
            raise ValueError("NATIVE_FORECAST_ROUTE_REQUIRED")
        _ACCOUNT.validate_python(self.account_id, strict=True)
        _MODEL.validate_python(self.model_id, strict=True)
        _SHA.validate_python(self.activation_sha256, strict=True)
        if (
            type(self.context_generation) is not int
            or not 0 <= self.context_generation <= MAX_INT64
            or type(self.effective_cadence_s) is not int
            or not 1 <= self.effective_cadence_s <= MAX_INT64
        ):
            raise ValueError("NATIVE_FORECAST_ROUTE_REQUIRED")


class ForecastPreparer(Protocol):
    """Trusted Core composition seam, never an authority callback from a runner.

    The actual SI6/charter owner must be wired in production. Unit implementations
    exercise binding only. No signature/native release is invented by this port.
    """

    def __call__(
        self,
        route: ForecastRoute,
        cycle_id: str,
        pack: EvidencePack,
        deadline_utc_ns: int,
        attempt: int,
        repair_message: str | None,
    ) -> PreparedGroundedContext | CompiledBrainCall: ...


@dataclass(frozen=True, slots=True)
class DecisionRoute:
    """Current role/account/model metadata, never an admission or health receipt.

    Reused from internal P9 decision-routes dbdfb7de6864. The actual runtime
    supplies the activation in effect; submit and the budget recheck all facts.
    Cadence, budget, prompt, pack and invocation scope are not route metadata.
    """

    provider_id: ProviderId
    account_id: str
    model_id: str
    activation_sha256: str
    context_generation: int

    def __post_init__(self) -> None:
        if type(self.provider_id) is not ProviderId:
            raise ValueError("NATIVE_DECISION_ROUTE_REQUIRED")
        _ACCOUNT.validate_python(self.account_id, strict=True)
        _MODEL.validate_python(self.model_id, strict=True)
        _SHA.validate_python(self.activation_sha256, strict=True)
        if (
            type(self.context_generation) is not int
            or not 1 <= self.context_generation <= MAX_INT64
        ):
            raise ValueError("NATIVE_DECISION_ROUTE_REQUIRED")


def decision_seat_state(
    accounts: "AccountBook", provider: ProviderId, account_id: str, now_utc_ns: int
) -> SeatState | None:
    """Join an eligible Runtime route to the plan of its actual current account."""
    active = accounts.current(provider, now_utc_ns)
    if active is None or active.account_id != account_id:
        return None
    account = accounts.account(provider, account_id)
    return None if account is None else SeatState(ready=True, plan=account.plan)


def live_decision_seat_state(
    accounts: "AccountBook", route: DecisionRoute, observed: "RecordedClockObservationV1"
) -> SeatState | None:
    """Join the current original native route to the same physical account prefix.

    This is DATA eligibility, not readiness or invocation authority. The Runtime
    caller separately owns original-scope/current-domain and status/canary checks.
    """
    active = accounts.live_current(route.provider_id, observed)
    if active is None or (active.account_id, active.record_hash, active.generation) != (
        route.account_id,
        route.activation_sha256,
        route.context_generation,
    ):
        return None
    account = accounts.account(route.provider_id, route.account_id)
    if account is None or account.removed_utc_ns is not None:
        return None
    return SeatState(ready=True, plan=account.plan)
