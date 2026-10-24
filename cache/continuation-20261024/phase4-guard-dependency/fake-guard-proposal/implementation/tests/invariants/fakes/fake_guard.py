# FROZEN: invariant
"""INDEP-02's independent SI1 judge (P4 AMENDMENT 8, PLAN 1652, 1749 and 1778).

The caller supplies a guard-owned world and publications, never a core verdict or arithmetic
callback. Only the independent SI1 kernel judges an emitted raw request. An ordinary integration
adapter may mirror the published bytes into core input types outside this invariant helper.

New INVARIANT file: root must append its final hash/kind to MANIFEST before acceptance.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from hashlib import sha256
from types import MappingProxyType

from trader_safebox import wire
from trader_safebox.guard import rules
from trader_safebox.guard.steps import LadderState


@dataclass(frozen=True, slots=True, kw_only=True)
class PublishedFacts:
    """One independently published wire snapshot and its SI1 citation projection."""

    facts: wire.GuardFacts
    cited: rules.CitedFacts


class FakeGuard:
    """Judge against owned SI1 inputs and resolve only previously published citations.

    This is a synchronous decision fixture, not a production publisher or a supplied verdict.
    Wire records are detached on enrollment; output hashes never enroll a publication.
    """

    def __init__(  # noqa: PLR0913 - SI1's independent operands, each explicit
        self,
        *,
        view: rules.GuardView,
        state: rules.GuardState,
        ceilings: wire.CeilingView,
        steps: LadderState,
        canary: rules.CanaryState,
        publications: tuple[PublishedFacts, ...],
        marks: rules.MarkHistory,
    ) -> None:
        self._view = view
        self._state = state
        self._ceilings = wire.decode(wire.CeilingView, wire.encode(ceilings))
        self._steps = steps
        self._canary = canary
        self._marks = marks
        published: dict[tuple[str, int], rules.CitedFacts] = {}
        for publication in publications:
            raw = wire.encode(publication.facts)
            facts = wire.decode(wire.GuardFacts, raw)
            cited = publication.cited
            if (
                facts.ceiling_set_sha256 != self._ceilings.sha256
                or cited.as_of_ns != facts.as_of_ns
                or set(cited.venues) != set(facts.venues)
                or cited.authorities != facts.registered_authorities
            ):
                raise ValueError("publication belongs to its owned ceiling, time and venues")
            key = sha256(raw).hexdigest(), facts.facts_seq
            if key in published:
                raise ValueError("a publication identity is enrolled once")
            published[key] = replace(
                cited,
                venues=MappingProxyType(dict(cited.venues)),
                authorities=MappingProxyType(dict(cited.authorities)),
            )
        self._published: Mapping[tuple[str, int], rules.CitedFacts] = MappingProxyType(published)

    def check(
        self, request: rules.GuardRequest, *, envelope: wire.GateEnvelope | None
    ) -> rules.GuardDecision:
        """Return the actual kernel decision, with no core helper or supplied financial answer."""
        cited = None
        if (
            envelope is not None
            and envelope.ceiling_set_sha256 == self._ceilings.sha256
            and envelope.guard_facts_sha256 is not None
            and envelope.facts_seq is not None
        ):
            cited = self._published.get((envelope.guard_facts_sha256, envelope.facts_seq))
        return rules.check(
            request,
            envelope=envelope,
            view=self._view,
            state=self._state,
            ceilings=self._ceilings,
            steps=self._steps,
            canary=self._canary,
            cited_facts=cited,
            mark_history=self._marks,
        )
