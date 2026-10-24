"""SI6A admission mechanics with synthetic tree pins, never a release/IMAGE assertion."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from threading import Barrier
from typing import cast

import pytest

from trader_safebox.attestd.slots import Lease, SlotPool, SlotRefusedError
from trader_safebox.attestd.spawn_profile import ProfileTable, load_profiles

DATA = Path(__file__).parents[3] / "src/trader_safebox/attestd/data/deciders.toml"


def profiles() -> ProfileTable:
    raw = DATA.read_bytes()
    assert raw.count(b'tree_sha256 = ""') == 4
    # Synthetic fixture only: no actual installed tree or signature is claimed.
    return load_profiles(raw.replace(b'tree_sha256 = ""', b'tree_sha256 = "' + b"a" * 64 + b'"'))


def test_exact_host_three_and_provider_one_are_authoritative() -> None:
    table = profiles()
    pool = SlotPool(table)
    names = [row.provider for row in table.profiles]
    held = [pool.acquire(name) for name in names[:3]]
    with pytest.raises(SlotRefusedError, match="occupied"):
        pool.acquire(names[3])
    assert pool.snapshot().total == 3
    pool.release(held.pop())
    held.append(pool.acquire(names[3]))
    for lease in held:
        pool.release(lease)
    assert pool.snapshot().total == 0
    assert all(count == 0 for _, count in pool.snapshot().providers)
    first = pool.acquire(names[0])
    with pytest.raises(SlotRefusedError, match="occupied"):
        pool.acquire(names[0])
    pool.release(first)


@pytest.mark.parametrize("invalid", ["", "foreign_cli", None, True, 1])
def test_an_unknown_provider_cannot_get_a_separate_counter(invalid: object) -> None:
    pool = SlotPool(profiles())
    with pytest.raises(SlotRefusedError, match="unknown"):
        pool.acquire(cast("str", invalid))
    assert pool.snapshot().total == 0


def test_duplicate_foreign_and_copied_receipts_cannot_underflow_capacity() -> None:
    table = profiles()
    pool = SlotPool(table)
    other = SlotPool(table)
    lease = pool.acquire("grok_cli")
    for target, receipt in ((other, lease), (pool, replace(lease))):
        with pytest.raises(SlotRefusedError):
            target.release(receipt)
        assert pool.snapshot().total == 1
        assert other.snapshot().total == 0
    pool.release(lease)
    with pytest.raises(SlotRefusedError, match="inactive"):
        pool.release(lease)
    assert pool.snapshot().total == 0
    renewed = pool.acquire("grok_cli")
    with pytest.raises(SlotRefusedError):
        pool.release(lease)
    assert pool.snapshot().total == 1
    pool.release(renewed)


def test_a_constructed_receipt_has_no_capacity_authority() -> None:
    pool = SlotPool(profiles())
    with pytest.raises(SlotRefusedError, match="inactive"):
        pool.release(Lease("grok_cli"))
    assert pool.snapshot().total == 0


def test_release_uses_the_original_counter_not_mutable_receipt_metadata() -> None:
    pool = SlotPool(profiles())
    lease = pool.acquire("grok_cli")
    object.__setattr__(lease, "provider", "codex_cli")
    pool.release(lease)
    assert pool.snapshot().total == 0
    assert all(count == 0 for _, count in pool.snapshot().providers)
    renewed = pool.acquire("codex_cli")
    with pytest.raises(SlotRefusedError, match="occupied"):
        pool.acquire("codex_cli")
    pool.release(renewed)


def test_counts_are_immutable_snapshots_not_live_mutable_maps() -> None:
    pool = SlotPool(profiles())
    state = pool.snapshot()
    with pytest.raises(FrozenInstanceError):
        state.total = 9  # type: ignore[misc]
    lease = pool.acquire("grok_cli")
    assert state.total == 0
    assert pool.snapshot().total == 1
    pool.release(lease)


def test_atomic_host_acquisition_admits_three_of_four_simultaneous_providers() -> None:
    table = profiles()
    pool = SlotPool(table)
    barrier = Barrier(4)

    def acquire(name: str) -> Lease | None:
        barrier.wait()
        try:
            return pool.acquire(name)
        except SlotRefusedError:
            return None

    with ThreadPoolExecutor(max_workers=4) as executor:
        receipts = list(executor.map(acquire, (row.provider for row in table.profiles)))
    assert sum(receipt is not None for receipt in receipts) == 3
    assert pool.snapshot().total == 3
    for receipt in receipts:
        if receipt is not None:
            pool.release(receipt)
    assert pool.snapshot().total == 0


def test_another_listener_must_share_the_same_admission_domain() -> None:
    table = profiles()
    pool = SlotPool(table)
    assert pool.matches(table)
    assert not pool.matches(replace(table, profiles=table.profiles[:1]))
