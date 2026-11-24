# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""L9 IMAGE static contracts plus bounded synthetic dash fd3 transport only."""

from __future__ import annotations

import ast
import hashlib
import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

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
        "safe-box-wheels/",
        "safe-box-wheels/*.whl",
        "safe-box-wheels/safebox.lock",
        "core-builder-subsets.json",
        "sbox-bootstrap/",
        "sbox-bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl",
        "sbox-bootstrap/source.json",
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
    result = subprocess.run(
        ["/bin/dash", "-c", script],
        capture_output=True,
        timeout=5,
        check=False,
        env={
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "TRADER_VAULT_KEY": current,
            "TRADER_VAULT_KEY_NEXT": next_key,
            "_trader_current": "synthetic-inherited-export",
        },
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
    result = subprocess.run(
        ["/bin/dash", "-c", script], capture_output=True, timeout=5, check=False
    )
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
