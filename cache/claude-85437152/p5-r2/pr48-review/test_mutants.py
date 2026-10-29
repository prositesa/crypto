# ruff: noqa: INP001, S603, T201
"""Scratch mutation driver for the PR #48 (attestd run kinds / CallOutput) test-strength review.

Never committed. Runs inside the Linux leg-B container on the /work snapshot copy only: each
mutant is applied to the snapshot file, tests/safebox/attestd runs in a child pytest (-x), and
the file is restored byte-exact before the next mutant. A passing parametrized case means
KILLED; a failing case "SURVIVED <id>" is a test-strength finding.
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
TESTS = ("tests/safebox/attestd",)
A = "src/trader_safebox/attestd/"
PROTO = A + "protocol.py"
PROF = A + "spawn_profile.py"
REPLY = A + "reply.py"
OUT = A + "output.py"
DRAIN = A + "drain.py"
ANS = A + "answer.py"
REND = A + "render.py"
SRV = A + "server.py"

MUTANTS: list[tuple[str, str, str, str]] = [
    (
        "P1-run-kind-counts-as-attested",
        PROTO,
        "    return type(kind) is wire.CallKind\n",
        "    return type(kind) in (wire.CallKind, RunKind)\n",
    ),
    (
        "P2-run-kind-role-unchecked",
        PROTO,
        "    if allowed is not None and role not in allowed:\n",
        "    if False:\n",
    ),
    (
        "P3-schema-table-not-enforced",
        PROTO,
        "    if schema_id is not None and schema_id not in profiles.allowed_schemas(request.kind.value):\n",
        "    if False:\n",
    ),
    (
        "P4-frozen-row-not-required-at-bind",
        PROTO,
        "        profile.frozen_command(request.kind.value)\n    return BoundCall(profile, request)\n",
        "        pass\n    return BoundCall(profile, request)\n",
    ),
    (
        "S1-xdg-prefix-dropped",
        PROF,
        '    "XDG_",\n',
        "",
    ),
    (
        "S2-account-mode-wider-than-custody",
        PROF,
        "        if any(type(mode) is not int for mode in self.modes) or not self.modes <= allowed:\n",
        "        if any(type(mode) is not int for mode in self.modes):\n",
    ),
    (
        "S3-setup-token-console-login-admitted",
        PROF,
        '        if any(arg in _FORBIDDEN_LOGIN_ARGS or arg.startswith("--console=") for arg in self.argv):\n',
        "        if False:\n",
    ),
    (
        "S4-allowed-schemas-any-row",
        PROF,
        "            if name == kind:\n                return ids\n",
        "            if ids:\n                return ids\n",
    ),
    (
        "S5-sign-in-idle-ceiling-unchecked",
        PROF,
        "        if (_integer(self.ttl_ms), _integer(self.idle_ms)) != (SIGN_IN_TTL_MS, SIGN_IN_IDLE_MS):\n",
        "        if _integer(self.ttl_ms) != SIGN_IN_TTL_MS:\n",
    ),
    (
        "R1-run-kind-output-may-be-attested",
        REPLY,
        "            not is_attested(self.kind) or self.stop is not None or exit_code != 0\n",
        "            self.stop is not None or exit_code != 0\n",
    ),
    (
        "O1-no-write-seal",
        OUT,
        "        return int(fcntl.F_SEAL_SEAL | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_GROW | fcntl.F_SEAL_WRITE)\n",
        "        return int(fcntl.F_SEAL_SEAL | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_GROW)\n",
    ),
    (
        "O2-handoff-reopened-read-write",
        OUT,
        '        readable = os.open(f"/proc/self/fd/{writable}", os.O_RDONLY | os.O_CLOEXEC)\n',
        '        readable = os.open(f"/proc/self/fd/{writable}", os.O_RDWR | os.O_CLOEXEC)\n',
    ),
    (
        "O3-over-cap-output-truncated-not-refused",
        OUT,
        "    if len(stdout) > STDOUT_CAP_BYTES or len(stderr) > STDERR_CAP_BYTES:\n"
        '        raise OutputError("output exceeds its pinned cap")\n',
        "    stdout, stderr = stdout[:STDOUT_CAP_BYTES], stderr[:STDERR_CAP_BYTES]\n",
    ),
    (
        "D1-sequential-drain-stdout-first",
        DRAIN,
        "        if self.finished.done():\n            return\n        buffer = self.buffers[descriptor]\n",
        "        if self.finished.done():\n            return\n"
        "        if descriptor != next(d for d in self.buffers if d in self.open_ends):\n"
        "            return\n"
        "        buffer = self.buffers[descriptor]\n",
    ),
    (
        "A1-claude-mcp-server-admitted",
        ANS,
        "    if not isinstance(tools, list) or not isinstance(servers, list) or servers:\n",
        "    if not isinstance(tools, list) or not isinstance(servers, list):\n",
    ),
    (
        "A2-claude-foreign-tool-use-admitted",
        ANS,
        '        if used and _name(cast("dict[str, object]", block).get("name")) not in _CLAUDE_TOOLS:\n',
        "        if False:\n",
    ),
    (
        "RN1-schema-not-bound-into-prompt-digest",
        REND,
        "        _sha256(prompt_binding(rendered.prompt, rendered.schema)),\n",
        "        _sha256(prompt_binding(rendered.prompt, None)),\n",
    ),
    (
        "V1-server-trusts-backend-rendering",
        SRV,
        "        if expected != rendered:\n",
        "        if False:\n",
    ),
    (
        "V2-server-ignores-drain-cap-stop",
        SRV,
        "    stop = value.drained.stop if value.drained.stop is not None else value.stop\n",
        "    stop = value.stop\n",
    ),
    (
        "V3-server-leaks-sent-descriptor",
        SRV,
        "                if reply is not None and reply[1] is not None:\n"
        "                    _close_quietly(reply[1])\n",
        "                pass\n",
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
    scratch = Path("/scratch") if Path("/scratch").is_dir() else ROOT / ".tmp-mut-pr48" / "base"
    command = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-q",
        "-x",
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
