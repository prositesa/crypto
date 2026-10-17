"""AST mutation runner for the H4 review (operates only on a COPY of the tree).

usage: mutate.py <copy_root> <module relative path> <shard> <shards> <out.jsonl> <test path>...
Each mutant: parse the original, change ONE node, unparse, write, run pytest -x, record, restore.
"""

import ast
import copy
import json
import os
import subprocess
import sys
import time

PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"

CMP = {
    ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Lt: ast.LtE, ast.LtE: ast.Lt,
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Is: ast.IsNot, ast.IsNot: ast.Is,
    ast.In: ast.NotIn, ast.NotIn: ast.In,
}
ARITH = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult}


def is_docstring(parents, node):
    return False


def sites(tree):
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for i, op in enumerate(node.ops):
                if type(op) in CMP:
                    out.append(("cmp", node, i))
        elif isinstance(node, ast.BoolOp):
            out.append(("bool", node, 0))
        elif isinstance(node, ast.BinOp) and type(node.op) in ARITH:
            out.append(("arith", node, 0))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            out.append(("not", node, 0))
        elif isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
            if abs(node.value) not in (0, 1) or True:
                out.append(("const", node, 0))
    return out


def site_key(tree):
    """Stable ids: order of ast.walk."""
    return [(i, kind, getattr(node, "lineno", 0)) for i, (kind, node, _) in enumerate(sites(tree))]


def apply(tree, index):
    all_sites = sites(tree)
    kind, node, sub = all_sites[index]
    desc = ""
    line = getattr(node, "lineno", 0)
    if kind == "cmp":
        old = type(node.ops[sub])
        node.ops[sub] = CMP[old]()
        desc = f"{old.__name__}->{CMP[old].__name__}"
    elif kind == "bool":
        old = type(node.op)
        node.op = ast.Or() if old is ast.And else ast.And()
        desc = f"{old.__name__}->{type(node.op).__name__}"
    elif kind == "arith":
        old = type(node.op)
        node.op = ARITH[old]()
        desc = f"{old.__name__}->{ARITH[old].__name__}"
    elif kind == "not":
        # replace `not x` with x
        raise NotImplementedError
    elif kind == "const":
        old = node.value
        node.value = old + 1
        desc = f"{old}->{old + 1}"
    return kind, line, desc


def main() -> None:
    root, rel, shard, shards, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
    tests = sys.argv[6:]
    path = os.path.join(root, rel)
    original = open(path, encoding="utf-8").read()
    base_tree = ast.parse(original)
    n = len(sites(base_tree))
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{root}/src;{root}"
    env.pop("PYTHONUTF8", None)
    done = set()
    if os.path.exists(out):
        for line in open(out, encoding="utf-8"):
            try:
                done.add(json.loads(line)["i"])
            except Exception:
                pass
    try:
        with open(out, "a", encoding="utf-8") as fh:
            for i in range(n):
                if i % shards != shard or i in done:
                    continue
                tree = ast.parse(original)
                try:
                    kind, line, desc = apply(tree, i)
                except NotImplementedError:
                    continue
                src = ast.unparse(ast.fix_missing_locations(tree))
                if src == ast.unparse(base_tree):
                    continue
                with open(path, "w", encoding="utf-8") as w:
                    w.write(src)
                t0 = time.time()
                proc = subprocess.run(
                    [PY, "-X", "utf8", "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", *tests],
                    cwd=root, env=env, capture_output=True, text=True, timeout=600,
                )
                tail = proc.stdout.strip().splitlines()
                first_fail = next((x for x in tail if x.startswith("FAILED") or x.startswith("ERROR")), "")
                rec = {
                    "i": i, "kind": kind, "line": line, "desc": desc,
                    "killed": proc.returncode != 0, "rc": proc.returncode,
                    "by": first_fail[:200], "secs": round(time.time() - t0, 1),
                }
                fh.write(json.dumps(rec) + "\n")
                fh.flush()
    finally:
        with open(path, "w", encoding="utf-8") as w:
            w.write(original)


if __name__ == "__main__":
    main()
