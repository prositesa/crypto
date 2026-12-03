# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""L9 IMAGE static contracts plus bounded synthetic dash fd3 transport only."""

from __future__ import annotations

import ast
import fnmatch
import hashlib
import json
import os
import shlex
import stat
import string
import sys
from pathlib import Path

import pytest
from scripts.deploy import build_image_context as build
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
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


def _vps_and_brain_part(text: str) -> str:
    """Everything after the SafeBox key holder's own block (the only role that takes a key)."""
    marker = 'if [ "$ROLE" = brain ]; then\n    brain_old_ifs=$IFS'
    assert text.count(marker) == 1
    return text[text.index(marker) :]


def test_top_key_copy_unset_and_sbox_fd3_wire_never_export_or_echo_keys() -> None:
    text = source("entrypoint.sh")
    assert text.index("set +x") < text.index("_trader_current=")
    assert text.index("unset _trader_current _trader_next") < text.index("_trader_current=")
    assert text.index("unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT") < text.index("set -eu")
    assert "export _trader" not in text
    assert "3<<SBOX_KEY_PAYLOAD &\ncurrent=${_trader_current}\nnext=${_trader_next}" in text
    assert "env --default-signal=INT,QUIT -i" in text
    assert "printf '%s\\n' \"$_trader_current\"" not in text


def test_keyless_vps_and_brain_roles_copy_no_vault_key_and_close_supervisor_fd3() -> None:
    # P6R-08 (SI9 single key custody): only trader-sbox holds keys; Core takes none.
    text = source("entrypoint.sh")
    vps = _vps_and_brain_part(text)
    for retired in ("_trader_current", "_trader_next", "VAULT_PAYLOAD", "${TRADER_VAULT_KEY"):
        assert retired not in vps, retired
    assert vps.index("unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT") < vps.index("env -i")
    assert "--serve $supervisor_option 3<&- &" in vps
    assert "trader-vault" not in text
    assert "for name in state backups; do" in text
    assert "/data/vault" not in vps.replace("no /data/vault is ever created", "")


def test_actual_dash_keyless_prefix_drops_a_stray_key_name_before_any_child() -> None:
    vps = _vps_and_brain_part(source("entrypoint.sh"))
    drop = "unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT\n"
    assert vps.count(drop) == 1
    program = (
        "import json, os\n"
        "try:\n    os.fstat(3)\n    fd3 = True\n"
        "except OSError:\n    fd3 = False\n"
        "print(json.dumps({'key_env': sorted(k for k in os.environ"
        " if k.startswith('TRADER_VAULT_KEY')), 'fd3': fd3}))\n"
    )
    script = drop + shlex.quote(sys.executable) + " -I -c " + shlex.quote(program) + " 3<&-\n"
    result = run_bounded(
        ["/bin/dash", "-c", script],
        timeout_s=5,
        env={
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "TRADER_VAULT_KEY": "tvk1.synthetic-stray-name",
            "TRADER_VAULT_KEY_NEXT": "synthetic-next",
        },
        text=False,
        cwd=None,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    assert json.loads(result.stdout) == {"key_env": [], "fd3": False}
    assert b"synthetic-stray-name" not in result.stdout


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
        "portal_tls.py",
        "supervisor.py",
        "supervisor_image.py",
        "wrappers.sh",
        "health.sh",
        "sbox_health.py",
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
    assert {"brain_account_operations.py", "safebox_state.py", "portal_tls.py"} <= set(copied)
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
        [
            "COPY",
            "--chmod=0644",
            "portal_tls.py",
            "safebox_state.py",
            "safebox_tls.py",
            "safebox_web.py",
            "sbox_release.py",
            "sbox_tls_control.py",
            "/usr/local/lib/trader-vps/",
        ]
    ]
    assert "    groupadd --gid 1012 sbweb; \\" in docker
    assert (
        "    useradd --uid 1012 --gid 1012 --home-dir / --no-create-home"
        " --shell /usr/sbin/nologin sbweb; \\" in docker
    )
    assert "    usermod --password '*' sbweb; \\" in docker
    assert (docker.count("--uid 1012"), docker.count("--gid 1012")) == (1, 2)
    assert not _dockerignore_excludes("safebox_web.py")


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
    body = text.split("for name in state backups; do", 1)[1].split(
        "if [ -L /run/trader-core ]; then", 1
    )[0]
    assert "fail " not in body
    assert 'if [ -L "$path" ]' in body
    assert "product stays HELD" in body
    assert "continue" in body
    assert text.index('set_owner_mode "$WORK_DIR" 0:1005 750') < text.index(
        "for name in state backups; do"
    )
    assert 'set_owner_mode "$path" 1001:1001 700' in body
    assert 'fail "supervisor control path is a symbolic link"' in text


# --- AUTOSTART in the P6 image (P6R-08; AUTOSTART-SERVICES-20261123) -----------------------------


def test_p6_image_embeds_the_reviewed_autostart_hook_after_the_supervised_ssh_child() -> None:
    text = source("entrypoint.sh")
    body = "autostart_services() {\n" + source("autostart-services.sh") + "}\n"
    assert text.count(body) == 1  # Byte-identical to the reviewed 0.1.2-autostart.1 hook.
    call = text.index("\n    autostart_services\n")
    assert text.count("autostart_services\n") == 1
    assert text.index("SUPERVISOR_PID=$!\n") < text.index(body) < call
    assert call < text.index('if wait "$SUPERVISOR_PID"')
    guard = text.rindex('if [ "$ROLE" = vps ]; then\n', 0, call)
    assert "fi\n" not in text[guard:call].replace("    fi\n", "")


def test_p6_image_creates_only_an_absent_boot_log_as_a_regular_trader_file() -> None:
    text = source("entrypoint.sh")
    create = 'install -m 600 -o "$TRADER_UID" -g "$TRADER_UID" /dev/null "$DATA_DIR/boot.log"'
    guard = '[ ! -e "$DATA_DIR/boot.log" ] && [ ! -L "$DATA_DIR/boot.log" ]'
    assert text.count(create) == text.count(guard) == 1
    assert text.index('set_owner_mode "$DATA_DIR" 0:0 755') < text.index(guard)
    assert text.index(guard) < text.index(create) < text.index("\n    autostart_services\n")


def test_stop_terms_the_trader_data_services_before_the_supervisor_grace() -> None:
    stop = function(source("entrypoint.sh"), "on_stop")
    term = stop.index("as_trader sh -c 'kill -s TERM -- -1' 2>/dev/null || :")
    assert stop.index("STOP_SIGNAL=$1") < term < stop.index('kill -s TERM "$SUPERVISOR_PID"')
    assert stop.rindex('if [ "$ROLE" = vps ]; then', 0, term) < term


@pytest.mark.parametrize("log", ["absent", "present", "symlink"])
def test_actual_dash_p6_autostart_block_creates_the_log_and_starts_both_services(
    tmp_path: Path, log: str
) -> None:
    """Actual dash mechanics at the tester UID; not native root-drop or RouterOS acceptance."""
    text = source("entrypoint.sh")
    begin = text.index("autostart_services() {\n")
    block = text[begin : text.index("supervisor_rc=\n", begin)].replace(
        "/data/", '"$_AUTO_TEST_DATA"/'
    )
    data = tmp_path / "data"
    for name, script in (("recorder", "start-recorder.sh"), ("archive", "start-venues.sh")):
        (data / name).mkdir(parents=True)
        marker = shlex.quote(str(tmp_path / (name + ".started")))
        content = f"#!/bin/sh\nprintf started >{marker}\n"
        (data / name / script).write_text(content, encoding="utf-8")
        (data / name / script).chmod(0o755)
    target = tmp_path / "foreign-target"
    target.write_text("", encoding="utf-8")
    if log == "present":
        (data / "boot.log").write_text("earlier start\n", encoding="utf-8")
        (data / "boot.log").chmod(0o600)
    elif log == "symlink":
        (data / "boot.log").symlink_to(target)
    script = (
        "set -eu\nROLE=vps\nSTOP_SIGNAL=\nTRADER_UID=$(id -u)\n"
        "DATA_DIR=" + shlex.quote(str(data)) + "\n"
        "warn() { printf 'WARN %s\\n' \"$*\" >&2; }\n"
        'as_trader() { "$@"; }\n' + block + "wait\n"
    )
    result = run_bounded(
        ["/bin/dash", "-c", script],
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
        env={"PATH": "/usr/bin:/bin", "_AUTO_TEST_DATA": str(data)},
        text=False,
        cwd=None,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    for name in ("recorder", "archive"):
        assert (tmp_path / (name + ".started")).read_text(encoding="utf-8") == "started"
    boot = data / "boot.log"
    if log == "symlink":
        assert boot.is_symlink()  # Root never follows or replaces a planted link.
        logged = target.read_text(encoding="utf-8")
    else:
        assert not boot.is_symlink()
        assert stat.S_IMODE(boot.stat().st_mode) == 0o600
        assert boot.stat().st_uid == os.getuid()
        logged = boot.read_text(encoding="utf-8")
    assert logged.startswith("earlier start\n" if log == "present" else "starting recorder")
    assert "starting recorder and history services as trader\n" in logged
    assert logged.count("service start returned:") == 2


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


def test_part_a_image_excludes_workshop_identities_and_modules() -> None:
    docker = source("Dockerfile")
    for uid in (1011, 1210):
        assert f"--uid {uid}" not in docker
        assert f"--gid {uid}" not in docker
    assert "adv12_keyowner.py" not in _copy_sources()
    assert "adv12_pins.py" not in _copy_sources()
    assert _dockerignore_excludes("adv12_keyowner.py")
    assert _dockerignore_excludes("adv12_pins.py")
    assert "--uid 1010" in docker
    assert "--uid 1012" in docker


def test_entrypoint_refuses_removed_workshop_before_starting_external_commands() -> None:
    text = source("entrypoint.sh")
    prefix = text[: text.index('if [ "$ROLE" = sbox ]; then\n')] + "exit 0\n"
    captured = run_bounded(
        ["/bin/dash", "-c", prefix], cwd=ROOT, env={"PATH": "", "ROLE": "workshop"}, timeout_s=30
    )
    assert captured.returncode == 78
    assert captured.stdout == ""
    assert captured.stderr == ""
