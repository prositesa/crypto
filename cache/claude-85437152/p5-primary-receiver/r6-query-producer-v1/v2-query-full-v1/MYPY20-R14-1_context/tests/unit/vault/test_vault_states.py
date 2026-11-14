"""Closed Linux health states on synthetic material; never an actual user vault."""

import errno
import os
import stat
from dataclasses import dataclass
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from trader.admin.vault import filevault as owner
from trader.admin.vault.fileformat import FileKeys, derive
from trader.admin.vault.vaultkey import IntakeProblem, VaultKey
from trader_domain.clock import ManualClock

NAMESPACE = "trader-test-states"


def _keys(value: int) -> FileKeys:
    master = VaultKey(bytes([value]) * 32)
    try:
        return FileKeys(derive(master), None, ())
    finally:
        master.wipe()


@dataclass
class StateWorld:
    directory: Path
    keys: FileKeys

    def health(self, keys: FileKeys | None = None, *, uid: int | None = None) -> owner.VaultHealth:
        return owner.assess(
            str(self.directory),
            self.keys if keys is None else keys,
            expected_uid=os.getuid() if uid is None else uid,
            namespace=NAMESPACE,
        )


@pytest.fixture
def state_world(tmp_path: Path) -> StateWorld:
    base = tmp_path
    assert os.getuid() == 1000
    assert base.stat().st_uid == os.getuid()
    assert stat.S_IMODE(base.stat().st_mode) == 0o700
    directory = base / "states"
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    keys = _keys(1)
    owner.FileVault.create(
        str(directory), keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=ManualClock(100)
    )
    return StateWorld(directory, keys)


@pytest.mark.parametrize("case", list(owner.VaultState))
def test_every_assessment_state_is_real_and_only_the_two_open_states_allow_signing(
    state_world: StateWorld, case: owner.VaultState, monkeypatch: pytest.MonkeyPatch
) -> None:
    primary = state_world.directory / "vault.tv1"
    keys = state_world.keys
    uid = os.getuid()
    if case is owner.VaultState.ABSENT:
        primary.unlink()
    elif case is owner.VaultState.KEY_MISSING:
        keys = FileKeys(None, None, (IntakeProblem.KEY_MISSING,))
    elif case is owner.VaultState.KEY_MALFORMED:
        keys = FileKeys(None, None, (IntakeProblem.KEY_MALFORMED,))
    elif case is owner.VaultState.KEY_WRONG:
        keys = _keys(2)
    elif case in (owner.VaultState.FILE_CORRUPT, owner.VaultState.FORMAT_UNSUPPORTED):
        data = bytearray(primary.read_bytes())
        data[-1 if case is owner.VaultState.FILE_CORRUPT else 0] ^= 1
        primary.unlink()
        primary.write_bytes(data)
        primary.chmod(0o600)
    elif case is owner.VaultState.PERMISSIONS:
        uid += 1
    elif case is owner.VaultState.STORAGE_UNAVAILABLE:

        def unavailable(*_: object, **__: object) -> int:
            raise OSError(errno.EIO, "synthetic-secret-never-echo")

        monkeypatch.setattr(owner, "_open", unavailable)
    elif case is owner.VaultState.OPEN_UNDER_NEXT_KEY:
        keys = FileKeys(None, state_world.keys.current, ())
    health = state_world.health(keys, uid=uid)
    assert health.state is case
    assert health.allows_signing is (
        case in (owner.VaultState.OPEN, owner.VaultState.OPEN_UNDER_NEXT_KEY)
    )
    assert "synthetic-secret-never-echo" not in repr(health)
    assert str(state_world.directory) not in repr(health)
    if health.allows_signing:
        assert health.generation == 1
        assert health.entry_count == 0
    else:
        assert health.generation is None
        assert health.entry_count is None


def test_identical_current_and_next_is_current_first_not_an_automatic_rotation(
    state_world: StateWorld,
) -> None:
    current = state_world.keys.current
    assert current is not None
    both = FileKeys(current, current, ())
    health = state_world.health(both)
    assert health.state is owner.VaultState.OPEN
    assert health.generation == 1


@pytest.mark.parametrize(
    "problem",
    [
        IntakeProblem.KEY_MALFORMED,
        IntakeProblem.FD_NOT_FIFO,
        IntakeProblem.PAYLOAD_LIMIT,
        IntakeProblem.READ_FAILED,
    ],
)
def test_genuine_failed_intake_is_not_relabelled_as_missing(
    state_world: StateWorld, problem: IntakeProblem
) -> None:
    health = state_world.health(FileKeys(None, None, (problem,)))
    assert health.state is owner.VaultState.KEY_MALFORMED
    assert not health.allows_signing


@pytest.mark.parametrize(
    ("directory", "uid", "namespace"),
    [
        ("relative", 1000, NAMESPACE),
        ("/data/../vault", 1000, NAMESPACE),
        ("/data/vault\0", 1000, NAMESPACE),
        ("/data/vault", True, NAMESPACE),
        ("/data/vault", 1000, "synthetic-secret-never-echo!"),
    ],
)
def test_invalid_context_never_raises_or_echoes_the_context(
    directory: str, uid: int, namespace: str
) -> None:
    health = owner.assess(directory, _keys(1), expected_uid=uid, namespace=namespace)
    assert not health.allows_signing
    assert "synthetic-secret-never-echo" not in repr(health)


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(raw=st.binary(max_size=1024))
def test_arbitrary_bounded_file_bytes_never_raise_from_assessment(
    state_world: StateWorld, raw: bytes
) -> None:
    primary = state_world.directory / "vault.tv1"
    primary.unlink()
    primary.write_bytes(raw)
    primary.chmod(0o600)
    health = state_world.health()
    assert type(health) is owner.VaultHealth
    if health.allows_signing:
        # Valid authenticated files are members of the binary domain too.
        assert type(health.generation) is int
        assert type(health.entry_count) is int
    else:
        assert health.generation is None
        assert health.entry_count is None
