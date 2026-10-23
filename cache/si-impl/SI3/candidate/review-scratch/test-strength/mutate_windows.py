"""Reviewer (test strength) for SB-SI3-CONS: AST mutation sweep of pure-Python candidate modules
against the union suite's relevant modules, on the laptop .venv (Windows; supplementary - the
modules probed here have no platform-specific code). Work copy: ./mut-work (a copy of
candidate/tree plus the PR head's tests/safebox/pytest.ini dcdd815a). The candidate tree is never
written. Usage: python -I mutate_windows.py <module-key> <out.json>
"""
import ast
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAND = HERE.parents[1]
TREE = CAND / "tree"
WORK = HERE / ("mut-work-" + (sys.argv[1] if len(sys.argv) > 1 else "x"))
PY = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe")
WT = "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"
V = "tests/safebox/vault/"
TARGETS = {
    "duration": ("src/trader_safebox/_duration.py", ["tests/safebox/test_duration.py"]),
    "memory": ("src/trader_safebox/vault/memory.py",
               [V + "test_vault_contract.py", V + "test_portable_contract.py", V + "test_names.py"]),
    "vault": ("src/trader_safebox/vault/vault.py",
              [V + "test_vault_contract.py", V + "test_portable_contract.py", V + "test_names.py",
               V + "test_entry_payload.py", V + "test_index_codec.py", V + "test_composition.py"]),
    "secret_scan": ("src/trader_safebox/vault/secret_scan.py",
                    [V + "test_secret_scan.py", V + "test_secret.py", V + "test_scrub.py",
                     V + "test_masker_floor.py", V + "test_names.py"]),
    "scrub": ("src/trader_safebox/vault/scrub.py",
              [V + "test_scrub.py", V + "test_masker_floor.py", V + "test_secret.py",
               V + "test_vault_key.py"]),
    "secret": ("src/trader_safebox/vault/secret.py",
               [V + "test_secret.py", V + "test_scrub.py", V + "test_masker_floor.py",
                V + "test_vault_contract.py", V + "test_entry_payload.py"]),
}
# The union suite as far as it runs on Windows: every module except the FIFO intake
# (test_key_intake, WinError 6) and the three Linux-only file-I/O modules (fcntl/O_NOFOLLOW).
UNION_WIN = [V + m for m in (
    "test_authenticated_payload.py", "test_composition.py", "test_entry_payload.py",
    "test_file_header.py", "test_index_codec.py", "test_masker_floor.py", "test_names.py",
    "test_portable_contract.py", "test_scrub.py", "test_secret.py", "test_secret_scan.py",
    "test_subkeys.py", "test_vault_contract.py", "test_vault_key.py")]
for _name in ("fileformat", "envelope", "entry_payload", "index_codec", "composition", "subkeys",
              "vaultkey", "errors"):
    TARGETS[_name] = (f"src/trader_safebox/vault/{_name}.py", UNION_WIN)
DESELECT: list[str] = []


def prepare() -> None:
    if WORK.exists():
        shutil.rmtree(WORK)
    shutil.copytree(TREE, WORK)
    ini = subprocess.run(["git", "-C", WT, "show", "31925f6e:tests/safebox/pytest.ini"],
                         capture_output=True, check=True).stdout
    assert hashlib.sha256(ini).hexdigest().startswith("dcdd815a")
    (WORK / "tests/safebox/pytest.ini").write_bytes(ini)


def env() -> dict:
    e = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST", "PYTHON"))}
    e["PYTHONPATH"] = os.pathsep.join([str(WORK / "src"), str(WORK)])
    e["PYTHONUTF8"] = "1"
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    return e


def run(tests: list[str]) -> tuple[int, str]:
    # Windows-only setup errors (environment variable > 32767 chars from NUL-byte ids, see the
    # engineer's windows-pytest receipt): the sealed-* cases of these two tests are deselected.
    kexpr = ("not (test_tampered_stored_record_corrupt_before_private_open and sealed) and "
             "not (test_encode_revalidates_tampered_frozen_record and sealed)")
    cmd = [str(PY), "-m", "pytest", "-p", "no:cacheprovider", "-x", "-q", "--no-header",
           "-k", kexpr, *tests, *[f"--deselect={d}" for d in DESELECT]]
    done = subprocess.run(cmd, cwd=WORK, env=env(), capture_output=True, timeout=600, check=False)
    out = done.stdout.decode("utf-8", "replace")
    tail = [line for line in out.splitlines() if line.strip()][-3:]
    return done.returncode, " | ".join(tail)[-400:]


SWAP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq,
        ast.NotEq: ast.Eq, ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.In: ast.NotIn,
        ast.NotIn: ast.In}


def sites(tree: ast.AST):
    nodes = list(ast.walk(tree))
    for idx, node in enumerate(nodes):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Compare):
            for k, op in enumerate(node.ops):
                if type(op) in SWAP:
                    yield (f"L{line} compare {type(op).__name__}->{SWAP[type(op)].__name__}",
                           idx, ("cmp", k))
        elif isinstance(node, ast.BoolOp):
            yield (f"L{line} boolop {type(node.op).__name__} swap", idx, ("bool",))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            yield (f"L{line} drop not", idx, ("notdrop",))
        elif isinstance(node, ast.Constant) and type(node.value) is int:
            yield (f"L{line} int {node.value}->{node.value + 1}", idx, ("int+1",))
            if node.value != 0:
                yield (f"L{line} int {node.value}->{node.value - 1}", idx, ("int-1",))
        elif (isinstance(node, ast.Constant) and isinstance(node.value, str)
              and node.value.startswith("^") and node.value.endswith("$")):
            yield (f"L{line} regex {node.value!r} drop $", idx, ("re$",))
            for m in re.finditer(r"\{(\d+),(\d+)\}", node.value):
                yield (f"L{line} regex {node.value!r} upper {m.group(2)}->{int(m.group(2)) + 1}",
                       idx, ("reup", m.start(), m.end()))
                yield (f"L{line} regex {node.value!r} lower {m.group(1)}->{int(m.group(1)) + 1}",
                       idx, ("relo", m.start(), m.end()))
        elif (isinstance(node, ast.Return) and node.value is not None
              and not (isinstance(node.value, ast.Constant) and node.value.value is None)):
            yield (f"L{line} return -> None", idx, ("retnone",))
        elif isinstance(node, ast.If):
            yield (f"L{line} negate if", idx, ("ifnot",))
        elif isinstance(node, ast.Raise):
            yield (f"L{line} raise -> pass", idx, ("raisepass",))
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            yield (f"L{line} drop call statement", idx, ("dropexpr",))


def _replace(t: ast.AST, node: ast.AST, new: ast.AST) -> None:
    for parent in ast.walk(t):
        for field, value in ast.iter_fields(parent):
            if value is node:
                setattr(parent, field, new)
            elif isinstance(value, list):
                for i, v in enumerate(value):
                    if v is node:
                        value[i] = new


def apply(tree: ast.AST, idx: int, how: tuple) -> ast.AST:
    t = copy.deepcopy(tree)
    node = list(ast.walk(t))[idx]
    kind = how[0]
    if kind == "cmp":
        node.ops[how[1]] = SWAP[type(node.ops[how[1]])]()
    elif kind == "bool":
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif kind == "notdrop":
        _replace(t, node, node.operand)
    elif kind == "int+1":
        node.value += 1
    elif kind == "int-1":
        node.value -= 1
    elif kind == "re$":
        node.value = node.value[:-1]
    elif kind in ("reup", "relo"):
        s, e = how[1], how[2]
        lo, hi = node.value[s + 1:e - 1].split(",")
        new = f"{{{lo},{int(hi) + 1}}}" if kind == "reup" else f"{{{int(lo) + 1},{hi}}}"
        node.value = node.value[:s] + new + node.value[e:]
    elif kind == "retnone":
        node.value = ast.Constant(None)
    elif kind == "ifnot":
        node.test = ast.UnaryOp(ast.Not(), node.test)
    elif kind in ("raisepass", "dropexpr"):
        _replace(t, node, ast.Pass())
    return ast.fix_missing_locations(t)


def main() -> int:
    key, out_path = sys.argv[1], Path(sys.argv[2])
    rel, tests = TARGETS[key]
    prepare()
    target = WORK / rel
    original = target.read_text(encoding="utf-8")
    tree = ast.parse(original)
    baseline_src = ast.unparse(tree)
    target.write_text(baseline_src + "\n", encoding="utf-8")
    module = rel[4:-3].replace("/", ".")
    where = subprocess.run([str(PY), "-c", f"import {module} as m; print(m.__file__)"],
                           cwd=WORK, env=env(), capture_output=True, check=True).stdout.decode().strip()
    assert Path(where).resolve() == target.resolve(), where
    t0 = time.time()
    code, tail = run(tests)
    rows: dict = {"module": rel, "tests": tests,
                  "candidate_sha256": hashlib.sha256(original.encode()).hexdigest(),
                  "baseline_unparsed": {"exit": code, "tail": tail,
                                        "seconds": round(time.time() - t0, 1)},
                  "mutants": []}
    print("baseline", code, tail, flush=True)
    if code != 0:
        out_path.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        return 1
    seen: set[str] = set()
    for desc, idx, how in sites(tree):
        try:
            mutated = ast.unparse(apply(tree, idx, how))
        except Exception as exc:  # noqa: BLE001
            rows["mutants"].append({"mutant": desc, "outcome": "NOT_BUILT", "why": repr(exc)})
            continue
        if mutated == baseline_src or mutated in seen:
            rows["mutants"].append({"mutant": desc, "outcome": "IDENTICAL_SOURCE"})
            continue
        seen.add(mutated)
        try:
            compile(mutated, rel, "exec")
        except SyntaxError as exc:
            rows["mutants"].append({"mutant": desc, "outcome": "NOT_COMPILABLE", "why": str(exc)})
            continue
        target.write_text(mutated + "\n", encoding="utf-8")
        code, tail = run(tests)
        outcome = "KILLED" if code != 0 else "SURVIVED"
        diff = [pair for pair in zip(baseline_src.splitlines(), mutated.splitlines(), strict=False)
                if pair[0] != pair[1]][:2]
        rows["mutants"].append({"mutant": desc, "outcome": outcome, "exit": code,
                                "tail": tail if outcome == "KILLED" else "", "diff": diff})
        print(f"{outcome:9s} {desc} :: {diff[:1]}", flush=True)
        target.write_text(baseline_src + "\n", encoding="utf-8")
    target.write_text(original, encoding="utf-8")
    counts: dict[str, int] = {}
    for r in rows["mutants"]:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    rows["counts"] = counts
    out_path.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    print(counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
