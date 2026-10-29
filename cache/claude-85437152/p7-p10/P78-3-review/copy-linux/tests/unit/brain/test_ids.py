"""Canonical JSON and the brain's deterministic ids (brain plan task B1).

Every golden below is typed in (never read back from the code) and is checked a second time
against an independent oracle: the SHA-256 of hand-written canonical bytes, encoded with the
standard library's RFC 4648 base32 and mapped letter for letter onto the Crockford alphabet. A
changed formula, a changed hash input, a uuid or a random value in an id (mutation M81), an
unsorted key, a non-ASCII byte or an accepted float fails here.
"""

import ast
import base64
import hashlib
import inspect
import re
import subprocess
import sys
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from enum import Enum, IntEnum
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

import pytest

import trader_domain
from tests.conftest import PROJECT_ROOT
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import (
    ACCOUNT_ID_PATTERN,
    CYCLE_ID_PATTERN,
    DECISION_ID_PATTERN,
    EPISODE_ID_PATTERN,
    LABEL_ID_PATTERN,
    PACK_REF_PATTERN,
    PREDICTION_ID_PATTERN,
    REQUEST_ID_PATTERN,
    SIGNIN_SESSION_ID_PATTERN,
    cycle_id_of,
    decision_id_of,
    episode_id_of,
    label_id_of,
    pack_ref_of,
    prediction_id_of,
    request_id_of,
)
from trader_domain.canonical_json import (
    CROCKFORD_ALPHABET,
    MAX_NESTING,
    CanonicalJsonError,
    canonical_bytes,
    canonical_sha256,
    content_id,
    crockford_base32,
    loads_strict,
    nesting_depth,
)

_RFC4648: Final = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
_CROCKFORD: Final = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_TO_CROCKFORD: Final = str.maketrans(_RFC4648, _CROCKFORD)

# A 15-minute boundary: 2026-10-14 18:00:00 UTC in exchange milliseconds.
BOUNDARY_MS: Final = 1_792_000_800_000
MODEL: Final = "claude-sonnet-4-5"
SYMBOL: Final = "BTCUSDT"

# Golden ids (typed in from the first run of the formula; the oracle re-derives each one).
CYCLE: Final = "cyc_FKMEK42F3KGJT9RWC5GW9T5YKC"
EPISODE: Final = "epi_H8VRBKF5JR2QNYK66EA7K6PJ5P"
DECISION: Final = "dec_T0N4VA5DTE7D24TMH8F032NM30"
PREDICTION: Final = "prd_SS7PCGE464EQEGR0GPCYJWJS7T"
LABEL_OF_PREDICTION: Final = "lbl_ZNR2S8VWT5ANQCAVJRDV5FM7BE"
LABEL_OF_DECISION: Final = "lbl_XZGFJ8QK0TKQ97WFV0KZ5XH7FS"
REQUEST_FORECAST: Final = "req_377HSCQFRBTABCTFQJX6FS2XXT"
REQUEST_CRITIQUE_REPAIR: Final = "req_N868A8B53CMY76ZHD746SSAZ5F"

# The canonical objects behind the goldens, written by hand (sorted keys, no white space).
CYCLE_OBJECT: Final = b'{"boundary_exch_ms":1792000800000,"v":1}'
EPISODE_OBJECT: Final = b'{"cycle_id":"' + CYCLE.encode() + b'","symbol":"BTCUSDT","v":1}'
DECISION_OBJECT: Final = b'{"episode_id":"' + EPISODE.encode() + b'","v":1}'
PREDICTION_OBJECT: Final = (
    b'{"cycle_id":"'
    + CYCLE.encode()
    + b'","model_id":"claude-sonnet-4-5","provider":"claude_cli","role":"FORECASTER",'
    + b'"symbol":"BTCUSDT","v":1}'
)
LABEL_OBJECT: Final = (
    b'{"horizon_s":3600,"subject_id":"' + PREDICTION.encode() + b'","target_version":1,"v":1}'
)
REQUEST_OBJECT: Final = (
    b'{"attempt":0,"provider":"claude_cli","role":"FORECASTER","round":0,"scope_id":"'
    + CYCLE.encode()
    + b'","v":1}'
)

# A mixed value: nested keys out of order, Decimal spellings, non-ASCII text (an astral
# character too), enum members, a tuple, null, booleans, a negative integer and the characters
# JSON must escape. Built with chr() so that no escape sequence of this file is in doubt.
_TEXT: Final = '"' + chr(0x5C) + chr(10) + chr(9) + chr(1) + "/"
MIXED: Final = {
    "z": [
        Decimal("1.50"),
        Decimal("-0.000"),
        Decimal("1E+2"),
        Decimal("0.00012300"),
        Decimal("-12.5"),
    ],
    "a": {
        chr(0xE9): chr(0x3A9) + chr(0x20AC) + chr(0x1F600),
        "b": None,
        "c": True,
        "d": -7,
        "f": False,
    },
    "m": (Role.BULL, ProviderId.AGY_CLI),
    "q": _TEXT,
}
MIXED_BYTES: Final = (
    rb'{"a":{"b":null,"c":true,"d":-7,"f":false,"\u00e9":"\u03a9\u20ac\ud83d\ude00"},'
    rb'"m":["BULL","agy_cli"],"q":"\"\\\n\t\u0001/","z":["1.5","0","100","0.000123","-12.5"]}'
)


def oracle_id(prefix: str, canonical: bytes) -> str:
    """GLOSSARY 2.13 rebuilt from the standard library: no code of the unit under test."""
    digest = hashlib.sha256(canonical).digest()
    text = base64.b32encode(digest).decode("ascii").rstrip("=")
    return prefix + text.translate(_TO_CROCKFORD)[:26]


# --- canonical bytes ----------------------------------------------------------------------------


def test_the_crockford_alphabet_is_the_ulid_alphabet() -> None:
    assert CROCKFORD_ALPHABET == _CROCKFORD
    assert not set("ILOU") & set(CROCKFORD_ALPHABET)


def test_golden_canonical_bytes_of_a_mixed_value() -> None:
    assert canonical_bytes(MIXED) == MIXED_BYTES
    assert canonical_sha256(MIXED) == hashlib.sha256(MIXED_BYTES).hexdigest()


def test_canonical_bytes_are_ascii_sorted_and_without_white_space() -> None:
    encoded = canonical_bytes({"b": 1, "a": {"d": [1, 2], "c": "x y"}})
    assert encoded == b'{"a":{"c":"x y","d":[1,2]},"b":1}'
    assert encoded.decode("ascii")


def test_equal_values_give_equal_bytes_whatever_the_order_or_the_container() -> None:
    first = {"x": Decimal("2.50"), "y": (1, 2)}
    second = MappingProxyType({"y": [1, 2], "x": Decimal("2.5")})
    assert canonical_bytes(first) == canonical_bytes(second)


@pytest.mark.parametrize(
    ("number", "text"),
    [
        (Decimal("1.50"), b'"1.5"'),
        (Decimal("-0.000"), b'"0"'),
        (Decimal("0E-1000"), b'"0"'),
        (Decimal("1E+2"), b'"100"'),
        (Decimal("0.00012300"), b'"0.000123"'),
        (Decimal("-12.5"), b'"-12.5"'),
        (Decimal("1E+30"), b'"1' + b"0" * 30 + b'"'),
        (Decimal("1E-30"), b'"0.' + b"0" * 29 + b'1"'),
        (
            Decimal("1234567890" * 3 + "." + "1234567891"),
            b'"' + b"1234567890" * 3 + b'.1234567891"',
        ),
    ],
)
def test_a_decimal_is_written_as_its_canonical_text(number: Decimal, text: bytes) -> None:
    assert canonical_bytes(number) == text


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(1.0, id="float one"),
        pytest.param(0.0, id="float zero"),
        pytest.param(-2.5, id="negative float"),
        pytest.param(float("nan"), id="float NaN"),
        pytest.param(float("inf"), id="float infinity"),
        pytest.param([1, 2.5], id="float in a list"),
        pytest.param({"a": {"b": 0.1}}, id="float in a nested object"),
        pytest.param(Decimal("NaN"), id="Decimal NaN"),
        pytest.param(Decimal("sNaN"), id="Decimal signalling NaN"),
        pytest.param(Decimal("Infinity"), id="Decimal infinity"),
        pytest.param(Decimal("-Infinity"), id="Decimal minus infinity"),
        pytest.param(Decimal("1E+31"), id="exponent above 30"),
        pytest.param(Decimal("1E-31"), id="exponent below -30"),
        pytest.param(Decimal("0." + "1" * 41), id="41 digits"),
    ],
)
def test_floats_non_finite_and_out_of_bounds_numbers_are_refused(value: object) -> None:
    with pytest.raises(CanonicalJsonError):
        canonical_bytes(value)


class _Plain(Enum):
    A = "a"


class _Number(IntEnum):
    SEVEN = 7


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(b"bytes", id="bytes"),
        pytest.param({"a", "b"}, id="set"),
        pytest.param(frozenset({1}), id="frozenset"),
        pytest.param(Fraction(1, 3), id="Fraction"),
        pytest.param(complex(1, 2), id="complex"),
        pytest.param(_Plain.A, id="plain Enum member"),
        pytest.param(object(), id="object"),
        pytest.param(date(2026, 10, 15), id="date"),
        pytest.param({1: "integer key"}, id="integer key"),
        pytest.param({(1, 2): "tuple key"}, id="tuple key"),
        pytest.param({"lone": chr(0xD800)}, id="lone surrogate value"),
        pytest.param({chr(0xDC00): "lone surrogate key"}, id="lone surrogate key"),
    ],
)
def test_values_without_a_canonical_form_are_refused(value: object) -> None:
    with pytest.raises(CanonicalJsonError):
        canonical_bytes(value)


def test_enum_members_are_written_as_their_values() -> None:
    value = {Role.BULL: _Number.SEVEN, "p": ProviderId.CLAUDE_CLI}
    assert canonical_bytes(value) == b'{"BULL":7,"p":"claude_cli"}'


def _nested(levels: int) -> object:
    value: object = 0
    for _ in range(levels):
        value = [value]
    return value


def _nested_objects(levels: int) -> object:
    value: object = 0
    for _ in range(levels):
        value = {"a": value}
    return value


@pytest.mark.parametrize("nested", [_nested, _nested_objects], ids=["lists", "objects"])
def test_nesting_is_bounded_when_writing_and_when_reading(nested: Callable[[int], object]) -> None:
    """Review BR-MUT-04 (C5): objects are bounded on writing exactly like lists, so nothing is
    written that ``loads_strict`` would refuse to read back."""
    deepest = canonical_bytes(nested(MAX_NESTING))
    assert nesting_depth(deepest.decode("ascii")) == MAX_NESTING
    assert loads_strict(deepest) == nested(MAX_NESTING)
    with pytest.raises(CanonicalJsonError):
        canonical_bytes(nested(MAX_NESTING + 1))
    too_deep = b"[" * (MAX_NESTING + 1) + b"0" + b"]" * (MAX_NESTING + 1)
    with pytest.raises(CanonicalJsonError):
        loads_strict(too_deep)


def test_brackets_inside_strings_do_not_count_as_nesting() -> None:
    text = '["[[[[", {"a": "}}}\\"[["}, "\\\\"]'
    assert nesting_depth(text) == 2
    assert nesting_depth("") == 0


# --- strict reading -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        b"1.0",
        b"1e5",
        b'{"a":1E-2}',
        b"NaN",
        b"Infinity",
        b"-Infinity",
        b'{"a":[NaN]}',
        b'{"a":1,"a":2}',
        b'{"o":{"k":1,"k":1}}',
        b"\xef\xbb\xbf{}",
        "{}".encode("utf-16"),
        b'{"a":"\xc3\x28"}',
        b"{",
        b"",
        b'{"a":1}x',
        b"[" * 10_000 + b"]" * 10_000,
        b'{"a":' * 10_000 + b"1" + b"}" * 10_000,
        b"1" * 5_000,
    ],
    ids=lambda data: repr(data[:24]),
)
def test_loads_strict_refuses_what_canonical_json_never_holds(data: bytes) -> None:
    with pytest.raises(CanonicalJsonError):
        loads_strict(data)


def test_loads_strict_reads_back_what_canonical_bytes_wrote() -> None:
    parsed = loads_strict(MIXED_BYTES)
    assert canonical_bytes(parsed) == MIXED_BYTES
    assert isinstance(parsed, dict)
    assert parsed["q"] == _TEXT


# --- Crockford base32 and the content id --------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [b"", b"\x00", b"\xff", b"f", b"fo", b"foo", b"foob", b"fooba", b"foobar", bytes(range(64))],
    ids=repr,
)
def test_crockford_base32_is_rfc4648_base32_in_the_crockford_alphabet(data: bytes) -> None:
    expected = base64.b32encode(data).decode("ascii").rstrip("=").translate(_TO_CROCKFORD)
    assert crockford_base32(data) == expected


def test_content_id_is_the_glossary_formula() -> None:
    value = {"v": 1, "symbol": SYMBOL}
    expected = oracle_id("opp_", b'{"symbol":"BTCUSDT","v":1}')
    assert content_id("opp_", value) == expected
    assert len(expected) == len("opp_") + 26


@pytest.mark.parametrize("prefix", ["", "cyc", "CYC_", "1ab_", "toolongpx_", "a b_", "a-b_", "_"])
def test_content_id_refuses_a_malformed_prefix(prefix: str) -> None:
    with pytest.raises(CanonicalJsonError):
        content_id(prefix, {"v": 1})


# --- golden ids ---------------------------------------------------------------------------------


def _golden_cases() -> list[tuple[str, Callable[[], str], str, bytes]]:
    return [
        ("cycle", lambda: cycle_id_of(BOUNDARY_MS), CYCLE, CYCLE_OBJECT),
        ("episode", lambda: episode_id_of(CYCLE, SYMBOL), EPISODE, EPISODE_OBJECT),
        ("decision", lambda: decision_id_of(EPISODE), DECISION, DECISION_OBJECT),
        (
            "prediction",
            lambda: prediction_id_of(CYCLE, SYMBOL, ProviderId.CLAUDE_CLI, MODEL, Role.FORECASTER),
            PREDICTION,
            PREDICTION_OBJECT,
        ),
        ("label", lambda: label_id_of(PREDICTION, 3600, 1), LABEL_OF_PREDICTION, LABEL_OBJECT),
        (
            "request",
            lambda: request_id_of(CYCLE, Role.FORECASTER, ProviderId.CLAUDE_CLI, 0),
            REQUEST_FORECAST,
            REQUEST_OBJECT,
        ),
    ]


@pytest.mark.parametrize(
    ("name", "make", "golden", "canonical"),
    _golden_cases(),
    ids=[case[0] for case in _golden_cases()],
)
def test_golden_ids_equal_the_oracle(
    name: str, make: Callable[[], str], golden: str, canonical: bytes
) -> None:
    prefix = golden[:4]
    assert make() == golden, name
    assert oracle_id(prefix, canonical) == golden, name
    assert make() == make(), name


def test_golden_ids_of_a_decision_label_and_a_repaired_critique() -> None:
    assert label_id_of(DECISION, 14_400, 1) == LABEL_OF_DECISION
    repaired = request_id_of(EPISODE, Role.BULL, ProviderId.AGY_CLI, 1, round_no=2)
    assert repaired == REQUEST_CRITIQUE_REPAIR


def test_pack_ref_is_the_first_16_hex_of_the_digest() -> None:
    digest = hashlib.sha256(b"pack").hexdigest()
    assert digest == "4862f447f2c7f272fa2f4aaf89dadb3b1ac09105bd5864f8d1a0c9452bb0a226"
    assert pack_ref_of(digest) == "pk_4862f447f2c7f272"


def test_every_id_matches_its_pattern() -> None:
    cases = [
        (CYCLE, CYCLE_ID_PATTERN),
        (EPISODE, EPISODE_ID_PATTERN),
        (DECISION, DECISION_ID_PATTERN),
        (PREDICTION, PREDICTION_ID_PATTERN),
        (LABEL_OF_PREDICTION, LABEL_ID_PATTERN),
        (REQUEST_FORECAST, REQUEST_ID_PATTERN),
        ("acc_01JABCDEFGHJKMNPQRSTVWXYZ0", ACCOUNT_ID_PATTERN),
        ("sgn_" + "0" * 26, SIGNIN_SESSION_ID_PATTERN),
        ("pk_4862f447f2c7f272", PACK_REF_PATTERN),
    ]
    for value, pattern in cases:
        assert re.fullmatch(pattern, value), (value, pattern)
    assert not re.fullmatch(CYCLE_ID_PATTERN, "cyc_" + "I" * 26)
    assert not re.fullmatch(CYCLE_ID_PATTERN, EPISODE)


def test_any_changed_input_changes_the_id() -> None:
    base = (CYCLE, SYMBOL, ProviderId.CLAUDE_CLI, MODEL, Role.FORECASTER)
    variants = {
        prediction_id_of(*base),
        prediction_id_of(cycle_id_of(BOUNDARY_MS + 900_000), *base[1:]),
        prediction_id_of(CYCLE, "ETHUSDT", *base[2:]),
        prediction_id_of(CYCLE, SYMBOL, ProviderId.CODEX_CLI, MODEL, Role.FORECASTER),
        prediction_id_of(CYCLE, SYMBOL, ProviderId.CLAUDE_CLI, "claude-opus-4-1", Role.FORECASTER),
        prediction_id_of(CYCLE, SYMBOL, ProviderId.CLAUDE_CLI, MODEL, Role.SCREENER),
    }
    assert len(variants) == 6
    requests = {
        request_id_of(EPISODE, role, ProviderId.AGY_CLI, attempt, round_no=round_no)
        for role in (Role.BULL, Role.BEAR)
        for attempt in (0, 1)
        for round_no in (1, 2)
    }
    requests.add(request_id_of(CYCLE, Role.BULL, ProviderId.AGY_CLI, 0, round_no=1))
    assert len(requests) == 9
    assert label_id_of(PREDICTION, 3600, 1) != label_id_of(PREDICTION, 14_400, 1)
    assert label_id_of(PREDICTION, 3600, 1) != label_id_of(PREDICTION, 3600, 2)


def test_no_account_enters_a_prediction_id() -> None:
    """Brain plan C12: two accounts of one provider are one voter, so the id has no account."""
    parameters = tuple(inspect.signature(prediction_id_of).parameters)
    assert parameters == ("cycle_id", "symbol", "provider", "model_id", "role")


_FLOAT_BOUNDARY: Any = 1.0
_BOOL: Any = True
_BAD_INPUTS: Final[list[tuple[str, Callable[[], str]]]] = [
    ("negative boundary", lambda: cycle_id_of(-1)),
    ("bool boundary", lambda: cycle_id_of(_BOOL)),
    ("boundary above int64", lambda: cycle_id_of(2**63)),
    ("float boundary", lambda: cycle_id_of(_FLOAT_BOUNDARY)),
    ("episode as cycle", lambda: episode_id_of(EPISODE, SYMBOL)),
    ("short cycle", lambda: episode_id_of("cyc_ABC", SYMBOL)),
    ("lower-case symbol", lambda: episode_id_of(CYCLE, "btcusdt")),
    ("empty symbol", lambda: episode_id_of(CYCLE, "")),
    ("symbol with space", lambda: episode_id_of(CYCLE, "BTC USDT")),
    ("cycle as episode", lambda: decision_id_of(CYCLE)),
    (
        "model with space",
        lambda: prediction_id_of(CYCLE, SYMBOL, ProviderId.OLLAMA, "qwen 3", Role.SCREENER),
    ),
    (
        "empty model",
        lambda: prediction_id_of(CYCLE, SYMBOL, ProviderId.OLLAMA, "", Role.SCREENER),
    ),
    (
        "model too long",
        lambda: prediction_id_of(CYCLE, SYMBOL, ProviderId.OLLAMA, "m" * 129, Role.SCREENER),
    ),
    ("episode as label subject", lambda: label_id_of(EPISODE, 3600, 1)),
    ("zero horizon", lambda: label_id_of(PREDICTION, 0, 1)),
    ("zero target version", lambda: label_id_of(PREDICTION, 3600, 0)),
    ("bool horizon", lambda: label_id_of(PREDICTION, _BOOL, 1)),
    ("third attempt", lambda: request_id_of(CYCLE, Role.FINAL, ProviderId.CLAUDE_CLI, 2)),
    ("negative attempt", lambda: request_id_of(CYCLE, Role.FINAL, ProviderId.CLAUDE_CLI, -1)),
    (
        "round 4",
        lambda: request_id_of(EPISODE, Role.FINAL, ProviderId.CLAUDE_CLI, 0, round_no=4),
    ),
    ("decision as scope", lambda: request_id_of(DECISION, Role.FINAL, ProviderId.CLAUDE_CLI, 0)),
    # Review BR-MUT-04 (I8): a request is scoped by a cycle or an episode, nothing else.
    (
        "prediction as scope",
        lambda: request_id_of(PREDICTION, Role.FINAL, ProviderId.CLAUDE_CLI, 0),
    ),
    # Review BR-MUT-04 (I1): an id input is matched in full, so a trailing newline is refused.
    ("cycle with a newline", lambda: episode_id_of(CYCLE + "\n", SYMBOL)),
    ("episode with a newline", lambda: decision_id_of(EPISODE + "\n")),
    ("prediction with a newline", lambda: label_id_of(PREDICTION + "\n", 3600, 1)),
    (
        "scope with a newline",
        lambda: request_id_of(CYCLE + "\n", Role.FORECASTER, ProviderId.CLAUDE_CLI, 0),
    ),
    (
        "model with a newline",
        lambda: prediction_id_of(CYCLE, SYMBOL, ProviderId.OLLAMA, "qwen3\n", Role.SCREENER),
    ),
    ("symbol with a newline", lambda: episode_id_of(CYCLE, SYMBOL + "\n")),
    ("digest with a newline", lambda: pack_ref_of("a" * 64 + "\n")),
    ("upper-case digest", lambda: pack_ref_of("A" * 64)),
    ("short digest", lambda: pack_ref_of("a" * 63)),
]


@pytest.mark.parametrize("make", [case[1] for case in _BAD_INPUTS], ids=[c[0] for c in _BAD_INPUTS])
def test_malformed_inputs_are_refused(make: Callable[[], str]) -> None:
    with pytest.raises(ValueError, match=r"."):
        make()


def test_a_provider_or_role_must_be_an_enum_member() -> None:
    provider_text: Any = "claude_cli"
    role_text: Any = "FINAL"
    with pytest.raises(TypeError):
        prediction_id_of(CYCLE, SYMBOL, provider_text, MODEL, Role.FORECASTER)
    with pytest.raises(TypeError):
        request_id_of(CYCLE, role_text, ProviderId.CLAUDE_CLI, 0)


# --- determinism across processes and hash seeds ------------------------------------------------

_CHILD: Final = """
from decimal import Decimal
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain import brain_ids, brain_wire, canonical_json
cycle = brain_ids.cycle_id_of(1_792_000_800_000)
episode = brain_ids.episode_id_of(cycle, "BTCUSDT")
lines = [
    cycle,
    episode,
    brain_ids.decision_id_of(episode),
    brain_ids.prediction_id_of(cycle, "BTCUSDT", ProviderId.AGY_CLI, "m", Role.FORECASTER),
    brain_ids.request_id_of(episode, Role.RISK, ProviderId.CODEX_CLI, 1, round_no=2),
    canonical_json.canonical_bytes(
        {str(verb): Decimal("1.50") for verb in brain_wire.LINK_VERBS_TO_CORE}
    ).hex(),
    brain_wire.encode_frame(
        brain_wire.LinkFrame(
            brain_wire.LinkVerb.CALL_CANCEL,
            brain_wire.CallCancel(
                request_id=brain_ids.request_id_of(cycle, Role.FINAL, ProviderId.CLAUDE_CLI, 0)
            ),
        )
    ).hex(),
    "hash " + str(hash("brain")),
]
print("\\n".join(lines))
"""


# The child imports the very sources this process imported, whatever is installed.
_SOURCE_ROOT: Final = str(Path(trader_domain.__file__).resolve().parent.parent)


def _child_output(seed: str) -> list[str]:
    done = subprocess.run(
        [sys.executable, "-s", "-P", "-c", _CHILD],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=PROJECT_ROOT,
        env={"PYTHONHASHSEED": seed, "PYTHONPATH": _SOURCE_ROOT},
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.splitlines()


def test_ids_and_bytes_are_equal_in_two_processes_with_different_hash_seeds() -> None:
    zero, other = _child_output("0"), _child_output("12345")
    assert zero[:-1] == other[:-1]
    assert zero[0] == CYCLE
    assert zero[1] == EPISODE
    # The seeds really differed: the same string hashed differently in the two children.
    assert zero[-1] != other[-1]


# --- the "must not" of task B1: no I/O, no clock, no randomness, nothing of trader ---------------

_MODULES: Final = ("canonical_json.py", "brain_ids.py", "brain_wire.py")
_BANNED_MODULES: Final = frozenset(
    {
        "uuid", "random", "secrets", "os", "time", "datetime", "socket", "ssl", "subprocess",
        "pathlib", "io", "shutil", "tempfile", "asyncio", "threading", "logging", "trader",
    }
)  # fmt: skip
_BANNED_CALLS: Final = frozenset({"open", "print", "input", "exec", "eval", "__import__"})


@pytest.mark.parametrize("name", _MODULES)
def test_the_wire_and_id_modules_do_no_io_read_no_clock_and_draw_no_randomness(name: str) -> None:
    path = PROJECT_ROOT / "src" / "trader_domain" / name
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    called: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            called.add(node.func.id)
    assert not imported & _BANNED_MODULES, name
    assert not called & _BANNED_CALLS, name
