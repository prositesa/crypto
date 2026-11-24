"""Exercise the actual pre-gate 5b AST and policy, using only Git-object/declared tool DATA."""

import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
TOOL = C / "_wf/claude-85437152/pregate.py"
OUT = C / ".cache/integration/p6-cli-disposition-adoption-01a20b61/historical-pin-tool-v5-windows-evidence"
SOURCE = TOOL.read_bytes()
TREE = ast.parse(SOURCE)
ENV = {"hashlib": hashlib, "subprocess": subprocess}
POLICY = [node for node in TREE.body if
          isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id.startswith("ARCHIVED_") for t in node.targets)
          or isinstance(node, ast.FunctionDef) and node.name in {"archived_original_pin", "verified_archived_originals"}]
exec(compile(ast.Module(body=POLICY, type_ignores=[]), str(TOOL), "exec"), ENV)
MAIN = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == "_main_with_oracle")
START = next(i for i, node in enumerate(MAIN.body) if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "current" for t in node.targets))
SECTION = MAIN.body[START:START + 4]
if len(SECTION) != 4 or not isinstance(SECTION[-1], ast.For) or "hex64.finditer" not in ast.unparse(SECTION[-1]):
    raise RuntimeError("Require the actual complete 5b scan AST")
SCAN = compile(ast.Module(body=SECTION, type_ignores=[]), str(TOOL), "exec")


def git_object(head, path):
    return subprocess.run(["git", "-C", str(C), "show", f"{head}:{path}"], check=True, capture_output=True).stdout


HISTORICAL = {p: git_object(ENV["ARCHIVED_PIN_HEAD"], p) for p in ENV["ARCHIVED_ORIGINAL_PINS"]}
CONSUMER = ENV["ARCHIVED_PIN_CONSUMER"]
RAW = git_object("dcd66fa6561e22b641e307cc4d10576fff30549a", CONSUMER)
OLD = ENV["ARCHIVED_ORIGINAL_PINS"]
for path, expected in OLD.items():
    if hashlib.sha256(HISTORICAL[path]).hexdigest() != expected:
        raise RuntimeError("Actual original input differs from reviewed source")
if hashlib.sha256(RAW).hexdigest() != ENV["ARCHIVED_PIN_CONSUMER_SHA"]:
    raise RuntimeError("Require actual reviewed committed consumer bytes")
CURRENT = {p: hashlib.sha256(git_object("dcd66fa6561e22b641e307cc4d10576fff30549a", p)).hexdigest() for p in OLD}
RESULTS = []


def scan_case(name, *, consumer=CONSUMER, raw=RAW, history=HISTORICAL, target_map=None,
              failures=0, notes=2, reads=2):
    observed = []
    blob_reads = []

    def read_blob(path):
        blob_reads.append(path)
        if path != consumer:
            raise RuntimeError("Unexpected tool DATA path")
        return raw

    def read_git(_wt, *args, binary):
        if args[0] != "show" or binary is not True:
            raise RuntimeError("Unexpected history operation")
        head, path = args[1].split(":", 1)
        if head != ENV["ARCHIVED_PIN_HEAD"]:
            raise RuntimeError("Wrong historical commit")
        observed.append(path)
        if path not in history:
            raise subprocess.CalledProcessError(128, args)
        return history[path]

    namespace = {**ENV, "set": set, "re": re, "tracked": {consumer}, "blob": read_blob,
                 "changed_sha": CURRENT, "stale_of": target_map or {sha: path for path, sha in OLD.items()},
                 "MANIFEST": "src/trader_safebox/data/MANIFEST.toml", "PROTECTED_NAME": re.compile(r"(?:^|/)bootstrap[^/]*\.toml$"),
                 "wt": "declared-workflow-only", "git": read_git, "notes": [], "failures": []}
    exec(SCAN, namespace)
    actual = (len(namespace["failures"]), len(namespace["notes"]), len(observed))
    if actual != (failures, notes, reads) or blob_reads != [consumer]:
        raise AssertionError((name, actual, blob_reads))
    RESULTS.append({"case": name, "status": "PASS", "stale_failures": actual[0],
                    "archival_notes": actual[1], "history_reads": actual[2], "raw_scan_reads": len(blob_reads)})


scan_case("both-real-archival-inputs-on-actual-reviewed-consumer")
scan_case("previous-qualified-e367-consumer-is-not-current-reviewed-source", raw=git_object("e36773bbba3a79642f21e4544bee3b059f586bd0", CONSUMER), failures=2, notes=0, reads=0)
scan_case("previous-qualified-cc65-consumer-is-not-current-reviewed-source", raw=git_object("cc65b761f283a0f2f3a05a7db52199abe2ef1ab7", CONSUMER), failures=2, notes=0, reads=0)
scan_case("previous-consumer-with-direct-metadata-clock", raw=git_object("f2402b80f09f614f7b59023e8e8e858cf2ea6e44", CONSUMER), failures=2, notes=0, reads=0)
scan_case("previous-consumer-with-wrong-outer-interpreter", raw=git_object("bf5a53f5c4c49368203296eec7c5d4f1e86b4d9d", CONSUMER), failures=2, notes=0, reads=0)
scan_case("same-old-pins-in-an-ordinary-current-consumer", consumer="scripts/current_consumer.py", failures=2, notes=0, reads=0)
scan_case("changed-consumer-code", raw=RAW + b"\n# changed\n", failures=2, notes=0, reads=0)
scan_case("decoded-equivalent-but-different-raw-consumer", raw=RAW.replace(b"\n", b"\r\n"), failures=2, notes=0, reads=0)
scan_case("missing-original-gate", history={p: b for p, b in HISTORICAL.items() if p != "scripts/linux_gate.py"}, failures=2, notes=0, reads=1)
scan_case("wrong-original-gate", history={**HISTORICAL, "scripts/linux_gate.py": HISTORICAL["scripts/linux_gate.py"] + b"\n"}, failures=2, notes=0, reads=1)
scan_case("missing-original-cli", history={p: b for p, b in HISTORICAL.items() if p != "scripts/linux_cli_install_control.py"}, failures=2, notes=0, reads=2)
scan_case("wrong-original-cli", history={**HISTORICAL, "scripts/linux_cli_install_control.py": HISTORICAL["scripts/linux_cli_install_control.py"] + b"\n"}, failures=2, notes=0, reads=2)
paths = list(OLD)
scan_case("wrong-stale-subject", target_map={OLD[paths[0]]: paths[1], OLD[paths[1]]: paths[0]}, failures=2, notes=0, reads=0)
report = {"status": "GREEN_ACTUAL_TOOL_SECTION_CONTROLS", "tool_sha256": hashlib.sha256(SOURCE).hexdigest(),
          "tested": "Actual shared predicate functions and exact complete5b AST, not a mirror implementation",
          "cases": RESULTS, "actual_original_objects_verified": {p: hashlib.sha256(b).hexdigest() for p, b in HISTORICAL.items()},
          "consumer_sha256": hashlib.sha256(RAW).hexdigest(), "product_imports_or_tests": False,
          "initial_harness_correction": "Wrong-subject fixture first named a path absent from changed_sha, violating the real stale_of invariant and raising KeyError. It now swaps two existing subjects; no predicate/scan change.",
          "full_official_pre_gate": "Still required on exact detached qualifying source", "runtime_native_or_phase_acceptance": False}
data = (json.dumps(report, indent=2) + "\n").encode()
dest = OUT / "ACTUAL-TOOL-CONTROLS.json"
if dest.exists():
    raise RuntimeError("Preserve prior actual tool controls")
dest.write_bytes(data)
(OUT / "pregate-after.py").write_bytes(SOURCE)
print(json.dumps({"status": report["status"], "cases": len(RESULTS), "artifact": str(dest), "sha256": hashlib.sha256(data).hexdigest()}))
