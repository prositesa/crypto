"""Reviewer mutation harness (test strength) for DQ-FINITE6-MATCHER; mutates the review overlay copy only."""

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
OV = HERE / "ov"
TARGET = OV / "tools" / "native_variant_matcher.py"
ARCHIVE = HERE.parent.parent  # finite-causal6-v1
VENV = r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
PY = r"C:/Python314/python.exe"
BASE_RECEIPT = "7630c4e0769c406a1b4a77bb5c14e9e54e28ee85fc8423fce2d7f36cd8181c0a"
ORIGINAL = TARGET.read_bytes()
assert hashlib.sha256(ORIGINAL).hexdigest() == (
    "3acb24ae411b1ca6eec4f9937e7c4493ac9ca0c49489bbb1ce381a510da04485"
)
ONLY = set(sys.argv[2:]) if len(sys.argv) > 2 else None
OUT = sys.argv[1] if len(sys.argv) > 1 else "mutation-results.json"

M: list[tuple[str, str, str]] = [
    # --- controls (harness validity; engineer's M01/M09 shape) --------------------------
    ("C01_control_repr_rule_always_bare",
     "return ASSERT_BARE if shown.startswith(_ASSERT_REPR_START) else ASSERT_CLASS_PREFIXED",
     "return ASSERT_BARE"),
    ("C02_control_no_xml_text_check",
     "    if xml_text != longrepr:\n        _fail(\"XML_TEXT_MISMATCH\")\n", ""),
    # --- pure matcher -------------------------------------------------------------------
    ("R01_valid_no_source_bytes_check",
     "if type(contract) is not OracleContract or type(source) is not bytes:",
     "if type(contract) is not OracleContract:"),
    ("R02_valid_checks_only_longrepr",
     "for item in (*fields, *texts))", "for item in (*fields, texts[0]))"),
    ("R03_assert_line_filter_removed",
     "isinstance(n, ast.Assert) and n.lineno == contract.line]",
     "isinstance(n, ast.Assert)]"),
    ("R04_raises_with_block_removed",
     "        not isinstance(first, ast.With)\n        or first.lineno != contract.line\n"
     "        or ast_sha256(first) != ast_sha256(ast.parse(_RAISES_WITH).body[0])\n",
     "        False\n"),
    ("R05_raises_with_lineno_removed",
     "        or first.lineno != contract.line\n", ""),
    ("R06_raises_with_ast_removed",
     "        or ast_sha256(first) != ast_sha256(ast.parse(_RAISES_WITH).body[0])\n", ""),
    ("R07_pytest_import_check_removed",
     "[ast_sha256(n) for n in imports] != [expected_import] or [\n"
     "        ast_sha256(n) for n in pytest_imports\n    ] != [expected_pytest]",
     "[ast_sha256(n) for n in imports] != [expected_import]"),
    ("R08_raises_statement_check_removed",
     "if segment is None or segment.splitlines()[0].strip() != contract.statement:",
     "if segment is None:"),
    ("R09_invalid_source_not_caught",
     "except (UnicodeDecodeError, SyntaxError, ValueError):\n        _fail(\"INVALID_SOURCE\")",
     "except UnicodeDecodeError:\n        _fail(\"INVALID_SOURCE\")"),
    ("R10_no_frames_guard_removed",
     "if not frames or lines[frames[-1]]", "if lines[frames[-1]]"),
    ("R11_caret_only_hat",
     'r" *[\\^~]+ *"', 'r" *\\^+ *"'),
    ("R12_caret_skip_once",
     "while rest and _CARET.fullmatch(rest[0]):", "if rest and _CARET.fullmatch(rest[0]):"),
    ("R13_empty_error_block_guard_removed",
     "if not rest or not all(line.startswith(_E_MARK)", "if not all(line.startswith(_E_MARK)"),
    ("R14_statement_rest_guard_removed",
     "if not rest or rest[0].strip() != contract.statement:",
     "if rest[0].strip() != contract.statement:"),
    ("R15_bare_prefix_without_space",
     'elif xml_message.startswith("assert "):', 'elif xml_message.startswith("assert"):'),
    ("R16_legacy_v3_raises_message_not_required",
     "        xml_message == _LEGACY_V3_RAISES_MESSAGE\n        and bool(lines)",
     "        bool(lines)"),
    ("R17_legacy_v3_raises_last_line_not_required",
     "        and lines[-1] == _E_MARK + xml_message\n", ""),
    ("R18_legacy_v3_raises_class_in_longrepr_not_required",
     '        and fragments["class_fragment"] in longrepr\n', ""),
    ("R19_legacy_v12_unsorted",
     "return sorted(key for key, fragment", "return list(key for key, fragment"),
    ("R20_complete_ignores_case_count",
     "totals.get(\"executed_once_only_cases\") == six\n        and ", ""),
    ("R21_complete_ignores_native_matches",
     "        and totals.get(\"artifact_only_native_matches\") == six\n", ""),
    ("R22_complete_ignores_legacy_replay",
     "        and totals.get(\"legacy_replay_reproduces_official\") == six\n", ""),
    # --- archive reader -----------------------------------------------------------------
    ("A01_reader_hash_check_removed",
     "if digest != expected or self.reads.setdefault(relative, digest) != digest:",
     "if self.reads.setdefault(relative, digest) != digest:"),
    ("A02_reader_containment_removed",
     "if not path.is_relative_to(self.root) or not path.is_file():",
     "if not path.is_file():"),
    ("A03_unchanged_always_true",
     "    def unchanged(self) -> bool:\n        return all(",
     "    def unchanged(self) -> bool:\n        return True or all("),
    ("A04_exact_json_noop",
     'if (json.dumps(value, indent=2) + "\\n").encode() != raw:', "if False:"),
    ("A05_duplicate_keys_accepted",
     "        if key in result:\n            _refuse()", "        if False:\n            _refuse()"),
    ("A06_receipt_and_stdout_proof_not_compared",
     '        receipt.get("proof") != proof\n        or printed != proof\n        or junit',
     "        junit"),
    ("A07_junit_bytes_not_compared",
     '        or junit != bundle["junit.xml"]\n', ""),
    ("A08_pytest_version_and_verbose_not_checked",
     "if versions != [PYTEST_VERSION] or verbose != [(nodeid, \"FAILED\")]:", "if False:"),
    ("A09_receipt_first_oracle_longrepr_not_checked",
     '        or receipt.get("first_oracle_longrepr") != longrepr\n', ""),
    ("A10_junit_identity_not_checked",
     "if identity != nodeid or text is None", "if text is None"),
    ("A11_phase_shape_not_checked",
     "if shape != expected or any(set(report)", "if any(set(report)"),
    ("A12_defines_class_ignores_rebinds",
     "return len(classes) == 1 and not rebinds", "return len(classes) == 1"),
    ("A13_defines_class_always_true",
     "return len(classes) == 1 and not rebinds", "return True"),
    ("A14_terminal_receipt_sha_not_checked",
     '        or chosen[0].get("receipt_sha256") != files.receipt_sha256\n', ""),
    ("A15_official_plan_contract_not_compared",
     "    if official is not None and (\n", "    if False and (\n"),
    ("A16_phase_pin_hash_changed",
     '"report_canonical_sha256": canonical_sha256(entry),',
     '"report_canonical_sha256": sha256_hex(json.dumps(entry).encode()),'),
    ("A17_control_source_pin_not_checked",
     "        or control_pins.get(contract.test_path) != contract.test_sha256\n", ""),
    ("A18_legacy_kill_ignores_v3_structure",
     "legacy_kill=not rejected and (epoch.legacy_rule != LEGACY_V3 or structure_ok),",
     "legacy_kill=not rejected,"),
    ("A19_aggregate_lists_not_checked",
     "    if (\n        _texts(aggregate.get(\"official_credited_kills\"))",
     "    if False and (\n        _texts(aggregate.get(\"official_credited_kills\"))"),
    ("A20_terminal_pin_not_checked",
     "if terminal_pins.get(windows_key) != terminal_sha:", "if False:"),
    ("A21_output_overwrite_allowed",
     "return None if target.exists() else target", "return target"),
    ("A22_stdout_result_line_any_count",
     "    if len(lines) != 1:\n        _refuse()\n    printed",
     "    if not lines:\n        _refuse()\n    printed"),
    ("A23_bundle_set_not_checked",
     'if set(artifacts) != {f"{case_id}/{name}" for name in _BUNDLE}:', "if False:"),
    ("A24_official_facts_kill_not_cross_checked",
     '        or chosen[0].get("kill") is not kill\n', ""),
    ("A25_junit_failure_parent_not_checked",
     "        or cases[0].findall(\"failure\") != failures\n", ""),
]


def run_unit() -> tuple[int, str]:
    env = dict(os.environ)
    env["TEMP"] = env["TMP"] = str(HERE / "tmp")
    proc = subprocess.run(
        [VENV, "-m", "pytest", "-p", "no:cacheprovider", f"--basetemp={HERE / 'tmp' / 'bt'}",
         "-q", "tests/unit/finite6_cache"],
        cwd=OV, env=env, capture_output=True, text=True, timeout=300, check=False,
    )
    tail = [line for line in proc.stdout.splitlines() if line.strip()][-1:]
    return proc.returncode, " ".join(tail)


def run_receipt() -> tuple[int, str]:
    proc = subprocess.run(
        [PY, "-I", "-B", str(TARGET), str(ARCHIVE)],
        cwd=HERE, capture_output=True, text=True, timeout=300, check=False,
    )
    try:
        out = json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return proc.returncode, "CRASH:" + (proc.stderr.strip().splitlines() or ["?"])[-1][:120]
    return proc.returncode, out.get("receipt_sha256") or out.get("status", "?")


def main() -> int:
    results: dict[str, dict[str, object]] = {}
    try:
        for name, old, new in M:
            if ONLY is not None and name not in ONLY:
                continue
            text = ORIGINAL.decode()
            if text.count(old) != 1:
                results[name] = {"error": f"pattern count {text.count(old)}"}
                print(name, results[name], flush=True)
                continue
            TARGET.write_bytes(text.replace(old, new).encode())
            code, tail = run_unit()
            rcode, receipt = run_receipt()
            results[name] = {
                "unit_exit": code,
                "unit_killed": code != 0,
                "unit_tail": tail,
                "receipt_exit": rcode,
                "receipt": receipt,
                "receipt_changed": receipt != BASE_RECEIPT,
            }
            print(name, results[name], flush=True)
    finally:
        TARGET.write_bytes(ORIGINAL)
    restored = hashlib.sha256(TARGET.read_bytes()).hexdigest()
    (HERE / OUT).write_text(
        json.dumps({"results": results, "restored_sha256": restored}, indent=1) + "\n",
        encoding="utf-8",
    )
    print("restored", restored)
    return 0


if __name__ == "__main__":
    sys.exit(main())
