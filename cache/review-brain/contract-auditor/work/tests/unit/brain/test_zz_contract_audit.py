"""Contract-audit probes (review copy only; never in the real tree).

Each test PASSES when the suspected defect is PRESENT, so a green run is the reproduction.
"""

import json
from decimal import Decimal
from fractions import Fraction

import pytest
from pydantic import ValidationError

from tests.unit.brain.discussion_builders import (
    CLIM,
    PACK_REF,
    SUBJECT,
    SYMBOL,
    W_CLIM,
    forecast,
    full_quorum,
    probs,
)
from tests.unit.brain.score_builders import T0, brain
from tests.unit.config.test_registry import _build_fails, _int_key
from trader.config.vocab import KeyClass
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ensemble import decide_quorum, pool, weights_of
from trader_domain.brain_pack import SymbolFacts
from trader_domain.brain_records import ChainError, read_entry
from trader_domain.brain_weights import weight_snapshot
from trader_domain.brain_wire import LINK_VERBS_TO_CORE, FrameError, decode_frame
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict

LOCAL = ProviderId.OLLAMA
CLAUDE = ProviderId.CLAUDE_CLI


def _frame(payload: bytes) -> bytes:
    return len(payload).to_bytes(4, "big") + payload


# --- A: decode_frame / read_entry leak CanonicalJsonError instead of FrameError / ChainError ----
def test_A1_decode_frame_lone_surrogate_escapes_frame_error() -> None:
    payload = (
        b'{"body":{"cli_version":"2.1.292","provider_id":"claude_cli",'
        b'"start_nonce":"\\ud800","tree_sha256":"' + b"0" * 64 + b'"},"v":1,"verb":"hello"}'
    )
    tree = loads_strict(payload)  # the strict reader accepts the escape
    assert isinstance(tree, dict)
    with pytest.raises(Exception) as caught:
        decode_frame(_frame(payload), accept=LINK_VERBS_TO_CORE)
    print("A1 raised:", type(caught.value).__name__, caught.value)
    assert isinstance(caught.value, CanonicalJsonError)
    assert not isinstance(caught.value, FrameError)


def test_A2_read_entry_lone_surrogate_escapes_chain_error() -> None:
    line = (
        b'{"prev_hash":"' + b"0" * 64 + b'","record":{"at_utc_ns":1,"cycle_id":"\\ud800",'
        b'"kind":"CYCLE_ABORTED","reason":"CRASH","v":1},"record_hash":"' + b"0" * 64 + b'"}'
    )
    with pytest.raises(Exception) as caught:
        read_entry(line, position=7)
    print("A2 raised:", type(caught.value).__name__, caught.value)
    assert isinstance(caught.value, CanonicalJsonError)
    assert not isinstance(caught.value, ChainError)


# --- B: the pool re-caps the local model that brain_weights released ---------------------------
def test_B_pool_recaps_a_released_local_model() -> None:
    free = weight_snapshot(
        [brain(LOCAL, "0.1", "300", sd="0.01"), brain(CLAUDE, "0", "300")],
        previous=None,
        w_clim=Decimal("0.25"),
        as_of_ms=T0,
    )
    released = free.weight_of(LOCAL)
    assert released > Decimal("0.4")
    result = pool(
        [forecast(LOCAL, probs(6, 2, 2)), forecast(CLAUDE, probs(2, 2, 6))],
        weights_of(free),
        CLIM,
        W_CLIM,
        subject=SUBJECT,
    )
    shares = {member.provider: member.weight for member in result.members}
    print("B snapshot local:", released, "pool local share:", shares[LOCAL])
    assert shares[LOCAL] == Fraction(3, 20)


# --- C: plan signatures pool(forecasts, weights, clim, w_clim) and decide_quorum(answers) ------
def test_C1_pool_with_the_plan_signature_fails() -> None:
    with pytest.raises(TypeError) as caught:
        pool([forecast(CLAUDE, probs(6, 2, 2))], {CLAUDE: Decimal(1)}, CLIM, W_CLIM)  # type: ignore[call-arg]
    print("C1:", caught.value)


def test_C2_decide_quorum_with_the_plan_signature_fails() -> None:
    with pytest.raises(TypeError) as caught:
        decide_quorum(full_quorum())  # type: ignore[call-arg]
    print("C2:", caught.value, PACK_REF, SYMBOL)


# --- D: SymbolFacts field names differ from the plan text ---------------------------------------
def test_D_symbol_facts_names_differ_from_plan() -> None:
    names = set(SymbolFacts.model_fields)
    print("D fields:", sorted(names))
    plan = {"session_state", "dq_verdict", "dq_reasons", "funding_rate", "next_funding_ms", "spread_bps", "index"}
    assert not plan & names


# --- E: P4's class-A seed test (main tree test_registry.py:259-261, before its own move) ------
def test_E_p4_seed_test_on_promo_fails_under_b0() -> None:
    error = _build_fails(_int_key("promo.test", cls=KeyClass.A))
    print("E:", error)
    assert "no seed value" not in str(error)
    assert "differs from the namespace row" in str(error)


# --- F: canonical_json vs the main tree's P4 risk_records.canonical_json ----------------------
def _p4_plain(value: object) -> object:
    """Copied from C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_records.py:76-110 (read-only)."""
    from enum import Enum

    from pydantic import BaseModel

    from trader_domain.contract_family import decimal_text

    if isinstance(value, Enum):
        return _p4_plain(value.value)
    if value is None or isinstance(value, bool | str | int):
        return value
    if isinstance(value, float):
        raise TypeError("a float is never hashed (GLOSSARY 0.5)")
    if isinstance(value, Decimal):
        return decimal_text(value)
    if isinstance(value, BaseModel):
        return _p4_plain(value.model_dump())
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if not isinstance(key, str) or isinstance(key, Enum):
                raise TypeError("a JSON object key must be a plain string")
            result[key] = _p4_plain(item)
        return result
    if isinstance(value, list | tuple):
        return [_p4_plain(item) for item in value]
    raise TypeError(f"{type(value).__name__} has no canonical JSON form")


def _p4(value: object) -> str:
    try:
        return json.dumps(
            _p4_plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        )
    except Exception as exc:  # noqa: BLE001
        return f"REFUSED {type(exc).__name__}"


def _b1(value: object) -> str:
    try:
        return canonical_bytes(value).decode("ascii")
    except Exception as exc:  # noqa: BLE001
        return f"REFUSED {type(exc).__name__}"


def test_F_two_canonical_encoders_differ_on_edges() -> None:
    cases = {
        "same subset": {"b": Decimal("1.50"), "a": [1, True, None, "x\u00e9"]},
        "StrEnum key": {ProviderId.CLAUDE_CLI: 1},
        "float": {"a": 0.5},
        "lone surrogate": {"a": "\ud800"},
        "Decimal 1E+31": {"a": Decimal("1E+31")},
    }
    rows = {name: (_b1(value), _p4(value)) for name, value in cases.items()}
    for name, (b1, p4) in rows.items():
        print(f"F {name}: B1={b1!r} P4={p4!r}")
    assert rows["same subset"][0] == rows["same subset"][1]
    assert rows["StrEnum key"][0] != rows["StrEnum key"][1]
    assert rows["lone surrogate"][0] != rows["lone surrogate"][1]
    assert rows["Decimal 1E+31"][0] != rows["Decimal 1E+31"][1]
    _ = ValidationError


# --- G: parse_output never raises on lone-surrogate escapes in any string leaf ----------------
def _string_paths(node: object, prefix: str = "") -> list[str]:
    paths: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            paths += _string_paths(value, f"{prefix}{key}.")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            paths += _string_paths(value, f"{prefix}{index}.")
    elif isinstance(node, str):
        paths.append(prefix[:-1])
    return paths


def test_G_parse_output_survives_lone_surrogates() -> None:
    from tests.unit.brain.pack_builders import (
        ADVISOR,
        DECISION,
        FORECAST,
        call_request,
        changed,
        evidence_pack,
        text,
        valid_answer,
    )
    from trader_domain.brain_outputs import Abstain, Parsed, SchemaMode, parse_output

    pack = evidence_pack()
    seen: dict[str, int] = {}
    for schema in (FORECAST, ADVISOR, DECISION):
        answer = valid_answer(pack, schema)
        request = call_request(pack, schema)
        for path in _string_paths(answer):
            for mode in (SchemaMode.NATIVE, SchemaMode.EXTRACT):
                raw = text(changed(answer, path, "a\ud800b"))
                result = parse_output(raw, schema, request, pack, mode=mode)
                assert isinstance(result, Parsed | Abstain)
                key = type(result).__name__ + ("" if isinstance(result, Parsed) else ":" + result.reason.value)
                seen[key] = seen.get(key, 0) + 1
    print("G outcomes:", seen)
