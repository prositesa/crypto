"""Pin only cache preparation evidence; zero tests and no actual adoption."""

from pathlib import Path
import hashlib
import json

here = Path(__file__).resolve().parent
quality = here.parent.parent
repo = quality.parents[2]
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):
    return json.loads(path.read_bytes())

assert not (here / "packet.json").exists()
grant_path = quality / "canonical-actual-new5-root-preparation-scope.json"
grant = read(grant_path)
assert digest(grant_path) == "36bb5e7008a8f267fbbe3143073384849e7fc14f892297b7f87e64527e296b81"
for relative, expected in grant["review_pins"].items():
    assert digest(quality / relative) == expected
origins = read(here / "origins.json")
pins = read(here / "pins.json")
assert len(pins) == 31 and len(origins["base26"]) == 26 and len(origins["new5"]) == 5
for relative, expected in pins.items():
    assert digest(here / "source" / relative) == expected
for relative, item in origins["base26"].items():
    assert pins[relative] == item["sha256"] == digest(repo / item["path"])
inverse = read(here / "inverse-proof.json")
assert inverse["source31_pins"] == pins and inverse["base26_raw_exact"]
assert inverse["missing_or_harness_edges"] == [] and len(inverse["all_project_graph"]) == 26
assert sum(row["functions"] for row in inverse["new5"]) == 46
assert sum(row["assertions"] for row in inverse["new5"]) == 146
assert not (here / "source/src/trader_harness").exists()
assert pins["tests/unit/brain/provider_dispatch_fixture.py"] == "8fa028aa3d14f52f8e0d6819f1ea70a79216a60c5891b1e49b7edc5426d3d168"
statics = read(here / "runs/run0001/receipt.json")
runtime = read(here / "runs/run0002/receipt.json")
for folder, receipt in [(here / "runs/run0001", statics), (here / "runs/run0002", runtime)]:
    assert receipt["exit"] == 0
    assert receipt["source_before"] == pins == receipt["source_after"]
    for stream in ("stdout", "stderr"):
        assert digest(folder / (receipt["label"] + "." + stream + ".txt")) == receipt[stream + "_sha256"]
assert len(statics["proof"]["tools"]) == 3
assert all(tool["exit"] == 0 for tool in statics["proof"]["tools"])
assert statics["proof"]["architecture_findings"] == []
assert runtime["label"] == "production-import-B" and runtime["production_import_proof"]
assert runtime["proof"]["tests_executed"] == runtime["proof"]["cases"] == 0
assert runtime["proof"]["test_modules_or_fixture_loaded"] is False
candidate = [{"path": item["path"], "sha256": pins[item["path"]],
              "prepared_source": (here / "source" / item["path"]).relative_to(repo).as_posix()}
             for item in origins["new5"]]
(here / "candidate5-pins.json").write_bytes((json.dumps({"status": "PREPARED_ONLY_ROOT_FUTURE_CLAIM_REQUIRED",
    "candidate5": candidate, "actual_adoption": False, "actual_tests_executed": 0}, indent=2) + "\n").encode("utf-8"))
external = {grant_path.relative_to(repo).as_posix(): digest(grant_path)}
for relative, expected in grant["review_pins"].items():
    external[(quality / relative).relative_to(repo).as_posix()] = expected
for item in list(origins["base26"].values()) + origins["new5"]:
    relative = item.get("origin", item.get("path"))
    external[relative] = digest(repo / relative)
evidence = {p.relative_to(here).as_posix(): digest(p) for p in sorted(here.rglob("*"))
            if p.is_file() and p.name != "packet.json" and "__pycache__" not in p.parts}
packet = {
    "status": "CACHE_PREPARATION_ONLY_NEW5_STATICS_IMPORT_GREEN_ZERO_TESTS_NOT_ACTUAL_ADOPTION",
    "grant_sha256": digest(grant_path),
    "candidate5_for_future_root_claim": candidate,
    "source31_pins": pins, "base26_raw_exact": origins["base26"],
    "delta": {"source2": "Only exact first module docstring Cache-only prefix removed; remaining source bodies/imports/defaults/messages byte/AST unchanged.",
              "test2": "Only dispatch import changed to tests.unit.brain.provider_dispatch_fixture plus declared Ruff import sorting/whitespace; complete46 functions146asserts/decorators/parameters preserved.",
              "test_fixture": "Raw exact dispatch87 source8fa028aa; no test functions, no production harness module, no extra API or shim.",
              "inverse_proof": {"path": "inverse-proof.json", "sha256": digest(here / "inverse-proof.json")},
              "fixture_or_production_behavior_change": False},
    "closure": {"all_project_modules": 26, "missing_or_harness_edges": [],
                "no_harness_files": True, "production": "Canonical L0 pair imports only stdlib/existing L0; tests fixture is not a production dependency.",
                "all_actual31_paths_untouched_by_helper": True},
    "statics": {"path": "runs/run0001/receipt.json", "sha256": digest(here / "runs/run0001/receipt.json"),
                "ruff_check": 0, "ruff_format_check": 0, "strict_mypy5": 0,
                "original_HYG_scope_findings": [], "exemptions_or_grants": [],
                "scanner_metadata_projection": "Seven pinned original rule/helper files; only tests.conftest.PROJECT_ROOT supplied to private root, no actual conftest execution."},
    "production_import_only": {"path": "runs/run0002/receipt.json", "sha256": digest(here / "runs/run0002/receipt.json"),
                "image": runtime["image"], "python": "3.14.8", "platform": "linux/amd64", "leg": "B",
                "user": "1000:1000", "HOME": "/home/tester", "network": "none",
                "root_project_mount": False, "account_mounts": False, "source_readonly_privatecopy": True,
                "proof": runtime["production_import_proof"], "tests_executed": 0,
                "no_pytest_test_module_or_fixture_loaded": True},
    "history": {"initial_source5": "history/pre-import-sort-source5", "format_operation": "history/import-format-operation/receipt.json",
                "parent_source33_packet_or_runtimes_modified": False, "source_test_behavior_repairs": False,
                "old33_full138_87_A_ARM_or_mutants_rerun": False},
    "next_root_only": [
        "Read candidate5 and preparation evidence; no implementation/adoption authority is transferred by this packet.",
        "After current whole94440 terminal and required independent audits, publish exact5 actual claim, adopt only these final candidate bytes and run actual full grounding75/context63 modules under actual conftest/configuration; count actual cases/IDs rather than donating old138 or cache33.",
        "Run the authoritative normal whole gate after actual adoption. No current production runtime, B6/B7/B8 ownership, READY/STRONG/time/provenance/journal/risk/ENTRY/economic conclusion follows from statics or this zero-test import proof."
    ],
    "external_pins": external, "evidence_pins": evidence,
    "raw_hash_semantics": "Actual subprocess stdout/stderr bytes saved by write_bytes; explicit UTF-8 JSON; no normalized-text hash substitution.",
    "scope_truth": {"actual_source_HF_SAME2_docs_git_sync_router_network_accounts_models_changed": False,
                    "actual_adoption": False, "functional_tests_executed_in_preparation": 0}}
raw = (json.dumps(packet, indent=2) + "\n").encode("utf-8")
(here / "packet.json").write_bytes(raw)
print(json.dumps({"path": str(here / "packet.json"), "sha256": hashlib.sha256(raw).hexdigest(),
                  "source31": len(pins), "candidate5": candidate, "evidence_pins": len(evidence),
                  "external_pins": len(external), "functional_tests": 0}, sort_keys=True))
