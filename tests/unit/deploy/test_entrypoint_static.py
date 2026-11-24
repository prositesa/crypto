# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""L9 IMAGE static contracts plus bounded synthetic dash fd3 transport only."""

from __future__ import annotations

import ast
import fnmatch
import hashlib
import json
import shlex
import string
import subprocess
import sys
from pathlib import Path

import pytest
from scripts.deploy import build_image_context as build
from tests.unit.scaffold.test_hypothesis import run_bounded

ROOT = Path(__file__).resolve().parents[3]
DEPLOY = ROOT / "deploy/router"
BASE_DIGEST = "sha256:7f47c8ffd4e70e88f7326b68e7df95109597ef66023a1052b7d1ec18390d2604"


def source(name: str) -> str:
    return (DEPLOY / name).read_text(encoding="utf-8")


def function(text: str, name: str) -> str:
    lines = text.splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if line.startswith(name + "()"))
    if lines[start].rstrip().endswith("}"):
        return lines[start]
    end = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == "}")
    return "".join(lines[start : end + 1])


def test_preserved_012_security_functions_are_byte_exact() -> None:
    expected = {
        "validate_key": "169b98a128322568b9ba95193033ac14ae1ea9e39d89dac808ff3b4715514847",
        "strict_refusals": "1c6f4a590c8b9cd00d82ee849092bb22ba3bc42ef55bb87d26fe563f174dcbe0",
        "trader_writable": "3f71be13ed48d4763ed15799cbb1a6c87160801de63875cbf3eec005d4fddb71",
        "uid_mapped": "54694b2e2373081c62be137970d86aa931de0926d289b5854bc35bfe4ec35625",
        "others_left": "8a8d1fa2bf89f149a40c6ccd148b67bf06db1a00d6ab98fdf6532b28b7b80269",
        "now_cs": "2c2916e84e4dc86e45a5ac98642f12355fb9c1307be56ccc20148c4e9bb5fd1b",
        "path_up": "48d3687352b259a360c3547d77bab30e9e9a1d9662ad2ab1e0b7a1c5086ac7c7",
    }
    current = source("entrypoint.sh")
    for name, digest in expected.items():
        assert hashlib.sha256(function(current, name).encode()).hexdigest() == digest


def test_top_key_copy_unset_and_small_fd3_wire_never_export_or_echo_keys() -> None:
    text = source("entrypoint.sh")
    assert text.index("set +x") < text.index("_trader_current=")
    assert text.index("unset _trader_current _trader_next") < text.index("_trader_current=")
    assert text.index("unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT") < text.index("set -eu")
    assert "export _trader" not in text
    assert (
        "3<<VAULT_PAYLOAD &\ncurrent=${_trader_current}\nnext=${_trader_next}\nVAULT_PAYLOAD"
        in text
    )
    assert 'if [ "${#candidate}" -gt 55 ]; then candidate=invalid-key; fi' in text
    assert "env --default-signal=INT,QUIT -i" in text
    assert text.index("SUPERVISOR_PID=$!") < text.rindex("unset _trader_current _trader_next")
    assert "printf '%s\\n' \"$_trader_current\"" not in text


def test_pid1_first_supervisor_then_retained_35_plus8_fallback() -> None:
    text = source("entrypoint.sh")
    assert "SUPERVISOR_GRACE=35" in text
    assert "STOP_GRACE=8" in text
    assert "exec /usr/local/bin/python" not in text
    assert "trap 'on_stop TERM' TERM" in text
    assert "trap 'on_stop INT' INT" in text
    assert "trap 'on_stop QUIT' QUIT" in text
    stop = function(text, "on_stop")
    assert stop.index('kill -s TERM "$SUPERVISOR_PID"') < stop.index("signal_all TERM")
    assert 'if wait "$SUPERVISOR_PID"' in text
    assert "supervisor_deadline=$((NOW + SUPERVISOR_GRACE * 100))" in text
    assert text.index("supervisor_deadline=") < text.rindex("deadline=$((NOW + STOP_GRACE * 100))")
    assert "signal_all KILL" in text
    assert "for uid in 1001 1002 1003" in function(text, "signal_all")


def test_image_identities_groups_directory_modes_and_closed_build_context() -> None:
    docker = source("Dockerfile")
    assert "FROM python:3.14-slim-trixie@" + BASE_DIGEST in docker
    for uid, name in ((1001, "core"), (1002, "portal"), (1003, "deploy")):
        assert f"useradd --uid {uid} --gid {uid} --create-home" in docker
        assert f"groupadd --gid {uid} {name}" in docker
        assert "usermod --password '*' " + name in docker
    assert "groupadd --gid 1004 coresock" in docker
    assert "groupadd --gid 1005 supctl" in docker
    assert "usermod --append --groups coresock core" in docker
    assert "usermod --append --groups coresock,supctl deploy" in docker
    assert (
        "systemd-standalone-sysusers openssh-server tini nodejs npm ca-certificates tzdata"
        in docker
    )
    assert "find / -xdev -perm /6000 -type f -exec chmod a-s {} +" in docker
    assert 'ENTRYPOINT ["/usr/local/sbin/trader-vps-entrypoint"]' in docker
    ignore = source(".dockerignore").splitlines()
    assert "*" in ignore
    allowed = {line[1:] for line in ignore if line.startswith("!")}
    assert allowed == {
        "entrypoint.sh",
        "sshd_config",
        "profile.sh",
        "supervisor.py",
        "supervisor_image.py",
        "wrappers.sh",
        "health.sh",
        "sbox_health.py",
        "adv12_keyowner.py",
        "adv12_pins.py",
        "bootstrap.example.toml",
        "brain_spawn_helper.py",
        "brain_root_policy.py",
        "brain_cli_install.py",
        "brain_account_homes.py",
        "brain_clock_probe.py",
        "brain_release.py",
        "brain_startup.py",
        "brain_startup_coordinator.py",
        "brain_runtime_policy.py",
        "brain_account_operations.py",
        "safebox_state.py",
        "safebox_tls.py",
        "safebox_web.py",
        "sbox_release.py",
        "sbox_tls_control.py",
        "release_manifest.py",
        "trader_release.py",
        "context-manifest.json",
        "safe-box-wheels/",
        "safe-box-wheels/*.whl",
        "safe-box-wheels/safebox.lock",
        "core-builder-subsets.json",
        "sbox-bootstrap/",
        "sbox-bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl",
        "sbox-bootstrap/source.json",
        "sbox-bootstrap/release.tar",
        "sbox-bootstrap/MANIFEST.toml",
        "sbox-bootstrap/release.json",
    }
    assert "sbox-bootstrap/*" in ignore
    wheel_copies = [
        shlex.split(line)
        for line in docker.splitlines()
        if line.startswith("COPY ") and "safe-box-wheels/" in line
    ]
    assert wheel_copies == [
        ["COPY", "--chmod=0444", "safe-box-wheels/*.whl", "/opt/wheels/safebox/"],
        ["COPY", "--chmod=0444", "safe-box-wheels/safebox.lock", "/opt/wheels/safebox.lock"],
    ]
    assert (
        hashlib.sha256((DEPLOY / "profile.sh").read_bytes()).hexdigest()
        == "28b72b630f920a8135fc38a89fa40c6fb5cab311177a21943faf9bacc99dd5d0"
    )


def _dockerignore_excludes(name: str) -> bool:
    """Docker's patternmatcher on this file's literal/slash/star subset (last match wins)."""
    patterns = [
        line.strip()
        for line in source(".dockerignore").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    for raw in patterns:  # no "?", "[", "**" or escapes: the subset evaluated below
        assert set(raw) <= set(string.ascii_letters + string.digits + "!*./_-"), raw
        assert "**" not in raw, raw
    parts = name.split("/")
    candidates = ["/".join(parts[:index]) for index in range(1, len(parts) + 1)]
    excluded = False
    for raw in patterns:
        globs = raw.removeprefix("!").rstrip("/").split("/")
        if any(
            len(candidate.split("/")) == len(globs)
            and all(
                fnmatch.fnmatchcase(part, glob)
                for part, glob in zip(candidate.split("/"), globs, strict=True)
            )
            for candidate in candidates
        ):
            excluded = not raw.startswith("!")
    return excluded


def _copy_sources() -> list[str]:
    """Every local source operand of the Dockerfile's COPY instructions (one line each here)."""
    found: list[str] = []
    for line in source("Dockerfile").splitlines():
        if not line.startswith("COPY "):
            continue
        parts = shlex.split(line)
        assert not line.rstrip().endswith("\\")
        assert not any(part.startswith("--from") for part in parts)
        found.extend(part for part in parts[1:-1] if not part.startswith("--"))
    return found


def test_every_router_file_the_dockerfile_copies_is_admitted_by_dockerignore() -> None:
    """A tracked router input the build COPYs must reach the context (review R8 class).

    ``brain_account_operations.py`` and ``safebox_state.py`` were COPYed while ``*`` excluded
    them; a build that honours .dockerignore stopped at those COPY lines.
    """
    copied = _copy_sources()
    assert {"brain_account_operations.py", "safebox_state.py", "adv12_pins.py"} <= set(copied)
    for operand in copied:
        sample = operand.replace("*", "sample")  # the one glob operand: safe-box-wheels/*.whl
        assert not _dockerignore_excludes(sample), operand
    router = set(build.ROUTER_FILES) - {"Dockerfile", ".dockerignore"}
    assert {"brain_account_operations.py", "safebox_state.py", "release_manifest.py"} <= router
    for name in sorted(router):  # every generated router context input, copied or not
        assert not _dockerignore_excludes(name), name
    for name in ("release_manifest.py.bak", ".env", "keys/sbgk.key", "Dockerfile.local"):
        assert _dockerignore_excludes(name), name


def test_sbox_health_is_baked_executable_beside_the_one_unchanged_healthcheck() -> None:
    docker = source("Dockerfile")
    copies = [shlex.split(line) for line in docker.splitlines() if line.startswith("COPY ")]
    assert [parts for parts in copies if "sbox_health.py" in parts] == [
        ["COPY", "--chmod=0755", "sbox_health.py", "/usr/local/bin/trader-sbox-health"]
    ]
    healthcheck = 'HEALTHCHECK --interval=10s --timeout=5s --retries=3 CMD ["/usr/local/bin/'
    assert [line for line in docker.splitlines() if line.startswith("HEALTHCHECK")] == [
        healthcheck + 'trader-vps-health"]'
    ]
    assert source("sbox_health.py").startswith("#!/usr/local/bin/python3 -I\n")


def test_account_factory_modules_have_exact_root_modes_without_expanding_copy_globs() -> None:
    copies = [
        shlex.split(line) for line in source("Dockerfile").splitlines() if line.startswith("COPY ")
    ]
    account_modules = {"brain_account_homes.py", "brain_clock_probe.py"}
    selected = [parts for parts in copies if account_modules & set(parts)]
    assert selected == [
        [
            "COPY",
            "--chown=0:0",
            "--chmod=0555",
            "brain_account_homes.py",
            "brain_clock_probe.py",
            "/usr/local/lib/trader-vps/",
        ]
    ]
    coordinator = [parts for parts in copies if "brain_startup_coordinator.py" in parts]
    assert coordinator == [
        [
            "COPY",
            "--chmod=0644",
            "brain_startup.py",
            "brain_runtime_policy.py",
            "brain_startup_coordinator.py",
            "/usr/local/lib/trader-vps/",
        ]
    ]
    wildcard_sources = [
        part
        for parts in copies
        for part in parts[1:-1]
        if not part.startswith("--") and any(character in part for character in "*?[]")
    ]
    assert wildcard_sources == ["safe-box-wheels/*.whl"]


def test_image_declares_the_bench_1210_user_without_home_or_password() -> None:
    """ROOT_BENCH_LEAF_ACK S2.2/Q-B6: bench 1210 only, HOME "/", no home, no password."""
    docker = source("Dockerfile")
    lines = (
        "    groupadd --gid 1210 bench; \\",
        (
            "    useradd --uid 1210 --gid 1210 --home-dir / --no-create-home"
            " --shell /usr/sbin/nologin bench; \\"
        ),
        "    usermod --password '*' bench; \\",
    )
    block = "\n".join(lines) + "\n"
    assert docker.count(block) == 1
    assert (docker.count("--uid 1210"), docker.count("--gid 1210")) == (1, 2)  # this block only
    assert docker.index("usermod --password '*' sbgk;") < docker.index(block)
    assert docker.index(block) < docker.index("python3 -I -B -m venv --copies")
    assert "--create-home --shell /usr/sbin/nologin bench" not in docker
    for uid in (*range(1201, 1207), *range(1211, 1215), *range(1221, 1227)):
        assert f"--uid {uid}" not in docker  # every other workshop uid belongs to SI14


def test_image_retains_original_release_data_at_root_readonly_fixed_leaves() -> None:
    docker = source("Dockerfile")
    rows = [shlex.split(line) for line in docker.splitlines() if line.startswith("COPY ")]
    names = {
        "sbox-bootstrap/release.tar",
        "sbox-bootstrap/MANIFEST.toml",
        "sbox-bootstrap/release.json",
    }
    assert [row for row in rows if names & set(row)] == [
        [
            "COPY",
            "--chown=0:0",
            "--chmod=0444",
            "sbox-bootstrap/release.tar",
            "sbox-bootstrap/MANIFEST.toml",
            "sbox-bootstrap/release.json",
            "/opt/sbox-bootstrap/",
        ]
    ]
    assert docker.index("sbox-bootstrap/release.tar") < docker.index("python3 -I -B -m venv")
    for name in names:
        assert not _dockerignore_excludes(name)
    for name in (
        "sbox-bootstrap/candidate.tar",
        "sbox-bootstrap/statement.sig",
        "sbox-bootstrap/approval.key",
    ):
        assert _dockerignore_excludes(name)


def test_safebox_web_image_library_and_1012_identity_have_no_home_or_password() -> None:
    docker = source("Dockerfile")
    rows = [shlex.split(line) for line in docker.splitlines() if line.startswith("COPY ")]
    assert [row for row in rows if "safebox_web.py" in row] == [
        ["COPY", "--chmod=0644", "safebox_state.py", "safebox_web.py", "/usr/local/lib/trader-vps/"]
    ]
    assert "    groupadd --gid 1012 sbweb; \\" in docker
    assert (
        "    useradd --uid 1012 --gid 1012 --home-dir / --no-create-home"
        " --shell /usr/sbin/nologin sbweb; \\" in docker
    )
    assert "    usermod --password '*' sbweb; \\" in docker
    assert (docker.count("--uid 1012"), docker.count("--gid 1012")) == (1, 2)
    assert not _dockerignore_excludes("safebox_web.py")


def _workshop_branch(text: str) -> str:
    start = text.index('if [ "$ROLE" = workshop ]; then\n')
    return text[start : text.index('if [ "$ROLE" = sbox ]; then\n')]


def test_entrypoint_workshop_branch_refuses_a_vault_key_and_keeps_the_shell_parent() -> None:
    """S3.1/Q-B4/Q-B5: builtins refuse a vault key first; the serve is backgrounded and waited."""
    text = source("entrypoint.sh")
    assert "case $ROLE in vps | brain | sbox | workshop) ;; *) exit 78 ;; esac\n" in text
    assert text.count('if [ "$ROLE" = workshop ]; then') == 1
    branch = _workshop_branch(text)
    assert text.index("case $ROLE in") < text.index(branch)
    order = [
        branch.index('if [ -n "${TRADER_VAULT_KEY+x}${TRADER_VAULT_KEY_NEXT+x}" ]; then'),
        branch.index("unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT"),
        branch.index("echo WORKSHOP_VAULT_KEY_REFUSED >&2"),
        branch.index("exit 78"),
        branch.index("env -i"),  # the first external command
        branch.index("--prepare-role workshop 3<&- || exit 78"),
        branch.index("trap _workshop_stop HUP INT TERM QUIT"),
        branch.index("--serve-workshop 3<&- &\n"),
        branch.index('if wait "$_workshop_pid"'),
        branch.index('exit "$_workshop_rc"'),
    ]
    assert order == sorted(order)
    assert "env --default-signal=INT,QUIT -i" in branch
    for word in (
        "exec ",
        "3<<",
        "mkdir",
        "chown",
        "chmod",
        "/usr/sbin/sshd",
        "_trader_",
        "VAULT_KEY-",
    ):
        assert word not in branch


def _workshop_prefix(tmp_path: Path) -> tuple[str, Path]:
    text = source("entrypoint.sh")
    prefix = text[: text.index('if [ "$ROLE" = sbox ]; then\n')] + "exit 0\n"
    calls = tmp_path / "calls"
    sentinel = tmp_path / "env"
    sentinel.write_text(
        "#!/bin/sh\nprintf '%s\\n' \"$@\" > " + shlex.quote(str(calls)) + "\nexit 73\n",
        encoding="utf-8",
    )
    sentinel.chmod(0o700)
    return prefix, calls


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("TRADER_VAULT_KEY", ""),
        ("TRADER_VAULT_KEY", "PUBLIC_CURRENT"),
        ("TRADER_VAULT_KEY_NEXT", ""),
        ("TRADER_VAULT_KEY_NEXT", "PUBLIC_NEXT"),
    ],
)
def test_entrypoint_workshop_refuses_any_vault_key_with_builtins_only(
    tmp_path: Path, name: str, value: str
) -> None:
    prefix, calls = _workshop_prefix(tmp_path)
    result = subprocess.run(
        ["/bin/dash", "-c", prefix],
        env={"PATH": str(tmp_path), "ROLE": "workshop", name: value},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert (result.returncode, result.stdout, result.stderr) == (
        78,
        "",
        "WORKSHOP_VAULT_KEY_REFUSED\n",
    )
    assert not calls.exists()  # no external command (python, env) was started


def test_entrypoint_workshop_without_a_vault_key_prepares_its_role_first(tmp_path: Path) -> None:
    """Control: the same prefix without a key reaches the fixed --prepare-role workshop step."""
    prefix, calls = _workshop_prefix(tmp_path)
    result = subprocess.run(
        ["/bin/dash", "-c", prefix],
        env={"PATH": str(tmp_path), "ROLE": "workshop"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert (result.returncode, result.stderr) == (78, "")  # the sentinel's 73 maps to 78
    assert calls.read_text(encoding="utf-8").splitlines() == [
        "-i",
        "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "HOME=/",
        "/usr/local/bin/python3",
        "-I",
        "-B",
        "/usr/local/lib/trader-vps/supervisor_image.py",
        "--prepare-role",
        "workshop",
    ]


def test_cli_installer_copy_sits_beside_its_by_path_siblings_without_group_or_other_write() -> None:
    """B10 census: one exact 0644 COPY row for the root CLI bundle installer.

    brain_cli_install.py loads the helper and policy by path; the policy's _load_accounts
    loads brain_account_homes.py from the same directory. Source contract only: COPY's
    default owner is 0:0; no image build, installed mode or native load is measured here.
    Mutants: another installer mode/owner/target/row, missing or writable sibling, a changed
    account-owner path, or a non-root/writable library ancestor turns this control RED.
    """
    dockerfile = source("Dockerfile")
    assert "install -d -m 0755 -o root -g root /usr/local/lib/trader-vps /etc/trader; \\" in (
        line.strip() for line in dockerfile.splitlines()
    )
    policy = source("brain_root_policy.py")
    load_accounts = next(
        node
        for node in ast.parse(policy).body
        if isinstance(node, ast.FunctionDef) and node.name == "_load_accounts"
    )
    account_loader = ast.get_source_segment(policy, load_accounts)
    assert account_loader is not None
    assert 'Path(__file__).absolute().with_name("brain_account_homes.py")' in account_loader
    assert "helper._root_file(path)" in account_loader
    copies = [shlex.split(line) for line in dockerfile.splitlines() if line.startswith("COPY ")]
    library = "/usr/local/lib/trader-vps/"
    installer = [parts for parts in copies if "brain_cli_install.py" in parts]
    assert installer == [["COPY", "--chmod=0644", "brain_cli_install.py", library]]
    for sibling in ("brain_spawn_helper.py", "brain_root_policy.py", "brain_account_homes.py"):
        rows = [parts for parts in copies if sibling in parts]
        assert len(rows) == 1
        assert rows[0][-1] == library
        modes = [
            int(word.removeprefix("--chmod="), 8) for word in rows[0] if word.startswith("--chmod=")
        ]
        assert len(modes) == 1
        assert modes[0] & 0o022 == 0
        assert all(word == "--chown=0:0" for word in rows[0] if word.startswith("--chown="))


def test_ssh_deploy_forcecommand_preserves_every_012_hardening_directive() -> None:
    text = source("sshd_config")
    assert "AllowUsers trader deploy\n" in text
    assert "Match User deploy\n    ForceCommand /usr/local/sbin/trader-release\n" in text
    for directive in (
        "PermitRootLogin no",
        "PasswordAuthentication no",
        "KbdInteractiveAuthentication no",
        "StrictModes yes",
        "PermitUserEnvironment no",
        "PermitUserRC no",
        "DisableForwarding yes",
        "AllowTcpForwarding no",
        "AllowAgentForwarding no",
        "PermitTunnel no",
        "AuthenticationMethods publickey",
        "UsePAM no",
    ):
        assert directive in text
    assert "PermitTTY no" in text
    assert "useradd" not in source("entrypoint.sh")


@pytest.mark.parametrize(
    ("current", "next_key", "expected"),
    [
        ("", "", b"current=\nnext=\n"),
        ("tvk1." + "A" * 43 + "." + "B" * 6, "", None),
        ("not-a-key\nextra", "x" * 56, b"current=invalid-key\nnext=invalid-key\n"),
    ],
)
def test_synthetic_actual_dash_fd3_is_fifo_and_child_env_is_clean(
    current: str,
    next_key: str,
    expected: bytes | None,
) -> None:
    entry = source("entrypoint.sh")
    # Synthetic fd3 transport DATA does not initialize a native role or IMAGE.
    key_copy = (
        "\nunset _trader_current _trader_next\n"
        "_trader_current=${TRADER_VAULT_KEY-}\n"
        "_trader_next=${TRADER_VAULT_KEY_NEXT-}\n"
        "unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT\n"
    )
    assert entry.count(key_copy) == 1
    start = entry.index(key_copy)
    top = entry[start : start + len(key_copy)]
    begin = entry.index("for key_slot in current next; do")
    sanitize = entry[begin : entry.index("unset candidate", begin) + len("unset candidate")]
    payload_boundary = "\ncurrent=${_trader_current}\nnext=${_trader_next}\nVAULT_PAYLOAD\n"
    assert entry.count(payload_boundary) == 1
    first = entry.index(payload_boundary) + 1
    payload = entry[first : first + len(payload_boundary) - 1]
    program = """
import hashlib, json, os, stat
data = bytearray()
while True:
    part = os.read(3, 1024)
    if not part:
        break
    data.extend(part)
print(json.dumps({'digest': hashlib.sha256(data).hexdigest(),
                  'fifo': stat.S_ISFIFO(os.fstat(3).st_mode),
                  'key_env': [k for k in os.environ if k.startswith('TRADER_VAULT_KEY')]}))
"""

    script = (
        top
        + "\nNL='\n'\nCR=$(printf '\\r')\n"
        + sanitize
        + "\n"
        + "env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 "
        + shlex.quote(sys.executable)
        + " -I -c "
        + shlex.quote(program)
        + " 3<<VAULT_PAYLOAD\n"
        + payload
    )
    result = run_bounded(
        ["/bin/dash", "-c", script],
        timeout_s=5,
        env={
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "TRADER_VAULT_KEY": current,
            "TRADER_VAULT_KEY_NEXT": next_key,
            "_trader_current": "synthetic-inherited-export",
        },
        text=False,
        cwd=None,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    expected = expected if expected is not None else ("current=" + current + "\nnext=\n").encode()
    assert json.loads(result.stdout) == {
        "digest": hashlib.sha256(expected).hexdigest(),
        "fifo": True,
        "key_env": [],
    }
    if current:
        assert current.encode() not in result.stdout


@pytest.mark.parametrize(
    ("uid", "gid", "mode", "kind", "mapping", "accepted"),
    [
        (0, 0, 0o755, "dir", "0 0 65535\n", True),
        (0, 0, 0o644, "file", "0 0 65535\n", True),
        (1001, 1001, 0o755, "dir", "0 0 65535\n", False),
        (1002, 1002, 0o755, "dir", "0 0 65535\n", False),
        (1003, 1003, 0o755, "dir", "0 0 65535\n", False),
        (0, 1004, 0o775, "dir", "0 0 65535\n", False),
        (0, 1005, 0o775, "dir", "0 0 65535\n", False),
        (65534, 0, 0o755, "dir", "0 0 65534\n", True),
        (65534, 0, 0o755, "dir", "0 0 65535\n", False),
        (65534, 0, 0o755, "dir", "", False),
        (65534, 0, 0o755, "dir", "bad map\n", False),
        (65534, 0, 0o755, "dir", "0 0 65534 extra\n", False),
        (65534, 0, 0o644, "file", "0 0 65534\n", False),
        (0, 0, 0o777, "dir", "0 0 65535\n", False),
    ],
)
def test_actual_dash_auth_fallback_with_synthetic_owner_mode_facts(
    tmp_path: Path, uid: int, gid: int, mode: int, kind: str, mapping: str, *, accepted: bool
) -> None:
    target = tmp_path / "element"
    if kind == "dir":
        target.mkdir()
    else:
        target.write_text("public-key-fixture", encoding="utf-8")
    target.chmod(mode)
    uid_map = tmp_path / "uid-map"
    uid_map.write_text(mapping, encoding="utf-8")
    entry = source("entrypoint.sh")
    # Only this target's stat UID/mode are declared fixture facts. GID labels
    # the group-write cases; the production helper reads UID/mode, not GID.
    # Filesystem type/link checks and the UID-map parser still run in real dash.
    stat_fixture = (
        f"# synthetic owner={uid}:{gid} mode={mode:o}; not actual UID isolation proof\n"
        "stat() {\n"
        '    if [ "$#" -eq 3 ] && [ "$1" = -c ] && [ "$2" = "%u %a" ] &&\n'
        f'        [ "$3" = {shlex.quote(str(target))} ]; then\n'
        f"        printf '%s\\n' {shlex.quote(f'{uid} {mode:o}')}\n"
        "    else\n"
        '        command stat "$@"\n'
        "    fi\n"
        "}\n"
    )
    script = (
        "overflow_uid=65534\n"
        + stat_fixture
        + function(entry, "fallback_uid_unavailable")
        + function(entry, "auth_fallback_element")
        + "auth_fallback_element "
        + " ".join(shlex.quote(str(value)) for value in (target, uid_map, kind))
    )
    result = run_bounded(["/bin/dash", "-c", script], timeout_s=5, text=False, cwd=None, env=None)
    assert result.returncode == (0 if accepted else 1), result.stderr.decode()
    assert not result.stdout


def test_strict_modes_fallback_guards_both_written_key_paths_and_all_ancestors() -> None:
    entry = source("entrypoint.sh")
    assert 'auth_fallback_path_safe "$AUTH_FILE" /proc/self/uid_map' in entry
    assert 'auth_fallback_path_safe "$DEPLOY_AUTH_FILE" /proc/self/uid_map' in entry
    guard = function(entry, "auth_fallback_path_safe")
    assert 'auth_fallback_element "$ap_path" "$2" "$ap_kind" || return 1' in guard
    assert '[ "$ap_path" != / ] || return 0' in guard
    assert 'path_up "$ap_path"; ap_path=$UP; ap_kind=dir' in guard


def test_product_path_refusals_do_not_call_the_container_failure_handler() -> None:
    text = source("entrypoint.sh")
    body = text.split("for name in state vault backups; do", 1)[1].split(
        "if [ -L /run/trader-core ]; then", 1
    )[0]
    assert "fail " not in body
    assert 'if [ -L "$path" ]' in body
    assert "product stays HELD" in body
    assert "continue" in body
    assert text.index('set_owner_mode "$WORK_DIR" 0:1005 750') < text.index(
        "for name in state vault backups; do"
    )
    assert 'set_owner_mode "$path" 1001:1001 700' in body
    assert 'fail "supervisor control path is a symbolic link"' in text


def test_ssh_configuration_and_root_key_boundaries_are_not_product_fallbacks() -> None:
    text = source("entrypoint.sh")
    assert 'fail "the sshd configuration test failed"' in text
    assert 'fail "managed data path is a symbolic link"' in text
    assert "StrictModes stays on" in text
    assert "persistent logs refused; supervisor output remains unpersisted" in text


def test_entrypoint_static_pins_its_subject_constants() -> None:
    assert build.ROUTER_FILES == (
        ".dockerignore",
        "Dockerfile",
        "adv12_keyowner.py",
        "adv12_pins.py",
        "bootstrap.example.toml",
        "brain_account_homes.py",
        "brain_account_operations.py",
        "brain_cli_install.py",
        "brain_clock_probe.py",
        "brain_release.py",
        "brain_root_policy.py",
        "brain_runtime_policy.py",
        "brain_spawn_helper.py",
        "brain_startup.py",
        "brain_startup_coordinator.py",
        "entrypoint.sh",
        "health.sh",
        "portal_tls.py",
        "profile.sh",
        "release_manifest.py",
        "safebox_state.py",
        "safebox_tls.py",
        "safebox_web.py",
        "sbox_health.py",
        "sbox_release.py",
        "sbox_tls_control.py",
        "sshd_config",
        "supervisor.py",
        "supervisor_image.py",
        "trader_release.py",
        "wrappers.sh",
    )
