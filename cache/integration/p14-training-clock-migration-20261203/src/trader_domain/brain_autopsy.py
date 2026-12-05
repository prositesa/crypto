"""Closed AUTOPSY DATA and wire schemas; native P9 owners retain all authority.

Core metadata is separate from the outcome-blind first-pass wire. Journal and
Store locators name specific original records; none of these public values is
an admission, authentication or durability token by itself.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Final, Literal, Self

from pydantic import Field, StrictInt, StrictStr, model_validator

from trader_domain.canonical_json import canonical_bytes, content_id
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Ref
from trader_domain.learn_autopsy import (
    MAX_AI_TEXT_CHARS,
    AiVerdict,
    BudgetDecision,
    Pass1Input,
    Pass1Record,
    Pass2Request,
)
from trader_domain.risk_records import Sha256Hex  # noqa: TC001 -- Pydantic resolves LabModel fields.

if TYPE_CHECKING:
    from trader_domain.brain_invocation import InvocationPublication
    from trader_domain.learn_adapt import Proposer
    from trader_domain.learn_records import TrainingExample


type AutopsyPass = Literal[1, 2]
type AutopsyExampleId = Annotated[StrictStr, Field(pattern=r"^tex_[0-9A-HJKMNP-TV-Z]{26}$")]
type AutopsyRequestId = Annotated[StrictStr, Field(pattern=r"^req_[0-9A-HJKMNP-TV-Z]{26}$")]
type AutopsyCallId = Annotated[StrictStr, Field(pattern=r"^cal_[0-9A-HJKMNP-TV-Z]{26}$")]
type JournalPosition = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
type PositiveSequence = Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]

PASS1: Final = 1
PASS2: Final = 2

AUTOPSY_PASS1_SCHEMA = "brain.autopsy.pass1.v1"
AUTOPSY_PASS2_SCHEMA = "brain.autopsy.pass2.v1"


def autopsy_pass(value: object) -> AutopsyPass:
    if type(value) is int and value == PASS1:
        return 1
    if type(value) is int and value == PASS2:
        return 2
    raise ValueError("AUTOPSY_NATIVE_PASS_REQUIRED")


def autopsy_blind_input(example: TrainingExample) -> Pass1Input:
    """Project only actual decision-time fields; no outcome or selection DATA."""
    identity = example.identity
    references = {
        identity.trade_intent_id,
        *(brain.original_output_ref for brain in example.brains),
    }
    references.update(
        ref
        for ref in (identity.plan_id, identity.plan_family_id, identity.decision_id)
        if ref is not None
    )
    return Pass1Input(
        identity=identity,
        plan=example.plan,
        pack_hash=example.context.pack_hash,
        evidence_refs=tuple(sorted(references)),
        decision_ns=example.timing.decision_ns,
    )


class AutopsyExampleRef(LabModel):
    example_id: AutopsyExampleId
    example_sha256: Sha256Hex
    trade_id: Ref
    blind_input_sha256: Sha256Hex

    @classmethod
    def of(cls, example: TrainingExample) -> Self:
        """DATA projection; the original Store must supply the observed example."""
        return cls(
            example_id=example.example_id,
            example_sha256=example.digest(),
            trade_id=example.identity.trade_id,
            blind_input_sha256=autopsy_blind_input(example).digest(),
        )


class AutopsyPass1Input(LabModel):
    pass_no: Literal[1] = 1
    blind: Pass1Input

    @model_validator(mode="before")
    @classmethod
    def native_pass(cls, value: object) -> object:
        # A discriminator field itself must remain a literal schema. Validate
        # external tag DATA at the model boundary without coercing its value.
        if isinstance(value, dict) and "pass_no" in value:
            autopsy_pass(value["pass_no"])
        return value


class AutopsyPass1Answer(LabModel):
    text: Annotated[
        StrictStr,
        Field(min_length=1, max_length=MAX_AI_TEXT_CHARS, pattern=r"^[\x20-\x7e]+$"),
    ]


class AutopsyPass2Input(LabModel):
    pass_no: Literal[2] = 2
    first_answer: AutopsyPass1Answer
    reveal: Pass2Request

    @model_validator(mode="before")
    @classmethod
    def native_pass(cls, value: object) -> object:
        # A discriminator field itself must remain a literal schema. Validate
        # external tag DATA at the model boundary without coercing its value.
        if isinstance(value, dict) and "pass_no" in value:
            autopsy_pass(value["pass_no"])
        return value


type AutopsyWireInput = Annotated[
    AutopsyPass1Input | AutopsyPass2Input, Field(discriminator="pass_no")
]


class AutopsyJournalRef(LabModel):
    """Zero-based position in the original BrainJournal replay, plus exact hashes."""

    position: JournalPosition
    record_hash: Sha256Hex
    call_id: AutopsyCallId
    request_id: AutopsyRequestId
    response_sha256: Sha256Hex
    dispatch_record_hash: Sha256Hex
    invocation_record_hash: Sha256Hex


class AutopsyStorePass1Ref(LabModel):
    """One specific committed P1 row; never the current global audit head."""

    database_name: Literal["core.db"] = "core.db"
    example_id: AutopsyExampleId
    example_sha256: Sha256Hex
    checkpoint_revision: PositiveSequence
    checkpoint_sha256: Sha256Hex
    audit_sequence: PositiveSequence
    audit_record_hash: Sha256Hex
    pass1_record_sha256: Sha256Hex
    blind_input_sha256: Sha256Hex


class AutopsyPass1Binding(LabModel):
    record: Pass1Record
    journal: AutopsyJournalRef
    store: AutopsyStorePass1Ref

    @model_validator(mode="after")
    def bound(self) -> Self:
        if (
            self.record.answer_hash != self.journal.response_sha256
            or self.store.pass1_record_sha256 != self.record.digest()
            or self.store.blind_input_sha256 != self.record.input_digest
        ):
            raise ValueError("AUTOPSY_ORIGINAL_PASS1_BINDING_DIFFERS")
        return self


def autopsy_request_id(
    request_key: str, example: AutopsyExampleRef, pass_no: AutopsyPass, input_sha256: str
) -> str:
    """Stable work identity; a new operation horizon cannot mint another call."""
    return content_id(
        "req_",
        {
            "kind": "AUTOPSY",
            "request_key": request_key,
            "example_id": example.example_id,
            "example_sha256": example.example_sha256,
            "pass_no": pass_no,
            "input_sha256": input_sha256,
        },
    )


class AutopsyCoreRequest(LabModel):
    kind: Literal["AUTOPSY"] = "AUTOPSY"
    request_key: Ref
    request_id: AutopsyRequestId
    example: AutopsyExampleRef
    pass_no: AutopsyPass
    budget: BudgetDecision
    deadline_mono_ns: Nanoseconds
    input_sha256: Sha256Hex
    wire: AutopsyWireInput
    prior: AutopsyPass1Binding | None

    @model_validator(mode="before")
    @classmethod
    def native_pass(cls, value: object) -> object:
        # A discriminator field itself must remain a literal schema. Validate
        # external tag DATA at the model boundary without coercing its value.
        if isinstance(value, dict) and "pass_no" in value:
            autopsy_pass(value["pass_no"])
        return value

    @model_validator(mode="after")
    def bound(self) -> Self:
        if self.pass_no != self.wire.pass_no or self.input_sha256 != self.wire.digest():
            raise ValueError("AUTOPSY_WIRE_BINDING_DIFFERS")
        if self.request_id != autopsy_request_id(
            self.request_key, self.example, self.pass_no, self.input_sha256
        ):
            raise ValueError("AUTOPSY_REQUEST_ID_DIFFERS")
        if not self.budget.granted or self.budget.trade_id != self.example.trade_id:
            raise ValueError("AUTOPSY_ORIGINAL_BUDGET_REQUIRED")
        if isinstance(self.wire, AutopsyPass1Input):
            if (
                self.prior is not None
                or self.wire.blind.digest() != self.example.blind_input_sha256
                or self.wire.blind.identity.trade_id != self.example.trade_id
            ):
                raise ValueError("AUTOPSY_PASS1_SCOPE_DIFFERS")
        else:
            previous = self.prior
            if previous is None:
                raise ValueError("AUTOPSY_ORIGINAL_PASS1_AND_FULL_ACK_REQUIRED")
            if (
                previous.store.example_id != self.example.example_id
                or previous.store.example_sha256 != self.example.example_sha256
                or previous.store.blind_input_sha256 != self.example.blind_input_sha256
                or previous.record.trade_id != self.example.trade_id
                or previous.record.reviewer.provider is not self.budget.provider
                or self.wire.reveal.trade_id != self.example.trade_id
                or self.wire.reveal.pass1_hash != previous.record.digest()
            ):
                raise ValueError("AUTOPSY_PASS2_ORIGINAL_BINDING_DIFFERS")
        return self

    @classmethod
    def build(
        cls,
        *,
        request_key: str,
        example: AutopsyExampleRef,
        budget: BudgetDecision,
        deadline_ns: int,
        wire: AutopsyPass1Input | AutopsyPass2Input,
        prior: AutopsyPass1Binding | None = None,
    ) -> Self:
        digest = wire.digest()
        return cls(
            request_key=request_key,
            request_id=autopsy_request_id(request_key, example, wire.pass_no, digest),
            example=example,
            pass_no=wire.pass_no,
            budget=budget,
            deadline_mono_ns=deadline_ns,
            input_sha256=digest,
            wire=wire,
            prior=prior,
        )

    def wire_bytes(self) -> bytes:
        """The only prompt DATA projection; Core metadata is never included."""
        return self.wire.canonical_bytes()

    def same_work(self, other: AutopsyCoreRequest) -> bool:
        """Historical completed work retains its original recorded horizon."""
        first = self.model_dump(mode="python", exclude={"deadline_mono_ns"})
        second = other.model_dump(mode="python", exclude={"deadline_mono_ns"})
        return canonical_bytes(first) == canonical_bytes(second)


def autopsy_schema_id(pass_no: AutopsyPass) -> str:
    pass_no = autopsy_pass(pass_no)
    if pass_no == 1:
        return AUTOPSY_PASS1_SCHEMA
    if pass_no == PASS2:
        return AUTOPSY_PASS2_SCHEMA
    raise ValueError("AUTOPSY_PASS_REFUSED")


def autopsy_schema_bytes(pass_no: AutopsyPass) -> bytes:
    pass_no = autopsy_pass(pass_no)
    model: type[LabModel]
    if pass_no == 1:
        model = AutopsyPass1Answer
    elif pass_no == PASS2:
        model = AiVerdict
    else:
        raise ValueError("AUTOPSY_PASS_REFUSED")
    return canonical_bytes(model.model_json_schema())


@dataclass(frozen=True, slots=True)
class AutopsyPass1Completion:
    """Actual owner supplies raw retained answer and its original publication."""

    request: AutopsyCoreRequest
    answer_json: bytes
    record: Pass1Record
    journal: AutopsyJournalRef
    publication: InvocationPublication | None

    def answer(self) -> AutopsyPass1Answer:
        if (
            self.request.pass_no != 1
            or hashlib.sha256(self.answer_json).hexdigest() != self.record.answer_hash
            or self.record.answer_hash != self.journal.response_sha256
        ):
            raise ValueError("AUTOPSY_ORIGINAL_PASS1_ANSWER_DIFFERS")
        return AutopsyPass1Answer.from_bytes(self.answer_json)


@dataclass(frozen=True, slots=True)
class AutopsyPass2Completion:
    """The original P9 checked result, not an adaptation verdict or a config grant."""

    request: AutopsyCoreRequest
    answer_json: bytes
    reviewer: Proposer
    journal: AutopsyJournalRef
    publication: InvocationPublication | None

    def answer(self) -> AiVerdict:
        if (
            self.request.pass_no != PASS2
            or hashlib.sha256(self.answer_json).hexdigest() != self.journal.response_sha256
        ):
            raise ValueError("AUTOPSY_ORIGINAL_PASS2_ANSWER_DIFFERS")
        return AiVerdict.from_bytes(self.answer_json)


type AutopsyCompletion = AutopsyPass1Completion | AutopsyPass2Completion
