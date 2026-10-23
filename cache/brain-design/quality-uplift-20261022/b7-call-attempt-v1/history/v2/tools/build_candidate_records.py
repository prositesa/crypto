"""Build the B7 CALL_ATTEMPT candidate (v2) of src/trader_domain/brain_records.py from its preimage.

Cache-only tool (DQ-B7-CALLATTEMPT-DESIGN). Every edit is an exact, assert-once anchor
replacement or insertion on the pinned preimage (sha256 17d0314b...), so the candidate is the
preimage plus the listed additions only. v2 answers the round-2 review (history/v1 keeps v1).
Usage:

    python -I build_candidate_records.py <preimage.py> <candidate.py>
"""

import hashlib
import sys
from pathlib import Path

PREIMAGE_SHA256 = "17d0314b03bf8a93e4ea6152ad8dacbe64dc72a0f6ee23e0bd24a1fd04be355b"

DOC_KINDS_OLD = '''    PROVIDER_STATE, BRAIN_ADMIN, SECURITY_EVENT, DAY_ANCHOR, CHECKPOINT

Every record carries'''
DOC_KINDS_NEW = '''    PROVIDER_STATE, BRAIN_ADMIN, SECURITY_EVENT, DAY_ANCHOR, CHECKPOINT
    CALL_ATTEMPT  (appended by task B7, after the first vocabulary)

Every record carries'''

DOC_ATTEMPT_OLD = '''summed up by ``CHECKPOINT`` (task B7).

Owner document:'''
DOC_ATTEMPT_NEW = '''summed up by ``CHECKPOINT`` (task B7).

Call attempts (task B7): ``CALL_ATTEMPT`` records the life of one call that core itself owns, in
two events. ``BEGIN`` is written BEFORE the request frame is handed to the link. It carries the
captured request identity (the ids of ``AI_CALL``, checked by the same formulas), the role card
of a DECISION call (its reviewed version and the SHA-256 of its text) and the hashes of the exact
core bytes (``AttemptBinding``): the market pack (``pack_sha256``), the whole pack with its
self-review as the user text embeds it (``full_pack_sha256``), each text in UTF-8, the pair of
texts (``core-text-pair-v1``, ``text_pair_sha256``) and the whole request frame, header included.
``LOCAL_REFUSAL`` is written when core ended the attempt without a validated result. It names a
closed stage and reason of its own, the handoff the stage implies and, when a response frame came
back, its SHA-256. It holds NO result, NO outcome, NO ABSTAIN, NO provider reason and NO time but
its own write time and the request's deadline. A real ``AI_CALL`` closes a BEGIN when
``AttemptBinding.mismatches`` finds nothing; an ``AI_CALL`` without a BEGIN is a fault. A BEGIN
that nothing closes (a crash or a shutdown after it) is unresolved and MAYBE SENT, never "not
sent" (``attempt_states``, which reads a journal from genesis or from the statuses carried in from
before a window, so a call that spans two daily files replays). The hashes describe the bytes core
offered to the link, not what a runner, a CLI or a model received.

Version compatibility, chosen explicitly: CALL_ATTEMPT is APPENDED to ``RecordKind`` after the 17
kinds of the first vocabulary (``RECORD_KINDS_V1``), with its own model at ``v`` 1. No existing
kind, value, order, field, record version, line format or chain formula changes. Every line written
before therefore reads back byte for byte with the same ``record_hash``, and the readers
``read_entry`` and ``verify_chain`` are the v1 readers, unchanged. A reader older than this
vocabulary refuses a CALL_ATTEMPT line as UNKNOWN_KIND at its position; it never skips it.

Owner document:'''

DOC_OWNER_OLD = '''    GLOSSARY.md 0.5 (decimal text) and 2.13 (ids).
Filled in: the early brain'''
DOC_OWNER_NEW = '''    GLOSSARY.md 0.5 (decimal text) and 2.13 (ids); for CALL_ATTEMPT, the B8 owner integration
    contract of 2026-10-22 (the journal gap and its concrete B7 follow-up, the prompt and pack
    binding).
Filled in: the early brain'''

IMPORT_RE_OLD = '''import re
from collections.abc import Mapping, Sequence'''
IMPORT_RE_NEW = '''import hashlib
import re
from collections.abc import Mapping, Sequence'''

IMPORT_PACK_OLD = '''from trader_domain.brain_pack import (
    MAX_PACK_SYMBOLS,
    STAT_QUANTUM,
    MessageText,
    OutcomeClass,
    PackSymbol,
)'''
IMPORT_PACK_NEW = '''from trader_domain.brain_pack import (
    MAX_PACK_SYMBOLS,
    STAT_QUANTUM,
    EvidencePack,
    MessageText,
    OutcomeClass,
    PackSymbol,
    pack_bytes,
)'''

IMPORT_WIRE_OLD = '''from trader_domain.brain_wire import (
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallPurpose,
    Count,
    SchemaId,
    UtcNs,
    WireCode,
)'''
IMPORT_WIRE_NEW = '''from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallPurpose,
    Count,
    LinkFrame,
    LinkVerb,
    SchemaId,
    UtcNs,
    VersionText,
    WireCode,
    encode_frame,
)'''

KIND_OLD = '''    DAY_ANCHOR = "DAY_ANCHOR"
    CHECKPOINT = "CHECKPOINT"


class AbortReason(StrEnum):'''
KIND_NEW = '''    DAY_ANCHOR = "DAY_ANCHOR"
    CHECKPOINT = "CHECKPOINT"
    # Appended by task B7 after the first vocabulary (RECORD_KINDS_V1): no kind above moves.
    CALL_ATTEMPT = "CALL_ATTEMPT"


RECORD_KINDS_V1: Final[tuple[RecordKind, ...]] = tuple(
    kind for kind in RecordKind if kind is not RecordKind.CALL_ATTEMPT
)
"""The 17 kinds of the first journal vocabulary (task B4), in order: every kind but CALL_ATTEMPT."""


class AbortReason(StrEnum):'''

ATTEMPT_ANCHOR = '''# --- the pool, the gate and the decision -'''
ATTEMPT_SECTION = '''# --- call attempts (task B7) --------------------------------------------------------------------

TEXT_PAIR_SCHEME: Final = "core-text-pair-v1"
"""The scheme of ``text_pair_sha256``, defined from task B7 on (the B8 owner contract, prompt and
pack binding). It never reinterprets an older ``prompt_sha256``."""


def text_pair_sha256(system_text: str, user_text: str) -> str:
    """``core-text-pair-v1``: the SHA-256 of the canonical JSON of ``{"system_text": s,
    "user_text": u}``, over the exact texts (no newline or Unicode normalisation).

    Raises:
        TypeError: a text is not a ``str``.
        canonical_json.CanonicalJsonError: a text cannot be written as canonical JSON.
    """
    texts: tuple[object, object] = (system_text, user_text)
    if not all(type(text) is str for text in texts):
        raise TypeError("the texts are str")
    return canonical_sha256({"system_text": system_text, "user_text": user_text})


class AttemptEvent(StrEnum):
    """The two events of a CALL_ATTEMPT."""

    BEGIN = "BEGIN"
    """Written before the request frame is handed to the link."""
    LOCAL_REFUSAL = "LOCAL_REFUSAL"
    """Written when core ended the attempt without a validated result."""


class AttemptStage(StrEnum):
    """Where core's one-attempt owner stopped (a LOCAL_REFUSAL names it), in attempt order."""

    ADMISSION = "ADMISSION"
    """Before BEGIN: nothing was begun and nothing was handed off."""
    PRE_HANDOFF = "PRE_HANDOFF"
    """After BEGIN, before the link was invoked: nothing was handed off."""
    EXCHANGE = "EXCHANGE"
    """The link was invoked and no complete response was accepted from it."""
    RESPONSE = "RESPONSE"
    """A complete response came back and core refused it."""
    CLEANUP = "CLEANUP"
    """After the handoff, cancelling or finishing the request failed: no result is released."""


class AttemptReason(StrEnum):
    """Why core refused an attempt itself: a closed set of its own. It is never a provider reason
    (``BrainReason``), an outcome (``CallOutcome``) or a check (``CheckStatus``)."""

    DUPLICATE_REQUEST = "DUPLICATE_REQUEST"
    """The request id was already used: nothing of this use is handed off."""
    DEADLINE_EXHAUSTED = "DEADLINE_EXHAUSTED"
    """The remaining time was read and no time is left for a handoff once the margin of C9 is kept
    (core picks no new number). Only a real exhaustion: a failed read is DEADLINE_UNREADABLE."""
    DEADLINE_UNREADABLE = "DEADLINE_UNREADABLE"
    """The remaining time of the request could not be read (the deadline port failed or gave no
    integer): nothing is claimed about the deadline, and a response that came back is not
    checked."""
    TIMING_INVALID = "TIMING_INVALID"
    """The supplied C9 timing values (role timeout, cloud ceiling, margin) are malformed: no time
    budget exists, so nothing is begun."""
    LINK_FAILED = "LINK_FAILED"
    """The link failed while it held the request frame, or handed back something that is not
    bytes."""
    NO_RESPONSE = "NO_RESPONSE"
    """The time of the attempt ran out with no complete response."""
    RESPONSE_AFTER_DEADLINE = "RESPONSE_AFTER_DEADLINE"
    """The response came back after the deadline; it is not checked."""
    FRAME_REFUSED = "FRAME_REFUSED"
    """The response bytes are not one ``call.result`` frame within the caps."""
    RESULT_REFUSED = "RESULT_REFUSED"
    """The ``call.result`` is not this request's result: its identity, its chronology or the
    checker's contract refused it. A parser ABSTAIN is a checked answer (``AI_CALL``), not this."""
    CLEANUP_FAILED = "CLEANUP_FAILED"
    """Cancelling or finishing the request at the link failed."""


class Handoff(StrEnum):
    """Whether core invoked the link with the request frame; the stage decides it."""

    NOT_ATTEMPTED = "NOT_ATTEMPTED"
    """The frame never reached the link: the request was not sent."""
    ATTEMPTED = "ATTEMPTED"
    """The link was invoked: the request MAYBE reached the runner, the CLI and the model."""


_S = AttemptStage
_A = AttemptReason

ATTEMPT_REASONS: Final[Mapping[AttemptStage, frozenset[AttemptReason]]] = MappingProxyType(
    {
        _S.ADMISSION: frozenset(
            {_A.DUPLICATE_REQUEST, _A.DEADLINE_EXHAUSTED, _A.DEADLINE_UNREADABLE, _A.TIMING_INVALID}
        ),
        _S.PRE_HANDOFF: frozenset({_A.DEADLINE_EXHAUSTED, _A.DEADLINE_UNREADABLE}),
        _S.EXCHANGE: frozenset({_A.LINK_FAILED, _A.NO_RESPONSE}),
        _S.RESPONSE: frozenset(
            {
                _A.RESPONSE_AFTER_DEADLINE,
                _A.DEADLINE_UNREADABLE,
                _A.FRAME_REFUSED,
                _A.RESULT_REFUSED,
            }
        ),
        _S.CLEANUP: frozenset({_A.CLEANUP_FAILED}),
    }
)
"""The reasons a refusal at each stage may name; a stage without a row is a test failure."""
HANDOFF_OF_STAGE: Final[Mapping[AttemptStage, Handoff]] = MappingProxyType(
    {
        _S.ADMISSION: Handoff.NOT_ATTEMPTED,
        _S.PRE_HANDOFF: Handoff.NOT_ATTEMPTED,
        _S.EXCHANGE: Handoff.ATTEMPTED,
        _S.RESPONSE: Handoff.ATTEMPTED,
        _S.CLEANUP: Handoff.ATTEMPTED,
    }
)
"""The handoff each stage implies: from EXCHANGE on, the request MAYBE was sent."""
_RESPONSE_STAGES: Final = frozenset({_S.RESPONSE, _S.CLEANUP})
"""The stages after which a complete response frame may have come back (RESPONSE: always)."""


_CARD_PARTS: Final = 2
"""A role card is offered as (version, exact text)."""


def _role_card(card: object) -> tuple[str, str] | None:
    if card is None:
        return None
    if (
        type(card) is not tuple
        or len(card) != _CARD_PARTS
        or not all(type(item) is str for item in card)
    ):
        raise TypeError("card is (version, exact card text) or None")
    return (card[0], card[1])


class AttemptBinding(RecordModel):
    """The captured identity of one call and the hashes of the exact core bytes behind it.

    The ids are those of ``AI_CALL``, checked by the same formulas; ``provider_id``,
    ``account_id`` and ``model_id`` are the ones selected for the request. A DECISION call names
    the reviewed role card its system text holds (``card_version``, ``card_sha256``); a PROBE
    has none. The hashes describe the bytes core offered to the link, not what a runner, a CLI or
    a model received.
    """

    request_id: RequestId
    cycle_id: CycleId
    episode_id: EpisodeId | None
    symbol: PackSymbol | None
    role: Role
    purpose: CallPurpose
    round_no: RoundNo
    attempt: AttemptNo
    output_schema_id: SchemaId
    provider_id: ProviderId
    account_id: AccountId
    model_id: ModelId
    deadline_utc_ns: UtcNs
    """The request's own deadline (``BrainCallRequest.deadline_utc_ns``), as captured."""
    card_version: VersionText | None
    """The reviewed version of the role card (the B8 prompt binding's ``card_version``)."""
    card_sha256: Sha256Hex | None
    """The SHA-256 of the exact role card text in UTF-8 (the B8 prompt binding's ``card_sha256``,
    the paired evaluation's ``role_card_sha256``)."""
    pack_sha256: Sha256Hex | None
    """The market pack (``EvidencePack.content_sha256``), as the request names it."""
    pack_ref: PackRef | None
    full_pack_sha256: Sha256Hex | None
    """SHA-256 of ``pack_bytes``: the whole pack, self-review included, as the user text embeds
    it."""
    system_text_sha256: Sha256Hex
    user_text_sha256: Sha256Hex
    """The SHA-256 of each exact text in UTF-8."""
    text_pair_scheme: Literal["core-text-pair-v1"] = TEXT_PAIR_SCHEME
    text_pair_sha256: Sha256Hex
    """``text_pair_sha256`` of the two texts (``TEXT_PAIR_SCHEME``)."""
    request_frame_sha256: Sha256Hex
    """The SHA-256 of the exact frame handed to the link: the 4-byte header and the payload."""

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        in_episode = self.role in _DISCUSSION_ROLES
        if in_episode != (self.episode_id is not None) or in_episode != (self.symbol is not None):
            raise ValueError("a discussion call names its episode and symbol; a forecast none")
        if self.episode_id is not None and self.symbol is not None:
            if self.episode_id != episode_id_of(self.cycle_id, self.symbol):
                raise ValueError("episode_id is not the id of the cycle and symbol")
            if self.round_no == 0:
                raise ValueError("a discussion call is in round 1, 2 or 3")
        elif self.round_no != 0:
            raise ValueError("a forecast call is round 0")
        scope = self.episode_id if self.episode_id is not None else self.cycle_id
        expected = request_id_of(
            scope, self.role, self.provider_id, self.attempt, round_no=self.round_no
        )
        if self.request_id != expected:
            raise ValueError("request_id is not the id of its scope, role, provider and attempt")
        decision = self.purpose is CallPurpose.DECISION
        named = (self.pack_sha256, self.pack_ref, self.full_pack_sha256)
        if any((item is not None) != decision for item in named):
            raise ValueError("a DECISION call names its market pack, pack_ref and full pack")
        if self.pack_sha256 is not None and self.pack_ref != pack_ref_of(self.pack_sha256):
            raise ValueError("pack_ref is not the short reference of pack_sha256")
        if any((item is not None) != decision for item in (self.card_version, self.card_sha256)):
            raise ValueError("a DECISION call names its role card version and hash; a PROBE none")
        return self

    @classmethod
    def of_call(  # noqa: PLR0913 - the offered bytes and the scope the request does not carry
        cls,
        request: BrainCallRequest,
        frame: bytes,
        pack: EvidencePack | None,
        *,
        card: tuple[str, str] | None,
        provider_id: ProviderId,
        symbol: str | None,
        round_no: int,
        attempt: int,
    ) -> Self:
        """The binding of ``request`` as handed to the link in ``frame``, on ``pack`` and ``card``.

        ``frame`` is exactly what ``encode_frame`` writes for ``request`` (``call.request`` for a
        DECISION, ``probe.canary`` for a PROBE). ``pack`` is the pack the request names, and its
        ``pack_bytes`` are in the user text (None for a PROBE). ``card`` is the reviewed role card
        as (version, exact text), and that text is in the system text (None for a PROBE). Every
        hash is computed here from those bytes, never supplied by the caller.

        Raises:
            TypeError: ``request``, ``frame``, ``pack`` or ``card`` is not of its exact type.
            ValueError: the frame is not the request's, the pack is not the one it names and its
                user text embeds, the card is not in its system text, or an id is malformed.
            pydantic.ValidationError: a field breaks a rule.
            brain_wire.FrameError: the request is too large for one frame.
        """
        offered: tuple[object, object, object] = (request, frame, pack)
        if type(offered[0]) is not BrainCallRequest or type(offered[1]) is not bytes:
            raise TypeError("request is a BrainCallRequest and frame its bytes")
        if offered[2] is not None and type(offered[2]) is not EvidencePack:
            raise TypeError("pack is an EvidencePack or None")
        held = _role_card(card)
        decision = request.purpose is CallPurpose.DECISION
        verb = LinkVerb.CALL_REQUEST if decision else LinkVerb.PROBE_CANARY
        if frame != encode_frame(LinkFrame(verb, request)):
            raise ValueError("frame is not the frame of the request")
        whole = None if pack is None else pack_bytes(pack)
        if (pack is None) == decision or (
            pack is not None
            and whole is not None
            and (
                pack.content_sha256() != request.pack_sha256
                or pack.pack_ref != request.pack_ref
                or whole.decode("ascii") not in request.user_text
            )
        ):
            raise ValueError("pack is not the pack the request names and its user text embeds")
        if (held is None) == decision or (
            held is not None and (not held[1] or held[1] not in request.system_text)
        ):
            raise ValueError("card is not the role card its system text holds")
        return cls(
            request_id=request.request_id,
            cycle_id=request.cycle_id,
            episode_id=None if symbol is None else episode_id_of(request.cycle_id, symbol),
            symbol=symbol,
            role=request.role,
            purpose=request.purpose,
            round_no=round_no,
            attempt=attempt,
            output_schema_id=request.output_schema_id,
            provider_id=provider_id,
            account_id=request.account_id,
            model_id=request.model_id,
            deadline_utc_ns=request.deadline_utc_ns,
            card_version=None if held is None else held[0],
            card_sha256=None if held is None else hashlib.sha256(held[1].encode()).hexdigest(),
            pack_sha256=request.pack_sha256,
            pack_ref=request.pack_ref,
            full_pack_sha256=None if whole is None else hashlib.sha256(whole).hexdigest(),
            system_text_sha256=hashlib.sha256(request.system_text.encode("utf-8")).hexdigest(),
            user_text_sha256=hashlib.sha256(request.user_text.encode("utf-8")).hexdigest(),
            text_pair_sha256=text_pair_sha256(request.system_text, request.user_text),
            request_frame_sha256=hashlib.sha256(frame).hexdigest(),
        )

    def mismatches(self, call: AiCallRecord) -> tuple[str, ...]:
        """The fields in which ``call`` is not the result of this attempt; empty: it closes it.

        A real AI_CALL closes a BEGIN when it names the same request, cycle, episode, symbol, role,
        purpose, round, attempt, schema, market pack and deadline, the selected provider, account
        and model, and when its ``prompt_sha256`` is this ``text_pair_sha256``: an AI_CALL that
        closes a BEGIN carries the core-text-pair-v1 hash. The role card is not compared: an
        AI_CALL does not name it (the BEGIN does).

        Raises:
            TypeError: ``call`` is not an ``AiCallRecord``.
        """
        given: object = call
        if type(given) is not AiCallRecord:
            raise TypeError("call is an AiCallRecord")
        pairs: dict[str, tuple[object, object]] = {
            "request_id": (self.request_id, call.request_id),
            "cycle_id": (self.cycle_id, call.cycle_id),
            "episode_id": (self.episode_id, call.episode_id),
            "symbol": (self.symbol, call.symbol),
            "role": (self.role, call.role),
            "purpose": (self.purpose, call.purpose),
            "round_no": (self.round_no, call.round_no),
            "attempt": (self.attempt, call.attempt),
            "output_schema_id": (self.output_schema_id, call.output_schema_id),
            "pack_sha256": (self.pack_sha256, call.pack_sha256),
            "pack_ref": (self.pack_ref, call.pack_ref),
            "deadline_utc_ns": (self.deadline_utc_ns, call.deadline_utc_ns),
            "provider_id": (self.provider_id, call.result.provider_id),
            "account_id": (self.account_id, call.result.account_id),
            "model_id": (self.model_id, call.result.model),
            "text_pair_sha256": (self.text_pair_sha256, call.prompt_sha256),
        }
        return tuple(name for name, (mine, theirs) in pairs.items() if mine != theirs)


class CallAttemptRecord(BrainRecord):
    """One event of a call that core owns (task B7): BEGIN before the handoff, or LOCAL_REFUSAL.

    BEGIN holds the binding only. LOCAL_REFUSAL holds the same binding, its stage and reason, the
    handoff the stage implies, and the SHA-256 of the complete response frame when one came back
    (RESPONSE: always; CLEANUP: when one did). Neither holds a ``BrainCallResult``, an outcome, an
    ABSTAIN, a provider reason, an answer, or a time other than ``at_utc_ns`` (when core wrote the
    record, from the caller's injected clock) and the request's captured deadline. A journal
    failure is never a LOCAL_REFUSAL: the journal that failed cannot record it (JOURNAL_BROKEN),
    and the attempt stays what the journal holds.
    """

    kind: Literal[RecordKind.CALL_ATTEMPT] = RecordKind.CALL_ATTEMPT
    event: AttemptEvent
    binding: AttemptBinding
    stage: AttemptStage | None
    reason: AttemptReason | None
    handoff: Handoff | None
    response_frame_sha256: Sha256Hex | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        refusal = (self.stage, self.reason, self.handoff)
        if self.event is AttemptEvent.BEGIN:
            if any(item is not None for item in (*refusal, self.response_frame_sha256)):
                raise ValueError("a BEGIN holds the binding only")
            return self
        if self.stage is None or self.reason is None or self.handoff is None:
            raise ValueError("a LOCAL_REFUSAL names its stage, reason and handoff")
        if self.reason not in ATTEMPT_REASONS[self.stage]:
            raise ValueError("the reason is not one of its stage")
        if self.handoff is not HANDOFF_OF_STAGE[self.stage]:
            raise ValueError("the handoff is the one its stage implies")
        answered = self.response_frame_sha256 is not None
        if (self.stage is AttemptStage.RESPONSE and not answered) or (
            answered and self.stage not in _RESPONSE_STAGES
        ):
            raise ValueError("a RESPONSE refusal, and a CLEANUP one, hashes the response frame")
        return self

    @classmethod
    def begin(cls, binding: AttemptBinding, *, at_utc_ns: int) -> Self:
        """The BEGIN of ``binding``, written before the frame is handed to the link.

        Raises:
            pydantic.ValidationError: a field breaks a rule.
        """
        return cls(
            at_utc_ns=at_utc_ns,
            event=AttemptEvent.BEGIN,
            binding=binding,
            stage=None,
            reason=None,
            handoff=None,
            response_frame_sha256=None,
        )

    @classmethod
    def refusal(
        cls,
        binding: AttemptBinding,
        stage: AttemptStage,
        reason: AttemptReason,
        *,
        at_utc_ns: int,
        response_frame: bytes | None = None,
    ) -> Self:
        """The LOCAL_REFUSAL of ``binding`` at ``stage``; its handoff is the one the stage implies.

        ``response_frame`` is the complete frame that came back, exactly as the link handed it
        back (RESPONSE: always; CLEANUP: when one did; otherwise None); its SHA-256 is computed
        here, never supplied by the caller.

        Raises:
            TypeError: ``response_frame`` is neither ``bytes`` nor None.
            pydantic.ValidationError: a field breaks a rule.
        """
        given: object = response_frame
        if given is not None and type(given) is not bytes:
            raise TypeError("response_frame is the bytes that came back, or None")
        return cls(
            at_utc_ns=at_utc_ns,
            event=AttemptEvent.LOCAL_REFUSAL,
            binding=binding,
            stage=stage,
            reason=reason,
            handoff=HANDOFF_OF_STAGE.get(stage),
            response_frame_sha256=(
                None if response_frame is None else hashlib.sha256(response_frame).hexdigest()
            ),
        )


'''

MODELS_OLD = '''        RecordKind.CHECKPOINT: CheckpointRecord,
    }
)'''
MODELS_NEW = '''        RecordKind.CHECKPOINT: CheckpointRecord,
        RecordKind.CALL_ATTEMPT: CallAttemptRecord,
    }
)'''

REPLAY_ANCHOR = '''        entries.append(entry)
        expected = entry.record_hash
    return tuple(entries)
'''
REPLAY_SECTION = '''

# --- call attempts in a journal (task B7 replay) ------------------------------------------------


class AttemptState(StrEnum):
    """What a journal says about one request id once every record of it is read."""

    REFUSED_BEFORE_BEGIN = "REFUSED_BEFORE_BEGIN"
    """A LOCAL_REFUSAL at ADMISSION and no BEGIN: never handed off."""
    OPEN_MAYBE_SENT = "OPEN_MAYBE_SENT"
    """A BEGIN that nothing closed (a crash or a shutdown after it): unresolved and MAYBE SENT."""
    REFUSED_NOT_SENT = "REFUSED_NOT_SENT"
    """A BEGIN closed by a LOCAL_REFUSAL before the handoff."""
    REFUSED_MAYBE_SENT = "REFUSED_MAYBE_SENT"
    """A BEGIN closed by a LOCAL_REFUSAL after the handoff was attempted."""
    RESULT = "RESULT"
    """A BEGIN closed by the real AI_CALL of its result."""


NOT_SENT_STATES: Final = frozenset(
    {AttemptState.REFUSED_BEFORE_BEGIN, AttemptState.REFUSED_NOT_SENT}
)
"""The only states in which the journal proves the request never reached the link; every other
state counts as sent or maybe sent."""
_BEGUN_STATES: Final = frozenset(AttemptState) - {AttemptState.REFUSED_BEFORE_BEGIN}
"""The states of a request id that has a BEGIN, and so the binding of it."""


class AttemptFault(StrEnum):
    """Why a record cannot follow the records of its request id before it."""

    BEGIN_AFTER_USE = "BEGIN_AFTER_USE"
    """A BEGIN for a request id the journal already used (a second BEGIN included)."""
    ADMISSION_AFTER_USE = "ADMISSION_AFTER_USE"
    """An ADMISSION refusal of a used request id that is not DUPLICATE_REQUEST."""
    DUPLICATE_WITHOUT_USE = "DUPLICATE_WITHOUT_USE"
    """A DUPLICATE_REQUEST refusal of a request id that neither the records before it nor the
    statuses carried in name: the use it refers to is not in the journal."""
    REFUSAL_WITHOUT_BEGIN = "REFUSAL_WITHOUT_BEGIN"
    """A refusal of a stage after BEGIN, with no BEGIN of its request id."""
    RESULT_WITHOUT_BEGIN = "RESULT_WITHOUT_BEGIN"
    """An AI_CALL with no BEGIN of its request id: every call core owns is begun before it is
    handed off, and no AI_CALL line was written before CALL_ATTEMPT existed."""
    ALREADY_CLOSED = "ALREADY_CLOSED"
    """A result or a refusal of an attempt that is already closed: a late or a second answer
    never reopens it."""
    BINDING_MISMATCH = "BINDING_MISMATCH"
    """A LOCAL_REFUSAL whose binding is not the binding of its BEGIN."""
    RESULT_MISMATCH = "RESULT_MISMATCH"
    """An AI_CALL that is not the result of its BEGIN (``AttemptBinding.mismatches``)."""


class AttemptError(ValueError):
    """A record broke the life of its attempt at ``position`` (0 is the first record)."""

    def __init__(self, position: int, fault: AttemptFault) -> None:
        super().__init__(f"record {position}: {fault.value}")
        self.position = position
        self.fault = fault


@dataclass(frozen=True, slots=True)
class AttemptStatus:
    """The state of one request id, the positions of its records in the records read, and the
    binding of its BEGIN (None when it has none)."""

    request_id: str
    state: AttemptState
    positions: tuple[int, ...]
    binding: AttemptBinding | None

    def __post_init__(self) -> None:
        held: tuple[object, object, object, object] = (
            self.request_id,
            self.state,
            self.positions,
            self.binding,
        )
        if (
            type(held[0]) is not str
            or type(held[1]) is not AttemptState
            or type(held[2]) is not tuple
            or not all(type(item) is int for item in self.positions)
            or (held[3] is not None and type(held[3]) is not AttemptBinding)
        ):
            raise TypeError("a status is a request id, a state, int positions and a binding")
        if (self.state in _BEGUN_STATES) != (self.binding is not None):
            raise ValueError("a status holds the binding of its BEGIN, and only a begun one does")
        if self.binding is not None and self.binding.request_id != self.request_id:
            raise ValueError("the binding is the binding of the status's request id")


def _after_admission(
    state: AttemptState | None, record: CallAttemptRecord
) -> AttemptState | AttemptFault:
    if record.reason is AttemptReason.DUPLICATE_REQUEST:
        return AttemptFault.DUPLICATE_WITHOUT_USE if state is None else state
    if state is None:
        return AttemptState.REFUSED_BEFORE_BEGIN
    return AttemptFault.ADMISSION_AFTER_USE


def _after_refusal(
    state: AttemptState | None, begun: AttemptBinding | None, record: CallAttemptRecord
) -> AttemptState | AttemptFault:
    if state is None or state is AttemptState.REFUSED_BEFORE_BEGIN:
        return AttemptFault.REFUSAL_WITHOUT_BEGIN
    if state is not AttemptState.OPEN_MAYBE_SENT:
        return AttemptFault.ALREADY_CLOSED
    if record.binding != begun:
        return AttemptFault.BINDING_MISMATCH
    # The stage decides the handoff (the model holds the stored one to it); none is maybe sent.
    if record.stage is None or HANDOFF_OF_STAGE[record.stage] is Handoff.ATTEMPTED:
        return AttemptState.REFUSED_MAYBE_SENT
    return AttemptState.REFUSED_NOT_SENT


def _after_attempt(
    state: AttemptState | None, begun: AttemptBinding | None, record: CallAttemptRecord
) -> AttemptState | AttemptFault:
    if record.event is AttemptEvent.BEGIN:
        return AttemptState.OPEN_MAYBE_SENT if state is None else AttemptFault.BEGIN_AFTER_USE
    if record.stage is AttemptStage.ADMISSION:
        return _after_admission(state, record)
    return _after_refusal(state, begun, record)


def _after_result(
    state: AttemptState | None, begun: AttemptBinding | None, record: AiCallRecord
) -> AttemptState | AttemptFault:
    if state is None or state is AttemptState.REFUSED_BEFORE_BEGIN:
        return AttemptFault.RESULT_WITHOUT_BEGIN
    if state is not AttemptState.OPEN_MAYBE_SENT:
        return AttemptFault.ALREADY_CLOSED
    if begun is None or begun.mismatches(record):
        return AttemptFault.RESULT_MISMATCH
    return AttemptState.RESULT


def attempt_states(
    records: Sequence[BrainRecord], *, start: Sequence[AttemptStatus] = ()
) -> tuple[AttemptStatus, ...]:
    """The state of every request id that ``start`` carries in or that a CALL_ATTEMPT or an
    AI_CALL of ``records`` names: those of ``start`` first, in its order, then the others in the
    order of their first record; records of other kinds are passed over.

    ``records`` is the journal from genesis (``start`` empty) or a window of it, and ``start`` is
    then what ``attempt_states`` gave for every record before the window, as ``verify_chain``
    takes the hash before it: a call that spans two daily files replays across them. A status's
    ``positions`` are positions in ``records``; one carried in keeps none of its earlier ones.

    A BEGIN opens an attempt; the real AI_CALL of its result or one LOCAL_REFUSAL after BEGIN
    closes it; nothing reopens it. A BEGIN left open is OPEN_MAYBE_SENT: a crash or a shutdown
    after BEGIN never reads as "not sent". Records are judged in journal order; ``at_utc_ns`` is
    the writer's clock reading and orders nothing here.

    Raises:
        TypeError: an item of ``records`` is not a ``BrainRecord``, or of ``start`` not an
            ``AttemptStatus``.
        ValueError: ``start`` names a request id twice.
        AttemptError: the first record that breaks the life of its attempt, by position.
    """
    states: dict[str, AttemptState] = {}
    begins: dict[str, AttemptBinding] = {}
    positions: dict[str, list[int]] = {}
    for carried in start:
        status: object = carried
        if type(status) is not AttemptStatus:
            raise TypeError("start holds AttemptStatus values")
        if carried.request_id in states:
            raise ValueError("start names each request id once")
        states[carried.request_id] = carried.state
        positions[carried.request_id] = []
        if carried.binding is not None:
            begins[carried.request_id] = carried.binding
    for position, record in enumerate(records):
        given: object = record
        if not isinstance(given, BrainRecord):
            raise TypeError("records are BrainRecords")
        step: AttemptState | AttemptFault
        if isinstance(record, CallAttemptRecord):
            request = record.binding.request_id
            step = _after_attempt(states.get(request), begins.get(request), record)
            if record.event is AttemptEvent.BEGIN and isinstance(step, AttemptState):
                begins[request] = record.binding
        elif isinstance(record, AiCallRecord):
            request = record.request_id
            step = _after_result(states.get(request), begins.get(request), record)
        else:
            continue
        if isinstance(step, AttemptFault):
            raise AttemptError(position, step)
        states[request] = step
        positions.setdefault(request, []).append(position)
    return tuple(
        AttemptStatus(request, states[request], tuple(where), begins.get(request))
        for request, where in positions.items()
    )
'''


def replace_once(text: str, old: str, new: str, what: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"anchor {what}: found {count} times, expected 1")
    return text.replace(old, new)


def main() -> int:
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PREIMAGE_SHA256:
        raise SystemExit("preimage sha256 differs from the pin")
    text = raw.decode("utf-8")
    text = replace_once(text, DOC_KINDS_OLD, DOC_KINDS_NEW, "doc kinds")
    text = replace_once(text, DOC_ATTEMPT_OLD, DOC_ATTEMPT_NEW, "doc attempts")
    text = replace_once(text, DOC_OWNER_OLD, DOC_OWNER_NEW, "doc owner")
    text = replace_once(text, IMPORT_RE_OLD, IMPORT_RE_NEW, "import hashlib")
    text = replace_once(text, IMPORT_PACK_OLD, IMPORT_PACK_NEW, "import brain_pack")
    text = replace_once(text, IMPORT_WIRE_OLD, IMPORT_WIRE_NEW, "import brain_wire")
    text = replace_once(text, KIND_OLD, KIND_NEW, "RecordKind")
    text = replace_once(text, ATTEMPT_ANCHOR, ATTEMPT_SECTION + ATTEMPT_ANCHOR, "attempt section")
    text = replace_once(text, MODELS_OLD, MODELS_NEW, "RECORD_MODELS")
    if not text.endswith(REPLAY_ANCHOR):
        raise SystemExit("anchor replay: the preimage does not end with verify_chain")
    text += REPLAY_SECTION
    target.write_bytes(text.encode("utf-8"))
    print(target, hashlib.sha256(text.encode("utf-8")).hexdigest(), len(text.encode("utf-8")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
