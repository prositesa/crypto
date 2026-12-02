"""LE10 proposal queue policy: sources, provenance, dedupe, canonical order, dispositions (pure L0).

Learning PLAN LE10 (Files: the Core ``ProposalQueue`` of src/trader/learn/adapt/proposals.py;
Behaviour: the five proposal sources, AI proposals with provenance that face the same code
evidence), 5.10 (the freeze table, the UNFREEZE re-evaluation and PIN), 3.3 G1, section 8 (an
unreadable freeze state counts as FULL), LE12 (ORDERED proposals, priority = plateau score)
and section 13 (the pending queue shows WOULD_CHANGE items while frozen; ``learn.veto``).

This is the pure policy behind the future Core ProposalQueue: a deterministic function of
caller-supplied typed entries and controls. No clock, entropy, I/O, storage, configuration
default or trader import. It persists, journals, admits and applies nothing; a review is DATA.
Core binds it to the adapt_proposal and adapt_eval tables, the journal and the actual freeze,
pin and veto records later (BLOCKED on LE4/LE5). A RELEASE only hands the entry on to
``learn_admission.evaluate_admission``, which still enforces the step caps, cooldowns, caps,
the loss hold and post-rollback evidence/cooldown.

Provenance of an entry (each rule is its own named guard; the guards are disjoint, so no
refusal masks another):
* ``_human_proposer``: a HUMAN proposer is refused. People act through the learn.* verbs of
  PLAN section 13 (freeze, unfreeze, undo, pin, restore, veto), never as a queued proposal;
* ``_ai_outside_analyst`` and ``_analyst_by_code``: AI_RESEARCH_ANALYST is the source of an AI
  proposer, and only of it; with the HUMAN refusal every other source is a CODE proposer;
* ``_episode_unbound``: an AI entry's ``source_ref`` is its proposer's ``episode_ref``;
* ``_ai_gate_number``: an AI entry carries no number the gate reads (LR-04, PLAN 3.1): no
  member or joint frequency prediction. Core computes those by code before admission;
* ``_plateau_off_lab``: only a LAB_RESULT carries a plateau score, and it must.
No provider eligibility rule and no default provider live here: eligibility belongs to the
provider settings of Phase 9 (PLAN 3.2 N7), so every ``ProviderId`` proposes alike.

Order (total; the input order never changes the bytes): TIGHTEN before LOOSEN (G1: a TIGHTEN
applies at once), then ``received_ns``, then the plateau score descending (an absent score
last; LE12's priority), then ``proposal_id``. A source has no rank of its own. An entry's
direction is ``learn_adapt.classify_change`` on each member, reduced as learn_admission does
it: TIGHTEN only when every member is a TIGHTEN; MIXED, NEUTRAL and an unregistered parameter
count as LOOSEN (G1).

Dispositions: ``QueueDisposition``; its declaration order is the total precedence. Every
disposition rule reads the entry alike, whoever proposed it: an AI_RESEARCH_ANALYST entry of
any brain meets the freeze table, the pin, the veto, the UNFREEZE re-check and the one step per
parameter exactly as a code entry does (LE10 "they face the same code evidence").

Core obligations (this pure policy cannot enforce them; Core does when it binds the queue):
* a vetoed entry stays among the supplied ``entries`` while any entry of its vector is queued.
  The dedupe anchors on the first supplied entry of a vector, so a review whose entries no
  longer hold a vetoed first entry anchors on the next entry of that vector and may release it;
* Core computes ``vector_hash`` by code from the changed parameter vector and never takes it
  from an AI proposal: the queue trusts it for the dedupe and the anchor, so a supplied
  colliding hash would merge one proposal into another;
* an AI entry carries no frequency prediction (``_ai_gate_number``), so Core computes the
  predictions by code before ``learn_admission`` reads a released AI entry.

Open owner decisions (BLOCKED). The behaviour below is the current literal reading and stays
unchanged until the owner decides:
1. The veto names one proposal (option 1, implemented: section 13 "learn.veto (a proposal)"),
   or every entry of its vector (option 2: an entry sharing a vector_hash with a vetoed entry
   is itself VETOED).
2. A PIN holds a TIGHTEN too (implemented: 5.10 "no learned change in that scope"), although
   the 5.10 UNDO note lets the hard triggers still act under a HUMAN_PIN.
3. RECHECK_EVIDENCE after an UNFREEZE delays a TIGHTEN too (implemented: 5.10 "the queue is
   re-evaluated"), against PLAN 3.3 G1 "a TIGHTEN applies at once".
4. The dedupe is keyed on ``vector_hash`` alone, across scopes (implemented: the literal LE10
   rule), so a pin or freeze that holds one lineage's kept entry also holds another lineage's
   same-vector entry. The alternatives are a key on (scope.lineage_id, vector_hash), or a DATA
   refusal of one vector_hash in two scopes or with two different change lists.
"""

from collections.abc import Sequence
from enum import StrEnum
from fractions import Fraction
from typing import Final, Literal, Self

from pydantic import StrictBool, model_validator

from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_adapt import (
    ParamChange,
    ParamSpec,
    ProposalId,
    Proposer,
    classify_change,
)
from trader_domain.learn_admission import AdmissionCandidate, AdmissionScope
from trader_domain.learn_records import LearningRawDecimal
from trader_domain.learn_vocab import Direction, FreezeMode

_DAY_NS: Final = 86_400_000_000_000
EVIDENCE_RECHECK_NS: Final = 7 * _DAY_NS
"""PLAN 5.10 UNFREEZE: "evidence older than 7 days is re-checked". Evidence that ended exactly
7 days before now is not older; one nanosecond more is."""

type QueueDirection = Literal[Direction.TIGHTEN, Direction.LOOSEN]
type ParameterKey = tuple[str, str]
"""One parameter of one base rule version: (rule_version_id, name)."""


class ProposalSource(StrEnum):
    """The five proposal sources of PLAN LE10 (Behaviour, "Proposal sources")."""

    THROTTLE = "THROTTLE"
    """A rule THROTTLE asks to "re-tune or retire"."""
    WEEKLY_SCHEDULE = "WEEKLY_SCHEDULE"
    LAB_RESULT = "LAB_RESULT"
    """An LE12 Lab result: ORDERED by its plateau score."""
    KNOWLEDGE_CARD = "KNOWLEDGE_CARD"
    """A knowledge-card re-parameterisation."""
    AI_RESEARCH_ANALYST = "AI_RESEARCH_ANALYST"
    """An AI RESEARCH_ANALYST proposal, with provenance; it faces the same code evidence."""


class QueueDisposition(StrEnum):
    """What one review does with one entry. The declaration order is the precedence: the first
    rule that applies decides, so every entry has exactly one disposition.

    VETOED: a person vetoed this ``proposal_id`` (learn.veto "(a proposal)", PLAN section 13).
        A vetoed entry still anchors the dedupe of its vector when it is the first supplied
        entry of that vector: then, in this review, every later unvetoed entry of that vector
        is its DUPLICATE and is not released. That holds only while Core keeps supplying the
        vetoed entry (a Core obligation of the module docstring); a veto of a later entry of a
        vector protects nothing beyond that proposal (open decision 1).
    DUPLICATE: an earlier entry (canonical order), a VETOED one included, has the same candidate
        ``vector_hash`` (across scopes: open decision 4). The first entry of the vector is the
        kept entry: it lists every merged ``proposal_id`` and carries the remaining decision for
        all of them (a VETOED kept entry releases none of them). A veto of a later entry of a
        vector names that proposal alone and leaves the first entry's decision (it is VETOED
        itself, never DUPLICATE).
    PINNED: the candidate scope overlaps a pin (``AdmissionScope.overlaps``): "no learned change
        in that scope until unpinned" (5.10), a TIGHTEN included (open decision 2).
    WOULD_CHANGE: the freeze table of 5.10 holds it. OFF holds nothing; HOLD holds every LOOSEN
        while a TIGHTEN still applies at once (LM28); FULL and REVERT_TO_BASELINE hold every
        layer (LM10); an unreadable state (None) counts as FULL (section 8, LM30).
    RECHECK_EVIDENCE: in the re-evaluation after an UNFREEZE, the code-measured evidence the
        entry holds ended more than ``EVIDENCE_RECHECK_NS`` before now (5.10), a TIGHTEN
        included (open decision 3).
    WAITS_FOR_PARAMETER: an earlier released entry of this review steps the same parameter
        (rule_version_id, name): at most one step per parameter per review (5.10).
    RELEASE: handed on to ``learn_admission.evaluate_admission`` (cooldowns, caps, fresh evidence);
        a released AI entry first gets its code-computed frequency predictions from Core.
    """

    VETOED = "VETOED"
    DUPLICATE = "DUPLICATE"
    PINNED = "PINNED"
    WOULD_CHANGE = "WOULD_CHANGE"
    RECHECK_EVIDENCE = "RECHECK_EVIDENCE"
    WAITS_FOR_PARAMETER = "WAITS_FOR_PARAMETER"
    RELEASE = "RELEASE"


class QueueEntry(LabModel):
    """One queued proposal. ``received_ns`` is the instant Core received it;
    ``plateau_score`` is the LE12 plateau score of a LAB_RESULT (only it carries one, and it
    must); ``evidence_end_ns`` is the end of the code-measured evidence window the entry
    already holds, or None when it holds none yet. No field has a default."""

    proposal_id: ProposalId
    source: ProposalSource
    source_ref: Ref
    proposer: Proposer
    candidate: AdmissionCandidate
    received_ns: Nanoseconds
    plateau_score: LearningRawDecimal | None
    evidence_end_ns: Nanoseconds | None

    @model_validator(mode="after")
    def _provenance(self) -> Self:
        if _human_proposer(self):
            raise ValueError("a person acts through the learn verbs, never as a queued proposer")
        if _ai_outside_analyst(self):
            raise ValueError("an AI proposal enters only as an AI_RESEARCH_ANALYST source")
        if _analyst_by_code(self):
            raise ValueError("an AI_RESEARCH_ANALYST source carries its AI proposer")
        if _episode_unbound(self):
            raise ValueError("an AI source reference is its proposer's episode")
        if _ai_gate_number(self):
            raise ValueError("an AI entry carries no number the gate reads")
        if _plateau_off_lab(self):
            raise ValueError("a plateau score comes with a LAB_RESULT, and only with it")
        return self


def _human_proposer(entry: QueueEntry) -> bool:
    return entry.proposer.kind == "HUMAN"


def _ai_outside_analyst(entry: QueueEntry) -> bool:
    return entry.proposer.kind == "AI" and entry.source is not ProposalSource.AI_RESEARCH_ANALYST


def _analyst_by_code(entry: QueueEntry) -> bool:
    """The HUMAN case is ``_human_proposer``'s alone, so the two guards never overlap."""
    return entry.source is ProposalSource.AI_RESEARCH_ANALYST and entry.proposer.kind == "CODE"


def _episode_unbound(entry: QueueEntry) -> bool:
    return entry.proposer.kind == "AI" and entry.source_ref != entry.proposer.episode_ref


def _ai_gate_number(entry: QueueEntry) -> bool:
    """LR-04: the frequency predictions the admission FREQUENCY rule reads are code's, never an
    AI's. A plateau score is ``_plateau_off_lab``'s alone (an AI source is never a Lab)."""
    if entry.proposer.kind != "AI":
        return False
    candidate = entry.candidate
    members = any(
        isinstance(change, ParamChange)
        and (
            change.predicted_frequency_before is not None
            or change.predicted_frequency_after is not None
        )
        for change in candidate.changes
    )
    joint = (
        candidate.pair_frequency_before is not None or candidate.pair_frequency_after is not None
    )
    return members or joint


def _plateau_off_lab(entry: QueueEntry) -> bool:
    return (entry.source is ProposalSource.LAB_RESULT) == (entry.plateau_score is None)


class QueueRow(LabModel):
    """One entry of a review with its direction and disposition. ``duplicate_of`` names the
    kept entry of a DUPLICATE; ``merged`` lists, on a kept entry (a VETOED one included), the
    proposal_ids merged into it in canonical order."""

    entry: QueueEntry
    direction: QueueDirection
    disposition: QueueDisposition
    duplicate_of: ProposalId | None
    merged: tuple[ProposalId, ...]

    @model_validator(mode="after")
    def _links(self) -> Self:
        if (self.disposition is QueueDisposition.DUPLICATE) == (self.duplicate_of is None):
            raise ValueError("exactly a DUPLICATE names the entry it merges into")
        own = self.entry.proposal_id
        if self.merged and self.disposition is QueueDisposition.DUPLICATE:
            raise ValueError("only a kept entry lists merged proposals")
        if own in self.merged or own == self.duplicate_of:
            raise ValueError("an entry never merges into itself")
        if len(set(self.merged)) != len(self.merged):
            raise ValueError("merged proposals occur once")
        return self


def _first_of_vectors(rows: tuple[QueueRow, ...]) -> dict[str, str]:
    """The proposal_id of the first row of each vector_hash, in row order."""
    first: dict[str, str] = {}
    for row in rows:
        first.setdefault(row.entry.candidate.vector_hash, row.entry.proposal_id)
    return first


def _misplaced_duplicate(rows: tuple[QueueRow, ...]) -> bool:
    """A DUPLICATE names the first row of its own vector_hash and nothing else: not a later
    row, not a VETOED row after that first row, not a row of another vector."""
    first = _first_of_vectors(rows)
    return any(
        row.duplicate_of is not None and row.duplicate_of != first[row.entry.candidate.vector_hash]
        for row in rows
    )


def _second_kept(rows: tuple[QueueRow, ...]) -> bool:
    """A row that is not a DUPLICATE is the first row of its vector_hash; only a VETOED row
    follows that first row without merging into it (a veto names one proposal). The DUPLICATE
    rows are ``_misplaced_duplicate``'s alone, so the two guards never overlap."""
    first = _first_of_vectors(rows)
    return any(
        row.duplicate_of is None
        and row.disposition is not QueueDisposition.VETOED
        and row.entry.proposal_id != first[row.entry.candidate.vector_hash]
        for row in rows
    )


class QueueReview(LabModel):
    """One typed review: every distinct entry once, each with its disposition.
    ``freeze`` is the state as read (None: unreadable, applied as FULL). DATA for Core, never
    an applied effect or an authority. ``review_queue`` produces canonical row order; this
    model checks the links: the first row of a vector_hash is its kept row, every DUPLICATE
    names it, only a VETOED row follows it unmerged, and each kept row lists exactly its
    duplicates."""

    now_ns: Nanoseconds
    freeze: FreezeMode | None
    after_unfreeze: StrictBool
    rows: tuple[QueueRow, ...]

    @model_validator(mode="after")
    def _merges(self) -> Self:
        ids = [row.entry.proposal_id for row in self.rows]
        if len(set(ids)) != len(ids):
            raise ValueError("a review lists each proposal once")
        if _misplaced_duplicate(self.rows):
            raise ValueError("a duplicate merges into the first entry of its vector")
        if _second_kept(self.rows):
            raise ValueError("only a vetoed entry follows the first entry of its vector unmerged")
        named: dict[str, list[str]] = {}
        for row in self.rows:
            if row.duplicate_of is not None:
                named.setdefault(row.duplicate_of, []).append(row.entry.proposal_id)
        if any(
            tuple(named.get(row.entry.proposal_id, ())) != row.merged
            for row in self.rows
            if row.duplicate_of is None
        ):
            raise ValueError("a kept entry lists exactly the duplicates merged into it")
        return self

    def released(self) -> tuple[QueueEntry, ...]:
        """The entries handed on to admission, preserving this review's row order."""
        return tuple(row.entry for row in self.rows if row.disposition is QueueDisposition.RELEASE)


class _Controls(LabModel):
    freeze: FreezeMode | None
    pins: tuple[AdmissionScope, ...]
    vetoed: tuple[ProposalId, ...]
    now_ns: Nanoseconds
    after_unfreeze: StrictBool


def _direction(entry: QueueEntry, specs: tuple[ParamSpec, ...]) -> QueueDirection:
    """G1, as learn_admission reduces it: TIGHTEN only when every member is a TIGHTEN."""
    members = tuple(classify_change(change, specs) for change in entry.candidate.changes)
    return Direction.TIGHTEN if all(x is Direction.TIGHTEN for x in members) else Direction.LOOSEN


def _rank(entry: QueueEntry, direction: QueueDirection) -> tuple[int, int, int, Fraction, str]:
    score = entry.plateau_score
    return (
        0 if direction is Direction.TIGHTEN else 1,
        entry.received_ns,
        1 if score is None else 0,
        Fraction(0) if score is None else -Fraction(score),
        entry.proposal_id,
    )


def _vetoed(entry: QueueEntry, vetoed: frozenset[str]) -> bool:
    return entry.proposal_id in vetoed


def _duplicate_of(entry: QueueEntry, kept: dict[str, str]) -> str | None:
    """The kept proposal of this entry's vector hash, if an earlier entry anchored it."""
    return kept.get(entry.candidate.vector_hash)


def _anchor(kept: dict[str, str], entry: QueueEntry, _disposition: QueueDisposition) -> None:
    """The first entry of a vector (canonical order) anchors its dedupe whatever its own
    disposition, a VETOED one included: the literal LE10 rule "an earlier entry has the same
    vector_hash". When that first supplied entry is VETOED, every later unvetoed entry of its
    vector in this review is its DUPLICATE and is not released; when Core no longer supplies the
    vetoed entry, the next entry of the vector anchors instead (the Core obligation of the module
    docstring), and a vetoed later entry anchors nothing. The disposition is passed so that a
    disposition-specific mutant has this same signature."""
    kept.setdefault(entry.candidate.vector_hash, entry.proposal_id)


def _pinned(entry: QueueEntry, pins: tuple[AdmissionScope, ...]) -> bool:
    return any(entry.candidate.scope.overlaps(pin) for pin in pins)


def _applied_freeze(mode: FreezeMode | None) -> FreezeMode:
    """Section 8: an unreadable freeze state counts as FULL, never as OFF (LM30)."""
    return FreezeMode.FULL if mode is None else mode


def _freeze_holds(mode: FreezeMode, direction: QueueDirection, _entry: QueueEntry) -> bool:
    """The 5.10 table. It holds every learned layer alike (LM10); the entry is passed so that a
    layer-specific mutant has this same signature."""
    if mode is FreezeMode.OFF:
        return False
    if mode is FreezeMode.HOLD:
        return direction is not Direction.TIGHTEN
    return True


def _stale(entry: QueueEntry, now_ns: int) -> bool:
    end = entry.evidence_end_ns
    return end is not None and now_ns - end > EVIDENCE_RECHECK_NS


def _parameters(entry: QueueEntry) -> frozenset[ParameterKey]:
    return frozenset(
        (change.rule_version_id, change.name)
        for change in entry.candidate.changes
        if isinstance(change, ParamChange)
    )


def _waits(entry: QueueEntry, stepped: frozenset[ParameterKey]) -> bool:
    return not _parameters(entry).isdisjoint(stepped)


def _held(
    entry: QueueEntry, direction: QueueDirection, mode: FreezeMode, controls: _Controls
) -> QueueDisposition | None:
    if _pinned(entry, controls.pins):
        return QueueDisposition.PINNED
    if _freeze_holds(mode, direction, entry):
        return QueueDisposition.WOULD_CHANGE
    if controls.after_unfreeze and _stale(entry, controls.now_ns):
        return QueueDisposition.RECHECK_EVIDENCE
    return None


def _controls(
    *,
    freeze: FreezeMode | None,
    pins: tuple[AdmissionScope, ...],
    vetoed: tuple[ProposalId, ...],
    now_ns: int,
    after_unfreeze: bool,
) -> _Controls:
    if freeze is not None and type(freeze) is not FreezeMode:
        raise TypeError("the freeze state is a native FreezeMode or None (unreadable)")
    if type(after_unfreeze) is not bool:
        raise TypeError("the UNFREEZE flag is a native bool")
    return _Controls(
        freeze=freeze,
        pins=tuple(AdmissionScope.model_validate(pin) for pin in pins),
        vetoed=tuple(vetoed),
        now_ns=now_ns,
        after_unfreeze=after_unfreeze,
    )


def _specs(specs: tuple[ParamSpec, ...]) -> tuple[ParamSpec, ...]:
    checked = tuple(ParamSpec.model_validate(spec) for spec in specs)
    if len({spec.name for spec in checked}) != len(checked):
        raise ValueError("ParamSpec names are unique")
    return checked


def _distinct(entries: Sequence[QueueEntry], now_ns: int) -> tuple[QueueEntry, ...]:
    """Each proposal once: an identical replay of an entry is the same entry; the same
    proposal_id with other content, or an entry received or holding evidence after now, is a
    DATA error."""
    by_id: dict[str, QueueEntry] = {}
    for raw in entries:
        entry = QueueEntry.model_validate(raw)
        if entry.received_ns > now_ns:
            raise ValueError("a queue entry was received after now")
        if entry.evidence_end_ns is not None and entry.evidence_end_ns > now_ns:
            raise ValueError("a queue entry holds evidence after now")
        seen = by_id.setdefault(entry.proposal_id, entry)
        if seen.canonical_bytes() != entry.canonical_bytes():
            raise ValueError("one proposal_id names two different entries")
    return tuple(by_id.values())


def review_queue(
    entries: Sequence[QueueEntry],
    *,
    freeze: FreezeMode | None,
    pins: tuple[AdmissionScope, ...],
    vetoed: tuple[ProposalId, ...],
    specs: tuple[ParamSpec, ...],
    now_ns: int,
    after_unfreeze: bool,
) -> QueueReview:
    """One review of the queue at ``now_ns`` (PLAN LE10, 5.10).

    ``freeze`` is the freeze state as read (None: unreadable, which counts as FULL), ``pins``
    the pinned scopes, ``vetoed`` the vetoed proposal_ids (an id not queued vetoes nothing),
    ``specs`` the declared ParamSpecs (unique names) the directions come from, and
    ``after_unfreeze`` marks the re-evaluation that follows an UNFREEZE (the freeze state read
    then still decides first). Every distinct entry gets one row in canonical order."""
    controls = _controls(
        freeze=freeze, pins=pins, vetoed=vetoed, now_ns=now_ns, after_unfreeze=after_unfreeze
    )
    spec_list = _specs(specs)
    ranked = sorted(
        ((_direction(entry, spec_list), entry) for entry in _distinct(entries, controls.now_ns)),
        key=lambda pair: _rank(pair[1], pair[0]),
    )
    mode = _applied_freeze(controls.freeze)
    vetoes = frozenset(controls.vetoed)
    kept: dict[str, str] = {}
    stepped: set[ParameterKey] = set()
    decided: list[tuple[QueueDirection, QueueEntry, QueueDisposition, str | None]] = []
    for direction, entry in ranked:
        anchor: str | None = None
        if _vetoed(entry, vetoes):
            disposition = QueueDisposition.VETOED
        elif (anchor := _duplicate_of(entry, kept)) is not None:
            disposition = QueueDisposition.DUPLICATE
        else:
            held = _held(entry, direction, mode, controls)
            if held is not None:
                disposition = held
            elif _waits(entry, frozenset(stepped)):
                disposition = QueueDisposition.WAITS_FOR_PARAMETER
            else:
                disposition = QueueDisposition.RELEASE
                stepped |= _parameters(entry)
        _anchor(kept, entry, disposition)
        decided.append((direction, entry, disposition, anchor))
    merged: dict[str, list[str]] = {}
    for _, entry, _, anchor in decided:
        if anchor is not None:
            merged.setdefault(anchor, []).append(entry.proposal_id)
    return QueueReview(
        now_ns=controls.now_ns,
        freeze=controls.freeze,
        after_unfreeze=controls.after_unfreeze,
        rows=tuple(
            QueueRow(
                entry=entry,
                direction=direction,
                disposition=disposition,
                duplicate_of=anchor,
                merged=tuple(merged.get(entry.proposal_id, ())),
            )
            for direction, entry, disposition, anchor in decided
        ),
    )
