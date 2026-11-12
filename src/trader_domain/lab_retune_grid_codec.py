"""Canonical bytes and sha256 references of a re-tune grid and of its candidates' parameters (L0).

Owner document: .cache/learning-design/PLAN.md, task LE12 "Lab bridge" (PLAN.md:1382-1387:
    "+/-1 grid step on at most 4 parameters, so at most 81 candidates") and its library note
    (PLAN.md:1788: every attempted trial counts in the ledger; "pin data/code/seed"); the Phase 12
    plan, .cache/p12-design/PLAN.md:325 (``ExperimentSpec``, the pre-registration, holds the grid
    by hash) and :966 (the pre-registration is chained BEFORE the job file is spooled); the
    Phase 12 shapes ``ExperimentSpec.grid_sha256`` and ``JobSpec.parameters_sha256``
    (claude/p12-lane ``src/trader_domain/lab_spec.py``, read as reference only and never
    imported), whose form is ``risk_records.Sha256Hex``: 64 lower-case hex characters;
    .cache/ROADMAP.md:450 (LE-12).
Filled in: Phase 15 (LE12), the grid codec slice.

"Which exact bytes stand for one re-tune grid, which reference does a pre-registration hold for
it and for each candidate's parameters, and which grid do bytes from another process stand for?"

* ``grid_payload`` is the object ``{"axes": [...], "candidate_ids": [...]}``. Each axis is the
  object ``{"current", "lower", "name", "step", "upper"}`` in ``grid.axes`` order (which
  ``retune_grid`` sorts by name); the ids follow the grid order. ``grid_bytes`` is its canonical
  JSON (``canonical_json.canonical_bytes``), ``grid_sha256`` its ``canonical_sha256``: the value
  ``ExperimentSpec.grid_sha256`` expects.
* ``candidate_params_sha256`` is ``canonical_sha256`` over the same ``[[name, value], ...]`` list
  that the candidate's ``rtc_`` id hashes (``lab_retune_grid._candidate_id``): the value
  ``JobSpec.parameters_sha256`` expects. The id is ``content_id`` over that list, so it is the
  first 130 bits of this very sha in Crockford base32.
* ``decode_grid`` reads bytes from another process back into a ``RetuneGrid``, in this order:
  the exact types of the arguments; a reference that is 64 lower-case hex characters and a policy
  within the plan's bounds; the byte bound ``MAX_GRID_BYTES``, checked BEFORE parsing;
  ``loads_strict``; the exact keys, axis values that are decimal text, read as ``Decimal``, and
  names and ids that are text; each ``RetuneAxis`` through its constructor and then the grid
  through its original producer ``retune_grid(axes, policy)``; and last, the rebuilt candidate
  ids must equal the payload's ids, ``canonical_bytes(grid_payload(rebuilt))`` must equal the
  bytes, and the sha of that payload must equal ``grid_sha256``.

Decisions the plans leave open, taken here (each only tightens or is neutral):

1. There is no format tag: the payload is the bare object, as the ``rts_`` study and ``rtr_``
   result payloads are (``lab_retune_plan``, ``lab_retune_study``). A change of shape changes
   the bytes and so the reference; nothing reads a tag to choose a shape.
2. The derived ids bind the whole grid (AGENTS.md lesson 31). The candidate ids follow from the
   axes, but the payload carries them anyway, so the reference names the candidates themselves
   and the reader compares them with the ones the axes form.
3. The writer authenticates the grid by its own producer. ``RetuneGrid`` and ``RetuneCandidate``
   check nothing on construction and equal ids do not prove the rest of a grid
   (``lab_retune_study`` decision 8), so ``grid_payload`` builds the grid again with
   ``retune_grid(grid.axes, RETUNE_GRID_POLICY)`` and refuses one that is not equal to that
   rebuild. ``RETUNE_GRID_POLICY`` is the plan's bound (4 parameters, 81 candidates): every grid
   a study design admits lies inside it, a grid outside it has no payload, bytes or reference,
   and the rebuild never forms more than 81 points.
4. The reader takes the caller's policy (a study passes its design's bounds) and refuses one
   that is wider than the plan's bound (radius 1, at most 4 parameters and 81 candidates). So no
   bytes decode to a grid the writer would refuse, and the rebuild stays bounded whatever the
   bytes hold. A policy that is narrower than a grid refuses the grid.
5. ``MAX_GRID_BYTES`` bounds both sides: the reader refuses longer bytes before it parses them,
   and the writer never forms bytes, or a reference to bytes, that the reader would refuse.
6. An axis value is decimal text: an optional ``-``, ASCII digits, and an optional fraction of
   ASCII digits. Any other spelling (an exponent, a ``+``, white space, ``_``, a digit outside
   ASCII, ``NaN``) is refused before ``Decimal`` reads it, so the ambient decimal context never
   decides. A spelling ``Decimal`` reads but canonical JSON never writes (``1.50``, ``01``,
   ``-0``), and every other byte the canonical form would not hold (white space, key order, an
   escape, axes out of name order), is refused, at the latest by the byte comparison: one grid
   has one byte form and one reference.
7. ``candidate_params_sha256`` refuses a candidate that is not exactly a ``RetuneCandidate``, one
   whose params are not the producer's form (a non-empty tuple of (non-empty text, ``Decimal``)
   pairs, names strictly increasing, so one parameter set has one sha), and one whose id is not
   ``content_id("rtc_", ...)`` of its params, so a hand-built candidate cannot borrow another's
   id. The offsets and the status quo flag are positions in a grid, not parameters: the grid
   reference binds them, this one does not.
8. Every refusal caused by the bytes, by a grid or by a candidate is a ``RetuneGridCodecError``
   (a ``ValueError``), chained to its cause (a ``CanonicalJsonError`` or a ``RetuneGridError``)
   when there is one. A wrong argument type is a ``TypeError``; a malformed reference or a policy
   wider than the plan's bound is a plain ``ValueError``: the caller's error, never reported as
   damaged bytes.

What its output is: DATA only. A reference names a grid or a parameter set; it is not evidence
that a job ran, an approval, a promotion or an activation (the Phase 12 rule: a hash references
supplied evidence and does not prove that it was executed).

No I/O, no clock read, no float, no randomness.
"""

import re
from decimal import Decimal
from typing import Final

from trader_domain.canonical_json import (
    CanonicalJsonError,
    canonical_bytes,
    canonical_sha256,
    content_id,
    loads_strict,
)
from trader_domain.lab_retune_grid import (
    CANDIDATE_ID_PREFIX,
    RETUNE_GRID_POLICY,
    RetuneAxis,
    RetuneCandidate,
    RetuneGrid,
    RetuneGridError,
    RetuneGridPolicy,
    retune_grid,
)

MAX_GRID_BYTES: Final = 65_536
"""Engineering bound, no document id: the most bytes of one grid, read or written. The plan's
largest grid (4 axes, 81 candidates) is below 4,400 bytes: 30 bytes of frame, 2,672 for the 81
ids with their commas, and at most 408 for each axis when every value has at most 72 characters
(the longest canonical text inside the canonical JSON bounds: 40 digits, exponent 30) and its
name at most 64. The axis names are the only part without a bound of their own; 64 KiB leaves
them room without letting hostile bytes reach the parser unbounded."""

_PAIR_SIZE: Final = 2
"""A parameter is a (name, value) pair."""

_SHA256_HEX: Final = re.compile(r"[0-9a-f]{64}")
_DECIMAL_TEXT: Final = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
_GRID_KEYS: Final = frozenset({"axes", "candidate_ids"})
_AXIS_KEYS: Final = frozenset({"current", "lower", "name", "step", "upper"})


class RetuneGridCodecError(ValueError):
    """Bytes, a grid or a candidate that this codec refuses (decision 8)."""


# --- writing ------------------------------------------------------------------------------------


def _authentic(grid: RetuneGrid) -> RetuneGrid:
    """``grid`` as its producer forms it from its own axes within the plan's bound (decision 3)."""
    if type(grid) is not RetuneGrid:
        raise TypeError(f"grid must be a RetuneGrid, not {type(grid).__name__}")
    try:
        rebuilt = retune_grid(grid.axes, RETUNE_GRID_POLICY)
    except RetuneGridError as error:
        raise RetuneGridCodecError(
            f"the grid's axes form no grid within the plan's bound: {error}"
        ) from error
    if rebuilt != grid:
        raise RetuneGridCodecError("the grid is not the grid its axes form")
    return rebuilt


def _encode(payload: dict[str, object]) -> bytes:
    try:
        return canonical_bytes(payload)
    except CanonicalJsonError as error:
        raise RetuneGridCodecError(f"the grid has no canonical form: {error}") from error


def grid_payload(grid: RetuneGrid) -> dict[str, object]:
    """The canonical JSON object of ``grid``: its axes in grid order and its candidate ids.

    Raises:
        TypeError: ``grid`` is not exactly a ``RetuneGrid``.
        RetuneGridCodecError: ``grid`` is not the grid ``retune_grid`` forms from its own axes
            within ``RETUNE_GRID_POLICY``.
    """
    rebuilt = _authentic(grid)
    return {
        "axes": [
            {
                "current": axis.current,
                "lower": axis.lower,
                "name": axis.name,
                "step": axis.step,
                "upper": axis.upper,
            }
            for axis in rebuilt.axes
        ],
        "candidate_ids": [candidate.candidate_id for candidate in rebuilt.candidates],
    }


def _bounded(grid: RetuneGrid) -> tuple[dict[str, object], bytes]:
    """The payload of ``grid`` and its canonical bytes, refused above ``MAX_GRID_BYTES``."""
    payload = grid_payload(grid)
    encoded = _encode(payload)
    if len(encoded) > MAX_GRID_BYTES:
        raise RetuneGridCodecError(
            f"the grid's {len(encoded)} bytes exceed the bound of {MAX_GRID_BYTES}"
        )
    return payload, encoded


def grid_bytes(grid: RetuneGrid) -> bytes:
    """``canonical_bytes(grid_payload(grid))``, at most ``MAX_GRID_BYTES`` of them."""
    return _bounded(grid)[1]


def grid_sha256(grid: RetuneGrid) -> str:
    """The reference of ``grid``: ``canonical_sha256(grid_payload(grid))`` (64 lower-case hex)."""
    payload, _ = _bounded(grid)
    return canonical_sha256(payload)


def _param_pair(item: object) -> tuple[str, Decimal]:
    if type(item) is not tuple or len(item) != _PAIR_SIZE:
        raise RetuneGridCodecError("a candidate's param is a (name, value) pair")
    name, value = item
    if type(name) is not str or not name or type(value) is not Decimal:
        raise RetuneGridCodecError("a candidate's param is non-empty text and a Decimal")
    return name, value


def _param_list(params: object) -> list[list[object]]:
    """``params`` as the ``[[name, value], ...]`` list the ``rtc_`` id hashes (decision 7)."""
    if type(params) is not tuple or not params:
        raise RetuneGridCodecError("a candidate's params are a non-empty tuple of pairs")
    pairs = [_param_pair(item) for item in params]
    names = [name for name, _ in pairs]
    if names != sorted(set(names)):
        raise RetuneGridCodecError("a candidate's param names are not unique and increasing")
    return [[name, value] for name, value in pairs]


def candidate_params_sha256(candidate: RetuneCandidate) -> str:
    """The reference of one candidate's parameters: the sha behind its ``rtc_`` id.

    Raises:
        TypeError: ``candidate`` is not exactly a ``RetuneCandidate``.
        RetuneGridCodecError: its params are not the producer's form, have no canonical form, or
            its id is not the content id of its params.
    """
    if type(candidate) is not RetuneCandidate:
        raise TypeError(f"candidate must be a RetuneCandidate, not {type(candidate).__name__}")
    params = _param_list(candidate.params)
    try:
        expected_id = content_id(CANDIDATE_ID_PREFIX, params)
        digest = canonical_sha256(params)
    except CanonicalJsonError as error:
        raise RetuneGridCodecError(
            f"a candidate's params have no canonical form: {error}"
        ) from error
    if candidate.candidate_id != expected_id:
        raise RetuneGridCodecError("the candidate's id is not the id of its params")
    return digest


# --- reading ------------------------------------------------------------------------------------


def _check_arguments(data: object, policy: object, reference: object) -> None:
    """The argument checks of ``decode_grid``, before any byte is read (decisions 4 and 8)."""
    if type(data) is not bytes:
        raise TypeError(f"data must be bytes, not {type(data).__name__}")
    if type(policy) is not RetuneGridPolicy:
        raise TypeError(f"policy must be a RetuneGridPolicy, not {type(policy).__name__}")
    if type(reference) is not str:
        raise TypeError(f"grid_sha256 must be text, not {type(reference).__name__}")
    if _SHA256_HEX.fullmatch(reference) is None:
        raise ValueError("grid_sha256 must be 64 lower-case hex characters")
    if (
        policy.radius != RETUNE_GRID_POLICY.radius
        or policy.max_params > RETUNE_GRID_POLICY.max_params
        or policy.max_candidates > RETUNE_GRID_POLICY.max_candidates
    ):
        raise ValueError(
            "a decoding policy lies within the plan's bound: radius 1, at most 4 parameters "
            "and 81 candidates"
        )


def _decimal(text: object, what: str) -> Decimal:
    """Decimal text (decision 6) as a ``Decimal``; nothing else reaches ``Decimal``."""
    if type(text) is not str:
        raise RetuneGridCodecError(f"{what} must be decimal text, not {type(text).__name__}")
    if _DECIMAL_TEXT.fullmatch(text) is None:
        raise RetuneGridCodecError(f"{what} is not decimal text")
    return Decimal(text)


def _axis(item: object, index: int) -> RetuneAxis:
    if type(item) is not dict or set(item) != _AXIS_KEYS:
        raise RetuneGridCodecError(
            f"axis {index} is not an object with exactly the keys current, lower, name, step "
            "and upper"
        )
    name = item["name"]
    if type(name) is not str:
        raise RetuneGridCodecError(
            f"the name of axis {index} must be text, not {type(name).__name__}"
        )
    try:
        return RetuneAxis(
            name=name,
            current=_decimal(item["current"], f"axis {index}.current"),
            step=_decimal(item["step"], f"axis {index}.step"),
            lower=_decimal(item["lower"], f"axis {index}.lower"),
            upper=_decimal(item["upper"], f"axis {index}.upper"),
        )
    except RetuneGridError as error:
        raise RetuneGridCodecError(f"axis {index} is refused: {error}") from error


def _parts(value: object) -> tuple[tuple[RetuneAxis, ...], tuple[str, ...]]:
    """The axes and the candidate ids of a parsed payload, every key and type exact."""
    if type(value) is not dict or set(value) != _GRID_KEYS:
        raise RetuneGridCodecError(
            "a grid is an object with exactly the keys axes and candidate_ids"
        )
    axes, ids = value["axes"], value["candidate_ids"]
    if type(axes) is not list:
        raise RetuneGridCodecError("axes must be an array")
    if type(ids) is not list or any(type(item) is not str for item in ids):
        raise RetuneGridCodecError("candidate_ids must be an array of text")
    return tuple(_axis(item, index) for index, item in enumerate(axes)), tuple(ids)


def decode_grid(data: bytes, policy: RetuneGridPolicy, *, grid_sha256: str) -> RetuneGrid:
    """The grid that ``data`` stands for, when ``data`` is exactly its canonical bytes and its
    reference is ``grid_sha256`` (the steps of the module docstring, in that order).

    Raises:
        TypeError: ``data`` is not bytes, ``policy`` not exactly a ``RetuneGridPolicy`` or
            ``grid_sha256`` not text.
        ValueError: ``grid_sha256`` is not 64 lower-case hex characters, or ``policy`` is wider
            than the plan's bound.
        RetuneGridCodecError: every refusal caused by the bytes.
    """
    _check_arguments(data, policy, grid_sha256)
    if len(data) > MAX_GRID_BYTES:
        raise RetuneGridCodecError(f"{len(data)} bytes exceed the grid bound of {MAX_GRID_BYTES}")
    try:
        value = loads_strict(data)
    except CanonicalJsonError as error:
        raise RetuneGridCodecError(f"the bytes are not strict JSON: {error}") from error
    axes, ids = _parts(value)
    try:
        rebuilt = retune_grid(axes, policy)
    except RetuneGridError as error:
        raise RetuneGridCodecError(f"the axes form no grid within the policy: {error}") from error
    if tuple(candidate.candidate_id for candidate in rebuilt.candidates) != ids:
        raise RetuneGridCodecError("the candidate ids are not the ids the axes form")
    payload = grid_payload(rebuilt)
    if _encode(payload) != data:
        raise RetuneGridCodecError(
            "the bytes are not the canonical form of the grid they decode to"
        )
    if canonical_sha256(payload) != grid_sha256:
        raise RetuneGridCodecError("the grid's sha256 is not the reference it was decoded against")
    return rebuilt
