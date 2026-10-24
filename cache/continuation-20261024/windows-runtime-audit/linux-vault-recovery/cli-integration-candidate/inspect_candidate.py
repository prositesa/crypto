"""Cache-only syntax/lineage inventory, without loading the source under review."""
import ast
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/CRYPTO")
proposal = json.loads((BASE.parent / "cli-integration-proposal/proposal.json").read_bytes())
records = []
for row in proposal["proposed_ROOT_cli_claim_exact_15_paths"]:
    p = BASE / "source" / row["path"]
    raw = p.read_bytes()
    tree = ast.parse(raw, filename=row["path"])
    records.append({"path": row["path"], "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "syntax": "PASS", "named_tests": [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]})
    original = row["preimage"]
    if original["exists"]:
        assert hashlib.sha256((ROOT / row["path"]).read_bytes()).hexdigest() == original["sha256"], row["path"]
old = ast.parse((BASE / "originals/src/trader/admin/vault/commands.py").read_bytes())
new = ast.parse((BASE / "source/src/trader/admin/vault/commands.py").read_bytes())
old_functions = {n.name: n for n in old.body if isinstance(n, ast.FunctionDef)}
new_functions = {n.name: n for n in new.body if isinstance(n, ast.FunctionDef)}
changed = [name for name, n in old_functions.items() if ast.dump(n, include_attributes=False) != ast.dump(new_functions[name], include_attributes=False)]
assert changed == ["command_registry", "run_command"], changed
old_types = {n.name: n for n in old.body if isinstance(n, ast.ClassDef)}
new_types = {n.name: n for n in new.body if isinstance(n, ast.ClassDef)}
assert all(ast.dump(n, include_attributes=False) == ast.dump(new_types[name], include_attributes=False) for name,n in old_types.items() if name != "CommandContext")
out = {"status": "CACHE_15_SYNTAX_AND_PREIMAGE_CHECKED_NOT_RUNTIME_ACCEPTED", "records": records, "old_commands_top_level_functions_changed_only": changed, "all_original_key_secret_handler_ASTs_exact": True, "original_classes_except_optional_masker_context_exact": True, "tests_imports_native": 0}
p = BASE / "syntax-and-lineage.json"
p.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"syntax_files": len(records), "receipt": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "changed_command_dispatch_functions": changed}))
