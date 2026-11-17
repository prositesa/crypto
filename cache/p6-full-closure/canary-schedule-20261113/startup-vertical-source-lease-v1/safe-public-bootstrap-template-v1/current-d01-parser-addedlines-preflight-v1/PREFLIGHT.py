"""One pinned d01 added-line check; no product imports or project gate invocation."""
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess

E = Path(__file__).resolve().parent
B = E.parent.parent
F = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-bootstrap203-fast-pg-v1")
TOOLS = B / "pregate-next206-fast-fence-v1"
HEAD = "0a063a6629feb3bd5148e29b2c4b449602d4a766"
TREE = "51962f2ecfcac8c1abade3054b4c804fa81cff5d"
BASE = "e93e400259b576c550602a719322aec511b5dd54"
PROTECTED = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
TEST = "tests/unit/deploy/test_wrappers_static.py"
PINS = {
    "src/pregate.py": "e64257c0d6a1b8384973b2d5a08c3a18c8e523e223331210d308a805ffbf12d5",
    "src/self_oracle_guard.py": "d01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58",
}
NAME = re.compile(r"[A-Za-z0-9_./\[\]-]+\Z", re.ASCII)
RESERVED = {"con", "prn", "aux", "nul", *("com" + str(i) for i in range(1, 10)),
            *("lpt" + str(i) for i in range(1, 10))}
reads = []
fences = []


def git(*args):
    result = subprocess.run(["git", "-C", str(F), *args], capture_output=True, check=True)
    return result.stdout


def valid_name(raw):
    name = raw.decode("ascii")
    if not NAME.fullmatch(name) or name.startswith("/"):
        raise ValueError("closed path grammar")
    parts = name.split("/")
    if any(p in {"", ".", ".."} or p.endswith((".", " ")) or
           p.split(".", 1)[0].casefold() in RESERVED for p in parts):
        raise ValueError("Win32 path grammar")
    if parts[-1].casefold() == "bootstrap.toml":
        raise ValueError("protected name")
    return name


def parse_rows(raw, *, index=False):
    rows = {}
    folded = set()
    for item in raw.split(b"\0"):
        if not item:
            continue
        meta, name_raw = item.split(b"\t", 1)
        mode, kind, oid = meta.decode("ascii").split() if not index else (None, None, None)
        if index:
            mode, oid, stage = meta.decode("ascii").split()
            if stage != "0":
                raise ValueError("nonzero index stage")
        elif kind != "blob":
            raise ValueError("unsupported tree entry")
        name = valid_name(name_raw)
        if mode not in {"100644", "100755"} or not re.fullmatch(r"[0-9a-f]{40}", oid):
            raise ValueError("nonregular or invalid object")
        if oid == PROTECTED or name.casefold() in folded:
            raise ValueError("protected object or casefold collision")
        folded.add(name.casefold())
        rows[name] = (mode, oid)
    return rows


def fence(label):
    identity = git("rev-parse", "HEAD", "HEAD^{tree}").decode("ascii").splitlines()
    if identity != [HEAD, TREE]:
        raise ValueError("source identity changed")
    tree = git("ls-tree", "-r", "-z", HEAD)
    index = git("ls-files", "--stage", "-z")
    rows = parse_rows(tree)
    if len(rows) != 2487 or parse_rows(index, index=True) != rows:
        raise ValueError("full current tree/index/count differs")
    record = {"label": label, "head": HEAD, "tree": TREE, "count": len(rows),
              "tree_metadata_sha256": hashlib.sha256(tree).hexdigest(),
              "index_metadata_sha256": hashlib.sha256(index).hexdigest(),
              "protected_alias_absent": True}
    if fences and (record["tree_metadata_sha256"], record["index_metadata_sha256"]) != (
            fences[0]["tree_metadata_sha256"], fences[0]["index_metadata_sha256"]):
        raise ValueError("metadata changed during bounded check")
    fences.append(record)
    return rows, tree, index


original, tree_raw, index_raw = fence("BEFORE_ANY_SOURCE_IO")
# Base metadata only: never read any unrelated historical body or protected alias.
base_identity = git("rev-parse", BASE).decode("ascii").strip()
if base_identity != BASE:
    raise ValueError("base identity changed")
base_raw = git("ls-tree", "-z", BASE, "--", TEST)
base_rows = parse_rows(base_raw)
if set(base_rows) != {TEST}:
    raise ValueError("base selected path missing")


def source_text(path):
    rows, _, _ = fence("BEFORE_BODY:" + path)
    if path not in rows or not path.endswith(".py"):
        raise ValueError("not a tracked current public Python body")
    raw = (F / path).read_bytes()
    oid = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
    if oid != rows[path][1]:
        raise ValueError("physical body differs from current HEAD blob")
    reads.append({"path": path, "oid": oid, "sha256": hashlib.sha256(raw).hexdigest()})
    fence("AFTER_BODY:" + path)
    return raw.decode("utf-8", errors="replace")


tool_bytes = {}
for name, digest in PINS.items():
    raw = (TOOLS / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("tool pin mismatch")
    tool_bytes[name] = raw
test_source = source_text(TEST)
if not reads[-1]["sha256"].startswith("ca4e"):
    raise ValueError("changed parser test is not the expected ca4e source")
before_test_pin = reads[-1]
diff = git("diff", "--no-renames", "-U0", BASE, HEAD, "--", TEST)
added = set()
for hunk in diff.decode("utf-8").splitlines():
    if hunk.startswith("@@"):
        spec = hunk.split("+", 1)[1].split(" ", 1)[0]
        first, _, count = spec.partition(",")
        added.update(range(int(first), int(first) + (int(count) if count else 1)))
if not added:
    raise ValueError("expected changed parser test has no added lines")

# Execute only the original selected resolver definition, with fenced read bindings.
pregate_ast = ast.parse(tool_bytes["src/pregate.py"].decode("utf-8"))
main = next(n for n in pregate_ast.body if isinstance(n, ast.FunctionDef) and n.name == "_main_with_oracle")
resolver = next(n for n in main.body if isinstance(n, ast.FunctionDef) and n.name == "read_guard_module")
resolver_ast = ast.Module(body=[resolver], type_ignores=[])
resolver_ns = {"tracked": set(original), "text": source_text}
exec(compile(resolver_ast, "<original_read_guard_module_only>", "exec"), resolver_ns)
oracle_ns = {"__name__": "pinned_d01_addedline_preflight", "__file__": str(TOOLS / "src/self_oracle_guard.py")}
exec(compile(tool_bytes["src/self_oracle_guard.py"], str(TOOLS / "src/self_oracle_guard.py"), "exec"), oracle_ns)
findings = oracle_ns["findings"](test_source, TEST, added, resolver_ns["read_guard_module"])

tree = ast.parse(test_source)
reserved = []
for node in ast.walk(tree):
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or node.func.attr != "parametrize" or not node.args:
        continue
    try:
        labels = ast.literal_eval(node.args[0])
    except (ValueError, TypeError):
        continue
    labels = [s.strip() for s in labels.split(",")] if isinstance(labels, str) else labels
    if isinstance(labels, (list, tuple)) and "request" in labels:
        reserved.append(node.lineno)
after_test = source_text(TEST)
if after_test != test_source:
    raise ValueError("test source changed")
for name, raw in tool_bytes.items():
    if (TOOLS / name).read_bytes() != raw:
        raise ValueError("tool changed")
final, _, _ = fence("AFTER_ALL_INPUTS")
if final != original or git("ls-tree", "-z", BASE, "--", TEST) != base_raw:
    raise ValueError("base/current selected metadata changed")

for name, raw in (("HEAD_TREE.metadata", tree_raw), ("INDEX.metadata", index_raw),
                  ("BASE_TEST.metadata", base_raw), ("ADDED.diff", diff)):
    (E / name).write_bytes(raw)
result = {
    "status": "PASS" if not findings and not reserved else "RED",
    "scope": "Only current d01 self-oracle findings on added lines of one parser test; not whole PG/runtime acceptance.",
    "source": {"worktree": str(F), "head": HEAD, "tree": TREE, "tracked_count": 2487,
               "test": TEST, "test_pin": before_test_pin, "base": BASE,
               "base_test_mode_oid": base_rows[TEST], "physical_before_after_equal": True},
    "tools": PINS,
    "resolver": {"original_ast_sha256": hashlib.sha256(ast.dump(resolver, include_attributes=False).encode("utf-8")).hexdigest(),
                 "order": ["module.py", "module/__init__.py", "src/module.py", "src/module/__init__.py"],
                 "unknown_returns_None": True, "product_imported": False},
    "added_line_count": len(added), "added_lines": sorted(added),
    "findings": findings, "reserved_request_literal_lines": reserved,
    "body_reads": reads, "fences": fences,
    "reused": "Frozen source0a/2487 and pinned d01/e642; no old64/74 control rerun, no running PG modification.",
    "runtime_or_project_gate_invoked": False,
}
(E / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in E.iterdir() if p.is_file()}
proof = {"status": result["status"], "files": files, "all_input_pins_preserved": True,
         "protected_body_reads": 0, "product_imports": 0, "actual_d01_calls": 1,
         "next": "Preserve this bounded result; original/fast whole PG remain independently running and unqualified until terminal."}
(E / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": result["status"], "findings": findings,
                  "added_lines": len(added), "body_reads": len(reads),
                  "result_sha256": files["RESULT.json"],
                  "proof_sha256": hashlib.sha256((E / "PROOF.json").read_bytes()).hexdigest()}))
