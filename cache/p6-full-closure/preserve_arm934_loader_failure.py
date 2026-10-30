from pathlib import Path
import ast
import hashlib
import json

base = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure")
path = base / "run_official_core_repair934.py"
data = path.read_text(encoding="utf-8")
start = data.index("# Extract only the exact already-qualified preflight definition.")
end = data.index('assert len(selected) == len(set(selected))', start)
block = data[start:end]
before = data[:start] + 'preflight = load_module("root_934_selector_preflight", variant)\npreflight.preflight(repo, selected)\n' + data[end:]
before = before.replace("import ast\n", "", 1).replace("import re\n", "", 1)
saved = base / "run_official_core_repair934.before-loader-fix.py"
assert not saved.exists()
saved.write_text(before, encoding="utf-8", newline="\n")
ast.parse(before)
ast.parse(data)
record = {
    "format": "p6.arm934.cached-driver-preflight-failure.v1",
    "original_attempt": "exec61488 exit1 before gate module load/pack/SSH/native dispatch",
    "error": "Importing cache CLI runner executes its unconditional mode dispatcher; argv arch fails assert mode=='pytest'.",
    "failed_source_reconstructed_exact_from_known_minimal_diff": str(saved),
    "before_sha256": hashlib.sha256(saved.read_bytes()).hexdigest(),
    "after_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    "fix": "Extract exact AST FunctionDef preflight only into ast/re namespace; original cached variant bytes and all source/ZIP/official gate logic held.",
    "variant_sha256": "e9bb8050eac39bd563a2186fdddfd2c62805a0c26838574d484e11f3a50fb084",
    "test_imports": 0, "native_runs_in_failed_attempt": 0,
    "subsequent_attempt": "exec48276 RUNNING official ARM arch5; this receipt makes no result claim",
    "production_source_tests_gate_changes": 0,
}
(base / "account-custody-v1/core-startup-recovery/arm-driver-loader-failure.json").write_text(
    json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(record))
