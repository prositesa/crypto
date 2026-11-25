# ruff: noqa: INP001, T201 -- CACHE workflow; only the original receipt/Gate performs the fixed native job.
"""Root-callable courier for the existing closed case; the CLI only prints HOLD.

Root supplies its actual readiness and original-result verifiers after current
context review and component x86 evidence exist. These callbacks do not grant product
authority. There is deliberately no execute command or native result policy here.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

CANON = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
HEAD = "4aecf462bc1aef844a47586f43a1084f41abb5dc"
AREA = (
    CANON / ".cache/integration/p6-default-native-control-01a20b61/v9-current-hardlink-preparation"
)
PAYLOAD_MAP = AREA / "PAYLOAD-REFERENCE-CURRENT.json"
CASE = "core-trade-portal"
TARGET = "test"

ReadyVerifier = Callable[[Path, Mapping[str, Any]], None]
TerminalVerifier = Callable[[Path, Mapping[str, Any], Mapping[str, Any], Mapping[str, Any]], None]
LoadObserver = Callable[[str, Path], object]
TimingProjection = Callable[[Mapping[str, object]], object]


def fixed_arguments(label: str) -> list[str]:
    """No pytest/rest arguments, extra case, target, duration or environment API."""
    return [
        "router-pytest",
        "--leg",
        "B",
        "--target",
        TARGET,
        "--label",
        label,
        "--root-control",
        CASE,
    ]


def plan() -> dict[str, object]:
    return {
        "state": "HOLD",
        "mode": "PLAN_ONLY_NOT_EXECUTED",
        "head": HEAD,
        "source": str(SOURCE),
        "case": CASE,
        "target": TARGET,
        "target_ip": "172.31.0.3",
        "same_original_outer_seconds": 180,
        "argv": fixed_arguments("<fresh Root-coordinated label>"),
        "payload_reference": str(PAYLOAD_MAP),
        "payload_count": 30,
        "receipt_scope": "DIAGNOSTIC_NOT_QUALIFYING",
        "required_Root_bindings": [
            "actual scoped review, bounded preGate and current component x86 evidence",
            "current source closure, original payload pins and actual Git build-input proof",
            "original current Gate result codec and terminal/cleanup verifier",
            "existing RouterLink/centralClock load observer at the before/after read",
        ],
        "production_budgets": None,
        "installed_image_default_or_phase_acceptance": False,
        "native_jobs_started": 0,
    }


def _write(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise TypeError(f"Expected original JSON object: {path}")
    return value


def _one_summary(frozen: Path, label: str) -> Path:
    # router_role_main uses _root_role_cache(): the Git-common canonical cache.
    del frozen
    paths = list((CANON / ".cache/linux-gate" / label).glob("run-*/summary.json"))
    if len(paths) != 1:
        raise RuntimeError("One actual original Gate summary is required; retain the freeze")
    return paths[0]


def _copy_native_records(q: Any, native_root: Path, output: Path) -> None:  # noqa: ANN401 -- Original qualifier module.
    """Copy only the original producer's finite metadata/log names, never payloads."""
    allowed = {
        "summary.json",
        "result.json",
        "source-guard.json",
        "creation.json",
        "namespace-census.json",
        "precondition-census.json",
        "root-role.log",
        "root-role-cleanup.log",
    }
    files = q.collected_logs(native_root, "native-raw")
    producer_leaf_depth = 2  # label/run-*/one original producer metadata or log.
    for name, source in files.items():
        relative = source.relative_to(native_root)
        if len(relative.parts) != producer_leaf_depth or not relative.parts[0].startswith("run-"):
            continue
        if relative.name not in allowed:
            continue
        raw = source.read_bytes()
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as stream:
            stream.write(raw)
        if destination.read_bytes() != raw or source.read_bytes() != raw:
            raise RuntimeError("Original native metadata/log changed during owned copy")


def run(  # noqa: C901, PLR0912, PLR0915 -- One original receipt/archive/owned-freeze lifetime, not a second native runner.
    q: Any,  # noqa: ANN401 -- Root passes the existing shared qualify module.
    label: str,
    *,
    verify_ready: ReadyVerifier,
    verify_terminal: TerminalVerifier,
    observe_load: LoadObserver,
    project_timing: TimingProjection,
) -> dict[str, object]:
    """Root only: perform one fixed original native job after actual prerequisites.

    verify_terminal reads the ORIGINAL component schema/codec: namespace_removed,
    source-guard and pack.role_inputs. It must not use ordinary pytest's router
    removed/label/head schema or normalize an INFRA/partial result into terminal.
    Errors preserve the original primary plus secondary notes, lock and freeze.
    """
    if HEAD == "UNBOUND":
        raise RuntimeError("V9_FUTURE_CARRIER_UNBOUND_HOLD_BEFORE_ANY_EFFECT")
    hold = _json(AREA / "PREPARATION-HOLD.json")
    if hold["actual_retirement_result_supplied"] is not True:
        raise RuntimeError("V9_TARGET_CUSTODY_HELD_BEFORE_ANY_EFFECT")
    if not all(
        callable(bound) for bound in (verify_ready, verify_terminal, observe_load, project_timing)
    ):
        raise TypeError("Root must bind every original verifier/observer before effects")
    q.receipt.valid_label(label)
    before = q.receipt.ident(SOURCE)
    if before["head"] != HEAD or before["status_porcelain"]:
        raise RuntimeError("Pinned source must be exact and clean before Root binding")
    verify_ready(SOURCE, before)
    parent = CANON / ".cache/integration/frozen"
    frozen = parent / label
    common = Path(
        q.receipt.git(
            SOURCE, "rev-parse", "--path-format=absolute", "--git-common-dir"
        ).stdout.strip()
    ).resolve()
    if common != (CANON / ".git").resolve():
        raise RuntimeError("Original canonical native cache owner differs")
    native_root = common.parent / ".cache/linux-gate" / label
    output = AREA / "runs" / label
    if q.receipt.present(frozen) or q.receipt.present(output) or q.receipt.present(native_root):
        raise RuntimeError("Preserve the existing frozen/evidence paths; use a fresh label")
    output.mkdir(parents=True)
    data: dict[str, object] = {
        **plan(),
        "label": label,
        "frozen": str(frozen),
        "original_native_label_root": str(native_root),
        "source_before": before,
        "state": "ROOT_BOUND_BEFORE_NATIVE",
        "mode": "ORIGINAL_NATIVE_COMPONENT_RECEIPT",
    }
    primary: BaseException | None = None
    created = launched = removable = False
    frozen_before: dict[str, Any] | None = None
    try:
        data["load_before_at_read"] = observe_load("before", output)
        parent.mkdir(parents=True, exist_ok=True)
        q.receipt.git(CANON, "worktree", "add", "--detach", str(frozen), HEAD)
        created = True
        frozen_before = q.receipt.ident(frozen)
        if (
            not frozen_before["detached"]
            or frozen_before["status_porcelain"]
            or frozen_before["head"] != HEAD
        ):
            raise RuntimeError("Actual clean detached boundary refused")  # noqa: TRY301 -- Common preservation path retains the actual freeze.
        # This existing path is explicitly non-qualifying: command_leg refuses
        # --root-control for ordinary qualifying pytest. No scope bypass is added.
        launched = True  # Possible launch from here; an exception retains custody.
        data["native_jobs_started"] = "POSSIBLE_UNTIL_ORIGINAL_RECEIPT"
        code, receipt = q.receipt.run_receipted(
            frozen,
            label,
            fixed_arguments(label),
            diagnostic=True,
            expected=frozen_before,
        )
        data.update(
            receipt=receipt,
            receipt_return=code,
            state="ORIGINAL_RECEIPT_RETURNED",
            native_jobs_started=1,
        )
        if code or receipt.get("exit") != 0:
            raise RuntimeError(  # noqa: TRY301 -- Preserve actual receipt failure before later result I/O.
                "Original receipt/Gate failed; preserve original raw receipt and stdout"
            )
        path = _one_summary(frozen, label)
        summary = _json(path)
        guard = _json(path.parent / "source-guard.json")
        # No copied findings implementation or invented acceptance fields.
        verify_terminal(frozen, receipt, summary, guard)
        data["original_summary_path"] = str(path)
        data["original_verdict"] = summary.get("verdict")
        data["original_qualification"] = summary.get("qualification")
        data["timing_observations_only"] = project_timing(summary)
        current = q.receipt.ident(frozen)
        data["frozen_after"] = current
        if not q.receipt.unchanged(frozen_before, current) or current["status_porcelain"]:
            raise RuntimeError("Frozen source identity changed; retain all evidence")  # noqa: TRY301 -- Common preservation path retains the actual freeze.
        removable = True
        data["state"] = "ORIGINAL_TERMINAL_RESULT_RECORDED"
    except BaseException as error:  # noqa: BLE001 -- Preserve actual interruptions, primary and owned cleanup debt.
        primary = error
        data.update(
            state="HOLD_RETAIN_OWNED_FREEZE", error_type=type(error).__name__, error=str(error)
        )
    finally:
        if launched:
            try:
                data["load_after_at_read"] = observe_load("after", output)
            except BaseException as error:  # noqa: BLE001 -- Observation failure cannot mask native primary.
                removable = False
                data["load_after_error"] = f"{type(error).__name__}: {error}"
                if primary is None:
                    primary = error
                else:
                    primary.add_note(
                        f"Post-native load observation: {type(error).__name__}: {error}"
                    )
        try:
            _copy_native_records(q, native_root, output)
        except BaseException as error:  # noqa: BLE001 -- Native/receipt primary remains first.
            removable = False
            data["native_raw_copy_error"] = f"{type(error).__name__}: {error}"
            if primary is None:
                primary = error
            else:
                primary.add_note(f"Native raw metadata copy: {type(error).__name__}: {error}")
        try:
            _write(output / "operation.json", data)
            archive, digest = q.archive_logs(output, frozen, label)
            _write(output / "archive.json", {"archive": str(archive), "sha256": digest})
            data.update(archive=str(archive), archive_sha256=digest)
            if created and removable and frozen_before is not None:
                # Reuse official clean/identity/marker/nested guard and cleanup.
                q.cleanup(frozen, parent, SOURCE, frozen_before)
                data["owned_frozen_removed"] = True
            else:
                data["owned_frozen_removed"] = False
        except BaseException as error:  # noqa: BLE001 -- Preserve archive/cleanup failures and the native primary independently.
            data.update(
                owned_frozen_removed=False, preservation_error=f"{type(error).__name__}: {error}"
            )
            if primary is None:
                primary = error
            else:
                primary.add_note(f"Archive/cleanup: {type(error).__name__}: {error}")
        try:
            _write(output / "terminal.json", data)
        except BaseException as error:  # noqa: BLE001 -- Evidence write cannot replace a native/cleanup primary.
            if primary is None:
                primary = error
            else:
                primary.add_note(f"Terminal record: {type(error).__name__}: {error}")
    if primary is not None:
        raise primary
    return data


if __name__ == "__main__":
    # A reviewed Root coordinator must call run with actual bindings. This CLI
    # cannot launch a native job, even if an --execute argument is supplied.
    import argparse

    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(plan(), indent=2))
