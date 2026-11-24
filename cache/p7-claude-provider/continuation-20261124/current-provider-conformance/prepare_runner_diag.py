"""Prepare one original coordinator-file DIAG; static source/contract read only."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
HEAD = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
OLD = "e45dc55ee42bbe0cc7f895c64247dcbb7f705ce3"
SOURCE = "tests/unit/brain/test_runner.py"


def blob(head, name):
    return subprocess.run(["git", "show", head + ":" + name], cwd=ROOT, capture_output=True, check=True).stdout


raw = blob(HEAD, SOURCE)
tree = ast.parse(raw)
counts = []
for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
        count = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
                assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
                count *= len(decorator.args[1].elts)
        counts.append({"test": node.name, "declared_cases": count})
changed = []
for name in ("src/trader_domain/market_models.py", "src/trader_domain/venues.py"):
    before, current = blob(OLD, name), blob(HEAD, name)
    assert before != current
    changed.append({"path": name, "old_sha256": hashlib.sha256(before).hexdigest(), "current_sha256": hashlib.sha256(current).hexdigest()})
record = {"label": "DIAG-P7-RUNNER-4C23-20261124", "head": HEAD, "latest_historical_GREEN": OLD, "selected_original_file": SOURCE, "file_sha256": hashlib.sha256(raw).hexdigest(), "direct_test_bytes_held": raw == blob(OLD, SOURCE), "expected_test_functions": len(counts), "expected_declared_param_cases": sum(row["declared_cases"] for row in counts), "counts_basis": "Static original AST cardinality; no Windows pytest collection or product import", "cases": counts, "changed_imported_inputs": changed, "local_contract": "Explicit FakePort+ManualClock coordinator only; no CLI/backend process/network implementation. Admission, result correlation, typed abstention/no retry/account switch, clock step and local in-flight behavior; not full S01-S26 runner/attestd/IMAGE.", "current_493_or_loopback_scope_covers_this_file": False, "runtime": "UNRUN_BEFORE_LAUNCH"}
(OUT / "RUNNER_PREPARATION.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
text = (OUT / "run_corpus_prep_diag.py").read_text(encoding="utf-8")
text = text.replace('LABEL = "DIAG-P7-CLAUDE-CONFORMANCE-4C23-20261124"', 'LABEL = "DIAG-P7-RUNNER-4C23-20261124"')
text = text.replace('SELECTORS = ("tests/unit/brain/test_fixture_conformance.py", "tests/unit/brain/test_prep_claude.py")', 'SELECTORS = ("tests/unit/brain/test_runner.py",)')
text = text.replace('previous_path = AREA / "DIAG-P7-CORE-RUNNER-4C23-20261124/result.json"', 'previous_path = AREA / "DIAG-P7-CLAUDE-CONFORMANCE-4C23-20261124/result.json"')
text = text.replace('("src/trader_domain/market_models.py", "src/trader_domain/venues.py", "src/trader_safebox/gate/peers.py")', '("src/trader_domain/market_models.py", "src/trader_domain/venues.py")')
text = text.replace('"Actual later E45 GREEN covered these unchanged original files, but reachable market_models/venues/peers inputs changed. No current exact-source eligible GREEN covers these selected files. Required corpus provenance and fabricated prep metadata only; no vendor/account/credential/raw capture access."', '"Actual later E45 GREEN covered the unchanged original runner coordinator file, but reachable market_models/venues inputs changed. Current493/corpus/prep and1/loopback do not select this file. Explicit local FakePort+ManualClock only; no CLI/backend/real account/Root/provider execution."')
text = text.replace('"format": "p7.current-provider-one-loopback-diagnostic.v1"', '"format": "p7.current-provider-runner-coordinator-diagnostic.v1"')
assert 'SELECTORS = ("tests/unit/brain/test_runner.py",)' in text
(OUT / "run_runner_diag.py").write_text(text, encoding="utf-8")
print(json.dumps({key: value for key, value in record.items() if key != "cases"}, indent=2))
