"""AUTOPSY bridge to the existing P9 admission/queue/journal owner.

This module opens no journal, creates no ledger and chooses no provider/account.
Composition leaves the owner unset until its actual AUTOPSY path is connected.
Native publication, budget debit, delivery, checked completion and cleanup stay
with that original owner; a public DTO or completed Future grants none of them.
"""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

from trader_domain.brain_autopsy import (
    AutopsyCompletion,
    AutopsyCoreRequest,
    AutopsyExampleRef,
    AutopsyPass1Binding,
    AutopsyPass1Completion,
    AutopsyPass1Input,
    AutopsyPass2Completion,
    AutopsyPass2Input,
    AutopsyStorePass1Ref,
)
from trader_domain.lab_vocab import INT64_MAX

if TYPE_CHECKING:
    from trader_domain.clock import Clock
    from trader_domain.learn_autopsy import BudgetDecision, Pass1Input, Pass1Record, Pass2Request


class AutopsyHoldReason(StrEnum):
    ORIGINAL_OWNER_UNAVAILABLE = (  # fence-guard: REAL Native source absence.
        "AUTOPSY_ORIGINAL_OWNER_UNAVAILABLE"
    )
    ORIGINAL_STORE_UNAVAILABLE = (  # fence-guard: REAL Native source absence.
        "AUTOPSY_ORIGINAL_STORE_UNAVAILABLE"
    )
    ORIGINAL_EXAMPLE_UNAVAILABLE = (  # fence-guard: REAL Native source absence.
        "AUTOPSY_ORIGINAL_EXAMPLE_UNAVAILABLE"
    )
    ORIGINAL_PASS1_UNAVAILABLE = (  # fence-guard: REAL Native source absence.
        "AUTOPSY_ORIGINAL_PASS1_UNAVAILABLE"
    )
    ORIGINAL_FULL_ACK_UNAVAILABLE = (  # fence-guard: REAL Native source absence.
        "AUTOPSY_ORIGINAL_FULL_ACK_UNAVAILABLE"
    )
    ORIGINAL_PUBLICATION_UNAVAILABLE = (  # fence-guard: REAL Native source absence.
        "AUTOPSY_ORIGINAL_PUBLICATION_UNAVAILABLE"
    )


class AutopsyHeldError(RuntimeError):
    def __init__(self, reason: AutopsyHoldReason) -> None:
        self.reason = reason
        super().__init__(reason.value)


class AutopsyBridgeBindingError(ValueError):
    """Original immutable records do not describe the same requested work."""


class OriginalAutopsyStore(Protocol):
    async def autopsy_example_ref(
        self, example_id: str, *, deadline_ns: int
    ) -> AutopsyExampleRef | None: ...

    async def autopsy_pass1_ref(
        self, example_id: str, pass1_record_sha256: str, *, deadline_ns: int
    ) -> AutopsyStorePass1Ref | None: ...


class OriginalAutopsyOwner(Protocol):
    """Implemented by the actual P9 owner, using its existing queue and budgets.

    submit fsyncs the original debit/request/context before delivery and refuses
    an absent original publisher. It retains checked results by stable work id,
    including completion/cancellation races. read_pass1_original re-reads the
    named original AI_CALL and original request/debit/invocation; it never
    treats caller DATA or a done Future as a completion. All methods settle
    their bounded owned children on cancellation and keep original errors.
    """

    async def reserve_autopsy(
        self, example: AutopsyExampleRef, *, deadline_ns: int
    ) -> BudgetDecision: ...

    async def submit_autopsy(
        self, request: AutopsyCoreRequest, *, deadline_ns: int
    ) -> AutopsyCompletion: ...

    async def read_pass1_original(
        self, example: AutopsyExampleRef, record: Pass1Record, *, deadline_ns: int
    ) -> AutopsyPass1Completion | None: ...


class AutopsyClient:
    def __init__(
        self,
        clock: Clock,
        *,
        owner: OriginalAutopsyOwner | None = None,
        store: OriginalAutopsyStore | None = None,
    ) -> None:
        self.clock, self.owner, self.store = clock, owner, store

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
            raise ValueError("AUTOPSY_ORIGINAL_DEADLINE_REQUIRED")
        moment = self.clock.monotonic_ns()
        if type(moment) is not int or moment < 0 or moment >= deadline_ns:
            raise TimeoutError("AUTOPSY_ORIGINAL_DEADLINE_EXPIRED")

    def _ports(self) -> tuple[OriginalAutopsyOwner, OriginalAutopsyStore]:
        if self.owner is None:
            raise AutopsyHeldError(  # fence-guard: REAL Native source absence.
                AutopsyHoldReason.ORIGINAL_OWNER_UNAVAILABLE,
            )
        if self.store is None:
            raise AutopsyHeldError(  # fence-guard: REAL Native source absence.
                AutopsyHoldReason.ORIGINAL_STORE_UNAVAILABLE,
            )
        return self.owner, self.store

    async def _example(self, example_id: str, deadline_ns: int) -> AutopsyExampleRef:
        _, store = self._ports()
        self._deadline(deadline_ns)
        original = await store.autopsy_example_ref(example_id, deadline_ns=deadline_ns)
        self._deadline(deadline_ns)
        if original is None:
            raise AutopsyHeldError(  # fence-guard: REAL Native source absence.
                AutopsyHoldReason.ORIGINAL_EXAMPLE_UNAVAILABLE,
            )
        if original.example_id != example_id:
            raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_EXAMPLE_CHANGED")
        return original

    async def reserve(self, example_id: str, *, deadline_ns: int) -> BudgetDecision:
        owner, _ = self._ports()
        original = await self._example(example_id, deadline_ns)
        budget = await owner.reserve_autopsy(original, deadline_ns=deadline_ns)
        self._deadline(deadline_ns)
        if budget.trade_id != original.trade_id:
            raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_BUDGET_CHANGED")
        return budget

    async def prepare_pass1(
        self,
        example_id: str,
        blind: Pass1Input,
        budget: BudgetDecision,
        *,
        request_key: str,
        deadline_ns: int,
    ) -> AutopsyCoreRequest:
        original = await self._example(example_id, deadline_ns)
        return AutopsyCoreRequest.build(
            request_key=request_key,
            example=original,
            budget=budget,
            deadline_ns=deadline_ns,
            wire=AutopsyPass1Input(blind=blind),
        )

    @staticmethod
    def _publication(completed: AutopsyCompletion) -> None:
        original = completed.publication
        if original is None:
            raise AutopsyHeldError(  # fence-guard: REAL Native source absence.
                AutopsyHoldReason.ORIGINAL_PUBLICATION_UNAVAILABLE,
            )
        journal = completed.journal
        if (
            original.context_ref != f"calls/{journal.call_id}.{original.call_payload_sha256}.json"
            or original.dispatch_record_hash != journal.dispatch_record_hash
            or original.invocation_record_hash != journal.invocation_record_hash
        ):
            raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_PUBLICATION_CHANGED")

    @classmethod
    def _pass1(cls, completed: AutopsyPass1Completion, request: AutopsyCoreRequest) -> None:
        cls._publication(completed)
        recorded = completed.request
        if (
            not isinstance(recorded.wire, AutopsyPass1Input)
            or not recorded.same_work(request)
            or completed.journal.request_id != recorded.request_id
            or completed.record.input_digest != recorded.wire.blind.digest()
            or completed.record.trade_id != recorded.example.trade_id
            or completed.record.reviewer.provider is not recorded.budget.provider
        ):
            raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_PASS1_CHANGED")
        completed.answer()

    async def _pass1_binding(
        self,
        example: AutopsyExampleRef,
        pass1: Pass1Record,
        deadline_ns: int,
    ) -> tuple[AutopsyPass1Binding, AutopsyPass1Completion]:
        owner, store = self._ports()
        self._deadline(deadline_ns)
        completed = await owner.read_pass1_original(example, pass1, deadline_ns=deadline_ns)
        self._deadline(deadline_ns)
        if completed is None:
            raise AutopsyHeldError(  # fence-guard: REAL Native source absence.
                AutopsyHoldReason.ORIGINAL_PASS1_UNAVAILABLE,
            )
        self._pass1(completed, completed.request)
        if completed.request.example != example or completed.record != pass1:
            raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_PASS1_CHANGED")
        committed = await store.autopsy_pass1_ref(
            example.example_id, pass1.digest(), deadline_ns=deadline_ns
        )
        self._deadline(deadline_ns)
        if committed is None:
            raise AutopsyHeldError(  # fence-guard: REAL Native source absence.
                AutopsyHoldReason.ORIGINAL_FULL_ACK_UNAVAILABLE,
            )
        if (
            committed.example_id != example.example_id
            or committed.example_sha256 != example.example_sha256
        ):
            raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_FULL_ACK_CHANGED")
        binding = AutopsyPass1Binding(
            record=completed.record, journal=completed.journal, store=committed
        )
        return binding, completed

    async def prepare_pass2(
        self,
        example_id: str,
        pass1: Pass1Record,
        reveal: Pass2Request,
        budget: BudgetDecision,
        *,
        request_key: str,
        deadline_ns: int,
    ) -> AutopsyCoreRequest:
        original = await self._example(example_id, deadline_ns)
        prior, completed = await self._pass1_binding(original, pass1, deadline_ns)
        if completed.request.budget != budget:
            raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_BUDGET_CHANGED")
        return AutopsyCoreRequest.build(
            request_key=request_key,
            example=original,
            budget=budget,
            deadline_ns=deadline_ns,
            wire=AutopsyPass2Input(first_answer=completed.answer(), reveal=reveal),
            prior=prior,
        )

    async def submit(self, request: AutopsyCoreRequest, *, deadline_ns: int) -> AutopsyCompletion:
        owner, _ = self._ports()
        self._deadline(deadline_ns)
        if request.deadline_mono_ns != deadline_ns:
            raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_DEADLINE_CHANGED")
        observed = await self._example(request.example.example_id, deadline_ns)
        if observed != request.example:
            raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_EXAMPLE_CHANGED")
        if isinstance(request.wire, AutopsyPass2Input):
            prior = request.prior
            if prior is None:
                raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_PASS1_REQUIRED")
            original, first = await self._pass1_binding(observed, prior.record, deadline_ns)
            if (
                original != prior
                or first.answer() != request.wire.first_answer
                or first.request.budget != request.budget
            ):
                raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_PASS1_CHANGED")
        self._deadline(deadline_ns)
        # No legacy submit/submit_v2 fallback, role substitution or synthesized
        # invocation context. The original owner may still refuse the request.
        completed = await owner.submit_autopsy(request, deadline_ns=deadline_ns)
        self._deadline(deadline_ns)
        if not completed.request.same_work(request):
            raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_COMPLETION_CHANGED")
        self._publication(completed)
        if completed.journal.request_id != completed.request.request_id:
            raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_COMPLETION_CHANGED")
        if isinstance(request.wire, AutopsyPass1Input):
            if not isinstance(completed, AutopsyPass1Completion):
                raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_PASS_CHANGED")
            self._pass1(completed, request)
        else:
            if not isinstance(completed, AutopsyPass2Completion):
                raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_PASS_CHANGED")
            if (
                completed.reviewer.kind != "AI"
                or completed.reviewer.provider is not request.budget.provider
            ):
                raise AutopsyBridgeBindingError("AUTOPSY_ORIGINAL_REVIEWER_CHANGED")
            completed.answer()
        return completed
