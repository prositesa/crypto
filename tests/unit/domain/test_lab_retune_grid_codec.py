"""LE12 grid and candidate-parameter references and the strict grid decode (PLAN.md:1382-1387).

Every grid comes from the real producer ``retune_grid``. The pinned reference is checked against a
canonical JSON string written out by hand here, and its candidate ids and parameter shas against
an independent formula (``hashlib`` and a Crockford base32 written here, not the product encoder).
The payload of a grid is also written here from the grid's own fields (``_payload``), so a damaged
writer cannot damage the bytes the reader is tested with. No clock is read and nothing sleeps.

Each rule's control runs the real module on concrete input, shows the adjacent value that gives
the other answer, and names the exact refusal (class, message and cause) of the intended guard,
so a refusal by a later unrelated guard does not pass. Each control has at least one mutant
(lesson 81): an in-memory copy of the real module text with one anchored replacement, executed
into a throwaway module object (the file is never touched). The control holds on the real module
and on an unchanged copy, and fails with an AssertionError on its mutant. A missing or repeated
anchor is a ``MutantNotAppliedError``, never a kill.
"""

import ast
import hashlib
import sys
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from functools import partial
from pathlib import Path
from types import ModuleType
from typing import Any, Final, NamedTuple

import pytest

from trader_domain import lab_retune_grid_codec
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, content_id
from trader_domain.lab_retune_grid import (
    RETUNE_GRID_POLICY,
    RetuneAxis,
    RetuneCandidate,
    RetuneGrid,
    RetuneGridError,
    RetuneGridPolicy,
    retune_grid,
)

type ModuleControl = Callable[[ModuleType], None]
type TextControl = Callable[[str], None]

D = Decimal
SOURCE: Final = Path(str(lab_retune_grid_codec.__file__))
MUTANT_NAME: Final = "lab_retune_grid_codec_mutant"
_REFUSALS: Final = (TypeError, ValueError, ArithmeticError, AttributeError, LookupError)

BOUND: Final = 65_536
CROCKFORD: Final = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
ID_CHARS: Final = 26

NOT_CANONICAL: Final = "the bytes are not the canonical form of the grid they decode to"
IDS_DIFFER: Final = "the candidate ids are not the ids the axes form"
WRONG_REFERENCE: Final = "the grid's sha256 is not the reference it was decoded against"
NOT_FORMED: Final = "the grid is not the grid its axes form"
FORGED_ID: Final = "the candidate's id is not the id of its params"
BAD_HEX: Final = "grid_sha256 must be 64 lower-case hex characters"
WIDE_POLICY: Final = (
    "a decoding policy lies within the plan's bound: radius 1, at most 4 parameters "
    "and 81 candidates"
)
NOT_JSON: Final = "the bytes are not strict JSON: "
GRID_KEYS: Final = "a grid is an object with exactly the keys axes and candidate_ids"
AXIS_KEYS: Final = (
    "axis 0 is not an object with exactly the keys current, lower, name, step and upper"
)
NO_GRID: Final = "the axes form no grid within the policy: "
NOT_PAIRS: Final = "a candidate's params are a non-empty tuple of pairs"
NOT_PAIR: Final = "a candidate's param is a (name, value) pair"
NOT_TEXT_DECIMAL: Final = "a candidate's param is non-empty text and a Decimal"
NOT_INCREASING: Final = "a candidate's param names are not unique and increasing"


def _axis(name: str, current: str, step: str, lower: str, upper: str) -> RetuneAxis:
    return RetuneAxis(name, D(current), D(step), D(lower), D(upper))


def _payload(grid: RetuneGrid) -> dict[str, Any]:
    """The payload written here from the grid's own fields, independently of the codec."""
    return {
        "axes": [
            {
                "current": axis.current,
                "lower": axis.lower,
                "name": axis.name,
                "step": axis.step,
                "upper": axis.upper,
            }
            for axis in grid.axes
        ],
        "candidate_ids": [candidate.candidate_id for candidate in grid.candidates],
    }


def _data(payload: object) -> bytes:
    return canonical_bytes(payload)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _crockford26(digest: bytes) -> str:
    """The first 26 Crockford base32 characters of ``digest``, written here (no product code)."""
    number = int.from_bytes(digest, "big")
    bits = len(digest) * 8
    return "".join(
        CROCKFORD[(number >> (bits - 5 * (index + 1))) & 31] for index in range(ID_CHARS)
    )


def _independent_id(params_json: str) -> str:
    return "rtc_" + _crockford26(hashlib.sha256(params_json.encode("ascii")).digest())


# The literal grid of the pinned reference: "a" clipped to 9 and 10 (11 is above its upper
# bound), "b" whole (0.25, 0.3 and 0.35); 6 candidates in grid order.
PIN_AXES: Final = (_axis("a", "10", "1", "9", "10"), _axis("b", "0.30", "0.05", "0", "1"))
PIN_GRID: Final = retune_grid(PIN_AXES)
PIN_PARAMS_JSON: Final = (
    '[["a","9"],["b","0.25"]]',
    '[["a","9"],["b","0.3"]]',
    '[["a","9"],["b","0.35"]]',
    '[["a","10"],["b","0.25"]]',
    '[["a","10"],["b","0.3"]]',
    '[["a","10"],["b","0.35"]]',
)
PIN_IDS: Final = (
    "rtc_Z9JWXG1VW7V7QMB694W28YYANQ",
    "rtc_G2HVEZPBR43421GQNRNSDZP4SJ",
    "rtc_0AHWMQMQZYM95P1KTXE379M19B",
    "rtc_CQSX71E9TNEWWR2WZC1GP6M8KC",
    "rtc_RWAKE294FYQ0899Q4D0V7TYMRC",
    "rtc_DHFPXN3DF0D11R0X048J1A7RQ7",
)
PIN_PARAMS_SHA: Final = (
    "fa65cec03be1f67bd1664938247bcaadff78e0d24c5c7bde53529e6b0e761802",
    "80a3b77ecbc106410617ae2b96fec4ccba7396e327adabb62a34b09897f42680",
    "02a3ca5e97ffa892d833d75c33a6814af00aef214fb3a4eb4ac9ee1490c1fbc8",
    "65f3d385c9d55dce605cfb030b1a889b191a9580a5aa229a4dabfb22ca2a367c",
    "c7153709247fae0425372341b3ebd4c313aa43ef006cd21eed6cefca236fa71e",
    "6c5f6ed46d781a10e01d011120a8f8b9c49f0b5fbe43af426188d4f99768c261",
)
# The canonical JSON of PIN_GRID, written out by hand: sorted keys, no white space, decimal text
# with no trailing zero ("0.30" is written "0.3").
PIN_JSON: Final = (
    '{"axes":[{"current":"10","lower":"9","name":"a","step":"1","upper":"10"},'
    '{"current":"0.3","lower":"0","name":"b","step":"0.05","upper":"1"}],'
    '"candidate_ids":["rtc_Z9JWXG1VW7V7QMB694W28YYANQ","rtc_G2HVEZPBR43421GQNRNSDZP4SJ",'
    '"rtc_0AHWMQMQZYM95P1KTXE379M19B","rtc_CQSX71E9TNEWWR2WZC1GP6M8KC",'
    '"rtc_RWAKE294FYQ0899Q4D0V7TYMRC","rtc_DHFPXN3DF0D11R0X048J1A7RQ7"]}'
)
PIN_DATA: Final = PIN_JSON.encode("ascii")
PIN_SHA: Final = "0bc63c5593fe1681db0f393dfa6e3a62c389c9c059ed3d0378b43fed24f1abfc"

# A whole 4-axis grid (81 candidates), its axes given out of name order.
FULL_AXES: Final = (
    _axis("d", "1000", "50", "500", "2000"),
    _axis("c", "-2.5", "0.25", "-10", "10"),
    _axis("b", "0.30", "0.05", "0", "1"),
    _axis("a", "10", "1", "0", "100"),
)
FULL_GRID: Final = retune_grid(FULL_AXES)
FULL_DATA: Final = _data(_payload(FULL_GRID))
FULL_SHA: Final = _sha(FULL_DATA)

# One axis whose canonical texts are "1.5", "0.5", "1" and "2" (3 candidates).
K_GRID: Final = retune_grid((_axis("k", "1.5", "0.5", "1", "2"),))
K_DATA: Final = _data(_payload(K_GRID))
K_SHA: Final = _sha(K_DATA)
K_AXIS: Final[dict[str, Any]] = _payload(K_GRID)["axes"][0]


def _named_grid(name: str) -> RetuneGrid:
    return retune_grid((_axis(name, "10", "1", "0", "100"),))


# The name length makes the canonical bytes exactly BOUND long (the name is written once, ASCII).
_BASE_SIZE: Final = len(_data(_payload(_named_grid("n"))))
AT_GRID: Final = _named_grid("n" * (BOUND - _BASE_SIZE + 1))
OVER_GRID: Final = _named_grid("n" * (BOUND - _BASE_SIZE + 2))
AT_DATA: Final = _data(_payload(AT_GRID))
OVER_DATA: Final = _data(_payload(OVER_GRID))

FORBIDDEN_IMPORT_WORDS: Final = (
    "lab_stats",
    "lab_splits",
    "lab_spec",
    "lab_vocab",
    "risk_records",
    "learn",
    "trader_lab",
    "clock",
)
ALLOWED_IMPORTS: Final = frozenset(
    {
        "decimal",
        "re",
        "typing",
        "trader_domain.canonical_json",
        "trader_domain.lab_retune_grid",
    }
)
CANONICAL_NAMES: Final = frozenset(
    {"CanonicalJsonError", "canonical_bytes", "canonical_sha256", "content_id", "loads_strict"}
)
GRID_NAMES: Final = frozenset(
    {
        "CANDIDATE_ID_PREFIX",
        "RETUNE_GRID_POLICY",
        "RetuneAxis",
        "RetuneCandidate",
        "RetuneGrid",
        "RetuneGridError",
        "RetuneGridPolicy",
        "retune_grid",
    }
)
IMPURE_MODULES: Final = frozenset(
    {"random", "secrets", "uuid", "time", "datetime", "os", "io", "pathlib", "trader_domain.clock"}
)


class Refused(NamedTuple):
    """The refusal a call raised: its exact class, its message and the class of its cause."""

    error: type[BaseException]
    message: str
    cause: type[BaseException] | None


class MutantNotAppliedError(LookupError):
    """An anchor that is missing or repeated; never an AssertionError, so never a kill."""


class LooseGrid(RetuneGrid):
    """A grid subclass: not exactly the grid class."""


class LoosePolicy(RetuneGridPolicy):
    """A policy subclass: not exactly the policy class."""


class LooseCandidate(RetuneCandidate):
    """A candidate subclass: not exactly the candidate class."""


def _outcome(call: Callable[[], object]) -> object:
    """The value of ``call()``, or the refusal it raised."""
    try:
        value = call()
    except _REFUSALS as error:
        cause = error.__cause__
        return Refused(type(error), str(error), None if cause is None else type(cause))
    return value


def _type_error(message: str) -> Refused:
    return Refused(TypeError, message, None)


def _codec(module: ModuleType, message: str, cause: type[BaseException] | None = None) -> Refused:
    """The ``RetuneGridCodecError`` of ``module`` with ``message`` and the class of its cause."""
    return Refused(module.RetuneGridCodecError, message, cause)


def _decode(
    module: ModuleType, data: object, *, sha: object, policy: object = RETUNE_GRID_POLICY
) -> object:
    """``decode_grid`` of ``module`` on ``data``, or its refusal."""
    return _outcome(partial(module.decode_grid, data, policy, grid_sha256=sha))


def _swap(data: bytes, old: bytes, new: bytes) -> bytes:
    """``data`` with the one occurrence of ``old`` replaced by ``new``."""
    assert data.count(old) == 1, old
    return data.replace(old, new)


def _with_axis(axis: object) -> bytes:
    """K_GRID's canonical bytes with its one axis object replaced by ``axis``."""
    return _data({**_payload(K_GRID), "axes": [axis]})


def _own(params: Any) -> RetuneCandidate:
    """A candidate whose id is the content id of its params exactly as given (any order or form)."""
    return RetuneCandidate(
        candidate_id=content_id("rtc_", [list(pair) for pair in params]),
        params=params,
        offsets=(0,) * len(params),
        is_status_quo=False,
    )


def _source() -> str:
    return SOURCE.read_text(encoding="utf-8")


def _replace_once(text: str, anchor: str, replacement: str) -> str:
    if text.count(anchor) != 1:
        raise MutantNotAppliedError(anchor)
    return text.replace(anchor, replacement)


def _execute(monkeypatch: pytest.MonkeyPatch, text: str) -> ModuleType:
    """``text`` executed into a throwaway module object under the real module's file name."""
    module = ModuleType(MUTANT_NAME)
    module.__file__ = str(SOURCE)
    monkeypatch.setitem(sys.modules, MUTANT_NAME, module)
    exec(compile(text, str(SOURCE), "exec"), module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


def _mutant(monkeypatch: pytest.MonkeyPatch, anchor: str, replacement: str) -> ModuleType:
    """An executed in-memory copy of the real module text with one anchored replacement."""
    return _execute(monkeypatch, _replace_once(_source(), anchor, replacement))


# --- module controls: each runs the subject of ``module`` on concrete input ----------------------


def round_trips_a_clipped_and_a_full_grid(module: ModuleType) -> None:
    """The writer's bytes are the payload written here, the reference is their sha, and the
    reader gives the grid back: a clipped grid (6 of 9 points), a whole 4-axis grid (81) and
    one axis."""
    for grid in (PIN_GRID, FULL_GRID, K_GRID):
        data = _outcome(partial(module.grid_bytes, grid))
        assert type(data) is bytes
        assert data == _data(_payload(grid))
        sha = _outcome(partial(module.grid_sha256, grid))
        assert sha == _sha(data)
        decoded = _decode(module, data, sha=sha)
        assert type(decoded) is RetuneGrid
        assert decoded == grid
    # A narrower policy that still holds the grid decodes it too (a design of 9 candidates).
    narrow = RetuneGridPolicy(max_params=2, max_candidates=9)
    assert _decode(module, PIN_DATA, sha=PIN_SHA, policy=narrow) == PIN_GRID


def the_reference_is_pinned_on_a_literal_grid(module: ModuleType) -> None:
    """The bytes are the canonical JSON written out by hand here; the reference is its sha."""
    assert _outcome(partial(module.grid_bytes, PIN_GRID)) == PIN_DATA
    assert _outcome(partial(module.grid_sha256, PIN_GRID)) == PIN_SHA
    assert _outcome(partial(module.grid_payload, PIN_GRID)) == {
        "axes": [
            {"current": D(10), "lower": D(9), "name": "a", "step": D(1), "upper": D(10)},
            {"current": D("0.3"), "lower": D(0), "name": "b", "step": D("0.05"), "upper": D(1)},
        ],
        "candidate_ids": list(PIN_IDS),
    }
    # The axes given in another order form the same grid and so the same reference.
    assert _outcome(partial(module.grid_sha256, retune_grid(PIN_AXES[::-1]))) == PIN_SHA


def the_params_reference_is_the_sha_behind_the_id(module: ModuleType) -> None:
    """``candidate_params_sha256`` is the sha of the list the id hashes: the literal shas of the
    pinned grid, and for each of 81 candidates an id that is the first 26 Crockford characters of
    that very sha."""
    for candidate, expected in zip(PIN_GRID.candidates, PIN_PARAMS_SHA, strict=True):
        assert _outcome(partial(module.candidate_params_sha256, candidate)) == expected
    found = [
        _outcome(partial(module.candidate_params_sha256, candidate))
        for candidate in FULL_GRID.candidates
    ]
    assert len(set(found)) == len(FULL_GRID.candidates) == 81
    for candidate, sha in zip(FULL_GRID.candidates, found, strict=True):
        assert type(sha) is str
        assert candidate.candidate_id == "rtc_" + _crockford26(bytes.fromhex(sha))


def a_forged_candidate_is_refused(module: ModuleType) -> None:
    """The params of one candidate under the id of another are refused; under their own id, and
    at any offsets, they are accepted (offsets are not parameters)."""
    genuine = PIN_GRID.candidates[1]
    forged = replace(genuine, candidate_id=PIN_IDS[0])
    assert _outcome(partial(module.candidate_params_sha256, forged)) == _codec(module, FORGED_ID)
    swapped = replace(PIN_GRID.candidates[0], params=FULL_GRID.candidates[0].params)
    assert _outcome(partial(module.candidate_params_sha256, swapped)) == _codec(module, FORGED_ID)
    assert _outcome(partial(module.candidate_params_sha256, genuine)) == PIN_PARAMS_SHA[1]
    moved = replace(genuine, offsets=(0, 0), is_status_quo=True)
    assert _outcome(partial(module.candidate_params_sha256, moved)) == PIN_PARAMS_SHA[1]


def params_not_in_the_producers_form_are_refused(module: ModuleType) -> None:
    """Each candidate below carries the content id of its params exactly as given, so only the
    form rule can refuse it; the same params in the producer's form are accepted."""
    cases: tuple[tuple[RetuneCandidate, Refused], ...] = (
        (_own((("b", D("0.25")), ("a", D(9)))), _codec(module, NOT_INCREASING)),
        (_own((("a", D(9)), ("a", D(10)))), _codec(module, NOT_INCREASING)),
        (_own(()), _codec(module, NOT_PAIRS)),
        (_own([("a", D(9))]), _codec(module, NOT_PAIRS)),
        (_own((("a", 9),)), _codec(module, NOT_TEXT_DECIMAL)),
        (_own((("", D(9)),)), _codec(module, NOT_TEXT_DECIMAL)),
        (_own((("a", D(9), D(1)),)), _codec(module, NOT_PAIR)),
        (_own((["a", D(9)],)), _codec(module, NOT_PAIR)),
        (
            RetuneCandidate(
                candidate_id="rtc_" + "0" * ID_CHARS,
                params=(("a", D("NaN")),),
                offsets=(0,),
                is_status_quo=False,
            ),
            _codec(
                module,
                "a candidate's params have no canonical form: NaN and infinity have no "
                "canonical form",
                CanonicalJsonError,
            ),
        ),
    )
    for candidate, expected in cases:
        assert _outcome(partial(module.candidate_params_sha256, candidate)) == expected
    sorted_own = _own((("a", D(9)), ("b", D("0.25"))))
    assert sorted_own.candidate_id == PIN_IDS[0]
    assert _outcome(partial(module.candidate_params_sha256, sorted_own)) == PIN_PARAMS_SHA[0]
    loose = LooseCandidate(
        candidate_id=PIN_IDS[0], params=sorted_own.params, offsets=(-1, -1), is_status_quo=False
    )
    for wrong, name in ((loose, "LooseCandidate"), (None, "NoneType"), (PIN_GRID, "RetuneGrid")):
        assert _outcome(partial(module.candidate_params_sha256, wrong)) == Refused(
            TypeError, f"candidate must be a RetuneCandidate, not {name}", None
        )


def a_non_canonical_spelling_is_refused_by_the_byte_comparison(module: ModuleType) -> None:
    """Spellings the reader parses to the same grid but canonical JSON never writes; given the
    grid's true reference, only the byte comparison stands between them and acceptance."""
    assert _decode(module, K_DATA, sha=K_SHA) == K_GRID
    k_spellings = (
        (b'"current":"1.5"', b'"current":"1.50"'),
        (b'"step":"0.5"', b'"step":"0.50"'),
        (b'"upper":"2"', b'"upper":"02"'),
        (b'"lower":"1"', b'"lower":"1.0"'),
        (b'"name":"k"', b'"name":"\\u006b"'),
        (b'{"axes":', b'{"axes": '),
        (b'"current":"1.5","lower":"1"', b'"lower":"1","current":"1.5"'),
    )
    for old, new in k_spellings:
        assert _decode(module, _swap(K_DATA, old, new), sha=K_SHA) == _codec(module, NOT_CANONICAL)
    negative_zero = _swap(PIN_DATA, b'"lower":"0"', b'"lower":"-0"')
    assert _decode(module, negative_zero, sha=PIN_SHA) == _codec(module, NOT_CANONICAL)


def axes_out_of_name_order_are_refused(module: ModuleType) -> None:
    """Axes written out of name order, ids in grid order: the same grid, not its bytes."""
    for grid, sha in ((PIN_GRID, PIN_SHA), (FULL_GRID, FULL_SHA)):
        payload = _payload(grid)
        assert _decode(module, _data(payload), sha=sha) == grid
        reordered = _data({**payload, "axes": payload["axes"][::-1]})
        assert _decode(module, reordered, sha=sha) == _codec(module, NOT_CANONICAL)


def a_dropped_added_or_moved_id_is_refused(module: ModuleType) -> None:
    """The ids the payload names must be the ids its axes form, all of them, in grid order."""
    ids = list(PIN_IDS)
    changes: tuple[list[str], ...] = (
        ids[:-1],
        [*ids, FULL_GRID.candidates[0].candidate_id],
        [ids[1], ids[0], *ids[2:]],
        [],
    )
    for changed in changes:
        data = _data({**_payload(PIN_GRID), "candidate_ids": changed})
        assert _decode(module, data, sha=_sha(data)) == _codec(module, IDS_DIFFER)
    assert _decode(module, PIN_DATA, sha=PIN_SHA) == PIN_GRID


def a_wrong_reference_is_refused(module: ModuleType) -> None:
    """Valid bytes against another grid's reference, or any other well-formed one."""
    assert _decode(module, PIN_DATA, sha=PIN_SHA) == PIN_GRID
    for sha in (FULL_SHA, K_SHA, "0" * 64, PIN_SHA[:-1] + "0"):
        assert _decode(module, PIN_DATA, sha=sha) == _codec(module, WRONG_REFERENCE)


def a_policy_that_does_not_hold_the_grid_is_refused(module: ModuleType) -> None:
    """The caller's policy bounds the rebuild; its refusal is chained to the producer's."""
    assert _decode(module, FULL_DATA, sha=FULL_SHA, policy=RETUNE_GRID_POLICY) == FULL_GRID
    refusals = (
        (
            FULL_DATA,
            FULL_SHA,
            RetuneGridPolicy(max_candidates=80),
            "81 candidates exceed the bound of 80",
        ),
        (
            FULL_DATA,
            FULL_SHA,
            RetuneGridPolicy(max_params=3, max_candidates=27),
            "a grid has 1 to 3 axes, not 4",
        ),
        (
            PIN_DATA,
            PIN_SHA,
            RetuneGridPolicy(max_candidates=5),
            "6 candidates exceed the bound of 5",
        ),
    )
    for data, sha, policy, reason in refusals:
        assert _decode(module, data, sha=sha, policy=policy) == _codec(
            module, NO_GRID + reason, RetuneGridError
        )
    # A clipped grid fits a bound below 3**k: 6 candidates under a bound of 6.
    assert _decode(module, PIN_DATA, sha=PIN_SHA, policy=RetuneGridPolicy(max_candidates=6)) == (
        PIN_GRID
    )


def the_arguments_are_checked_before_the_bytes(module: ModuleType) -> None:
    """A wrong argument type is a TypeError, a malformed reference or a wider policy a plain
    ValueError, each before a byte is read."""
    plan = RETUNE_GRID_POLICY
    bad_hex = Refused(ValueError, BAD_HEX, None)
    wide = Refused(ValueError, WIDE_POLICY, None)
    cases: tuple[tuple[object, object, object, Refused], ...] = (
        (bytearray(PIN_DATA), plan, PIN_SHA, _type_error("data must be bytes, not bytearray")),
        (memoryview(PIN_DATA), plan, PIN_SHA, _type_error("data must be bytes, not memoryview")),
        (PIN_JSON, plan, PIN_SHA, _type_error("data must be bytes, not str")),
        (PIN_DATA, None, PIN_SHA, _type_error("policy must be a RetuneGridPolicy, not NoneType")),
        (
            PIN_DATA,
            LoosePolicy(),
            PIN_SHA,
            _type_error("policy must be a RetuneGridPolicy, not LoosePolicy"),
        ),
        (
            PIN_DATA,
            plan,
            PIN_SHA.encode("ascii"),
            _type_error("grid_sha256 must be text, not bytes"),
        ),
        (PIN_DATA, plan, PIN_SHA.upper(), bad_hex),
        (PIN_DATA, plan, PIN_SHA[:-1], bad_hex),
        (PIN_DATA, plan, PIN_SHA + "0", bad_hex),
        (PIN_DATA, plan, "g" * 64, bad_hex),
        (PIN_DATA, RetuneGridPolicy(max_params=5), PIN_SHA, wide),
        (PIN_DATA, RetuneGridPolicy(max_candidates=82), PIN_SHA, wide),
        (PIN_DATA, RetuneGridPolicy(radius=2), PIN_SHA, wide),
        # An argument refusal comes before any byte is judged, even bytes that are not JSON or
        # are over the bound.
        (b"not json", plan, "A" * 64, bad_hex),
        (b"x" * (BOUND + 1), RetuneGridPolicy(max_params=5), PIN_SHA, wide),
    )
    for data, policy, sha, expected in cases:
        assert _decode(module, data, sha=sha, policy=policy) == expected
    assert PIN_SHA.upper() != PIN_SHA
    assert _decode(module, PIN_DATA, sha=PIN_SHA, policy=RETUNE_GRID_POLICY) == PIN_GRID


def the_byte_bound_holds_at_the_bound_and_refuses_one_more(module: ModuleType) -> None:
    """65,536 bytes are read and written; 65,537 are refused, by the reader before parsing."""
    assert module.MAX_GRID_BYTES == BOUND == 65_536
    assert _outcome(partial(module.grid_bytes, AT_GRID)) == AT_DATA
    assert _outcome(partial(module.grid_sha256, AT_GRID)) == _sha(AT_DATA)
    assert _decode(module, AT_DATA, sha=_sha(AT_DATA)) == AT_GRID
    written = _codec(module, "the grid's 65537 bytes exceed the bound of 65536")
    assert _outcome(partial(module.grid_bytes, OVER_GRID)) == written
    assert _outcome(partial(module.grid_sha256, OVER_GRID)) == written
    read = _codec(module, "65537 bytes exceed the grid bound of 65536")
    assert _decode(module, OVER_DATA, sha=_sha(OVER_DATA)) == read
    # Before parsing: one byte over is refused whatever it holds; at the bound the parser judges.
    assert _decode(module, b"x" * (BOUND + 1), sha=PIN_SHA) == read
    assert _decode(module, b"x" * BOUND, sha=PIN_SHA) == _codec(
        module, NOT_JSON + "not JSON: JSONDecodeError", CanonicalJsonError
    )


def strict_json_and_exact_keys_are_required(module: ModuleType) -> None:
    """Strict JSON, exactly the keys of the payload, and text where the payload holds text."""
    parse_refusals = (
        (b"\xef\xbb\xbf" + K_DATA, "a byte order mark is refused"),
        (b"\xff", "the bytes are not UTF-8"),
        (b'{"axes":[],"axes":[],"candidate_ids":[]}', "a key occurs twice in one object"),
        (
            _swap(K_DATA, b'"current":"1.5"', b'"current":1.5'),
            "a number with a fraction or exponent is refused: 1.5",
        ),
    )
    for data, reason in parse_refusals:
        assert _decode(module, data, sha=_sha(data)) == _codec(
            module, NOT_JSON + reason, CanonicalJsonError
        )
    payload = _payload(K_GRID)
    without_step = {key: value for key, value in K_AXIS.items() if key != "step"}
    shape_refusals = (
        (b"[]", GRID_KEYS),
        (_data({**payload, "format": "rtg1"}), GRID_KEYS),
        (_data({"axes": payload["axes"]}), GRID_KEYS),
        (_data({**payload, "axes": {}}), "axes must be an array"),
        (_data({**payload, "axes": "k"}), "axes must be an array"),
        (_data({**payload, "axes": [1]}), AXIS_KEYS),
        (_with_axis({**K_AXIS, "unit": "x"}), AXIS_KEYS),
        (_with_axis(without_step), AXIS_KEYS),
        (_with_axis({**K_AXIS, "name": 7}), "the name of axis 0 must be text, not int"),
        (_with_axis({**K_AXIS, "name": None}), "the name of axis 0 must be text, not NoneType"),
        (_with_axis({**K_AXIS, "current": 2}), "axis 0.current must be decimal text, not int"),
        (_with_axis({**K_AXIS, "upper": True}), "axis 0.upper must be decimal text, not bool"),
        (_data({**payload, "candidate_ids": "rtc_x"}), "candidate_ids must be an array of text"),
        (_data({**payload, "candidate_ids": [1, 2, 3]}), "candidate_ids must be an array of text"),
    )
    for data, message in shape_refusals:
        assert _decode(module, data, sha=_sha(data)) == _codec(module, message)
    spellings = (
        "+1",
        "1.",
        ".5",
        "",
        " 1",
        "1 ",
        "1e0",
        "NaN",
        "Infinity",
        "1_0",
        chr(0x0661),
        "0x1",
    )
    for text in spellings:
        data = _with_axis({**K_AXIS, "lower": text})
        assert _decode(module, data, sha=_sha(data)) == _codec(
            module, "axis 0.lower is not decimal text"
        )
    assert _decode(module, _with_axis(K_AXIS), sha=K_SHA) == K_GRID


def an_axis_or_a_grid_the_producer_refuses_is_refused_and_chained(module: ModuleType) -> None:
    """The axis constructor, the grid producer and the canonical encoder judge what the bytes
    hold; the codec reports each refusal as its own error, chained to the original."""
    payload = _payload(K_GRID)
    axis_refusals = (
        ({**K_AXIS, "step": "0"}, "k.step must be greater than zero"),
        ({**K_AXIS, "lower": "1.6"}, "k: lower <= current <= upper does not hold"),
        ({**K_AXIS, "name": ""}, "an axis name must be non-empty text"),
    )
    for axis, reason in axis_refusals:
        data = _with_axis(axis)
        assert _decode(module, data, sha=_sha(data)) == _codec(
            module, "axis 0 is refused: " + reason, RetuneGridError
        )
    grid_refusals: tuple[tuple[dict[str, Any], str], ...] = (
        ({**payload, "axes": [K_AXIS, K_AXIS]}, "two axes have the same name"),
        ({"axes": [], "candidate_ids": []}, "a grid has 1 to 4 axes, not 0"),
    )
    for broken, reason in grid_refusals:
        data = _data(broken)
        assert _decode(module, data, sha=_sha(data)) == _codec(
            module, NO_GRID + reason, RetuneGridError
        )
    # An upper bound of 10**40 forms the grid (only current and its neighbours are in the ids)
    # but has no canonical text (41 digits).
    huge = _swap(K_DATA, b'"upper":"2"', b'"upper":"1' + b"0" * 40 + b'"')
    assert _decode(module, huge, sha=_sha(huge)) == _codec(
        module,
        "the grid has no canonical form: Decimal out of the exchange bounds (GL 0.5 engineering "
        "bound)",
        CanonicalJsonError,
    )


def grid_payload_refuses_a_grid_its_producer_does_not_form(module: ModuleType) -> None:
    """A hand-built grid that is not what ``retune_grid`` forms from its axes has no payload,
    bytes or reference; neither has a grid beyond the plan's bound or a grid subclass."""
    first, second = PIN_GRID.candidates[:2]
    forged_grids = (
        RetuneGrid(axes=PIN_GRID.axes, candidates=PIN_GRID.candidates[::-1]),
        RetuneGrid(axes=PIN_GRID.axes, candidates=PIN_GRID.candidates[:-1]),
        RetuneGrid(axes=PIN_GRID.axes[::-1], candidates=PIN_GRID.candidates),
        RetuneGrid(
            axes=PIN_GRID.axes,
            candidates=(replace(first, candidate_id=second.candidate_id), *PIN_GRID.candidates[1:]),
        ),
        RetuneGrid(
            axes=PIN_GRID.axes,
            candidates=(replace(first, params=second.params), *PIN_GRID.candidates[1:]),
        ),
        RetuneGrid(axes=list(PIN_GRID.axes), candidates=PIN_GRID.candidates),  # type: ignore[arg-type]
        RetuneGrid(axes=PIN_GRID.axes, candidates=FULL_GRID.candidates),
    )
    writers = (module.grid_payload, module.grid_bytes, module.grid_sha256)
    for forged in forged_grids:
        for writer in writers:
            assert _outcome(partial(writer, forged)) == _codec(module, NOT_FORMED)
    five = retune_grid(
        [_axis(name, "1", "1", "1", "1") for name in "abcde"], RetuneGridPolicy(max_params=5)
    )
    assert len(five.candidates) == 1
    beyond = _codec(
        module,
        "the grid's axes form no grid within the plan's bound: a grid has 1 to 4 axes, not 5",
        RetuneGridError,
    )
    loose = LooseGrid(axes=PIN_GRID.axes, candidates=PIN_GRID.candidates)
    for writer in writers:
        assert _outcome(partial(writer, five)) == beyond
        assert _outcome(partial(writer, loose)) == Refused(
            TypeError, "grid must be a RetuneGrid, not LooseGrid", None
        )
        assert _outcome(partial(writer, None)) == Refused(
            TypeError, "grid must be a RetuneGrid, not NoneType", None
        )
    assert _outcome(partial(module.grid_payload, PIN_GRID)) == _payload(PIN_GRID)


def the_error_is_one_value_error(module: ModuleType) -> None:
    """Every refusal of the codec is one class: a ValueError, not the producer's error class."""
    error = module.RetuneGridCodecError
    assert error.__mro__[1:] == ValueError.__mro__
    assert not issubclass(error, RetuneGridError)
    assert not issubclass(error, CanonicalJsonError)


MODULE_CONTROLS: Final[tuple[ModuleControl, ...]] = (
    round_trips_a_clipped_and_a_full_grid,
    the_reference_is_pinned_on_a_literal_grid,
    the_params_reference_is_the_sha_behind_the_id,
    a_forged_candidate_is_refused,
    params_not_in_the_producers_form_are_refused,
    a_non_canonical_spelling_is_refused_by_the_byte_comparison,
    axes_out_of_name_order_are_refused,
    a_dropped_added_or_moved_id_is_refused,
    a_wrong_reference_is_refused,
    a_policy_that_does_not_hold_the_grid_is_refused,
    the_arguments_are_checked_before_the_bytes,
    the_byte_bound_holds_at_the_bound_and_refuses_one_more,
    strict_json_and_exact_keys_are_required,
    an_axis_or_a_grid_the_producer_refuses_is_refused_and_chained,
    grid_payload_refuses_a_grid_its_producer_does_not_form,
    the_error_is_one_value_error,
)

_BYTES_CHECK: Final = "    if _encode(payload) != data:"
_NAMES_CHECK: Final = "    if names != sorted(set(names)):"

MODULE_MUTANTS: Final = (
    pytest.param(
        round_trips_a_clipped_and_a_full_grid,
        '                "lower": axis.lower,\n',
        '                "lower": axis.upper,\n',
        id="write-upper_as_lower",
    ),
    pytest.param(
        round_trips_a_clipped_and_a_full_grid,
        'upper=_decimal(item["upper"], f"axis {index}.upper"),',
        'upper=_decimal(item["lower"], f"axis {index}.upper"),',
        id="read-lower_as_upper",
    ),
    pytest.param(
        the_reference_is_pinned_on_a_literal_grid,
        '"candidate_ids": [candidate.candidate_id for candidate in rebuilt.candidates],',
        '"candidates": [candidate.candidate_id for candidate in rebuilt.candidates],',
        id="pin-renamed_key",
    ),
    pytest.param(
        the_reference_is_pinned_on_a_literal_grid,
        "    return canonical_sha256(payload)\n",
        '    return canonical_sha256(payload["axes"])\n',
        id="pin-sha_of_the_axes_only",
    ),
    pytest.param(
        the_reference_is_pinned_on_a_literal_grid,
        "            for axis in rebuilt.axes\n",
        "            for axis in reversed(rebuilt.axes)\n",
        id="pin-axes_reversed",
    ),
    pytest.param(
        the_params_reference_is_the_sha_behind_the_id,
        "        digest = canonical_sha256(params)",
        "        digest = canonical_sha256([params])",
        id="params-sha_of_another_list",
    ),
    pytest.param(
        the_params_reference_is_the_sha_behind_the_id,
        "    return [[name, value] for name, value in pairs]",
        "    return [[value, name] for name, value in pairs]",
        id="params-pairs_swapped",
    ),
    pytest.param(
        a_forged_candidate_is_refused,
        "    if candidate.candidate_id != expected_id:",
        "    if False:",
        id="forged-id_not_checked",
    ),
    pytest.param(
        params_not_in_the_producers_form_are_refused,
        _NAMES_CHECK,
        "    if names != sorted(names):",
        id="form-duplicate_names",
    ),
    pytest.param(
        params_not_in_the_producers_form_are_refused,
        _NAMES_CHECK,
        "    if False:",
        id="form-any_name_order",
    ),
    pytest.param(
        params_not_in_the_producers_form_are_refused,
        "    if type(params) is not tuple or not params:",
        "    if type(params) is not tuple:",
        id="form-empty_params",
    ),
    pytest.param(
        params_not_in_the_producers_form_are_refused,
        "    if type(name) is not str or not name or type(value) is not Decimal:",
        "    if type(name) is not str or not name:",
        id="form-any_value_type",
    ),
    pytest.param(
        params_not_in_the_producers_form_are_refused,
        "    if type(item) is not tuple or len(item) != _PAIR_SIZE:",
        "    if type(item) is not tuple:",
        id="form-any_pair_length",
    ),
    pytest.param(
        params_not_in_the_producers_form_are_refused,
        "    if type(candidate) is not RetuneCandidate:",
        "    if not isinstance(candidate, RetuneCandidate):",
        id="form-candidate_subclass",
    ),
    pytest.param(
        params_not_in_the_producers_form_are_refused,
        'f"a candidate\'s params have no canonical form: {error}"\n        ) from error',
        'f"a candidate\'s params have no canonical form: {error}"\n        ) from None',
        id="form-cause_dropped",
    ),
    pytest.param(
        a_non_canonical_spelling_is_refused_by_the_byte_comparison,
        _BYTES_CHECK,
        "    if False:",
        id="canonical-bytes_not_compared",
    ),
    pytest.param(
        axes_out_of_name_order_are_refused,
        _BYTES_CHECK,
        "    if False:",
        id="order-bytes_not_compared",
    ),
    pytest.param(
        a_dropped_added_or_moved_id_is_refused,
        "    if tuple(candidate.candidate_id for candidate in rebuilt.candidates) != ids:",
        "    if False:",
        id="ids-not_compared",
    ),
    pytest.param(
        a_wrong_reference_is_refused,
        "    if canonical_sha256(payload) != grid_sha256:",
        "    if False:",
        id="reference-not_compared",
    ),
    pytest.param(
        a_policy_that_does_not_hold_the_grid_is_refused,
        "        rebuilt = retune_grid(axes, policy)",
        "        rebuilt = retune_grid(axes)",
        id="policy-default_bounds",
    ),
    pytest.param(
        a_policy_that_does_not_hold_the_grid_is_refused,
        'f"the axes form no grid within the policy: {error}") from error',
        'f"the axes form no grid within the policy: {error}") from None',
        id="policy-cause_dropped",
    ),
    pytest.param(
        the_arguments_are_checked_before_the_bytes,
        "    if type(data) is not bytes:",
        "    if data is None:",
        id="arguments-any_data_type",
    ),
    pytest.param(
        the_arguments_are_checked_before_the_bytes,
        "    if type(policy) is not RetuneGridPolicy:",
        "    if not isinstance(policy, RetuneGridPolicy):",
        id="arguments-policy_subclass",
    ),
    pytest.param(
        the_arguments_are_checked_before_the_bytes,
        "    if type(reference) is not str:",
        "    if reference is None:",
        id="arguments-any_reference_type",
    ),
    pytest.param(
        the_arguments_are_checked_before_the_bytes,
        "    if _SHA256_HEX.fullmatch(reference) is None:",
        "    if False:",
        id="arguments-reference_form_not_checked",
    ),
    pytest.param(
        the_arguments_are_checked_before_the_bytes,
        '_SHA256_HEX: Final = re.compile(r"[0-9a-f]{64}")',
        '_SHA256_HEX: Final = re.compile(r"[0-9a-fA-F]{64}")',
        id="arguments-upper_case_hex",
    ),
    pytest.param(
        the_arguments_are_checked_before_the_bytes,
        "        policy.radius != RETUNE_GRID_POLICY.radius\n",
        "        policy.radius != policy.radius\n",
        id="arguments-any_radius",
    ),
    pytest.param(
        the_arguments_are_checked_before_the_bytes,
        "        or policy.max_params > RETUNE_GRID_POLICY.max_params\n",
        "",
        id="arguments-any_max_params",
    ),
    pytest.param(
        the_arguments_are_checked_before_the_bytes,
        "        or policy.max_candidates > RETUNE_GRID_POLICY.max_candidates\n",
        "",
        id="arguments-any_max_candidates",
    ),
    pytest.param(
        the_byte_bound_holds_at_the_bound_and_refuses_one_more,
        "    if len(data) > MAX_GRID_BYTES:",
        "    if len(data) >= MAX_GRID_BYTES:",
        id="bound-read_off_by_one",
    ),
    pytest.param(
        the_byte_bound_holds_at_the_bound_and_refuses_one_more,
        "    if len(data) > MAX_GRID_BYTES:",
        "    if False:",
        id="bound-read_unbounded",
    ),
    pytest.param(
        the_byte_bound_holds_at_the_bound_and_refuses_one_more,
        "    if len(encoded) > MAX_GRID_BYTES:",
        "    if len(encoded) >= MAX_GRID_BYTES:",
        id="bound-write_off_by_one",
    ),
    pytest.param(
        the_byte_bound_holds_at_the_bound_and_refuses_one_more,
        "    if len(encoded) > MAX_GRID_BYTES:",
        "    if False:",
        id="bound-write_unbounded",
    ),
    pytest.param(
        the_byte_bound_holds_at_the_bound_and_refuses_one_more,
        "MAX_GRID_BYTES: Final = 65_536\n",
        "MAX_GRID_BYTES: Final = 65_537\n",
        id="bound-constant",
    ),
    pytest.param(
        strict_json_and_exact_keys_are_required,
        "    if type(value) is not dict or set(value) != _GRID_KEYS:",
        "    if type(value) is not dict:",
        id="json-any_grid_keys",
    ),
    pytest.param(
        strict_json_and_exact_keys_are_required,
        "    if type(axes) is not list:",
        "    if axes is None:",
        id="json-any_axes_type",
    ),
    pytest.param(
        strict_json_and_exact_keys_are_required,
        "    if type(ids) is not list or any(type(item) is not str for item in ids):",
        "    if type(ids) is not list:",
        id="json-any_id_type",
    ),
    pytest.param(
        strict_json_and_exact_keys_are_required,
        "    if type(item) is not dict or set(item) != _AXIS_KEYS:",
        "    if type(item) is not dict:",
        id="json-any_axis_keys",
    ),
    pytest.param(
        strict_json_and_exact_keys_are_required,
        "    if type(name) is not str:\n",
        "    if name is None:\n",
        id="json-any_name_type",
    ),
    pytest.param(
        strict_json_and_exact_keys_are_required,
        "    if type(text) is not str:",
        "    if text is None:",
        id="json-any_value_type",
    ),
    pytest.param(
        strict_json_and_exact_keys_are_required,
        "    if _DECIMAL_TEXT.fullmatch(text) is None:",
        "    if False:",
        id="json-any_spelling",
    ),
    pytest.param(
        strict_json_and_exact_keys_are_required,
        r'_DECIMAL_TEXT: Final = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")',
        r'_DECIMAL_TEXT: Final = re.compile(r"[-+]?[0-9]+(?:\.[0-9]+)?")',
        id="json-plus_sign",
    ),
    pytest.param(
        strict_json_and_exact_keys_are_required,
        'raise RetuneGridCodecError(f"the bytes are not strict JSON: {error}") from error',
        'raise RetuneGridCodecError(f"the bytes are not strict JSON: {error}") from None',
        id="json-cause_dropped",
    ),
    pytest.param(
        an_axis_or_a_grid_the_producer_refuses_is_refused_and_chained,
        'raise RetuneGridCodecError(f"axis {index} is refused: {error}") from error',
        'raise RetuneGridCodecError(f"axis {index} is refused: {error}") from None',
        id="producer-axis_cause_dropped",
    ),
    pytest.param(
        an_axis_or_a_grid_the_producer_refuses_is_refused_and_chained,
        '        raise RetuneGridCodecError(f"the grid has no canonical form: {error}") from error',
        "        raise",
        id="producer-encoder_error_leaks",
    ),
    pytest.param(
        grid_payload_refuses_a_grid_its_producer_does_not_form,
        "    if rebuilt != grid:",
        "    if False:",
        id="writer-grid_not_compared",
    ),
    pytest.param(
        grid_payload_refuses_a_grid_its_producer_does_not_form,
        "    if type(grid) is not RetuneGrid:",
        "    if grid is None:",
        id="writer-grid_subclass",
    ),
    pytest.param(
        grid_payload_refuses_a_grid_its_producer_does_not_form,
        "        rebuilt = retune_grid(grid.axes, RETUNE_GRID_POLICY)",
        "        rebuilt = retune_grid(grid.axes, RetuneGridPolicy(max_params=5))",
        id="writer-beyond_the_plan",
    ),
    pytest.param(
        the_error_is_one_value_error,
        "class RetuneGridCodecError(ValueError):",
        "class RetuneGridCodecError(RetuneGridError):",
        id="error-producer_class",
    ),
)


# --- text controls: each reads the real source ---------------------------------------------------


def _imports(text: str) -> dict[str, set[str]]:
    """Each imported module of ``text`` and the names taken from it (empty for ``import m``)."""
    found: dict[str, set[str]] = {}
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.setdefault(alias.name, set())
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            found.setdefault(node.module or "", set()).update(alias.name for alias in node.names)
    return found


def imports_only_its_suppliers(text: str) -> None:
    """The slice rule: the stdlib, the five canonical_json names and the grid's own names."""
    imported = _imports(text)
    assert set(imported) == ALLOWED_IMPORTS
    assert imported["trader_domain.canonical_json"] == CANONICAL_NAMES
    assert imported["trader_domain.lab_retune_grid"] == GRID_NAMES
    for name in imported:
        assert not any(word in name for word in FORBIDDEN_IMPORT_WORDS), name


def exact_and_pure(text: str) -> None:
    """No float literal, no true division, no clock, no randomness, no file or OS access."""
    for node in ast.walk(ast.parse(text)):
        assert not (isinstance(node, ast.Constant) and type(node.value) is float), node.lineno
        assert not isinstance(node, ast.Div)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"open", "eval", "exec", "__import__", "float"}
    assert IMPURE_MODULES.isdisjoint(_imports(text))


def docstring_records_the_decisions(text: str) -> None:
    """No format tag, the ids bound, both sides authenticated and bounded, the errors, no
    authority."""
    doc = ast.get_docstring(ast.parse(text))
    assert doc is not None
    flat = " ".join(doc.split())
    assert "There is no format tag" in flat
    assert "The derived ids bind the whole grid (AGENTS.md lesson 31)." in flat
    assert "The writer authenticates the grid by its own producer." in flat
    assert (
        "The reader takes the caller's policy (a study passes its design's bounds) and refuses "
        "one that is wider than the plan's bound" in flat
    )
    assert "``MAX_GRID_BYTES`` bounds both sides" in flat
    assert "checked BEFORE parsing" in flat
    assert "so a hand-built candidate cannot borrow another's id" in flat
    assert "chained to its cause" in flat
    assert "A wrong argument type is a ``TypeError``" in flat
    assert "it is not evidence that a job ran" in flat


TEXT_CONTROLS: Final[tuple[TextControl, ...]] = (
    imports_only_its_suppliers,
    exact_and_pure,
    docstring_records_the_decisions,
)

_CANONICAL_TAIL: Final = "    loads_strict,\n)\n"

TEXT_MUTANTS: Final = (
    pytest.param(
        imports_only_its_suppliers,
        _CANONICAL_TAIL,
        _CANONICAL_TAIL + "from trader_domain import lab_stats\n",
        id="imports-p12_kernel",
    ),
    pytest.param(
        imports_only_its_suppliers,
        _CANONICAL_TAIL,
        "    crockford_base32,\n" + _CANONICAL_TAIL,
        id="imports-another_canonical_name",
    ),
    pytest.param(
        exact_and_pure,
        "MAX_GRID_BYTES: Final = 65_536\n",
        "MAX_GRID_BYTES: Final = 65_536.0\n",
        id="pure-float_constant",
    ),
    pytest.param(
        exact_and_pure,
        "_PAIR_SIZE: Final = 2\n",
        "_PAIR_SIZE: Final = int(4 / 2)\n",
        id="pure-true_division",
    ),
    pytest.param(
        exact_and_pure,
        "import re\n",
        "import random\nimport re\n",
        id="pure-randomness",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "There is no format tag",
        "There is a format tag",
        id="doc-format_tag",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "The derived ids bind the whole grid",
        "The axes alone bind the grid",
        id="doc-ids",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "The writer authenticates the grid by its own producer.",
        "The writer trusts the grid it is given.",
        id="doc-writer",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "The reader takes the caller's policy",
        "The reader trusts the caller's policy",
        id="doc-reader_policy",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "so a hand-built candidate cannot borrow another's",
        "so a hand-built candidate may borrow another's",
        id="doc-candidate",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "it is not evidence",
        "it is evidence",
        id="doc-authority",
    ),
)


# --- the tests ----------------------------------------------------------------------------------


def _control_id(control: object) -> str:
    return str(getattr(control, "__name__", control))


def test_the_fixture_is_what_the_controls_assume() -> None:
    assert tuple(candidate.candidate_id for candidate in PIN_GRID.candidates) == PIN_IDS
    assert tuple(_independent_id(params) for params in PIN_PARAMS_JSON) == PIN_IDS
    assert tuple(_sha(params.encode("ascii")) for params in PIN_PARAMS_JSON) == PIN_PARAMS_SHA
    assert [candidate.offsets for candidate in PIN_GRID.candidates] == [
        (-1, -1),
        (-1, 0),
        (-1, 1),
        (0, -1),
        (0, 0),
        (0, 1),
    ]
    assert _data(_payload(PIN_GRID)) == PIN_DATA
    assert _sha(PIN_DATA) == PIN_SHA
    assert [axis.name for axis in FULL_GRID.axes] == ["a", "b", "c", "d"]
    assert len(FULL_GRID.candidates) == 81
    assert len(K_GRID.candidates) == 3
    assert K_DATA.count(b'"current":"1.5","lower":"1","name":"k","step":"0.5","upper":"2"') == 1
    assert len(AT_DATA) == BOUND
    assert len(OVER_DATA) == BOUND + 1
    assert len(AT_GRID.candidates) == len(OVER_GRID.candidates) == 3
    assert len({PIN_SHA, FULL_SHA, K_SHA}) == 3


@pytest.mark.parametrize("control", MODULE_CONTROLS, ids=_control_id)
def test_the_control_holds_on_the_real_module(control: ModuleControl) -> None:
    control(lab_retune_grid_codec)


@pytest.mark.parametrize("control", TEXT_CONTROLS, ids=_control_id)
def test_the_text_control_holds_on_the_real_source(control: TextControl) -> None:
    control(_source())


@pytest.mark.parametrize(("control", "anchor", "replacement"), MODULE_MUTANTS)
def test_the_control_kills_its_mutant(
    monkeypatch: pytest.MonkeyPatch, control: ModuleControl, anchor: str, replacement: str
) -> None:
    control(lab_retune_grid_codec)
    mutant = _mutant(monkeypatch, anchor, replacement)
    with pytest.raises(AssertionError):
        control(mutant)


@pytest.mark.parametrize(("control", "anchor", "replacement"), TEXT_MUTANTS)
def test_the_text_control_kills_its_mutant(
    control: TextControl, anchor: str, replacement: str
) -> None:
    control(_source())
    mutated = _replace_once(_source(), anchor, replacement)
    with pytest.raises(AssertionError):
        control(mutated)


def test_every_control_has_a_mutant() -> None:
    assert {row.values[0] for row in MODULE_MUTANTS} == set(MODULE_CONTROLS)
    assert {row.values[0] for row in TEXT_MUTANTS} == set(TEXT_CONTROLS)


_UNCHANGED_LINE: Final = "MAX_GRID_BYTES: Final = 65_536\n"


def test_an_unchanged_copy_passes_every_control(monkeypatch: pytest.MonkeyPatch) -> None:
    # The executed copy behaves as the real module, so a kill above is the replacement's doing.
    copy = _mutant(monkeypatch, _UNCHANGED_LINE, _UNCHANGED_LINE)
    assert copy is not lab_retune_grid_codec
    assert copy.RetuneGridCodecError is not lab_retune_grid_codec.RetuneGridCodecError
    for control in MODULE_CONTROLS:
        control(copy)


def test_a_missing_or_repeated_anchor_is_never_a_kill(monkeypatch: pytest.MonkeyPatch) -> None:
    assert SOURCE.name == "lab_retune_grid_codec.py"
    assert SOURCE.is_file()
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "no such text in the module", "x")
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "RetuneGridCodecError", "x")


def test_a_refusal_of_one_module_is_not_the_refusal_of_its_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Each copy has its own error class, so a control cannot pass on another module's refusal.
    copy = _mutant(monkeypatch, _UNCHANGED_LINE, _UNCHANGED_LINE)
    refused = _decode(lab_retune_grid_codec, PIN_DATA, sha=FULL_SHA)
    assert refused == _codec(lab_retune_grid_codec, WRONG_REFERENCE)
    assert refused != _codec(copy, WRONG_REFERENCE)
