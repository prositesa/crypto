"""Cheap current component input/evidence facts; no product import or execution."""

import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-public-okx-main-01a20b61"
A = Path(__file__).resolve().parent
HEAD = "e6da23e7697c4a26d212c474536696e50880c976"
SELECTORS = [
    "tests/unit/service/test_server.py",
    "tests/unit/dash/test_http_market_stream.py",
    "tests/unit/service/test_trade_portal_native_controls.py",
    "tests/unit/service/test_default_ca_native_controls.py",
    "tests/unit/scaffold/test_linux_trade_portal_control.py",
    "tests/unit/scaffold/test_default_ca_library_copy.py",
]


def git(*args):
    return subprocess.check_output(["git", "-C", str(W), *args])


assert git("rev-parse", "HEAD").decode().strip() == HEAD
assert not git("status", "--porcelain")
assert git("ls-remote", "origin", "refs/heads/codex/p6-public-okx-main-01a20b61").decode().split()[0] == HEAD
assert not [n for n in git("diff", "--name-only", "1d32b5f2ca30b6e1c27965151874720ec93f88d4", HEAD).decode().splitlines() if not n.startswith("docs/")]
for name in SELECTORS:
    assert (W / name).is_file()
audit = C / ".cache/integration/p6-default-native-control-01a20b61/NATIVE-DIAG-CONTRACT-AUDIT-20261125.json"
assert hashlib.sha256(audit.read_bytes()).hexdigest() == "9bdd26d57d753d60b98162f10f2e464720be6c8f37a7f0a7d5d2fa9796fdeb1e"
review = C / ".cache/integration/p6-public-okx-main-01a20b61/v1/independent-context-review-1d32-public4.json"
assert hashlib.sha256(review.read_bytes()).hexdigest() == "36b39f3cbe4e62d80635a3b6297dd35683113345df43b1cdafb84341b9f09d20"
observed_review = json.loads(review.read_bytes())
assert observed_review["status"] == "ACTUAL_1D32_PUBLIC4_SCOPED_CONTEXT_CLOSED0"
assert observed_review["actual_scoped_context_source_closed0"] is True and not observed_review["findings"]
core_diff = git("diff", "--name-only", "f83503cbcf8c34c80fa33a22939d7710dacf1663", HEAD, "--", "tests/unit/service/trade_core_native_controls.py", "tests/unit/service/trade_portal_native_controls.py", "tests/unit/service/test_server.py", "tests/unit/dash/test_http_market_stream.py", "tests/unit/service/test_trade_portal_native_controls.py", "src/trader/sys/service/server.py", "src/trader_dash", "src/trader/marketdata").decode().splitlines()
default_diff = git("diff", "--name-only", "70c3f0e20ac8c2d78c2e03e6d4f7d6adde9acbc4", HEAD, "--", "tests/unit/service/default_ca_native_controls.py", "tests/unit/service/default_ca_native_issuer.py", "tests/unit/service/default_ca_native_inputs.py", "tests/unit/service/test_default_ca_native_controls.py", "scripts/native_default_ca.py", "scripts/linux_default_ca_control.py", "deploy/router/supervisor.py", "deploy/router/portal_tls.py", "src/trader_domain/clock.py").decode().splitlines()
assert core_diff and default_diff
pins = {n: hashlib.sha256((W / n).read_bytes()).hexdigest() for n in (*SELECTORS, "scripts/linux_gate.py", "scripts/linux_si9_root_control.py", "scripts/linux_trade_portal_control.py", "scripts/linux_trade_portal_data.py", "scripts/linux_default_ca_control.py")}
assert pins["scripts/linux_default_ca_control.py"] == "ff1ad9d32ad85504339611143b874a46b97fbd0f44c5b41c4d5b24b98a8bf482"
proof = {"status": "CURRENT_COMPONENT_INPUTS_CHANGED_ONE_ORIGINAL_X86_DIAG_REQUIRED", "decision": "P6-INDEPENDENT-CORE-PORTAL-DIAG-20261125", "head": HEAD, "source": str(W), "selectors": SELECTORS, "current_sha256_pins": pins, "old_Core160_final4_context_source": "f83503cbcf8c34c80fa33a22939d7710dacf1663", "actual_Core_Portal_input_changes": core_diff, "old_DEFAULT16_source": "70c3f0e20ac8c2d78c2e03e6d4f7d6adde9acbc4", "actual_DEFAULT_input_changes": default_diff, "old_healthy_results_not_blanket_relabelled": True, "one_current_DIAG_batch": True, "source_review_path": str(review), "raw_review_status": observed_review["status"], "review_is_not_whole_or_execution_grant": True, "whole_qualification_B180_A141_HYG11_PAPER_Source17_None": "OPEN; not component-DIAG approval fields", "next_native_case": "Original core-trade-portal/test only after actual current x86 component result and exact current producer bindings", "no_source_edits_or_product_import": True}
(A / "X86-INPUT-PREFLIGHT.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": proof["status"], "head": HEAD, "module_count": len(SELECTORS), "Core_changed": core_diff, "DEFAULT_changed": default_diff}))
