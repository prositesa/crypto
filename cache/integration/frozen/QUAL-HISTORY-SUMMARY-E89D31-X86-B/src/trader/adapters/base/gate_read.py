"""MV9/MV10/MV17/MV18: core's keyless signed reads of Bybit and OKX through gate.read.

Owner document: .cache/mv-design/PLAN.md tasks MV9 and MV10 (signed key and account reads) and
    MV17/MV18 (recon reads); .cache/si-design/PLAN.md 4.4 ("gate.read": GET only under a listed
    prefix or an exact READ row; the SafeBox signs, core holds no key).
Filled in: multi-venue tasks MV17 and MV18 (core side; the read client of the service composes
    the actual sbox.sock reader).

``GateReader`` is the seam (the gate.read verb: request id, venue, segment, path, params). A read
answer is classified by the venue's own read table; only an ACCEPTED answer carries its parsed
JSON payload, and a read never retries itself. Request ids are a deterministic counter: a read
changes nothing, so the id only pairs an answer with its request.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Final, Protocol

from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.guard_wire import GateOutcome, GateOutcomeKind, WireError, decode, encode
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.venues import VenueId

READ_ID_PREFIX: Final = "rd"
RULE_READ_REFUSED: Final = "read:gate_refused"
RULE_READ_NOT_READY: Final = "read:gate_not_ready"
RULE_READ_FAULT: Final = "read:gate_fault"
RULE_READ_UNKNOWN: Final = "read:unknown"
RULE_NOT_BUILT: Final = "read:not_built"


@dataclass(frozen=True, slots=True)
class ReadRequest:
    """One gate.read request (4.4): ``target`` is a GET path under a listed prefix (it starts
    with "/") or the id of an exact READ row (gate.read's ``read_id``); then the query."""

    request_id: str
    venue: VenueId
    segment: str
    target: str
    params: Mapping[str, str]


class GateReader(Protocol):
    async def read(self, request: ReadRequest, *, deadline_ns: int) -> GateOutcome: ...


type ReadClassifier = Callable[[int, str], ClassifiedOutcome]
type ReadPayloadDecoder = Callable[[bytes], object]


@dataclass(frozen=True, slots=True)
class ReadAnswer:
    """A classified read; ``payload`` is the parsed JSON object only when ACCEPTED."""

    outcome: ClassifiedOutcome
    payload: Mapping[str, object] | None


def not_built() -> ClassifiedOutcome:
    """A read this face does not build: nothing is sent, nothing is known."""
    return ClassifiedOutcome(OutcomeClass.NOT_SENT, RULE_NOT_BUILT)


class SignedReads:
    """Send reads of one venue segment through the gate and classify them with its table."""

    def __init__(
        self,
        reader: GateReader | None,
        *,
        venue: VenueId,
        segment: str,
        classify: ReadClassifier,
        decode_payload: ReadPayloadDecoder = loads_strict,
    ) -> None:
        self._reader = reader
        self._venue = venue
        self._segment = segment
        self._classify = classify
        self._decode_payload = decode_payload
        self._sequence = 0

    def _request(self, target: str, params: Mapping[str, str]) -> ReadRequest:
        self._sequence += 1
        return ReadRequest(
            request_id=f"{READ_ID_PREFIX}.{self._venue.value}.{self._sequence}",
            venue=self._venue,
            segment=self._segment,
            target=target,
            params=dict(params),
        )

    async def get(  # noqa: PLR0911 - one return per gate outcome kind, each explicit
        self, target: str, params: Mapping[str, str], *, deadline_ns: int
    ) -> ReadAnswer:
        """One read; a missing reader, a gate refusal or a malformed answer is never data."""
        if self._reader is None:
            return ReadAnswer(ClassifiedOutcome(OutcomeClass.NOT_SENT, RULE_READ_NOT_READY), None)
        request = self._request(target, params)
        try:
            reply = await self._reader.read(request, deadline_ns=deadline_ns)
            captured = decode(GateOutcome, encode(reply)) if type(reply) is GateOutcome else None
        except (WireError, AttributeError, TypeError, ValueError):
            captured = None
        except Exception:  # noqa: BLE001 - a reader failure after the request is unknown, not data
            captured = None
        if captured is None or captured.request_id != request.request_id:
            return ReadAnswer(
                ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_READ_UNKNOWN), None
            )
        if captured.outcome is GateOutcomeKind.REFUSED:
            return ReadAnswer(ClassifiedOutcome(OutcomeClass.NOT_SENT, RULE_READ_REFUSED), None)
        if captured.outcome is GateOutcomeKind.NOT_READY:
            return ReadAnswer(ClassifiedOutcome(OutcomeClass.NOT_SENT, RULE_READ_NOT_READY), None)
        if captured.outcome is not GateOutcomeKind.SENT or captured.sent is None:
            return ReadAnswer(ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_READ_FAULT), None)
        sent = captured.sent
        outcome = self._classify(sent.status, sent.body)
        if outcome.outcome_class is not OutcomeClass.ACCEPTED:
            return ReadAnswer(outcome, None)
        try:
            payload = self._decode_payload(sent.body.encode("utf-8"))
        except (CanonicalJsonError, UnicodeEncodeError, ValueError, TypeError):
            payload = None
        if not isinstance(payload, dict):
            return ReadAnswer(
                ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_READ_UNKNOWN), None
            )
        return ReadAnswer(outcome, payload)
