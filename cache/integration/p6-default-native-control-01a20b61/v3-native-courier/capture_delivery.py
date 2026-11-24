# ruff: noqa: INP001, S603, T201 -- CACHE-only static checks and metadata packaging; never native/product execution.
"""Capture exact courier static checks without importing or executing its body."""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/integration/p6-default-native-control-01a20b61/v3-native-courier"
FILES = ("native_courier.py", "prepare_inputs.py")


def main() -> None:
    static = AREA / "static"
    static.mkdir(exist_ok=True)
    parsed = {}
    for name in (*FILES, "native_timing_projection.py"):
        tree = ast.parse((AREA / name).read_bytes(), filename=name)
        compile(tree, name, "exec")  # Compilation only; no module import/evaluation.
        parsed[name] = tree
    courier = parsed["native_courier.py"]
    main_if = courier.body[-1]
    if not isinstance(main_if, ast.If):
        raise RuntimeError("Expected plan-only CLI block")
    if any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
           and node.func.id == "run" for node in ast.walk(main_if)):
        raise RuntimeError("CLI may never dispatch the native callable")
    receipt_calls = [node for node in ast.walk(courier) if isinstance(node, ast.Call)
                     and isinstance(node.func, ast.Attribute) and node.func.attr == "run_receipted"]
    if len(receipt_calls) != 1 or not any(
        word.arg == "diagnostic" and isinstance(word.value, ast.Constant)
        and word.value.value is True for word in receipt_calls[0].keywords
    ):
        raise RuntimeError("Exactly one original explicitly non-qualifying receipt call required")
    rows = []
    argv_rows = [
        [str(CANON / ".venv/Scripts/ruff.exe"), "check", "--config", str(CANON / "pyproject.toml"), *[str(AREA / name) for name in FILES]],
        [str(CANON / ".venv/Scripts/ruff.exe"), "format", "--check", "--config", str(CANON / "pyproject.toml"), *[str(AREA / name) for name in FILES]],
        [str(CANON / ".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--strict", "--follow-imports=skip", "--cache-dir", str(AREA / "mypy-cache"), *[str(AREA / name) for name in FILES]],
    ]
    for name, argv in zip(("ruff", "format", "mypy"), argv_rows, strict=True):
        result = subprocess.run(argv, cwd=CANON, capture_output=True, check=False)
        (static / f"{name}.stdout.txt").write_bytes(result.stdout)
        (static / f"{name}.stderr.txt").write_bytes(result.stderr)
        rows.append({"tool": name, "argv": argv, "exit": result.returncode})
    final = {
        "status": "CACHE_STATIC_ONLY",
        "all_green": all(row["exit"] == 0 for row in rows),
        "AST_compile_only_no_import_or_execution": list(parsed),
        "CLI_plan_only_and_one_diagnostic_original_receipt_call": True,
        "checks": rows,
        "timing_helper_static_reused": "TIMING-PROJECTION-STATIC.json",
        "prior_preparations": [
            "C:/Python314/python.exe -I -m ruff refused No module named ruff; unchanged installed original .venv tools reused",
            "First lint and formatter were dispatched together; that lint is preparation-only. Final checks are after formatting, frozen by the delivery hashes.",
            "Initial metadata comparison refusal is preserved in PREPARATION-REFUSAL.json",
        ],
        "product_imports_tests_qualifier_native_SSH": 0,
        "tracked_source_writes": 0,
    }
    (AREA / "STATIC.json").write_text(json.dumps(final, indent=2) + "\n", encoding="utf-8")
    if not final["all_green"]:
        raise RuntimeError("Preserve actual static failure before delivery")
    names = [*FILES, "native_timing_projection.py", "ROOT-BINDING.md", "PREPARATION-REFUSAL.json",
             "CURRENT-GIT-BUILD-INPUT-PROOF.json", "CURRENT-4C23-CONTEXT.json", "TIMING-PROJECTION-STATIC.json", "STATIC.json"]
    pins = {name: hashlib.sha256((AREA / name).read_bytes()).hexdigest() for name in names}
    packet = {
        "status": "CACHE_COURIER_READY_FOR_ROOT_BINDING_ONLY_HOLD",
        "source_head": "4c2399027f0b965601146b8a547e6bbeddbb40fd",
        "files": pins,
        "original_call": "q.receipt.run_receipted(frozen,label,fixed_arguments(label),diagnostic=True,expected=before)",
        "native_case": "core-trade-portal", "target": "test", "same_original_outer_seconds": 180,
        "payload_reference": "../v2-resource-causal/PAYLOAD-REFERENCE-INPUTS.json",
        "payload_reference_sha256": "066717b693ee6bafcd0d78cb9391f3b15d5019a2f36a0a77c90c4e5de60d609e",
        "original27_plus_current3": 30,
        "current_build": {
            "wheel": "b7daa040e7ff1c6d630f5a179c746994a29f0553c9f3b2eb5ce3443da94d32d2",
            "source.json": "051fdd2fb02d0c6ee9dc699950deac2acb1d6547468f3e4760be502578f5dfab",
            "safebox.lock": "3543514eb79cd5cc7a8631efc1b71f93b0e33c3cee69e63886ca13f76944f98d",
        },
        "unbound": "Actual Root4c23 contextual review, exact full B/A archives, current closure/pins, original terminal codec and original load observer; mandatory before native effects",
        "native_runtime_qualification_jobs": 0,
        "payload_bytes_read_rehashed_copied": 0,
        "source9_custody": "Root; no tracked edits",
        "production_budgets": None,
        "whole_default_installed_image_or_phase_accepted": False,
    }
    (AREA / "DELIVERY.json").write_text(json.dumps(packet, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": packet["status"], "delivery_sha256": hashlib.sha256((AREA / "DELIVERY.json").read_bytes()).hexdigest(), "files": pins}))


if __name__ == "__main__":
    main()
