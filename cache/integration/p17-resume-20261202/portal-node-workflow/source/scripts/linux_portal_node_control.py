"""CANDIDATE ONLY: one offline development Node component; no browser/native/phase credit.

The official qualifier owns the frozen source and receipt lock. The original Gate owns
the image parent, artifact fd custody and Docker slot. Existing run_owned/DescendantOwner
own each actual Linux subprocess/session. This module exposes no command selector.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Reuse the original fixed Gate custody/session/summary primitives.
import hashlib
import json
import os
import platform
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Final

CASE: Final = "portal-v2-contracts"
QUALIFICATION: Final = "PORTAL_V2_NODE_CONTRACTS_ONLY"
PROFILE: Final = "deps/profiles/portal-v2-node-amd64.json"
DOCKERFILE: Final = "scripts/linux-portal-node-runner.Dockerfile"
CONTROL: Final = "scripts/linux_portal_node_control.py"
GATE_COMMAND: Final = "portal-node-contracts"
SOURCE: Final = Path("/src")
WORK: Final = Path("/work")
IMAGE_INPUTS: Final = Path("/opt/portal-node-inputs")
NODE: Final = "/opt/portal-node/node-v26.5.1-linux-x64/bin/node"
NPM: Final = "/opt/portal-node/node-v26.5.1-linux-x64/lib/node_modules/npm/bin/npm-cli.js"
MARKER: Final = "LINUX-GATE-RESULT "
MAX_CAPTURE: Final = 4 * 1024 * 1024
ELF_HEADER_BYTES: Final = 64
ELF_X86_64: Final = 62
NPM_COUNT: Final = 12
UNTRUSTED_TESTS: Final = 95
CONTAINER_UID: Final = 1000
OUTPUT_LIMIT_EXIT: Final = 73
PUBLIC_CACHE_ROOTS: Final = {
    "node": "integration/p17-resume-20261202/public-artifacts/node",
    "npm": "integration/p17-resume-20261202/portal-v2-workflow/public-artifacts/npm",
    "licenses": "integration/p17-resume-20261202/portal-node-workflow/public-artifacts/licenses",
}
SOURCE_EXTRAS: Final = {
    "src/trader_dash/portal_bundle.py",
    "tests/support/journal_wait.py",
    "tests/support/owned_subprocess.py",
    "tests/__init__.py",
    "tests/support/__init__.py",
}
FRONTEND_ROOT_INPUTS: Final = {
    ".gitattributes",
    ".npmrc",
    "package.json",
    "package-lock.json",
    "build.mjs",
    "tsconfig.json",
    "index.html",
    "font-sources.json",
    "header-contract.json",
}
TEST_FILES: Final = ("tests/contracts.test.mjs", "tests/untrusted_text.test.mjs")
STEPS: Final = (
    "node-version",
    "npm-version",
    "cache-add",
    "npm-ci",
    "typecheck",
    "build",
    "build-checks",
    "contracts",
    "untrusted-text",
)
SCRIPTS: Final = {
    "typecheck": "tsc --noEmit",
    "build": "node build.mjs",
    "build:checks": "node tests/build.mjs",
    "test": "node --test tests/contracts.test.mjs tests/untrusted_text.test.mjs",
}
ENVIRONMENT: Final = {
    "HOME": "/scratch/portal-node-home",
    "npm_config_userconfig": "/dev/null",
    "npm_config_globalconfig": "/dev/null",
    "npm_config_cache": "/scratch/npm-cache",
    "npm_config_ignore_scripts": "true",
    "npm_config_audit": "false",
    "npm_config_fund": "false",
    "npm_config_update_notifier": "false",
    "npm_config_offline": "true",
}

# Only fixed argv below reach this bounded relay; it has no public CLI/caller command API.
# The outer real owned session holds its unreaped leader and cleans actual descendants.
RELAY: Final = """import subprocess,sys
limit=4*1024*1024
total=0
with subprocess.Popen(
    sys.argv[1:],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT
) as child:
    while True:
        data=child.stdout.read(65536)
        if not data: break
        remaining=limit-total
        sys.stdout.buffer.write(data[:max(0,remaining)])
        sys.stdout.buffer.flush()
        total+=len(data)
        if total>limit:
            child.kill()
            child.wait()
            print('\\nPORTAL_NODE_OUTPUT_LIMIT',flush=True)
            raise SystemExit(73)
    raise SystemExit(child.wait())
"""
compile(RELAY, "portal-node-bounded-relay", "exec")


class NodeInfraError(RuntimeError):
    """Unavailable/changed input, tool, report or retirement; never a component pass."""


def need(condition: object, reason: str) -> None:
    if not condition:
        raise NodeInfraError(reason)


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in items:
        need(key not in result, "DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def read_json(body: bytes) -> dict[str, Any]:
    value = json.loads(body, object_pairs_hook=pairs)
    need(type(value) is dict, "OBJECT_REQUIRED")
    return value


def elf(body: bytes) -> None:
    need(len(body) >= ELF_HEADER_BYTES and body[:6] == b"\x7fELF\x02\x01", "ELF64_LE_REQUIRED")
    need(struct.unpack_from("<H", body, 18)[0] == ELF_X86_64, "X86_64_ELF_REQUIRED")


def source_inputs(root: Path, profile: dict[str, Any]) -> dict[str, str]:
    found: dict[str, str] = {}
    for name, expected in profile["source_inputs_sha256"].items():
        frontend = name.removeprefix("frontend/portal/")
        public_frontend = name.startswith("frontend/portal/") and (
            frontend in FRONTEND_ROOT_INPUTS
            or (
                frontend.split("/", 1)[0] in {"src", "public", "dist", "tests"}
                and all(
                    not part.startswith(".") and part != "node_modules"
                    for part in frontend.split("/")
                )
            )
        )
        need(name in SOURCE_EXTRAS or public_frontend, "NON_PUBLIC_SOURCE_INPUT_REFUSED")
        need(
            isinstance(name, str)
            and not name.startswith("/")
            and ".." not in name.split("/")
            and "\\" not in name,
            "SOURCE_PATH_REFUSED",
        )
        path = root / name
        need(
            not path.is_symlink()
            and not path.is_junction()
            and path.resolve().is_relative_to(root.resolve()),
            "SOURCE_LINK_REFUSED",
        )
        body = path.read_bytes()
        need(digest(body) == expected, "FROZEN_INPUT_CHANGED:" + name)
        found[name] = expected
    need(
        "frontend/portal/tests/entry.ts" in found and "tests/support/owned_subprocess.py" in found,
        "INCOMPLETE_NODE_SOURCE_CLOSURE",
    )
    return found


def profile_at(root: Path) -> tuple[bytes, dict[str, Any], bytes]:
    body = (root / PROFILE).read_bytes()
    profile = read_json(body)
    dockerfile = (root / DOCKERFILE).read_bytes()
    need(
        profile["schema"] == "trader.linux-gate.portal-v2-node-amd64.v1"
        and profile["platform"] == "linux/amd64",
        "NODE_PROFILE_REFUSED",
    )
    need(
        profile["closed_case"]["name"] == CASE and profile["container_user"] == "1000:1000",
        "NODE_CASE_REFUSED",
    )
    need(
        profile["expected_scripts"] == SCRIPTS
        and profile["dockerfile"]["sha256"] == digest(dockerfile),
        "NODE_SOURCE_CONTRACT_CHANGED",
    )
    need(profile["bindings"] == {"NODE": NODE, "NPM_CLI": NPM}, "NODE_BINARY_PATH_REFUSED")
    need(profile["environment"] == ENVIRONMENT, "NODE_ENVIRONMENT_REFUSED")
    need(
        len(profile["npm"]) == NPM_COUNT
        and len({r["package"] for r in profile["npm"]}) == NPM_COUNT,
        "NPM_CLOSURE_REFUSED",
    )
    source_inputs(root, profile)
    return body, profile, dockerfile


def commands(profile: dict[str, Any]) -> dict[str, tuple[str, ...]]:
    archives = tuple(str(IMAGE_INPUTS / "npm" / row["filename"]) for row in profile["npm"])
    return {
        "node-version": (NODE, "--version"),
        "npm-version": (NODE, NPM, "--version"),
        "cache-add": (NODE, NPM, "cache", "add", "--offline", "--ignore-scripts", *archives),
        "npm-ci": (
            NODE,
            NPM,
            "ci",
            "--offline",
            "--ignore-scripts",
            "--include=optional",
            "--no-audit",
            "--no-fund",
        ),
        "typecheck": (NODE, NPM, "run", "typecheck"),
        "build": (NODE, NPM, "run", "build"),
        "build-checks": (NODE, NPM, "run", "build:checks"),
        "contracts": (NODE, "--test", "--test-reporter=tap", TEST_FILES[0]),
        "untrusted-text": (NODE, "--test", "--test-reporter=tap", TEST_FILES[1]),
    }


def tap(output: str, code: int) -> dict[str, int]:
    names = ("tests", "suites", "pass", "fail", "cancelled", "skipped", "todo")
    result = {}
    for name in names:
        rows = re.findall(r"^# " + name + r" ([0-9]+)$", output, flags=re.MULTILINE)
        need(len(rows) == 1, "TAP_MISSING_OR_DUPLICATE_COUNT:" + name)
        result[name] = int(rows[0])
    plans = re.findall(r"^1\.\.([0-9]+)$", output, flags=re.MULTILINE)
    need(
        len(plans) == 1 and int(plans[0]) == result["tests"] and result["tests"] > 0,
        "TAP_PLAN_REFUSED",
    )
    need(
        result["tests"] == sum(result[k] for k in ("pass", "fail", "cancelled", "skipped", "todo")),
        "TAP_COUNTS_DISAGREE",
    )
    need(
        result["cancelled"] == result["skipped"] == result["todo"] == 0, "TAP_INCOMPLETE_EXECUTION"
    )
    need(
        (code == 0 and result["fail"] == 0) or (code == 1 and result["fail"] > 0),
        "TAP_EXIT_DISAGREES",
    )
    return result


def terminal(summary: dict[str, Any], profile: dict[str, Any]) -> bool:
    """Independent receipt/controller judge; missing proof remains UNKNOWN/INFRA."""
    try:
        need(summary["machine"] == "x86_64" and summary["case"] == CASE, "TERMINAL_CASE_DIFFERS")
        need(
            summary["sessions_closed"] is True
            and summary["container_removed"] is True
            and summary["auto_remove_requested"] is True
            and summary["timed_out"] is False,
            "RETIREMENT_UNPROVEN",
        )
        need(
            summary["source_inputs_sha256"] == profile["source_inputs_sha256"],
            "TERMINAL_SOURCE_DIFFERS",
        )
        need(
            tuple(summary["steps"]) == STEPS and summary["rebuilt"]["exact_bytes"] is True,
            "FIXED_STEPS_OR_BUILD_UNPROVEN",
        )
        for name, argv in commands(profile).items():
            row = summary["steps"][name]
            need(
                row["argv"] == list(argv) and type(row["exit"]) is int and row["exit"] in (0, 1),
                "FIXED_ARGV_OR_EXIT_DIFFERS",
            )
            need(
                type(row["output_bytes"]) is int
                and 0 <= row["output_bytes"] <= MAX_CAPTURE
                and re.fullmatch(r"[0-9a-f]{64}", row["output_sha256"]) is not None,
                "CAPTURE_UNPROVEN",
            )
            if name in {"contracts", "untrusted-text"}:
                counts = row["tap"]
                need(
                    set(counts)
                    == {"tests", "suites", "pass", "fail", "cancelled", "skipped", "todo"}
                    and all(type(n) is int and n >= 0 for n in counts.values()),
                    "TAP_SCHEMA_REFUSED",
                )
                need(
                    counts["tests"] > 0
                    and counts["cancelled"] == counts["skipped"] == counts["todo"] == 0
                    and counts["tests"] == counts["pass"] + counts["fail"],
                    "TAP_COUNTS_REFUSED",
                )
                need((row["exit"] == 0) == (counts["fail"] == 0), "TAP_EXIT_DIFFERS")
                if name == "untrusted-text":
                    need(counts["tests"] == UNTRUSTED_TESTS, "SOURCE95_INCOMPLETE")
        need(
            summary["rebuilt"]["manifest_sha256"]
            == profile["source_inputs_sha256"]["frontend/portal/dist/assets.manifest.json"]
            and summary["rebuilt"]["catalog_sha256"]
            == profile["source_inputs_sha256"]["src/trader_dash/portal_bundle.py"],
            "REBUILT_PIN_DIFFERS",
        )
        need(
            summary["container_exit"]
            == (1 if any(row["exit"] for row in summary["steps"].values()) else 0),
            "CONTAINER_EXIT_DIFFERS",
        )
    except (NodeInfraError, KeyError, TypeError, ValueError, AttributeError):
        return False
    return True


def installed(profile: dict[str, Any], frontend: Path) -> None:
    lock = read_json((frontend / "package-lock.json").read_bytes())
    names = {row["package"] for row in profile["npm"]}
    actual = set()
    for item in (frontend / "node_modules").glob("*/package.json"):
        actual.add(read_json(item.read_bytes())["name"])
    for item in (frontend / "node_modules").glob("@*/*/package.json"):
        actual.add(read_json(item.read_bytes())["name"])
    need(actual == names, "INSTALLED_PACKAGE_SET_DIFFERS")
    for row in profile["npm"]:
        package = frontend / "node_modules" / row["package"]
        metadata = read_json((package / "package.json").read_bytes())
        pin = lock["packages"]["node_modules/" + row["package"]]
        need(
            metadata["name"] == row["package"]
            and metadata["version"] == row["version"] == pin["version"]
            and row["integrity"] == pin["integrity"],
            "INSTALLED_VERSION_OR_LOCK_DIFFERS",
        )
        for binary in row.get("native_binaries", []):
            relative = binary["member"].removeprefix("package/")
            body = (package / relative).read_bytes()
            need(
                len(body) == binary["bytes"] and digest(body) == binary["sha256"],
                "INSTALLED_NATIVE_BINARY_DIFFERS",
            )
            elf(body)
    need(
        (frontend / "node_modules/.bin/tsc").resolve()
        == (frontend / "node_modules/typescript/bin/tsc").resolve(),
        "TYPECHECK_BINARY_BINDING_DIFFERS",
    )


def compare_build(profile: dict[str, Any]) -> dict[str, Any]:
    names = [
        name
        for name in profile["source_inputs_sha256"]
        if name.startswith("frontend/portal/dist/") or name == "src/trader_dash/portal_bundle.py"
    ]
    for name in names:
        need(
            (WORK / name).read_bytes() == (SOURCE / name).read_bytes(),
            "REBUILT_RELEASE_DIFFERS:" + name,
        )
    declared = {
        name.removeprefix("frontend/portal/dist/")
        for name in names
        if name.startswith("frontend/portal/dist/")
    }
    actual = {
        p.relative_to(WORK / "frontend/portal/dist").as_posix()
        for p in (WORK / "frontend/portal/dist").rglob("*")
        if p.is_file()
    }
    need(actual == declared, "REBUILT_PAYLOAD_SET_DIFFERS")
    return {
        "manifest_sha256": digest(
            (WORK / "frontend/portal/dist/assets.manifest.json").read_bytes()
        ),
        "catalog_sha256": digest((WORK / "src/trader_dash/portal_bundle.py").read_bytes()),
        "dist_files": len(actual),
        "exact_bytes": True,
    }


def inner() -> int:  # noqa: C901, PLR0912, PLR0915 -- One finite real session owner lifetime.
    need(
        sys.platform == "linux" and platform.machine() == "x86_64" and os.getuid() == CONTAINER_UID,
        "LINUX_X86_UID1000_REQUIRED",
    )
    body, profile, _dockerfile = profile_at(SOURCE)
    need((IMAGE_INPUTS / "profile.json").read_bytes() == body, "IMAGE_PROFILE_DIFFERS")
    binary = Path(NODE).read_bytes()
    need(digest(binary) == profile["node"]["node_sha256"], "NODE_BINARY_DIFFERS")
    elf(binary)
    source = source_inputs(SOURCE, profile)
    for name in source:
        destination = WORK / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as target:
            target.write((SOURCE / name).read_bytes())
    frontend = WORK / "frontend/portal"
    package = read_json((frontend / "package.json").read_bytes())
    need(
        package["scripts"] == SCRIPTS
        and package["engines"] == {"node": "26.5.1", "npm": "11.17.0"},
        "PACKAGE_COMMANDS_DIFFERS",
    )
    for path in (Path("/scratch/portal-node-home"), Path("/scratch/npm-cache")):
        path.mkdir(mode=0o700)
    environment = {
        "PATH": str(Path(NODE).parent) + ":/usr/local/bin:/usr/bin:/bin",
        "HOME": "/scratch/portal-node-home",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "CI": "1",
        **profile["environment"],
    }
    sys.path.insert(0, str(SOURCE))
    from tests.support.owned_subprocess import (  # noqa: PLC0415 -- Verified original Linux owner.
        WAIT_S,
        DescendantOwner,
        run_owned,
    )

    owner = DescendantOwner()
    report: dict[str, Any] = {
        "case": CASE,
        "qualification": "UNQUALIFIED",
        "machine": platform.machine(),
        "profile_sha256": digest(body),
        "source_inputs_sha256": source,
        "steps": {},
        "sessions_closed": False,
        "rebuilt": None,
    }
    code = 3
    try:
        for name, argv in commands(profile).items():
            done = run_owned(
                [sys.executable, "-I", "-c", RELAY, *argv],
                cwd=frontend,
                env=environment,
                timeout_s=WAIT_S,
                encoding="latin-1",  # Preserve captured bytes, including an overflow cut in UTF-8.
                owner=owner,
            )
            raw = (done.stdout + done.stderr).encode("latin-1")
            print("===== " + name, flush=True)
            sys.stdout.buffer.write(raw)
            sys.stdout.buffer.flush()
            print(flush=True)
            step: dict[str, Any] = {
                "argv": list(argv),
                "exit": done.returncode,
                "output_sha256": digest(raw),
                "output_bytes": len(raw),
                "tail": raw[-8192:].decode("utf-8", errors="replace"),
            }
            report["steps"][name] = step
            need(
                done.returncode != OUTPUT_LIMIT_EXIT and len(raw) <= MAX_CAPTURE,
                "OUTPUT_CAPTURE_LIMIT",
            )
            output = raw.decode("utf-8")
            if name == "node-version":
                need(
                    done.returncode == 0 and output.strip() == "v26.5.1",
                    "ACTUAL_NODE_VERSION_DIFFERS",
                )
            elif name == "npm-version":
                need(
                    done.returncode == 0 and output.strip() == "11.17.0",
                    "ACTUAL_NPM_VERSION_DIFFERS",
                )
            elif name in {"cache-add", "npm-ci"}:
                need(done.returncode == 0, "OFFLINE_INSTALL_FAILED:" + name)
                if name == "npm-ci":
                    installed(profile, frontend)
            elif name in {"contracts", "untrusted-text"}:
                step["tap"] = tap(output, done.returncode)
                if name == "untrusted-text":
                    need(
                        step["tap"]["tests"] == UNTRUSTED_TESTS,
                        "UNTRUSTED_SOURCE95_NOT_FULLY_EXECUTED",
                    )
        report["rebuilt"] = compare_build(profile)
        source_inputs(SOURCE, profile)
        code = 1 if any(row["exit"] != 0 for row in report["steps"].values()) else 0
    except BaseException as failure:  # noqa: BLE001 -- Retain original cancellation/error during real cleanup.
        report["error"] = {"type": type(failure).__name__, "detail": str(failure)[:8192]}
    finally:
        try:
            owner.close()
            report["sessions_closed"] = owner.closed
        except BaseException as cleanup:  # noqa: BLE001 -- Cleanup uncertainty never becomes success.
            report["cleanup_error"] = {
                "type": type(cleanup).__name__,
                "detail": str(cleanup)[:8192],
            }
            code = 3
    if code == 0 and report["sessions_closed"]:
        report["qualification"] = QUALIFICATION
    print("\n" + MARKER + json.dumps(report), flush=True)
    return code


def outer(gate: Any, label: str) -> int:  # noqa: ANN401 -- Original protected Gate module only.
    body, profile, dockerfile = profile_at(gate.ROOT)
    need(gate.runner_tag("amd64")[0] == profile["parent"]["tag"], "PARENT_SOURCE_TAG_DIFFERS")
    need(
        gate._sha256_of(gate.ROOT / "requirements.lock")
        == profile["parent"]["requirements_lock_sha256"]
        and gate._sha256_of(gate.ROOT / "requirements-dev.lock")
        == profile["parent"]["requirements_dev_lock_sha256"],
        "PARENT_REQUIREMENTS_DIFFERS",
    )
    need(gate.ensure_image("amd64") == profile["parent"]["tag"], "PARENT_TAG_DIFFERS")
    need(
        gate._sha256_of(gate.DOCKERFILE) == profile["parent"]["base_runner_dockerfile_sha256"],
        "PARENT_DOCKERFILE_DIFFERS",
    )
    parent = gate._browser_image_metadata(profile["parent"]["tag"], profile["parent"]["id"])
    key = gate.image_key(dockerfile, (body,), profile["parent"]["id"])
    tag = "trader-linux-portal-node-test:" + key
    run = gate.new_run_directory(label)
    (run / "node-profile.json").write_bytes(body)
    with tempfile.TemporaryDirectory(prefix="portal-node-inputs-") as tmp:
        context = Path(tmp) / "context"
        context.mkdir()
        (context / "Dockerfile").write_bytes(dockerfile)
        (context / "portal-v2-node-amd64.json").write_bytes(body)
        for directory, rows in (
            ("node", [profile["node_artifact"], profile["node_license_artifact"]]),
            ("npm", profile["npm"]),
            ("licenses", profile["source_license_inputs"]),
        ):
            (context / directory).mkdir()
            for row in rows:
                need(
                    row["cache_relative"] == PUBLIC_CACHE_ROOTS[directory] + "/" + row["filename"],
                    "NON_PUBLIC_ARTIFACT_PATH_REFUSED",
                )
                suffix = (
                    ".tgz"
                    if directory == "npm"
                    else ".txt"
                    if directory == "licenses"
                    else ".tar.xz"
                    if row["filename"].endswith(".tar.xz")
                    else ".LICENSE"
                )
                artifact = gate._BrowserArtifact.from_row(
                    directory,
                    {"file": row["filename"], "bytes": row["bytes"], "sha256": row["sha256"]},
                    suffix,
                )
                source = gate._root_role_cache() / row["cache_relative"]
                gate._stage_browser_artifact(source, context / directory / artifact.name, artifact)
        image_id = Path(tmp) / "image.id"
        command = [
            "docker",
            "build",
            "--platform",
            "linux/amd64",
            "--network=none",
            "--pull=false",
            "--progress=plain",
            "--build-arg",
            "BASE=" + profile["parent"]["tag"],
            "--iidfile",
            str(image_id),
            "--tag",
            tag,
            str(context),
        ]
        with (run / "node-image.log").open("xb") as output:
            done = subprocess.run(
                command,
                stdout=output,
                stderr=subprocess.STDOUT,
                check=False,
                timeout=gate.BUILD_TIMEOUT_S,
            )
        need(done.returncode == 0, "NODE_IMAGE_BUILD_UNAVAILABLE")
        identity = image_id.read_text(encoding="ascii").strip()
    image = gate._browser_image_metadata(identity, identity)
    need(
        image["layers"][: len(parent["layers"])] == parent["layers"]
        and len(image["layers"]) > len(parent["layers"]),
        "NODE_PARENT_LAYERS_DIFFERS",
    )
    metadata = {
        "tag": tag,
        "id": identity,
        "parent_id": profile["parent"]["id"],
        "profile_sha256": digest(body),
        "kind": "DEVELOPMENT_NODE_ONLY",
    }
    spec = gate.ContainerSpec(
        image=identity,
        command=(gate.VENV_PYTHON, "-I", "/src/" + CONTROL, "--inner"),
        mounts=(
            gate.source_mount(gate.ROOT),
            gate.Mount(target=gate.WORK),
            gate.Mount(target=gate.SCRATCH),
        ),
        labels=gate._labels(label, GATE_COMMAND),
    )
    outcome = gate.run_container(spec, run / "portal-node.log", gate.PYTEST_TIMEOUT_S, echo=True)
    # Observe only this unique original label/step, never a potentially reused slot name.
    gone = gate._docker(
        [
            "docker",
            "container",
            "ls",
            "--all",
            "--filter",
            f"label={gate.LABEL_KEY}.label={label}",
            "--filter",
            f"label={gate.LABEL_KEY}.step={GATE_COMMAND}",
            "--format",
            "{{.ID}}",
        ]
    )
    removed = gone.returncode == 0 and gone.stdout.strip() == ""
    result = outcome.result or {}
    completed = tuple(result.get("steps", {})) == STEPS
    summary = {
        **result,
        "label": label,
        "head": gate.git_head(),
        "portal_node": metadata,
        "container_removed": removed,
        "auto_remove_requested": True,
        "container_exit": outcome.exit_code,
        "timed_out": outcome.timed_out,
    }
    proven = (
        completed and terminal(summary, profile) and result.get("profile_sha256") == digest(body)
    )
    verdict = (
        "GREEN"
        if proven and outcome.exit_code == 0 and result.get("qualification") == QUALIFICATION
        else "RED"
        if proven and outcome.exit_code == 1
        else "INFRA"
    )
    summary["verdict"] = verdict
    gate._write_json(run / "summary.json", summary)
    print(f"{'GREEN' if verdict == 'GREEN' else 'RED'} {label}: portal-node-contracts {verdict}")
    return {"GREEN": 0, "RED": 1, "INFRA": 3}[verdict]


if __name__ == "__main__":
    if sys.argv[1:] != ["--inner"]:
        raise SystemExit("closed Gate-owned inner entry only")
    raise SystemExit(inner())
