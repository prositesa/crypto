"""One canonical JSON encoder for the early brain and the risk engine (merge of 2026-10-16).

The early brain (brain plan task B1) and Phase 4 (task R2) each wrote a canonical JSON encoder. The
merge keeps ``trader_domain.canonical_json`` as the only one: ``risk_records`` writes its canonical
text and its content hashes with it, and ``risk_intent`` takes the intent id from its
``content_id`` (GL 4.1 single definition). This file proves that the byte form did not move for
either side: every golden of the risk side and of the brain side is written byte for byte by
``risk_records.canonical_json`` AND by ``canonical_json.canonical_bytes``, and no module of
``trader_domain`` other than ``canonical_json`` writes JSON for a hash or a Crockford id. The two
values the one encoder refuses and the Phase 4 encoder still hashed (a lone surrogate, nesting
deeper than ``MAX_NESTING``) are pinned as refusals on the risk path, so the change of behaviour is
a decision, not an accident.

The goldens are the ones the two sides pinned (imported where they are constants, typed in again
where they were literals inside a test), never computed by the code under test.
"""

import ast
import hashlib
from decimal import Decimal
from pathlib import Path
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.brain.test_ids import (
    BOUNDARY_MS,
    CYCLE,
    CYCLE_OBJECT,
    DECISION,
    DECISION_OBJECT,
    EPISODE,
    EPISODE_OBJECT,
    LABEL_OBJECT,
    LABEL_OF_PREDICTION,
    MIXED,
    MIXED_BYTES,
    MODEL,
    PREDICTION,
    PREDICTION_OBJECT,
    REQUEST_FORECAST,
    REQUEST_OBJECT,
    SYMBOL,
)
from tests.unit.risk.support import make_intent
from tests.unit.risk.test_intent_schema import GOLDEN_ID, GOLDEN_KEY_TEXT
from trader_domain.canonical_json import (
    MAX_NESTING,
    CanonicalJsonError,
    canonical_bytes,
    canonical_sha256,
    content_id,
)
from trader_domain.risk_intent import INTENT_ID_VERSION, IntentKey, trade_intent_id
from trader_domain.risk_records import canonical_json, content_hash, plain

D = Decimal
DOMAIN: Final = PROJECT_ROOT / "src" / "trader_domain"
ENCODER: Final = "canonical_json.py"

# --- the risk side's goldens (tests/unit/risk/test_records.py, typed in again) -------------------
RISK_GOLDENS: Final = (
    pytest.param(
        {"b": 1, "a": {"d": [True, None], "c": "x"}},
        '{"a":{"c":"x","d":[true,null]},"b":1}',
        id="sorted-no-white-space",
    ),
    pytest.param({"symbol": "币安USDT"}, '{"symbol":"\\u5e01\\u5b89USDT"}', id="ascii-escapes"),
    pytest.param({"x": D("0.10")}, '{"x":"0.1"}', id="decimal-0.10"),
    pytest.param({"x": D("1E+2")}, '{"x":"100"}', id="decimal-1E+2"),
    pytest.param({"x": D("-0")}, '{"x":"0"}', id="decimal-minus-0"),
    pytest.param({"x": D("0.000")}, '{"x":"0"}', id="decimal-0.000"),
    pytest.param({"x": D("-12.500")}, '{"x":"-12.5"}', id="decimal-minus-12.500"),
    pytest.param({"x": D("1E-8")}, '{"x":"0.00000001"}', id="decimal-1E-8"),
    pytest.param({"b": [1, D("2.0")], "a": "z"}, '{"a":"z","b":[1,"2"]}', id="content-hash"),
)

# --- the brain side's goldens (tests/unit/brain/test_ids.py, imported) ---------------------------
BRAIN_GOLDENS: Final = (
    pytest.param(MIXED, MIXED_BYTES, id="mixed-value"),
    pytest.param(
        {"b": 1, "a": {"d": [1, 2], "c": "x y"}}, b'{"a":{"c":"x y","d":[1,2]},"b":1}', id="simple"
    ),
    pytest.param({"boundary_exch_ms": BOUNDARY_MS, "v": 1}, CYCLE_OBJECT, id="cycle-object"),
    pytest.param({"cycle_id": CYCLE, "symbol": SYMBOL, "v": 1}, EPISODE_OBJECT, id="episode"),
    pytest.param({"episode_id": EPISODE, "v": 1}, DECISION_OBJECT, id="decision-object"),
    pytest.param(
        {
            "cycle_id": CYCLE,
            "model_id": MODEL,
            "provider": "claude_cli",
            "role": "FORECASTER",
            "symbol": SYMBOL,
            "v": 1,
        },
        PREDICTION_OBJECT,
        id="prediction-object",
    ),
    pytest.param(
        {"horizon_s": 3600, "subject_id": PREDICTION, "target_version": 1, "v": 1},
        LABEL_OBJECT,
        id="label-object",
    ),
    pytest.param(
        {
            "attempt": 0,
            "provider": "claude_cli",
            "role": "FORECASTER",
            "round": 0,
            "scope_id": CYCLE,
            "v": 1,
        },
        REQUEST_OBJECT,
        id="request-object",
    ),
)
BRAIN_IDS: Final = (
    pytest.param("cyc_", {"boundary_exch_ms": BOUNDARY_MS, "v": 1}, CYCLE, id="cycle"),
    pytest.param("epi_", {"cycle_id": CYCLE, "symbol": SYMBOL, "v": 1}, EPISODE, id="episode"),
    pytest.param("dec_", {"episode_id": EPISODE, "v": 1}, DECISION, id="decision"),
    pytest.param(
        "lbl_",
        {"horizon_s": 3600, "subject_id": PREDICTION, "target_version": 1, "v": 1},
        LABEL_OF_PREDICTION,
        id="label",
    ),
    pytest.param(
        "req_",
        {
            "attempt": 0,
            "provider": "claude_cli",
            "role": "FORECASTER",
            "round": 0,
            "scope_id": CYCLE,
            "v": 1,
        },
        REQUEST_FORECAST,
        id="request",
    ),
)


@pytest.mark.parametrize(("value", "text"), RISK_GOLDENS)
def test_every_risk_golden_is_the_bytes_of_the_one_encoder(value: object, text: str) -> None:
    assert canonical_json(value) == text
    assert canonical_bytes(plain(value)) == text.encode("ascii")
    assert canonical_bytes(value) == text.encode("ascii")
    expected = hashlib.sha256(text.encode("ascii")).hexdigest()
    assert content_hash(value) == expected
    assert canonical_sha256(plain(value)) == expected


@pytest.mark.parametrize(("value", "expected"), BRAIN_GOLDENS)
def test_every_brain_golden_is_the_bytes_of_the_risk_encoder(
    value: object, expected: bytes
) -> None:
    assert canonical_bytes(value) == expected
    assert canonical_json(value).encode("ascii") == expected
    assert content_hash(value) == hashlib.sha256(expected).hexdigest()


@pytest.mark.parametrize(("prefix", "value", "golden"), BRAIN_IDS)
def test_the_brain_golden_ids_come_from_the_shared_id_formula(
    prefix: str, value: object, golden: str
) -> None:
    assert content_id(prefix, value) == golden


def test_the_golden_intent_id_is_the_shared_id_formula_over_the_golden_key_text() -> None:
    intent = make_intent()
    fields = {
        "v": INTENT_ID_VERSION,
        **{name: getattr(intent, name) for name in IntentKey.model_fields},
    }
    assert canonical_json(fields) == GOLDEN_KEY_TEXT
    assert canonical_bytes(fields) == GOLDEN_KEY_TEXT.encode("ascii")
    assert content_id("ti_", fields) == GOLDEN_ID
    assert trade_intent_id(intent.intent_key) == GOLDEN_ID


# --- what the one encoder refuses on the risk path (merge of 2026-10-16) ------------------------


def _nested(depth: int) -> object:
    value: object = 1
    for _ in range(depth):
        value = [value]
    return value


def test_the_risk_path_hashes_a_value_nested_max_nesting_deep() -> None:
    text = "[" * MAX_NESTING + "1" + "]" * MAX_NESTING
    assert MAX_NESTING == 32
    assert canonical_json(_nested(MAX_NESTING)) == text
    assert content_hash(_nested(MAX_NESTING)) == hashlib.sha256(text.encode("ascii")).hexdigest()


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(_nested(MAX_NESTING + 1), id="list-33-deep"),
        pytest.param({"a": _nested(MAX_NESTING)}, id="object-33-deep"),
        pytest.param({"a": "\udc80"}, id="lone-surrogate-value"),
        pytest.param({"\ud800": 1}, id="lone-surrogate-key"),
        pytest.param(("\ud800x",), id="lone-surrogate-in-a-tuple"),
    ],
)
def test_the_risk_path_refuses_what_the_one_encoder_refuses(value: object) -> None:
    # The Phase 4 encoder (json.dumps, ensure_ascii) hashed these; the one encoder fails closed.
    with pytest.raises(CanonicalJsonError):
        content_hash(value)
    with pytest.raises(CanonicalJsonError):
        canonical_json(value)


# --- no second encoder ---------------------------------------------------------------------------


def _calls(tree: ast.AST) -> list[ast.Call]:
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call)]


def _is_json_dump(call: ast.Call) -> bool:
    func = call.func
    return (
        isinstance(func, ast.Attribute)
        and func.attr in {"dumps", "dump"}
        and isinstance(func.value, ast.Name)
        and func.value.id == "json"
    )


def _sorts_keys(call: ast.Call) -> bool:
    return any(
        keyword.arg == "sort_keys"
        and not (isinstance(keyword.value, ast.Constant) and keyword.value.value is False)
        for keyword in call.keywords
    )


def _domain_trees() -> list[tuple[Path, ast.Module]]:
    paths = sorted(DOMAIN.glob("*.py"))
    assert paths
    return [(path, ast.parse(path.read_text(encoding="utf-8"), str(path))) for path in paths]


def test_only_the_encoder_writes_sorted_json_or_a_crockford_id() -> None:
    findings: list[str] = []
    for path, tree in _domain_trees():
        if path.name == ENCODER:
            continue
        findings += [
            f"{path.name}:{call.lineno} json.dumps(sort_keys=...)"
            for call in _calls(tree)
            if _is_json_dump(call) and _sorts_keys(call)
        ]
        findings += [
            f"{path.name}:{node.lineno} def {node.name}"
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and "crockford" in node.name.lower()
        ]
    assert findings == []


def test_no_risk_module_writes_json_itself() -> None:
    findings = [
        f"{path.name}:{call.lineno}"
        for path, tree in _domain_trees()
        if path.name.startswith("risk_")
        for call in _calls(tree)
        if _is_json_dump(call)
    ]
    assert findings == []


@pytest.mark.parametrize(
    ("module", "names"),
    [
        ("risk_records.py", {"canonical_bytes", "canonical_sha256"}),
        ("risk_intent.py", {"content_id"}),
    ],
)
def test_the_risk_modules_import_the_one_encoder(module: str, names: set[str]) -> None:
    tree = ast.parse((DOMAIN / module).read_text(encoding="utf-8"))
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "trader_domain.canonical_json"
        for alias in node.names
    }
    assert names <= imported
