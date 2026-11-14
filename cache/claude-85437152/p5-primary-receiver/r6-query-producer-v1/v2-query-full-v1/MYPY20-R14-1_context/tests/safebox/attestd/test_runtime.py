"""Startup controls; synthetic ports never ACK or claim a production source.

The ordinary cohort is UID1000. Supplemental --root-listener executes the NEW
listener code under the actual IMAGE numeric uid/gid/capability wrapper and
measures SO_PEERCRED. It proves kernel/listener custody ONLY, not release/venv,
charter/attest/account producers, provider sign-in or target/phase acceptance.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd import runtime as owner
from trader_safebox.attestd.helper_client import HelperClient
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from trader_safebox import wire
    from trader_safebox.attestd.execution import AccountBinding
    from trader_safebox.attestd.protocol import BoundCall
    from trader_safebox.attestd.spawn_profile import LaunchProfile


class MissingProducers:
    """Declared unit wiring object: every operation fails, never a success/ACK double."""

    async def charter_core(self) -> bytes:
        raise owner.StartupHeldError(owner.StartupCode.INPUTS)

    async def submit(self, frame: wire.AttestFrame) -> bool:
        del frame
        raise owner.StartupHeldError(owner.StartupCode.INPUTS)

    async def bind(self, profile: LaunchProfile, account_id: str) -> AccountBinding:
        del profile, account_id
        raise owner.StartupHeldError(owner.StartupCode.INPUTS)

    async def for_call(self, call: BoundCall) -> AccountBinding:
        del call
        raise owner.StartupHeldError(owner.StartupCode.INPUTS)

    async def revalidate(
        self, binding: AccountBinding, profile: LaunchProfile, *, call: BoundCall | None = None
    ) -> AccountBinding:
        del binding, profile, call
        raise owner.StartupHeldError(owner.StartupCode.INPUTS)


def inputs(frame_timeout_ms: int = 1000, cleanup_timeout_ms: int = 15000) -> owner.RuntimeInputs:
    """Explicit synthetic timing values; not a production timing-policy producer."""
    absent = MissingProducers()
    return owner.RuntimeInputs(frame_timeout_ms, cleanup_timeout_ms, absent, absent, absent)


def receipt(**changed: object) -> bytes:
    values: dict[str, object] = {
        "format": 1,
        "sv": "fixture-1",
        "seq": 1,
        "bundle_sha256": "a" * 64,
        "table_sha256": "b" * 64,
    }
    values.update(changed)
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")


def test_actual_official_uid_refuses_before_inherited_fd_or_release_io() -> None:
    assert os.geteuid() == 1000
    for operation in (
        owner.require_identity,
        lambda: owner.adopt_listener(3),
        lambda: owner.release_identity(Path("/opt/brain-sb/fixture-1")),
    ):
        with pytest.raises(owner.StartupHeldError) as caught:
            operation()
        assert caught.value.code is owner.StartupCode.IDENTITY


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["--help"],
        ["--trusted-release", "x", "--listen-fd", "4"],
        ["--trusted-release", "x", "--listen-fd", "3", "--verified"],
    ],
)
def test_entrypoint_accepts_only_fixed_image_argv_and_never_trust_flag(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert owner.main(arguments) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "USAGE_ATTESTD\n"


def test_real_entrypoint_wrong_uid_is_held_without_ready_or_echo(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert owner.main(["--trusted-release", "/opt/brain-sb/fixture-1", "--listen-fd", "3"]) == 78
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == owner.StartupCode.IDENTITY.value + "\n"
    assert "fixture-1" not in captured.err


@pytest.mark.parametrize("value", [0, -1, True, False])
def test_runtime_timing_requires_explicit_positive_finite_integer(value: int) -> None:
    with pytest.raises(owner.StartupHeldError):
        inputs(frame_timeout_ms=value)
    with pytest.raises(owner.StartupHeldError):
        inputs(cleanup_timeout_ms=value)


def test_runtime_rejects_success_shaped_objects_as_trusted_producers() -> None:
    absent = MissingProducers()
    with pytest.raises(owner.StartupHeldError):
        owner.RuntimeInputs(1000, 15000, absent, absent, None)  # type: ignore[arg-type]
    with pytest.raises(owner.StartupHeldError):
        owner.RuntimeInputs(
            frame_timeout_ms=1000,
            helper_cleanup_timeout_ms=15000,
            charter=True,  # type: ignore[arg-type]
            attestation=absent,
            accounts=absent,
        )


def test_actual_composition_uses_one_shared_slot_pool_and_existing_ports() -> None:
    policy, table = inputs(), profiles()
    helper = HelperClient(
        SystemClock(),
        frame_timeout_ms=policy.frame_timeout_ms,
        cleanup_timeout_ms=policy.helper_cleanup_timeout_ms,
    )
    pool = SlotPool(table)
    service = owner._OwnedServer(table, pool, inputs=policy, helper=helper)
    assert service._slots is pool
    assert service._signin is not None
    assert service._signin.uses(pool)
    assert service._attestation is policy.attestation
    assert service._execution is not None
    assert not service.connections


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("format", True),
        ("format", 2),
        ("seq", True),
        ("seq", 0),
        ("seq", 2**63),
        ("sv", "other"),
        ("bundle_sha256", "A" * 64),
        ("table_sha256", "wrong"),
        ("verified", True),
    ],
)
def test_installer_receipt_is_closed_and_strict_data_only(field: str, value: object) -> None:
    with pytest.raises(owner.StartupHeldError):
        owner._receipt(receipt(**{field: value}), Path("/opt/brain-sb/fixture-1"))


def test_receipt_data_does_not_grant_process_or_interpreter_identity() -> None:
    assert owner._receipt(receipt(), Path("/opt/brain-sb/fixture-1")) == (1, "a" * 64, "b" * 64)
    with pytest.raises(owner.StartupHeldError):
        owner._interpreter(Path("/opt/brain-sb/fixture-1"))


def test_duplicate_receipt_fields_are_refused() -> None:
    with pytest.raises(owner.StartupHeldError):
        owner._receipt(
            receipt().replace(b'{"bundle', b'{"format":1,"bundle'), Path("/opt/brain-sb/fixture-1")
        )


def test_official_nonroot_cannot_launch_root_listener_fixture() -> None:
    with pytest.raises(owner.StartupHeldError):
        _root_listener()


async def _uid_listener() -> None:
    owner.require_identity()
    listener = owner.adopt_listener(owner.LISTEN_FD)
    try:
        before = os.fstat(listener.fileno())
        await owner.relisten(listener, timeout_ms=1000)  # Explicit synthetic probe budget only.
        after = os.fstat(listener.fileno())
        assert (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino)
        assert owner._listener_entry().st_uid == 0
        assert not os.get_inheritable(listener.fileno())
        print(  # noqa: T201 - explicit native kernel receipt.
            json.dumps(
                {
                    "control": "UID1120_LISTENER_ONLY",
                    "uid": os.geteuid(),
                    "gid": os.getegid(),
                    "groups": os.getgroups(),
                    "status": "PASS",
                    "listener_inode": after.st_ino,
                    "root_entry_inode": owner._listener_entry().st_ino,
                },
                sort_keys=True,
            )
        )
    finally:
        listener.close()


def _root_listener() -> None:
    if sys.platform != "linux" or os.geteuid() != 0:
        raise owner.StartupHeldError(owner.StartupCode.IDENTITY)
    parent = owner.LISTEN_PATH.parent
    if not parent.exists():
        parent.mkdir(mode=0o711)
        parent.chmod(0o711)
    details = parent.lstat()
    assert stat.S_ISDIR(details.st_mode)
    assert details.st_uid == 0
    assert stat.S_IMODE(details.st_mode) == 0o711
    # Bind refuses ANY existing endpoint. This fixture never removes an unknown
    # socket or touches an account, credential, production state or release slot.
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    owned: os.stat_result | None = None
    try:
        listener.bind(str(owner.LISTEN_PATH))
        os.chown(owner.LISTEN_PATH, 0, owner.BRAINRUN_GID, follow_symlinks=False)
        owner.LISTEN_PATH.chmod(0o660, follow_symlinks=False)
        owned = owner.LISTEN_PATH.lstat()
        listener.listen(16)
        child = os.fork()
        if child == 0:
            if listener.fileno() != owner.LISTEN_FD:
                os.dup2(listener.fileno(), owner.LISTEN_FD, inheritable=True)
                listener.close()
            else:
                inherited = True
                os.set_inheritable(owner.LISTEN_FD, inherited)
            os.execv(  # noqa: S606 - exact IMAGE numeric privilege wrapper; no provider or shell.
                "/usr/bin/setpriv",
                [
                    "/usr/bin/setpriv",
                    "--reuid=1120",
                    "--regid=1120",
                    "--groups=1110",
                    "--no-new-privs",
                    "--bounding-set=-all",
                    "--inh-caps=-all",
                    "--ambient-caps=-all",
                    "--",
                    sys.executable,
                    "-I",
                    "-B",
                    "-c",
                    (
                        "import runpy,sys; sys.path.insert(0,sys.argv[1]); "
                        "sys.argv=['tests.safebox.attestd.test_runtime','--uid-listener']; "
                        "runpy.run_module('tests.safebox.attestd.test_runtime',run_name='__main__')"
                    ),
                    str(Path(__file__).resolve().parents[3]),
                ],
            )
        _, status = os.waitpid(child, 0)
        assert os.WIFEXITED(status)
        assert os.WEXITSTATUS(status) == 0
        assert owner.LISTEN_PATH.lstat().st_ino == owned.st_ino
        print(  # noqa: T201 - explicit native kernel receipt.
            json.dumps(
                {
                    "control": "ROOT_PREBIND_DROP_RELISTEN",
                    "status": "PASS",
                    "scope": "native_listener_kernel_only_no_release_or_producer_acceptance",
                },
                sort_keys=True,
            )
        )
    finally:
        listener.close()
        if owned is not None:
            actual = owner.LISTEN_PATH.lstat()
            if (actual.st_dev, actual.st_ino) == (owned.st_dev, owned.st_ino):
                owner.LISTEN_PATH.unlink()


if __name__ == "__main__":
    if sys.argv[1:] == ["--root-listener"]:
        _root_listener()
    elif sys.argv[1:] == ["--uid-listener"]:
        asyncio.run(_uid_listener())
    else:
        raise SystemExit("explicit native listener mode required")
