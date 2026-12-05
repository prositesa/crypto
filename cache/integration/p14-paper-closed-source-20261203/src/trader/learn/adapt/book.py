"""Cached immutable adaptation reads; Store publication precedes every cache swap."""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from typing import TYPE_CHECKING

from trader.learn.adapt.models import AdaptControl
from trader.learn.adapt.registered import RegisteredRuleError
from trader.store.repos.learn_adapt import AdaptSnapshot, AdaptStoreError
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.learn_adapt import MultiplierQuery, m_learn_of

if TYPE_CHECKING:
    from decimal import Decimal

    from trader.learn.adapt.compiled import CompiledAdaptation, NativeCompiledRules
    from trader.store.repos.learn_adapt import LearnAdaptRepository
    from trader_domain.contract_family import ContractFamily
    from trader_domain.learn_adapt import CellKey
    from trader_domain.learn_vocab import FreezeMode
    from trader_domain.risk_intent import StrategyVersionId


@dataclass(frozen=True, slots=True)
class AdaptView:
    stored: AdaptSnapshot
    control: AdaptControl
    compiled: CompiledAdaptation | None = None


def control_of(snapshot: AdaptSnapshot) -> AdaptControl:
    if snapshot.event_json is None:
        return AdaptControl(freeze=None, baseline_set_id=None)
    event = loads_strict(snapshot.event_json)
    if type(event) is not dict or type(event.get("control")) is not dict:
        raise AdaptStoreError("ADAPT_CONTROL_ORIGINAL_UNAVAILABLE")
    return AdaptControl.model_validate_json(canonical_bytes(event["control"]), strict=True)


class AdaptBook:
    """One reference for readers. No lock covers Store work, an await or other I/O."""

    def __init__(
        self, repository: LearnAdaptRepository, *, compiler: NativeCompiledRules | None = None
    ) -> None:
        if compiler is not None and (
            compiler.owner is not repository.owner or compiler.clock is not repository.clock
        ):
            raise RegisteredRuleError("COMPILED_RULE_SAME_CORE_OWNER_AND_CLOCK_REQUIRED")
        self.repository, self.compiler = repository, compiler
        self._lock = Lock()
        self._view: AdaptView | None = None

    @property
    def view(self) -> AdaptView | None:
        with self._lock:
            return self._view

    def install(
        self, committed: AdaptSnapshot, *, compiled: CompiledAdaptation | None = None
    ) -> AdaptView:
        """Accept the completed Store result; construct/rebind code outside the cache lock."""
        control = control_of(committed)
        previous = self.view
        if self.compiler is None or (compiled is not None and compiled.stored != committed):
            compiled = None
        elif compiled is not None:
            compiled = compiled.rebind(committed)
        elif previous is not None and previous.compiled is not None:
            compiled = previous.compiled.rebind(committed)
        if committed.manifest is not None:
            holds = ("ADAPT_REGISTERED_RULES_UNAVAILABLE",) if compiled is None else compiled.holds
            control = AdaptControl(
                freeze=control.freeze,
                baseline_set_id=control.baseline_set_id,
                safe_holds=tuple(sorted({*control.safe_holds, *holds})),
                pins=control.pins,
            )
        incoming = AdaptView(committed, control, compiled)
        with self._lock:
            current = self._view
            if current is not None:
                old = (current.stored.config_version, current.stored.event_sequence)
                new = (committed.config_version, committed.event_sequence)
                if new < old:
                    return current
                if new == old and committed != current.stored:
                    self._view = None
                    raise AdaptStoreError("ADAPT_COMMITTED_REVISION_CHANGED")
            self._view = incoming
        return incoming

    async def recover(self, *, deadline_ns: int) -> AdaptView:
        """Reload the original audited pointer/set; missing facts never become a new seed."""
        try:
            if self.compiler is None:
                committed = await self.repository.capture(deadline_ns=deadline_ns)
                return self.install(committed)
            compiled = await self.compiler.capture(deadline_ns=deadline_ns)
            return self.install(compiled.stored, compiled=compiled)
        except BaseException:
            self.hold("ADAPT_RECOVERY_FAILED")
            raise

    def hold(self, cause: str) -> None:
        """A restrictive local alarm survives until an actual verified reload succeeds."""
        with self._lock:
            current = self._view
            if current is None:
                return
            control = current.control
            restricted = AdaptControl(
                freeze=control.freeze,
                baseline_set_id=control.baseline_set_id,
                safe_holds=tuple(sorted({*control.safe_holds, cause})),
                pins=control.pins,
            )
            self._view = AdaptView(current.stored, restricted, current.compiled)

    @property
    def freeze(self) -> FreezeMode | None:
        current = self.view
        return None if current is None else current.control.effective_freeze

    def multiplier(
        self,
        cell: CellKey,
        symbol: str,
        family: ContractFamily,
        tercile: int,
        *,
        now_ns: int,
        strategy_version_id: StrategyVersionId | None = None,
    ) -> Decimal | None:
        """Use the original factor only for the actual compiled native version/cell.

        FULL/HOLD freeze changes; they do not stop P4 reading its current known
        factor. Actual PAPER admission and feature custody remain with the caller.
        """
        query = MultiplierQuery(
            cell=cell, symbol=symbol, family=family, tercile=tercile, now_ns=now_ns
        )
        if query.cell.family is not query.family:
            raise ValueError("multiplier query uses the cell's actual contract family")
        current = self.view
        if current is None or current.compiled is None:
            return None
        if current.compiled.runtime_for(query.cell, strategy_version_id) is None:
            return None
        manifest = current.stored.manifest
        if manifest is None:
            return None
        return m_learn_of(
            manifest, query.cell, query.symbol, query.family, query.tercile, now_ns=query.now_ns
        )
