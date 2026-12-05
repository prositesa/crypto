"""Concrete P10 callables joined to original current adaptation and native registrations.

The supplied selections are P10 definition DATA and actual P16 registration receipts.
Every selection is read again by NativeRegisteredRules in the SAME Core FULL capture.
A callable supplies code availability only; PAPER coverage, feature custody and entry
admission remain with their original Core/P10 owners.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.learn.memory.autopsy_ai import _settle_write
from trader.plans.code_rule_runtime import Crp3RuleRuntime

if TYPE_CHECKING:
    from trader.learn.adapt.registered import NativeRegisteredRules, RegisteredRuleBinding
    from trader.learn.promote.strategy_registration import StrategyRegistrationReceipt
    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_adapt import AdaptSnapshot
    from trader_domain.crp3_plan import Crp3Facts
    from trader_domain.learn_adapt import CellKey
    from trader_domain.plan_eval import TriggerParams
    from trader_domain.risk_intent import StrategyVersionId
    from trader_domain.strategy_definition import CodeRuleDefinition


@dataclass(frozen=True, slots=True)
class CompiledRule:
    binding: RegisteredRuleBinding
    runtime: Crp3RuleRuntime


@dataclass(frozen=True, slots=True)
class CompiledAdaptation:
    stored: AdaptSnapshot
    rules: tuple[CompiledRule, ...]
    holds: tuple[str, ...] = ()

    def rebind(self, committed: AdaptSnapshot) -> CompiledAdaptation:
        """Reuse immutable native code when another actual set selects the SAME RV bytes."""
        manifest = committed.manifest
        if manifest is None:
            return CompiledAdaptation(committed, ())
        selected = {(row.lineage_id, row.rule_version_id) for row in manifest.champions}
        selected.update(
            (row.lineage_id, rule_id)
            for row in manifest.challengers
            for rule_id in row.rule_version_ids
        )
        current = {row.rule_version_id: row for row in committed.rule_versions}
        matched = tuple(
            compiled
            for compiled in self.rules
            if (
                compiled.binding.rule_version.lineage_id,
                compiled.binding.rule_version.rule_version_id,
            )
            in selected
            and compiled.binding.rule_version
            == current.get(compiled.binding.rule_version.rule_version_id)
        )
        available = {
            (row.binding.rule_version.lineage_id, row.binding.rule_version.rule_version_id)
            for row in matched
        }
        holds = set(self.holds) - {"ADAPT_REGISTERED_RULES_UNAVAILABLE"}
        if selected - available:
            holds.add("ADAPT_REGISTERED_RULES_UNAVAILABLE")
        return CompiledAdaptation(committed, matched, tuple(sorted(holds)))

    def runtime_for(
        self, cell: CellKey, strategy_version_id: StrategyVersionId | None
    ) -> Crp3RuleRuntime | None:
        manifest = self.stored.manifest
        if (
            manifest is None
            or strategy_version_id is None
            or cell.regime_bucket == "UNKNOWN"
            or not any(row.cell == cell for row in manifest.cells)
        ):
            return None
        return next(
            (
                row.runtime
                for row in self.rules
                if row.runtime.strategy_version_id == strategy_version_id
                and row.binding.rule_version.lineage_id == cell.lineage_id
            ),
            None,
        )


class NativeCompiledRules:
    """Borrow the SAME Core owner and original fact port; create no registry or writer."""

    def __init__(
        self,
        registered: NativeRegisteredRules,
        *,
        selections: tuple[tuple[CodeRuleDefinition, StrategyRegistrationReceipt], ...],
        facts: Crp3Facts | None,
        params: TriggerParams | None,
    ) -> None:
        self.registered = registered
        self.adaptation = registered.adaptation
        self.owner, self.clock = registered.owner, registered.clock
        self.selections, self.facts, self.params = selections, facts, params

    def capture_pending(self, writer: WriterConnection, *, deadline_ns: int) -> CompiledAdaptation:
        """Read current pointer and actual registrations under one original FULL and H."""
        self.adaptation._deadline(deadline_ns)  # noqa: SLF001 -- Same adaptation owner's original horizon.
        self.adaptation._owned(writer)  # noqa: SLF001 -- Keep the SAME native Core owner/FULL boundary before a physical lease.
        budget = (
            writer.narrow_read_budget(lambda: self.adaptation._deadline(deadline_ns))  # noqa: SLF001 -- Child callback checks H only, never the parent budget.
            if writer._active_read_budget() is not None  # noqa: SLF001 -- Retain the existing original physical lease.
            else writer.read_budget(lambda: self.adaptation._deadline(deadline_ns))  # noqa: SLF001 -- Same original clock/horizon, no relative timeout.
        )
        with budget:
            check = writer.check_read_budget
            check()
            committed = self.adaptation.capture_pending(writer, deadline_ns=deadline_ns)
            manifest = committed.manifest
            if manifest is None:
                return CompiledAdaptation(committed, ())
            selected = {(row.lineage_id, row.rule_version_id) for row in manifest.champions}
            selected.update(
                (row.lineage_id, rule_id)
                for row in manifest.challengers
                for rule_id in row.rule_version_ids
            )
            rules: dict[str, CompiledRule] = {}
            holds: set[str] = set()
            if self.facts is None:
                holds.add("ADAPT_COMPILED_FACTS_UNAVAILABLE")
            if self.params is None:
                holds.add("ADAPT_COMPILED_PARAMS_UNAVAILABLE")
            for definition, receipt in self.selections:
                check()
                if (definition.lineage_id, definition.rule_version_id) not in selected:
                    continue
                resolution = self.registered.resolve_pending(
                    writer,
                    version_id=receipt.registration.strategy_version_id,
                    expected=definition,
                    deadline_ns=deadline_ns,
                )
                binding = resolution.binding
                if binding is None:
                    holds.add("ADAPT_REGISTERED_RULES_UNAVAILABLE")
                    continue
                if self.facts is not None and self.params is not None:
                    native_id = binding.receipt.registration.strategy_version_id
                    actual = Crp3RuleRuntime(
                        definition=binding.definition,
                        version=binding.rule_version,
                        strategy_version_id=native_id,
                        facts=self.facts,
                        clock=self.clock,
                        params=self.params,
                    )
                    rules[native_id] = CompiledRule(binding, actual)
                check()
            result = CompiledAdaptation(committed, tuple(rules.values()), tuple(sorted(holds)))
            result = result.rebind(committed)
            check()
            return result

    async def capture(self, *, deadline_ns: int) -> CompiledAdaptation:
        self.adaptation._deadline(deadline_ns)  # noqa: SLF001 -- Same original admission before the owner job.

        def read(writer: WriterConnection) -> CompiledAdaptation:
            with writer.transaction():
                result = self.capture_pending(writer, deadline_ns=deadline_ns)
            self.adaptation._deadline(deadline_ns)  # noqa: SLF001 -- Real COMMIT/cleanup completed before the same-H postcheck.
            return result

        result = await _settle_write(self.owner.run(read))
        self.adaptation._deadline(deadline_ns)  # noqa: SLF001 -- No page or callable is returned after the original H.
        return result
