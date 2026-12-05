"""Build an unapplied fixed recovery proposal; parse/compile source, never import product code."""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).absolute().parent
CANON = Path("C:/Users/NSDAA/CRYPTO")
LIVE = CANON / "_wf/claude-85437152"
OUT = ROOT / "v2"
GATE_REF = "ff3cc1a922aef6fb22d29c5b545f403ae9a59b25"
RECOVERY_REF = "cbadb22c87493e03b0611c776bd5589817eb0bba"
EXPECTED = {
    "qualify.py": "a7fcbe9a3f69430dad5aca7ece578c1e9bcf010ce4d4a4bcaded2fdf49fab889",
    "run_with_receipt.py": "d90d74c0d925d719ccc9dbe1dae44cc0a9d714d6c376a2fe9ac974d60ed5a8d8",
    "pregate.py": "5ff22e4583645fa46205dce7f29df481fd903937d7838fb265cc1c1ef225f634",
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def save(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)


def source(ref: str) -> tuple[bytes, ast.Module, dict[str, ast.AST]]:
    raw = subprocess.check_output(["git", "show", ref + ":scripts/linux_gate.py"])
    tree = ast.parse(raw)
    nodes = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    return raw, tree, nodes


def strings(tree: ast.Module) -> dict[str, str]:
    values: dict[str, str] = {}

    def value(node: ast.AST) -> str:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name):
            return values[node.id]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return value(node.left) + value(node.right)
        raise ValueError

    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            try:
                values[node.target.id] = value(node.value)
            except (ValueError, KeyError):
                pass
    return values


def literal(tree: ast.Module, name: str) -> object:
    for node in tree.body:
        target = node.target if isinstance(node, ast.AnnAssign) else None
        if isinstance(node, ast.Assign):
            target = node.targets[0]
        if isinstance(target, ast.Name) and target.id == name:
            return ast.literal_eval(node.value)
    raise KeyError(name)


before = {}
for name, expected in EXPECTED.items():
    raw = (LIVE / name).read_bytes()
    assert sha(raw) == expected, "LIVE_BEFORE_CHANGED: " + name
    before[name] = raw
    save(OUT / "before" / (name + ".txt"), raw)

original_raw, original_tree, original_nodes = source(GATE_REF)
recovery_raw, recovery_tree, recovery_nodes = source(RECOVERY_REF)
original_strings = strings(original_tree)
clean_source = original_strings["_ROOT_ROLE_CLEAN"]
start_source = original_strings["_ROOT_ROLE_START"]
clean_nodes = {n.name: n for n in ast.parse(clean_source).body if isinstance(n, ast.FunctionDef)}
start_nodes = {n.name: n for n in ast.parse(start_source).body if isinstance(n, ast.FunctionDef)}
reader_path = ROOT.parent / "p8-original-primitive-recovery-read-offer-20261203/read-owner-fixed.py.txt"
reader_raw = reader_path.read_bytes()
assert sha(reader_raw) == "e85f73889a0b72e1ab483ebccd665b03db5993f6d565a78c39f27685c9600482"
reader_source = reader_raw.decode()
reader_nodes = {n.name: n for n in ast.parse(reader_raw).body if isinstance(n, ast.FunctionDef)}
fragments = {}


def fragment(text: str, node: ast.AST, origin: str, name: str) -> str:
    raw = ast.get_source_segment(text, node)
    assert raw is not None
    fragments[name] = {"source": origin, "bytes": len(raw.encode()), "sha256": sha(raw.encode()),
                       "ast_sha256": sha(ast.dump(node, include_attributes=False).encode())}
    return raw + "\n\n"


precondition = json.loads((CANON / ".cache/linux-gate/DIAG-P8-GROK-PRIVATE-TREE-FF3CC-NATIVE/run-0001/precondition-census.json").read_bytes())
native = precondition["census"]["raw"]["container"]
header = (
    "from __future__ import annotations\n"
    "import hashlib, json, os, re, select, socket, stat, sys, time\n"
    "from collections.abc import Mapping\nfrom dataclasses import dataclass\n"
    "from pathlib import Path\nfrom typing import Any, Self, cast\n"
    "run='DIAG-P8-GROK-PRIVATE-TREE-FF3CC-NATIVE--role-9b93e278f943cc04c952091c2add2abd'\n"
    "expected_root=(27,27674307)\nowned=[]\ntimer=-1\n"
    "flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC\n"
    "_ROOT_ROLE_RUN_RE=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}')\n"
    "ORIGINAL_DISPOSITION_SHA='5e111eca8309e091b9278d8d34b9aeae3297e3a629f206b2a29382fe8eaf3430'\n"
    "ORIGINAL_BINDING_SHA='6ba4d66b95bc9432f4378bd6ebec961ab2182cdda9c07530a762ece91eb5f9b7'\n"
    f"ORIGINAL_BOOT={native['boot_id']!r}\nORIGINAL_NAMESPACES={native['namespaces']!r}\n"
)
for name in ("STAT_PGRP", "STAT_STARTTIME", "ROOT_ROLE_MODE", "ROOT_ROLE_RUNS", "ROUTER_RUNS", "ROUTER_LOCK_NAME"):
    header += name + "=" + repr(literal(recovery_tree, name)) + "\n"

emitted_classes = set()


def error_class(name: str) -> str:
    if name in emitted_classes:
        return ""
    node = recovery_nodes[name]
    assert isinstance(node, ast.ClassDef)
    result = ""
    for base in node.bases:
        if isinstance(base, ast.Name) and isinstance(recovery_nodes.get(base.id), ast.ClassDef):
            result += error_class(base.id)
    emitted_classes.add(name)
    return result + fragment(recovery_raw.decode(), node, RECOVERY_REF, name)


program = header
for name in ("InfraError", "UsageError", "RouterBusyError"):
    program += error_class(name)
for name in ("validate_root_role_run", "_lock_record", "_stat_fields", "process_start", "owner_record", "group_members", "group_alive", "_RootRoleScope"):
    program += fragment(recovery_raw.decode(), recovery_nodes[name], RECOVERY_REF, name)
for name, node in reader_nodes.items():
    program += fragment(reader_source, node, str(reader_path), name)
program += fragment(clean_source, clean_nodes["capture"], GATE_REF + ":_ROOT_ROLE_CLEAN", "capture")


class BindingRead(ast.NodeTransformer):
    def visit_Name(self, node: ast.Name) -> ast.AST:
        if node.id == "name":
            return ast.copy_location(ast.Constant("binding.json"), node)
        if node.id == "limit":
            return ast.copy_location(ast.Constant(4194304), node)
        if node.id == "check_timer":
            return ast.copy_location(ast.Name("active", node.ctx), node)
        return node


binding_read = copy.deepcopy(start_nodes["read"])
binding_read.name = "grok_read_binding"
binding_read.args.args = binding_read.args.args[:1]
binding_read.args.defaults = []
binding_read.body = [n for n in binding_read.body if not (
    isinstance(n, ast.If) and isinstance(n.test, ast.Name) and n.test.id == "immutable")]
binding_read = ast.fix_missing_locations(BindingRead().visit(binding_read))
program += ast.unparse(binding_read) + "\n\n"
preserve = next(n for n in recovery_nodes["RouterLock"].body if isinstance(n, ast.FunctionDef) and n.name == "preserve")
preserve_source = fragment(recovery_raw.decode(), preserve, RECOVERY_REF, "RouterLock.preserve")
tail = (ROOT / "remote-tail.py.txt").read_text()
assert tail.count("    # ORIGINAL_P6_PRESERVE_METHOD") == 1
tail = tail.replace("    # ORIGINAL_P6_PRESERVE_METHOD", "    " + preserve_source.rstrip(), 1)
error = copy.deepcopy(recovery_nodes["_p6_original_recovery_program"])
# The original serializer is embedded in its string; keep its actual body by source.
p6_strings = [n.value for n in ast.walk(error) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
serializer_source = next(value for value in p6_strings if "def p6_recovery_error(error):" in value)
serializer_tree = ast.parse(serializer_source)
serializer = next(n for n in serializer_tree.body if isinstance(n, ast.FunctionDef) and n.name == "p6_recovery_error")
serializer.name = "grok_recovery_error"
for node in ast.walk(serializer):
    if isinstance(node, ast.Name) and node.id == "p6_recovery_error":
        node.id = "grok_recovery_error"
program += ast.unparse(serializer) + "\n\n" + tail
compile(program, "<grok-original-data-recovery>", "exec", dont_inherit=True)
assert not any(isinstance(n, ast.Call) and ast.unparse(n.func) in {
    "os.kill", "os.killpg", "os.fork", "os.posix_spawn", "subprocess.Popen", "shutil.rmtree"
} for n in ast.walk(ast.parse(program)))
save(OUT / "grok-original-data-program.py.txt", program.encode())
save(OUT / "SOURCE_FRAGMENTS.json", (json.dumps(fragments, indent=2, sort_keys=True) + "\n").encode())

text = before["qualify.py"].decode()
newline = "\r\n" if "\r\n" in text else "\n"


def replace(old: str, new: str) -> None:
    global text
    old, new = old.replace("\n", newline), new.replace("\n", newline)
    assert text.count(old) == 1, old[:100]
    text = text.replace(old, new, 1)


replace("import re\n", "import re\nimport shlex\n")
replace('            args.recover_native,\n', '            args.recover_native,\n            getattr(args, "recover_grok_original_data", False),\n')
replace('    parser.add_argument("--recover-native",', '    parser.add_argument("--recover-grok-original-data", action="store_true", help="one fixed original Grok pre-exec role DATA_ONLY recovery; never launch tests")\n    parser.add_argument("--recover-native",')
replace('    validate_dependency_options(parser, args)\n', '    validate_dependency_options(parser, args)\n    if args.recover_grok_original_data:\n        grok_data_options(parser, args, has_separator=split != len(values))\n        return args\n')
replace('    if args.recover_native:\n        return recover_native(args, source, output)\n', '    if getattr(args, "recover_grok_original_data", False):\n        return grok_recover_original_data(args, source, output)\n    if args.recover_native:\n        return recover_native(args, source, output)\n')
local = (ROOT / "local-functions.py.txt").read_text()
constant = "GROK_ORIGINAL_PROGRAM = (\n" + "".join("    " + repr(line) + "\n" for line in program.splitlines(keepends=True)) + ")\n"
helper_constant = "GROK_ORIGINAL_HELPER_PINS = " + repr(fragments) + "\n"
insert = (constant + helper_constant + "\n\n" + local + "\n\n").replace("\n", newline)
marker = "def recovery_context("
assert text.count(marker) == 1
text = text.replace(marker, insert + marker, 1)
candidate = text.encode()
compile(candidate, str(OUT / "candidate/qualify.py"), "exec", dont_inherit=True)
save(OUT / "candidate/qualify.py", candidate)
save(OUT / "candidate/run_with_receipt.py", before["run_with_receipt.py"])
save(OUT / "candidate/pregate.py", before["pregate.py"])
print(json.dumps({"qualify_before": sha(before['qualify.py']), "qualify_after": sha(candidate),
                  "program_bytes": len(program.encode()), "program_sha256": sha(program.encode()),
                  "compile": "qualify+remote+primitive closure PASS; NO execution/dispatch"}))
