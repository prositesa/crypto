"""LE11 hypothesis records: what a pattern or an AI research proposal becomes for LE12 (L0).

Learning PLAN LE11 ("Only VALIDATED or REGIME_SPECIFIC patterns become hypotheses"), 3.1 (an AI
may only PROPOSE a hypothesis or a variant; it never supplies a metric, a label or a gate input,
LR-04), 4.3 (the LE11 table ``hypothesis`` [M]), LE12 (proposals enter S0; pre-registered
hypotheses) and AMENDMENT JESSE-20261108 (point-in-time availability: nothing sees a later
outcome).

Origins (closed, ``HypothesisOrigin``):
    PATTERN              a VALIDATED or REGIME_SPECIFIC ``learn_memory.PatternResult`` bound to its
                         ``PatternCandidate`` by ``pattern_ref``; the proposer is CODE;
    AI_RESEARCH_ANALYST  an AI research proposal; the proposer is an AI with the full
                         ``learn_adapt.Proposer`` provenance (provider, model, CLI version and
                         episode), whichever ``brain_catalog.ProviderId`` it came from.
PLAN LE11's third origin, KNOWLEDGE ("STRATEGY-LAB CANDIDATE cards become hypothesis rows"), is
ABSENT on purpose: no Strategy-Lab card contract exists yet (``learn_pack.KnowledgeCard`` is a
pack section with no CANDIDATE status), so it arrives with that contract and is never guessed
here. A HUMAN proposer is no origin of this module and is refused.

A hypothesis holds its reference and origin, the proposer, for PATTERN the source ``pattern_ref``
and its verdict, the regime scope, for an AI proposal its statement, the registration time
``registered_ns``, the later ``window_open_ns`` from which LE12 tests it (pre-registered: the test
window opens strictly after the registration), and ``content_sha256``, the SHA-256 of the
canonical JSON of every other field (content identity, not an authenticated proof).

Regime scope: for REGIME_SPECIFIC exactly the PatternResult's ``positive_regimes``; for VALIDATED
every evaluated regime, which is the same tuple because a VALIDATED PatternResult has no
``other_regimes`` (``learn_memory.PatternResult``). An AI proposal is scoped to every
``RegimeBucket``: which regimes a test sees is decided by code (the V5 regime split), never by an
AI (PLAN 3.1: no gate input from an AI).

Point in time: a PATTERN hypothesis is registered strictly after the last confirmation event of
its candidate, so after every event its verdict rests on (every discovery event is at or before
the candidate's registration and every confirmation event after it).

An AI statement is text DATA typed ``brain_pack.LessonText`` (1 to 300 printable ASCII
characters, the brain pack's own rule, reused). No decision here reads it: it changes no other
field. No metric, p-value, mean, label or gate input can be passed: the builders take none and
the record has no such field and refuses any extra one.

Each guard is one named function, so each can be deleted alone. A PatternResult is the caller's
DATA: it is bound to its candidate by ``pattern_ref`` and checked against the candidate's
evidence times, but discovery is not rerun here (V2 depends on the whole family). A record is
DATA; it publishes, persists, authenticates and activates nothing.

Pure L0: no clock, entropy, I/O, storage, configuration default or trader import.
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final, Self

from pydantic import Field, model_validator

from trader_domain.brain_pack import LessonText, RegimeBucket
from trader_domain.canonical_json import canonical_sha256
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_adapt import Proposer
from trader_domain.learn_memory import (
    PatternCandidate,
    PatternResult,
    PatternVerdict,
    may_become_hypothesis,
)
from trader_domain.risk_records import Sha256Hex, plain_object

ALL_REGIMES: Final = tuple(RegimeBucket)
"""Every regime bucket in declaration order: the scope of an AI proposal."""
DIGEST_FIELD: Final = "content_sha256"


class HypothesisOrigin(StrEnum):
    """Where a hypothesis comes from; KNOWLEDGE waits for its card contract (module docstring)."""

    PATTERN = "PATTERN"
    AI_RESEARCH_ANALYST = "AI_RESEARCH_ANALYST"


PROPOSER_KIND: Final[Mapping[HypothesisOrigin, str]] = MappingProxyType(
    {HypothesisOrigin.PATTERN: "CODE", HypothesisOrigin.AI_RESEARCH_ANALYST: "AI"}
)
"""The one ``Proposer.kind`` each origin accepts; HUMAN is none of them."""


class HypothesisRefusal(StrEnum):
    """Why a hypothesis is refused; each guard has its own reason."""

    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    NOT_BOUND = "NOT_BOUND"
    BEFORE_EVIDENCE = "BEFORE_EVIDENCE"
    PROPOSER = "PROPOSER"
    SOURCE = "SOURCE"
    STATEMENT = "STATEMENT"
    SCOPE = "SCOPE"
    WINDOW = "WINDOW"
    DIGEST = "DIGEST"


class HypothesisRefusedError(ValueError):
    """A refused hypothesis; ``reason`` is the single closed cause."""

    def __init__(self, reason: HypothesisRefusal, detail: str) -> None:
        super().__init__(f"{reason.value}: {detail}")
        self.reason = reason


# --- the guards (each alone, so a test can delete each) -----------------------------------------


def _eligible(verdict: PatternVerdict) -> bool:
    """PLAN LE11: only VALIDATED or REGIME_SPECIFIC patterns become hypotheses."""
    return may_become_hypothesis(verdict)


def _bound(candidate: PatternCandidate, result: PatternResult) -> bool:
    """The verdict is the bound candidate's own: the same ``pattern_ref``."""
    return result.pattern_ref == candidate.pattern_ref


def _after_evidence(candidate: PatternCandidate, registered_ns: int) -> bool:
    """Registered strictly after the last confirmation event; no confirmation is no evidence."""
    return bool(candidate.confirmation) and registered_ns > max(
        event.at_ns for event in candidate.confirmation
    )


def _proposer_fits(origin: HypothesisOrigin, proposer: Proposer) -> bool:
    """CODE for PATTERN, AI for AI_RESEARCH_ANALYST; a HUMAN proposer fits neither."""
    return proposer.kind == PROPOSER_KIND[origin]


def _source_fits(
    origin: HypothesisOrigin, pattern_ref: str | None, verdict: PatternVerdict | None
) -> bool:
    """A PATTERN hypothesis names its pattern and verdict; an AI proposal names neither."""
    if origin is HypothesisOrigin.PATTERN:
        return pattern_ref is not None and verdict is not None
    return pattern_ref is None and verdict is None


def _statement_fits(origin: HypothesisOrigin, statement: str | None) -> bool:
    """Only an AI proposal carries a statement, and it always does."""
    return (statement is not None) is (origin is HypothesisOrigin.AI_RESEARCH_ANALYST)


def _scope_fits(
    origin: HypothesisOrigin, verdict: PatternVerdict | None, scope: tuple[RegimeBucket, ...]
) -> bool:
    """Distinct regimes in declaration order; every regime for an AI proposal; never every
    regime for REGIME_SPECIFIC (it excludes at least one evaluated regime)."""
    if scope != tuple(regime for regime in RegimeBucket if regime in scope):
        return False
    if origin is HypothesisOrigin.AI_RESEARCH_ANALYST:
        return scope == ALL_REGIMES
    return verdict is not PatternVerdict.REGIME_SPECIFIC or scope != ALL_REGIMES


def _window_after_registration(registered_ns: int, window_open_ns: int) -> bool:
    """Pre-registered: the test window opens strictly after the registration."""
    return registered_ns < window_open_ns


def hypothesis_digest(content: Mapping[str, object]) -> str:
    """SHA-256 of the canonical JSON of every field but ``content_sha256``."""
    body = {name: value for name, value in content.items() if name != DIGEST_FIELD}
    return canonical_sha256(plain_object(body))


def _digest_fits(content: Mapping[str, object], digest: str) -> bool:
    return hypothesis_digest(content) == digest


# --- the record ----------------------------------------------------------------------------------


class Hypothesis(LabModel):
    """One pre-registered hypothesis; DATA for LE12, never a result, a gate input or a permission.

    ``pattern_ref`` and ``pattern_verdict`` are set for PATTERN only, ``statement`` for
    AI_RESEARCH_ANALYST only (``brain_pack.LessonText``: no decision reads it).
    """

    hypothesis_ref: Ref
    origin: HypothesisOrigin
    proposer: Proposer
    pattern_ref: Ref | None
    pattern_verdict: PatternVerdict | None
    regime_scope: Annotated[
        tuple[RegimeBucket, ...], Field(min_length=1, max_length=len(ALL_REGIMES))
    ]
    statement: LessonText | None
    registered_ns: Nanoseconds
    window_open_ns: Nanoseconds
    content_sha256: Sha256Hex

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        origin = self.origin
        if not _proposer_fits(origin, self.proposer):
            raise HypothesisRefusedError(
                HypothesisRefusal.PROPOSER,
                f"a {origin.value} hypothesis is proposed by {PROPOSER_KIND[origin]}",
            )
        if not _source_fits(origin, self.pattern_ref, self.pattern_verdict):
            raise HypothesisRefusedError(
                HypothesisRefusal.SOURCE, "PATTERN names its pattern and verdict, an AI neither"
            )
        if not _statement_fits(origin, self.statement):
            raise HypothesisRefusedError(
                HypothesisRefusal.STATEMENT, "only an AI proposal carries a statement"
            )
        if self.pattern_verdict is not None and not _eligible(self.pattern_verdict):
            raise HypothesisRefusedError(
                HypothesisRefusal.NOT_ELIGIBLE,
                "only VALIDATED or REGIME_SPECIFIC patterns become hypotheses",
            )
        if not _scope_fits(origin, self.pattern_verdict, self.regime_scope):
            raise HypothesisRefusedError(
                HypothesisRefusal.SCOPE, "the regime scope does not fit the origin and verdict"
            )
        if not _window_after_registration(self.registered_ns, self.window_open_ns):
            raise HypothesisRefusedError(
                HypothesisRefusal.WINDOW, "the test window opens strictly after the registration"
            )
        if not _digest_fits(self.model_dump(), self.content_sha256):
            raise HypothesisRefusedError(
                HypothesisRefusal.DIGEST, "content_sha256 is the digest of the other fields"
            )
        return self


# --- the builders --------------------------------------------------------------------------------


def regime_scope_of(result: PatternResult) -> tuple[RegimeBucket, ...]:
    """The regimes a pattern hypothesis claims: ``positive_regimes`` (the module docstring)."""
    return PatternResult.model_validate(result).positive_regimes


def _sealed(content: dict[str, object]) -> Hypothesis:
    return Hypothesis.model_validate({**content, DIGEST_FIELD: hypothesis_digest(content)})


def hypothesis_from_pattern(
    *,
    hypothesis_ref: str,
    candidate: PatternCandidate,
    result: PatternResult,
    proposer: Proposer,
    registered_ns: int,
    window_open_ns: int,
) -> Hypothesis:
    """A VALIDATED or REGIME_SPECIFIC pattern as a pre-registered hypothesis.

    Raises:
        HypothesisRefusedError: the verdict is not eligible, belongs to another pattern, or the
            registration is at or before the last confirmation event (or there is none).
        pydantic.ValidationError: the record refuses (proposer, scope, window, field types).
    """
    checked_candidate = PatternCandidate.model_validate(candidate)
    checked = PatternResult.model_validate(result)
    if not _eligible(checked.verdict):
        raise HypothesisRefusedError(
            HypothesisRefusal.NOT_ELIGIBLE,
            "only VALIDATED or REGIME_SPECIFIC patterns become hypotheses",
        )
    if not _bound(checked_candidate, checked):
        raise HypothesisRefusedError(
            HypothesisRefusal.NOT_BOUND, "the verdict belongs to another pattern"
        )
    if not _after_evidence(checked_candidate, registered_ns):
        raise HypothesisRefusedError(
            HypothesisRefusal.BEFORE_EVIDENCE,
            "registered at or before the last confirmation event of the pattern",
        )
    return _sealed(
        {
            "hypothesis_ref": hypothesis_ref,
            "origin": HypothesisOrigin.PATTERN,
            "proposer": Proposer.model_validate(proposer),
            "pattern_ref": checked_candidate.pattern_ref,
            "pattern_verdict": checked.verdict,
            "regime_scope": regime_scope_of(checked),
            "statement": None,
            "registered_ns": registered_ns,
            "window_open_ns": window_open_ns,
        }
    )


def hypothesis_from_ai(
    *,
    hypothesis_ref: str,
    proposer: Proposer,
    statement: str,
    registered_ns: int,
    window_open_ns: int,
) -> Hypothesis:
    """An AI research proposal as a pre-registered hypothesis over every regime.

    The statement is DATA; there is no parameter for a metric, a p-value, a mean, a label or a
    gate input (PLAN 3.1, LR-04).

    Raises:
        pydantic.ValidationError: the proposer lacks its provenance, or the record refuses.
    """
    return _sealed(
        {
            "hypothesis_ref": hypothesis_ref,
            "origin": HypothesisOrigin.AI_RESEARCH_ANALYST,
            "proposer": Proposer.model_validate(proposer),
            "pattern_ref": None,
            "pattern_verdict": None,
            "regime_scope": ALL_REGIMES,
            "statement": statement,
            "registered_ns": registered_ns,
            "window_open_ns": window_open_ns,
        }
    )
