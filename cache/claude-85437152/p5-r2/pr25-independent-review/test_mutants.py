# ruff: noqa: INP001, S603, T201
"""Independent PR25 review scratch driver (never committed).

Runs inside the Linux leg-B container on the /work snapshot copy only: each mutant is
applied to the snapshot file, the deploy tests run in a child pytest, and the file is
restored byte-exact before the next mutant. A passing parametrized case means KILLED;
a failing case "SURVIVED <id>" is a test-strength finding. The two FINDING tests
demonstrate Part 1 defects (they pass while the defect exists).
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TESTS = (
    "tests/unit/deploy/test_image_release_coupling.py",
    "tests/unit/deploy/test_image_supervisor.py",
    "tests/unit/deploy/test_wrappers_static.py",
    "tests/unit/deploy/test_entrypoint_static.py",
    "tests/unit/deploy/test_release_tool.py",
    "tests/unit/deploy/test_bundle.py",
    "tests/unit/deploy/test_supervisor.py",
)
IMG = "deploy/router/supervisor_image.py"
REL = "deploy/router/trader_release.py"
ENT = "deploy/router/entrypoint.sh"
DOCK = "deploy/router/Dockerfile"
BUN = "scripts/deploy/build_bundle.py"

MUTANTS: list[tuple[str, str, str, str]] = [
    (
        "D1-serve-refusal-catches-only-ImageError",
        IMG,
        "            declared = release_services(k, strict_modes_no=strict)\n"
        "        except (OSError, ValueError, subprocess.SubprocessError):\n",
        "            declared = release_services(k, strict_modes_no=strict)\n"
        "        except ImageError:\n",
    ),
    (
        "D2-held-event-ignores-refused-state",
        IMG,
        "sys.stdout.write('{\"event\":\"image\",\"state\":\"' + held + '\"}\\n')",
        "sys.stdout.write('{\"event\":\"image\",\"state\":\"' + _HELD + '\"}\\n')",
    ),
    (
        "D3-watchdog-poll-constant-not-probed",
        IMG,
        "        release.built_utc_ns,\n        watchdog_poll(k, release),\n",
        "        release.built_utc_ns,\n        5,\n",
    ),
    (
        "D4-version-dir-group-unchecked",
        IMG,
        "    try:\n        _held_group(directory.fd)\n",
        "    try:\n",
    ),
    (
        "D5-manifest-version-unchecked",
        IMG,
        '            or manifest.get("version") != version\n',
        "",
    ),
    (
        "D6-epoch-no-upper-bound",
        IMG,
        "            or not MIN_EPOCH <= epoch <= MAX_EPOCH\n",
        "            or epoch < MIN_EPOCH\n",
    ),
    (
        "D7-bundle-digest-unchecked",
        IMG,
        '            or type(receipt["bundle_sha256"]) is not str\n'
        '            or _RELEASE_DIGEST.fullmatch(receipt["bundle_sha256"]) is None\n',
        "",
    ),
    (
        "D8-venv-dir-writable-accepted",
        IMG,
        "            or info.st_uid not in {0, DEPLOY_UID}\n"
        "            or info.st_mode & 0o022\n"
        "        ):\n"
        '            raise ImageError("IMAGE release tree refused")',
        "            or info.st_uid not in {0, DEPLOY_UID}\n"
        "        ):\n"
        '            raise ImageError("IMAGE release tree refused")',
    ),
    (
        "D9-interpreter-not-executable-accepted",
        IMG,
        "        or not python.st_mode & stat.S_IXUSR\n",
        "",
    ),
    (
        "D10-current-link-owner-unchecked",
        IMG,
        "if not stat.S_ISLNK(link.st_mode) or link.st_uid != DEPLOY_UID:",
        "if not stat.S_ISLNK(link.st_mode):",
    ),
    (
        "D11-releases-root-recheck-dropped",
        IMG,
        '            raise ImageError("IMAGE current release refused")\n        releases.check()\n',
        '            raise ImageError("IMAGE current release refused")\n',
    ),
    (
        "D12-version-dir-recheck-dropped",
        IMG,
        "        _release_tree(path)\n        directory.check()\n",
        "        _release_tree(path)\n",
    ),
    (
        "D13-wrapper-loads-kernel-without-activation",
        IMG,
        "    k = load_kernel() if release_declared() else None\n",
        "    k = load_kernel()\n",
    ),
    (
        "D14-receipt-state-unchecked",
        IMG,
        '            or receipt["state"] != "INSTALLED"\n',
        "",
    ),
    (
        "E1-trader-release-is-entrypoint",
        DOCK,
        "COPY --chmod=0755 supervisor_image.py /usr/local/sbin/trader-release\n",
        "COPY --chmod=0755 entrypoint.sh /usr/local/sbin/trader-release\n",
    ),
    (
        "E2-releases-root-group-deploy",
        ENT,
        "releases:1003:1004:755",
        "releases:1003:1003:755",
    ),
    (
        "E3-deploy-key-not-unset",
        ENT,
        "unset DEPLOY_KEY\n",
        ":\n",
    ),
    (
        "E4-receipt-state-reason-coupling-dropped",
        REL,
        '        or (row["state"] == "INSTALLED") != (row["reason"] == "VERIFIED")\n',
        "",
    ),
    (
        "E5-bundle-member-owner-not-zero",
        BUN,
        "info.size, info.mode, info.uid, info.gid = len(content), 0o644, 0, 0",
        "info.size, info.mode, info.uid, info.gid = len(content), 0o644, 1000, 1000",
    ),
]


def mutated_text(relative: str, old: str, new: str) -> tuple[bytes, str]:
    original = (ROOT / relative).read_bytes()
    text = original.decode("utf-8")
    count = text.count(old)
    if count != 1:
        raise AssertionError(f"mutant anchor occurs {count} times in {relative}")
    changed = text.replace(old, new, 1)
    if relative.endswith(".py"):
        compile(changed, relative, "exec")
    return original, changed


def run_tests(tag: str) -> tuple[int, list[str], str]:
    environment = dict(os.environ)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    scratch = Path("/scratch") if Path("/scratch").is_dir() else ROOT / ".tmp-mut6" / "base"
    command = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        # Short basetemp: long ids overflow the AF_UNIX path limit in test_supervisor.
        f"--basetemp={scratch / ('m6' + tag.split('-')[0])}",
        *TESTS,
    ]
    try:
        done = subprocess.run(
            command, cwd=ROOT, env=environment, capture_output=True, text=True, timeout=900
        )
    except subprocess.TimeoutExpired:
        return -9, ["<timeout>"], "inner pytest timed out after 900 s"
    failed = sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+)", done.stdout, re.MULTILINE)))
    tail = "\n".join(done.stdout.splitlines()[-3:])
    return done.returncode, failed, tail


def test_baseline_is_green() -> None:
    code, failed, tail = run_tests("baseline")
    print(f"\nMUTANT BASELINE exit={code} failed={failed} :: {tail}", flush=True)
    assert code == 0, tail


@pytest.mark.parametrize("mutant", MUTANTS, ids=[row[0] for row in MUTANTS])
def test_mutant_is_killed(mutant: tuple[str, str, str, str]) -> None:
    ident, relative, old, new = mutant
    path = ROOT / relative
    original, changed = mutated_text(relative, old, new)
    digest = hashlib.sha256(original).hexdigest()
    try:
        path.write_bytes(changed.encode("utf-8"))
        code, failed, tail = run_tests(ident)
    finally:
        path.write_bytes(original)
        restored = hashlib.sha256(path.read_bytes()).hexdigest()
        print(f"\nRESTORED {ident} {relative} sha256_ok={restored == digest}", flush=True)
    assert restored == digest
    verdict = {0: "SURVIVED", 1: "KILLED"}.get(code, f"ERROR{code}")
    print(f"MUTANT {ident} {verdict} failed={len(failed)} {failed} :: {tail}", flush=True)
    assert code != 0, f"SURVIVED {ident}"
    assert code == 1, f"inner pytest exit {code}: {tail}"


# --- Part 1 demonstrations (pass while the defect exists) -------------------------------------
from deploy.router import supervisor as kernel  # noqa: E402
from deploy.router import supervisor_image as image  # noqa: E402
from tests.unit.deploy.test_image_release_coupling import (  # noqa: E402
    K,
    _activate,
    installed,  # noqa: F401 -- pytest fixture reuse.
)


def test_finding_deeply_nested_receipt_stops_ssh(
    installed: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    receipt = installed / image.RECEIPT
    receipt.chmod(0o600)
    receipt.write_bytes(b"[" * 60000)
    receipt.chmod(0o640)
    _activate(installed)
    calls: list[object] = []
    monkeypatch.setattr(image, "load_kernel", lambda: K)
    monkeypatch.setattr(image, "run_services", lambda *a, **kw: calls.append(kw))
    code = image.main(("--serve",))
    print(f"\nFINDING nested-receipt main_rc={code} run_services_calls={calls}", flush=True)
    assert code == 78
    assert calls == []  # SSH (run_services) is never started.


def test_finding_watchdog_probe_drops_coresock_group(tmp_path: Path) -> None:
    probe = kernel.ServiceSpec("core", ("/x",), tmp_path).command()
    real = kernel.core_service(tmp_path, Path("/etc/trader/bootstrap.toml"), (1004,)).command()
    print(f"\nFINDING probe-groups probe={probe[3]} core={real[3]}", flush=True)
    assert probe[3] == "--clear-groups"
    assert real[3] == "--groups=1004"
