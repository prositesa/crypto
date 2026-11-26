# ruff: noqa: INP001, S603, T201 -- Standalone workflow CLI; argv lists invoke Git and the official runner.
"""One focused qualification, or a light explicitly non-qualifying diagnostic.

qualify.py SOURCE LABEL --leg A|B [--target x86|test|test2|test3] [--base SHA]
qualify.py SOURCE LABEL --leg B --diagnostic -- tests/PATH::NODE
Native DIAG additionally requires --target test|test2|test3 --router-reason TEXT.
Use a fresh label for every leg. No command here schedules or claims a full gate.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import traceback
import zipfile
from pathlib import Path
from typing import Any

_spec = importlib.util.spec_from_file_location(
    "shared_receipt", Path(__file__).with_name("run_with_receipt.py")
)
if _spec is None or _spec.loader is None:
    raise RuntimeError("shared receipt tool unavailable")
receipt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(receipt)
CANON = receipt.CANON


def options(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("label")
    parser.add_argument("--leg", required=True, choices=("A", "B"))
    parser.add_argument("--target", choices=("x86", "test", "test2", "test3"), default="x86")
    parser.add_argument(
        "--base", help="pinned commit (default: resolved merge-base with origin/main)"
    )
    parser.add_argument("--diagnostic", action="store_true")
    parser.add_argument("--router-reason", default="")
    values = list(sys.argv[1:] if argv is None else argv)
    split = values.index("--") if "--" in values else len(values)
    args = parser.parse_args(values[:split])
    args.selectors = values[split + 1 :]
    receipt.valid_label(args.label)
    if args.diagnostic:
        if not args.selectors or any(
            not p.startswith("tests/")
            or p.rstrip("/") == "tests"
            or ".." in p.split("/")
            or "\\" in p
            for p in args.selectors
        ):
            parser.error("diagnostics require explicit narrow tests/ paths or node IDs")
        if args.target != "x86" and not args.router_reason.strip():
            parser.error("native diagnostics require an explicit router-specific reason")
    elif args.selectors or args.router_reason:
        parser.error("qualifying paths come only from the pre-gate; no selectors/reason accepted")
    if args.base and not re.fullmatch(r"[0-9a-fA-F]{7,40}", args.base):
        parser.error("--base must be a pinned commit SHA")
    return args


def gate_args(args: argparse.Namespace, paths: list[str]) -> list[str]:
    command = "pytest" if args.target == "x86" else "router-pytest"
    target = [] if args.target == "x86" else ["--target", args.target]
    return [command, "--leg", args.leg, "--label", args.label, *target, "--", *paths]


def common_dir(root: Path) -> Path:
    path = Path(receipt.git(root, "rev-parse", "--git-common-dir").stdout.strip())
    return (root / path).resolve() if not path.is_absolute() else path.resolve()


def run_logged(
    command: list[str], cwd: Path, output: Path, name: str
) -> subprocess.CompletedProcess[str]:
    with (
        (output / f"{name}.stdout.txt").open("xb") as stdout,
        (output / f"{name}.stderr.txt").open("xb") as stderr,
    ):
        child = subprocess.Popen(command, cwd=cwd, stdout=stdout, stderr=stderr, env=receipt.ENV)
        receipt.write_json(output / f"{name}.process.json", {"pid": child.pid, "terminal": False})
        code = child.wait()
    receipt.write_json(
        output / f"{name}.process.json", {"pid": child.pid, "terminal": True, "exit": code}
    )
    return subprocess.CompletedProcess(
        command,
        code,
        (output / f"{name}.stdout.txt").read_text(encoding="utf-8", errors="replace"),
        (output / f"{name}.stderr.txt").read_text(encoding="utf-8", errors="replace"),
    )


def collected_logs(root: Path, prefix: str) -> dict[str, Path]:
    files: dict[str, Path] = {}

    def walk_error(error: OSError) -> None:
        raise error

    if not receipt.present(root):
        return files
    if root.is_symlink() or root.is_junction():
        raise RuntimeError("linked log root refused")
    for directory, dirs, names in os.walk(root, followlinks=False, onerror=walk_error):
        for name in [*dirs, *names]:
            path = Path(directory) / name
            if path.is_symlink() or path.is_junction():
                raise RuntimeError("linked log path refused")
        for name in names:
            path = Path(directory) / name
            files[f"{prefix}/{path.relative_to(root).as_posix()}"] = path
    return files


def archive_logs(output: Path, frozen: Path, label: str) -> tuple[Path, str]:
    """Reuse the finish_run/consolidation byte-readback and source-recheck discipline."""
    files = collected_logs(output, "workflow")
    files.update(collected_logs(frozen / ".cache/linux-gate" / label, "linux-gate"))
    receipts = CANON / ".cache/integration/receipts"
    for path in receipts.iterdir() if receipt.present(receipts) else ():
        if not path.name.startswith(label + "."):
            continue
        if path.is_symlink() or path.is_junction():
            raise RuntimeError("linked receipt path refused")
        if not stat.S_ISREG(path.stat(follow_symlinks=False).st_mode):
            raise RuntimeError("nonregular receipt path refused")
        files[f"receipts/{path.name}"] = path
    destination = CANON / ".cache/integration/run-logs" / f"{label}.zip"
    if not destination.resolve().is_relative_to(CANON.resolve()):
        raise RuntimeError("archive destination outside canonical workspace")
    destination.parent.mkdir(parents=True, exist_ok=True)
    before = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in files.items()}
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as saved:
        for name, path in files.items():
            saved.write(path, name)
    with zipfile.ZipFile(destination) as saved:
        if saved.testzip() is not None or set(saved.namelist()) != set(before):
            raise RuntimeError("archive member/CRC verification failed")
        for name, path in files.items():
            if (
                hashlib.sha256(saved.read(name)).hexdigest() != before[name]
                or hashlib.sha256(path.read_bytes()).hexdigest() != before[name]
            ):
                raise RuntimeError("archive/source byte verification failed")
    return destination, hashlib.sha256(destination.read_bytes()).hexdigest()


def cleanup(frozen: Path, parent: Path, source: Path, before: dict[str, Any]) -> None:
    """Remove only this invocation's verified explicit detached worktree, never its parent."""
    if (
        frozen.resolve().parent != parent.resolve()
        or frozen.resolve() == source
        or not frozen.is_relative_to(CANON.resolve())
    ):
        raise RuntimeError("cleanup target outside the exact owned frozen parent")
    if frozen.is_symlink() or frozen.is_junction():
        raise RuntimeError("linked frozen target refused")
    current = receipt.ident(frozen)
    if (
        not current["detached"]
        or current["status_porcelain"]
        or not receipt.unchanged(before, current)
    ):
        raise RuntimeError("frozen source dirty, attached or changed; retained")
    gitdir = Path(receipt.git(frozen, "rev-parse", "--absolute-git-dir").stdout.strip())
    marks = gitdir / "receipt-runs"
    if receipt.present(gitdir / "locked") or (receipt.present(marks) and any(marks.iterdir())):
        raise RuntimeError("worktree lock/run markers exist; retained")
    registered = [
        Path(line[9:]).resolve()
        for line in receipt.git(CANON, "worktree", "list", "--porcelain").stdout.splitlines()
        if line.startswith("worktree ")
    ]
    if any(other != frozen and frozen in other.parents for other in registered):
        raise RuntimeError("registered descendant worktree exists; retained")
    receipt.git(CANON, "worktree", "remove", "--force", str(frozen))
    if receipt.present(frozen):
        raise RuntimeError("worktree removal not proven")


def terminal_summary(frozen: Path, args: argparse.Namespace, run: dict[str, Any]) -> bool:
    summaries = list((frozen / ".cache/linux-gate" / args.label).glob("run-*/summary.json"))
    if len(summaries) != 1 or run.get("state") != "TERMINAL" or not run.get("result_lines"):
        return False
    summary = json.loads(summaries[0].read_text(encoding="utf-8"))
    expected = "GREEN" if run["exit"] == 0 else "RED"
    if summary.get("verdict") != expected or summary.get("head") != run["before"]["head"]:
        return False
    if args.target != "x86":
        return summary.get("complete") is True and summary.get("router", {}).get("removed") is True
    return True


def diagnostic(args: argparse.Namespace, source: Path, output: Path) -> int:
    data = {
        "status": "DIAGNOSTIC_NOT_QUALIFYING",
        "label": args.label,
        "leg": args.leg,
        "target": args.target,
        "router_reason": args.router_reason,
        "head": receipt.git(source, "rev-parse", "HEAD").stdout.strip(),
        "status_before": receipt.git(source, "status", "--porcelain").stdout.splitlines(),
    }
    receipt.write_json(output / "diagnostic.json", data)
    result = run_logged(
        [sys.executable, "-I", "scripts/linux_gate.py", *gate_args(args, args.selectors)],
        source,
        output,
        "diagnostic",
    )
    data.update(
        exit=result.returncode,
        result_lines=[
            line for line in result.stdout.splitlines() if line.startswith(("GREEN ", "RED "))
        ],
        status_after=receipt.git(source, "status", "--porcelain").stdout.splitlines(),
        head_after=receipt.git(source, "rev-parse", "HEAD").stdout.strip(),
    )
    receipt.write_json(output / "diagnostic.json", data)
    print(json.dumps({**data, "metadata": str(output / "diagnostic.json")}))
    return result.returncode


def main(argv: list[str] | None = None) -> int:  # noqa: C901, PLR0912, PLR0915 -- One qualification state transition with explicit failure preservation.
    args = options(argv)
    source = args.source.resolve(strict=True)
    if Path(
        receipt.git(source, "rev-parse", "--show-toplevel").stdout.strip()
    ).resolve() != source or common_dir(source) != common_dir(CANON):
        raise RuntimeError("source must be an existing worktree of the canonical repository")
    area = "diagnostics" if args.diagnostic else "qualifications"
    output = CANON / ".cache/integration" / area / args.label
    if not output.resolve().is_relative_to(CANON.resolve()):
        raise RuntimeError("output path outside canonical workspace")
    output.mkdir(parents=True, exist_ok=False)  # A used label never overwrites/replays evidence.
    if args.diagnostic:
        return diagnostic(args, source, output)
    source_id = receipt.ident(source)
    if source_id["status_porcelain"]:
        raise receipt.ReceiptRefusedError("DIRTY: source worktree has changes")
    parent = (CANON / ".cache/integration/frozen").resolve()
    if not parent.is_relative_to(CANON.resolve()):
        raise RuntimeError("frozen parent outside canonical workspace")
    frozen = parent / args.label
    if receipt.present(frozen) or frozen.is_symlink() or frozen.is_junction():
        raise RuntimeError("frozen path already exists; preserve it")
    base = (
        receipt.git(source, "rev-parse", "--verify", f"{args.base}^{{commit}}").stdout.strip()
        if args.base
        else receipt.git(source, "merge-base", "origin/main", source_id["head"]).stdout.strip()
    )
    data: dict[str, Any] = {
        "label": args.label,
        "head": source_id["head"],
        "base": base,
        "leg": args.leg,
        "target": args.target,
        "source": str(source),
        "frozen": str(frozen),
        "status": "PREPARING",
        "leg_launched": False,
        "owner_pid": os.getpid(),
        "receipt": str(output / "source.json"),
    }
    receipt.write_json(output / "source.json", data)
    created, can_remove, code = False, False, 3
    try:
        parent.mkdir(parents=True, exist_ok=True)
        receipt.git(CANON, "worktree", "add", "--detach", str(frozen), source_id["head"])
        created = True
        before = receipt.ident(frozen)
        data["before"] = before
        if (
            not before["detached"]
            or before["status_porcelain"]
            or before["head"] != source_id["head"]
        ):
            raise RuntimeError("frozen source not clean/detached at the pinned head")  # noqa: TRY301 -- Record refusal in the common preservation path.
        receipt.git(
            CANON, "worktree", "lock", "--reason", f"qualify pre-gate {args.label}", str(frozen)
        )
        pre = run_logged(
            [sys.executable, "-I", str(receipt.PREGATE), str(frozen), "--base", base],
            frozen,
            output,
            "pregate",
        )
        receipt.git(CANON, "worktree", "unlock", str(frozen))
        data["pregate_exit"] = pre.returncode
        if pre.returncode:
            data["status"], code, can_remove = "PREGATE_RED", pre.returncode, True
        else:
            paths, plan = receipt.scope_plan(
                frozen, pre.stdout, args.leg, native=args.target != "x86"
            )
            data["scope_plan"] = plan
            data["required"] = paths
            data["scope_platform"] = "x86" if args.target == "x86" else "native"
            data["x86_only_mutation_policy"] = (
                [] if args.target == "x86" else sorted(receipt.X86_ONLY_MUTATION_TESTS)
            )
            if not any(line.startswith("PREGATE GREEN ") for line in pre.stdout.splitlines()):
                raise RuntimeError("missing official pre-gate GREEN marker")  # noqa: TRY301 -- Preserve the raw malformed pre-gate result.
            if not paths and args.leg == "A":
                data["status"], code, can_remove = "NOT_REQUIRED", 0, True
            else:
                data["status"] = "LEG_RUNNING"
                data["leg_launched"] = "POSSIBLE_UNTIL_RECEIPT"
                receipt.write_json(output / "source.json", data)
                code, run = receipt.run_receipted(
                    frozen, args.label, gate_args(args, paths), delta=base, pre=pre, expected=before
                )
                data.update(
                    receipt=str(CANON / ".cache/integration/receipts" / f"{args.label}.json"),
                    gate_exit=run["exit"],
                    leg_launched=True,
                )
                proven = run["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
                can_remove = proven and terminal_summary(frozen, args, run)
                data["status"] = (
                    ("GREEN" if run["exit"] == 0 else "RED")
                    if can_remove
                    else "TERMINALITY_OR_IDENTITY_UNPROVEN"
                )
                if not can_remove:
                    code = 3
        data["after"] = receipt.ident(frozen)
        clean = receipt.unchanged(before, data["after"]) and not data["after"]["status_porcelain"]
        data["identity"] = "PROVEN_CLEAN_AND_UNCHANGED" if clean else "IDENTITY_UNPROVEN"
        if not clean:
            data["status"], code, can_remove = "IDENTITY_UNPROVEN", 3, False
        receipt.write_json(output / "source.json", data)
    except receipt.ReceiptRefusedError as exc:
        data.update(status="REFUSED", error=str(exc), leg_launched=False)
        code, can_remove = 2, True
    except Exception as exc:  # noqa: BLE001 -- Any uncertainty preserves this worktree and the original error.
        (output / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        data.update(status="ERROR", error=f"{type(exc).__name__}: {exc}")
        can_remove = False
    if created and "after" not in data:
        try:
            data["after"] = receipt.ident(frozen)
            data["identity"] = (
                "PROVEN_CLEAN_AND_UNCHANGED"
                if receipt.unchanged(before, data["after"])
                and not data["after"]["status_porcelain"]
                else "IDENTITY_UNPROVEN"
            )
        except Exception as exc:  # noqa: BLE001 -- Any uncertainty preserves this worktree and the original error.
            data["identity_error"] = str(exc)
            can_remove = False
    receipt.write_json(output / "source.json", data)
    try:
        archive, digest = archive_logs(output, frozen, args.label)
        data.update(archive=str(archive), archive_sha256=digest)
        if created and can_remove:
            cleanup(frozen, parent, source, before)
            data["worktree_removed"] = True
        else:
            data["worktree_removed"] = False
    except Exception as exc:  # noqa: BLE001 -- Any uncertainty preserves this worktree and the original error.
        (output / "preservation-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        data.update(worktree_removed=False, preservation_error=f"{type(exc).__name__}: {exc}")
        code = 3
    data["exit"] = code
    receipt.write_json(output / "result.json", data)
    print(json.dumps(data))
    return code


if __name__ == "__main__":
    try:
        raise SystemExit(main())  # noqa: TRY301 -- Normal CLI exit, not a caught failure.
    except receipt.ReceiptRefusedError as error:
        print(json.dumps({"status": "REFUSED", "error": str(error)}))
        raise SystemExit(2) from error
    except Exception as error:
        traceback.print_exc()
        print(json.dumps({"status": "ERROR", "error": f"{type(error).__name__}: {error}"}))
        raise SystemExit(3) from error
