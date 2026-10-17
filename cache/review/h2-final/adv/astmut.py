"""AST mutation sweep for the H2 order-book review (runs ONLY on the copy under work/).

Usage: python -X utf8 astmut.py <relative path under work/src> <label> <test targets...> [--stage2 <targets...>]

For every mutation site of the target file a mutant is written into the copy, the tests are run with -x,
and the verdict is appended to results/<label>.jsonl. A mutant that survives stage 1 is run again against
stage 2 (a wider set of test targets). The original file is restored after every mutant and at the end.
"""

import ast
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "..", "work_mut")
PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"

COMPARE_FLIPS = {
    ast.Lt: [ast.LtE, ast.GtE],
    ast.LtE: [ast.Lt, ast.Gt],
    ast.Gt: [ast.GtE, ast.LtE],
    ast.GtE: [ast.Gt, ast.Lt],
    ast.Eq: [ast.NotEq],
    ast.NotEq: [ast.Eq],
    ast.Is: [ast.IsNot],
    ast.IsNot: [ast.Is],
    ast.In: [ast.NotIn],
    ast.NotIn: [ast.In],
}


def line_offsets(source):
    offsets = [0]
    for line in source.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line.encode("utf-8")))
    return offsets


def is_docstring_node(node, parents):
    parent = parents.get(id(node))
    return isinstance(parent, ast.Expr) and isinstance(node, ast.Constant) and isinstance(node.value, str)


def in_annotation(node, parents):
    cur = node
    while cur is not None:
        parent = parents.get(id(cur))
        if parent is None:
            return False
        if isinstance(parent, ast.AnnAssign) and parent.annotation is cur:
            return True
        if isinstance(parent, ast.arg) and parent.annotation is cur:
            return True
        if isinstance(parent, ast.FunctionDef | ast.AsyncFunctionDef) and parent.returns is cur:
            return True
        cur = parent
    return False


def in_fstring_or_raise_text(node, parents):
    cur = node
    while cur is not None:
        if isinstance(cur, ast.JoinedStr):
            return True
        cur = parents.get(id(cur))
    return False


def sites(source):
    tree = ast.parse(source)
    parents = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[id(child)] = parent
    out = []

    def add(node, new_text, kind):
        out.append((node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, new_text, kind))

    for node in ast.walk(tree):
        if in_annotation(node, parents) or in_fstring_or_raise_text(node, parents):
            continue
        if isinstance(node, ast.Compare):
            for index, op in enumerate(node.ops):
                for repl in COMPARE_FLIPS.get(type(op), []):
                    clone = ast.parse(ast.unparse(node), mode="eval").body
                    clone.ops[index] = repl()
                    add(node, "(" + ast.unparse(clone) + ")", f"cmp {type(op).__name__}->{repl.__name__}")
        elif isinstance(node, ast.BoolOp):
            clone = ast.parse(ast.unparse(node), mode="eval").body
            clone.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            add(node, "(" + ast.unparse(clone) + ")", f"bool {type(node.op).__name__}->swap")
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            add(node, "(" + ast.unparse(node.operand) + ")", "not-removed")
        elif isinstance(node, ast.Constant) and not is_docstring_node(node, parents):
            value = node.value
            if isinstance(value, bool):
                add(node, "False" if value else "True", f"bool {value}->{not value}")
            elif isinstance(value, int):
                parent = parents.get(id(node))
                if isinstance(parent, ast.Subscript) and False:
                    continue
                add(node, repr(value + 1), f"int {value}->{value + 1}")
                add(node, repr(value - 1), f"int {value}->{value - 1}")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Sub):
            clone = ast.parse(ast.unparse(node), mode="eval").body
            clone.op = ast.Sub() if isinstance(node.op, ast.Add) else ast.Add()
            add(node, "(" + ast.unparse(clone) + ")", "binop add<->sub")
        elif isinstance(node, ast.AugAssign):
            # delete the statement (a counter that is no longer counted)
            out.append((node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, "pass", "aug-deleted"))
    # de-duplicate identical (span, text)
    seen = set()
    uniq = []
    for item in out:
        if item[:5] in seen:
            continue
        seen.add(item[:5])
        uniq.append(item)
    return uniq


def apply(source, site):
    lineno, col, end_lineno, end_col, text, _ = site
    offsets = line_offsets(source)
    data = source.encode("utf-8")
    start = offsets[lineno - 1] + col
    end = offsets[end_lineno - 1] + end_col
    return (data[:start] + text.encode("utf-8") + data[end:]).decode("utf-8")


def run_tests(targets, timeout):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.abspath(os.path.join(WORK, "src"))
    env.pop("PYTHONUTF8", None)
    cmd = [PY, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "--no-header", "-o", "addopts=", "-o", "filterwarnings=error", "--import-mode=importlib", *targets]
    try:
        proc = subprocess.run(cmd, cwd=os.path.abspath(WORK), env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timeout", ""
    tail = (proc.stdout or "")[-600:]
    if proc.returncode == 0:
        return "survived", tail
    if proc.returncode == 1:
        return "killed", tail
    return f"error{proc.returncode}", tail


def main():
    args = sys.argv[1:]
    rel, label = args[0], args[1]
    rest = args[2:]
    if "--stage2" in rest:
        split = rest.index("--stage2")
        stage1, stage2 = rest[:split], rest[split + 1 :]
    else:
        stage1, stage2 = rest, []
    only = os.environ.get("MUT_ONLY")  # "a-b" slice of the site list
    target = os.path.join(WORK, "src", rel)
    backup = os.path.join(HERE, "orig_" + label + ".py")
    shutil.copyfile(target, backup)
    with open(backup, encoding="utf-8") as handle:
        source = handle.read()
    all_sites = sites(source)
    if only:
        lo, hi = (int(x) for x in only.split("-"))
        indexes = range(lo, min(hi, len(all_sites)))
    else:
        indexes = range(len(all_sites))
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    result_path = os.path.join(HERE, "results", label + ".jsonl")
    done = set()
    if os.path.exists(result_path):
        with open(result_path, encoding="utf-8") as handle:
            for line in handle:
                done.add(json.loads(line)["i"])
    print(f"{label}: {len(all_sites)} sites", flush=True)
    try:
        for i in indexes:
            if i in done:
                continue
            site = all_sites[i]
            mutated = apply(source, site)
            try:
                ast.parse(mutated)
            except SyntaxError:
                verdict, tail, stage = "syntax", "", 0
            else:
                with open(target, "w", encoding="utf-8", newline="") as handle:
                    handle.write(mutated)
                started = time.time()
                verdict, tail = run_tests(stage1, 300)
                stage = 1
                if verdict == "survived" and stage2:
                    verdict, tail = run_tests(stage2, 600)
                    stage = 2
                elapsed = time.time() - started
            line_text = source.splitlines()[site[0] - 1].strip()
            record = {"i": i, "line": site[0], "kind": site[5], "text": site[4][:60], "src": line_text[:110], "verdict": verdict, "stage": stage, "tail": tail[-250:] if verdict not in ("killed",) else ""}
            with open(result_path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record) + "\n")
            print(i, site[0], site[5], verdict, flush=True)
    finally:
        shutil.copyfile(backup, target)
        print("restored", flush=True)


if __name__ == "__main__":
    main()
