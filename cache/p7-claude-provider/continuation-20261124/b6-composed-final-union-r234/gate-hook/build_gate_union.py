"""Development-only contextual AST/text union. Never imports or executes product code."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/p7-claude-provider/continuation-20261124"
HERE = CACHE / "b6-composed-final-union-r234/gate-hook"
R23 = CACHE / "b6-security-calls-union-r23"
R4 = CACHE / "b6-special-scenarios-r4"
PATHS = ("scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate_brain_composed.py")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert digest(R23 / "MANIFEST.json") == "390605050a68ad01575b187e86f0795f6120eee34e30b562f8393c22ffe1ed01"
assert digest(R4 / "MANIFEST.json") == "ecc66ef2fffa924a6be23ce10d51d303f00465147ee36fa8d2daaedd0332fb14"


def label(node):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    return None


def text_node(text, name):
    node = next(node for node in ast.parse(text).body if label(node) == name)
    lines = text.splitlines(keepends=True)
    start = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
    return "".join(lines[start - 1 : node.end_lineno])


def replace_node(text, name, replacement):
    original = text_node(text, name)
    assert text.count(original) == 1
    return text.replace(original, replacement.rstrip() + "\n")


def once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


gate = (R23 / "source" / PATHS[0]).read_text(encoding="utf-8")
special_gate = (R4 / "source" / PATHS[0]).read_text(encoding="utf-8")
for path in PATHS:
    destination = HERE / "before" / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes((R23 / "source" / path).read_bytes())

# Adopt only B6 inputs/finite grammar, keeping every unrelated actual e191/R23 node.
closure_node = next(n for n in ast.parse(special_gate).body if label(n) == "_BRAIN_COMPOSED_REQUIRED_SOURCE")
closure = set(ast.literal_eval(closure_node.value.args[0]))
closure.add("tests/unit/deploy/brain_security_controls.py")
closure.add("src/trader_safebox/data/MANIFEST.toml")
closure.update(("src/trader_harness/supervisor/attest_output.py", "src/trader_safebox/attestd/reply.py"))
gate = replace_node(gate, "_BRAIN_COMPOSED_REQUIRED_SOURCE", "_BRAIN_COMPOSED_REQUIRED_SOURCE: Final = frozenset({" + ",".join(repr(p) for p in sorted(closure)) + "})")
gate = replace_node(gate, "_BRAIN_COMPOSED_EXPECTATIONS", text_node(special_gate, "_BRAIN_COMPOSED_EXPECTATIONS"))
new_constants = (
    "_BRAIN_COMPOSED_RSS_CAP_BYTES", "_BRAIN_COMPOSED_RUNNER_UID",
    "_BRAIN_COMPOSED_RSS_ALLOCATION_BYTES", "_BRAIN_COMPOSED_FUNCTIONAL_WAIT_NS",
    "_BRAIN_COMPOSED_SPECIALS",
)
gate = once(gate, "_BRAIN_COMPOSED_MAX_WAIT_STATUS: Final = 65535", "_BRAIN_COMPOSED_MAX_WAIT_STATUS: Final = 65535\n" + "\n".join(text_node(special_gate, n).rstrip() for n in new_constants))
for name in ("_brain_composed_observation_refused", "_brain_composed_runner_refused", "_brain_composed_image_exit_refused"):
    gate = replace_node(gate, name, text_node(special_gate, name))
new_helpers = ("_brain_composed_status_refused", "_brain_composed_exec_failure_refused", "_brain_composed_memory_refused", "_brain_composed_cancel_refused")
gate = once(gate, "def _brain_composed_surface_read_refused(", "\n\n".join(text_node(special_gate, n).rstrip() for n in new_helpers) + "\n\n\ndef _brain_composed_surface_read_refused(")

gate = once(gate, 'for name in ("reader_pid", "source_pid", "started_mono_ns", "finished_mono_ns", "bytes")', 'for name in ("reader_pid", "source_pid", "started_mono_ns", "finished_mono_ns")')
gate = once(gate, '        or value["bytes"] > _BRAIN_COMPOSED_SURFACE_CAP', '''        or type(value["bytes"]) is not int
        or not 0 <= value["bytes"] <= _BRAIN_COMPOSED_SURFACE_CAP
        or (
            value["bytes"] == 0
            and not (surface == "stdin" and case["scenario"] in {"S11", "S25"})
        )''')
gate = once(gate, '    if surface in {"argv", "env", "stdin", "cwd"}:', '''    if surface == "stdin" and case["scenario"] in {"S11", "S25"} and (
        value["bytes"] != 0 or value["sha256"] != hashlib.sha256(b"").hexdigest()
    ):
        return True
    if surface in {"argv", "env", "stdin", "cwd"}:''')
gate = once(gate, 'runner_pid = case["workers"][1]["pid"]', 'runner_pid = next(child["pid"] for child in case["workers"] if child["role"] == "runner")')
gate = once(gate, '''        return (value["reader_pid"], value["reader_uid"], value["source_pid"]) != (
            runner_pid,
            1131,
            runner_pid,
        )''', '''        expected = {(runner_pid, 1131, runner_pid)}
        if case["scenario"] == "S19":
            core_pid = next(child["pid"] for child in case["workers"] if child["role"] == "core-cancel")
            expected.add((core_pid, 1001, core_pid))
        return (value["reader_pid"], value["reader_uid"], value["source_pid"]) not in expected''')
gate = once(gate, '''        not in {
            root_pid,
            case["security"]["proc_probe"]["attacker"]["pid"],
            *(child["pid"] for child in case["workers"]),
        }
    )


def _brain_composed_poison_refused''', '''        not in {
            case["security"]["proc_probe"]["attacker"]["pid"],
            *(child["pid"] for child in case["workers"]),
            *(() if case["scenario"] == "S16" else (root_pid,)),
        }
    )


def _brain_composed_surface_sources_refused(
    reads: list[dict[str, Any]], surface: str, case: Mapping[str, Any], root_pid: int
) -> bool:
    """Require every actual writer/reader exactly once; absence is never a clean scan."""
    if surface == "logs":
        sources = {
            case["security"]["proc_probe"]["attacker"]["pid"],
            *(child["pid"] for child in case["workers"]),
            *(() if case["scenario"] == "S16" else (root_pid,)),
        }
        return len(reads) != len(sources) or {row["source_pid"] for row in reads} != sources
    if surface == "results":
        sources = {
            (child["pid"], 1131 if child["role"] == "runner" else 1001, child["pid"])
            for child in case["workers"]
            if child["role"] in {"runner", "core-cancel"}
        }
        return len(reads) != len(sources) or {
            (row["reader_pid"], row["reader_uid"], row["source_pid"]) for row in reads
        } != sources
    return len(reads) != 1


def _brain_composed_poison_refused''')
gate = once(gate, '''        "surface_reads",
    }:
        return True
    if (
        value["names"]''', '''        "surface_reads",
        "unobserved_surfaces",
    }:
        return True
    unobserved = ["argv", "env", "stdin", "cwd"] if case["scenario"] in {"S16", "S22"} else []
    if value["unobserved_surfaces"] != unobserved:
        return True
    surfaces = tuple(name for name in _BRAIN_COMPOSED_LEAK_SURFACES if name not in unobserved)
    if (
        value["names"]''')
gate = once(gate, '''        if type(value[surface_field]) is not dict or set(value[surface_field]) != set(
            _BRAIN_COMPOSED_LEAK_SURFACES
        ):''', '''        if type(value[surface_field]) is not dict or set(value[surface_field]) != set(surfaces):''')
gate = once(gate, '    for surface in _BRAIN_COMPOSED_LEAK_SURFACES:\n        reads = value["surface_reads"][surface]', '    for surface in surfaces:\n        reads = value["surface_reads"][surface]')
gate = once(gate, '''        if surface == "stdin" and (
            len(reads) != 1 or reads[0]["sha256"] != case["observation"]["stdin_sha256"]
        ):''', '''        if _brain_composed_surface_sources_refused(reads, surface, case, root_pid):
            return True
        if surface == "stdin" and reads[0]["sha256"] != case["observation"]["stdin_sha256"]:''')
assert gate.count('runner = case["workers"][1]') == 2
gate = gate.replace('runner = case["workers"][1]', 'runner = next(child for child in case["workers"] if child["role"] == "runner")')
gate = once(gate, '''    if attacker["pid"] in {
        case["observation"]["pid"],
        *(child["pid"] for child in case["workers"]),
    }:''', '''    occupied = {root_pid, *(child["pid"] for child in case["workers"])}
    if "observation" in case:
        occupied.add(case["observation"]["pid"])
    elif "exec_failure" in case:
        occupied.add(case["exec_failure"]["pid"])
    if attacker["pid"] in occupied:''')

findings = text_node(special_gate, "brain_composed_native_findings")
findings = once(findings, '    cli_pids: set[int] = set()', '    cli_pids: set[int] = set()\n    failed_exec_pids: set[int] = set()')
findings = once(findings, 'required = {"scenario", "runner", "workers"}', 'required = {"scenario", "runner", "workers", "security"}')
findings = once(findings, 'cli_pids.add(case["exec_failure"]["pid"])', 'failed_exec_pids.add(case["exec_failure"]["pid"])')
findings = once(findings, '''        if scenario == "S20" and _brain_composed_memory_refused(case["resource_preflight"]):
            return failure
    if (
        len(workers) != _BRAIN_COMPOSED_CASE_COUNT * _BRAIN_COMPOSED_WORKER_COUNT
        or len(cli_pids) != _BRAIN_COMPOSED_CASE_COUNT - 1
        or cli_pids & {row[0] for row in workers}
    ):''', '''        if scenario == "S20" and _brain_composed_memory_refused(case["resource_preflight"]):
            return failure
        if _brain_composed_security_refused(case, report["root_pid"]):
            return failure
        attacker = case["security"]["proc_probe"]["attacker"]
        workers.add((attacker["pid"], attacker["start_ticks"]))
    worker_count = _BRAIN_COMPOSED_CASE_COUNT * (
        _BRAIN_COMPOSED_WORKER_COUNT + _BRAIN_COMPOSED_SECURITY_WORKER_COUNT
    )
    worker_pids = {row[0] for row in workers}
    if (
        len(workers) != worker_count
        or len(worker_pids) != worker_count
        or len(cli_pids) != _BRAIN_COMPOSED_CASE_COUNT - 2
        or len(failed_exec_pids) != 1
        or cli_pids & worker_pids
        or failed_exec_pids & (cli_pids | worker_pids)
        or report["root_pid"] in cli_pids | worker_pids | failed_exec_pids
    ):''')
gate = replace_node(gate, "brain_composed_native_findings", findings)

tests = (R23 / "source" / PATHS[1]).read_text(encoding="utf-8")
special_tests = (R4 / "source" / PATHS[1]).read_text(encoding="utf-8")
for name in ("SCENARIOS", "EXPECTED"):
    tests = replace_node(tests, name, text_node(special_tests, name))
grammar = text_node(special_tests, "_grammar_data")
grammar = once(grammar, '"stdin_sha256": "5" * 64,', '"stdin_sha256": hashlib.sha256(b"synthetic-stdin").hexdigest(),')
grammar = once(grammar, '    before = {"dev": 1,', '''    for case in cases:
        case["security"] = _security_grammar_data(case)
    before = {"dev": 1,''')
tests = replace_node(tests, "_grammar_data", grammar)
security_grammar = text_node(tests, "_security_grammar_data")
security_grammar = once(security_grammar, 'def _security_grammar_data(pid: int) -> dict[str, Any]:', 'def _security_grammar_data(case: dict[str, Any]) -> dict[str, Any]:')
start = security_grammar.index('    surfaces = {')
end = security_grammar.index('    return {', start)
security_grammar = security_grammar[:start] + '''    runner = next(child for child in case["workers"] if child["role"] == "runner")
    pid = runner["pid"] - 2
    attacker_pid = pid + 4
    unobserved = ["argv", "env", "stdin", "cwd"] if case["scenario"] in {"S16", "S22"} else []
    surfaces = {
        name: ("synthetic-" + name).encode("ascii")
        for name in gate._BRAIN_COMPOSED_LEAK_SURFACES
        if name not in unobserved
    }
    reads: dict[str, list[dict[str, Any]]] = {}
    for index, (name, raw) in enumerate(surfaces.items()):
        identities = [(case.get("observation", {}).get("pid", pid), 1101, pid)]
        if name == "results":
            identities = [(runner["pid"], 1131, runner["pid"])]
            if case["scenario"] == "S19":
                core = next(child for child in case["workers"] if child["role"] == "core-cancel")
                identities.append((core["pid"], 1001, core["pid"]))
        elif name == "logs":
            sources = [child["pid"] for child in case["workers"]] + [attacker_pid]
            if case["scenario"] != "S16":
                sources.insert(0, 650)
            identities = [(650, 0, source) for source in sources]
        rows = []
        for reader_pid, reader_uid, source_pid in identities:
            rows.append({
                "reader_pid": reader_pid, "reader_uid": reader_uid, "source_pid": source_pid,
                "started_mono_ns": 40 + index * 2, "finished_mono_ns": 41 + index * 2,
                "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "hits": 0,
            })
        if name == "stdin":
            rows[0]["sha256"] = case["observation"]["stdin_sha256"]
            if case["scenario"] in {"S11", "S25"}:
                rows[0]["bytes"] = 0
        reads[name] = rows
    observed = [row for rows in reads.values() for row in rows]
''' + security_grammar[end:]
security_grammar = once(security_grammar, '"surface_reads": reads,', '"surface_reads": reads,\n            "unobserved_surfaces": unobserved,')
security_grammar = once(security_grammar, '"scan_started_mono_ns": 40,', '"scan_started_mono_ns": min(row["started_mono_ns"] for row in observed),')
security_grammar = once(security_grammar, '"scan_finished_mono_ns": 51,', '"scan_finished_mono_ns": max(row["finished_mono_ns"] for row in observed),')
security_grammar = once(security_grammar, '_worker("proc-attacker", 1131, pid + 3)', '_worker("proc-attacker", 1131, attacker_pid)')
tests = replace_node(tests, "_security_grammar_data", security_grammar)

# R2/R3/R23 negative oracles remain byte/AST held, with only common DATA widened above.
new_test_names = (
    "test_receipt_grammar_distinguishes_the_twenty_six_original_paths",
    "test_special_routes_require_actual_distinct_receipt_contracts",
    "test_model_refusal_never_accepts_a_fabricated_cli_observation",
    "test_core_cancel_binds_the_original_runner_peer_read_to_real_core_worker",
)
tests += "\n\n" + "\n\n".join(text_node(special_tests, n).rstrip() for n in new_test_names) + "\n"
tests += (HERE / "extra_tests.py.txt").read_text(encoding="utf-8")

for path, content in zip(PATHS, (gate, tests), strict=True):
    destination = HERE / "source" / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8", newline="\n")
print(json.dumps({"status": "CACHE_TEXT_UNION_PREPARED", "paths": list(PATHS), "runtime_executed": False}))
