"""Artifact-only native-variant matcher for the finite6 first-oracle formatter debt.

The three completed once-only epochs of finite-causal6-v1 hold six raw bundles (BC01..BC06).
Their pinned classifiers rejected three native pytest 9.1.1 renderings of the planned first
oracle, so BC01, BC02 and BC06 kept zero official credit:

* BC01 (rule v1, every fragment): the rewritten ``assert`` text has no literal AssertionError;
* BC02 (rule v2, every fragment): ``Failed: DID NOT RAISE GroundingContractError`` has no
  qualified ``<class '...'>`` repr (pytest 9.1.1 names the class by ``__name__`` only);
* BC06 (rule v3): the message starts ``AssertionError: assert`` where v3 admitted ``assert``.

This module reads those raw files only, each pinned by sha256, reruns nothing and writes at
most one new receipt beside itself. Its repaired verdict is an ARTIFACT-ONLY classification and
never an official kill: the original receipts, terminals and aggregate keep BC01/BC02/BC06 at
zero official credit, and every file read is hashed again after the pass to prove it unchanged.
"""

from __future__ import annotations

import argparse
import ast
import base64
import binascii
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, NoReturn

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

PYTEST_VERSION: Final = "9.1.1"
ASSERT: Final = "ASSERT"
RAISES: Final = "RAISES"
ASSERT_BARE: Final = "ASSERT_BARE"
ASSERT_CLASS_PREFIXED: Final = "ASSERT_CLASS_PREFIXED"
RAISES_SHORT_NAME: Final = "RAISES_SHORT_NAME"
MATCHED: Final = "NATIVE_FIRST_ORACLE_MATCHED"
ARTIFACT_MATCH: Final = "ARTIFACT_ONLY_NATIVE_FIRST_ORACLE_MATCH"
ARTIFACT_UNVERIFIED: Final = "ARTIFACT_ONLY_UNVERIFIED"
OFFICIAL_KILL_CLASSIFICATION: Final = "INTENDED_FIRST_ORACLE_FUNCTIONAL_FAILURE"
LEGACY_V1: Final = "V1_EVERY_FRAGMENT"
LEGACY_V2: Final = "V2_EVERY_FRAGMENT"
LEGACY_V3: Final = "V3_DECLARED_PREFIX"
EXIT_COMPLETE: Final = 0
EXIT_INCOMPLETE: Final = 1
EXIT_REFUSED: Final = 2

# The six finite contracts: family and the line of the planned first oracle.
FINITE_LAYOUT: Final = {
    "BC01": (ASSERT, 154),
    "BC02": (RAISES, 207),
    "BC03": (ASSERT, 337),
    "BC04": (RAISES, 207),
    "BC05": (RAISES, 207),
    "BC06": (ASSERT, 485),
}
OFFICIAL_CREDITED: Final = ("BC03", "BC04", "BC05")
OFFICIAL_ZERO: Final = ("BC01", "BC02", "BC06")
PROHIBITED_CLAIMS: Final = (
    "six official kills",
    "BC01, BC02 or BC06 official credit",
    "all-classified GREEN",
    "baseline65 GREEN",
    "later assertions reached or credited",
    "actual B8/CFE/phase/Clock/provider/financial authority",
)

_PHASES_PER_CASE: Final = 3
_ASSERT_REPR_START: Final = "AssertionError('assert "  # pytest ExceptionInfo._assert_start_repr
_CLASS_PREFIX: Final = "AssertionError: "
_E_MARK: Final = "E   "
_FRAME: Final = re.compile(r"[^:\r\n]+\.py:[0-9]+:(?: in [^\r\n]+)?")
# pytest 9.1.1 _pytest/_code/code.py lines 1018-1020 render at most ONE highlight line below a
# short-style source line: "    " + " " * (start - stripped + 1) + "^" * carets. The stripped
# count includes the line's trailing newline, so a highlight that starts at the first non-blank
# character has EXACTLY four spaces (r2/pytest-caret-probe); a later start has more. Accepted:
# four or more spaces, then one or more carets, nothing else. A caret-less line is refused.
_CARET: Final = re.compile(r" {4,}\^+")
_VERBOSE: Final = re.compile(
    rb"^(tests/[^\r\n]+?) (PASSED|FAILED)(?: \[\s*\d+%\])?\r?$", re.MULTILINE
)
_PLATFORM: Final = re.compile(
    rb"^platform linux -- Python 3\.14\.8, pytest-([0-9.]+), pluggy-[0-9.]+ -- \S+\r?$",
    re.MULTILINE,
)
_RESULT_PREFIX: Final = b"B8_CAUSAL6_RESULT "
_RAISES_HELPER: Final = "refused"
_RAISES_CLASS: Final = "GroundingContractError"
_RAISES_MODULE: Final = "trader_domain.brain_grounding"
_RAISES_WITH: Final = "with pytest.raises(GroundingContractError) as caught:\n    action()\n"
_RAISES_IMPORT: Final = "from trader_domain.brain_grounding import GroundingContractError"
_RAISES_MODULE_PATH: Final = "src/trader_domain/brain_grounding.py"
_LEGACY_V3_RAISES_MESSAGE: Final = "Failed: DID NOT RAISE GroundingContractError"
_LEGACY_V3_RAISES_CLASS: Final = "Failed: DID NOT RAISE"
# host_runner.py v3 lines 79 and 109: its own frame pattern, applied to the whole longrepr.
_LEGACY_V3_FRAME: Final = re.compile(
    r"^([^:\r\n]+\.py):([0-9]+):(?: in ([^\r\n]+))?$", re.MULTILINE
)
_LEGACY_V3_ASSERT_RULES: Final = frozenset(
    {"source_location_fragment", "statement_fragment", "class_fragment"}
)
_LEGACY_V3_RAISES_RULES: Final = _LEGACY_V3_ASSERT_RULES | {"required_message_fragment"}
_BUNDLE: Final = (
    "receipt.json",
    "proof.json",
    "junit.xml",
    "stdout.txt",
    "stderr.txt",
    "start.json",
    "owned-container-cleanup.json",
    "owned-query-stdout.txt",
    "owned-query-stderr.txt",
    "control/case.json",
    "control/run_inner.py",
    "control/source-pins.json",
)
_PHASE_KEYS: Final = frozenset({"longrepr", "nodeid", "outcome", "when"})
_AGGREGATE: Final = (
    "six-once-only-first-oracle-observations-root-v1.json",
    "ca75117559c4e24b10f07113cea4c117cd349a4799e9773b2dd71eacad6157f2",
)
_EVIDENCE_PINS: Final = (
    "evidence-pins-v1.json",
    "2287a95bd3267c9e69eadbec37cf0bb1c70a62585ffac22f6bb48619f0db22c7",
)
_OUTPUT_NAME: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.json")


@dataclass(frozen=True)
class _Epoch:
    directory: str
    peer: str
    peer_sha256: str
    case_ids: tuple[str, ...]
    legacy_rule: str


_EPOCHS: Final = (
    _Epoch(
        "runtime/epoch-1792662809654163700",
        "completed-execution-independent-peer-linux-01a16039-v1.json",
        "829a425cb3a1df8b031a696ddf41fca1d661332f27aebc4ef5210108c603880c",
        ("BC01",),
        LEGACY_V1,
    ),
    _Epoch(
        "continuation-runtime-v2/epoch-1792663879690590200",
        "continuation-v2/completed-execution-independent-peer-linux-01a16039-v2.json",
        "e441f61b475378b95fdf21443e6f9b40cee691aa6b82a8ef6fbf8c9fb2c96713",
        ("BC02",),
        LEGACY_V2,
    ),
    _Epoch(
        "continuation-runtime-v3/epoch-1792664781161521300",
        "continuation-v3/completed-execution-independent-peer-linux-01a16039-v3.json",
        "1fc0725848263912ae592ca95b26294808a7e4b00cb447bae99ec30bc4cab330",
        ("BC03", "BC04", "BC05", "BC06"),
        LEGACY_V3,
    ),
)


class EvidenceError(ValueError):
    """The archive does not match its pins; no input payload is placed in the message."""


class _MismatchError(Exception):
    """A fixed mismatch reason of the pure matcher; never carries input payload."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _refuse() -> NoReturn:
    raise EvidenceError("evidence refused") from None


def _fail(reason: str) -> NoReturn:
    raise _MismatchError(reason)


@dataclass(frozen=True)
class OracleContract:
    """One finite first-oracle contract: where the planned oracle sits in the pinned source."""

    case_id: str
    family: str
    test_path: str
    test_sha256: str
    selected_name: str
    selected_ast_sha256: str
    line: int
    statement: str


@dataclass(frozen=True)
class NativeVerdict:
    """The artifact-only verdict of one raw failure against one finite contract."""

    matched: bool
    reason: str
    variant: str


@dataclass(frozen=True)
class _SourceFacts:
    frame_name: str
    raised_name: str


def sha256_hex(raw: bytes) -> str:
    """The sha256 of raw bytes, as lowercase hex."""
    return hashlib.sha256(raw).hexdigest()


def ast_sha256(node: ast.AST) -> str:
    """The sha256 of an AST dump without positions (the pins of the original contracts)."""
    return sha256_hex(ast.dump(node, include_attributes=False).encode())


def canonical_sha256(value: object) -> str:
    """The sha256 of a JSON value in sorted, compact, UTF-8 form."""
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256_hex(text.encode())


def predicted_assert_variant(message: str) -> str:
    """How pytest 9.1.1 renders a rewritten assert whose AssertionError text is ``message``.

    ``ExceptionInfo.from_exc_info`` strips ``AssertionError: `` only when the repr of the
    exception starts with ``AssertionError('assert ``. CPython quotes the text with double quotes
    when it holds a single quote and no double quote, and then pytest keeps the class prefix.
    Meaningful for messages that start with ``assert `` (the only ones rewriting produces).
    """
    shown = repr(AssertionError(message))
    return ASSERT_BARE if shown.startswith(_ASSERT_REPR_START) else ASSERT_CLASS_PREFIXED


def _single[T](items: list[T], reason: str) -> T:
    if len(items) != 1:
        _fail(reason)
    return items[0]


def _module_function(tree: ast.Module, name: str, reason: str) -> ast.FunctionDef:
    found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    return _single(found, reason)


def _assert_facts(
    contract: OracleContract, text: str, tree: ast.Module, selected: ast.FunctionDef
) -> _SourceFacts:
    found = [n for n in ast.walk(tree) if isinstance(n, ast.Assert) and n.lineno == contract.line]
    node = _single(found, "ASSERT_LINE_MISMATCH")
    if not any(inner is node for inner in ast.walk(selected)):
        _fail("ASSERT_OUTSIDE_SELECTED_TEST")
    if ast.get_source_segment(text, node) != contract.statement:
        _fail("ASSERT_STATEMENT_MISMATCH")
    return _SourceFacts(frame_name=contract.selected_name, raised_name="AssertionError")


def _raises_facts(
    contract: OracleContract, text: str, tree: ast.Module, selected: ast.FunctionDef
) -> _SourceFacts:
    helper = _module_function(tree, _RAISES_HELPER, "RAISES_HELPER_MISSING")
    first = helper.body[0]
    if (
        not isinstance(first, ast.With)
        or first.lineno != contract.line
        or ast_sha256(first) != ast_sha256(ast.parse(_RAISES_WITH).body[0])
    ):
        _fail("RAISES_WITH_MISMATCH")
    imports = [n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == _RAISES_MODULE]
    pytest_imports = [
        n
        for n in tree.body
        if isinstance(n, ast.Import) and any(a.name == "pytest" for a in n.names)
    ]
    expected_import = ast_sha256(ast.parse(_RAISES_IMPORT).body[0])
    expected_pytest = ast_sha256(ast.parse("import pytest").body[0])
    if [ast_sha256(n) for n in imports] != [expected_import] or [
        ast_sha256(n) for n in pytest_imports
    ] != [expected_pytest]:
        _fail("RAISES_IMPORT_MISMATCH")
    segment = ast.get_source_segment(text, first)
    if segment is None or segment.splitlines()[0].strip() != contract.statement:
        _fail("RAISES_STATEMENT_MISMATCH")
    calls = [
        n
        for n in ast.walk(selected)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == _RAISES_HELPER
    ]
    if not calls:
        _fail("SELECTED_TEST_SKIPS_HELPER")
    return _SourceFacts(frame_name=_RAISES_HELPER, raised_name=_RAISES_CLASS)


def _parse_source(source: bytes) -> tuple[str, ast.Module]:
    try:
        text = source.decode("utf-8")
        tree = ast.parse(text)
    except (UnicodeDecodeError, SyntaxError, ValueError):
        _fail("INVALID_SOURCE")
    return text, tree


def _check_source(contract: OracleContract, source: bytes) -> _SourceFacts:
    if sha256_hex(source) != contract.test_sha256:
        _fail("SOURCE_HASH_MISMATCH")
    text, tree = _parse_source(source)
    selected = _module_function(tree, contract.selected_name, "SELECTED_TEST_MISSING")
    if ast_sha256(selected) != contract.selected_ast_sha256:
        _fail("SELECTED_AST_MISMATCH")
    if contract.family == ASSERT:
        return _assert_facts(contract, text, tree, selected)
    return _raises_facts(contract, text, tree, selected)


def _check_trace(
    contract: OracleContract, frame_name: str, longrepr: str, xml_text: str, xml_message: str
) -> None:
    if xml_text != longrepr:
        _fail("XML_TEXT_MISMATCH")
    lines = longrepr.splitlines()
    frames = [index for index, line in enumerate(lines) if _FRAME.fullmatch(line)]
    if not frames or lines[frames[-1]] != f"{contract.test_path}:{contract.line}: in {frame_name}":
        _fail("FINAL_FRAME_MISMATCH")
    rest = lines[frames[-1] + 1 :]
    if not rest or rest[0].strip() != contract.statement:
        _fail("TRACE_STATEMENT_MISMATCH")
    rest = rest[1:]
    if rest and _CARET.fullmatch(rest[0]):
        rest = rest[1:]
    if not rest or not all(line.startswith(_E_MARK) for line in rest):
        _fail("ERROR_BLOCK_MISMATCH")
    if "\n".join(line[len(_E_MARK) :] for line in rest) != xml_message:
        _fail("XML_MESSAGE_MISMATCH")


def _native_variant(family: str, raised_name: str, xml_message: str) -> str:
    if family == RAISES:
        if xml_message != f"Failed: DID NOT RAISE {raised_name}":
            _fail("RAISES_MESSAGE_NOT_NATIVE")
        return RAISES_SHORT_NAME
    if xml_message.startswith(_CLASS_PREFIX + "assert "):
        observed, message = ASSERT_CLASS_PREFIXED, xml_message.removeprefix(_CLASS_PREFIX)
    elif xml_message.startswith("assert "):
        observed, message = ASSERT_BARE, xml_message
    else:
        _fail("ASSERT_MESSAGE_NOT_NATIVE")
    if predicted_assert_variant(message) != observed:
        _fail("ASSERT_PREFIX_CONTRADICTS_REPR_RULE")
    return observed


def _valid(contract: object, source: object, texts: tuple[object, ...]) -> bool:
    if type(contract) is not OracleContract or type(source) is not bytes:
        return False
    fields = (
        contract.case_id,
        contract.family,
        contract.test_path,
        contract.test_sha256,
        contract.selected_name,
        contract.selected_ast_sha256,
        contract.statement,
    )
    return all(type(item) is str for item in (*fields, *texts)) and type(contract.line) is int


def match_native_first_oracle(
    contract: OracleContract, source: bytes, longrepr: str, xml_text: str, xml_message: str
) -> NativeVerdict:
    """Match one finite first-oracle contract against one completed raw failure (no file I/O).

    Structure (every variant): pinned source hash, selected test AST, the oracle node at its
    line, the final traceback frame and its statement, XML text equal to the phase longrepr and
    the trailing ``E`` block equal to the XML message. Format: exactly one native pytest 9.1.1
    rendering per family, the assert prefix being the one the repr rule predicts.
    """
    if not _valid(contract, source, (longrepr, xml_text, xml_message)):
        return NativeVerdict(matched=False, reason="INVALID_INPUT", variant="")
    if FINITE_LAYOUT.get(contract.case_id) != (contract.family, contract.line):
        return NativeVerdict(matched=False, reason="UNKNOWN_FINITE_CONTRACT", variant="")
    try:
        facts = _check_source(contract, source)
        _check_trace(contract, facts.frame_name, longrepr, xml_text, xml_message)
        variant = _native_variant(contract.family, facts.raised_name, xml_message)
    except _MismatchError as error:
        return NativeVerdict(matched=False, reason=error.reason, variant="")
    return NativeVerdict(matched=True, reason=MATCHED, variant=variant)


def _legacy_v3_rejections(
    fragments: Mapping[str, str],
    contract: OracleContract,
    longrepr: str,
    xml_text: str,
    xml_message: str,
) -> list[str]:
    """host_runner.py v3 lines 56-129, decision part, replayed from the raw text alone.

    ``_matches_declared_assertion`` returned False when the XML text differed from the longrepr,
    the XML message did not start ``assert ``, the last frame of its pattern was not the declared
    (path, line), or the next line was not the declared statement. ``_matches_declared_raises``
    returned False on the same XML text, frame (path, ``207``, ``refused``) and statement checks
    and when the XML message was not the exact native message, the last longrepr line was not
    ``E   `` plus that message, or the class fragment was absent. Its source preconditions (the
    ``assert`` lines) held at runtime: the receipt has no metadata error. The declared values are
    the plan's source contract, equal to ``contract`` (``_plan_contract_agrees``). The native
    verdict is not used: this replay is independent of the native matcher.
    """
    raises = fragments.get("class_fragment") != "AssertionError"
    if set(fragments) != (_LEGACY_V3_RAISES_RULES if raises else _LEGACY_V3_ASSERT_RULES) or (
        raises and fragments["class_fragment"] != _LEGACY_V3_RAISES_CLASS
    ):
        _refuse()
    rejected: list[str] = []
    if xml_text != longrepr:
        rejected.append("xml_text_differs")
    frames = list(_LEGACY_V3_FRAME.finditer(longrepr))
    if raises:
        declared = (contract.test_path, str(contract.line), _RAISES_HELPER)
        located = bool(frames) and frames[-1].groups() == declared
        if xml_message != _LEGACY_V3_RAISES_MESSAGE:
            rejected.append("native_exact_message")
    else:
        declared_line = (contract.test_path, str(contract.line))
        located = bool(frames) and frames[-1].groups()[:2] == declared_line
        if not xml_message.startswith("assert "):
            rejected.append("assert_message_prefix")
    if not located:
        rejected.append("final_frame")
    following = longrepr[frames[-1].end() :].lstrip("\r\n").splitlines() if frames else []
    if not following or following[0].strip() != contract.statement:
        rejected.append("statement")
    if raises:
        lines = longrepr.splitlines()
        if not lines or lines[-1] != _E_MARK + _LEGACY_V3_RAISES_MESSAGE:
            rejected.append("last_error_line")
        if fragments["class_fragment"] not in longrepr:
            rejected.append("class_fragment")
    return sorted(rejected)


def legacy_rejections(
    rule: str,
    fragments: Mapping[str, str],
    contract: OracleContract,
    longrepr: str,
    xml_text: str,
    xml_message: str,
) -> list[str]:
    """Replay the decision of the pinned classifier that judged a case; [] means it credited it.

    v1 required every declared fragment as a literal substring of the longrepr. v2 did the same
    in its raises branch only: for class fragment ``AssertionError`` it ran its declared-assertion
    matcher instead (host_runner.py v2 lines 250-252), which this replay does not reproduce, so a
    v2 assert case is refused. v3: ``_legacy_v3_rejections``. No native verdict is used.
    """
    if rule == LEGACY_V2 and fragments.get("class_fragment") == "AssertionError":
        _refuse()
    if rule in {LEGACY_V1, LEGACY_V2}:
        return sorted(key for key, fragment in fragments.items() if fragment not in longrepr)
    if rule != LEGACY_V3:
        _refuse()
    return _legacy_v3_rejections(fragments, contract, longrepr, xml_text, xml_message)


def project_row(
    *,
    case_id: str,
    official_classification: str,
    official_kill: bool,
    legacy_kill: bool,
    verdict: NativeVerdict,
) -> dict[str, object]:
    """The receipt row: official facts copied verbatim beside a separate artifact-only verdict."""
    return {
        "case_id": case_id,
        "official_classification": official_classification,
        "official_first_oracle_functional_kill": official_kill,
        "official_credit_changed": False,
        "legacy_replay_kill": legacy_kill,
        "legacy_replay_reproduces_official": legacy_kill is official_kill,
        "native_variant": verdict.variant,
        "native_reason": verdict.reason,
        "artifact_only_classification": ARTIFACT_MATCH if verdict.matched else ARTIFACT_UNVERIFIED,
        "artifact_only_match_on_official_zero": verdict.matched and not official_kill,
    }


# --- archive reading -----------------------------------------------------------------------


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            _refuse()
        result[key] = value
    return result


def _nonfinite(_value: str) -> NoReturn:
    _refuse()


def _parse_json(raw: bytes) -> object:
    try:
        value: object = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_nonfinite)
    except (UnicodeError, ValueError):
        _refuse()
    return value


def _obj(value: object) -> dict[str, object]:
    if type(value) is not dict:
        _refuse()
    return {_text(key): item for key, item in value.items()}


def _arr(value: object) -> list[object]:
    if type(value) is not list:
        _refuse()
    return list(value)


def _text(value: object) -> str:
    if type(value) is not str:
        _refuse()
    return value


def _flag(value: object) -> bool:
    if type(value) is not bool:
        _refuse()
    return value


def _texts(value: object) -> list[str]:
    return [_text(item) for item in _arr(value)]


def _exact_json(raw: bytes, value: object) -> None:
    """The host wrote ``json.dumps(value, indent=2)`` plus a newline; the bytes must be that."""
    if (json.dumps(value, indent=2) + "\n").encode() != raw:
        _refuse()


class _Reader:
    """Reads archive files below one root, each pinned by sha256, and remembers every read."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.reads: dict[str, str] = {}

    def raw(self, relative: str, expected: str) -> bytes:
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            _refuse()
        data = path.read_bytes()
        digest = sha256_hex(data)
        if digest != expected or self.reads.setdefault(relative, digest) != digest:
            _refuse()
        return data

    def document(self, relative: str, expected: str) -> dict[str, object]:
        return _obj(_parse_json(self.raw(relative, expected)))

    def unchanged(self) -> bool:
        return all(
            sha256_hex((self.root / relative).read_bytes()) == digest
            for relative, digest in self.reads.items()
        )


def _stdout_proof(stdout: bytes) -> tuple[dict[str, object], bytes]:
    lines = [line for line in stdout.splitlines() if line.startswith(_RESULT_PREFIX)]
    if len(lines) != 1:
        _refuse()
    printed = _obj(_parse_json(lines[0][len(_RESULT_PREFIX) :]))
    encoded = _text(printed.pop("junit_raw_base64", None))
    try:
        junit = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        _refuse()
    return printed, junit


def _junit_failure(raw: bytes, nodeid: str) -> tuple[str, str]:
    try:
        tree = ET.fromstring(raw)  # noqa: S314 - pinned archive bytes, sha256-verified first
    except ET.ParseError:
        _refuse()
    cases, failures = list(tree.iter("testcase")), list(tree.iter("failure"))
    if (
        len(cases) != 1
        or len(failures) != 1
        or list(tree.iter("error"))
        or list(tree.iter("skipped"))
        or cases[0].findall("failure") != failures
    ):
        _refuse()
    identity = cases[0].get("classname", "").replace(".", "/") + ".py::" + cases[0].get("name", "")
    text, message = failures[0].text, failures[0].get("message")
    if identity != nodeid or text is None or message is None:
        _refuse()
    return text, message


def _phase_reports(proof: dict[str, object], nodeid: str) -> list[dict[str, object]]:
    if (
        _arr(proof.get("collected_unique_nodeids")) != [nodeid]
        or _arr(proof.get("collection_errors"))
        or _arr(proof.get("deselected"))
    ):
        _refuse()
    reports = [_obj(value) for value in _arr(proof.get("phase_reports"))]
    shape = [
        (
            report.get("nodeid"),
            report.get("when"),
            report.get("outcome"),
            type(report.get("longrepr")),
        )
        for report in reports
    ]
    expected = [
        (nodeid, "setup", "passed", type(None)),
        (nodeid, "call", "failed", str),
        (nodeid, "teardown", "passed", type(None)),
    ]
    if shape != expected or any(set(report) != _PHASE_KEYS for report in reports):
        _refuse()
    return reports


def _defines_class(raw: bytes, name: str) -> bool:
    """Exactly one module-level class ``name`` and no other module-level binding of that name."""
    try:
        tree = ast.parse(raw)
    except (SyntaxError, ValueError):
        return False
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name]
    rebinds = [
        node
        for statement in tree.body
        if not isinstance(statement, ast.ClassDef)
        for node in ast.walk(statement)
        if (isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Store))
        or (isinstance(node, ast.alias) and (node.asname or node.name) == name)
    ]
    return len(classes) == 1 and not rebinds


@dataclass(frozen=True)
class _CaseFiles:
    receipt: dict[str, object]
    receipt_sha256: str
    proof: dict[str, object]
    proof_relative: str
    proof_sha256: str
    longrepr: str
    xml_text: str
    xml_message: str


def _bundle(reader: _Reader, epoch: _Epoch, peer_row: dict[str, object]) -> dict[str, bytes]:
    case_id = _text(peer_row.get("case_id"))
    artifacts = _obj(peer_row.get("raw_artifacts"))
    if set(artifacts) != {f"{case_id}/{name}" for name in _BUNDLE}:
        _refuse()
    base = f"{epoch.directory}/{case_id}"
    return {
        name: reader.raw(f"{base}/{name}", _text(artifacts[f"{case_id}/{name}"]))
        for name in _BUNDLE
    }


def _case_files(
    reader: _Reader, epoch: _Epoch, peer_row: dict[str, object], nodeid: str
) -> _CaseFiles:
    case_id = _text(peer_row.get("case_id"))
    bundle = _bundle(reader, epoch, peer_row)
    receipt = _obj(_parse_json(bundle["receipt.json"]))
    proof = _obj(_parse_json(bundle["proof.json"]))
    _exact_json(bundle["receipt.json"], receipt)
    _exact_json(bundle["proof.json"], proof)
    printed, junit = _stdout_proof(bundle["stdout.txt"])
    if (
        receipt.get("proof") != proof
        or printed != proof
        or junit != bundle["junit.xml"]
        or sha256_hex(junit) != proof.get("junit_raw_sha256")
        or sha256_hex(bundle["receipt.json"]) != peer_row.get("receipt_sha256")
    ):
        _refuse()
    stdout = bundle["stdout.txt"]
    versions = [match.group(1).decode() for match in _PLATFORM.finditer(stdout)]
    verbose = [(m.group(1).decode(), m.group(2).decode()) for m in _VERBOSE.finditer(stdout)]
    if versions != [PYTEST_VERSION] or verbose != [(nodeid, "FAILED")]:
        _refuse()
    longrepr = _text(_phase_reports(proof, nodeid)[1]["longrepr"])
    xml_text, xml_message = _junit_failure(bundle["junit.xml"], nodeid)
    if (
        receipt.get("case_id") != case_id
        or receipt.get("exit") != 1
        or receipt.get("timed_out") is not False
        or receipt.get("metadata_errors") != []
        or receipt.get("later_assertions_credit") is not False
        or receipt.get("first_oracle_longrepr") != longrepr
    ):
        _refuse()
    return _CaseFiles(
        receipt=receipt,
        receipt_sha256=sha256_hex(bundle["receipt.json"]),
        proof=proof,
        proof_relative=f"{epoch.directory}/{case_id}/proof.json",
        proof_sha256=sha256_hex(bundle["proof.json"]),
        longrepr=longrepr,
        xml_text=xml_text,
        xml_message=xml_message,
    )


def _phase_pins(case_id: str, files: _CaseFiles) -> list[dict[str, object]]:
    pins: list[dict[str, object]] = []
    for index, report in enumerate(_arr(files.proof.get("phase_reports"))):
        entry = _obj(report)
        longrepr = entry.get("longrepr")
        pins.append(
            {
                "case_id": case_id,
                "index": index,
                "when": entry.get("when"),
                "outcome": entry.get("outcome"),
                "nodeid": entry.get("nodeid"),
                "proof_path": files.proof_relative,
                "proof_sha256": files.proof_sha256,
                "report_canonical_sha256": canonical_sha256(entry),
                "longrepr_sha256": None
                if longrepr is None
                else sha256_hex(_text(longrepr).encode()),
                "same_report_in_receipt_and_stdout": True,
            }
        )
    return pins


def _official_contract(plan: dict[str, object], case_id: str) -> dict[str, object] | None:
    entries = [_obj(value) for value in _arr(plan.get("cases"))]
    chosen = [entry for entry in entries if entry.get("id") == case_id]
    if len(chosen) != 1:
        _refuse()
    for key in ("assertion_source_contract", "raises_source_contract"):
        if key in chosen[0]:
            return _obj(chosen[0][key])
    return None


def _plan_contract_agrees(
    official: dict[str, object] | None, contract: OracleContract
) -> bool | None:
    """A runtime plan's own source contract, when it has one, must name exactly this oracle."""
    if official is None:
        return None
    declared = (
        official.get("path"),
        official.get("sha256"),
        official.get("line"),
        official.get("statement"),
    )
    if declared != (contract.test_path, contract.test_sha256, contract.line, contract.statement):
        _refuse()
    return True


def _check_control(
    control_pins: dict[str, object], contract: OracleContract, module_sha256: str | None
) -> None:
    """The bundle's own source pins name the test file (and, for raises, the module) read here."""
    if control_pins.get(contract.test_path) != contract.test_sha256:
        _refuse()
    if module_sha256 is not None and control_pins.get(_RAISES_MODULE_PATH) != module_sha256:
        _refuse()


def _official_facts(
    terminal: dict[str, object], files: _CaseFiles, case_id: str
) -> tuple[str, bool]:
    """The official classification and kill, cross-checked receipt, terminal and aggregate."""
    rows = [_obj(value) for value in _arr(terminal.get("cases"))]
    chosen = [row for row in rows if row.get("case_id") == case_id]
    kill = _flag(files.receipt.get("first_oracle_functional_kill"))
    classification = _text(files.receipt.get("classification"))
    if (
        len(chosen) != 1
        or chosen[0].get("receipt_sha256") != files.receipt_sha256
        or chosen[0].get("classification") != classification
        or chosen[0].get("kill") is not kill
        or kill is not (case_id in OFFICIAL_CREDITED)
        or (classification == OFFICIAL_KILL_CLASSIFICATION) is not kill
    ):
        _refuse()
    return classification, kill


def _contract(
    reader: _Reader, pins: dict[str, object], case: dict[str, object], case_id: str
) -> tuple[OracleContract, bytes]:
    test_path, selected = _text(case.get("nodeid")).split("::", 1)
    source_rel = f"mutants/{case_id}/source/{test_path}"
    source = reader.raw(source_rel, _text(pins.get(source_rel)))
    rules = _obj(case.get("first_oracle_rules"))
    family, line = FINITE_LAYOUT[case_id]
    contract = OracleContract(
        case_id=case_id,
        family=family,
        test_path=test_path,
        test_sha256=sha256_hex(source),
        selected_name=selected.split("[", 1)[0],
        selected_ast_sha256=_text(case.get("selected_test_AST_sha256")),
        line=line,
        statement=_text(rules.get("statement_fragment")),
    )
    return contract, source


def _raised_module(reader: _Reader, pins: dict[str, object], case_id: str) -> bytes:
    module_rel = f"mutants/{case_id}/source/{_RAISES_MODULE_PATH}"
    return reader.raw(module_rel, _text(pins.get(module_rel)))


def _classify_case(
    reader: _Reader,
    pins: dict[str, object],
    epoch: _Epoch,
    peer: dict[str, object],
    terminal: dict[str, object],
    plan: dict[str, object],
    case_id: str,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    case_rel = f"mutants/{case_id}/case.json"
    case = reader.document(case_rel, _text(pins.get(case_rel)))
    nodeid = _text(case.get("nodeid"))
    contract, source = _contract(reader, pins, case, case_id)
    peer_rows = [_obj(value) for value in _arr(peer.get("rows"))]
    chosen = [row for row in peer_rows if row.get("case_id") == case_id]
    if len(chosen) != 1:
        _refuse()
    files = _case_files(reader, epoch, chosen[0], nodeid)
    module = _raised_module(reader, pins, case_id) if contract.family == RAISES else None
    control = f"{epoch.directory}/{case_id}/control/"
    if reader.reads[control + "case.json"] != pins.get(case_rel):
        _refuse()
    _check_control(
        reader.document(control + "source-pins.json", reader.reads[control + "source-pins.json"]),
        contract,
        None if module is None else sha256_hex(module),
    )
    verdict = match_native_first_oracle(
        contract, source, files.longrepr, files.xml_text, files.xml_message
    )
    if module is not None and not _defines_class(module, _RAISES_CLASS):
        verdict = NativeVerdict(matched=False, reason="RAISED_CLASS_NOT_DEFINED", variant="")
    plan_agrees = _plan_contract_agrees(_official_contract(plan, case_id), contract)
    if epoch.legacy_rule == LEGACY_V3 and plan_agrees is not True:
        _refuse()  # the v3 runner read the plan's source contract: it must exist and agree
    classification, official_kill = _official_facts(terminal, files, case_id)
    rules = {key: _text(value) for key, value in _obj(case.get("first_oracle_rules")).items()}
    rejected = legacy_rejections(
        epoch.legacy_rule, rules, contract, files.longrepr, files.xml_text, files.xml_message
    )
    row = project_row(
        case_id=case_id,
        official_classification=classification,
        official_kill=official_kill,
        legacy_kill=not rejected,
        verdict=verdict,
    )
    row.update(
        {
            "epoch": epoch.directory,
            "family": contract.family,
            "first_oracle_line": contract.line,
            "statement": contract.statement,
            "legacy_rule": epoch.legacy_rule,
            "legacy_rejected_by": rejected,
            "official_receipt_sha256": files.receipt_sha256,
            "official_plan_contract_agrees": plan_agrees,
            "pytest_version_in_raw_stdout": PYTEST_VERSION,
            "xml_message_first_line_head": (files.xml_message.splitlines() or [""])[0][:60],
            "xml_message_sha256": sha256_hex(files.xml_message.encode()),
            "longrepr_sha256": sha256_hex(files.longrepr.encode()),
        }
    )
    return row, _phase_pins(case_id, files)


def _totals(rows: list[dict[str, object]], phases: list[dict[str, object]]) -> dict[str, object]:
    return {
        "executed_once_only_cases": len(rows),
        "phase_reports_pinned": len(phases),
        "official_credited_kills": list(OFFICIAL_CREDITED),
        "official_credited_kill_count": sum(
            row["official_first_oracle_functional_kill"] is True for row in rows
        ),
        "official_zero_credit_retained": list(OFFICIAL_ZERO),
        "artifact_only_native_matches": sum(
            row["artifact_only_classification"] == ARTIFACT_MATCH for row in rows
        ),
        "artifact_only_matches_on_official_zero": [
            row["case_id"] for row in rows if row["artifact_only_match_on_official_zero"] is True
        ],
        "legacy_replay_reproduces_official": sum(
            row["legacy_replay_reproduces_official"] is True for row in rows
        ),
    }


def _check_aggregate(aggregate: dict[str, object]) -> dict[str, object]:
    """The aggregate keeps the official credited/zero split exactly; returns its terminal pins."""
    if (
        _texts(aggregate.get("official_credited_kills")) != list(OFFICIAL_CREDITED)
        or _texts(aggregate.get("official_zero_credit_retained")) != list(OFFICIAL_ZERO)
        or _texts(aggregate.get("executed_once_only_cases")) != sorted(FINITE_LAYOUT)
    ):
        _refuse()
    return _obj(aggregate.get("terminal_pins"))


def _check_terminal_pin(terminal_pins: dict[str, object], directory: str, sha: str) -> None:
    """The aggregate pins each epoch's terminal under its Windows-style relative path."""
    if terminal_pins.get(directory.replace("/", "\\") + "\\terminal.json") != sha:
        _refuse()


def classify_archive(
    root: Path,
    *,
    aggregate: tuple[str, str] = _AGGREGATE,
    evidence_pins: tuple[str, str] = _EVIDENCE_PINS,
    epochs: tuple[_Epoch, ...] = _EPOCHS,
) -> dict[str, object]:
    """Read the pinned raw bundles below ``root`` (finite-causal6-v1); build the receipt.

    The anchors default to the pins of the real archive (the CLI never changes them); the unit
    tests pass the pins of a synthetic archive to reach every check end to end.
    """
    reader = _Reader(root)
    terminal_pins = _check_aggregate(reader.document(*aggregate))
    pins = reader.document(*evidence_pins)
    rows: list[dict[str, object]] = []
    phases: list[dict[str, object]] = []
    anchors: list[dict[str, object]] = []
    for epoch in epochs:
        peer = reader.document(epoch.peer, epoch.peer_sha256)
        terminal_sha = _text(peer.get("root_announced_terminal_sha256"))
        _check_terminal_pin(terminal_pins, epoch.directory, terminal_sha)
        terminal = reader.document(f"{epoch.directory}/terminal.json", terminal_sha)
        plan_sha = _text(peer.get("plan_sha256"))
        plan = reader.document(f"{epoch.directory}/runtime-plan.json", plan_sha)
        host_sha = _text(peer.get("host_sha256"))
        reader.raw(f"{epoch.directory}/host_runner.py", host_sha)
        for case_id in epoch.case_ids:
            row, case_phases = _classify_case(reader, pins, epoch, peer, terminal, plan, case_id)
            rows.append(row)
            phases.extend(case_phases)
        anchors.append(
            {
                "directory": epoch.directory,
                "peer": epoch.peer,
                "peer_sha256": epoch.peer_sha256,
                "terminal_sha256": terminal_sha,
                "runtime_plan_sha256": plan_sha,
                "host_runner_sha256": host_sha,
                "legacy_rule": epoch.legacy_rule,
                "case_ids": list(epoch.case_ids),
            }
        )
    return {
        "kind": "ARTIFACT_ONLY_NATIVE_VARIANT_CLASSIFICATION_NOT_OFFICIAL_CREDIT",
        "task": "DQ-FINITE6-MATCHER",
        "aggregate": {"path": aggregate[0], "sha256": aggregate[1]},
        "evidence_pins": {"path": evidence_pins[0], "sha256": evidence_pins[1]},
        "epochs": anchors,
        "rows": rows,
        "phase_report_pins": phases,
        "raw_file_pins": dict(sorted(reader.reads.items())),
        "totals": _totals(rows, phases),
        "original_artifacts_unchanged_after_pass": reader.unchanged(),
        "reruns_product_mutation_or_baseline": 0,
        "prohibited_claims": list(PROHIBITED_CLAIMS),
        "limits": (
            "Six pinned historical bundles and pytest 9.1.1 renderings only. The artifact-only "
            "classification is separate from, and never replaces, the official classification, "
            "kill credit or RED terminals; it is not a reusable broad classifier, product or "
            "gate acceptance."
        ),
    }


def receipt_complete(receipt: Mapping[str, object]) -> bool:
    """Six cases, 18 phase reports, 3 official kills, 6 native matches, 6 legacy replays."""
    totals = _obj(receipt.get("totals"))
    six = len(FINITE_LAYOUT)
    return (
        totals.get("executed_once_only_cases") == six
        and totals.get("phase_reports_pinned") == six * _PHASES_PER_CASE
        and totals.get("official_credited_kill_count") == len(OFFICIAL_CREDITED)
        and totals.get("artifact_only_native_matches") == six
        and totals.get("legacy_replay_reproduces_official") == six
        and receipt.get("original_artifacts_unchanged_after_pass") is True
    )


def _output_target(name: str) -> Path | None:
    if not _OUTPUT_NAME.fullmatch(name):
        return None
    target = Path(__file__).resolve().parent / name
    return None if target.exists() else target


def _emit(document: Mapping[str, object]) -> None:
    sys.stdout.write(json.dumps(document, sort_keys=True) + "\n")


def main(argv: Sequence[str] | None = None) -> int:
    """Classify the archive once; with ``--write NAME`` also store the receipt beside this file."""
    parser = argparse.ArgumentParser(description="Artifact-only finite6 native-variant receipt.")
    default_root = Path(__file__).resolve().parent.parent
    parser.add_argument("archive", nargs="?", type=Path, default=default_root)
    parser.add_argument("--write", metavar="NAME", default=None)
    args = parser.parse_args(argv)
    target = None if args.write is None else _output_target(str(args.write))
    if args.write is not None and target is None:
        _emit({"status": "OUTPUT_REFUSED"})
        return EXIT_REFUSED
    try:
        receipt = classify_archive(Path(args.archive))
    except (OSError, ValueError):
        _emit({"status": "EVIDENCE_REFUSED"})
        return EXIT_REFUSED
    body = (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode()
    if target is not None:
        with target.open("xb") as handle:
            handle.write(body)
    complete = receipt_complete(receipt)
    _emit(
        {
            "status": "COMPLETE" if complete else "INCOMPLETE",
            "receipt_sha256": sha256_hex(body),
            "written": None if target is None else target.name,
            "totals": receipt["totals"],
            "unchanged": receipt["original_artifacts_unchanged_after_pass"],
        }
    )
    return EXIT_COMPLETE if complete else EXIT_INCOMPLETE


if __name__ == "__main__":
    sys.exit(main())
