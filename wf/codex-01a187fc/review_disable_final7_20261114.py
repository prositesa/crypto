"""Independent source-only delta qualification; never imports project modules."""
import ast
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-disable"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
A = E / "disable-author-v1"
N = E / "integrated-review-v1/DISABLE_FINAL7_SOURCE_REVIEW.json"
assert not N.exists()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
CP = A / "checkpoint-003-final-source7/CHECKPOINT.json"
assert sha(CP.read_bytes()) == "024f5344e53fce142e7e060ec13bbc70e3077facb7ed0ed886499d199981bceb"
cp = json.loads(CP.read_text(encoding="utf-8"))
for field in ("static", "proof", "inverse", "selectors", "raw_delta"):
    entry = cp[field]
    assert sha(Path(entry["path"]).read_bytes()) == entry["sha256"]
proof = json.loads(Path(cp["proof"]["path"]).read_text(encoding="utf-8"))
sources = {}
for path, pin in cp["source_pins"].items():
    raw = (W / path).read_bytes()
    assert sha(raw) == pin
    sources[path] = raw.decode("utf-8")
    compile(ast.parse(sources[path]), path, "exec")
for group in ("fixed_dependencies", "plan_pins"):
    for path, pin in proof[group].items():
        assert path != "deploy/router/bootstrap.toml"
        assert sha((R / path if path.startswith(".cache/") else W / path).read_bytes()) == pin


def old(path):
    return subprocess.check_output(["git", "show", "eac16910fcc11937737b91b04b05c3be77bc7161:" + path], cwd=W).decode("utf-8")


def defs(source):
    return {node.name: node for node in ast.parse(source).body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}


def same(left, right):
    assert ast.dump(left) == ast.dump(right)


old52 = defs(old("tests/unit/dash/test_http_reads.py"))
new52 = defs(sources["tests/unit/dash/test_http_reads.py"])
for name, node in old52.items():
    if name != "_http_role_sources":
        same(node, new52[name])
for path, cls in (("src/trader_dash/core.py", "PortalCoreClient"), ("src/trader_dash/security.py", "PortalSecurity")):
    previous = defs(old(path))[cls]
    current = defs(sources[path])[cls]
    if cls == "PortalSecurity":
        same(previous, current)
    else:
        methods = {node.name: node for node in current.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
        for method in previous.body:
            if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                same(method, methods[method.name])
old_http = defs(old("src/trader_dash/app.py"))["_HTTP"]
new_http = defs(sources["src/trader_dash/app.py"])["_HTTP"]
same(next(node for node in old_http.body if getattr(node, "name", None) == "_get"), next(node for node in new_http.body if getattr(node, "name", None) == "_get"))
selectors = json.loads(Path(cp["selectors"]["path"]).read_text(encoding="utf-8"))
assert len(selectors["new"]) == 15
assert sum(row["literal_cases"] for row in selectors["new"]) == 54
assert sum(row["literal_cases"] for row in selectors["old52"]) == 52
assert sum(row["literal_cases"] for row in selectors["affected_original_architecture"]) == 34
selector_sources = dict(sources)
selector_sources["tests/unit/dash/test_app.py"] = (W / "tests/unit/dash/test_app.py").read_text(encoding="utf-8")
for row in selectors["new"] + selectors["old52"] + selectors["affected_original_architecture"]:
    path, name = row["selector"].split("::")
    node = defs(selector_sources[path])[name]
    assert isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    for item in row["parameters"]:
        assert "request" not in item["names"]
assert selectors["reserved_request_absent"]
healthy = "tests/unit/dash/test_http_disable.py::test_paired_disable_uses_original_device_human_journal_and_current_noop"
assert any(row["selector"] == healthy and row["literal_cases"] == 1 for row in selectors["new"])
healthy_path = E / "disable-healthy1-preparation-v1/SELECTORS.json"
healthy_path.parent.mkdir(parents=True, exist_ok=True)
assert not healthy_path.exists()
healthy_path.write_text(json.dumps([healthy], indent=2) + "\n", encoding="utf-8", newline="\n")
result = {
    "at": datetime.now(UTC).isoformat(), "reviewer": "RootCodex01a1d35d-6f16/win-naji",
    "status": "CLOSED0_SOURCE_ONLY_RUNTIME_AND_NATIVE_UNRUN",
    "checkpoint_sha256": sha(CP.read_bytes()), "source_pins": cp["source_pins"],
    "dependencies_and_effective_plans_match": True,
    "independent_AST_preservation": ["all old52 business definitions/params/payloads except authorized finite2 fixture", "all original Core methods", "whole original PortalSecurity class", "original HTTP _get"],
    "original_mutant_payloads_and_oracles": proof["old19_and13_mutant_payloads_and_oracles_held"],
    "findings_closed_source_only": {
        "DISABLE-IR-01": "Exact original closure/code, isolated cell ValueError converted to original Held; empty/replaced causal controls new2 UNRUN",
        "DISABLE-IR-02": "Original two replyclass tuple checked after actual _finish and again before App classification; actual cleanup-await mutation applied/refused controls new2 UNRUN",
    },
    "architecture_review": "HTTP7/Pair4/APP2 held; only approved method-local old-core checks/two-connection predicate and four NET-filter tests amended with same19/13 mutants. Separate original identity POST4 table matches3app+1core and full12 union. Consumed exact HUMAN/device/frame/no-await/EOF/peer/cleanup contexts reject causal mutations, not count-only network grants.",
    "counts_UNRUN": {"new": 54, "affected_old_HTTP": 52, "affected_old_architecture": 34},
    "healthy_first": {"path": str(healthy_path), "sha256": sha(healthy_path.read_bytes()), "cases": 1},
    "raw_findings_reuse": cp["raw_delta"],
    "initial_preparation_refusal": {"tool_chunk": "dfc8e3", "reason": "Read guessed checkpoint-local PROOF.json absent; actual CP proof pointer read subsequently. Read-only, no dependent mutation/gate.", "product_effect": False},
    "preparation_refusal_002": {"tool_chunk": "0b5dae", "reason": "Old52 selectors also include unchanged fixed-dependency test_app; loader corrected to read its already hash-qualified source separately, not widen source7.", "product_effect": False},
    "not_credit": ["actual native1001/1002/1003", "pristine production source closure from adapted DATA", "TLS/launcher/default/cohort", "required authoritative gates or final integrated phase review", "merge/release/deploy/full6"],
}
N.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"path": str(N), "sha256": sha(N.read_bytes()), "status": result["status"]}))
