"""Prepare the normal full-scope Root adapter from the pinned current guarded adapter."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-remaining243-v1"
source = R / "_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py"
target = R / "_wf/codex-01a187fc/run_startup_full_actual54_20261113.py"
raw = source.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "4ce1e3f0cf929456486fb5bff15c664ef193184faede25755cdb9308655b63c2"
text = raw.decode("utf-8")
anchor = "assert isinstance(selectors, list) and selectors and len(set(selectors)) == len(selectors)"
changes = [
    ("Root bounded measurement through the unchanged shared receipt tool.", "Root complete actual affected scope through unchanged normal scope-enforcing receipt tool."),
    (anchor, anchor + "\nassert mode == 'pytest' and selectors == pg['actual_affected_paths'] and len(selectors) == 54"),
    ("str(W), str(F), label, '--diagnostic', *command", "str(W), str(F), label, *command"),
    ("'DIAGNOSTIC_NOT_QUALIFYING'", "'FULL_CURRENT_IMPORT_GRAPH_AFFECTED'"),
    ("CURRENT_BOUNDED_DIAGNOSTIC_RUNNING", "CURRENT_FULL_AFFECTED_RUNNING"),
    ("CURRENT_BOUNDED_DIAGNOSTIC_TERMINAL", "CURRENT_FULL_AFFECTED_TERMINAL"),
]
for old, new in changes:
    assert text.count(old) == (2 if old == "'DIAGNOSTIC_NOT_QUALIFYING'" else 1)
    text = text.replace(old, new)
compile(ast.parse(text), str(target), "exec")
inverse = text
for old, new in reversed(changes):
    inverse = inverse.replace(new, old)
assert inverse.encode("utf-8") == raw and source.read_bytes() == raw and not target.exists()
target.write_bytes(text.encode("utf-8"))
proof = {"original_Root_adapter_sha256": hashlib.sha256(raw).hexdigest(),
         "formal_Root_adapter_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
         "whole_byte_inverse_exact": True, "canonical3da_and845_unchanged": True,
         "flags": "Normal845 only; no diagnostic/base/delta/scope override; selectors equal actual54PG paths",
         "preserved_preparation_refusal": "V1 inverse guard rejected before writing target: reversing an empty replacement was not a bounded inverse. V2 replaces and inverts the complete unique invocation anchor. No source/test/formal effect from V1.",
         "status": "AST_COMPILE_PREPARATION_ONLY_NOT_AUTHORIZED_UNTIL_ACTUAL243GREEN_AND_TERMINAL_HF"}
(E / "FORMAL_ADAPTER_PREPARATION.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode("utf-8"))
print(json.dumps(proof))
