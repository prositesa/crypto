"""LE11 brain-pack learning sections (B2 amendment): typed, capped and fenced DATA (pure L0).

Learning PLAN LE11 "Pack sections (B2 amendment)": every section is typed, capped and fenced:
    playbook       the champion version of every lineage whose cell matches the candidate's cell
                   (``learn_adapt.CellKey``: family and regime bucket), the candidate's own
                   lineage flagged ``is_candidate`` and always kept under the row cap, with n,
                   LCB and UCB of the LONG window (all observations, PLAN 5.2), the rule state and
                   the cell multiplier m, or INSUFFICIENT_DATA;
    track records  by brain role (resolved count, hits, hit rate and its Wilson 90% interval, or
                   INSUFFICIENT_DATA below 30 resolved answers);
    lessons        VALIDATED lessons only (learn_memory.Lesson) that are not stale at the pack's
                   exchange time ``at_ns`` (a lesson unobserved for learn_memory.LESSON_EXPIRY_NS
                   is skipped: the ladder may only expire it), at most 300 characters each
                   (brain_pack.MAX_LESSON_CHARS; stripped and fenced, never cut in this section)
                   and at most brain_pack.MAX_LESSONS of them;
    cards          at most 5 knowledge cards (brain plan AMENDMENT 2), at most 80 words each and
                   at most 8 KiB in total.

The 8 KiB card budget measures the CANONICAL JSON BYTES of the packed cards array
(``cards_size``: the brackets, the commas and each ``PackCard``'s canonical JSON, which holds the
id, the 64-hex hash, the rank and the stripped summary with its kind). The fenced prompt
rendering of one card (``FencedText.fenced``) wraps the same stripped summary in 60 delimiter
characters, fewer than the at least 150 fixed JSON bytes of its card, and never escapes a
character, so the rendered cards always stay inside the same 8 KiB.

The two named free-text exceptions are LESSON text and KNOWLEDGE_CARD text (``FreeTextKind``).
Nothing else in a section is free text. Both are STRIPPED (control and non-ASCII characters,
bidi and zero-width tricks, the fence characters ``<``, ``>`` and the backtick are removed, white
space collapses to one space) and FENCED (``FencedText.fenced``) so they read as data, never as an
instruction. Keeping printable ASCII only follows the brain_pack printable-ASCII contract
(``_printable_ascii``: the self-review's texts are printable ASCII, and the evidence pack holds no
other free text), so card text in Arabic or any other non-ASCII script is DELIBERATELY dropped,
never transliterated or passed through; a card holding no ASCII at all shows EMPTY_AFTER_STRIP.
No decision here reads the text: which lessons and cards are packed, in which order, and every
number of every section are functions of typed fields only (references, times, ranks, counts and
estimates). A lesson or a card never sets a gate statistic or a prior, and never overrides a spec
or a limit (PLAN LE11 "Must NOT").

Selection caps drop rows deterministically and count what was dropped; they never fail on text.
A card that cannot fit its share of the 8 KiB (``MAX_CARD_BYTES``) or has more than 80 words is
refused when the ``KnowledgeCard`` is built (the loader's job), so text never decides which other
card is packed.

SelfReview section (e) (learning PLAN AMENDMENT 2026-10-15, brain plan AMENDMENT 3): each brain
learns from its own mistakes. ``LessonTie`` says which roles a lesson concerns and which brains'
own episodes it came from; ``self_review_lessons`` returns, for one brain called in one role, the
VALIDATED and not stale lessons tied to that role or to that brain, ordered by recency and
reference (``Lesson`` carries no typed validation strength yet, so the brain plan's "ranked by
validation strength, then recency" is an open owner decision, not done here), capped at
MAX_LESSONS, each in its fenced form of at most 300 characters (``brain_pack.LessonText``;
``self_review_text``).

Beyond the stripping both lesson sections apply, section (e) EDITS lesson text in one way only:
the two fence marks take 44 of the 300 characters, so a body longer than 256 canonical JSON
characters (a quote or a backslash counts 2) is cut and ends with CUT_MARK. A legal 257-300
character lesson is therefore never shown whole in section (e); capping new lessons at 256 or
fencing the section once is an open owner decision.

Size: MAX_LESSONS fenced lessons are at most 4 x 302 canonical JSON bytes, so they fit the 2 KiB
SelfReview whatever they hold ONLY when sections (a)-(d) are INSUFFICIENT_DATA. With filled
sections (a)-(d) (tests/unit/brain/test_pack.py fills the 2 KiB with them and three lessons) they
may not: Core B8 takes the longest prefix of the returned tuple (already in priority order) that
fits the remaining SelfReview budget.

A local model (brain_catalog ProviderFamily.LOCAL, provider OLLAMA) holds LOCAL_ROLES only
(FORECASTER, SCREENER; brain_ensemble enforces it as mutation M43), so a SelfReview for it in
another role is refused, never built. A brain is identified by (provider, model), the identity
``learn_records.RoleBrainRecord`` records; that record has no account, while the brain plan
builds the SelfReview per (provider, account, role), so a per-account tie needs a field Core
does not record yet. Core joins the ties from the AI autopsy's voiced-by brain; this module does
not import the autopsy. The shared lessons section above is unchanged and reaches every brain
alike.

The Core pack integration (brain_pack.py / brain_packs.py and the B8 prompt assembly) is NOT part
of this module and stays blocked on its owner; these are the sections Core will place.

Pure L0: no clock, entropy, I/O, storage, configuration default or trader import. The exchange
time ``at_ns`` is the caller's.
"""

from collections.abc import Sequence
from decimal import Decimal, localcontext
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final, Literal, Self

from pydantic import Field, StrictBool, StrictInt, StrictStr, model_validator

from trader_domain.brain_catalog import FAMILY_OF, LOCAL_ROLES, ProviderFamily, ProviderId, Role
from trader_domain.brain_ids import ModelId
from trader_domain.brain_pack import MAX_LESSON_CHARS, MAX_LESSONS, LessonText
from trader_domain.canonical_json import canonical_bytes
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Ref
from trader_domain.learn_adapt import (
    AdaptationSet,
    CellKey,
    RuleId,
    RuleState,
)
from trader_domain.learn_memory import (
    LESSON_EXPIRY_NS,
    MIN_MEMORY_N_EFF,
    Lesson,
    LessonState,
    MemoryStatus,
    MemoryWindow,
    WindowEstimate,
)
from trader_domain.learn_records import LearningRecordDecimal, Share
from trader_domain.learn_stats import LEARN_CTX, Z90, quantize, wilson
from trader_domain.risk_records import Sha256Hex, plain_object

D = Decimal
INSUFFICIENT: Final = "INSUFFICIENT_DATA"
MAX_CARDS: Final = 5
"""PLAN LE11: at most 5 knowledge cards."""
MAX_CARD_WORDS: Final = 80
"""PLAN LE11 / brain plan AMENDMENT 2: at most 80 words per card."""
MAX_CARDS_BYTES: Final = 8 * 1024
"""PLAN LE11: at most 8 KiB of cards in total (canonical JSON bytes of the cards array)."""
MAX_CARD_BYTES: Final = (MAX_CARDS_BYTES - 2 - (MAX_CARDS - 1)) // MAX_CARDS
"""One card's share of the 8 KiB: five cards plus the array brackets and commas always fit."""
MAX_PLAYBOOK_ENTRIES: Final = 16
"""Engineering allocation bound for one cell's playbook rows, not a statistical rule."""
PLAYBOOK_WINDOW: Final = MemoryWindow.LONG
"""PLAN 5.2 windows: the playbook's n, LCB and UCB come from the LONG window (all observations)."""
MAX_RAW_TEXT_CHARS: Final = 64 * 1024
"""Engineering allocation bound for one raw text before stripping."""
MIN_TRACK_RESOLVED: Final = int(MIN_MEMORY_N_EFF)
"""PLAN 5.2 / M§41: a track record below 30 resolved answers is INSUFFICIENT_DATA."""
EMPTY_AFTER_STRIP: Final = "EMPTY_AFTER_STRIP"
"""What a lesson whose text strips to nothing shows; its packing is unaffected by the text."""
CUT_MARK: Final = "[CUT]"
"""Ends a self-review lesson body that was cut to fit its 300-character fenced form."""
MAX_TIE_BRAINS: Final = 64
"""Engineering allocation bound for the brains one lesson is tied to, not a rule."""
MAX_TIE_EVIDENCE: Final = 64
"""Engineering allocation bound for the evidence references of one tie, not a rule."""
_SPACE_LIKE: Final = frozenset("\t\n\v\f\r")
_FENCE_CHARS: Final = frozenset("<>`")
_JSON_ESCAPED: Final = frozenset('"\\')
"""The printable ASCII characters canonical JSON writes as two characters."""
_PRINTABLE_LOW: Final = " "
_PRINTABLE_HIGH: Final = "~"

Count = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]


class FreeTextKind(StrEnum):
    """The two named free-text exceptions of the learning pack sections."""

    LESSON = "LESSON"
    KNOWLEDGE_CARD = "KNOWLEDGE_CARD"


def strip_free_text(raw: str) -> str:
    """Printable ASCII without the fence characters, white space collapsed to single spaces.

    Raises:
        TypeError: ``raw`` is not a native str.
        ValueError: ``raw`` exceeds its allocation bound.
    """
    if type(raw) is not str:
        raise TypeError("free text is a native str")
    if len(raw) > MAX_RAW_TEXT_CHARS:
        raise ValueError("free text exceeds its allocation bound")
    kept: list[str] = []
    for char in raw:
        if char in _SPACE_LIKE:
            kept.append(" ")
        elif _PRINTABLE_LOW <= char <= _PRINTABLE_HIGH and char not in _FENCE_CHARS:
            kept.append(char)
    return " ".join("".join(kept).split())


def word_count(text: str) -> int:
    return len(strip_free_text(text).split())


def _delimiters(kind: FreeTextKind) -> tuple[str, str]:
    """The fixed BEGIN and END marks of one kind; they hold ``<`` and ``>``, text never does."""
    return f"<<<{kind.value} DATA BEGIN>>>", f"<<<{kind.value} DATA END>>>"


class FencedText(LabModel):
    """One stripped free-text exception; ``fenced`` is the only form a prompt may show."""

    kind: FreeTextKind
    text: Annotated[StrictStr, Field(min_length=1, max_length=MAX_RAW_TEXT_CHARS)]

    @model_validator(mode="after")
    def _stripped(self) -> Self:
        if strip_free_text(self.text) != self.text:
            raise ValueError("fenced text is already stripped")
        if self.kind is FreeTextKind.LESSON and len(self.text) > MAX_LESSON_CHARS:
            raise ValueError("a lesson is at most 300 characters")
        if self.kind is FreeTextKind.KNOWLEDGE_CARD and word_count(self.text) > MAX_CARD_WORDS:
            raise ValueError("a knowledge card is at most 80 words")
        return self

    def fenced(self) -> str:
        """The text between fixed delimiters it can never contain (``<`` and ``>`` are stripped)."""
        checked = FencedText.model_validate(self)
        begin, end = _delimiters(checked.kind)
        return f"{begin}{checked.text}{end}"


def fence(kind: FreeTextKind, raw: str) -> FencedText:
    """Strip ``raw`` and fence it; an empty result shows EMPTY_AFTER_STRIP."""
    return FencedText(kind=FreeTextKind(kind), text=strip_free_text(raw) or EMPTY_AFTER_STRIP)


# --- playbook -----------------------------------------------------------------------------------


class ChampionEvidence(LabModel):
    """Caller-supplied LONG-window estimate of one champion version in one cell."""

    rule_version_id: RuleId
    cell: CellKey
    n: Count
    estimate: WindowEstimate

    @model_validator(mode="after")
    def _ties(self) -> Self:
        if self.estimate.window is not PLAYBOOK_WINDOW:
            raise ValueError("playbook evidence is the LONG window (all observations)")
        if self.estimate.n_eff is not None and self.estimate.n_eff > self.n:
            raise ValueError("n_eff never exceeds the sample it is built from")
        return self


class PlaybookStats(LabModel):
    window: MemoryWindow
    n: Count
    lcb_r: LearningRecordDecimal
    ucb_r: LearningRecordDecimal

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.window is not PLAYBOOK_WINDOW:
            raise ValueError("playbook stats come from the LONG window")
        if self.lcb_r > self.ucb_r:
            raise ValueError("LCB is not above UCB")
        return self


class PlaybookEntry(LabModel):
    lineage_id: Ref
    rule_version_id: RuleId
    is_candidate: StrictBool
    state: RuleState
    m: Share
    stats: PlaybookStats | Literal["INSUFFICIENT_DATA"]


class Playbook(LabModel):
    candidate: CellKey
    entries: (
        Annotated[tuple[PlaybookEntry, ...], Field(min_length=1, max_length=MAX_PLAYBOOK_ENTRIES)]
        | Literal["INSUFFICIENT_DATA"]
    )
    omitted: Count

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if isinstance(self.entries, tuple):
            lineages = [entry.lineage_id for entry in self.entries]
            if lineages != sorted(set(lineages)):
                raise ValueError("playbook rows are distinct lineages in sorted order")
            own = self.candidate.lineage_id
            if any(entry.is_candidate != (entry.lineage_id == own) for entry in self.entries):
                raise ValueError("is_candidate marks exactly the candidate's own lineage")
        return self


def _lineage(entry: PlaybookEntry) -> str:
    return entry.lineage_id


def build_playbook(
    manifest: AdaptationSet,
    *,
    candidate: CellKey,
    evidence: Sequence[ChampionEvidence],
) -> Playbook:
    """Champion versions for the candidate's cell, from the manifest and caller estimates.

    Every champion of a lineage whose cell has the candidate's family and regime bucket is a row;
    the candidate's own lineage is flagged ``is_candidate`` and kept when the row cap drops
    others. An entry's stats are INSUFFICIENT_DATA unless the matching (version, cell) LONG
    estimate is ESTIMATED; a cell without a champion is not listed; no matching cell gives
    INSUFFICIENT_DATA.
    """
    current = AdaptationSet.model_validate(manifest)
    own = CellKey.model_validate(candidate)
    checked = tuple(ChampionEvidence.model_validate(item) for item in evidence)
    by_key: dict[tuple[str, tuple[str, str, str]], ChampionEvidence] = {}
    for item in checked:
        key = (item.rule_version_id, item.cell.ordering_key())
        if key in by_key:
            raise ValueError("one estimate per champion version and cell")
        by_key[key] = item
    champions = {binding.lineage_id: binding.rule_version_id for binding in current.champions}
    rows: list[PlaybookEntry] = []
    for binding in current.cells:  # canonical (lineage, family, regime) order
        cell = binding.cell
        version = champions.get(cell.lineage_id)
        matches = cell.family is own.family and cell.regime_bucket == own.regime_bucket
        if not matches or version is None:
            continue
        with localcontext(LEARN_CTX):
            m = quantize(binding.m_state * binding.m_regime)
        found = by_key.get((version, cell.ordering_key()))
        stats: PlaybookStats | Literal["INSUFFICIENT_DATA"] = INSUFFICIENT
        if found is not None and found.estimate.status is MemoryStatus.ESTIMATED:
            lower, upper = found.estimate.lower_r, found.estimate.upper_r
            if lower is None or upper is None:
                raise ValueError("an ESTIMATED window carries its interval")
            stats = PlaybookStats(window=found.estimate.window, n=found.n, lcb_r=lower, ucb_r=upper)
        rows.append(
            PlaybookEntry(
                lineage_id=cell.lineage_id,
                rule_version_id=version,
                is_candidate=cell.lineage_id == own.lineage_id,
                state=binding.state,
                m=m,
                stats=stats,
            )
        )
    own_rows = [row for row in rows if row.is_candidate]
    others = [row for row in rows if not row.is_candidate]
    kept = tuple(sorted((*own_rows, *others[: MAX_PLAYBOOK_ENTRIES - len(own_rows)]), key=_lineage))
    return Playbook(candidate=own, entries=kept or INSUFFICIENT, omitted=len(rows) - len(kept))


# --- track records by role ----------------------------------------------------------------------


class RoleOutcomes(LabModel):
    """Caller-supplied resolved answers of one role and how many were right."""

    role: Role
    resolved: Count
    hits: Count

    @model_validator(mode="after")
    def _counts(self) -> Self:
        if self.hits > self.resolved:
            raise ValueError("hits never exceed the resolved answers")
        return self


class TrackRecord(LabModel):
    role: Role
    resolved: Count
    hits: Count
    hit_rate: Share | None
    lower: Share | None
    upper: Share | None
    status: MemoryStatus

    @model_validator(mode="after")
    def _honest(self) -> Self:
        numbers = (self.hit_rate, self.lower, self.upper)
        if self.hits > self.resolved:
            raise ValueError("hits never exceed the resolved answers")
        if (self.status is MemoryStatus.ESTIMATED) != (self.resolved >= MIN_TRACK_RESOLVED):
            raise ValueError("a track record below 30 resolved answers is INSUFFICIENT_DATA")
        if self.status is MemoryStatus.INSUFFICIENT_DATA:
            if any(value is not None for value in numbers):
                raise ValueError("INSUFFICIENT_DATA carries no estimate")
            return self
        interval = wilson(self.hits, self.resolved, z=Z90)
        with localcontext(LEARN_CTX):
            rate = quantize(D(self.hits) / D(self.resolved))
        if interval is None or numbers != (rate, interval.lower, interval.upper):
            raise ValueError("hit rate and its Wilson 90% interval come from hits and resolved")
        return self


def track_record(outcomes: RoleOutcomes) -> TrackRecord:
    checked = RoleOutcomes.model_validate(outcomes)
    if checked.resolved < MIN_TRACK_RESOLVED:
        return TrackRecord(
            role=checked.role,
            resolved=checked.resolved,
            hits=checked.hits,
            hit_rate=None,
            lower=None,
            upper=None,
            status=MemoryStatus.INSUFFICIENT_DATA,
        )
    interval = wilson(checked.hits, checked.resolved, z=Z90)
    if interval is None:
        raise ValueError("a resolved track record has an interval")
    with localcontext(LEARN_CTX):
        rate = quantize(D(checked.hits) / D(checked.resolved))
    return TrackRecord(
        role=checked.role,
        resolved=checked.resolved,
        hits=checked.hits,
        hit_rate=rate,
        lower=interval.lower,
        upper=interval.upper,
        status=MemoryStatus.ESTIMATED,
    )


_ROLE_ORDER: Final = MappingProxyType({role: index for index, role in enumerate(Role)})


def build_track_records(
    outcomes: Sequence[RoleOutcomes],
) -> tuple[TrackRecord, ...] | Literal["INSUFFICIENT_DATA"]:
    """One record per role, in the declared Role order; no role at all is INSUFFICIENT_DATA."""
    records = tuple(track_record(item) for item in outcomes)
    roles = [record.role for record in records]
    if len(set(roles)) != len(roles):
        raise ValueError("one track record per role")
    ordered = tuple(sorted(records, key=lambda record: _ROLE_ORDER[record.role]))
    return ordered or INSUFFICIENT


# --- lessons and knowledge cards ----------------------------------------------------------------


class PackLesson(LabModel):
    lesson_ref: Ref
    last_observed_ns: Nanoseconds
    text: FencedText

    @model_validator(mode="after")
    def _lesson(self) -> Self:
        if self.text.kind is not FreeTextKind.LESSON:
            raise ValueError("a packed lesson holds LESSON text")
        return self


def _checked_at(at_ns: int) -> int:
    if type(at_ns) is not int or not 0 <= at_ns <= INT64_MAX:
        raise ValueError("at_ns is an exact exchange time in range")
    return at_ns


def _lesson_order(lesson: Lesson) -> tuple[int, str]:
    """Most recently observed first, then the reference: never the text."""
    return -lesson.last_observed_ns, lesson.lesson_ref


def _unexpired(lesson: Lesson, at_ns: int) -> bool:
    """Below learn_memory's 180 days without an observation (at 180 days the ladder expires it)."""
    return at_ns - lesson.last_observed_ns < LESSON_EXPIRY_NS


def _checked_lessons(lessons: Sequence[Lesson], at_ns: int) -> tuple[Lesson, ...]:
    _checked_at(at_ns)
    checked = tuple(Lesson.model_validate(lesson) for lesson in lessons)
    refs = [lesson.lesson_ref for lesson in checked]
    if len(set(refs)) != len(refs):
        raise ValueError("a lesson occurs once")
    if any(lesson.last_observed_ns > at_ns for lesson in checked):
        raise ValueError("a lesson is never observed after at_ns")
    return checked


def _eligible_lessons(checked: Sequence[Lesson], at_ns: int) -> list[Lesson]:
    """VALIDATED and not stale at ``at_ns``, in recency/reference order."""
    return sorted(
        (
            lesson
            for lesson in checked
            if lesson.state is LessonState.VALIDATED and _unexpired(lesson, at_ns)
        ),
        key=_lesson_order,
    )


def _pack_lesson(lesson: Lesson) -> PackLesson:
    return PackLesson(
        lesson_ref=lesson.lesson_ref,
        last_observed_ns=lesson.last_observed_ns,
        text=fence(FreeTextKind.LESSON, lesson.text),
    )


def select_lessons(lessons: Sequence[Lesson], *, at_ns: int) -> tuple[tuple[PackLesson, ...], int]:
    """VALIDATED lessons not stale at ``at_ns``, capped at MAX_LESSONS.

    Returns the rows and the count the cap dropped (a stale lesson is skipped, not counted).
    """
    eligible = _eligible_lessons(_checked_lessons(lessons, at_ns), at_ns)
    kept = eligible[:MAX_LESSONS]
    return tuple(_pack_lesson(lesson) for lesson in kept), len(eligible) - len(kept)


class PackCard(LabModel):
    card_id: Ref
    card_sha256: Sha256Hex
    rank: Count
    summary: FencedText

    @model_validator(mode="after")
    def _card(self) -> Self:
        if self.summary.kind is not FreeTextKind.KNOWLEDGE_CARD:
            raise ValueError("a packed card holds KNOWLEDGE_CARD text")
        size = len(canonical_bytes(plain_object(self.model_dump(mode="python", warnings="error"))))
        if size > MAX_CARD_BYTES:
            raise ValueError("a card exceeds its share of the 8 KiB card budget")
        return self


class KnowledgeCard(LabModel):
    """A HUMAN-supplied card already chosen by prompt assembly; ``rank`` is its typed priority.

    Building it strips and fences the summary and refuses a card that cannot be packed.
    """

    card_id: Ref
    card_sha256: Sha256Hex
    rank: Count
    summary: Annotated[StrictStr, Field(min_length=1, max_length=MAX_RAW_TEXT_CHARS)]

    @model_validator(mode="after")
    def _packable(self) -> Self:
        self.packed()
        return self

    def packed(self) -> PackCard:
        return PackCard(
            card_id=self.card_id,
            card_sha256=self.card_sha256,
            rank=self.rank,
            summary=fence(FreeTextKind.KNOWLEDGE_CARD, self.summary),
        )


def cards_size(cards: Sequence[PackCard]) -> int:
    """Canonical JSON bytes of the cards array: brackets, commas and each card's bytes."""
    if not cards:
        return 2
    return 2 + len(cards) - 1 + sum(len(card.canonical_bytes()) for card in cards)


def _card_order(card: KnowledgeCard) -> tuple[int, str]:
    """The typed rank first, then the id: never the summary."""
    return card.rank, card.card_id


def select_cards(cards: Sequence[KnowledgeCard]) -> tuple[tuple[PackCard, ...], int]:
    """At most MAX_CARDS by (rank, card_id); returns the rows and the dropped count."""
    checked = tuple(KnowledgeCard.model_validate(card) for card in cards)
    ids = [card.card_id for card in checked]
    if len(set(ids)) != len(ids):
        raise ValueError("a card occurs once")
    ordered = sorted(checked, key=_card_order)
    kept = tuple(card.packed() for card in ordered[:MAX_CARDS])
    return kept, len(ordered) - len(kept)


# --- the learning pack --------------------------------------------------------------------------


class LearningPack(LabModel):
    """The four LE11 sections Core places in the evidence pack (DATA only)."""

    playbook: Playbook
    track_records: (
        Annotated[tuple[TrackRecord, ...], Field(min_length=1, max_length=len(Role))]
        | Literal["INSUFFICIENT_DATA"]
    )
    lessons: (
        Annotated[tuple[PackLesson, ...], Field(min_length=1, max_length=MAX_LESSONS)]
        | Literal["INSUFFICIENT_DATA"]
    )
    lessons_omitted: Count
    cards: (
        Annotated[tuple[PackCard, ...], Field(min_length=1, max_length=MAX_CARDS)]
        | Literal["INSUFFICIENT_DATA"]
    )
    cards_omitted: Count

    @model_validator(mode="after")
    def _capped(self) -> Self:
        if isinstance(self.cards, tuple):
            if cards_size(self.cards) > MAX_CARDS_BYTES:
                raise ValueError("the cards exceed 8 KiB in total")
            keys = [(row.rank, row.card_id) for row in self.cards]
            ids = [row.card_id for row in self.cards]
            if keys != sorted(set(keys)) or len(set(ids)) != len(ids):
                raise ValueError("cards are distinct in canonical rank/id order")
        if isinstance(self.track_records, tuple):
            order = [_ROLE_ORDER[record.role] for record in self.track_records]
            if order != sorted(set(order)):
                raise ValueError("track records are one per role in Role order")
        if isinstance(self.lessons, tuple):
            lesson_keys = [(-row.last_observed_ns, row.lesson_ref) for row in self.lessons]
            if lesson_keys != sorted(set(lesson_keys)):
                raise ValueError("lessons are in canonical recency/reference order")
        return self

    def decision_fields(self) -> bytes:
        """Canonical bytes of everything except the two free-text exceptions."""
        checked = LearningPack.model_validate(self)
        return canonical_bytes(plain_object(_decision_view(checked)))


def _decision_view(pack: LearningPack) -> dict[str, object]:
    """Every section of ``pack`` with the lesson texts and card summaries blanked."""
    blank = {"kind": "", "text": ""}
    data = pack.model_dump(mode="python", warnings="error")
    if not isinstance(data["lessons"], str):
        for row in data["lessons"]:
            row["text"] = blank
    if not isinstance(data["cards"], str):
        for row in data["cards"]:
            row["summary"] = blank
    return data


def build_learning_pack(
    manifest: AdaptationSet,
    *,
    candidate: CellKey,
    evidence: Sequence[ChampionEvidence],
    outcomes: Sequence[RoleOutcomes],
    lessons: Sequence[Lesson],
    cards: Sequence[KnowledgeCard],
    at_ns: int,
) -> LearningPack:
    """Assemble the four sections; lesson and card text are packed, never read."""
    lesson_rows, lessons_omitted = select_lessons(lessons, at_ns=at_ns)
    card_rows, cards_omitted = select_cards(cards)
    return LearningPack(
        playbook=build_playbook(manifest, candidate=candidate, evidence=evidence),
        track_records=build_track_records(outcomes),
        lessons=lesson_rows or INSUFFICIENT,
        lessons_omitted=lessons_omitted,
        cards=card_rows or INSUFFICIENT,
        cards_omitted=cards_omitted,
    )


# --- SelfReview section (e): lessons tied to a role or to a brain's own episodes ----------------


class LessonTie(LabModel):
    """Which roles one lesson concerns and which brains' own episodes it came from (DATA).

    A brain is (provider, model). At least one role or brain is named; every list is distinct and
    in canonical order (roles in Role order, brains and references sorted).
    """

    lesson_ref: Ref
    roles: Annotated[tuple[Role, ...], Field(max_length=len(Role))]
    brains: Annotated[tuple[tuple[ProviderId, ModelId], ...], Field(max_length=MAX_TIE_BRAINS)]
    evidence_refs: Annotated[tuple[Ref, ...], Field(min_length=1, max_length=MAX_TIE_EVIDENCE)]

    @model_validator(mode="after")
    def _tied(self) -> Self:
        if not self.roles and not self.brains:
            raise ValueError("a lesson tie names at least one role or brain")
        order = [_ROLE_ORDER[role] for role in self.roles]
        if order != sorted(set(order)):
            raise ValueError("a tie lists distinct roles in Role order")
        if list(self.brains) != sorted(set(self.brains)):
            raise ValueError("a tie lists distinct brains in (provider, model) order")
        if list(self.evidence_refs) != sorted(set(self.evidence_refs)):
            raise ValueError("a tie lists distinct evidence references in sorted order")
        return self


class _Target(LabModel):
    """The brain a SelfReview is built for, called in one role.

    A local model is called in brain_catalog.LOCAL_ROLES only (brain plan C21): any other role is
    refused, the way brain_ensemble refuses it (mutation M43).
    """

    role: Role
    provider: ProviderId
    model: ModelId

    @model_validator(mode="after")
    def _seat(self) -> Self:
        if FAMILY_OF[self.provider] is ProviderFamily.LOCAL and self.role not in LOCAL_ROLES:
            raise ValueError(f"the local model holds FORECASTER and SCREENER only, not {self.role}")
        return self


def _concerns(tie: LessonTie, target: _Target) -> bool:
    """Tied to the role the brain is called in, or to this exact (provider, model)."""
    return target.role in tie.roles or (target.provider, target.model) in tie.brains


def self_review_rows(
    lessons: Sequence[Lesson],
    ties: Sequence[LessonTie],
    *,
    role: Role,
    provider: ProviderId,
    model: ModelId,
    at_ns: int,
) -> tuple[tuple[PackLesson, ...], int]:
    """The typed rows of SelfReview (e) for one brain in one role, and the count the cap dropped.

    VALIDATED lessons not stale at ``at_ns`` and tied to ``role`` or to (``provider``,
    ``model``), in recency/reference order, at most MAX_LESSONS. Each tie names a supplied
    lesson, and a lesson has at most one tie.
    """
    target = _Target(role=role, provider=provider, model=model)
    checked = _checked_lessons(lessons, at_ns)
    checked_ties = tuple(LessonTie.model_validate(tie) for tie in ties)
    tied_refs = [tie.lesson_ref for tie in checked_ties]
    if len(set(tied_refs)) != len(tied_refs):
        raise ValueError("one tie per lesson")
    if not set(tied_refs) <= {lesson.lesson_ref for lesson in checked}:
        raise ValueError("a tie names a supplied lesson")
    concerned = {tie.lesson_ref for tie in checked_ties if _concerns(tie, target)}
    eligible = [
        lesson for lesson in _eligible_lessons(checked, at_ns) if lesson.lesson_ref in concerned
    ]
    kept = eligible[:MAX_LESSONS]
    return tuple(_pack_lesson(lesson) for lesson in kept), len(eligible) - len(kept)


def _json_chars(text: str) -> int:
    """Characters of ``text`` inside a canonical JSON string (a quote or a backslash takes 2)."""
    return len(text) + sum(1 for char in text if char in _JSON_ESCAPED)


def self_review_text(text: FencedText) -> LessonText:
    """The fenced form of one self-review lesson: at most MAX_LESSON_CHARS characters.

    The two LESSON marks take their fixed 44 characters; the body keeps the other 256, counted in
    canonical JSON characters (a quote or a backslash counts 2), so one fenced lesson is at most
    302 canonical JSON bytes. A longer body is cut at that length and ends with CUT_MARK, the one
    edit section (e) adds to the stripping; the cut reads the length only and never decides which
    lesson is shown. MAX_LESSONS such lessons fit the 2 KiB self-review only when sections (a)-(d)
    are INSUFFICIENT_DATA; Core B8 takes the longest priority prefix that fits (module docstring).
    """
    checked = FencedText.model_validate(text)
    if checked.kind is not FreeTextKind.LESSON:
        raise ValueError("a self-review lesson holds LESSON text")
    begin, end = _delimiters(FreeTextKind.LESSON)
    budget = MAX_LESSON_CHARS - len(begin) - len(end)
    body = checked.text
    if _json_chars(body) > budget:
        room = budget - len(CUT_MARK) - 1
        kept: list[str] = []
        used = 0
        for char in body:
            used += _json_chars(char)
            if used > room:
                break
            kept.append(char)
        prefix = strip_free_text("".join(kept))
        body = f"{prefix} {CUT_MARK}" if prefix else CUT_MARK
    return FencedText(kind=FreeTextKind.LESSON, text=body).fenced()


def self_review_lessons(
    lessons: Sequence[Lesson],
    ties: Sequence[LessonTie],
    *,
    role: Role,
    provider: ProviderId,
    model: ModelId,
    at_ns: int,
) -> tuple[LessonText, ...] | Literal["INSUFFICIENT_DATA"]:
    """SelfReview (e) for one brain in one role: ``brain_pack.SelfReview(lessons=...)``.

    The rows of ``self_review_rows`` in their fenced form (``self_review_text``), or
    INSUFFICIENT_DATA when no lesson is tied to this role or brain.
    """
    rows, _ = self_review_rows(
        lessons, ties, role=role, provider=provider, model=model, at_ns=at_ns
    )
    return tuple(self_review_text(row.text) for row in rows) or INSUFFICIENT
