"""Offline observations for six pinned fixtures; never recompute official credit.

Only the archive reader establishes that bytes belong to the recorded archive.
The pure frame matcher accepts trusted contracts and proves no arbitrary Python
provenance, exception identity, product readiness or financial authority.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import NoReturn, cast

_AGGREGATE = "ca75117559c4e24b10f07113cea4c117cd349a4799e9773b2dd71eacad6157f2"
_ORIGINAL_PINS = "2287a95bd3267c9e69eadbec37cf0bb1c70a62585ffac22f6bb48619f0db22c7"
_GROUPS = (
    (
        "runtime/epoch-1792662809654163700",
        "completed-execution-independent-peer-linux-01a16039-v1.json",
        "829a425cb3a1df8b031a696ddf41fca1d661332f27aebc4ef5210108c603880c",
        ("BC01",),
    ),
    (
        "continuation-runtime-v2/epoch-1792663879690590200",
        "continuation-v2/completed-execution-independent-peer-linux-01a16039-v2.json",
        "e441f61b475378b95fdf21443e6f9b40cee691aa6b82a8ef6fbf8c9fb2c96713",
        ("BC02",),
    ),
    (
        "continuation-runtime-v3/epoch-1792664781161521300",
        "continuation-v3/completed-execution-independent-peer-linux-01a16039-v3.json",
        "1fc0725848263912ae592ca95b26294808a7e4b00cb447bae99ec30bc4cab330",
        ("BC03", "BC04", "BC05", "BC06"),
    ),
)
_LAYOUT = (
    ("BC01", 154, "ASSERT_BARE"),
    ("BC02", 207, "RAISES_NATIVE"),
    ("BC03", 337, "ASSERT_BARE"),
    ("BC04", 207, "RAISES_NATIVE"),
    ("BC05", 207, "RAISES_NATIVE"),
    ("BC06", 485, "ASSERT_CLASS_PREFIX"),
)


class EvidenceError(ValueError):
    """Fixed tool errors; no input payload is placed in an error message."""


def _refuse() -> NoReturn:
    raise EvidenceError("evidence refused") from None


def _dict(value: object) -> dict[str, object]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        _refuse()
    return cast("dict[str, object]", value)


def _list(value: object) -> list[object]:
    if type(value) is not list:
        _refuse()
    return cast("list[object]", value)


def _str(value: object) -> str:
    if type(value) is not str:
        _refuse()
    return value


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            _refuse()
        result[key] = value
    return result


def _nonfinite(_value: str) -> NoReturn:
    _refuse()


def _json(raw: bytes) -> dict[str, object]:
    try:
        value: object = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_nonfinite)
        return _dict(value)
    except (UnicodeError, ValueError, TypeError):
        _refuse()


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _ast_sha(node: ast.AST) -> str:
    return _sha(ast.dump(node, include_attributes=False).encode())


@dataclass(frozen=True, repr=False)
class CaseContract:
    case_id: str
    path: str
    source_sha256: str
    selected_name: str
    selected_ast_sha256: str
    line: int
    statement: str
    formatter: str


@dataclass(frozen=True)
class FrameMatch:
    matched: bool
    reason: str
    formatter: str


@dataclass(frozen=True)
class ObservationReceipt:
    case_id: str
    semantic_status: str
    formatter: str
    official_status: str
    official_credit_copied: bool
    original_receipt_sha256: str


def observe_frame(
    contract: CaseContract, source: bytes, longrepr: str, xml_text: str, xml_message: str
) -> FrameMatch:
    """Match one finite source/frame/formatter contract, without any file I/O."""
    if (
        type(contract) is not CaseContract
        or any(type(item) is not str for item in (longrepr, xml_text, xml_message))
        or type(source) is not bytes
    ):
        return FrameMatch(False, "INVALID_INPUT", "")
    if (
        any(
            type(item) is not str
            for item in (
                contract.case_id,
                contract.path,
                contract.source_sha256,
                contract.selected_name,
                contract.selected_ast_sha256,
                contract.statement,
                contract.formatter,
            )
        )
        or type(contract.line) is not int
    ):
        return FrameMatch(False, "INVALID_CONTRACT", "")
    if (contract.case_id, contract.line, contract.formatter) not in _LAYOUT:
        return FrameMatch(False, "UNKNOWN_FINITE_CONTRACT", contract.formatter)
    if _sha(source) != contract.source_sha256:
        return FrameMatch(False, "SOURCE_HASH_MISMATCH", contract.formatter)
    try:
        tree = ast.parse(source)
        selected = next(
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == contract.selected_name
        )
        if _ast_sha(selected) != contract.selected_ast_sha256:
            return FrameMatch(False, "SELECTED_AST_MISMATCH", contract.formatter)
        if contract.formatter == "RAISES_NATIVE":
            helper = next(
                node
                for node in tree.body
                if isinstance(node, ast.FunctionDef) and node.name == "refused"
            )
            target = helper.body[0]
            imported = next(
                node
                for node in tree.body
                if isinstance(node, ast.ImportFrom)
                and node.module == "trader_domain.brain_grounding"
            )
            pytest_import = next(
                node
                for node in tree.body
                if isinstance(node, ast.Import)
                and any(alias.name == "pytest" for alias in node.names)
            )
            expected_with = ast.parse(
                "with pytest.raises(GroundingContractError) as caught:\n    action()\n"
            ).body[0]
            if (
                not isinstance(target, ast.With)
                or _ast_sha(target) != _ast_sha(expected_with)
                or _ast_sha(imported)
                != _ast_sha(
                    ast.parse(
                        "from trader_domain.brain_grounding import GroundingContractError"
                    ).body[0]
                )
                or _ast_sha(pytest_import) != _ast_sha(ast.parse("import pytest").body[0])
            ):
                return FrameMatch(False, "NATIVE_RAISES_AST_MISMATCH", contract.formatter)
            frame_name = "refused"
        else:
            target = next(
                node
                for node in ast.walk(selected)
                if isinstance(node, ast.Assert) and node.lineno == contract.line
            )
            if _ast_sha(target) != _ast_sha(ast.parse(contract.statement).body[0]):
                return FrameMatch(False, "NATIVE_ASSERT_AST_MISMATCH", contract.formatter)
            frame_name = contract.selected_name
        if (
            target.lineno != contract.line
            or _str(ast.get_source_segment(source.decode(), target)).splitlines()[0].strip()
            != contract.statement
        ):
            return FrameMatch(False, "SOURCE_HEADER_MISMATCH", contract.formatter)
    except (SyntaxError, UnicodeError, StopIteration, IndexError, ValueError):
        return FrameMatch(False, "INVALID_NATIVE_SOURCE", contract.formatter)
    lines = longrepr.splitlines()
    frames = [
        (index, line)
        for index, line in enumerate(lines)
        if re.fullmatch(r"[^:\r\n]+\.py:[0-9]+:(?: in [^\r\n]+)?", line)
    ]
    if not frames or frames[-1][1] != f"{contract.path}:{contract.line}: in {frame_name}":
        return FrameMatch(False, "FINAL_FRAME_MISMATCH", contract.formatter)
    index = frames[-1][0]
    if index + 1 >= len(lines) or lines[index + 1].strip() != contract.statement:
        return FrameMatch(False, "TRACE_HEADER_MISMATCH", contract.formatter)
    if xml_text != longrepr:
        return FrameMatch(False, "XML_TEXT_MISMATCH", contract.formatter)
    error_line = next((line[4:] for line in lines[index + 2 :] if line.startswith("E   ")), "")
    if not xml_message or xml_message.splitlines()[0] != error_line:
        return FrameMatch(False, "XML_MESSAGE_MISMATCH", contract.formatter)
    if contract.formatter == "RAISES_NATIVE":
        matched = (
            xml_message == "Failed: DID NOT RAISE GroundingContractError"
            and lines[-1] == "E   " + xml_message
        )
    elif contract.formatter == "ASSERT_BARE":
        matched = error_line.startswith("assert ")
    else:
        matched = error_line.startswith("AssertionError: assert ")
    return FrameMatch(
        matched,
        "BOUND_NATIVE_ORACLE" if matched else "UNRECOGNIZED_FINITE_FORMAT",
        contract.formatter,
    )


def _project(
    case_id: str, match: FrameMatch, status: object, credit: object, receipt_sha: object
) -> ObservationReceipt:
    if type(status) is not str or type(credit) is not bool or type(receipt_sha) is not str:
        _refuse()
    return ObservationReceipt(
        case_id,
        "OBSERVED_BOUND_FIRST_ORACLE" if match.matched else "UNVERIFIED_OBSERVATION",
        match.formatter,
        status,
        credit,
        receipt_sha,
    )


def _read(root: Path, relative: str, expected: str) -> bytes:
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        _refuse()
    raw = path.read_bytes()
    if _sha(raw) != expected:
        _refuse()
    return raw


def _phase(proof: dict[str, object], nodeid: str) -> str:
    if (
        _list(proof["collected_unique_nodeids"]) != [nodeid]
        or _list(proof["collection_errors"])
        or _list(proof["deselected"])
    ):
        _refuse()
    phases = [_dict(value) for value in _list(proof["phase_reports"])]
    if [(phase["nodeid"], phase["when"], phase["outcome"]) for phase in phases] != [
        (nodeid, "setup", "passed"),
        (nodeid, "call", "failed"),
        (nodeid, "teardown", "passed"),
    ]:
        _refuse()
    return _str(phases[1]["longrepr"])


def _failure(raw: bytes, nodeid: str) -> tuple[str, str]:
    try:
        tree = ET.fromstring(raw)
        cases, failures = list(tree.iter("testcase")), list(tree.iter("failure"))
        if (
            len(cases) != 1
            or len(failures) != 1
            or list(tree.iter("error"))
            or list(tree.iter("skipped"))
        ):
            _refuse()
        if cases[0].findall("failure") != failures:
            _refuse()
        if (
            cases[0].attrib["classname"].replace(".", "/") + ".py::" + cases[0].attrib["name"]
            != nodeid
        ):
            _refuse()
        return _str(failures[0].text), _str(failures[0].attrib["message"])
    except (ET.ParseError, KeyError):
        _refuse()


def observe_archive(root: Path) -> dict[str, object]:
    """Read only the six pinned archive bundles; output no original payloads."""
    root = root.resolve()
    aggregate = _json(
        _read(root, "six-once-only-first-oracle-observations-root-v1.json", _AGGREGATE)
    )
    pins = _json(_read(root, "evidence-pins-v1.json", _ORIGINAL_PINS))
    results: list[ObservationReceipt] = []
    for epoch, peer_path, peer_sha, ids in _GROUPS:
        peer = _json(_read(root, peer_path, peer_sha))
        terminal_raw = _read(
            root, epoch + "/terminal.json", _str(peer["root_announced_terminal_sha256"])
        )
        terminal = _json(terminal_raw)
        peer_rows = [_dict(value) for value in _list(peer["rows"])]
        for case_id in ids:
            row = next(value for value in peer_rows if value["case_id"] == case_id)
            artifacts = _dict(row["raw_artifacts"])
            bundle = {
                name: _read(
                    root, epoch + "/" + case_id + "/" + name, _str(artifacts[case_id + "/" + name])
                )
                for name in ("receipt.json", "proof.json", "junit.xml", "stdout.txt")
            }
            receipt, proof = _json(bundle["receipt.json"]), _json(bundle["proof.json"])
            case_rel = "mutants/" + case_id + "/case.json"
            case = _json(_read(root, case_rel, _str(pins[case_rel])))
            nodeid = _str(case["nodeid"])
            path, selected_name = nodeid.split("::", 1)
            selected_name = selected_name.split("[", 1)[0]
            source_rel = _str(case["source_relative"]) + "/" + path
            source_sha = _str(pins[source_rel])
            source = _read(root, source_rel, source_sha)
            _, line, formatter = next(value for value in _LAYOUT if value[0] == case_id)
            contract = CaseContract(
                case_id,
                path,
                source_sha,
                selected_name,
                _str(case["selected_test_AST_sha256"]),
                line,
                _str(_dict(case["first_oracle_rules"])["statement_fragment"]),
                formatter,
            )
            longrepr = _phase(proof, nodeid)
            xml_text, xml_message = _failure(bundle["junit.xml"], nodeid)
            vv = [
                (match.group(1).decode(), match.group(2).decode())
                for match in re.finditer(
                    rb"^(tests/[^\r\n]+?) (PASSED|FAILED)(?: \[\s*\d+%\])?\r?$",
                    bundle["stdout.txt"],
                    re.MULTILINE,
                )
            ]
            if (
                vv != [(nodeid, "FAILED")]
                or receipt["proof"] != proof
                or receipt["exit"] != 1
                or receipt["timed_out"] is not False
                or receipt["metadata_errors"] != []
            ):
                _refuse()
            credit = receipt["first_oracle_functional_kill"]
            expected_credit = case_id in _list(aggregate["official_credited_kills"])
            if type(credit) is not bool or credit is not expected_credit:
                _refuse()
            terminal_row = next(
                _dict(value)
                for value in _list(terminal["cases"])
                if _dict(value)["case_id"] == case_id
            )
            if (
                terminal_row["kill"] is not credit
                or terminal_row["classification"] != receipt["classification"]
                or _sha(bundle["receipt.json"]) != row["receipt_sha256"]
            ):
                _refuse()
            results.append(
                _project(
                    case_id,
                    observe_frame(contract, source, longrepr, xml_text, xml_message),
                    _str(receipt["classification"]),
                    credit,
                    _sha(bundle["receipt.json"]),
                )
            )
    return {
        "kind": "PINNED_FINITE_FORMATTER_OBSERVATIONS_NOT_OFFICIAL_RECLASSIFICATION",
        "aggregate_sha256": _AGGREGATE,
        "observed_bound_first_oracles": sum(
            result.semantic_status == "OBSERVED_BOUND_FIRST_ORACLE" for result in results
        ),
        "official_credits_copied": sum(result.official_credit_copied for result in results),
        "rows": [asdict(result) for result in results],
        "original_artifacts_modified": False,
        "product_or_mutation_runs": 0,
    }


def main() -> int:
    try:
        result = observe_archive(Path(__file__).resolve().parent.parent)
        print(json.dumps(result, sort_keys=True))
        return (
            0
            if result["observed_bound_first_oracles"] == 6
            and result["official_credits_copied"] == 3
            else 1
        )
    except (EvidenceError, KeyError, StopIteration, OSError, TypeError, ValueError):
        print('{"status":"EVIDENCE_REFUSED"}')
        return 2


if __name__ == "__main__":
    sys.exit(main())
