"""B8 route metadata and original-context preparation port; no caller readiness flag.

Only BrainRuntime constructs current routes from its actual owned session,
activation, model, canary and budget facts; submit rechecks them before debit.
These frozen values and PreparedGroundedContext are data, not authentication or
SAFE BOX authority. Production retains a missing preparer until SI6 owns it.
"""

from dataclasses import dataclass
from typing import Protocol

from pydantic import TypeAdapter

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_context import PreparedGroundedContext
from trader_domain.brain_ids import MAX_INT64, AccountId, ModelId, Sha256Hex
from trader_domain.brain_pack import EvidencePack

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
    ) -> PreparedGroundedContext: ...


@dataclass(frozen=True, slots=True)
class DecisionRoute:
    """One provider ``BrainRuntime.decision_routes`` could seat in a DECISION role now.

    It carries the account in effect, the configured model of the role's group and the
    activation (record hash, generation 1 or more) a canary of that model passed in. It is
    not an admission receipt and not READY: submit/_prepare and the budget recheck every
    fact before the durable debit. No cadence, budget, prompt, pack or scope fact is in it.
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
