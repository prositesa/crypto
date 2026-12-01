# ruff: noqa: INP001, S603, T201 -- Standalone workflow CLI; argv lists invoke Git and the official runner.
"""One focused qualification, or a light explicitly non-qualifying diagnostic.

qualify.py SOURCE LABEL --leg A|B [--target x86|test|test2|test3] [--base SHA]
qualify.py SOURCE LABEL --leg B --diagnostic -- tests/PATH::NODE
qualify.py SOURCE LABEL --leg B --target test3 --native-batch READY-MANIFEST.json
qualify.py SOURCE LABEL --leg B --target test2|test3 --native-case CASE [--focused-proof LABEL ...]
qualify.py ORIGINAL_FROZEN NEW_LABEL --leg A|B --target test|test2|test3 --recover-native ORIGINAL_LABEL
Native recovery collects once, without tests; its separately archived result is DATA_ONLY.
Append --join-native-batch to join an already completed pending batch, without tests.
Native DIAG additionally requires --target test|test2|test3 --router-reason TEXT.
Use a fresh label for every leg/batch. The explicit approved native batch alone
qualifies one final native set; the whole x86 gate remains a separate official run.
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
NATIVE_COURIER_PAYLOADS = ("payload.tar.gz", "router-pack.tar.gz")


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
    parser.add_argument("--recover-native", metavar="ORIGINAL_LABEL", help="collect one later-terminal ordinary native job into a fresh DATA_ONLY identity; never launch tests")
    parser.add_argument("--final-delta", type=Path, help="pinned complete original-train/actual-impact proof; one exact current Linux delta leg")
    parser.add_argument("--join-final-delta", type=Path, help="validate four actual delta legs/tools plus unaffected original evidence; no tests")
    parser.add_argument("--show-passing-output", action="store_true", help="DIAG only: retain captured output from passed tests")
    parser.add_argument("--router-reason", default="")
    parser.add_argument("--native-batch", type=Path, help="approved exact-head Phase 5 final native manifest")
    parser.add_argument("--join-native-batch", action="store_true", help="join a completed native batch to its later whole x86 receipt, without launching tests")
    parser.add_argument(
        "--native-case", choices=tuple(receipt.NATIVE_CASE_QUALIFICATIONS),
        help="one closed native component on its assigned target",
    )
    parser.add_argument("--focused-proof", action="append", default=[], metavar="LABEL", help="same-head x86 focused qualification for the approved vendor install")
    values = list(sys.argv[1:] if argv is None else argv)
    split = values.index("--") if "--" in values else len(values)
    args = parser.parse_args(values[:split])
    args.selectors = values[split + 1 :]
    receipt.valid_label(args.label)
    if args.recover_native:
        receipt.valid_label(args.recover_native)
        receipt.valid_label(args.label + "-CAPTURE")
        if (
            args.label == args.recover_native or args.target == "x86" or args.base
            or split != len(values) or args.diagnostic or args.final_delta
            or args.join_final_delta or args.show_passing_output or args.router_reason
            or args.native_batch or args.join_native_batch or args.native_case
            or args.focused_proof
        ):
            parser.error("native recovery needs a new label, explicit original leg/target and no launch/case/batch/selection options")
        return args
    if args.native_case is not None and (
        args.leg != "B"
        or args.target != receipt.native_case_target(args.native_case)
        or split != len(values)
        or args.diagnostic
        or args.router_reason
        or args.show_passing_output
        or args.native_batch
        or args.join_native_batch
        or args.final_delta
        or args.join_final_delta
    ):
        parser.error(
            "native case requires a separate closed B/assigned-target run without pytest args"
        )
    if args.focused_proof and args.native_case != "brain-cli-approved-installed":
        parser.error("focused proof labels apply only to the approved vendor install")
    for label in args.focused_proof:
        receipt.valid_label(label)
    if args.final_delta or args.join_final_delta:
        if args.diagnostic or args.native_batch or args.join_native_batch or args.selectors or args.router_reason or args.show_passing_output:
            parser.error("final delta is exclusive of DIAG/native-batch/manual selectors")
        if args.final_delta and args.join_final_delta:
            parser.error("choose a final-delta member or no-test composition")
        if args.final_delta and args.target not in ("x86", "test3"):
            parser.error("final delta native target is test3 only")
    if args.native_batch or args.join_native_batch:
        if args.diagnostic or args.show_passing_output or args.target != "test3" or args.leg != "B" or args.selectors or args.router_reason:
            parser.error("native final batch requires --leg B --target test3 without DIAG/selectors")
        if args.join_native_batch and not args.native_batch:
            parser.error("--join-native-batch requires the same --native-batch manifest")
        for suffix in ("A", "B1", "B2", "B3"):
            receipt.valid_label(args.label + "-" + suffix)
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
    elif args.selectors or args.router_reason or args.show_passing_output:
        parser.error("qualifying paths come only from the pre-gate; no selectors/reason accepted")
    if args.base and not re.fullmatch(r"[0-9a-fA-F]{7,40}", args.base):
        parser.error("--base must be a pinned commit SHA")
    return args


def gate_args(args: argparse.Namespace, paths: list[str]) -> list[str]:
    command = "pytest" if args.target == "x86" else "router-pytest"
    target = [] if args.target == "x86" else ["--target", args.target]
    output = ["-rP"] if args.show_passing_output else []
    return [command, "--leg", args.leg, "--label", args.label, *target, "--", *output, *paths]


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


def collected_logs(root: Path, prefix: str, *, omit_courier_payloads: bool = False) -> dict[str, Path]:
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
            if omit_courier_payloads and path.parent.name == "courier" and name in NATIVE_COURIER_PAYLOADS:
                continue
            if omit_courier_payloads and not stat.S_ISREG(path.stat(follow_symlinks=False).st_mode):
                raise RuntimeError("nonregular log path refused")
            files[f"{prefix}/{path.relative_to(root).as_posix()}"] = path
    return files


def archive_logs(
    output: Path, frozen: Path, label: str, member_labels: list[str] | None = None,
    *, native_logs: Path | None = None, native_summary_sha256: str | None = None,
    include_receipts: bool = True,
) -> tuple[Path, str]:
    """Reuse the finish_run/consolidation byte-readback and source-recheck discipline."""
    files = collected_logs(output, "workflow")
    labels = [label, *(member_labels or [])]
    for member in labels:
        prefix = "linux-gate" if member == label else f"linux-gate/{member}"
        files.update(collected_logs(frozen / ".cache/linux-gate" / member, prefix))
    if native_logs is not None:
        files.update(collected_logs(native_logs, f"native-case/{native_logs.name}", omit_courier_payloads=True))
    receipts = CANON / ".cache/integration/receipts"
    for path in receipts.iterdir() if include_receipts and receipt.present(receipts) else ():
        if not any(path.name.startswith(member + ".") for member in labels):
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
    if native_logs is not None and native_summary_sha256 is not None and (
        before.get(f"native-case/{native_logs.name}/summary.json") != native_summary_sha256
    ):
        raise RuntimeError("native summary changed after terminal validation")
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


def canonical_native_logs(label: str) -> Path:
    root = CANON / ".cache/linux-gate"
    logs = root / label
    if root.is_symlink() or root.is_junction() or not logs.resolve().is_relative_to(CANON.resolve()):
        raise RuntimeError("native case logs must stay in the canonical cache")
    return logs


def retire_native_courier(run_dir: Path) -> None:
    """Retire only the two transport files of the just archived native run."""
    courier = run_dir / "courier"
    if not receipt.present(courier):
        return
    if (
        not courier.resolve().is_relative_to((CANON / ".cache/linux-gate").resolve())
        or any(p.is_symlink() or p.is_junction() or not p.is_dir() for p in (run_dir.parent, run_dir, courier))
    ):
        raise RuntimeError("native courier cleanup path is not the owned run")
    for name in NATIVE_COURIER_PAYLOADS:
        path = courier / name
        if not receipt.present(path):
            continue
        if not stat.S_ISREG(path.stat(follow_symlinks=False).st_mode):
            raise RuntimeError("native courier cleanup refused a nonregular file")
        path.unlink()
        if receipt.present(path):
            raise RuntimeError("native courier cleanup was not proven")


def native_case_terminal(run_dir: Path, args: argparse.Namespace, run: dict[str, Any]) -> tuple[str, bool, str | None]:
    unproven = "NATIVE_CASE_TERMINALITY_OR_IDENTITY_UNPROVEN", False, None
    path = run_dir / "summary.json"
    if (
        path.is_symlink() or path.is_junction() or not path.is_file()
        or run.get("state") != "TERMINAL"
        or run.get("identity") != "PROVEN_CLEAN_AND_UNCHANGED"
    ):
        return unproven
    raw = path.read_bytes()
    summary = json.loads(raw)
    digest = hashlib.sha256(raw).hexdigest()
    target = summary.get("target", {})
    expected_target = receipt.native_case_target(args.native_case)
    expected_hostname, expected_host = {
        "test2": ("trader-test2", "root@172.31.0.4"),
        "test3": ("trader-test3", "root@172.31.0.5"),
    }[expected_target]
    if (
        target.get("name") != expected_target
        or target.get("hostname") != expected_hostname
        or target.get("host") != expected_host
        or summary.get("pytest_leg_accepted") is not False
        or summary.get("phase_accepted") is not False
    ):
        return unproven
    if (
        run["exit"] != 0 and summary.get("verdict") == "INFRA"
        and summary.get("qualification") == "UNQUALIFIED"
        and summary.get("native_case") == args.native_case
        and summary.get("head") == run["before"]["head"]
    ):
        return "NATIVE_CASE_INFRA", False, digest
    verdict = "GREEN" if run["exit"] == 0 else "RED"
    control = summary.get("root_control") or {}
    before = run["before"]
    if args.native_case == "ollama-model-store":
        # The protected SI9 snapshot is the source authority. The finite gate judge
        # validates the report's nine transactions, exact source pins and root/cleanup.
        snapshot_exit = summary.get("steps", {}).get("snapshot-after", {}).get("exit")
        source_held = (
            summary.get("native_case") == args.native_case
            and summary.get("head") == before["head"]
            and receipt.unchanged(before, run.get("after", {}))
            and summary.get("namespace_removed") is True
            and type(snapshot_exit) is int and snapshot_exit == 0
        )
    else:
        inputs = summary.get("pack", {}).get("role_inputs", {})
        source_held = (
            summary.get("namespace_removed") is True
            and control.get("source_head") == before["head"]
            and control.get("source_before_after_held") is True
            and inputs.get("head") == before["head"]
            and inputs.get("current_producer", {}).get("tree") == before["tree"]
        )
    if (
        not run.get("result_lines")
        or not run["result_lines"][-1].startswith(f"{verdict} {args.label}: {args.native_case} component only;")
        or summary.get("verdict") != verdict
        or summary.get("complete") is not True
        or control.get("case") != args.native_case
        or not source_held
        or summary.get("qualification") != (
            receipt.NATIVE_CASE_QUALIFICATIONS[args.native_case] if verdict == "GREEN" else "UNQUALIFIED"
        )
    ):
        return unproven
    return f"NATIVE_CASE_{verdict}", True, digest


def install_focused_proof(
    frozen: Path, before: dict[str, Any], pre: subprocess.CompletedProcess[str], labels: list[str],
) -> dict[str, dict[str, str]]:
    required = {leg: receipt.scope_plan(frozen, pre.stdout, leg)[0] for leg in ("A", "B")}
    established: dict[str, dict[str, str]] = {}
    cache = CANON / ".cache/integration"
    for label in labels:
        proof = cache / "qualifications" / label / "result.json"
        saved = cache / "run-logs" / f"{label}.zip"
        for path in (proof, saved):
            if (
                path.is_symlink() or path.is_junction() or not path.is_file()
                or not path.resolve().is_relative_to(cache.resolve())
            ):
                raise receipt.ReceiptRefusedError(f"NATIVE_CASE: missing canonical focused evidence for {label}")
        result = json.loads(proof.read_text(encoding="utf-8"))
        leg = result.get("leg")
        if (
            result.get("label") != label
            or result.get("target") != "x86"
            or result.get("head") != before["head"]
            or leg not in required or leg in established
            or result.get("identity") != "PROVEN_CLEAN_AND_UNCHANGED"
            or result.get("exit") != 0
            or not receipt.unchanged(before, result.get("before", {}))
        ):
            raise receipt.ReceiptRefusedError(f"NATIVE_CASE: {label} is not matching same-head x86 focused evidence")
        with saved.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != result.get("archive_sha256"):
            raise receipt.ReceiptRefusedError(f"NATIVE_CASE: focused archive changed for {label}")
        if result.get("status") == "GREEN":
            with zipfile.ZipFile(saved) as archive:
                record = json.loads(archive.read(f"receipts/{label}.json"))
            argv = record.get("command", [])
            if (
                argv[:7] != ["scripts/linux_gate.py", "pytest", "--leg", leg, "--label", label, "--"]
                or record.get("state") != "TERMINAL" or record.get("exit") != 0
                or record.get("identity") != "PROVEN_CLEAN_AND_UNCHANGED"
                or not receipt.unchanged(before, record.get("before", {}))
                or not receipt.unchanged(before, record.get("after", {}))
                or record.get("scope", {}).get("qualification") is not None
            ):
                raise receipt.ReceiptRefusedError(f"NATIVE_CASE: {label} lacks an ordinary GREEN x86 receipt")
            if required[leg]:
                receipt.checked_scope(argv[1:], required[leg])
        elif not (leg == "A" and not required[leg] and result.get("status") == "NOT_REQUIRED"):
            raise receipt.ReceiptRefusedError(f"NATIVE_CASE: {label} is not GREEN focused evidence")
        established[leg] = {"label": label, "archive_sha256": digest}
    missing = {"B", *(leg for leg, paths in required.items() if paths)} - established.keys()
    if missing:
        raise receipt.ReceiptRefusedError(
            "NATIVE_CASE: approved install needs same-head focused x86 proof for " + "/".join(sorted(missing))
        )
    return established


def native_case(
    frozen: Path, args: argparse.Namespace, before: dict[str, Any], pre: subprocess.CompletedProcess[str],
    base: str, output: Path, logs: Path, data: dict[str, Any],
) -> tuple[int, bool]:
    if args.native_case == "brain-cli-approved-installed":
        data["focused_proofs"] = install_focused_proof(frozen, before, pre, args.focused_proof)
    data.update(status="NATIVE_CASE_RUNNING", leg_launched="POSSIBLE_UNTIL_RECEIPT")
    receipt.write_json(output / "source.json", data)
    code, run = receipt.run_receipted(
        frozen, args.label, receipt.native_case_args(args.label, args.native_case),
        delta=base, pre=pre, expected=before, native_case=args.native_case,
    )
    data.update(
        receipt=str(CANON / ".cache/integration/receipts" / f"{args.label}.json"),
        gate_exit=run["exit"], leg_launched=True,
    )
    dirs = list(logs.glob("run-*"))
    if len(dirs) != 1 or logs.is_symlink() or logs.is_junction() or any(
        p.is_symlink() or p.is_junction() or not p.is_dir() or not re.fullmatch(r"run-[0-9]+", p.name)
        for p in dirs
    ):
        data["status"] = "NATIVE_CASE_TERMINALITY_OR_IDENTITY_UNPROVEN"
        return 3, False
    run_dir = dirs[0]
    data["native_run"] = run_dir.name
    data["status"], can_remove, data["native_summary_sha256"] = native_case_terminal(run_dir, args, run)
    return (code if can_remove else 3), can_remove


def batch_join(data: dict[str, Any]) -> int:
    """One final join; a native child GREEN never grants whole-batch qualification."""
    plan = data["native_batch_plan"]
    if data.get("native_status") != "GREEN":
        data["status"] = "BATCH_RED"
        return 1
    paths = [Path(plan[key]) for key in ("x86_receipt", "x86_summary")]
    if any(not path.resolve().is_relative_to((CANON / ".cache").resolve()) for path in paths):
        raise receipt.ReceiptRefusedError("NATIVE_BATCH: evidence resolved outside canonical .cache")
    if not all(receipt.present(path) for path in paths):
        data["status"] = "BATCH_PENDING_X86"
        return 4
    run, summary = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    before = run.get("before", {})
    if (
        run.get("state") != "TERMINAL" or run.get("exit") != 0
        or run.get("identity") != "PROVEN_CLEAN_AND_UNCHANGED"
        or run.get("scope") is not None
        or not run.get("result_lines")
        or not run["result_lines"][-1].startswith(f"GREEN {run.get('label')}:")
        or not before.get("detached") or before.get("status_porcelain")
        or not receipt.unchanged(before, run.get("after", {}))
        or before.get("head") != plan["head"] or before.get("tree") != plan["tree"]
        or run.get("command", [])[:2] != ["scripts/linux_gate.py", "gate"]
        or summary.get("head") != plan["head"] or summary.get("label") != run.get("label")
        or summary.get("verdict") != "GREEN" or summary.get("findings")
        or summary.get("schedule") != "serial"
        or summary.get("selections") != {"A": plan["parts"][0]["paths"], "B": []}
    ):
        raise receipt.ReceiptRefusedError("NATIVE_BATCH: whole x86 source/serial/full-scope/GREEN proof differs")
    totals = {}
    for leg in ("A", "B"):
        counts = summary.get("counts", {}).get(f"pytest-{leg}", {})
        if not counts or any(k not in ("passed", "skipped") or type(v) is not int or v < 0 for k, v in counts.items()):
            raise receipt.ReceiptRefusedError("NATIVE_BATCH: invalid whole x86 outcome totals")
        totals[leg] = sum(counts.values())
    expected = {"A": plan["parts"][0]["expected_selected"], "B": plan["x86_B_selected"]}
    if totals != expected:
        raise receipt.ReceiptRefusedError("NATIVE_BATCH: Linux collection differs from same-head whole x86 totals")
    native_b = sum(part["selected"] for part in data["native_parts"] if part["leg"] == "B")
    excluded = len(plan["excluded_policy_nodeids"]) + len(plan["excluded_generic_nodeids"])
    if native_b + excluded != totals["B"]:
        raise receipt.ReceiptRefusedError("NATIVE_BATCH: native union plus declared exclusions differs from whole x86 B")
    if len(data["native_parts"]) != 4:
        raise receipt.ReceiptRefusedError("NATIVE_BATCH: every declared native member must be present")
    for index, (part, member) in enumerate(zip(plan["parts"], data["native_parts"], strict=True)):
        label = data["label"] + "-" + part["name"]
        native = json.loads((CANON / ".cache/integration/receipts" / f"{label}.json").read_text(encoding="utf-8"))
        native_before = native.get("before", {})
        expected_command = ["scripts/linux_gate.py", "router-pytest", "--leg", part["leg"], "--label", label, "--target", "test3", "--", *part["pytest_args"]]
        if (member.get("label") != label or member.get("verdict") != "GREEN" or member.get("selected") != part["expected_selected"] or native.get("state") != "TERMINAL" or native.get("exit") != 0 or native.get("identity") != "PROVEN_CLEAN_AND_UNCHANGED" or native_before.get("head") != plan["head"] or native_before.get("tree") != plan["tree"] or not native_before.get("detached") or native_before.get("status_porcelain") or not receipt.unchanged(native_before, native.get("after", {})) or native.get("command") != expected_command or native.get("scope", {}).get("qualification") != "BATCH_MEMBER_ONLY_NOT_INDIVIDUALLY_QUALIFYING" or native["scope"].get("batch_part") != index or native["scope"].get("batch_manifest_sha256") != data["native_batch_canonical_sha256"]):
            raise receipt.ReceiptRefusedError("NATIVE_BATCH: native member receipt differs from the exact-source batch")
    data.update(status="BATCH_GREEN", aggregate={"x86": totals, "native_B": native_b, "excluded_policy": len(plan["excluded_policy_nodeids"]), "excluded_generic": len(plan["excluded_generic_nodeids"]), "source_head": plan["head"], "source_tree": plan["tree"]})
    return 0


def native_batch(frozen: Path, args: argparse.Namespace, before: dict[str, Any], pre: subprocess.CompletedProcess[str], base: str, output: Path, data: dict[str, Any]) -> tuple[int, bool]:
    raw = args.native_batch.read_bytes()
    manifest = json.loads(raw)
    (output / "native-batch-manifest.json").write_bytes(raw)
    plan = receipt.native_batch_plan(frozen, pre.stdout, manifest)
    data.update(native_batch_manifest_sha256=hashlib.sha256(raw).hexdigest(), native_batch_canonical_sha256=hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest(), native_batch_plan=plan, native_parts=[], native_status="RUNNING", status="BATCH_RUNNING", receipt=str(output / "result.json"))
    receipt.write_json(output / "source.json", data)
    for index, part in enumerate(plan["parts"]):
        member = argparse.Namespace(**{**vars(args), "label": args.label + "-" + part["name"], "leg": part["leg"]})
        receipt.valid_label(member.label)
        data["leg_launched"] = "POSSIBLE_UNTIL_RECEIPT"
        receipt.write_json(output / "source.json", data)
        code, run = receipt.run_receipted(frozen, member.label, gate_args(member, part["pytest_args"]), delta=base, pre=pre, expected=before, native_batch=manifest, batch_part=index)
        if run["identity"] != "PROVEN_CLEAN_AND_UNCHANGED" or not terminal_summary(frozen, member, run):
            raise RuntimeError("native batch member terminality/source/owned remote cleanup unproven")
        summary = json.loads(next((frozen / ".cache/linux-gate" / member.label).glob("run-*/summary.json")).read_text(encoding="utf-8"))
        outcome = summary.get("steps", {}).get(f"pytest-{part['leg']}", {})
        report = outcome.get("report", {})
        counts = report.get("outcomes", {})
        passed = counts.get("passed", 0)
        selected = sum(v for k, v in counts.items() if k in ("passed", "failed", "skipped", "xpassed", "xfailed") and type(v) is int)
        green = (code == 0 and summary.get("verdict") == "GREEN" and report.get("exit_status") == 0 and type(passed) is int and counts == {"passed": part["expected_selected"]} and type(report.get("deselected")) is int and report["deselected"] == part["expected_deselected"] and type(outcome.get("seconds")) in (int, float) and 0 <= outcome["seconds"] < 21600)
        data["native_parts"].append({"label": member.label, "leg": part["leg"], "receipt": str(CANON / ".cache/integration/receipts" / f"{member.label}.json"), "selected": selected, "passed": passed, "expected_selected": part["expected_selected"], "deselected": report.get("deselected"), "expected_deselected": part["expected_deselected"], "seconds": outcome.get("seconds"), "verdict": "GREEN" if green else "RED", "identity": run["identity"], "qualification": "BATCH_MEMBER_ONLY_NOT_INDIVIDUALLY_QUALIFYING"})
        data["leg_launched"] = True
        receipt.write_json(output / "source.json", data)
    data["native_status"] = "GREEN" if all(p["verdict"] == "GREEN" for p in data["native_parts"]) else "RED"
    return batch_join(data), True


def final_delta_module() -> Any:
    """Load only for the explicit new mode; ordinary workflows stay independent."""
    spec = importlib.util.spec_from_file_location("shared_final_delta", Path(__file__).with_name("final_delta.py"))
    if spec is None or spec.loader is None:
        raise receipt.ReceiptRefusedError("FINAL_DELTA: shared validator unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def final_delta_leg(frozen: Path, args: argparse.Namespace, before: dict[str, Any], pre: subprocess.CompletedProcess[str], base: str, output: Path, data: dict[str, Any]) -> tuple[int, bool]:
    """One official frozen/current-source leg, never an individual whole verdict."""
    module = final_delta_module()
    try:
        plan = module.member_plan(frozen, args.final_delta, pre, args.target, args.leg, receipt)
    except module.DeltaRefused as error:
        raise receipt.ReceiptRefusedError(str(error)) from error
    raw = args.final_delta.read_bytes()
    (output / "final-delta-baseline.json").write_bytes(raw)
    data["final_delta_pregate"] = {key: {"path": str(output / filename), "sha256": hashlib.sha256((output / filename).read_bytes()).hexdigest()} for key, filename in (("stdout", "pregate.stdout.txt"), ("process", "pregate.process.json"))}
    data.update(final_delta_plan=plan, status="FINAL_DELTA_RUNNING", leg_launched="POSSIBLE_UNTIL_RECEIPT")
    receipt.write_json(output / "source.json", data)
    if args.target == "x86" and args.leg == "B":
        tools_label = args.label + "-TOOLS"
        tools_code, tools_run = receipt.run_receipted(frozen, tools_label, ["tool", "all", "--label", tools_label], expected=before)
        if not terminal_summary(frozen, argparse.Namespace(label=tools_label, target="x86"), tools_run) or tools_run["identity"] != "PROVEN_CLEAN_AND_UNCHANGED":
            raise RuntimeError("FINAL_DELTA: original whole-tree tools terminality/source unproved")
        tools_summary = next((frozen / ".cache/linux-gate" / tools_label).glob("run-*/summary.json"))
        tools_saved = output / "tools-summary.json"
        tools_saved.write_bytes(tools_summary.read_bytes())
        tools_receipt = CANON / ".cache/integration/receipts" / (tools_label + ".json")
        data["final_delta_tools"] = {"label": tools_label, "exit": tools_code, "receipt_ref": {"path": str(tools_receipt), "sha256": hashlib.sha256(tools_receipt.read_bytes()).hexdigest()}, "summary_ref": {"path": str(tools_saved), "sha256": hashlib.sha256(tools_saved.read_bytes()).hexdigest()}}
        if tools_code:
            data["status"] = "FINAL_DELTA_TOOLS_RED"
            return tools_code, True
    code, run = receipt.run_receipted(frozen, args.label, gate_args(args, plan["pytest_args"]), delta=base, pre=pre, expected=before, final_delta=plan)
    data.update(receipt=str(CANON / ".cache/integration/receipts" / (args.label + ".json")), gate_exit=run["exit"], leg_launched=True)
    proven = run["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
    can_remove = proven and terminal_summary(frozen, args, run)
    data["status"] = ("FINAL_DELTA_MEMBER_GREEN" if run["exit"] == 0 else "FINAL_DELTA_MEMBER_RED") if can_remove else "TERMINALITY_OR_IDENTITY_UNPROVEN"
    if can_remove:
        summary = next((frozen / ".cache/linux-gate" / args.label).glob("run-*/summary.json"))
        saved = output / "runner-summary.json"
        saved.write_bytes(summary.read_bytes())
        for key, path in (("final_delta_summary_ref", saved), ("final_delta_receipt_ref", Path(data["receipt"]))):
            data[key] = {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    return code if can_remove else 3, can_remove


def diagnostic(args: argparse.Namespace, source: Path, output: Path) -> int:
    # Check manual paths before a Linux snapshot; qualification selectors still
    # come solely from the pre-gate. This catches collection typos, not test behavior.
    selector_tool = CANON / "_wf/recorder-health-20261125/validate_selectors.py"
    subprocess.run(
        [sys.executable, "-I", str(selector_tool), "--dispatch", str(source), *args.selectors],
        check=True,
    )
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


def recovery_context(args: argparse.Namespace, frozen: Path) -> tuple[dict[str, Any], Any, Any]:
    """Read-only proof of the original ordinary SSH255 job; no remote operation or new run."""
    original = args.recover_native
    parent = (CANON / ".cache/integration/frozen").resolve()
    if frozen != parent / original or frozen.is_symlink() or frozen.is_junction():
        raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: source must be the exact original frozen leaf")
    pins: dict[str, str] = {}

    def read(path: Path) -> bytes:
        if (
            not path.resolve(strict=True).is_relative_to(CANON.resolve())
            or path.is_symlink() or path.is_junction()
            or not stat.S_ISREG(path.stat(follow_symlinks=False).st_mode)
        ):
            raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: original input is not a canonical regular file")
        raw = path.read_bytes()
        pins[str(path)] = hashlib.sha256(raw).hexdigest()
        return raw

    old_output = CANON / ".cache/integration/qualifications" / original
    old_gate = frozen / ".cache/linux-gate" / original
    old_receipt = CANON / ".cache/integration/receipts" / f"{original}.json"
    # Reuse the existing link/refusal checks for every original evidence path, not just JSON.
    for path in {
        *collected_logs(old_output, "workflow").values(),
        *collected_logs(old_gate, "gate").values(),
        *[p for p in old_receipt.parent.iterdir() if p.name.startswith(original + ".")],
    }:
        read(path)
    old = json.loads(read(old_output / "result.json"))
    run_raw = read(old_receipt)
    run = json.loads(run_raw)
    summaries = list(old_gate.glob("run-*/summary.json"))
    if len(summaries) != 1:
        raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: one original host summary required")
    host_dir = summaries[0].parent
    summary_raw = read(summaries[0])
    transport_raw = read(host_dir / "transport.json")
    summary, transport = json.loads(summary_raw), json.loads(transport_raw)
    current = receipt.ident(frozen)
    if (
        old.get("label") != original or old.get("status") != "TERMINALITY_OR_IDENTITY_UNPROVEN"
        or old.get("leg_launched") is not True or old.get("pregate_exit") != 0
        or old.get("worktree_removed") is not False or old.get("exit") != 3
        or old.get("identity") != "PROVEN_CLEAN_AND_UNCHANGED"
        or old.get("leg") != args.leg or old.get("target") != args.target
        or Path(old.get("frozen", "")).resolve() != frozen
        or Path(old.get("receipt", "")).resolve() != old_receipt.resolve()
        or run.get("label") != original or run.get("state") != "TERMINAL" or run.get("exit") != 3
        or run.get("identity") != "PROVEN_CLEAN_AND_UNCHANGED"
        or Path(run.get("worktree", "")).resolve() != frozen
        or not current["detached"] or current["status_porcelain"]
        or any(
            not receipt.unchanged(current, identity)
            for identity in (old.get("before", {}), old.get("after", {}), run.get("before", {}), run.get("after", {}))
        )
        or old.get("head") != current["head"]
        or summary.get("label") != original or summary.get("head") != current["head"]
        or summary.get("verdict") != "INFRA" or summary.get("router", {}).get("removed") is not False
        or transport.get("ssh_exit") != 255 or transport.get("matched_original_completion") is not False
        or transport.get("automatic_wait_or_relaunch") is not False
        or old.get("native_case") or old.get("native_batch_plan") or old.get("final_delta_plan")
    ):
        raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: original source/SSH255 qualification identity differs")
    gitdir = Path(receipt.git(frozen, "rev-parse", "--absolute-git-dir").stdout.strip())
    marks = gitdir / "receipt-runs"
    if receipt.present(gitdir / "locked") or (receipt.present(marks) and any(marks.iterdir())):
        raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: source has an active/held owner; preserve it")
    required = old.get("required")
    expected_command = ["scripts/linux_gate.py", "router-pytest", "--leg", args.leg, "--label", original, "--target", args.target, "--", *(required or [])]
    pre_raw = read(old_output / "pregate.stdout.txt")
    pre_text = (old_output / "pregate.stdout.txt").read_text(encoding="utf-8")
    pre_process = json.loads(read(old_output / "pregate.process.json"))
    scope = run.get("scope", {})
    if (
        not isinstance(required, list) or not required or run.get("command") != expected_command
        or scope.get("platform") != "native" or scope.get("required") != required
        or scope.get("scope_plan") != old.get("scope_plan")
        or old.get("scope_plan", {}).get("source_head") != current["head"]
        or old.get("scope_plan", {}).get("source_tree") != current["tree"]
        or old.get("scope_plan", {}).get("pregate_stdout_sha256") != hashlib.sha256(pre_text.encode("utf-8")).hexdigest()
        or pre_process.get("terminal") is not True or pre_process.get("exit") != 0
        or not any(line.startswith("PREGATE GREEN ") for line in pre_text.splitlines())
    ):
        raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: original pre-gate/selected argv differs")
    archive = CANON / ".cache/integration/run-logs" / f"{original}.zip"
    if Path(old.get("archive", "")).resolve() != archive.resolve():
        raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: original archive path differs")
    if hashlib.sha256(read(archive)).hexdigest() != old.get("archive_sha256"):
        raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: preserve the changed original archive")
    with zipfile.ZipFile(archive) as saved:
        if saved.testzip() is not None or len(saved.namelist()) != len(set(saved.namelist())):
            raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: original archive CRC/members differ")
        expected = {
            f"receipts/{original}.json": run_raw,
            f"linux-gate/{host_dir.name}/summary.json": summary_raw,
            f"linux-gate/{host_dir.name}/transport.json": transport_raw,
            "workflow/pregate.stdout.txt": pre_raw,
        }
        if any(saved.read(name) != raw for name, raw in expected.items()):
            raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: original archive/input bytes differ")
    gate_path = frozen / "scripts/linux_gate.py"
    gate_raw = read(gate_path)
    name = "native_recovery_original_gate"
    spec = importlib.util.spec_from_file_location(name, gate_path)
    if spec is None:
        raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: original runner unavailable")
    gate = importlib.util.module_from_spec(spec)
    sys.modules[name] = gate
    exec(compile(gate_raw, str(gate_path), "exec"), gate.__dict__)  # noqa: S102 -- Original verified stdlib runner, compiled without writing frozen bytecode.
    job = gate.RouterJob("pytest", args.leg, tuple(required), target=args.target)
    job_view = {"mode": job.mode, "leg": job.leg, "args": list(job.args), "selections": {args.leg: list(job.args)}, "floors": dict(job.floors)}
    target = gate.target_record(gate.router_target(name=args.target))
    remote_run = gate.validate_run(transport.get("original_run", ""))
    pack = summary.get("pack", {})
    files = pack.get("files")
    if (
        not remote_run.startswith(original + "-") or summary.get("job") != job_view
        or summary.get("target") != target or transport.get("target") != target
        or summary.get("router", {}).get("host") != target["host"]
        or summary.get("router", {}).get("run") != f"{gate.ROUTER_RUNS}/{remote_run}"
        or type(files) is not int or files <= 0 or files != len(gate.snapshot_files(frozen))
        or pack.get("refused") != {} or pack.get("skipped") != 0 or pack.get("e18_inputs")
        or gate._e18_selected(job.args) or receipt.present(host_dir / "e18-inputs.json")
    ):
        raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: original target/job/pack differs or needs another cleanup contract")
    document = gate.job_document(original, job, venv=gate.venv_key(frozen))
    return {
        "original_label": original, "head": current["head"], "tree": current["tree"],
        "frozen": str(frozen), "before": current, "original_source": old["source"],
        "original_status": old["status"], "original_receipt": str(old_receipt),
        "original_archive": str(archive), "original_archive_sha256": old["archive_sha256"],
        "original_inputs": pins, "original_run": remote_run, "target": target,
        "job_document": document, "pack": pack,
    }, gate, job


def recovery_unchanged(context: dict[str, Any]) -> None:
    """Old receipts and source keep their original identity throughout collection/retirement."""
    if any(hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest for path, digest in context["original_inputs"].items()):
        raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: original evidence changed; preserve all work")
    after = receipt.ident(Path(context["frozen"]))
    if not receipt.unchanged(context["before"], after) or after["status_porcelain"]:
        raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: original frozen source changed; preserve it")


def recover_native(args: argparse.Namespace, frozen: Path, output: Path) -> int:
    """Collect once and retire only proven inactive owned resources; never qualify or launch."""
    for label in (args.label, args.label + "-CAPTURE"):
        if any(receipt.present(path) for path in (
            CANON / ".cache/integration/qualifications" / label,
            CANON / ".cache/integration/diagnostics" / label,
            CANON / ".cache/integration/run-logs" / f"{label}.zip",
            CANON / ".cache/integration/receipts" / f"{label}.json",
            CANON / ".cache/integration/frozen" / label,
            CANON / ".cache/linux-gate" / label,
        )):
            raise receipt.ReceiptRefusedError("LABEL_USED: preserve previous recovery evidence")
        receipts = CANON / ".cache/integration/receipts"
        if receipt.present(receipts) and any(p.name.startswith(label + ".") for p in receipts.iterdir()):
            raise receipt.ReceiptRefusedError("LABEL_USED: preserve partial recovery-label receipts")
    context, gate, job = recovery_context(args, frozen)
    output.mkdir(parents=True, exist_ok=False)
    data: dict[str, Any] = {
        "schema": "native-later-terminal-collection-v1", "label": args.label,
        "status": "NATIVE_RECOVERY_UNPROVEN", "qualification": "DATA_ONLY",
        "pytest_leg_accepted": False, "phase_accepted": False, "leg_launched": False,
        "automatic_wait_or_relaunch": False, "remote_removed": False,
        "worktree_removed": False, "association": context,
        "limit": "Original SSH stream was interrupted. Strict recovered native DATA never replaces or upgrades the original qualification receipt, summary or archive.",
    }
    code = 3
    try:
        receipt.write_json(output / "association.json", context)
        link = gate.RouterLink.default(args.target)
        gate.check_link(link, job)
        gate.check_target(link, output)
        result = gate._fetch_result(link, context["original_run"], output, "")
        owned = gate._transport_completion_owner(link, context["original_run"], output, result, context["job_document"], context["pack"]["files"])
        if owned is None:
            raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: original complete result/owner/job not proven; no cleanup")
        owner, job_sha256 = owned
        findings = gate.router_findings(job, result)
        observed = gate.observe({"router": {"steps": result.get("steps", {})}})
        about = {"label": args.label, "run": context["original_run"], "head": context["head"]}
        receipt.write_json(output / "observed-results.json", gate.observed_results(observed, about))
        receipt.write_json(output / "failures.json", {**about, "failures": gate.failure_evidence(observed)})
        data.update(native_verdict="RED" if findings else "GREEN", strict_findings=findings, original_owner=owner, original_job_sha256=job_sha256)
        recovery_unchanged(context)
        receipt.write_json(output / "collection.json", data)
        captured, digest = archive_logs(output, frozen, args.label + "-CAPTURE", [args.recover_native])
        data.update(capture_archive=str(captured), capture_archive_sha256=digest)
        # This closed cleanup refuses an active/changed owner or changed job before any signal.
        removed = gate._clean(link, context["original_run"], output, expected_owner=owner, expected_job_sha256=job_sha256)
        data["remote_removed"] = removed
        if not removed:
            raise receipt.ReceiptRefusedError("NATIVE_RECOVERY: original owner active/changed or cleanup unproven; source retained")
        recovery_unchanged(context)
        data["status"] = "RECOVERED_NATIVE_DATA_ONLY"
        receipt.write_json(output / "collection.json", data)
        archive, digest = archive_logs(output, frozen, args.label, [args.recover_native])
        data.update(archive=str(archive), archive_sha256=digest)
        cleanup(frozen, (CANON / ".cache/integration/frozen").resolve(), Path(context["original_source"]).resolve(), context["before"])
        data["worktree_removed"] = True
        code = 0  # Collection/owned retirement succeeded; this is never a test verdict.
    except Exception as error:  # noqa: BLE001 -- Preserve original evidence and every uncertain resource.
        data.update(status="NATIVE_RECOVERY_UNPROVEN", error=f"{type(error).__name__}: {error}")
        (output / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        pending = sys.exception()
        if isinstance(pending, (KeyboardInterrupt, SystemExit)):
            code = 3
            data.update(
                status="NATIVE_RECOVERY_CANCELLED", cancellation=type(pending).__name__,
                cleanup_uncertain=not (data["remote_removed"] and data["worktree_removed"]),
            )
        data["exit"] = code
        try:
            receipt.write_json(output / "result.json", data)
        except BaseException as persistence_error:  # noqa: BLE001 -- The original cancellation/error remains primary.
            if pending is None:
                raise
            pending.add_note(f"recovery metadata persistence: {type(persistence_error).__name__}: {persistence_error}")
    print(json.dumps(data))
    return code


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
    if args.recover_native:
        return recover_native(args, source, output)
    if args.join_final_delta:
        current = receipt.ident(source)
        if current["status_porcelain"]:
            raise receipt.ReceiptRefusedError("FINAL_DELTA: join source is dirty")
        module = final_delta_module()
        composition = json.loads(module.Reader().path(args.join_final_delta).read_bytes())
        baseline = module.Reader().read(composition["baseline"])
        new = baseline["new_source"]
        if current["head"] != new["head"] or current["tree"] != new["tree"]:
            raise receipt.ReceiptRefusedError("FINAL_DELTA: join requires actual unchanged repaired source")
        try:
            normalized = module.validate_composition(args.join_final_delta, new["head"], new["tree"], new["base"], receipt_api=receipt)
        except module.DeltaRefused as error:
            raise receipt.ReceiptRefusedError(str(error)) from error
        output.mkdir(parents=True, exist_ok=False)
        receipt.write_json(output / "result.json", normalized)
        print(json.dumps(normalized))
        return 0
    if args.join_native_batch:
        data = json.loads((output / "result.json").read_text(encoding="utf-8"))
        current = receipt.ident(source)
        if (data.get("status") != "BATCH_PENDING_X86" or not data.get("worktree_removed") or data.get("identity") != "PROVEN_CLEAN_AND_UNCHANGED" or current["status_porcelain"] or current["head"] != data["head"] or current["tree"] != data["before"]["tree"] or hashlib.sha256(args.native_batch.read_bytes()).hexdigest() != data.get("native_batch_manifest_sha256")):
            raise receipt.ReceiptRefusedError("NATIVE_BATCH: join requires the original completed batch/manifest and unchanged source head")
        code = batch_join(data)
        data["exit"] = code
        receipt.write_json(output / "result.json", data)
        print(json.dumps(data))
        return code
    native_logs = canonical_native_logs(args.label) if args.native_case else None
    if native_logs is not None and any(
        receipt.present(path) for path in (
            native_logs,
            output,
            CANON / ".cache/integration/diagnostics" / args.label,
            CANON / ".cache/integration/run-logs" / f"{args.label}.zip",
            CANON / ".cache/integration/receipts" / f"{args.label}.json",
        )
    ):
        raise receipt.ReceiptRefusedError("LABEL_USED: preserve previous native case evidence")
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
    if args.final_delta:
        # Official impact selection must compare the repaired carrier to original RED.
        baseline = json.loads(final_delta_module().Reader().path(args.final_delta).read_bytes())
        base = baseline["old_source"]["head"]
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
    if native_logs is not None:
        data.update(
            native_case=args.native_case, qualification="NATIVE_CASE_ONLY",
            pytest_leg_accepted=False, phase_accepted=False,
        )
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
            if args.final_delta:
                code, can_remove = final_delta_leg(frozen, args, before, pre, base, output, data)
            elif args.native_batch:
                if not any(line.startswith("PREGATE GREEN ") for line in pre.stdout.splitlines()):
                    raise RuntimeError("missing official pre-gate GREEN marker")
                code, can_remove = native_batch(frozen, args, before, pre, base, output, data)
            elif native_logs is not None:
                if not any(line.startswith("PREGATE GREEN ") for line in pre.stdout.splitlines()):
                    raise RuntimeError("missing official pre-gate GREEN marker")
                code, can_remove = native_case(frozen, args, before, pre, base, output, native_logs, data)
            else:
                code, can_remove = focused_leg(frozen, args, before, pre, base, output, data)
        data["after"] = receipt.ident(frozen)
        clean = receipt.unchanged(before, data["after"]) and not data["after"]["status_porcelain"]
        data["identity"] = "PROVEN_CLEAN_AND_UNCHANGED" if clean else "IDENTITY_UNPROVEN"
        if not clean:
            data["status"], code, can_remove = "IDENTITY_UNPROVEN", 3, False
        receipt.write_json(output / "source.json", data)
    except receipt.ReceiptRefusedError as exc:
        data.update(status="REFUSED", error=str(exc))
        if not args.native_batch or not data.get("leg_launched"):
            data["leg_launched"] = False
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
        labels = [args.label + "-" + p["name"] for p in data.get("native_batch_plan", {}).get("parts", []) if receipt.present(frozen / ".cache/linux-gate" / (args.label + "-" + p["name"]) / "receipt.json")]
        if data.get("final_delta_tools"):
            labels.append(data["final_delta_tools"]["label"])
        native_run_dir = native_logs / data["native_run"] if native_logs is not None and "native_run" in data else None
        archive, digest = archive_logs(
            output, frozen, args.label, labels,
            native_logs=native_run_dir,
            native_summary_sha256=data.get("native_summary_sha256"),
            include_receipts=native_logs is None or data["leg_launched"] is True,
        )
        data.update(archive=str(archive), archive_sha256=digest)
        if created and can_remove:
            if native_run_dir is not None:
                retire_native_courier(native_run_dir)
                data["native_courier_retired"] = True
            cleanup(frozen, parent, source, before)
            data["worktree_removed"] = True
        else:
            data["worktree_removed"] = False
    except Exception as exc:  # noqa: BLE001 -- Any uncertainty preserves this worktree and the original error.
        (output / "preservation-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        data.update(worktree_removed=False, preservation_error=f"{type(exc).__name__}: {exc}")
        if args.native_batch:
            data["status"] = "BATCH_PRESERVATION_UNPROVEN"
        elif native_logs is not None:
            data["status"] = "NATIVE_CASE_PRESERVATION_UNPROVEN"
        code = 3
    data["exit"] = code
    receipt.write_json(output / "result.json", data)
    print(json.dumps(data))
    return code


def focused_leg(frozen: Path, args: argparse.Namespace, before: dict[str, Any], pre: subprocess.CompletedProcess[str], base: str, output: Path, data: dict[str, Any]) -> tuple[int, bool]:
    """Existing focused-leg flow, unchanged; batch is an explicit final-train alternative."""
    code, can_remove = 3, False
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
    return code, can_remove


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
