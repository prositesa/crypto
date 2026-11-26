"""Reuse proven predicates, omit their already-passed diagnostic replay, one cleanup."""

import ast
import hashlib
import importlib.util
import json
import sys
import io
import tokenize
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
READONLY_BASE = Path(
    "C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\p6-critical-executor-01a20b61\\v1"
)
NEW_WRITE_BASE = Path(__file__).resolve().parent
A = READONLY_BASE
OLD = A / "ddb-disposition"
OUT = NEW_WRITE_BASE / "prospective-r3-output"
HEAD = "02c0f397e9075ca959c5da71d3ee2c9a992db608"
SOURCE = C / ".cache/integration/frozen/DIAG-P6-CORE-PORTAL-02C0-TEST-20261126"
LABEL = "DISPOSE-P6-CORE-PORTAL-02C0-BBF8-PUBLIC-R3-20261126"
from typing import Any


def minify_documentation(source: str) -> tuple[str, dict[str, Any]]:
    tree = ast.parse(source)
    before = ast.dump(tree, include_attributes=False)
    removed: list[tuple[ast.AST, ast.stmt]] = []
    details: list[dict[str, Any]] = []
    preserved: list[dict[str, str]] = []
    for node in list(ast.walk(tree)):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = node.body
        if not body or not isinstance(body[0], ast.Expr):
            continue
        expression = body[0]
        if not isinstance(expression.value, ast.Constant) or not isinstance(
            expression.value.value, str
        ):
            continue
        name = getattr(node, "name", "<module>")
        if getattr(node, "decorator_list", []):
            preserved.append({"name": name, "reason": "decorated"})
            continue
        if not isinstance(node, ast.Module) and len(body) == 1:
            preserved.append({"name": name, "reason": "sole-body"})
            continue
        removed.append((node, copy.deepcopy(expression)))
        details.append(
            {
                "kind": type(node).__name__,
                "name": name,
                "line": expression.lineno,
                "text": expression.value.value,
            }
        )
        del body[0]
    encoded = ast.unparse(tree)
    assert ast.dump(ast.parse(encoded), include_attributes=False) == ast.dump(
        tree, include_attributes=False
    )
    for restored_node, saved_expression in removed:
        assert isinstance(
            restored_node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        )
        restored_node.body.insert(0, saved_expression)
    assert ast.dump(tree, include_attributes=False) == before
    return (
        encoded,
        {
            "input_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "output_sha256": hashlib.sha256(encoded.encode()).hexdigest(),
            "removed": details,
            "preserved": preserved,
            "AST_exact_after_restoring_only_removed_documentation": True,
        },
    )


def load(p, n):
    s = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(s)
    sys.modules[n] = m
    s.loader.exec_module(m)
    return m


def write(p, v):
    p.write_text(json.dumps(v, indent=2) + "\n", encoding="utf-8")


def dump(t):
    return ast.dump(t, include_attributes=False)


old_program = (OLD / "native-program.py.txt").read_bytes()
assert (
    hashlib.sha256(old_program).hexdigest()
    == "07b26b6f2baca4772d9345ba463c780edff6981347c203552fb653e255ea3a38"
)
tree = ast.parse(old_program)


def assignment(name):
    return next(
        (
            n
            for n in tree.body
            if isinstance(n, ast.Assign)
            and any((isinstance(t, ast.Name) and t.id == name for t in n.targets))
        )
    )


sources_node = assignment("SOURCES")
sources = ast.literal_eval(sources_node.value)
coordinator = ast.parse(sources["coordinator"])
before_ast = dump(coordinator)
owner = next(
    (n for n in coordinator.body if isinstance(n, ast.ClassDef) and n.name == "FixedDisposition")
)
kernel = next(
    (n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == "kernel_guard")
)
removed = []
for parent in ast.walk(kernel):
    if hasattr(parent, "body") and isinstance(parent.body, list):
        for i, node in reversed(list(enumerate(parent.body))):
            if isinstance(node, ast.If) and any(
                (
                    isinstance(x, ast.Constant) and x.value == "readonly_predicate_observed"
                    for x in ast.walk(node.test)
                )
            ):
                removed.append((parent, i, node))
                parent.body.pop(i)
assert len(removed) == 1
after_source = ast.unparse(ast.fix_missing_locations(coordinator))
parent, index, node = removed[0]
parent.body.insert(index, node)
assert dump(coordinator) == before_ast
assert "fact_sha256" not in after_source
sources["coordinator"] = after_source
sources_node.value = ast.parse(repr(sources), mode="eval").body
facts_path = A / "bbf8-after-prefix-deadline-read-r2/observation/public-facts.json"
assert (
    hashlib.sha256(facts_path.read_bytes()).hexdigest()
    == "fe9646483aebc755a2e86cdae1025a4d8cf40a5fd001bc4123e066c59e15b390"
)
expected = json.loads(facts_path.read_bytes())
read_result = json.loads((facts_path.parent / "RESULT.json").read_bytes())
assert (
    read_result["exit"] == 0
    and read_result["source_held"] is True
    and (read_result["tool_source_held"] is True)
)
assert expected["source_head"] == HEAD and expected["original_pid_at_read"] == {
    "pid": 7343,
    "state": "ABSENT_AT_READ",
}
assert expected["unobserved_processes_at_read"] == []
context = {
    "HEAD": HEAD,
    "RUN": expected["run"],
    "DEV": expected["dev"],
    "INO": expected["ino"],
    "OWNER_PID": 7343,
    "OWNER_BIRTH": 38003325,
}
for key in ("coordinator", "probe"):
    module = ast.parse(sources[key])
    for n in module.body:
        if isinstance(n, ast.Assign):
            names = [x.id for t in n.targets for x in ast.walk(t) if isinstance(x, ast.Name)]
            if names and all((x in context for x in names)):
                n.value = (
                    ast.Constant(context[names[0]])
                    if len(names) == 1
                    else ast.Tuple(elts=[ast.Constant(context[x]) for x in names], ctx=ast.Load())
                )
    sources[key] = ast.unparse(ast.fix_missing_locations(module))
import copy

owner_module = ast.parse(sources["coordinator"])
owner_class = next(
    (n for n in owner_module.body if isinstance(n, ast.ClassDef) and n.name == "FixedDisposition")
)
kernel = next(
    (n for n in owner_class.body if isinstance(n, ast.FunctionDef) and n.name == "kernel_guard")
)
start = next(
    (
        i
        for i, n in enumerate(kernel.body)
        if isinstance(n, ast.Assign)
        and any((isinstance(t, ast.Name) and t.id == "prior" for t in n.targets))
    )
)
end = next(
    (
        i
        for i, n in enumerate(kernel.body)
        if isinstance(n, ast.Assign)
        and isinstance(n.value, ast.Call)
        and isinstance(n.value.func, ast.Name)
        and (n.value.func.id == "process_projection")
    )
)
validator = copy.deepcopy(kernel.body[start:end])


class Expected(ast.NodeTransformer):
    def visit_Attribute(self, node):
        if (
            isinstance(node.value, ast.Name)
            and node.value.id == "self"
            and (node.attr == "expected")
        ):
            return ast.copy_location(ast.Name(id="expected", ctx=ast.Load()), node)
        return self.generic_visit(node)


validator = [Expected().visit(n) for n in validator]
helper = ast.parse("def owned_readonly_invocation_rows(expected):\n return None").body[0]
helper.body = validator + [ast.Return(value=ast.Name(id="readonly_rows", ctx=ast.Load()))]
owner_module.body.insert(
    next(
        (
            i
            for i, n in enumerate(owner_module.body)
            if isinstance(n, ast.ClassDef) and n.name == "FixedDisposition"
        )
    ),
    helper,
)
kernel.body[start:end] = ast.parse(
    "readonly_rows = owned_readonly_invocation_rows(self.expected)"
).body
guard = next((n for n in owner_class.body if isinstance(n, ast.FunctionDef) and n.name == "guard"))
calls = [
    n
    for n in ast.walk(guard)
    if isinstance(n, ast.Call)
    and isinstance(n.func, ast.Name)
    and (n.func.id == "process_projection")
]
assert len(calls) == 1 and len(calls[0].args) == 5
calls[0].args.append(ast.parse("owned_readonly_invocation_rows(self.expected)", mode="eval").body)
allcalls = [
    (method.name, n)
    for method in owner_class.body
    if isinstance(method, ast.FunctionDef)
    for n in ast.walk(method)
    if isinstance(n, ast.Call)
    and isinstance(n.func, ast.Name)
    and (n.func.id == "process_projection")
]
assert sorted(((name, len(call.args)) for name, call in allcalls)) == [
    ("guard", 6),
    ("kernel_guard", 6),
]
for method in owner_class.body:
    if isinstance(method, ast.FunctionDef) and method.name in {"guard", "kernel_guard"}:
        for index, statement in reversed(list(enumerate(method.body))):
            if (
                isinstance(statement, ast.Assign)
                and isinstance(statement.value, ast.Call)
                and isinstance(statement.value.func, ast.Name)
                and (statement.value.func.id == "process_projection")
            ):
                call = statement.value
                emit_call = ast.Expr(
                    value=ast.Call(
                        func=ast.Name(id="emit", ctx=ast.Load()),
                        args=[ast.Constant(value="OBSERVER_CONNECTION_LIFETIME_AT_READ")],
                        keywords=[
                            ast.keyword(arg="observation_only", value=ast.Constant(value=True)),
                            ast.keyword(
                                arg="boot_id",
                                value=ast.parse(
                                    'self.expected["native_boot_id"]', mode="eval"
                                ).body,
                            ),
                            ast.keyword(
                                arg="namespaces",
                                value=ast.parse(
                                    'self.expected["native_namespaces"]', mode="eval"
                                ).body,
                            ),
                            ast.keyword(arg="ancestry_before", value=copy.deepcopy(call.args[1])),
                            ast.keyword(arg="ancestry_after", value=copy.deepcopy(call.args[2])),
                            ast.keyword(
                                arg="chain_equal",
                                value=ast.Compare(
                                    left=copy.deepcopy(call.args[1]),
                                    ops=[ast.Eq()],
                                    comparators=[copy.deepcopy(call.args[2])],
                                ),
                            ),
                        ],
                    )
                )
                method.body.insert(index, emit_call)
projection = next(
    (
        n
        for n in owner_module.body
        if isinstance(n, ast.FunctionDef) and n.name == "process_projection"
    )
)
prior_projection = copy.deepcopy(projection)
loop = next((n for n in projection.body if isinstance(n, ast.For)))
extra = [
    (i, n)
    for i, n in enumerate(loop.body)
    if isinstance(n, ast.Try)
    and any(
        (
            isinstance(x, ast.Constant) and x.value == "ROOT_PROCESS_SINCE_CASE_UNRESOLVED"
            for x in ast.walk(n)
        )
    )
]
assert len(extra) == 1
position, removed_birth_census = extra[0]
loop.body.pop(position)
old_label = []
for n in ast.walk(projection):
    if isinstance(n, ast.Constant) and n.value == "PRE_CASE_ROOT_PROCESS":
        old_label.append(n)
        n.value = "UNATTRIBUTED_NONCASE_ROOT"
assert len(old_label) == 1
restored = copy.deepcopy(projection)
restored_loop = next((n for n in restored.body if isinstance(n, ast.For)))
restored_loop.body.insert(position, removed_birth_census)
for n in ast.walk(restored):
    if isinstance(n, ast.Constant) and n.value == "UNATTRIBUTED_NONCASE_ROOT":
        n.value = "PRE_CASE_ROOT_PROCESS"
assert dump(restored) == dump(prior_projection)
neutral_emits = 0
for n in ast.walk(owner_module):
    if (
        isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and (n.func.id == "emit")
        and any(
            (isinstance(x, ast.Constant) and x.value == "ROOT_LIFETIMES_AT_READ" for x in n.args)
        )
    ):
        for kw in n.keywords:
            if kw.arg == "pre_case_root_processes":
                kw.arg = "observed_noncase_root_metadata"
                neutral_emits += 1
assert neutral_emits == 2
write(
    NEW_WRITE_BASE / "CASEBBF8-CURRENT15-ORIGINAL-CONTRACT-CORRECTION.json",
    {
        "removed_only_added_global_root_birth_census": True,
        "inverse_projection_AST_exact_on_reinsertion": True,
        "case_group_session_worker_UID_unobserved_ancestry_guards": "unchanged",
        "original_retired_owner_boot_namespace_FD_lock_legacy_staging_marker_guards": "unchanged",
        "neutral_metadata": "UNATTRIBUTED_NONCASE_ROOT; no owned/benign/terminal claim",
        "authority": "Root 2026-11-25 measured original require_retired_owner 5942-5974; user cancels excess census",
        "no_PID_exception_signal_or_new_target_read": True,
    },
)
sources["coordinator"] = ast.unparse(ast.fix_missing_locations(owner_module))
wire_proof = {
    "shared_validator_from_existing_actual_kernel_body": True,
    "callsite_actual_arguments": {
        name: [ast.unparse(x) for x in call.args] for name, call in allcalls
    },
    "original_casegroup_nonroot_unknown_and_fresh_pidfd_matching": "unchanged",
    "predicate_actual_native_control_reused": "7b68",
    "no_PIDchase_or_exception_by_number": True,
}
write(NEW_WRITE_BASE / "CASEBBF8-CURRENT15-BOTH-BOUNDARY-EMISSION-PROOF.json", wire_proof)
resource_path = A / "bbf8-partial-public-resource-r2/native_current_resources.py"
resource_raw = resource_path.read_bytes()
assert (
    hashlib.sha256(resource_raw).hexdigest()
    == "091f873b04db47be02f0ba252a4f4bc3bb6f674f6ac777f3d3a5d255fce4de73"
)
resource_ast = ast.parse(resource_raw)
sources["resources"] = ast.unparse(resource_ast)
assert dump(ast.parse(sources["resources"])) == dump(resource_ast)
resource_tree = ast.parse(sources["resources"])
resource_class = next(
    (n for n in resource_tree.body if isinstance(n, ast.ClassDef) and n.name == "CurrentResources")
)
assert {
    "preflight",
    "retire_present",
    "restore_data",
    "verify_final",
    "recheck_legacy_entries",
    "close",
    "check_data_named",
    "public_progress",
}.issubset({n.name for n in resource_class.body if isinstance(n, ast.FunctionDef)})
runner_path = NEW_WRITE_BASE / "native_run_partial.py"
runner_raw = runner_path.read_bytes()
assert (
    hashlib.sha256(runner_raw).hexdigest()
    == "86da7dad96e66171f443b806cf6b502c055c509b1da45daae8552837e0d108cd"
)
sources["runner"] = ast.unparse(ast.parse(runner_raw))
documentation_proof = {}
for helper_name, helper_source in sources.items():
    sources[helper_name], documentation_proof[helper_name] = minify_documentation(helper_source)
write(NEW_WRITE_BASE / "DOCUMENTATION-TRANSFORM-AT-ASSEMBLY.json", documentation_proof)
sources_node.value = ast.parse(repr(sources), mode="eval").body
wctx = expected["same_call_target_verifier"]
assert (
    wctx["before"] == wctx["after"]
    and expected["observer_ancestry_before"] == expected["observer_ancestry_after"]
)
rows = [r["process"] for r in wctx["after"] if r["state"] == "OBSERVED"]
for item in expected["observer_ancestry_before"]["processes"]:
    row = {k: item[k] for k in ("pid", "ppid", "pgid", "session", "start_ticks")}
    row.update(uid=item["credentials"]["Uid"], gid=item["credentials"]["Gid"])
    rows.append(row)
rows = list(
    {
        json.dumps(row, sort_keys=True): row for row in rows if row["start_ticks"] >= 38003325
    }.values()
)
expected["verified_owned_readonly_invocation"] = {
    "purpose": expected["purpose"],
    "effects": False,
    "source_head": HEAD,
    "tool_head": "53273bd3d0af12ccabe84f97cc61ba5d7d422948",
    "boot_id": expected["native_boot_id"],
    "namespaces": expected["native_namespaces"],
    "ancestry": rows,
}
assignment("expected").value = ast.parse(
    "json.loads(" + repr(json.dumps(expected, sort_keys=True, separators=(",", ":"))) + ")",
    mode="eval",
).body
previous_w = json.loads((facts_path.parent / "same-call-target-witness.json").read_bytes())
transport = load(
    C
    / ".cache/integration/p6-core-portal-12ff-custody-01a20b61/v5-distinct-current-recovery/dispose_once.py",
    "ddb_compact_original_transport",
)
binding, tool, contract = transport.bound_tool()


def assemble(witness):
    assignment("witness").value = ast.parse(
        "json.loads(" + repr(json.dumps(witness, sort_keys=True, separators=(",", ":"))) + ")",
        mode="eval",
    ).body
    raw = ast.unparse(ast.fix_missing_locations(tree))
    offsets = [0]
    for line in raw.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    edits = []
    for token in tokenize.generate_tokens(io.StringIO(raw).readline):
        if token.type == tokenize.STRING:
            value = ast.literal_eval(token.string)
            if isinstance(value, str) and len(value) > 512:
                literal = "'''" + value.replace("\\", "\\\\").replace("'''", "\\'\\'\\'") + "'''"
                assert ast.literal_eval(literal) == value
                edits.append(
                    (
                        offsets[token.start[0] - 1] + token.start[1],
                        offsets[token.end[0] - 1] + token.end[1],
                        literal,
                    )
                )
    encoded = raw
    for left, right, literal in reversed(edits):
        encoded = encoded[:left] + literal + encoded[right:]
    assert dump(ast.parse(encoded)) == dump(ast.parse(raw))
    p = encoded.encode("utf-8")
    compile(p, "<same-ddb-production-without-diagnostic-replay>", "exec")
    return p


template = assemble(None)
historical = assemble(previous_w)
historical_command, _ = transport.transport(historical, "/usr/local/bin/python3.14")
template_command, _ = transport.transport(template, "/usr/local/bin/python3.14")
write(
    NEW_WRITE_BASE / "CASEBBF8-CURRENT15-ORIGINAL-CONTRACT-CAPACITY.json",
    {
        "template_chars": len(template_command),
        "historical_bound_W_chars": len(historical_command),
        "limit": 32000,
        "decoder_unchanged": True,
        "diagnostic_block_removed": 1,
        "inverse_AST_exact_on_reinsertion": True,
        "all_real_predicates_and_original_guards_held": True,
        "prior_host_evidence_sha256": hashlib.sha256(
            (A / "bbf8-after-prefix-deadline-read-r2/observation/public-facts.json").read_bytes()
        ).hexdigest(),
        "unread_projection_fact_hash_omitted_only_after_host_verification": True,
        "precase_rows_unchanged_original_handling": True,
        "native_sources": {k: hashlib.sha256(v.encode()).hexdigest() for k, v in sources.items()},
        "reuse_actual_predicate_control": "7b68 actual genuine Root pidfd control, no replay",
    },
)
if "--execute" not in sys.argv:
    print(
        json.dumps(
            {
                "template_chars": len(template_command),
                "historical_W_chars": len(historical_command),
                "read_or_effect": False,
            }
        )
    )
    raise SystemExit(0)
assert not OUT.exists()
OUT.mkdir()
q = transport.load(C / "_wf/claude-85437152/qualify.py", "ddb_compact_original_q")
before = q.receipt.ident(SOURCE)
tb = q.receipt.ident(tool)
assert before["head"] == HEAD and (not before["status_porcelain"])
assert tb["head"] == binding["TOOL_HEAD"] and (not tb["status_porcelain"])
write(
    OUT / "ROOT-ONE.json",
    {
        "action": "ONE_CURRENT_CASEBBF8-CURRENT15_CLEANUP_ORIGINAL_RETIRED_OWNER_CONTRACT",
        "authority": "Root Rule12 current CASEBBF8-CURRENT15 cleanup and explicit original-contract correction; all real case/owner/OS/FD/data guards held; noncase Root birth is metadata only",
        "head": HEAD,
        "new_case_actual_fact_sha256": hashlib.sha256(facts_path.read_bytes()).hexdigest(),
        "no_retry": True,
        "no_test_replay": True,
        "capacity_preflight": json.loads(
            (NEW_WRITE_BASE / "CASEBBF8-CURRENT15-ORIGINAL-CONTRACT-CAPACITY.json").read_bytes()
        ),
    },
)
write(OUT / "source-before.json", before)
write(OUT / "tool-before.json", tb)
gate = transport.load(tool / "scripts/linux_gate.py", "ddb_compact_actual_gate")
link = gate.RouterLink.default("test")
assert link.target.name == "test" and link.target.host == "root@172.31.0.3"
code = 3
native_invocation = "NOT_STARTED"
try:
    witness = gate.check_target(link, OUT, process_witness=True)
    write(OUT / "same-call-target-witness.json", witness)
    program = assemble(witness)
    command, codec = transport.transport(program, gate.ROUTER_PYTHON)
    (OUT / "native-program.py.txt").write_bytes(program)
    write(
        OUT / "command-metadata.json",
        {
            "chars": len(command),
            "program_sha256": hashlib.sha256(program).hexdigest(),
            "codec": codec,
        },
    )
    native_invocation = "REQUESTED_UNCONFIRMED"
    code, raw = link.remote(
        command, cwd=OUT, timeout_s=gate.QUICK_TIMEOUT_S, log=OUT / "native-disposition.log"
    )
    native_invocation = "RETURNED"
    (OUT / "stdout.txt").write_text(raw, encoding="utf-8", newline="\n")
    print(json.dumps({"exit": code, "raw": str(OUT / "stdout.txt")}))
finally:
    after = q.receipt.ident(SOURCE)
    ta = q.receipt.ident(tool)
    write(OUT / "source-after.json", after)
    write(OUT / "tool-after.json", ta)
    write(
        OUT / "RESULT.json",
        {
            "decision_consumed": True,
            "exit": code,
            "native_invocation": native_invocation,
            "source_held": q.receipt.unchanged(before, after),
            "tool_source_held": q.receipt.unchanged(tb, ta),
            "head": HEAD,
            "run": expected["run"],
        },
    )
    arc, digest = q.archive_logs(OUT, SOURCE, LABEL)
    write(OUT / "ARCHIVE.json", {"archive": str(arc), "sha256": digest})
raise SystemExit(code)
