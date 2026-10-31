"""Real journal/permit files; installation/native/HUMAN/channel leaves are DATA.

No native Core1001/Root mount/HELLO authentication/approved installation or
SafeBox transport acceptance is claimed by these unit controls.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import Channel, connect, hello
from tests.unit.service.test_brain_account_context import IdentityData
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Explicit shared actual-file DATA ownership profile.
from tests.unit.service.test_brain_account_status import rig
from tests.unit.service.test_brain_account_status import status_files as status_files  # noqa: PLC0414 -- Actual protected permit fixture; no production mount authority.
from tests.unit.service.test_brain_installation import _projection
from trader.sys.service import brain_installation as reader
from trader.sys.service.brain_status_current import (
    CoreStatusCurrentProducer,
    StatusCurrentUnavailableError,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.unit.service.test_brain_account_status import Rig


class InstalledData:
    """Fixed-reader native leaves replaced by labelled installation DATA only."""

    def __init__(self, path: Path, value: Rig, patch: pytest.MonkeyPatch) -> None:
        self.path, self.reads = path, 0
        self.value = _projection()
        kernel = IdentityData().measure()
        self.value.update(
            boot_id=kernel.boot_id,
            time_namespace=kernel.time_namespace,
            published_mono_ns=value.clock.monotonic_ns(),
        )
        rows = cast("list[dict[str, object]]", self.value["observations"])
        row = next(row for row in rows if row["provider_id"] == P.value)
        row.update(
            tree_sha256=hello().tree_sha256,
            tree_pin_sha256=hello().tree_sha256,
            measured_mono_ns=value.clock.monotonic_ns(),
        )
        self.value["observations"] = [row]
        self.write()
        mount = path.with_suffix(".mountinfo")
        mount.write_bytes(b"1 2 0:3 / /run/trader-brain-installed ro - tmpfs none ro\n")
        patch.setattr(reader, "MOUNTINFO", mount)
        patch.setattr(reader, "_boot_id", lambda: kernel.boot_id)
        patch.setattr(reader, "_time_namespace", lambda: kernel.time_namespace)
        patch.setattr(reader, "_protected_projection", self.read)

    def write(self) -> None:
        self.path.write_bytes(canonical_bytes(self.value) + b"\n")

    def read(self) -> bytes:
        self.reads += 1
        return self.path.read_bytes()

    def release(self) -> None:
        cast("dict[str, object]", self.value["release"])["seq"] = 8
        cast("list[dict[str, object]]", self.value["observations"])[0]["seq"] = 8
        self.write()


@pytest.fixture
def current_data(
    status_files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[Rig, CoreStatusCurrentProducer, InstalledData]]:
    with rig(tmp_path, status_files) as value:
        value.clock.advance_ns(301 * NS_PER_S)
        value.verify()
        data = InstalledData(tmp_path / "installation-DATA.json", value, monkeypatch)
        yield value, CoreStatusCurrentProducer(value.runtime, value.publisher), data


def test_actual_pending_owner_measured_bytes_and_hello_bind_without_journal_effects(
    current_data: tuple[Rig, CoreStatusCurrentProducer, InstalledData],
) -> None:
    value, producer, data = current_data
    intent = value.runtime.pending_status(value.current, value.sid)
    assert intent is not None
    before, permit = value.journal.replay(), value.path.read_bytes()
    result = producer.current(value.current, intent)
    assert (result.cli_version, result.tree_sha256, result.runner_uid) == (
        hello().cli_version,
        hello().tree_sha256,
        value.current.peer_uid,
    )
    assert (result.operation_id, result.context_sha256, result.start_nonce) == (
        intent.operation_id,
        intent.context_sha256,
        intent.start_nonce,
    )
    assert result.release == canonical_bytes(data.value["release"])
    assert result.installation_sha256 == hashlib.sha256(data.path.read_bytes()).hexdigest()
    assert data.reads == 1
    producer.revalidate(result)
    assert data.reads == 2
    assert value.journal.replay() == before
    assert value.path.read_bytes() == permit


@pytest.mark.parametrize(
    "changed", ["boot_id", "time_namespace", "tree", "cli_version", "absent", "stale"]
)
def test_wrong_or_stale_observation_cannot_be_replaced_by_desired_spec(
    current_data: tuple[Rig, CoreStatusCurrentProducer, InstalledData],
    changed: str,
) -> None:
    value, producer, data = current_data
    intent = value.runtime.pending_status(value.current, value.sid)
    assert intent is not None
    row = cast("list[dict[str, object]]", data.value["observations"])[0]
    if changed in {"boot_id", "time_namespace"}:
        data.value[changed] = (
            "ffffffff-ffff-ffff-ffff-ffffffffffff" if changed == "boot_id" else "time:[9]"
        )
    elif changed == "tree":
        row["tree_sha256"] = row["tree_pin_sha256"] = "0" * 64
    elif changed == "cli_version":
        row["cli_version"] = "999.0.0"
    elif changed == "absent":
        data.value["observations"] = []
    else:
        data.value["published_mono_ns"] = row["measured_mono_ns"] = 0
    data.write()
    with pytest.raises(StatusCurrentUnavailableError, match=r"^STATUS_CURRENT_UNAVAILABLE$"):
        producer.current(value.current, intent)


def test_replaced_release_refuses_retained_record_and_same_hello_new_record_is_bound(
    current_data: tuple[Rig, CoreStatusCurrentProducer, InstalledData],
) -> None:
    value, producer, data = current_data
    intent = value.runtime.pending_status(value.current, value.sid)
    assert intent is not None
    first = producer.current(value.current, intent)
    data.release()
    with pytest.raises(StatusCurrentUnavailableError):
        producer.revalidate(first)
    second = producer.current(value.current, intent)
    assert first.release != second.release
    assert first.tree_sha256 == second.tree_sha256
    producer.revalidate(second)


def test_caller_copies_and_another_producer_are_not_owned_proof(
    current_data: tuple[Rig, CoreStatusCurrentProducer, InstalledData],
) -> None:
    value, producer, _data = current_data
    intent = value.runtime.pending_status(value.current, value.sid)
    assert intent is not None
    with pytest.raises(StatusCurrentUnavailableError):
        producer.current(value.current, replace(intent))
    result = producer.current(value.current, intent)
    for owner, record in (
        (producer, replace(result)),
        (CoreStatusCurrentProducer(value.runtime, value.publisher), result),
    ):
        with pytest.raises(StatusCurrentUnavailableError):
            owner.revalidate(record)


@pytest.mark.parametrize("when", ["before", "during"])
def test_actual_session_replacement_retires_permit_and_refuses_old_proof(
    current_data: tuple[Rig, CoreStatusCurrentProducer, InstalledData],
    monkeypatch: pytest.MonkeyPatch,
    when: str,
) -> None:
    value, producer, data = current_data
    intent = value.runtime.pending_status(value.current, value.sid)
    assert intent is not None
    result = producer.current(value.current, intent)

    def retire() -> None:
        value.runtime.detach(value.current)
        connect(value.runtime, Channel(value.journal))

    if when == "before":
        retire()
    else:

        def read_then_retire() -> bytes:
            retained = data.read()
            retire()
            return retained

        monkeypatch.setattr(reader, "_protected_projection", read_then_retire)
    with pytest.raises(StatusCurrentUnavailableError):
        producer.revalidate(result)
    assert not value.path.exists()


def test_actual_permit_replacement_blocks_code_identity_even_with_same_hello(
    current_data: tuple[Rig, CoreStatusCurrentProducer, InstalledData],
) -> None:
    value, producer, _data = current_data
    intent = value.runtime.pending_status(value.current, value.sid)
    assert intent is not None
    result = producer.current(value.current, intent)
    replacement = value.path.with_suffix(".replacement")
    replacement.write_bytes(value.path.read_bytes() + b" ")
    replacement.chmod(value.path.stat().st_mode & 0o7777)
    replacement.replace(value.path)
    with pytest.raises(StatusCurrentUnavailableError):
        producer.revalidate(result)


def test_missing_native_projection_and_unbound_owner_remain_unavailable(
    current_data: tuple[Rig, CoreStatusCurrentProducer, InstalledData],
) -> None:
    value, producer, data = current_data
    intent = value.runtime.pending_status(value.current, value.sid)
    assert intent is not None
    data.path.unlink()
    with pytest.raises(StatusCurrentUnavailableError):
        producer.current(value.current, intent)
    foreign = type(value.publisher)(value.journal, value.clock, IdentityData())
    with pytest.raises(StatusCurrentUnavailableError):
        CoreStatusCurrentProducer(value.runtime, foreign)
