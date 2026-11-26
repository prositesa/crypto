"""Pure local source/argv receipt; no RouterLink/default/main or target calls."""

import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

D = Path(__file__).resolve().parent
R = D.parents[1]
host, native = D / "prefix_admin.py", D / "prefix_native.py"
spec = importlib.util.spec_from_file_location("e996_prefix_render_only", host)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
cmd = module.command("census")
ast.parse(native.read_bytes())
tree = ast.parse(native.read_bytes())
phase = next(node for node in ast.walk(tree) if isinstance(node, ast.If) and ast.unparse(node.test) == "phase == 'census'")
effects = {"unlink", "rmdir", "fsync", "chmod", "chown", "fchmod", "fchown", "write", "pwrite", "kill", "killpg"}
is_effect = lambda node: isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in effects
all_effect_nodes = [node for node in ast.walk(tree) if is_effect(node)]
delete_nodes = {id(node) for branch in phase.orelse for node in ast.walk(branch)}
assert all(id(node) in delete_nodes for node in all_effect_nodes)
assert not any(is_effect(node) for branch in phase.body for node in ast.walk(branch))
argv = ["C:/Windows/System32/OpenSSH/ssh.exe", "-o", "BatchMode=yes", "172.31.0.5", cmd]
units = len(subprocess.list2cmdline(argv).encode("utf-16-le")) // 2 + 1
assert units < 32767
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
old = R / ".cache/p5-h3-parent-refusal-a390-20261126/admin_source_only_mode_contract_r2.py"
report = {
    "status": "SOURCE_ONLY_FROZEN_PREFIX_ADMIN_FIRST_CENSUS_READY_ROOT_ONLY",
    "host": str(host), "host_sha256": sha(host), "native": str(native), "native_sha256": sha(native),
    "native_bytes": len(native.read_bytes()), "remote_command_bytes": len(cmd.encode()),
    "sample_windows_ssh_command_utf16_including_NUL": units, "windows_limit": 32767,
    "sample_argv_is_render_only_not_actual_dispatch": True,
    "AST_Ruff": "PASS2 static-prefix-r2/report.json",
    "original_source_only_protocol": str(old), "original_protocol_sha256": sha(old),
    "actual_readonly_basis": str(R / ".cache/p5-h3-keyed-retirement-e996-20261126/actual-finding.json"),
    "actual_readonly_basis_sha256": sha(R / ".cache/p5-h3-keyed-retirement-e996-20261126/actual-finding.json"),
    "fixed_scope": {"run": module.RUN, "target": "test3", "namespace": [21, 27792857], "prefix": "/run/trader-sbox", "prefix_identity": [21, 17828927], "hardlink_exception": "ONLY four literal vault aliases in two measured closed groups dev21/ino21236690(size136) +ino21236691(size537); no product nlink change"},
    "census_branch_target_effect_calls": [],
    "all_native_effect_nodes_inside_explicit_delete_branch": len(all_effect_nodes),
    "kernel_lock": "Fresh actual .runner.lock EX|NB; file bytes/stat unchanged, no writing/truncation/breaking",
    "original_timer": "control._timer(2) once per invocation; no reset/retry/wait extension",
    "first_root_command_argv": ["C:/Python314/python.exe", "-I", str(host), "census"],
    "delete": "REFUSED without exact canonical Root ACK bound to actual fresh census +host/native source hashes; identical fresh full recheck first. Partial remaining view requires actual full baseline, fresh subset census and new Root ACK.",
    "source_namespace_next_step": "Pending separate current-e996 source-only adaptation/census/RootACK/marker-LAST; prefix stage never deletes or changes namespace/source/marker/DATA.",
    "runtime_or_target_calls_by_author": False, "original_case": "FAILED_INFRA_UNCHANGED_NO_NATIVE_PHASE_CREDIT"
}
(D / "PREFIX-FIRST-CENSUS.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
(D / "prefix-census-command.txt").write_text(subprocess.list2cmdline(report["first_root_command_argv"]) + "\n", encoding="utf-8")
print(json.dumps(report))
