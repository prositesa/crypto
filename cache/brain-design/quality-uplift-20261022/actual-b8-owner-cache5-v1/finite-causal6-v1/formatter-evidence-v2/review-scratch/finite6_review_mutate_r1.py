"""Reviewer (round 2, test strength) mutation harness for DQ-FINITE6-MATCHER revision r1.

Mutates ONLY the reviewer overlay copy review-scratch/ov-r1/tools/native_variant_matcher.py,
never the engineer's source; the original bytes are restored in ``finally``. Every mutant here is
NEW relative to the 85 mutants of r1/mutation_harness.py (none repeats an old/new pair there).
For each mutant: the unit suite in ov-r1 (the r1 tests, plus any reviewer test file placed there)
and the read-only receipt pass on the real archive (no --write), so a survivor can be told apart
as "suite blind AND real receipt blind" (most serious) or "suite blind, real receipt changed".

Usage: python -I finite6_review_mutate_r1.py OUT.json [NAME ...]
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(
    r"C:/Users/NSDAA/CRYPTO/.cache/brain-design/quality-uplift-20261022/actual-b8-owner-cache5-v1"
    r"/finite-causal6-v1/formatter-evidence-v2/review-scratch"
)
OV = HERE / "ov-r1"
TARGET = OV / "tools" / "native_variant_matcher.py"
ARCHIVE = HERE.parent.parent  # finite-causal6-v1
VENV = r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
PY = r"C:/Python314/python.exe"
BASE_RECEIPT = "7630c4e0769c406a1b4a77bb5c14e9e54e28ee85fc8423fce2d7f36cd8181c0a"
R1_SHA = "bcbd669e0dce8a3e20888184378eb6f7fb5852a3b11402920858d9e6a981ba83"
ORIGINAL = TARGET.read_bytes()
assert hashlib.sha256(ORIGINAL).hexdigest() == R1_SHA
OUT = sys.argv[1] if len(sys.argv) > 1 else "mutation-results-r1.json"
ONLY = set(sys.argv[2:]) if len(sys.argv) > 2 else None

M: list[tuple[str, str, str]] = [
    # --- trace structure ------------------------------------------------------------------
    (
        "P01_final_frame_ignores_function_name",
        'if not frames or lines[frames[-1]] != f"{contract.test_path}:{contract.line}: in '
        '{frame_name}":',
        "if not frames or not lines[frames[-1]].startswith("
        'f"{contract.test_path}:{contract.line}: in "):',
    ),
    (
        "P02_final_frame_ignores_test_path",
        'if not frames or lines[frames[-1]] != f"{contract.test_path}:{contract.line}: in '
        '{frame_name}":',
        'if not frames or not lines[frames[-1]].endswith(f":{contract.line}: in {frame_name}"):',
    ),
    (
        "P03_final_frame_ignores_line",
        'if not frames or lines[frames[-1]] != f"{contract.test_path}:{contract.line}: in '
        '{frame_name}":',
        "if not frames or not (lines[frames[-1]].startswith(contract.test_path + \":\") and "
        'lines[frames[-1]].endswith(f": in {frame_name}")):',
    ),
    (
        "P04_trace_statement_substring_only",
        "if not rest or rest[0].strip() != contract.statement:",
        "if not rest or contract.statement not in rest[0]:",
    ),
    (
        "P05_frame_regex_search_not_fullmatch",
        "frames = [index for index, line in enumerate(lines) if _FRAME.fullmatch(line)]",
        "frames = [index for index, line in enumerate(lines) if _FRAME.search(line)]",
    ),
    # --- source structure -----------------------------------------------------------------
    (
        "P06_helper_call_any_call",
        "if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "
        "_RAISES_HELPER",
        "if isinstance(n, ast.Call)",
    ),
    (
        "P07_grounding_import_may_be_absent",
        "if [ast_sha256(n) for n in imports] != [expected_import] or [",
        "if any(ast_sha256(n) != expected_import for n in imports) or [",
    ),
    (
        "P08_selected_name_keeps_param_id",
        'selected_name=selected.split("[", 1)[0],',
        "selected_name=selected,",
    ),
    (
        "P09_valid_ignores_contract_text_fields",
        "return all(type(item) is str for item in (*fields, *texts)) and type(contract.line) is int",
        "return all(type(item) is str for item in texts) and type(contract.line) is int",
    ),
    # --- format ---------------------------------------------------------------------------
    (
        "P10_class_prefixed_assert_without_space",
        'if xml_message.startswith(_CLASS_PREFIX + "assert "):',
        'if xml_message.startswith(_CLASS_PREFIX + "assert"):',
    ),
    (
        "P11_legacy_v3_assert_prefix_without_space",
        'return [] if xml_message.startswith("assert ") else ["assert_message_prefix"]',
        'return [] if xml_message.startswith("assert") else ["assert_message_prefix"]',
    ),
    # --- totals (drive receipt_complete) ---------------------------------------------------
    (
        "P12_totals_kill_count_constant",
        '"official_credited_kill_count": sum(\n'
        '            row["official_first_oracle_functional_kill"] is True for row in rows\n'
        "        ),",
        '"official_credited_kill_count": len(OFFICIAL_CREDITED),',
    ),
    (
        "P13_totals_native_matches_all_rows",
        '"artifact_only_native_matches": sum(\n'
        '            row["artifact_only_classification"] == ARTIFACT_MATCH for row in rows\n'
        "        ),",
        '"artifact_only_native_matches": len(rows),',
    ),
    (
        "P14_totals_legacy_reproduces_all_rows",
        '"legacy_replay_reproduces_official": sum(\n'
        '            row["legacy_replay_reproduces_official"] is True for row in rows\n'
        "        ),",
        '"legacy_replay_reproduces_official": len(rows),',
    ),
    (
        "P15_totals_zero_matches_lists_every_zero",
        'row["case_id"] for row in rows if row["artifact_only_match_on_official_zero"] is True',
        'row["case_id"] for row in rows if row["official_first_oracle_functional_kill"] is False',
    ),
    (
        "P16_unchanged_call_site_constant",
        '"original_artifacts_unchanged_after_pass": reader.unchanged(),',
        '"original_artifacts_unchanged_after_pass": True,',
    ),
    # --- receipt row / pin content ---------------------------------------------------------
    (
        "P17_row_receipt_sha_is_proof_sha",
        '"official_receipt_sha256": files.receipt_sha256,',
        '"official_receipt_sha256": files.proof_sha256,',
    ),
    (
        "P18_row_xml_message_sha_of_xml_text",
        '"xml_message_sha256": sha256_hex(files.xml_message.encode()),',
        '"xml_message_sha256": sha256_hex(files.xml_text.encode()),',
    ),
    (
        "P19_row_longrepr_sha_of_xml_message",
        '"longrepr_sha256": sha256_hex(files.longrepr.encode()),',
        '"longrepr_sha256": sha256_hex(files.xml_message.encode()),',
    ),
    (
        "P20_row_legacy_rule_hard_coded_v3",
        '"legacy_rule": epoch.legacy_rule,\n            "legacy_rejected_by"',
        '"legacy_rule": LEGACY_V3,\n            "legacy_rejected_by"',
    ),
    (
        "P21_phase_pin_proof_sha_is_receipt_sha",
        '"proof_sha256": files.proof_sha256,',
        '"proof_sha256": files.receipt_sha256,',
    ),
    (
        "P22_phase_pin_when_constant",
        '"when": entry.get("when"),',
        '"when": "call",',
    ),
    # --- plan / peer uniqueness -------------------------------------------------------------
    (
        "P23_plan_contract_ignores_path_and_sha",
        'declared = (\n        official.get("path"),\n        official.get("sha256"),\n',
        "declared = (\n        contract.test_path,\n        contract.test_sha256,\n",
    ),
    (
        "P24_plan_case_duplicates_allowed",
        '    chosen = [entry for entry in entries if entry.get("id") == case_id]\n'
        "    if len(chosen) != 1:",
        '    chosen = [entry for entry in entries if entry.get("id") == case_id]\n'
        "    if not chosen:",
    ),
    (
        "P25_peer_row_duplicates_allowed",
        '    chosen = [row for row in peer_rows if row.get("case_id") == case_id]\n'
        "    if len(chosen) != 1:",
        '    chosen = [row for row in peer_rows if row.get("case_id") == case_id]\n'
        "    if not chosen:",
    ),
    # --- proof / junit shape ------------------------------------------------------------------
    (
        "P26_collected_nodeids_not_checked",
        '        _arr(proof.get("collected_unique_nodeids")) != [nodeid]\n'
        '        or _arr(proof.get("collection_errors"))',
        '        _arr(proof.get("collection_errors"))',
    ),
    (
        "P27_collection_errors_not_checked",
        '        or _arr(proof.get("collection_errors"))\n',
        "",
    ),
    (
        "P28_junit_error_elements_ignored",
        '        or list(tree.iter("error"))\n',
        "",
    ),
    (
        "P29_junit_skipped_elements_ignored",
        '        or list(tree.iter("skipped"))\n',
        "",
    ),
    (
        "P30_junit_failure_count_unchecked",
        "        or len(failures) != 1\n",
        "",
    ),
    (
        "P31_junit_testcase_count_unchecked",
        "        len(cases) != 1\n        or len(failures) != 1",
        "        len(failures) != 1",
    ),
    (
        "P32_junit_missing_message_accepted",
        "if identity != nodeid or text is None or message is None:",
        "if identity != nodeid or text is None:",
    ),
    (
        "P33_receipt_exact_json_not_checked",
        '    _exact_json(bundle["receipt.json"], receipt)\n',
        "",
    ),
    (
        "P34_platform_any_python",
        r'rb"^platform linux -- Python 3\.14\.8, pytest-',
        r'rb"^platform linux -- Python [0-9.]+, pytest-',
    ),
    # --- raised-class definition -------------------------------------------------------------
    (
        "P35_defines_class_alias_only",
        "(isinstance(node, ast.alias) and (node.asname or node.name) == name)",
        "(isinstance(node, ast.alias) and node.asname == name)",
    ),
    (
        "P36_defines_class_counts_loads_as_rebinds",
        "(isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Store))",
        "(isinstance(node, ast.Name) and node.id == name)",
    ),
    # --- CLI ----------------------------------------------------------------------------------
    (
        "P37_output_name_prefix_match",
        "if not _OUTPUT_NAME.fullmatch(name):",
        "if not _OUTPUT_NAME.match(name):",
    ),
    (
        "P38_main_exit_always_complete",
        "return EXIT_COMPLETE if complete else EXIT_INCOMPLETE",
        "return EXIT_COMPLETE",
    ),
    (
        "P39_main_status_always_complete",
        '"status": "COMPLETE" if complete else "INCOMPLETE",',
        '"status": "COMPLETE",',
    ),
    (
        "P40_main_receipt_body_unsorted",
        'body = (json.dumps(receipt, indent=2, sort_keys=True) + "\\n").encode()',
        'body = (json.dumps(receipt, indent=2) + "\\n").encode()',
    ),
    (
        "P41_main_write_skipped",
        '        with target.open("xb") as handle:\n            handle.write(body)\n',
        "        pass\n",
    ),
    (
        "P42_main_catches_only_value_error",
        "    except (OSError, ValueError):\n        _emit",
        "    except ValueError:\n        _emit",
    ),
]


def run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> tuple[int, str]:
    proc = subprocess.run(
        cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=600, check=False
    )
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return proc.returncode, lines[-1] if lines else "(no stdout) " + proc.stderr[-300:]


def unit() -> tuple[int, str]:
    env = dict(os.environ)
    env["TEMP"] = env["TMP"] = str(HERE / "r1tmp")
    cmd = [
        VENV,
        "-m",
        "pytest",
        "-p",
        "no:cacheprovider",
        "-q",
        f"--basetemp={HERE / 'r1bt'}",
        "tests/unit/finite6_cache",
    ]
    return run(cmd, OV, env)


def receipt() -> tuple[int, str]:
    code, last = run([PY, "-I", "-B", str(TARGET), str(ARCHIVE)], HERE)
    try:
        doc = json.loads(last)
    except ValueError:
        return code, "NOT_JSON:" + last[-200:]
    return code, str(doc.get("receipt_sha256") or doc.get("status")) + "/" + str(doc.get("status"))


def main() -> int:
    text = ORIGINAL.decode()
    results: dict[str, object] = {}
    results["_baseline"] = {"unit": unit(), "receipt": receipt()}
    print("baseline", results["_baseline"], flush=True)
    try:
        for name, old, new in M:
            if ONLY is not None and name not in ONLY:
                continue
            count = text.count(old)
            if count != 1:
                results[name] = {"pattern_count": count}
                print(name, "PATTERN", count, flush=True)
                continue
            TARGET.write_bytes(text.replace(old, new).encode())
            u_exit, u_tail = unit()
            r_exit, r_val = receipt()
            TARGET.write_bytes(ORIGINAL)
            results[name] = {
                "old": old,
                "new": new,
                "unit_exit": u_exit,
                "unit_killed": u_exit != 0,
                "unit_tail": u_tail,
                "receipt_exit": r_exit,
                "receipt": r_val,
                "receipt_changed": not r_val.startswith(BASE_RECEIPT + "/"),
            }
            print(name, "KILLED" if u_exit else "SURVIVED", u_tail, r_exit, r_val, flush=True)
    finally:
        TARGET.write_bytes(ORIGINAL)
    restored = hashlib.sha256(TARGET.read_bytes()).hexdigest()
    rows = {k: v for k, v in results.items() if not k.startswith("_")}
    doc = {
        "matcher_sha256": R1_SHA,
        "restored_sha256": restored,
        "mutants": len(rows),
        "survivors": sorted(k for k, v in rows.items() if not v.get("unit_killed")),
        "results": results,
    }
    (HERE / OUT).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: doc[k] for k in ("mutants", "survivors", "restored_sha256")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
