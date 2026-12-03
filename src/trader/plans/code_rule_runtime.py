"""Original CODE_RULE callable supplied by an already resolved native registration.

P14 owns the native registry read and definition/version provenance validation.
This object retains its supplied StrategyVersionId for the original PlanIds join;
it does not mint identifiers, decode a registry receipt or grant activation.
RuleBook/ArmingBook still resolve actual PAPER coverage after setup composition.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader_domain.crp3_plan import compose_crp3_plan

if TYPE_CHECKING:
    from trader_domain.crp3_plan import Crp3Clock, Crp3Facts, Crp3Setup
    from trader_domain.learn_adapt import CellKey, RuleVersion
    from trader_domain.plan_eval import TriggerParams
    from trader_domain.risk_intent import RiskBook, StrategyVersionId
    from trader_domain.strategy_definition import CodeRuleDefinition
    from trader_domain.venues import InstrumentKey


@dataclass(frozen=True, slots=True, kw_only=True)
class Crp3RuleRuntime:
    """Same composer with actual native bindings and explicit per-call facts.

    The caller supplies the actual cell/family/regime and book. Missing regime
    sources remain unavailable upstream; an original UNKNOWN cell is never
    relabelled or given an assumed multiplier here. No financial port is read.
    """

    definition: CodeRuleDefinition
    version: RuleVersion
    strategy_version_id: StrategyVersionId
    facts: Crp3Facts
    clock: Crp3Clock
    params: TriggerParams

    def __call__(
        self,
        *,
        key: InstrumentKey,
        origin_id: str,
        cell: CellKey,
        family: str,
        cluster: str,
        valid_until_ms: int,
        book: RiskBook,
    ) -> Crp3Setup:
        return compose_crp3_plan(
            self.definition,
            self.version,
            key=key,
            facts=self.facts,
            clock=self.clock,
            origin_id=origin_id,
            cell=cell,
            family=family,
            cluster=cluster,
            valid_until_ms=valid_until_ms,
            params=self.params,
            book=book,
        )
