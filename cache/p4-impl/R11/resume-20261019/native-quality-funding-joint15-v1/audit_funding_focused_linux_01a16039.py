"""Independent terminal funding audit: stdlib/hash/AST and read-only Git only."""

import ast
import collections
import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path

root = Path("C:/Users/NSDAA/CRYPTO")
here = Path(__file__).resolve().parent
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
load = lambda path: json.loads(path.read_bytes())
freeze_path = here / "actual15-adoption-and-freeze.json"
assert sha(freeze_path) == "ecee7d05ce6079970964ff168b4e1aa54fc8344887eff4955a63dec210ecfcbb"
freeze = load(freeze_path)
claim = load(here / "joint15-claim.json")
assert sha(here / "joint15-claim.json") == freeze["claim_sha256"]
terminal = load(here / "joint-focused-host-result.json")
assert terminal["status"] == "BOTH_FOCUSED_TERMINAL"
funding = load(here / "funding-focused-host-result.json")
native = load(here / "native-focused-host-result.json")
assert funding in terminal["results"] and native in terminal["results"]
assert funding["exit"] == 1 and native["exit"] == 0
assert funding["freeze_sha256"] == native["freeze_sha256"] == sha(freeze_path)

git = lambda *args: subprocess.check_output(
    ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args], cwd=root
).decode("utf-8").strip()
expected = freeze["actual_expected980_pins"]
assert len(expected) == 980
for path, digest in expected.items():
    assert sha(root / path) == digest, path
for path, digest in freeze["shared_memory_pins"].items():
    assert sha(Path(path)) == digest, path
assert len(freeze["shared_memory_pins"]) == 2
extras = freeze["ignored_extra_file_pins_hash_only_no_config_content"]
assert set(extras) == {".claude/settings.local.json"}
assert all(sha(root / path) == digest for path, digest in extras.items())
prune = {".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis", ".import_linter_cache", "__pycache__", ".mypy_cache", ".ruff_cache"}
inventory = set()
for directory, dirs, names in os.walk(root):
    dirs[:] = [name for name in dirs if name not in prune]
    for name in names:
        path = Path(directory) / name
        assert stat.S_ISREG(path.lstat().st_mode)
        inventory.add(path.relative_to(root).as_posix())
assert inventory == set(expected) | set(extras) and len(inventory) == 981
assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == freeze["published_claim_head"]
assert git("status", "--porcelain") == freeze["status_porcelain"]
assert len(git("ls-files").splitlines()) == 976
assert len(freeze["paths15"]) == 15
for path, row in freeze["paths15"].items():
    assert sha(root / path) == sha(Path(row["candidate"])) == row["candidate_sha256"]
    if row["preimage_sha256"] is not None:
        assert sha(here / "actual15-preimages" / path) == row["preimage_sha256"]
assert len(set(expected) - set(freeze["paths15"])) == 965
unchanged = {path: digest for path, digest in claim["preclaim_tracked976_pins"].items()
             if path not in freeze["paths15"] and path != "docs/HANDOFF.md"}
assert len(unchanged) == 964 and all(expected[path] == digest for path, digest in unchanged.items())
assert expected["docs/HANDOFF.md"] == claim["postclaim_handoff_sha256"]

gate_dir = root / ".cache/linux-gate/R11-FUNDING-HISTORY-FOCUSED/run-0001"
summary = load(gate_dir / "summary.json")
host_raw = (here / "funding-focused-host.stdout.txt").read_bytes()
gate_raw = (gate_dir / "pytest-B.log").read_bytes()
host_text, gate_text = host_raw.decode("utf-8"), gate_raw.decode("utf-8")
assert (here / "funding-focused-host.stderr.txt").read_bytes() == b""
assert summary["verdict"] == "RED" and summary["head"] == freeze["published_claim_head"]
marker = "LINUX-GATE-RESULT "
host_results = [json.loads(line[len(marker):]) for line in host_text.splitlines() if line.startswith(marker)]
gate_results = [json.loads(line[len(marker):]) for line in gate_text.splitlines() if line.startswith(marker)]
assert len(host_results) == len(gate_results) == 1 and host_results == gate_results
result = host_results[0]
assert summary["steps"] == result["steps"]
assert result["machine"] == "x86_64" and result["python"] == "3.14.8"
assert result["steps"]["snapshot"]["files"] == 981 and result["steps"]["snapshot"]["skipped"] == 0
assert result["steps"]["snapshot"]["exit"] == result["steps"]["install"]["exit"] == 0
assert set(result["steps"]) == {"snapshot", "install", "pytest-B"}
report = result["steps"]["pytest-B"]["report"]
assert report["exit_status"] == result["steps"]["pytest-B"]["exit"] == 1
assert report["outcomes"] == {"failed": 7, "passed": 442}
assert report["deselected"] == 0 and report["skips"] == {}
assert "collected 449 items" in host_text and "7 failed, 442 passed" in host_text


def nodes(text: str) -> list[dict[str, str]]:
    # Parametrized IDs contain spaces, so never use a whitespace-free ID regex.
    selected = []
    for line in text.splitlines():
        match = re.fullmatch(r"(tests/.*) (PASSED|FAILED|SKIPPED|ERROR|XFAIL|XPASS)\s+\[\s*\d+%\]", line)
        if match:
            selected.append({"id": match[1], "outcome": match[2]})
    return selected


rows = nodes(host_text)
assert rows == nodes(gate_text)
assert len(rows) == len({row["id"] for row in rows}) == 449
assert collections.Counter(row["outcome"] for row in rows) == {"PASSED": 442, "FAILED": 7}
failed = [row["id"] for row in rows if row["outcome"] == "FAILED"]
assert failed == [row["id"] for row in report["failures"]]
assert all(row["kind"] == "failed" and row["lines"] == ["E   AssertionError: Regex pattern did not match."] for row in report["failures"])
modules = {}
for row in rows:
    path = row["id"].split("::")[0]
    modules.setdefault(path, collections.Counter())[row["outcome"]] += 1
modules = {path: dict(counts) for path, counts in modules.items()}
assert modules == {
    "tests/unit/domain/test_funding_history.py": {"PASSED": 84},
    "tests/unit/binance_market/test_coin_m_funding_history.py": {"PASSED": 70, "FAILED": 7},
    "tests/unit/binance_market/test_market_endpoints.py": {"PASSED": 81},
    "tests/unit/binance_read/test_scope_law.py": {"PASSED": 149},
    "tests/unit/binance_market/test_market_client.py": {"PASSED": 58},
}
assert funding["command"] == ["C:/Python314/python.exe", "-I", "scripts/linux_gate.py", "pytest", "--label", "R11-FUNDING-HISTORY-FOCUSED", "--leg", "B", "--", "--tb=line", "-vv", *modules]
for path in modules:
    families = {node.name for node in ast.parse((root / path).read_bytes()).body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")}
    observed = {row["id"].split("::", 1)[1].split("[", 1)[0] for row in rows if row["id"].split("::")[0] == path}
    assert observed == families, path

# The seven refusals use the original fixed sanitizer; post-match assertions do
# not receive runtime credit just because the refusal itself occurred.
actual_messages = collections.Counter(re.findall(r"Actual message: '([^']*)'", host_text))
assert actual_messages == {
    "funding_history:response?exceeds?requested?limit": 3,
    "funding_history.row:expected?native?text?keys": 2,
    "funding_history:rows?differ?from?request": 2,
}
parsing = root / "src/trader/adapters/binance/parsing.py"
assert sha(parsing) == claim["preclaim_tracked976_pins"]["src/trader/adapters/binance/parsing.py"]
parser_source = parsing.read_bytes().decode("utf-8")
assert '_SAFE_LOCATION: Final = re.compile(r"[^A-Za-z0-9_.\\[\\]-]")' in parser_source
assert 'self.reason = _SAFE_LOCATION.sub("?", reason)' in parser_source

def named(raw: bytes, kind: type[ast.AST], name: str) -> ast.AST:
    return next(node for node in ast.walk(ast.parse(raw)) if isinstance(node, kind) and getattr(node, "name", None) == name)

native_preimage = here.parent / "native-quality-downward-binding-v1/preimages/src/trader_domain/market_source.py"
assert ast.dump(named(native_preimage.read_bytes(), ast.ClassDef, "_SourceOperations"), include_attributes=False) == ast.dump(named((root / "src/trader_domain/market_source.py").read_bytes(), ast.ClassDef, "_SourceOperations"), include_attributes=False)
risk_preimage = here.parent / "native-quality-downward-binding-v1/preimages/src/trader/risk/market_source.py"
assert ast.dump(named(risk_preimage.read_bytes(), ast.FunctionDef, "_store_native_candidate"), include_attributes=False) == ast.dump(named((root / "src/trader/risk/market_source.py").read_bytes(), ast.FunctionDef, "_store_native_candidate"), include_attributes=False)
unchanged_boundary = ["src/trader_domain/market_ports.py", "src/trader_domain/brain_pack.py", "src/trader_domain/brain_outputs.py", "src/trader_domain/exchange_models.py", "src/trader/adapters/binance/parsing.py", "src/trader/adapters/binance/client.py", "src/trader/adapters/binance/settings.py", "src/trader/adapters/binance/budget.py", "src/trader/adapters/base/readonly.py", "scripts/linux_ledger.json"]
for path in unchanged_boundary:
    assert sha(root / path) == expected[path] == claim["preclaim_tracked976_pins"][path], path
native_peer = here / "native172-independent-completed-peer-r11-v1.json"
assert sha(native_peer) == "950461cdcdc0868df41ff9a1e4e2179e7fc760fafe15e186687ed931c2fb7bfd"

ids_path = here / "funding449-actual-nodeids-independent-linux-01a16039.json"
assert not ids_path.exists()
ids_path.write_bytes((json.dumps(rows, indent=2) + "\n").encode("utf-8"))
evidence_paths = [freeze_path, here / "joint15-claim.json", here / "funding-focused-host-result.json", here / "joint-focused-host-result.json", here / "native-focused-host-result.json", here / "funding-focused-host.stdout.txt", here / "funding-focused-host.stderr.txt", gate_dir / "pytest-B.log", gate_dir / "summary.json", here / "adopt_and_run_parallel_root.py", native_peer, ids_path, Path(__file__)]
evidence = {path.relative_to(root).as_posix(): sha(path) for path in evidence_paths}
audit = {
    "status": "CLOSED_INDEPENDENT_FUNDING_FOCUSED_RED_NO_COMPONENT_OR_WHOLE_ACCEPTANCE",
    "auditor": "/root/linux_mail_review", "both_terminal_before_raw_read": True,
    "source980_SAME2_inventory981_hashonly_head_status_exact": True,
    "published_claim_head": freeze["published_claim_head"], "actual15_candidate_bytes_exact": True,
    "other965_published_claim_tracked_files_preserved": True,
    "raw_byte_evidence_pins": evidence, "normal_CLI_only_B": funding["command"],
    "runtime": {"machine": result["machine"], "python": result["python"], "snapshot_files": 981,
                "snapshot_skipped": 0, "unique_actual_ids": 449, "passed": 442, "failed": 7,
                "errors": 0, "skipped": 0, "deselected": 0, "modules": modules,
                "NEW2_total": 161, "NEW2_passed": 154, "NEW2_failed": 7,
                "old3_total_and_passed": 288, "host_seconds": funding["seconds"],
                "pytest_step_seconds": result["steps"]["pytest-B"]["seconds"]},
    "blocking_finding": {"kind": "NEW_TEST_MATCH_ORACLE_ASSUMES_UNSANITIZED_REASON_SPACES",
                         "failed_actual_ids": failed, "actual_message_counts": dict(actual_messages),
                         "source_reason": "Original ParseFailure location/reason sanitizer converts spaces to '?'. Product parser raised the intended ParseFailure; seven NEW match oracles reject its original safe rendering.",
                         "credit_limit": "No runtime credit for assertions after the failed pytest.raises(match=...) contexts, including later donor/no-secret/protocol checks in those cases.",
                         "bounded_next_scope_for_root": "Preserve this RED epoch; adjust only the explicit NEW test match oracle to the original sanitized reason/fields without removing assertions or changing parser/ParseFailure. Root owns later exact claim/source/static/proof and affected runtime verification."},
    "preserved_boundaries": {"MarketRest_protocol_raw_exact": True, "SourceOperations_whole_AST_exact": True,
                             "store_native_candidate_CAS_whole_AST_exact": True,
                             "B2_pack_output_bounds_raw_exact": True,
                             "original_decoder_transport_settings_budget_readonly_raw_exact": True,
                             "boundary_pins": {path: expected[path] for path in unchanged_boundary}},
    "shared_full_tree_checks": "Executed ONCE in native suite. Reused independent native172 peer950461cd; no duplicate funding architecture/HYG/scope run or native raw audit.",
    "limits": ["Focused RED is not runtime acceptance despite 442 successful IDs and prior source-static CLEAR.",
               "Only B leg x86_64 ran here; no A/ARM/whole gate/Hypothesis500/performance/currentness/coverage/Regular-Special semantics claims.",
               "Facts do not become B2 current funding/last rate, model readiness, settlement role, temporal compiler or financial decision authority.",
               "Existing R8/full R11/deployment/provider/vault/service/mail debts remain unchanged in frozen docs/ledger/memory. Combined whole still pending.",
               "No independent live Docker snapshot introspection; normal CLI snapshot981/zero-skip, pinned host source before/after and reviewed gate/host driver establish this reported epoch."],
    "tests_collection_reruns_product_execution_actual_docs_memory_git_mutations_by_auditor": False,
    "freeze_release": "Only root may release after its own and both independent focused audits; this audit changes no frozen files."
}
target = here / "funding-focused-independent-completed-audit-linux-01a16039-v1.json"
assert not target.exists()
target.write_bytes((json.dumps(audit, indent=2) + "\n").encode("utf-8"))
assert all(sha(root / path) == digest for path, digest in expected.items())
assert all(sha(Path(path)) == digest for path, digest in freeze["shared_memory_pins"].items())
assert git("status", "--porcelain") == freeze["status_porcelain"]
print(json.dumps({"audit": str(target), "sha256": sha(target), "status": audit["status"],
                  "runtime": audit["runtime"], "ids_sha256": sha(ids_path)}, sort_keys=True))
