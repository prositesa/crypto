"""Join an original native registration to P10's implemented CRP3 definition.

The result is a source binding. It grants no installed-code, current-stage,
account, HUMAN, configuration or trading authority.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
from typing import TYPE_CHECKING

from trader.learn.memory.autopsy_ai import _settle_write
from trader.plans.catalogue import rule_definition
from trader.store.migrate import require_full
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_adapt import RuleVersion
from trader_domain.rule_specs import CRP3_LOOKBACKS, LOOKBACK

if TYPE_CHECKING:
    from trader.learn.promote.strategy_registration import StrategyRegistrationReceipt
    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_adapt import LearnAdaptRepository, RuleVersionProvenance
    from trader.store.repos.strategy import StrategyRepository
    from trader_domain.risk_intent import StrategyVersionId
    from trader_domain.strategy_definition import CodeRuleDefinition


class RegisteredRuleError(ValueError):
    """The supplied repositories or writer do not share the original Core owner."""


class RegisteredRuleHold(StrEnum):
    NATIVE_STRATEGY_UNAVAILABLE = "NATIVE_STRATEGY_UNAVAILABLE"
    RULE_SOURCE_UNAVAILABLE = "RULE_SOURCE_UNAVAILABLE"
    RULE_SOURCE_MISMATCH = "RULE_SOURCE_MISMATCH"
    EXPECTED_DEFINITION_UNAVAILABLE = "EXPECTED_DEFINITION_UNAVAILABLE"
    EXPECTED_METADATA_MISMATCH = "EXPECTED_METADATA_MISMATCH"
    UNSUPPORTED_CODE_DEFINITION = "UNSUPPORTED_CODE_DEFINITION"
    CODE_DEFINITION_MISMATCH = "CODE_DEFINITION_MISMATCH"


@dataclass(frozen=True, slots=True)
class RegisteredRuleBinding:
    definition: CodeRuleDefinition
    rule_version: RuleVersion
    provenance: RuleVersionProvenance
    receipt: StrategyRegistrationReceipt


@dataclass(frozen=True, slots=True)
class RegisteredRuleResolution:
    binding: RegisteredRuleBinding | None
    hold: RegisteredRuleHold | None


class NativeRegisteredRules:
    """Read both original records on their same existing Core FULL writer."""

    def __init__(self, adaptation: LearnAdaptRepository, strategies: StrategyRepository) -> None:
        owner = adaptation.owner
        if (
            owner is not strategies.owner
            or adaptation.clock is not owner.clock
            or strategies.clock is not owner.clock
        ):
            raise RegisteredRuleError("REGISTERED_RULE_SAME_CORE_OWNER_AND_CLOCK_REQUIRED")
        self.adaptation, self.strategies = adaptation, strategies
        self.owner, self.clock = owner, owner.clock

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
            raise ValueError("REGISTERED_RULE_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("REGISTERED_RULE_ORIGINAL_DEADLINE_ENDED")

    def _check(self, writer: WriterConnection, deadline_ns: int) -> None:
        writer.check_read_budget()
        self._deadline(deadline_ns)

    def _resolve(  # noqa: PLR0911 -- Each missing original or unsupported join has an explicit HOLD.
        self,
        writer: WriterConnection,
        *,
        version_id: StrategyVersionId,
        expected: CodeRuleDefinition | None,
        deadline_ns: int,
    ) -> RegisteredRuleResolution:
        receipt = self.strategies.read_pending(
            writer, version_id=version_id, deadline_ns=deadline_ns
        )
        if receipt is None:
            return RegisteredRuleResolution(None, RegisteredRuleHold.NATIVE_STRATEGY_UNAVAILABLE)
        registration = receipt.registration
        source = registration.rule_source
        provenance = self.adaptation.rule_version_provenance_pending(
            writer,
            set_id=source.adapt_set_id,
            rule_id=source.rule_version_id,
            deadline_ns=deadline_ns,
        )
        if provenance is None:
            return RegisteredRuleResolution(None, RegisteredRuleHold.RULE_SOURCE_UNAVAILABLE)
        if (
            source.rule_version_id != provenance.rule_version_id
            or source.adapt_set_id != provenance.adapt_set_id
            or source.manifest_sha256 != provenance.manifest_sha256
            or source.original_audit_sequence != provenance.audit_sequence
            or source.original_record_hash != provenance.audit_record_hash
            or source.original_utc_ns != provenance.recorded_utc_ns
            or source.rule_version_sha256 != provenance.rule_version_sha256
            or source.database_name != provenance.database_name
            or sha256(provenance.rule_version_json).hexdigest() != source.rule_version_sha256
        ):
            return RegisteredRuleResolution(None, RegisteredRuleHold.RULE_SOURCE_MISMATCH)
        # These bytes are the specific native RuleVersion, never the semantic
        # definition body or a guessed rv_ conversion of the strategy identifier.
        rule = RuleVersion.from_bytes(provenance.rule_version_json)
        self._check(writer, deadline_ns)
        if expected is None:
            return RegisteredRuleResolution(
                None, RegisteredRuleHold.EXPECTED_DEFINITION_UNAVAILABLE
            )
        if (
            expected.strategy_id != registration.strategy_id
            or expected.major != registration.major
            or expected.minor != registration.minor
            or expected.rule_version_id != rule.rule_version_id
            or expected.change_class != rule.change_class
        ):
            return RegisteredRuleResolution(None, RegisteredRuleHold.EXPECTED_METADATA_MISMATCH)
        if expected.param_values != rule.params:
            return RegisteredRuleResolution(None, RegisteredRuleHold.CODE_DEFINITION_MISMATCH)
        selected_n = next((item.value for item in rule.params if item.name == LOOKBACK), None)
        # Match the original discrete choices before converting; no truncation
        # or unbounded Decimal-to-int allocation can manufacture an n selection.
        n = next((choice for choice in CRP3_LOOKBACKS if choice == selected_n), None)
        if n is None:
            return RegisteredRuleResolution(None, RegisteredRuleHold.UNSUPPORTED_CODE_DEFINITION)
        try:
            rebuilt = rule_definition(
                rule,
                expected.param_specs,
                strategy_id=registration.strategy_id,
                major=registration.major,
                minor=registration.minor,
                source_pins=expected.source_pins,
                n=n,
                timeframe=expected.timeframe,
                side=expected.side,
            )
        except ValueError:
            # Only the actual factory's unsupported external coordinates become
            # HOLD. Native decoding, Store, audit and deadline errors stay visible.
            return RegisteredRuleResolution(None, RegisteredRuleHold.UNSUPPORTED_CODE_DEFINITION)
        self._check(writer, deadline_ns)
        body = rebuilt.content_bytes()
        if (
            body != expected.content_bytes()
            or body != receipt.definition_bytes
            or sha256(body).hexdigest() != registration.content_sha256
            or rebuilt.content_sha256() != registration.content_sha256
            or expected.content_sha256() != registration.content_sha256
        ):
            return RegisteredRuleResolution(None, RegisteredRuleHold.CODE_DEFINITION_MISMATCH)
        return RegisteredRuleResolution(
            RegisteredRuleBinding(rebuilt, rule, provenance, receipt), None
        )

    def resolve_pending(
        self,
        writer: WriterConnection,
        *,
        version_id: StrategyVersionId,
        expected: CodeRuleDefinition | None,
        deadline_ns: int,
    ) -> RegisteredRuleResolution:
        """Join within the caller's FULL, retaining any original physical read lease."""
        self._deadline(deadline_ns)
        if not self.owner.audit_connection_is_owned(writer):
            raise RegisteredRuleError("REGISTERED_RULE_WRITER_NOT_OWNED")
        require_full(writer)
        if not writer.transaction_active:
            raise RegisteredRuleError("REGISTERED_RULE_CALLER_TRANSACTION_REQUIRED")
        budget = (
            writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
            if writer._active_read_budget() is not None  # noqa: SLF001 -- Preserve the caller's original physical lease and its horizon.
            else writer.read_budget(lambda: self._deadline(deadline_ns))
        )
        with budget:
            self._check(writer, deadline_ns)
            result = self._resolve(
                writer, version_id=version_id, expected=expected, deadline_ns=deadline_ns
            )
            self._check(writer, deadline_ns)
        return result

    async def resolve(
        self,
        *,
        version_id: StrategyVersionId,
        expected: CodeRuleDefinition | None,
        deadline_ns: int,
    ) -> RegisteredRuleResolution:
        """Settle one original owner job, without leaving a reader after cancellation."""
        self._deadline(deadline_ns)

        def operation(writer: WriterConnection) -> RegisteredRuleResolution:
            self._deadline(deadline_ns)
            with writer.transaction():
                result = self.resolve_pending(
                    writer, version_id=version_id, expected=expected, deadline_ns=deadline_ns
                )
                self._check(writer, deadline_ns)
            self._deadline(deadline_ns)
            return result

        result = await _settle_write(self.owner.run(operation))
        self._deadline(deadline_ns)
        return result
