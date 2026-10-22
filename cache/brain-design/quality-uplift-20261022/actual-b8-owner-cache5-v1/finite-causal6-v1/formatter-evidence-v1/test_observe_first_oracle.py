"""Isolated stdlib tests; imports only the sibling metadata tool when released."""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any

_SPEC = importlib.util.spec_from_file_location(
    "finite_formatter_tool", Path(__file__).with_name("observe_first_oracle.py")
)
assert _SPEC is not None
assert _SPEC.loader is not None
tool: Any = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = tool
_SPEC.loader.exec_module(tool)


def fixture(case_id: str, formatter: str) -> tuple[Any, bytes, str, str]:
    line = {"BC01": 154, "BC02": 207, "BC06": 485}[case_id]
    prefix = "import pytest\nfrom trader_domain.brain_grounding import GroundingContractError\n"
    if formatter == "RAISES_NATIVE":
        source = (
            prefix
            + "\n" * (line - 4)
            + "def refused(action):\n    with pytest.raises(GroundingContractError) as caught:\n        action()\n\ndef test_case():\n    refused(lambda: None)\n"
        )
        statement = "with pytest.raises(GroundingContractError) as caught:"
        frame_name = "refused"
        message = "Failed: DID NOT RAISE GroundingContractError"
    else:
        source = prefix + "\n" * (line - 4) + "def test_case():\n    assert left is right\n"
        statement, frame_name = "assert left is right", "test_case"
        message = "assert 1 is 2" if formatter == "ASSERT_BARE" else "AssertionError: assert 1 is 2"
    raw = source.encode()
    tree = ast.parse(raw)
    selected = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "test_case"
    )
    contract = tool.CaseContract(
        case_id,
        "tests/test_case.py",
        hashlib.sha256(raw).hexdigest(),
        "test_case",
        hashlib.sha256(ast.dump(selected, include_attributes=False).encode()).hexdigest(),
        line,
        statement,
        formatter,
    )
    trace = f"tests/test_case.py:{line}: in {frame_name}\n    {statement}\nE   {message}"
    return contract, raw, trace, message


class FrameTests(unittest.TestCase):
    def test_three_recorded_families_match_without_computing_credit(self) -> None:
        for case, formatter in (
            ("BC01", "ASSERT_BARE"),
            ("BC02", "RAISES_NATIVE"),
            ("BC06", "ASSERT_CLASS_PREFIX"),
        ):
            with self.subTest(case=case):
                contract, raw, trace, message = fixture(case, formatter)
                result = tool.observe_frame(contract, raw, trace, trace, message)
                self.assertTrue(result.matched)
                self.assertEqual(result.reason, "BOUND_NATIVE_ORACLE")
                self.assertFalse(hasattr(result, "kill"))

    def test_source_hash_mismatch_refuses_before_source_parsing(self) -> None:
        contract, raw, trace, message = fixture("BC01", "ASSERT_BARE")
        result = tool.observe_frame(contract, raw + b"\n", trace, trace, message)
        self.assertEqual(result.reason, "SOURCE_HASH_MISMATCH")

    def test_selected_ast_mismatch_is_not_a_formatter_observation(self) -> None:
        contract, raw, trace, message = fixture("BC01", "ASSERT_BARE")
        result = tool.observe_frame(
            replace(contract, selected_ast_sha256="0" * 64), raw, trace, trace, message
        )
        self.assertEqual(result.reason, "SELECTED_AST_MISMATCH")

    def test_later_frame_wins_over_matching_oracle_text(self) -> None:
        contract, raw, trace, message = fixture("BC01", "ASSERT_BARE")
        trace += "\ntests/other.py:3: in other\n    fail()\nE   RuntimeError: later"
        self.assertEqual(
            tool.observe_frame(contract, raw, trace, trace, message).reason, "FINAL_FRAME_MISMATCH"
        )

    def test_wrong_final_line_cannot_be_repaired_by_a_later_statement_mention(self) -> None:
        contract, raw, trace, message = fixture("BC01", "ASSERT_BARE")
        trace = trace.replace(":154:", ":155:") + "\n" + contract.statement
        self.assertEqual(
            tool.observe_frame(contract, raw, trace, trace, message).reason, "FINAL_FRAME_MISMATCH"
        )

    def test_wrong_trace_header_is_not_accepted_from_an_error_hint(self) -> None:
        contract, raw, trace, message = fixture("BC01", "ASSERT_BARE")
        trace = (
            trace.replace("    assert left is right", "    other()")
            + "\nE hint: assert left is right"
        )
        self.assertEqual(
            tool.observe_frame(contract, raw, trace, trace, message).reason, "TRACE_HEADER_MISMATCH"
        )

    def test_xml_text_and_message_are_both_required(self) -> None:
        contract, raw, trace, message = fixture("BC01", "ASSERT_BARE")
        self.assertEqual(
            tool.observe_frame(contract, raw, trace, trace + "\n", message).reason,
            "XML_TEXT_MISMATCH",
        )
        self.assertEqual(
            tool.observe_frame(contract, raw, trace, trace, "assert 2 is 3").reason,
            "XML_MESSAGE_MISMATCH",
        )

    def test_assertion_prefix_variants_are_not_globally_interchangeable(self) -> None:
        for case, formatter in (("BC01", "ASSERT_BARE"), ("BC06", "ASSERT_CLASS_PREFIX")):
            contract, raw, trace, message = fixture(case, formatter)
            changed = (
                "AssertionError: " + message
                if formatter == "ASSERT_BARE"
                else message.removeprefix("AssertionError: ")
            )
            trace = trace.replace(message, changed)
            self.assertEqual(
                tool.observe_frame(contract, raw, trace, trace, changed).reason,
                "UNRECOGNIZED_FINITE_FORMAT",
            )

    def test_old_qualified_raises_spelling_stays_unrecognized_for_this_archive(self) -> None:
        contract, raw, trace, message = fixture("BC02", "RAISES_NATIVE")
        changed = (
            "Failed: DID NOT RAISE <class 'trader_domain.brain_grounding.GroundingContractError'>"
        )
        trace = trace.replace(message, changed)
        self.assertFalse(tool.observe_frame(contract, raw, trace, trace, changed).matched)

    def test_alias_import_is_not_the_native_exception_contract(self) -> None:
        contract, raw, trace, message = fixture("BC02", "RAISES_NATIVE")
        raw = raw.replace(
            b"import GroundingContractError", b"import GroundingContractError as Foreign"
        )
        contract = replace(contract, source_sha256=hashlib.sha256(raw).hexdigest())
        self.assertEqual(
            tool.observe_frame(contract, raw, trace, trace, message).reason,
            "NATIVE_RAISES_AST_MISMATCH",
        )

    def test_wrong_exception_with_same_trace_message_is_rejected(self) -> None:
        contract, raw, trace, message = fixture("BC02", "RAISES_NATIVE")
        raw = raw.replace(b"pytest.raises(GroundingContractError)", b"pytest.raises(ValueError)")
        contract = replace(contract, source_sha256=hashlib.sha256(raw).hexdigest())
        self.assertEqual(
            tool.observe_frame(contract, raw, trace, trace, message).reason,
            "NATIVE_RAISES_AST_MISMATCH",
        )

    def test_unknown_case_and_foreign_input_do_not_match(self) -> None:
        contract, raw, trace, message = fixture("BC01", "ASSERT_BARE")
        self.assertFalse(
            tool.observe_frame(
                replace(contract, case_id="BC99"), raw, trace, trace, message
            ).matched
        )
        self.assertFalse(
            tool.observe_frame(contract, bytearray(raw), trace, trace, message).matched
        )

    def test_semantic_match_preserves_both_official_credit_values(self) -> None:
        match = tool.FrameMatch(True, "BOUND_NATIVE_ORACLE", "ASSERT_BARE")
        for credit in (False, True):
            receipt = tool._project("BC01", match, "ORIGINAL_STATUS", credit, "a" * 64)
            self.assertIs(receipt.official_credit_copied, credit)
            self.assertEqual(receipt.official_status, "ORIGINAL_STATUS")
            self.assertEqual(receipt.semantic_status, "OBSERVED_BOUND_FIRST_ORACLE")
        with self.assertRaises(tool.EvidenceError):
            tool._project("BC01", match, "ORIGINAL_STATUS", 1, "a" * 64)


class BundleTests(unittest.TestCase):
    def test_duplicate_json_and_nonfinite_tokens_are_refused(self) -> None:
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b"{"):
            with self.subTest(raw=raw), self.assertRaises(tool.EvidenceError):
                tool._json(raw)

    def test_duplicate_phase_or_wrong_id_never_reaches_frame_matching(self) -> None:
        node = "tests/test_case.py::test_case"
        phases = [
            {"nodeid": node, "when": when, "outcome": outcome, "longrepr": "trace"}
            for when, outcome in (("setup", "passed"), ("call", "failed"), ("teardown", "passed"))
        ]
        proof = {
            "collected_unique_nodeids": [node],
            "collection_errors": [],
            "deselected": [],
            "phase_reports": phases,
        }
        self.assertEqual(tool._phase(proof, node), "trace")
        for changed in (
            [phases[0], phases[1], phases[1], phases[2]],
            [dict(phases[0], nodeid="wrong"), *phases[1:]],
        ):
            with self.assertRaises(tool.EvidenceError):
                tool._phase(dict(proof, phase_reports=changed), node)

    def test_wrong_xml_id_duplicate_failures_and_parser_error_are_refused(self) -> None:
        node = "tests/test_case.py::test_case"
        valid = b'<testsuite><testcase classname="tests.test_case" name="test_case"><failure message="message">trace</failure></testcase></testsuite>'
        self.assertEqual(tool._failure(valid, node), ("trace", "message"))
        for raw in (
            valid.replace(b'name="test_case"', b'name="wrong"'),
            valid.replace(b'<failure message="message">trace</failure>', b"").replace(
                b"</testsuite>",
                b'<failure message="message">trace</failure></testsuite>',
            ),
            valid.replace(b"</testcase>", b'<failure message="second">trace</failure></testcase>'),
            b"<",
        ):
            with self.subTest(raw=raw), self.assertRaises(tool.EvidenceError):
                tool._failure(raw, node)


if __name__ == "__main__":
    unittest.main()
