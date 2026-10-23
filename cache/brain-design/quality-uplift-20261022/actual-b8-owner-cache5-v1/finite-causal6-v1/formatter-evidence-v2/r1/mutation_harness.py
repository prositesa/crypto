"""Reproducible mutation check of the finite6 matcher's unit suite (author, revision r1).

Every mutant is listed below with its exact old and new text, so the run can be repeated and
inspected. Origins: ``r0-name`` mutants are RECONSTRUCTED from the twelve r0 mutant names only
(the r0 definitions were not kept); ``review`` mutants are the different-peer reviewer's
(review-scratch/finite6_review_mutate.py), re-targeted at the r1 text where that text changed;
``r1`` mutants cover the r1 changes. Each mutant replaces exactly one occurrence in the OVERLAY
copy of the matcher (never the cache source); the original bytes are restored in ``finally``.

For each mutant: the unit suite (Windows venv pytest), the read-only receipt pass on the real
archive, and, for archive-level mutants, the semantic part of the archive-copy tamper check.
A mutant is KILLED when the unit suite fails.

Usage: python -I mutation_harness.py OVERLAY ARCHIVE RECEIPT SCRATCH OUT
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence

VENV_PYTHON: Final = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
PY314: Final = "C:/Python314/python.exe"
TIMEOUT: Final = 600
ARGUMENTS: Final = 5


@dataclass(frozen=True)
class Mutant:
    name: str
    origin: str
    old: str
    new: str
    archive_level: bool = False


MUTANTS: Final = (
    # --- r0 names, reconstructed (M01 and M09 are the reviewer's controls C01 and C02) -------
    Mutant(
        "M01_repr_rule_always_bare",
        "r0-name",
        "return ASSERT_BARE if shown.startswith(_ASSERT_REPR_START) else ASSERT_CLASS_PREFIXED",
        "return ASSERT_BARE",
    ),
    Mutant(
        "M02_raises_accepts_qualified_legacy_form",
        "r0-name",
        'if xml_message != f"Failed: DID NOT RAISE {raised_name}":',
        'if xml_message not in {f"Failed: DID NOT RAISE {raised_name}", '
        "f\"Failed: DID NOT RAISE <class '{_RAISES_MODULE}.{raised_name}'>\"}:",
    ),
    Mutant(
        "M03_no_E_block_equals_xml_message",
        "r0-name",
        '    if "\\n".join(line[len(_E_MARK) :] for line in rest) != xml_message:\n'
        '        _fail("XML_MESSAGE_MISMATCH")\n',
        "",
    ),
    Mutant(
        "M04_assert_may_sit_outside_selected_test",
        "r0-name",
        "    if not any(inner is node for inner in ast.walk(selected)):\n"
        '        _fail("ASSERT_OUTSIDE_SELECTED_TEST")\n',
        "",
    ),
    Mutant(
        "M05_legacy_v1_any_fragment",
        "r0-name",
        "return sorted(key for key, fragment in fragments.items() if fragment not in longrepr)",
        "return [] if any(f in longrepr for f in fragments.values()) else sorted(fragments)",
    ),
    Mutant(
        "M06_row_relabels_official_credit",
        "r0-name",
        '"official_first_oracle_functional_kill": official_kill,',
        '"official_first_oracle_functional_kill": official_kill or verdict.matched,',
    ),
    Mutant(
        "M07_no_repr_rule_check",
        "r0-name",
        "    if predicted_assert_variant(message) != observed:\n"
        '        _fail("ASSERT_PREFIX_CONTRADICTS_REPR_RULE")\n',
        "",
    ),
    Mutant(
        "M08_no_final_frame_identity",
        "r0-name",
        'if not frames or lines[frames[-1]] != f"{contract.test_path}:{contract.line}: in '
        '{frame_name}":',
        "if not frames:",
    ),
    Mutant(
        "M09_no_xml_text_check",
        "r0-name",
        '    if xml_text != longrepr:\n        _fail("XML_TEXT_MISMATCH")\n',
        "",
    ),
    Mutant(
        "M10_layout_ignores_line_and_family",
        "r0-name",
        "if FINITE_LAYOUT.get(contract.case_id) != (contract.family, contract.line):",
        "if contract.case_id not in FINITE_LAYOUT:",
    ),
    Mutant(
        "M11_complete_ignores_unchanged",
        "r0-name",
        '        and receipt.get("original_artifacts_unchanged_after_pass") is True\n',
        "",
    ),
    Mutant(
        "M12_no_selected_test_helper_call",
        "r0-name",
        '    if not calls:\n        _fail("SELECTED_TEST_SKIPS_HELPER")\n',
        "",
    ),
    # --- reviewer: pure matcher ------------------------------------------------------------
    Mutant(
        "R01_valid_no_source_bytes_check",
        "review",
        "if type(contract) is not OracleContract or type(source) is not bytes:",
        "if type(contract) is not OracleContract:",
    ),
    Mutant(
        "R02_valid_checks_only_longrepr",
        "review",
        "for item in (*fields, *texts))",
        "for item in (*fields, texts[0]))",
    ),
    Mutant(
        "R03_assert_line_filter_removed",
        "review",
        "isinstance(n, ast.Assert) and n.lineno == contract.line]",
        "isinstance(n, ast.Assert)]",
    ),
    Mutant(
        "R04_raises_with_block_removed",
        "review",
        "        not isinstance(first, ast.With)\n        or first.lineno != contract.line\n"
        "        or ast_sha256(first) != ast_sha256(ast.parse(_RAISES_WITH).body[0])\n",
        "        False\n",
    ),
    Mutant(
        "R05_raises_with_lineno_removed",
        "review",
        "        or first.lineno != contract.line\n",
        "",
    ),
    Mutant(
        "R06_raises_with_ast_removed",
        "review",
        "        or ast_sha256(first) != ast_sha256(ast.parse(_RAISES_WITH).body[0])\n",
        "",
    ),
    Mutant(
        "R07_pytest_import_check_removed",
        "review",
        "[ast_sha256(n) for n in imports] != [expected_import] or [\n"
        "        ast_sha256(n) for n in pytest_imports\n    ] != [expected_pytest]",
        "[ast_sha256(n) for n in imports] != [expected_import]",
    ),
    Mutant(
        "R08_raises_statement_check_removed",
        "review",
        "if segment is None or segment.splitlines()[0].strip() != contract.statement:",
        "if segment is None:",
    ),
    Mutant(
        "R09_invalid_source_not_caught",
        "review",
        "    except (UnicodeDecodeError, SyntaxError, ValueError):\n"
        '        _fail("INVALID_SOURCE")',
        '    except UnicodeDecodeError:\n        _fail("INVALID_SOURCE")',
    ),
    Mutant(
        "R10_no_frames_guard_removed",
        "review",
        "if not frames or lines[frames[-1]]",
        "if lines[frames[-1]]",
    ),
    Mutant(
        "R13_empty_error_block_guard_removed",
        "review",
        "if not rest or not all(line.startswith(_E_MARK)",
        "if not all(line.startswith(_E_MARK)",
    ),
    Mutant(
        "R14_statement_rest_guard_removed",
        "review",
        "if not rest or rest[0].strip() != contract.statement:",
        "if rest[0].strip() != contract.statement:",
    ),
    Mutant(
        "R15_bare_prefix_without_space",
        "review",
        'elif xml_message.startswith("assert "):',
        'elif xml_message.startswith("assert"):',
    ),
    Mutant(
        "R16_legacy_v3_raises_message_not_required",
        "review",
        "        xml_message == _LEGACY_V3_RAISES_MESSAGE\n        and bool(lines)",
        "        bool(lines)",
    ),
    Mutant(
        "R17_legacy_v3_raises_last_line_not_required",
        "review",
        "        and lines[-1] == _E_MARK + xml_message\n",
        "",
    ),
    Mutant(
        "R18_legacy_v3_raises_class_in_longrepr_not_required",
        "review",
        '        and fragments["class_fragment"] in longrepr\n',
        "",
    ),
    Mutant(
        "R19_legacy_v12_unsorted",
        "review",
        "return sorted(key for key, fragment",
        "return list(key for key, fragment",
    ),
    Mutant(
        "R20_complete_ignores_case_count",
        "review",
        'totals.get("executed_once_only_cases") == six\n        and ',
        "",
    ),
    Mutant(
        "R21_complete_ignores_native_matches",
        "review",
        '        and totals.get("artifact_only_native_matches") == six\n',
        "",
    ),
    Mutant(
        "R22_complete_ignores_legacy_replay",
        "review",
        '        and totals.get("legacy_replay_reproduces_official") == six\n',
        "",
    ),
    # --- reviewer: archive reader ----------------------------------------------------------
    Mutant(
        "A01_reader_hash_check_removed",
        "review",
        "if digest != expected or self.reads.setdefault(relative, digest) != digest:",
        "if self.reads.setdefault(relative, digest) != digest:",
    ),
    Mutant(
        "A02_reader_containment_removed",
        "review",
        "if not path.is_relative_to(self.root) or not path.is_file():",
        "if not path.is_file():",
    ),
    Mutant(
        "A03_unchanged_always_true",
        "review",
        "    def unchanged(self) -> bool:\n        return all(",
        "    def unchanged(self) -> bool:\n        return True or all(",
    ),
    Mutant(
        "A04_exact_json_noop",
        "review",
        'if (json.dumps(value, indent=2) + "\\n").encode() != raw:',
        "if False:",
    ),
    Mutant(
        "A05_duplicate_keys_accepted",
        "review",
        "        if key in result:\n            _refuse()",
        "        if False:\n            _refuse()",
    ),
    Mutant(
        "A06_receipt_and_stdout_proof_not_compared",
        "review",
        '        receipt.get("proof") != proof\n        or printed != proof\n        or junit',
        "        junit",
    ),
    Mutant(
        "A07_junit_bytes_not_compared",
        "review",
        '        or junit != bundle["junit.xml"]\n',
        "",
    ),
    Mutant(
        "A08_pytest_version_and_verbose_not_checked",
        "review",
        'if versions != [PYTEST_VERSION] or verbose != [(nodeid, "FAILED")]:',
        "if False:",
    ),
    Mutant(
        "A09_receipt_first_oracle_longrepr_not_checked",
        "review",
        '        or receipt.get("first_oracle_longrepr") != longrepr\n',
        "",
    ),
    Mutant(
        "A10_junit_identity_not_checked",
        "review",
        "if identity != nodeid or text is None",
        "if text is None",
    ),
    Mutant(
        "A11_phase_shape_not_checked",
        "review",
        "if shape != expected or any(set(report)",
        "if any(set(report)",
    ),
    Mutant(
        "A12_defines_class_ignores_rebinds",
        "review",
        "return len(classes) == 1 and not rebinds",
        "return len(classes) == 1",
    ),
    Mutant(
        "A13_defines_class_always_true",
        "review",
        "return len(classes) == 1 and not rebinds",
        "return True",
    ),
    Mutant(
        "A14_terminal_receipt_sha_not_checked",
        "review",
        '        or chosen[0].get("receipt_sha256") != files.receipt_sha256\n',
        "",
    ),
    Mutant(
        "A15_official_plan_contract_not_compared",
        "review",
        "    if declared != (contract.test_path, contract.test_sha256, contract.line, "
        "contract.statement):\n        _refuse()\n",
        "",
        archive_level=True,
    ),
    Mutant(
        "A16_phase_pin_hash_changed",
        "review",
        '"report_canonical_sha256": canonical_sha256(entry),',
        '"report_canonical_sha256": sha256_hex(json.dumps(entry).encode()),',
    ),
    Mutant(
        "A17_control_source_pin_not_checked",
        "review",
        "    if control_pins.get(contract.test_path) != contract.test_sha256:\n        _refuse()\n",
        "",
        archive_level=True,
    ),
    Mutant(
        "A18_legacy_kill_ignores_v3_structure",
        "review",
        "    return rule != LEGACY_V3 or verdict.matched or verdict.reason in _FORMAT_REASONS",
        "    return True",
    ),
    Mutant(
        "A19_aggregate_lists_not_checked",
        "review",
        '    if (\n        _texts(aggregate.get("official_credited_kills"))',
        '    if False and (\n        _texts(aggregate.get("official_credited_kills"))',
        archive_level=True,
    ),
    Mutant(
        "A20_terminal_pin_not_checked",
        "review",
        '    if terminal_pins.get(directory.replace("/", "\\\\") + "\\\\terminal.json") != sha:',
        "    if False:",
        archive_level=True,
    ),
    Mutant(
        "A21_output_overwrite_allowed",
        "review",
        "return None if target.exists() else target",
        "return target",
    ),
    Mutant(
        "A22_stdout_result_line_any_count",
        "review",
        "    if len(lines) != 1:\n        _refuse()\n    printed",
        "    if not lines:\n        _refuse()\n    printed",
    ),
    Mutant(
        "A23_bundle_set_not_checked",
        "review",
        'if set(artifacts) != {f"{case_id}/{name}" for name in _BUNDLE}:',
        "if False:",
    ),
    Mutant(
        "A24_official_facts_kill_not_cross_checked",
        "review",
        '        or chosen[0].get("kill") is not kill\n',
        "",
    ),
    Mutant(
        "A25_junit_failure_parent_not_checked",
        "review",
        '        or cases[0].findall("failure") != failures\n',
        "",
    ),
    # --- r1: the changes of this revision and the checks they made reachable ---------------
    Mutant(
        "N01_legacy_v2_assert_branch_replayed_as_fragments",
        "r1",
        '    if rule == LEGACY_V2 and fragments.get("class_fragment") == "AssertionError":\n'
        "        _refuse()\n",
        "",
    ),
    Mutant(
        "N02_caret_admits_tilde",
        "r1",
        '_CARET: Final = re.compile(r" {5,}\\^+")',
        '_CARET: Final = re.compile(r" {5,}[\\^~]+")',
    ),
    Mutant(
        "N03_caret_any_indent",
        "r1",
        '_CARET: Final = re.compile(r" {5,}\\^+")',
        '_CARET: Final = re.compile(r" *\\^+")',
    ),
    Mutant(
        "N04_caret_trailing_spaces",
        "r1",
        '_CARET: Final = re.compile(r" {5,}\\^+")',
        '_CARET: Final = re.compile(r" {5,}\\^+ *")',
    ),
    Mutant(
        "N05_caret_lines_repeated",
        "r1",
        "    if rest and _CARET.fullmatch(rest[0]):",
        "    while rest and _CARET.fullmatch(rest[0]):",
    ),
    Mutant(
        "N06_control_module_pin_not_checked",
        "r1",
        "    if module_sha256 is not None and control_pins.get(_RAISES_MODULE_PATH) != "
        "module_sha256:\n        _refuse()\n",
        "",
        archive_level=True,
    ),
    Mutant(
        "N07_control_case_json_not_checked",
        "r1",
        '    if reader.reads[control + "case.json"] != pins.get(case_rel):\n        _refuse()\n',
        "",
        archive_level=True,
    ),
    Mutant(
        "N08_module_sha_never_passed",
        "r1",
        "        None if module is None else sha256_hex(module),",
        "        None,",
        archive_level=True,
    ),
    Mutant(
        "N09_defines_class_skipped",
        "r1",
        "    if module is not None and not _defines_class(module, _RAISES_CLASS):",
        "    if False:",
        archive_level=True,
    ),
    Mutant(
        "N10_terminal_pin_call_removed",
        "r1",
        "        _check_terminal_pin(terminal_pins, epoch.directory, terminal_sha)\n",
        "",
        archive_level=True,
    ),
    Mutant(
        "N11_aggregate_check_bypassed",
        "r1",
        "    terminal_pins = _check_aggregate(reader.document(*aggregate))",
        '    terminal_pins = _obj(reader.document(*aggregate).get("terminal_pins"))',
        archive_level=True,
    ),
    Mutant(
        "N12_legacy_rule_hard_coded_v3",
        "r1",
        "    rejected = legacy_rejections(epoch.legacy_rule, rules,",
        "    rejected = legacy_rejections(LEGACY_V3, rules,",
        archive_level=True,
    ),
    Mutant(
        "N13_plan_agreement_skipped",
        "r1",
        "    plan_agrees = _plan_contract_agrees(_official_contract(plan, case_id), contract)",
        "    plan_agrees = True",
        archive_level=True,
    ),
    Mutant(
        "N14_format_reasons_drop_repr_rule",
        "r1",
        '        "ASSERT_PREFIX_CONTRADICTS_REPR_RULE",\n    }\n)',
        "    }\n)",
    ),
    Mutant(
        "N15_official_classification_name_not_tied_to_kill",
        "r1",
        "        or (classification == OFFICIAL_KILL_CLASSIFICATION) is not kill\n",
        "",
    ),
    Mutant(
        "N16_official_kill_not_tied_to_credited_list",
        "r1",
        "        or kill is not (case_id in OFFICIAL_CREDITED)\n",
        "",
    ),
    Mutant(
        "N17_terminal_classification_not_compared",
        "r1",
        '        or chosen[0].get("classification") != classification\n',
        "",
    ),
    Mutant(
        "N18_receipt_exit_not_checked",
        "r1",
        '        or receipt.get("exit") != 1\n',
        "",
    ),
    Mutant(
        "N19_receipt_timed_out_not_checked",
        "r1",
        '        or receipt.get("timed_out") is not False\n',
        "",
    ),
    Mutant(
        "N20_receipt_metadata_errors_not_checked",
        "r1",
        '        or receipt.get("metadata_errors") != []\n',
        "",
    ),
    Mutant(
        "N21_receipt_later_credit_not_checked",
        "r1",
        '        or receipt.get("later_assertions_credit") is not False\n',
        "",
    ),
    Mutant(
        "N22_receipt_case_id_not_checked",
        "r1",
        '        receipt.get("case_id") != case_id\n        or receipt.get("exit")',
        '        receipt.get("exit")',
    ),
    Mutant(
        "N23_stdout_proof_not_compared",
        "r1",
        "        or printed != proof\n",
        "",
    ),
    Mutant(
        "N24_junit_sha_not_compared",
        "r1",
        '        or sha256_hex(junit) != proof.get("junit_raw_sha256")\n',
        "",
    ),
    Mutant(
        "N25_peer_receipt_sha_not_compared",
        "r1",
        '        or sha256_hex(bundle["receipt.json"]) != peer_row.get("receipt_sha256")\n',
        "",
    ),
    Mutant(
        "N26_deselected_not_checked",
        "r1",
        '        or _arr(proof.get("deselected"))\n',
        "",
    ),
    Mutant(
        "N27_phase_keys_not_checked",
        "r1",
        "    if shape != expected or any(set(report) != _PHASE_KEYS for report in reports):",
        "    if shape != expected:",
    ),
    Mutant(
        "N28_legacy_kill_call_site_ignores_structure",
        "r1",
        "        legacy_kill=legacy_replay_kill(epoch.legacy_rule, rejected, verdict),",
        "        legacy_kill=not rejected,",
        archive_level=True,
    ),
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _run(command: list[str], cwd: Path, env: dict[str, str] | None = None) -> tuple[int, str]:
    proc = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=TIMEOUT,
        check=False,
    )
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return proc.returncode, lines[-1] if lines else "(no stdout)"


def _unit(overlay: Path, scratch: Path) -> tuple[int, str]:
    env = dict(os.environ)
    env["TEMP"] = env["TMP"] = str(scratch / "tmp")
    command = [
        VENV_PYTHON,
        "-m",
        "pytest",
        "-p",
        "no:cacheprovider",
        "-q",
        f"--basetemp={scratch / 'bt'}",
        "tests/unit/finite6_cache",
    ]
    return _run(command, overlay, env)


def _receipt(target: Path, archive: Path, scratch: Path) -> tuple[int, str]:
    code, last = _run([PY314, "-I", "-B", str(target), str(archive)], scratch)
    try:
        document = json.loads(last)
    except ValueError:
        return code, "NOT_JSON"
    return code, str(document.get("receipt_sha256") or document.get("status"))


def _tamper(overlay: Path, archive: Path, receipt: Path, scratch: Path) -> int:
    command = [
        PY314,
        "-B",
        "-m",
        "tools.finite6_archive_tamper_check",
        str(archive),
        str(receipt),
        str(scratch / "arch-copy"),
        str(scratch / "tamper-last.json"),
        "--no-flips",
    ]
    return _run(command, overlay)[0]


def _measure(
    overlay: Path, archive: Path, receipt: Path, scratch: Path, *, archive_level: bool
) -> dict[str, object]:
    target = overlay / "tools" / "native_variant_matcher.py"
    unit_exit, unit_tail = _unit(overlay, scratch)
    receipt_exit, receipt_value = _receipt(target, archive, scratch)
    result: dict[str, object] = {
        "unit_exit": unit_exit,
        "unit_tail": unit_tail,
        "receipt_exit": receipt_exit,
        "receipt": receipt_value,
    }
    if archive_level:
        result["tamper_exit"] = _tamper(overlay, archive, receipt, scratch)
    return result


def main(argv: Sequence[str]) -> int:
    """Run the baseline and every mutant; write OUT; exit 0 when every mutant is killed."""
    if len(argv) != ARGUMENTS:
        print(__doc__)
        return 2
    overlay, archive, receipt, scratch, out = (Path(value) for value in argv)
    base_receipt = _sha(receipt.read_bytes())
    target = overlay / "tools" / "native_variant_matcher.py"
    original = target.read_bytes()
    text = original.decode()
    baseline = _measure(overlay, archive, receipt, scratch, archive_level=True)
    rows: list[dict[str, object]] = []
    try:
        for mutant in MUTANTS:
            row: dict[str, object] = asdict(mutant)
            count = text.count(mutant.old)
            row["pattern_count"] = count
            if count == 1:
                target.write_bytes(text.replace(mutant.old, mutant.new).encode())
                row.update(
                    _measure(overlay, archive, receipt, scratch, archive_level=mutant.archive_level)
                )
                row["unit_killed"] = row["unit_exit"] != 0
                row["receipt_changed"] = row["receipt"] != base_receipt
                target.write_bytes(original)
            rows.append(row)
            print(mutant.name, {k: row.get(k) for k in ("unit_killed", "receipt", "tamper_exit")})
    finally:
        target.write_bytes(original)
    killed = [row["name"] for row in rows if row.get("unit_killed") is True]
    survivors = [row["name"] for row in rows if row.get("unit_killed") is not True]
    document = {
        "matcher_sha256": _sha(original),
        "restored_sha256": _sha(target.read_bytes()),
        "base_receipt_sha256": base_receipt,
        "baseline": baseline,
        "mutants": len(rows),
        "killed_by_unit_suite": len(killed),
        "survivors": survivors,
        "rows": rows,
    }
    out.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: document[k] for k in ("mutants", "killed_by_unit_suite", "survivors")}))
    return 0 if not survivors and baseline["unit_exit"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
