"""Supplemental root-native IMAGE kernel proof on an immutable archive; never an official gate.

Usage: python -I run_pinned_image_root.py ARCH LABEL
No image build/pull, host account change, router action, retry, or production acceptance.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import Any

BASE = Path(__file__).resolve().parent
EXPECTED_GATE_SHA256 = "a01f90bc9b835033b50db3c74d33c92b1b4328fad7a0983bac1c122fe34ecc24"
EXPECTED_SOURCE_PATHS = (
    "deploy/router/brain_spawn_helper.py",
    "tests/unit/deploy/test_brain_spawn_helper.py",
)
ROOT_COMMAND = (
    "import runpy,sys; sys.path[:0]=['/src','/src/src']; "
    "sys.argv=['test_brain_spawn_helper','--root-native']; "
    "runpy.run_module('tests.unit.deploy.test_brain_spawn_helper',run_name='__main__')"
)


class HarnessInfra(RuntimeError):
    """A fixed, explicit supplemental-harness prerequisite refusal."""


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def inventory(source: Path) -> dict[str, str]:
    """Every source file, except the ordinary gate's generated root .cache outputs."""
    result = {}
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if relative.parts[0] == ".cache":
            continue
        if path.is_symlink() or path.is_junction():
            raise HarnessInfra("source inventory contains a symlink or junction")
        if path.is_file():
            result[relative.as_posix()] = sha(path)
    return result


def load_gate(source: Path) -> ModuleType:
    """Load only the frozen archive's existing standalone gate; no product imports here."""
    sys.dont_write_bytecode = True
    name = "_pinned_image_root_linux_gate"
    spec = importlib.util.spec_from_file_location(name, source / "scripts/linux_gate.py")
    if spec is None or spec.loader is None:
        raise HarnessInfra("the pinned gate loader is unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    if module.ROOT.resolve() != source:
        raise HarnessInfra("the gate ROOT is not the immutable archive source")
    return module



def load_plan(archive: Path, manifest: dict[str, Any]) -> tuple[dict[str, Any], Path]:
    """Require ROOT's explicit frozen version/payload/witness binding; never infer by count."""
    path = archive / "image-root-plan.json"
    plan = json.loads(path.read_text(encoding="utf-8"))
    fields = {"schema", "head", "gate_sha256", "source_files", "expected_control_ids",
              "command_shape", "source_ready_sha256", "native_selection_sha256"}
    if not isinstance(plan, dict) or set(plan) != fields or plan["schema"] != "image-root-plan-v1":
        raise HarnessInfra("missing or malformed exact ROOT image-native plan")
    if plan["head"] != manifest["head"] or plan["gate_sha256"] != EXPECTED_GATE_SHA256:
        raise HarnessInfra("ROOT plan source/gate version differs from the archive")
    files = plan["source_files"]
    if not isinstance(files, dict) or set(files) != set(EXPECTED_SOURCE_PATHS):
        raise HarnessInfra("ROOT plan must name exactly the helper and its native test file")
    if any(manifest["files"].get(name) != digest for name, digest in files.items()):
        raise HarnessInfra("ROOT plan reviewed source pins differ from the archive")
    for key in ("source_ready_sha256", "native_selection_sha256"):
        if not isinstance(plan[key], str) or re.fullmatch(r"[0-9a-f]{64}", plan[key]) is None:
            raise HarnessInfra("ROOT plan source authority digest is absent or malformed")
    ids = plan["expected_control_ids"]
    if (not isinstance(ids, list) or not ids
            or any(not isinstance(item, str) or re.fullmatch(r"[A-Za-z0-9_-]{1,200}", item) is None
                   for item in ids)
            or len(ids) != len(set(ids))):
        raise HarnessInfra("ROOT plan requires exact unique named control IDs, not a dummy count")
    if plan["command_shape"] != ["PINNED_PYTHON", "-I", "-c", ROOT_COMMAND]:
        raise HarnessInfra("ROOT plan changes the reviewed same-file root-native entry")
    return plan, path


def witness(log: str, expected_ids: Sequence[str]) -> dict[str, Any]:
    matches = []
    for line in log.splitlines():
        if not line.startswith("{"):
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and value.get("status") == "ROOT_KERNEL_FIXTURE_PASS":
            matches.append(value)
    if len(matches) != 1:
        raise HarnessInfra("missing or duplicate root-native terminal witness")
    value = matches[0]
    if set(value) != {"status", "controls", "production_SF1_or_IMAGE_backend_accepted"}:
        raise HarnessInfra("the root-native witness schema differs")
    if value["production_SF1_or_IMAGE_backend_accepted"] is not False:
        raise HarnessInfra("the fixture incorrectly claims production acceptance")
    if value["controls"] != list(expected_ids):
        raise HarnessInfra("the root-native witness does not match every exact frozen control ID")
    return value


def main() -> int:
    if len(sys.argv) != 3:
        raise HarnessInfra("usage: run_pinned_image_root.py ARCH LABEL")
    archive = Path(sys.argv[1]).resolve(strict=True)
    label = sys.argv[2]
    if not archive.is_relative_to(BASE / "linux-archives"):
        raise HarnessInfra("archive must be under the existing canonical linux-archives")
    if len(label) > 100 or re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", label) is None:
        raise HarnessInfra("invalid fresh supplemental label")
    source = (archive / "source").resolve(strict=True)
    if source.parent != archive:
        raise HarnessInfra("source must be the archive's own direct source directory")
    manifest_path, zip_path = archive / "manifest.json", archive / "source.zip"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pins = manifest["files"]
    if not isinstance(manifest.get("head"), str) or re.fullmatch(r"[0-9a-f]{40}", manifest["head"]) is None:
        raise HarnessInfra("archive source head is malformed")
    if not isinstance(pins, dict) or not pins:
        raise HarnessInfra("archive manifest has no exact source inventory")
    for name, digest in pins.items():
        if (not isinstance(name, str) or not isinstance(digest, str)
                or re.fullmatch(r"[0-9a-f]{64}", digest) is None
                or PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts
                or PurePosixPath(name).as_posix() != name):
            raise HarnessInfra("invalid archive manifest entry")
    if pins.get("scripts/linux_gate.py") != EXPECTED_GATE_SHA256:
        raise HarnessInfra("archive gate differs from the reviewed unchanged gate API")
    plan, plan_path = load_plan(archive, manifest)
    plan_sha = sha(plan_path)
    initial = inventory(source)
    if initial != pins:
        raise HarnessInfra("immutable source inventory differs before the run")
    out = archive / label
    out.mkdir(exist_ok=False)
    manifest_sha, zip_sha = sha(manifest_path), sha(zip_path)
    write_json(out / "source-before.json", initial)
    (out / "plan.json").write_bytes(plan_path.read_bytes())
    result: dict[str, Any] = {
        "kind": "SUPPLEMENTAL_IMAGE_ROOT_NATIVE_COMPONENT_PROOF",
        "head": manifest["head"], "label": label, "pins": len(pins),
        "manifest_sha256": manifest_sha, "archive_sha256": zip_sha, "plan_sha256": plan_sha,
        "harness_sha256": sha(Path(__file__)), "status": "INFRA",
        "official_gate": False, "full_IMAGE_or_SF1_or_Phase6_accepted": False,
        "autoretry": False, "reported_control_count": 0,
    }
    exit_code = 3
    try:
        gate = load_gate(source)
        tag, key = gate.runner_tag("amd64")
        image_id = gate._image_id(tag)
        if re.fullmatch(r"sha256:[0-9a-f]{64}", image_id) is None:
            raise HarnessInfra("the exact existing locked runner image is unavailable; no build/pull")
        command = gate.inner_command(
            "run", rest=(gate.VENV_PYTHON, "-I", "-c", ROOT_COMMAND)
        )
        spec = gate.ContainerSpec(
            image=image_id, command=command, user="0:0", network=False,
            mounts=(gate.source_mount(source), gate.Mount(target=gate.SCRATCH)),
            labels=gate._labels(label, "image-root-native-supplement"),
        )
        selection = {
            "head": manifest["head"], "manifest_sha256": manifest_sha,
            "expected_source_files": plan["source_files"],
            "expected_controls": plan["expected_control_ids"], "plan_sha256": plan_sha,
            "image_tag": tag, "image_key": key, "immutable_image_id": image_id,
            "base_digest": gate.BASE_DIGESTS["amd64"], "gate_sha256": pins["scripts/linux_gate.py"],
            "command": command, "container_user": "0:0", "network": "none",
            "memory": gate.MEMORY_LIMIT, "slots": gate.SLOT_COUNT,
            "timeout_s": gate.PYTEST_TIMEOUT_S,
            "create_args_shape": gate.create_args(spec, "SLOT_ASSIGNED_BY_UNCHANGED_GATE"),
            "inner_snapshot_and_offline_install": gate.INSTALL_COMMAND,
            "environment": gate.TOOLS_ENVIRONMENT,
            "root_fixture": "/run/brain-image-fixture-*; native root ancestor/tool preflight mandatory",
            "ordinary_gate_default_UID1000_unchanged": True,
            "no_system_install_build_pull_router_host_accounts_or_provider_calls": True,
            "autoretry": False,
        }
        write_json(out / "selection.json", selection)
        print(json.dumps({"started": label, "head": manifest["head"], "pins": len(pins),
                          "image_id": image_id, "output": str(out)}), flush=True)
        outcome = gate.run_container(spec, out / "run.log", gate.PYTEST_TIMEOUT_S, echo=True)
        result.update({"container_name": outcome.name, "container_exit": outcome.exit_code,
                       "timed_out": outcome.timed_out, "inner_result": outcome.result,
                       "image_tag": tag, "image_key": key, "immutable_image_id": image_id})
        problems = gate._infra_problems({"image-root-native-supplement": outcome})
        log = (out / "run.log").read_text(encoding="utf-8", errors="strict")
        if problems or "ROOT_NATIVE_INFRA:" in log:
            result["infra_findings"] = problems or ["native root fixture prerequisite unavailable"]
        else:
            inner = outcome.result or {}
            steps = inner.get("steps", {})
            if set(steps) != {"snapshot", "install", "run"}:
                raise HarnessInfra("inner did not run exactly snapshot/offline-install/root command")
            if steps["snapshot"].get("exit") != 0 or steps["install"].get("exit") != 0:
                raise HarnessInfra("inner snapshot or offline editable install failed")
            if steps["run"].get("exit") != 0 or outcome.exit_code != 0:
                result["status"] = "RED_ROOT_NATIVE_FIXTURE"
                exit_code = 1
            else:
                observed = witness(log, plan["expected_control_ids"])
                write_json(out / "native-witness.json", observed)
                result.update({"status": "SUPPLEMENTAL_ROOT_NATIVE_PASS",
                               "reported_control_count": len(observed["controls"]),
                               "native_witness_sha256": sha(out / "native-witness.json")})
                exit_code = 0
    except Exception as error:
        result["status"] = "INFRA"
        result["reported_control_count"] = 0
        exit_code = 3
        result["exception_type"] = type(error).__name__
        result["infra_findings"] = [str(error)] if isinstance(error, HarnessInfra) else [
            "supplemental launcher preparation/execution failed; see raw log if present"
        ]
    finally:
        try:
            final = inventory(source)
            write_json(out / "source-after.json", final)
            same = (final == initial == pins and sha(manifest_path) == manifest_sha
                    and sha(zip_path) == zip_sha)
            result["source_after_sha256"] = sha(out / "source-after.json")
            result["all_manifest_files_verified_before_after"] = same
            plan_same = sha(plan_path) == plan_sha
        except Exception as error:
            same = False
            plan_same = False
            result["source_verification_exception_type"] = type(error).__name__
            result["all_manifest_files_verified_before_after"] = False
        result.update({"source_unchanged": same, "plan_unchanged": plan_same,
                       "source_before_sha256": sha(out / "source-before.json")})
        if (out / "run.log").exists():
            result["log_sha256"] = sha(out / "run.log")
        if not same or not plan_same:
            result["status"] = "INFRA_SOURCE_OR_PLAN_CHANGED"
            result["reported_control_count"] = 0
            exit_code = 3
        result["exit"] = exit_code
        write_json(out / "result.json", result)
        print(json.dumps(result, sort_keys=True), flush=True)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
