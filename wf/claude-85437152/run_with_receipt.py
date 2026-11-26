# ruff: noqa: INP001, S603, S607, T201 -- Standalone workflow CLI; argv lists invoke Git and the official runner.
"""Frozen-source receipts for official linux_gate commands.

Legacy CLI: run_with_receipt.py WORKTREE LABEL [--delta-base=SHA] [--diagnostic] ARGS...
qualify.py reuses run_receipted and the completed official pre-gate in one process.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
import tomllib
from pathlib import Path
from typing import Any

CANON = Path("C:/Users/NSDAA/CRYPTO")
PREGATE = CANON / "_wf/claude-85437152/pregate.py"
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


class ReceiptRefusedError(RuntimeError):
    """A refusal before any linux_gate child has been launched."""


def present(path: Path) -> bool:
    """An access error is never interpreted as an absent receipt, lock or log."""
    try:
        path.stat(follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def git(wt: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", "-C", str(wt), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        env=ENV,
    )
    if check and result.returncode:
        raise RuntimeError(
            f"git {args!r} exited {result.returncode}:\n{result.stdout}\n{result.stderr}"
        )
    return result


def valid_label(label: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", label):
        raise ReceiptRefusedError(
            "LABEL: use 1-64 ASCII letters, digits, dots, underscores or hyphens"
        )
    return label


def ident(wt: Path) -> dict[str, Any]:
    files = git(wt, "ls-files", "-s").stdout
    return {
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "head": git(wt, "rev-parse", "HEAD").stdout.strip(),
        "tree": git(wt, "rev-parse", "HEAD^{tree}").stdout.strip(),
        "detached": git(wt, "symbolic-ref", "-q", "HEAD", check=False).returncode == 1,
        "status_porcelain": git(wt, "status", "--porcelain").stdout.splitlines(),
        "tracked_files": len(files.splitlines()),
        "tracked_index_sha256": hashlib.sha256(files.encode("utf-8")).hexdigest(),
    }


def unchanged(before: dict[str, Any], after: dict[str, Any]) -> bool:
    keys = ("head", "tree", "detached", "status_porcelain", "tracked_index_sha256")
    return all(k in after and before[k] == after[k] for k in keys)


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")


# AGENTS7: these source/table mutations have no router-specific subject. All
# x86 requirements stay intact; native functional/architecture checks stay intact.
X86_ONLY_MUTATION_TESTS = frozenset({"tests/hardening/h3/test_tripwire_mutations.py"})


def selected_scope(output: str, leg: str, *, native: bool = False) -> list[str]:
    prefix = "PREGATE-LEG-A " if leg == "A" else "PREGATE-AFFECTED "
    rows = [line[len(prefix) :] for line in output.splitlines() if line.startswith(prefix)]
    if len(rows) != 1:
        raise ReceiptRefusedError(f"PREGATE: expected one {prefix.strip()} line")
    paths = json.loads(rows[0])
    if not isinstance(paths, list) or any(
        not isinstance(p, str)
        or not p.startswith("tests/")
        or "\\" in p
        or "::" in p
        or any(x in ("", ".", "..") for x in p.split("/"))
        for p in paths
    ):
        raise ReceiptRefusedError("PREGATE: invalid tool-selected paths")
    if native:
        # A broad parent cannot silently drop other required tests or accidentally
        # run x86-only mutations. It needs an explicit reviewed file expansion.
        if any(
            mutation.startswith(path + "/")
            for path in paths
            for mutation in X86_ONLY_MUTATION_TESTS
        ):
            raise ReceiptRefusedError(
                "NATIVE_SCOPE: broad parent includes x86-only mutations; "
                "reviewed expansion required"
            )
        return [path for path in paths if path not in X86_ONLY_MUTATION_TESTS]
    return paths


def checked_scope(args: list[str], required: list[str], *, native: bool = False) -> None:
    given = args[args.index("--") + 1 :] if "--" in args else []
    flags = {"-q", "-v", "-x", "-ra", "--tb=short", "--tb=long", "--tb=line", "--tb=no"}
    if any((g.startswith("-") and g not in flags) or "::" in g for g in given):
        raise ReceiptRefusedError("SCOPE: qualifying selectors cannot filter/deselect tests")
    paths = [g.rstrip("/") for g in given if not g.startswith("-")]
    if native:
        # Check the actual argv as well as the pre-gate plan. Extra or broad
        # selectors must not reintroduce the excluded x86-only mutation file.
        if any(
            (path != "tests" and not path.startswith("tests/"))
            or "\\" in path
            or any(part in ("", ".", "..") for part in path.split("/"))
            for path in paths
        ):
            raise ReceiptRefusedError("NATIVE_SCOPE: selectors must be canonical tests/ paths")
        if any(
            path == mutation or mutation.startswith(path + "/")
            for path in paths
            for mutation in X86_ONLY_MUTATION_TESTS
        ):
            raise ReceiptRefusedError("NATIVE_SCOPE: actual selectors include x86-only mutations")
    missing = [r for r in required if not any(r == g or r.startswith(g + "/") for g in paths)]
    if missing:
        raise ReceiptRefusedError("SCOPE: missing tool-selected paths: " + " ".join(missing))
    if not required:
        raise ReceiptRefusedError("EMPTY_SCOPE: qualifier records empty leg A as NOT_REQUIRED")


def _native_discovery(wt: Path, head: str) -> tuple[list[str], dict[str, Any]]:
    """Read discovery DATA from the same frozen tree, without importing pytest/product."""
    alternatives = git(
        wt,
        "ls-tree",
        "--name-only",
        head,
        "--",
        "pytest.ini",
        ".pytest.ini",
        "pytest.toml",
        ".pytest.toml",
        "tox.ini",
        "setup.cfg",
    ).stdout.splitlines()
    if alternatives:
        raise ReceiptRefusedError(
            "NATIVE_SCOPE: competing frozen pytest configuration needs discovery review: "
            + " ".join(alternatives)
        )
    config = git(wt, "show", f"{head}:pyproject.toml").stdout
    settings = tomllib.loads(config).get("tool", {}).get("pytest", {}).get("ini_options", {})
    configured = settings.get("python_files", ["test_*.py", "*_test.py"])
    patterns = shlex.split(configured) if isinstance(configured, str) else configured
    if not isinstance(patterns, list) or any(
        not isinstance(pattern, str) or not pattern for pattern in patterns
    ):
        raise ReceiptRefusedError("NATIVE_SCOPE: invalid frozen python_files discovery patterns")
    return patterns, {
        "config": "pyproject.toml",
        "sha256": hashlib.sha256(config.encode("utf-8")).hexdigest(),
        "python_files": patterns,
    }


def _native_frontier(
    wt: Path, head: str, parent: str, patterns: list[str]
) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    """Open only the committed branch containing an existing exact policy exclusion."""
    kept: list[str] = []
    excluded: list[str] = []
    opened: list[dict[str, Any]] = []

    def visit(path: str) -> None:
        entries = []
        rows = git(wt, "ls-tree", "-z", f"{head}:{path}").stdout
        for row in rows.split("\0"):
            if not row:
                continue
            metadata, name = row.split("\t", 1)
            mode, kind, oid = metadata.split(" ")
            child = path + "/" + name
            entries.append({"path": child, "mode": mode, "kind": kind, "oid": oid})
            if child in X86_ONLY_MUTATION_TESTS:
                if kind != "blob":
                    raise ReceiptRefusedError(
                        "NATIVE_SCOPE: exact x86-only file is not a frozen file: " + child
                    )
                excluded.append(child)
            elif any(mutation.startswith(child + "/") for mutation in X86_ONLY_MUTATION_TESTS):
                if kind != "tree":
                    raise ReceiptRefusedError(
                        "NATIVE_SCOPE: policy branch is not a frozen directory: " + child
                    )
                visit(child)
            elif kind in ("tree", "commit") or (
                name.endswith(".py") and any(fnmatch.fnmatchcase(name, p) for p in patterns)
            ):
                kept.append(child)
        opened.append({"parent": path, "entries": entries})

    visit(parent)
    expected = {m for m in X86_ONLY_MUTATION_TESTS if m.startswith(parent + "/")}
    if set(excluded) != expected:
        raise ReceiptRefusedError(
            "NATIVE_SCOPE: exact policy file absent from frozen parent: " + parent
        )
    return kept, excluded, opened


def scope_plan(
    wt: Path, output: str, leg: str, *, native: bool = False
) -> tuple[list[str], dict[str, Any]]:
    """One official selection plan for both qualifier argv and receipt validation."""
    raw = selected_scope(output, leg)
    head = git(wt, "rev-parse", "HEAD").stdout.strip()
    tree = git(wt, "rev-parse", f"{head}^{{tree}}").stdout.strip()
    required: list[str] = []
    excluded: list[str] = []
    expansions: list[dict[str, Any]] = []
    discovery: dict[str, Any] | None = None
    patterns: list[str] = []
    for path in raw:
        if native and path in X86_ONLY_MUTATION_TESTS:
            excluded.append(path)
            continue
        if native and any(m.startswith(path + "/") for m in X86_ONLY_MUTATION_TESTS):
            if discovery is None:
                patterns, discovery = _native_discovery(wt, head)
            frontier, removed, opened = _native_frontier(wt, head, path, patterns)
            required.extend(frontier)
            excluded.extend(removed)
            expansions.append({"parent": path, "frontier": frontier, "opened": opened})
        else:
            required.append(path)
    if native:
        # Keep an overlapping directory once; it still covers every selected descendant.
        required = list(dict.fromkeys(required))
        required = [
            path
            for path in required
            if not any(path.startswith(other + "/") for other in required if other != path)
        ]
    return required, {
        "raw_required": raw,
        "required": required,
        "pregate_stdout_sha256": hashlib.sha256(output.encode("utf-8")).hexdigest(),
        "source_head": head,
        "source_tree": tree,
        "expanded_parents": expansions,
        "excluded": sorted(set(excluded)),
        "discovery": discovery,
        "x86_only_mutation_policy": sorted(X86_ONLY_MUTATION_TESTS) if native else [],
    }


def command_leg(args: list[str]) -> str:
    command_options = args[: args.index("--")] if "--" in args else args
    leg = "B"
    for index, option in enumerate(command_options):
        if option == "--leg":
            if index + 1 >= len(command_options):
                raise ReceiptRefusedError("LEG: missing value")
            leg = command_options[index + 1]
        elif option.startswith("--leg="):
            leg = option.split("=", 1)[1]
    if leg not in ("A", "B") or any(o.startswith("--root-control") for o in command_options):
        raise ReceiptRefusedError("LEG: qualifying scope requires ordinary pytest leg A or B")
    return leg


def run_receipted(  # noqa: C901, PLR0912, PLR0915 -- One guarded child/receipt/lock lifetime.
    wt: Path,
    label: str,
    args: list[str],
    *,
    delta: str | None = None,
    diagnostic: bool = False,
    pre: subprocess.CompletedProcess[str] | None = None,
    expected: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    """Run one child to terminal; interrupted/uncertain children retain their marker and lock."""
    valid_label(label)
    wt = wt.resolve()
    before = ident(wt)
    if not before["detached"]:
        raise ReceiptRefusedError("NOT_DETACHED: use a dedicated detached worktree")
    if before["status_porcelain"]:
        raise ReceiptRefusedError("DIRTY: tracked or untracked changes")
    if expected is not None and not unchanged(expected, before):
        raise ReceiptRefusedError("IDENTITY_UNPROVEN: source changed since pre-gate")
    receipts = CANON / ".cache/integration/receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    receipt_path = receipts / f"{label}.json"
    if present(receipt_path) or any(p.name.startswith(label + ".") for p in receipts.iterdir()):
        raise ReceiptRefusedError("LABEL_USED: preserve previous receipts; use a fresh run label")
    scope = None
    if args and args[0] in ("pytest", "router-pytest") and not diagnostic:
        leg = command_leg(args)
        against = delta or git(wt, "merge-base", "origin/main", "HEAD").stdout.strip()
        if pre is None:
            pre = subprocess.run(
                [sys.executable, "-I", str(PREGATE), str(wt), "--base", against, "--affected-only"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=ENV,
                check=False,
            )
        elif expected is None:
            raise ReceiptRefusedError("PREGATE: reuse requires the frozen before-source record")
        (receipts / f"{label}.pregate.stdout.txt").write_text(pre.stdout, encoding="utf-8")
        (receipts / f"{label}.pregate.stderr.txt").write_text(pre.stderr or "", encoding="utf-8")
        if pre.returncode or not any(
            line.startswith("PREGATE GREEN ") for line in pre.stdout.splitlines()
        ):
            raise ReceiptRefusedError(
                "PREGATE: official pre-gate was not GREEN; raw output preserved"
            )
        native = args[0] == "router-pytest"
        required, plan = scope_plan(wt, pre.stdout, leg, native=native)
        checked_scope(args, required, native=native)
        scope = {
            "base": against,
            "delta": delta is not None,
            "leg": leg,
            "required": required,
            "scope_plan": plan,
            "platform": "native" if native else "x86",
            "x86_only_mutation_policy": sorted(X86_ONLY_MUTATION_TESTS) if native else [],
        }
    if not unchanged(before, ident(wt)):
        raise ReceiptRefusedError("IDENTITY_UNPROVEN: source changed before child launch")
    gitdir = Path(git(wt, "rev-parse", "--absolute-git-dir").stdout.strip())
    marks = gitdir / "receipt-runs"
    marks.mkdir(exist_ok=True)
    if present(gitdir / "locked") or any(marks.iterdir()):
        raise ReceiptRefusedError("LOCKED: another lock/run marker exists; inspect and preserve it")
    mark = marks / f"{label}-{os.getpid()}"
    mark.write_text(str(os.getpid()), encoding="ascii")
    locked = git(
        CANON, "worktree", "lock", "--reason", f"receipt run {label}", str(wt), check=False
    )
    if locked.returncode:
        raise ReceiptRefusedError("LOCK: " + locked.stderr.strip())
    local = wt / ".cache/linux-gate" / label / "receipt.json"
    record: dict[str, Any] = {
        "worktree": str(wt),
        "label": label,
        "command": ["scripts/linux_gate.py", *args],
        "before": before,
        "after": None,
        "scope": "DIAGNOSTIC_NOT_QUALIFYING" if diagnostic else scope,
        "state": "RUNNING",
        "identity": "IDENTITY_UNPROVEN",
        "exit": None,
        "result_lines": [],
        "worktree_lock": "locked",
        "child_pid": None,
    }
    for path in (local, receipt_path):
        write_json(path, record)
    with (
        (receipts / f"{label}.stdout.txt").open("xb") as stdout,
        (receipts / f"{label}.stderr.txt").open("xb") as stderr,
    ):
        child = subprocess.Popen(
            [sys.executable, "-I", "scripts/linux_gate.py", *args],
            cwd=wt,
            stdout=stdout,
            stderr=stderr,
        )
        record["child_pid"] = child.pid
        mark.write_text(
            json.dumps({"owner_pid": os.getpid(), "child_pid": child.pid}), encoding="ascii"
        )
        for path in (local, receipt_path):
            write_json(path, record)
        code = child.wait()  # No finally unlock: interruption leaves the actual run protected.
    try:
        after = ident(wt)
    except (subprocess.CalledProcessError, OSError) as exc:
        after = {"error": str(exc)}
    output = (receipts / f"{label}.stdout.txt").read_text(encoding="utf-8", errors="replace")
    errors = (receipts / f"{label}.stderr.txt").read_text(encoding="utf-8", errors="replace")
    lines = [
        line
        for line in output.splitlines()
        if line.startswith((f"GREEN {label}:", f"RED {label}:"))
    ]
    proven = unchanged(before, after) and not after.get("status_porcelain")
    record.update(
        after=after,
        state="TERMINAL",
        exit=code,
        result_lines=lines,
        identity="PROVEN_CLEAN_AND_UNCHANGED" if proven else "IDENTITY_UNPROVEN",
    )
    for path in (local, receipt_path):
        write_json(path, record)
    mark.unlink()
    if not any(marks.iterdir()):
        reason = (gitdir / "locked").read_text(encoding="utf-8").strip()
        if reason != f"receipt run {label}":
            raise RuntimeError("worktree lock owner changed; preserve the new lock")
        git(CANON, "worktree", "unlock", str(wt))
    sys.stdout.write(output[-3000:])
    if code and errors:
        sys.stdout.write(errors[-1500:])
    print("RECEIPT", record["identity"], before["head"][:9], label)
    return (code or (0 if proven and lines and lines[-1].startswith("GREEN ") else 3)), record


def main(argv: list[str] | None = None) -> int:
    values = list(sys.argv[1:] if argv is None else argv)
    minimum_cli_values = 3
    if len(values) < minimum_cli_values:
        print(__doc__)
        return 2
    wt, label, args = Path(values[0]), values[1], values[2:]
    delta, diagnostic = None, False
    while args and (args[0].startswith("--delta-base=") or args[0] == "--diagnostic"):
        option, args = args[0], args[1:]
        if option.startswith("--delta-base="):
            delta = option.split("=", 1)[1]
        else:
            diagnostic = True
    try:
        return run_receipted(wt, label, args, delta=delta, diagnostic=diagnostic)[0]
    except ReceiptRefusedError as exc:
        print("RECEIPT_REFUSED", exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
