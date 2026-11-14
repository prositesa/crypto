"""Guard-only correction: inspect selected constant tuple, not unrelated BinOps."""
import hashlib
import json
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
V = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1"
E = V / "actual-failed1-literal-adapter-v2"
E.mkdir(parents=True, exist_ok=False)
base = R / "_wf/codex-01a187fc/run_version_actual_failed1_bounded_20261114.py"
target = R / "_wf/codex-01a187fc/run_version_actual_failed1_bounded_v2_20261114.py"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
before = base.read_bytes()
assert sha(before) == "23020550720bb2fc0fcf0e99bcf69d1d1c203a67cbbce9903f61fc2e037bf63b"
assert not target.exists()
old = """            rows = ast.literal_eval(args[1])
            assert len(rows) == 16 and sum(type(row) is tuple and row == ('row', 'measured_mono_ns', 1001) and type(row[2]) is int for row in rows) == 1
"""
new = """            assert isinstance(args[1], ast.List) and len(args[1].elts) == 16
            selected_constant_rows = [tuple(element.value for element in row.elts) for row in args[1].elts if isinstance(row, ast.Tuple) and len(row.elts) == 3 and all(isinstance(element, ast.Constant) for element in row.elts)]
            assert sum(row == ('row', 'measured_mono_ns', 1001) and type(row[2]) is int for row in selected_constant_rows) == 1
"""
text = before.decode("utf-8")
assert text.count(old) == 1
after = text.replace(old, new, 1).encode("utf-8")
assert after.decode("utf-8").replace(new, old, 1).encode("utf-8") == before
compile(after, str(target), "exec")
target.write_bytes(after)
(E / "DERIVATION.json").write_text(json.dumps({"base_sha256": sha(before), "derived_sha256": sha(after), "scope": "ONLY selected-constant-AST guard, original full b904 decoratorhash and16rows/actualfailedID/3tuple/nativeint constraints retained", "cause": "Full table has exact unchanged harmless BinOp string repetitions; ast.literal_eval cannot evaluate those. No product failure or runtime launch.", "original_refusal": "d0490bdee941abe1eaf3eac712b65b82a36b7963dc37d5f1669b6d64471d6a7d", "inverse_exact": True, "original_tools_and_command_unchanged": True, "runtime": "UNRUN"}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"adapter": str(target), "sha256": sha(after), "status": "GUARD_ONLY_NOT_RUN"}))
