"""No-new-fence guard (P0-NO-NEW-FENCE-GUARD, user decision SIMPLIFY-SELF-TAMPER-FENCES-20261119).

The user cancelled every in-process self-tamper defence (defining-origin, original function/Code/globals/
closure/cell/default identity, class/MRO/slot images, issued-capsule/instance-registry/binding-census fences,
donor refusals) and the tests whose subject is a donation. Under the META RULE (a mistake class seen twice gets
an automated guard) this tool makes the cancellation stick: it turns a NET-NEW fence token into RED.

usage: python -I fence_guard.py <worktree> [--base <rev>]           (default --base origin/main)
       python -I fence_guard.py <worktree> --census [--rev <rev>]   per-token totals of the whole tree
       python -I fence_guard.py --selfcheck                         positive/negative controls plus a mutant

What it compares: the COMMITTED trees of HEAD and merge-base(<base>, HEAD), read through git objects only (no
working-tree file is opened; a path is filtered by its name string BEFORE any read, so only *.py blobs under
src/ and tests/ are ever read). Per changed file (renames mapped to their old path) and per token class:
  RED when the UNJUSTIFIED occurrences at HEAD exceed ALL occurrences at the merge-base.
Removing fences is always GREEN; moving or rewriting one inside its file keeps its count; adding one is RED.

Token classes in src/**.py (AST, so comments and docstrings never count):
  __code__ __globals__ __closure__ cell_contents __defaults__ __kwdefaults__ __mro__ __dict__ __func__
                    as an attribute, an identifier or an exact string literal (getattr(f, "__code__"))
  vars()            a call of the builtin vars(...)  (class/instance namespace images, like __dict__)
  _getframe         sys._getframe / _getframe / the string "_getframe"   (caller-frame checks)
  donor             an identifier containing 'donor' or 'donat' (any case)
  DEFINING_ORIGIN   an identifier containing 'defining_origin' (any case)
  _ORIGINAL         an identifier with an ORIGINAL/ORIGINALS word in upper case (census names)
  weak-registry     a WeakKeyDictionary(...) bound to a name saying issued/complet/registr/census/seal/witness/
                    lifetime/instances/origin
Token class in tests/**.py:
  donor-test        a test function whose name says donor/donat/code_donor/defining_*_before_first_import

Justification classes (counted separately, never as net-new):
  '# SHIM-UNTIL-S17'                  a producer name kept importable for a consumer whose own slice has not
                                      landed; S17 must bring this count to zero.
  '# fence-guard: REAL <reason>'      a token used by REAL behaviour (for example traceback frame classification);
                                      the reason text is mandatory (at least 12 characters).
A marker counts on the token's own line or on the first line of its smallest enclosing statement.

The last line printed is the verdict: FENCE-GUARD GREEN|RED ...; exit 0 GREEN, 1 RED, 2 usage or git error.
"""

from __future__ import annotations

import argparse
import ast
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DUNDERS = (
    "__code__", "__globals__", "__closure__", "cell_contents", "__defaults__", "__kwdefaults__", "__mro__",
    "__dict__",  # the same namespace image as vars(x); counted so a fence cannot move from vars() to __dict__
    "__func__",  # bound-method function identity, the method form of a __code__ identity check
)
NAME_CLASSES = {
    "donor": re.compile(r"donor|donat", re.IGNORECASE),
    "DEFINING_ORIGIN": re.compile(r"defining_origin", re.IGNORECASE),
    "_ORIGINAL": re.compile(r"(?:^|_)ORIGINALS?(?:_|$)"),
}
WEAK_REGISTRY_NAME = re.compile(r"issued|complet|registr|census|seal|witness|lifetime|instances|origin", re.IGNORECASE)
DONOR_TEST = re.compile(r"donor|donat|code_donor|defining_\w*_before_first_import", re.IGNORECASE)
SHIM_MARK = "# SHIM-UNTIL-S17"
REAL_MARK = re.compile(r"#\s*fence-guard:\s*REAL\b(.*)$")
REAL_REASON_MIN = 12
SRC_TOKENS = (*DUNDERS, "vars()", "_getframe", *NAME_CLASSES, "weak-registry")
TEST_TOKENS = ("donor-test",)
GIT_ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}  # lesson 79: a probe never rewrites the index


@dataclass
class FileCount:
    plain: Counter[str] = field(default_factory=Counter)
    shim: Counter[str] = field(default_factory=Counter)
    real: Counter[str] = field(default_factory=Counter)
    lines: dict[str, list[int]] = field(default_factory=dict)  # unjustified occurrence lines per token
    shim_rows: list[tuple[int, str]] = field(default_factory=list)
    real_rows: list[tuple[int, str]] = field(default_factory=list)
    parse_error: str | None = None

    def total(self, token: str) -> int:
        return self.plain[token] + self.shim[token] + self.real[token]


def _names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        return [node.attr]
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, ast.arg):
        return [node.arg]
    if isinstance(node, ast.keyword) and node.arg:
        return [node.arg]
    if isinstance(node, ast.alias):
        return [part for part in (node.name.rsplit(".", 1)[-1], node.asname) if part]
    return []


def count_tokens(path: str, source: str, dunders: tuple[str, ...] = DUNDERS) -> FileCount:
    """Every fence token occurrence of one file, split into unjustified / SHIM / REAL."""
    result = FileCount()
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError) as exc:
        result.parse_error = f"{type(exc).__name__}: {exc}"
        return result
    lines = source.splitlines()
    is_test = path.startswith("tests/")
    stmt_start: dict[int, int] = {}  # id(node) -> first line of its smallest enclosing statement
    stack: list[tuple[ast.AST, int]] = [(tree, 1)]
    while stack:  # iterative, so deep generated modules cannot hit the recursion limit
        node, current = stack.pop()
        if isinstance(node, ast.stmt):
            current = node.lineno
        stmt_start[id(node)] = current
        stack.extend((child, current) for child in ast.iter_child_nodes(node))

    def line_text(number: int) -> str:
        return lines[number - 1] if 0 < number <= len(lines) else ""

    def record(token: str, node: ast.AST) -> None:
        first = stmt_start.get(id(node), 1)
        number = getattr(node, "lineno", first)
        texts = (line_text(number), line_text(first))
        if any(SHIM_MARK in text for text in texts):
            result.shim[token] += 1
            result.shim_rows.append((number, token))
            return
        for text in texts:
            match = REAL_MARK.search(text)
            if match and len(match.group(1).strip()) >= REAL_REASON_MIN:
                result.real[token] += 1
                result.real_rows.append((number, f"{token}: {match.group(1).strip()}"))
                return
        result.plain[token] += 1
        result.lines.setdefault(token, []).append(number)

    for node in ast.walk(tree):
        if is_test:
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("test")
                and DONOR_TEST.search(node.name)
            ):
                record("donor-test", node)
            continue
        for name in _names(node):
            if name in dunders:
                record(name, node)
            if name == "_getframe":
                record("_getframe", node)
            for token, pattern in NAME_CLASSES.items():
                if pattern.search(name):
                    record(token, node)
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value in dunders:
                record(node.value, node)
            elif node.value == "_getframe":
                record("_getframe", node)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "vars":
            record("vars()", node)
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Call):
            callee = node.value.func
            callee_name = callee.attr if isinstance(callee, ast.Attribute) else getattr(callee, "id", "")
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if callee_name == "WeakKeyDictionary" and any(WEAK_REGISTRY_NAME.search(ast.unparse(t)) for t in targets):
                record("weak-registry", node)
    return result


# ---------------------------------------------------------------------------------------------- git access
class GitError(RuntimeError):
    pass


def git(repo: str, *args: str, stdin: bytes | None = None) -> bytes:
    run = subprocess.run(["git", "-C", repo, *args], input=stdin, capture_output=True, env=GIT_ENV)
    if run.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {run.stderr.decode('utf-8', 'replace').strip()}")
    return run.stdout


def scanned(path: str) -> bool:
    """Name-only filter, applied BEFORE any read: only Python blobs under src/ and tests/."""
    return path.endswith(".py") and (path.startswith("src/") or path.startswith("tests/"))


def read_blobs(repo: str, specs: list[str]) -> dict[str, str | None]:
    """`<rev>:<path>` -> text through one `git cat-file --batch` (git objects only, never the work tree)."""
    if not specs:
        return {}
    out = git(repo, "cat-file", "--batch", stdin=("\n".join(specs) + "\n").encode("utf-8"))
    blobs: dict[str, str | None] = {}
    position = 0
    for spec in specs:
        end = out.index(b"\n", position)
        header = out[position:end].decode("utf-8", "replace")
        position = end + 1
        if header.endswith(" missing"):
            blobs[spec] = None
            continue
        size = int(header.rsplit(" ", 1)[1])
        blobs[spec] = out[position : position + size].decode("utf-8", "replace")
        position += size + 1
    return blobs


@dataclass
class Verdict:
    red: list[str]
    shim_rows: list[str]
    real_rows: list[str]
    notes: list[str]
    net_new: int
    files_red: int
    scanned_files: int
    shim_base: int

    @property
    def green(self) -> bool:
        return not self.red


def evaluate(repo: str, base: str, dunders: tuple[str, ...] = DUNDERS) -> tuple[Verdict, str, str]:
    merge_base = git(repo, "merge-base", base, "HEAD").decode().strip()
    head = git(repo, "rev-parse", "HEAD").decode().strip()
    pairs: list[tuple[str | None, str]] = []  # (path at merge-base or None, path at HEAD)
    status = git(repo, "diff", "--name-status", "-M", "--diff-filter=AMR", merge_base, head)
    for row in status.decode("utf-8", "replace").splitlines():
        parts = row.split("\t")
        kind = parts[0][:1]
        old: str | None = parts[1] if kind in "RM" else None
        new = parts[-1]
        if scanned(new):
            pairs.append((old if old is not None and scanned(old) else None, new))
    specs = [f"{head}:{new}" for _, new in pairs] + [f"{merge_base}:{old}" for old, _ in pairs if old]
    blobs = read_blobs(repo, specs)
    red: list[str] = []
    shim_rows: list[str] = []
    real_rows: list[str] = []
    notes: list[str] = []
    net_new = files_red = shim_base = 0
    for old, new in pairs:
        now = count_tokens(new, blobs.get(f"{head}:{new}") or "", dunders)
        before = count_tokens(old or new, (blobs.get(f"{merge_base}:{old}") if old else None) or "", dunders)
        if now.parse_error:
            red.append(f"{new}: does not parse at HEAD ({now.parse_error}); its tokens cannot be counted")
            files_red += 1
            continue
        if before.parse_error:
            notes.append(f"{old}: does not parse at the merge-base; counted as zero there")
            before = FileCount()
        shim_base += sum(before.shim.values())
        file_red = False
        for token in TEST_TOKENS if new.startswith("tests/") else SRC_TOKENS:
            excess = now.plain[token] - before.total(token)
            if excess > 0:
                file_red = True
                net_new += excess
                where = ", ".join(str(n) for n in now.lines.get(token, [])[:12])
                red.append(
                    f"{new}: {token} unjustified at HEAD {now.plain[token]} > all at merge-base "
                    f"{before.total(token)} (+{excess}); lines {where}"
                )
        files_red += file_red
        shim_rows += [f"{new}:{line} {token}" for line, token in now.shim_rows]
        real_rows += [f"{new}:{line} {text}" for line, text in now.real_rows]
    verdict = Verdict(red, shim_rows, real_rows, notes, net_new, files_red, len(pairs), shim_base)
    return verdict, merge_base, head


def report(verdict: Verdict, base: str, merge_base: str, head: str) -> int:
    print(
        f"fence-guard: base {base} merge-base {merge_base[:10]} HEAD {head[:10]}; "
        f"{verdict.scanned_files} changed src/tests .py files scanned"
    )
    for note in verdict.notes:
        print("note:", note)
    for row in verdict.red:
        print(" - NET-NEW", row)
    if verdict.shim_rows:
        print(f"SHIM-UNTIL-S17 rows at HEAD in changed files: {len(verdict.shim_rows)} "
              f"(merge-base {verdict.shim_base})")
        for row in verdict.shim_rows[:300]:
            print("   shim", row)
    if verdict.real_rows:
        print(f"REAL-justified rows at HEAD in changed files: {len(verdict.real_rows)}")
        for row in verdict.real_rows[:300]:
            print("   real", row)
    word = "GREEN" if verdict.green else "RED"
    print(
        f"FENCE-GUARD {word} net_new={verdict.net_new} files_red={verdict.files_red} "
        f"shim={len(verdict.shim_rows)} (base {verdict.shim_base}) real={len(verdict.real_rows)} head={head[:10]}"
    )
    return 0 if verdict.green else 1


def census(repo: str, rev: str) -> int:
    """Whole-tree totals at <rev>: the fence tokens still present and the SHIM count S17 must take to zero."""
    commit = git(repo, "rev-parse", rev).decode().strip()
    listing = git(repo, "ls-tree", "-r", "--name-only", commit).decode("utf-8", "replace").splitlines()
    paths = [p for p in listing if scanned(p)]
    blobs = read_blobs(repo, [f"{commit}:{p}" for p in paths])
    totals: Counter[str] = Counter()
    shim: Counter[str] = Counter()
    real: Counter[str] = Counter()
    per_file: Counter[str] = Counter()
    for path in paths:
        counted = count_tokens(path, blobs.get(f"{commit}:{path}") or "")
        totals.update(counted.plain)
        shim.update(counted.shim)
        real.update(counted.real)
        per_file[path] = sum(counted.plain.values()) + sum(counted.shim.values())
    print(f"fence-guard census at {commit[:10]}: {len(paths)} src/tests .py files")
    for token in (*SRC_TOKENS, *TEST_TOKENS):
        print(f"  {token:16} unjustified {totals[token]:6}  shim {shim[token]:5}  real {real[token]:4}")
    print("  top files:", ", ".join(f"{p} {n}" for p, n in per_file.most_common(12) if n))
    print(
        f"FENCE-GUARD CENSUS unjustified={sum(totals.values())} shim={sum(shim.values())} "
        f"real={sum(real.values())} rev={commit[:10]}"
    )
    return 0


# ---------------------------------------------------------------------------------------------- self-check
M = "src/pkg/m.py"
CONTROLS: tuple[tuple[str, dict[str, str], dict[str, str], str, int], ...] = (
    # name, files at base, files at head, expected verdict word, expected net_new
    ("net-new __code__ comparison turns RED",
     {M: "def f(a):\n    return a\n"},
     {M: "def f(a):\n    return a\n\n\ndef same(a, b):\n    return a.__code__ is b.__code__\n"},
     "RED", 2),
    ("pure removal stays GREEN",
     {M: "def same(a, b):\n    return a.__code__ is b.__code__ and a.__globals__ is b.__globals__\n"},
     {M: "def same(a, b):\n    return a is b\n"},
     "GREEN", 0),
    ("moving a fence line inside its file stays GREEN",
     {M: "X = 1\n\n\ndef same(a, b):\n    return a.__code__ is b.__code__\n"},
     {M: "def same(a, b):\n    return a.__code__ is b.__code__\n\n\nX = 1\n"},
     "GREEN", 0),
    ("SHIM-UNTIL-S17 marked producer name stays GREEN and is counted",
     {M: "def f():\n    return 1\n"},
     {M: "def f():\n    return 1\n\n\n_NATIVE_READ_ORIGINALS = (f,)  # SHIM-UNTIL-S17\n"},
     "GREEN", 0),
    ("comment and docstring mentions do not count",
     {M: "def f():\n    return 1\n"},
     {M: "def f():\n    \"\"\"No donor and no __code__ check here.\"\"\"\n    return 1  # __code__ donor\n"},
     "GREEN", 0),
    ("string-literal getattr of __globals__ turns RED",
     {M: "def f(a):\n    return a\n"},
     {M: "def f(a):\n    return getattr(a, '__globals__')\n"},
     "RED", 1),
    ("unchanged rename stays GREEN",
     {M: "def same(a, b):\n    return a.__code__ is b.__code__\n" + "# filler\n" * 20},
     {"src/pkg/n.py": "def same(a, b):\n    return a.__code__ is b.__code__\n" + "# filler\n" * 20},
     "GREEN", 0),
    ("new donor-subject test turns RED",
     {"tests/unit/test_m.py": "def test_ok():\n    assert True\n"},
     {"tests/unit/test_m.py": "def test_ok():\n    assert True\n\n\n"
                              "def test_donated_code_refused_before_first_import():\n    assert True\n"},
     "RED", 1),
    ("REAL marker without a reason does not justify",
     {M: "import sys\n"},
     {M: "import sys\n\nframe = sys._getframe(1)  # fence-guard: REAL\n"},
     "RED", 1),
    ("REAL marker with a reason justifies",
     {M: "import sys\n"},
     {M: "import sys\n\nframe = sys._getframe(1)  # fence-guard: REAL traceback site classification\n"},
     "GREEN", 0),
    ("new issued-instance WeakKeyDictionary registry turns RED",
     {M: "import weakref\n"},
     {M: "import weakref\n\n_ISSUED_INSTANCES = weakref.WeakKeyDictionary()\n"},
     "RED", 1),
    ("new vars(cls) namespace image turns RED",
     {M: "class A:\n    pass\n"},
     {M: "class A:\n    pass\n\n\n_IMAGE = dict(vars(A))\n"},
     "RED", 1),
    ("new sys.__dict__ '_getframe' caller-frame fence turns RED",
     {M: "import sys\n"},
     {M: "import sys\n\n_FRAME = sys.__dict__.get('_getframe')\n"},
     "RED", 2),
)


def _build_repo(root: Path, base: dict[str, str], head: dict[str, str]) -> None:
    def run(*args: str) -> None:
        subprocess.run(
            ["git", "-C", str(root), "-c", "user.name=fence-guard", "-c", "user.email=fence-guard@invalid",
             "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
            check=True, capture_output=True,
        )

    def write(files: dict[str, str]) -> None:
        for rel, text in files.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8"))

    run("init", "-q", "-b", "base")
    write(base)
    run("add", "-A")
    run("commit", "-q", "-m", "base")
    run("checkout", "-q", "-b", "head")
    for rel in base:
        if rel not in head:
            run("rm", "-q", rel)
    write(head)
    run("add", "-A")
    run("commit", "-q", "-m", "head")


def _run_control(base: dict[str, str], head: dict[str, str], dunders: tuple[str, ...] = DUNDERS) -> Verdict:
    with tempfile.TemporaryDirectory(prefix="fence-guard-", ignore_cleanup_errors=True) as scratch:
        root = Path(scratch)
        _build_repo(root, base, head)
        verdict, _, _ = evaluate(str(root), "base", dunders)
        return verdict


def selfcheck() -> int:
    failed = 0
    for name, base, head, word, net in CONTROLS:
        verdict = _run_control(base, head)
        got = "GREEN" if verdict.green else "RED"
        ok = got == word and verdict.net_new == net
        failed += not ok
        print(
            f"  {'ok ' if ok else 'BAD'} {name}: expected {word} net_new={net}, got {got} "
            f"net_new={verdict.net_new} shim={len(verdict.shim_rows)} real={len(verdict.real_rows)}"
        )
    # Lesson 81: control 1 must be able to fail. The same subject without the __code__ token is a mutant that has
    # to flip control 1 (GREEN instead of the expected RED).
    _, base, head, _, _ = CONTROLS[0]
    bites = _run_control(base, head, tuple(t for t in DUNDERS if t != "__code__")).green
    failed += not bites
    print(f"  {'ok ' if bites else 'BAD'} mutant without the __code__ token flips control 1 to GREEN: {bites}")
    total = len(CONTROLS) + 1
    print(f"FENCE-GUARD SELFCHECK {'GREEN' if not failed else 'RED'} {total - failed}/{total}")
    return 0 if not failed else 1


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="no-new-fence guard (SIMPLIFY-SELF-TAMPER-FENCES-20261119)")
    parser.add_argument("worktree", nargs="?")
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--census", action="store_true")
    parser.add_argument("--rev", default="HEAD")
    parser.add_argument("--selfcheck", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.selfcheck:
            return selfcheck()
        if not args.worktree:
            parser.error("a worktree is required")
        if args.census:
            return census(args.worktree, args.rev)
        verdict, merge_base, head = evaluate(args.worktree, args.base)
        return report(verdict, args.base, merge_base, head)
    except GitError as exc:
        print(f"FENCE-GUARD ERROR {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
