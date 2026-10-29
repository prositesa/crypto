# ruff: noqa: INP001, S603, T201
"""Scratch mutation driver for the PR25 test-strength review (never committed).

Runs inside the Linux leg-B container on the /work snapshot copy only: each mutant is
applied to the snapshot file, tests/unit/deploy runs in a child pytest, and the file is
restored byte-exact before the next mutant. A passing parametrized case means KILLED;
a failing case "SURVIVED <id>" is a test-strength finding.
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
TESTS = ("tests/unit/deploy",)
SUP = "deploy/router/supervisor.py"
IMG = "deploy/router/supervisor_image.py"
RM = "deploy/router/release_manifest.py"
REL = "deploy/router/trader_release.py"
WRAP = "deploy/router/wrappers.sh"

MUTANTS: list[tuple[str, str, str, str]] = [
    # --- supervisor restart / kill -----------------------------------------------------------
    (
        "S1-no-sigkill-escalation",
        SUP,
        "                if row.child is not None and row.kill_at is not None and now >= row.kill_at:\n"
        "                    _signal_group(row.child.pid, signal.SIGKILL)\n",
        "                if row.child is not None and row.kill_at is not None and now >= row.kill_at:\n"
        "                    pass\n",
    ),
    (
        "S2-reap-no-group-kill",
        SUP,
        "                _signal_group(observed.si_pid, signal.SIGKILL)\n",
        "                pass\n",
    ),
    (
        "S3-restart-not-marked",
        SUP,
        "            self._requested_restarts.add(name)\n",
        "            pass\n",
    ),
    (
        "S4-crash-limit-off-by-one",
        SUP,
        "        if len(self.crashes) > CRASH_LIMIT:\n",
        "        if len(self.crashes) >= CRASH_LIMIT:\n",
    ),
    (
        "S5-terminate-rearms-deadline",
        SUP,
        "        if row.child is not None and row.kill_at is None:\n",
        "        if row.child is not None:\n",
    ),
    (
        "S6-watchdog-no-startup-grace",
        SUP,
        "            and now - core.started > WATCHDOG_AGE * NS\n",
        "",
    ),
    (
        "S7-control-skips-peer-uid",
        SUP,
        "            if not peer_allowed(connection):\n                return\n",
        "",
    ),
    (
        "S8-safedir-no-path-identity",
        SUP,
        "            (info.st_dev, info.st_ino) != self.identity\n"
        "            or (held.st_dev, held.st_ino) != self.identity\n",
        "            (held.st_dev, held.st_ino) != self.identity\n",
    ),
    (
        "S9-close-no-endpoint-identity",
        SUP,
        "            if (info.st_dev, info.st_ino) != self.control_identity:\n"
        '                raise SupervisorError("control endpoint identity refused")\n',
        "",
    ),
    # --- release manifest validation ---------------------------------------------------------
    (
        "R1-image-version-string-order",
        RM,
        "    if image_version(image) < image_version(manifest.spec.image_min):\n",
        "    if image_version(image) and image < manifest.spec.image_min:\n",
    ),
    (
        "R2-schema-no-lower-bound",
        RM,
        "        if not row.minimum <= current <= row.maximum:\n",
        "        if not current <= row.maximum:\n",
    ),
    (
        "R3-wheel-glibc-not-target",
        RM,
        "        if match is None or not _MIN_GLIBC <= int(match[1]) <= target.glibc_minor:\n",
        "        if match is None or not _MIN_GLIBC <= int(match[1]) <= _MAX_GLIBC:\n",
    ),
    (
        "R4-no-built-utc-binding",
        RM,
        '    if fields["built_utc"] != spec.built_utc:\n'
        '        raise BundleError("bundle build time refused")\n',
        "",
    ),
    (
        "R5-no-project-identity",
        RM,
        "    if (project.distribution, project.version) != (\n"
        "        manifest.spec.project_name,\n"
        "        manifest.spec.version,\n"
        "    ):\n"
        '        raise BundleError("bundle project identity refused")\n',
        "",
    ),
    (
        "R6-artifact-size-only",
        RM,
        "        if len(content) != artifact.size or digest(content) != artifact.sha256:\n",
        "        if len(content) != artifact.size:\n",
    ),
    # --- wrapper argument checks -------------------------------------------------------------
    (
        "W1-keyfd-first-word-only",
        IMG,
        'any(word.startswith("--vault-key-fd") for word in arguments)',
        'any(word.startswith("--vault-key-fd") for word in arguments[:1])',
    ),
    (
        "W2-wrapper-names-swapped",
        WRAP,
        "    trader-vault) mode=--wrapper-vault ;;\n    trader-ctl) mode=--wrapper-ctl ;;\n",
        "    trader-vault) mode=--wrapper-ctl ;;\n    trader-ctl) mode=--wrapper-vault ;;\n",
    ),
    (
        "W3-unknown-name-falls-through",
        WRAP,
        "    *) printf '%s\\n' 'wrapper name refused' >&2; exit 78 ;;\n",
        "    *) mode=--wrapper-ctl ;;\n",
    ),
    (
        "W4-ctl-never-gets-key",
        IMG,
        '    needs_key = kind == "vault" or tuple(arguments[:1]) not in {("market",), ("risk",)}\n',
        '    needs_key = kind == "vault"\n',
    ),
    (
        "W5-release-outside-root",
        IMG,
        "    if release.resolve(strict=True) != release or not release.is_relative_to(RELEASES):\n",
        "    if release.resolve(strict=True) != release:\n",
    ),
    # --- identity refusals -------------------------------------------------------------------
    (
        "I1-liveness-no-start-ticks",
        IMG,
        '        if actual_ticks != ticks or process_state in {"Z", "X", "T"}:\n',
        '        if process_state in {"Z", "X", "T"}:\n',
    ),
    (
        "I2-remove-no-open-identity",
        REL,
        "        if child.identity != identity:\n"
        '            raise ReleaseError("CLEANUP_IDENTITY_REFUSED")\n',
        "",
    ),
    (
        "I3-publish-no-identity",
        REL,
        "            if candidate.identity != identity:\n"
        '                raise ReleaseError("PUBLISH_IDENTITY_REFUSED")\n',
        "",
    ),
    (
        "I4-native-root-no-euid",
        REL,
        '    if sys.platform != "linux" or os.geteuid() != DEPLOY_UID or RELEASE_GROUP not in os.getgroups():\n',
        '    if sys.platform != "linux" or RELEASE_GROUP not in os.getgroups():\n',
    ),
    (
        "I5-check-uid-not-core",
        REL,
        "        if type(self.uid) is not int or self.uid != CORE_UID:\n"
        '            raise ReleaseError("CHECK_UID_REFUSED")\n',
        "",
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
    scratch = Path("/scratch") if Path("/scratch").is_dir() else ROOT / ".tmp-mut" / "base"
    command = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        f"--basetemp={scratch / ('mut-' + tag)}",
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


if __name__ == "__main__":
    for ident, relative, old, new in MUTANTS:
        mutated_text(relative, old, new)
        print("anchor ok", ident)
    print(len(MUTANTS), "mutants")
