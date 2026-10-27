"""Real file-vault CAS batches with caller-owned synthetic values only."""

import errno
import os
import threading
from typing import NoReturn, cast

import pytest

from tests.safebox.vault.test_writer_runtime import World
from tests.safebox.vault.test_writer_runtime import world
from trader_safebox.vault import filevault as owner
from trader_safebox.vault.composition import seal_index_file
from trader_safebox.vault.errors import (
    InvalidNameError,
    SecretWipedError,
    VaultCommitUncertainError,
    VaultGenerationChangedError,
    VaultStorageError,
    VaultUnavailableError,
)
from trader_safebox.vault.secret import Secret

__all__ = ("world",)


def test_batch_swaps_private_and_public_labels_in_one_generation(world: World) -> None:
    for name, value in (
        ("active_private", b"old-private"),
        ("active_public", b"old-public"),
        ("next_private", b"next-private"),
        ("next_public", b"next-public"),
    ):
        world.store(name, value)
    generation = world.vault.generation()
    previous = (world.directory / "vault.tv1").read_bytes()
    with Secret(b"next-private") as private, Secret(b"next-public") as public:
        result = world.vault.batch(
            generation,
            stores=(("active_private", private), ("active_public", public)),
            deletes=("next_private", "next_public"),
        )
        assert not private.is_wiped
        assert not public.is_wiped
        assert private.reveal() == b"next-private"
    assert result == owner.CommitReceipt(generation + 1, committed=True)
    assert world.vault.names() == ("active_private", "active_public")
    assert world.fetch("active_private") == b"next-private"
    assert world.fetch("active_public") == b"next-public"
    assert (world.directory / "vault.tv1.prev").read_bytes() == previous


def test_batch_calls_the_actual_publication_once_with_a_complete_index(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.store("alpha", b"old")
    world.store("bravo", b"old")
    observations: list[tuple[bytes, bytes]] = []
    native = owner._publish

    def observe(ctx: owner._OwnerContext, data: bytes, generation: int) -> None:
        observations.append((world.fetch("alpha"), world.fetch("bravo")))
        native(ctx, data, generation)
        observations.append((world.fetch("alpha"), world.fetch("bravo")))

    monkeypatch.setattr(owner, "_publish", observe)
    with Secret(b"new-a") as alpha, Secret(b"new-b") as bravo:
        world.vault.batch(
            world.vault.generation(), stores=(("alpha", alpha), ("bravo", bravo)), deletes=()
        )
    assert observations == [(b"old", b"old"), (b"new-a", b"new-b")]


def test_stale_batch_refuses_before_entropy_or_publication(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = world.vault.generation()
    world.store("alpha", b"intervening")
    primary = (world.directory / "vault.tv1").read_bytes()
    backup_names = tuple(sorted(path.name for path in (world.directory / "backup").iterdir()))

    def forbidden(_: int) -> bytes:
        raise AssertionError("a stale batch must consume no entropy")

    monkeypatch.setattr(owner, "_owner_nonce", forbidden)
    with Secret(b"replacement") as value:
        with pytest.raises(VaultGenerationChangedError, match=r"^GENERATION_CHANGED$"):
            world.vault.batch(expected, stores=(("alpha", value),), deletes=())
        assert not value.is_wiped
    assert (world.directory / "vault.tv1").read_bytes() == primary
    assert world.fetch("alpha") == b"intervening"
    assert (
        tuple(sorted(path.name for path in (world.directory / "backup").iterdir())) == backup_names
    )


@pytest.mark.parametrize(
    "case",
    [
        "bool",
        "negative",
        "overflow",
        "list_stores",
        "list_deletes",
        "duplicate_store",
        "duplicate_delete",
        "overlap",
        "foreign_secret",
        "bad_name",
    ],
)
def test_invalid_batch_shape_refuses_before_native_lock(
    world: World, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("invalid batch reached filesystem owner")

    monkeypatch.setattr(owner, "_load_owner_current", forbidden)
    with Secret(b"public-canary") as value:
        expected: object = world.vault.generation()
        stores: object = (("alpha", value),)
        deletes: object = ()
        if case in {"bool", "negative", "overflow"}:
            expected = {"bool": True, "negative": -1, "overflow": 2**64}[case]
        elif case == "list_stores":
            stores = [("alpha", value)]
        elif case == "list_deletes":
            deletes = []
        elif case == "duplicate_store":
            stores = (("alpha", value), ("alpha", value))
        elif case == "duplicate_delete":
            deletes = ("bravo", "bravo")
        elif case == "overlap":
            deletes = ("alpha",)
        elif case == "foreign_secret":
            stores = (("alpha", b"not-an-owned-secret"),)
        elif case == "bad_name":
            stores = (("BAD_NAME", value),)
        error = InvalidNameError if case == "bad_name" else VaultUnavailableError
        with pytest.raises(error):
            world.vault.batch(
                cast("int", expected),
                stores=cast("tuple[tuple[str, Secret], ...]", stores),
                deletes=cast("tuple[str, ...]", deletes),
            )
        assert not value.is_wiped


def test_second_value_failure_never_publishes_the_first_change(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.store("alpha", b"old-a")
    world.store("bravo", b"old-b")
    primary = (world.directory / "vault.tv1").read_bytes()

    def forbidden(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("a partially prepared batch reached publication")

    monkeypatch.setattr(owner, "_publish", forbidden)
    with Secret(b"new-a") as alpha, Secret(b"new-b") as bravo:
        bravo.wipe()
        with pytest.raises(SecretWipedError):
            world.vault.batch(
                world.vault.generation(), stores=(("alpha", alpha), ("bravo", bravo)), deletes=()
            )
        assert not alpha.is_wiped
    assert (world.directory / "vault.tv1").read_bytes() == primary
    assert world.fetch("alpha") == b"old-a"
    assert world.fetch("bravo") == b"old-b"


def test_empty_and_missing_delete_batch_are_noop_at_maximum_generation(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened = world.vault._read()
    maximum = 2**64 - 1
    data = seal_index_file(
        opened[2], opened[1], maximum, 100, os.urandom, expected_namespace=world.vault.namespace
    )
    primary = world.directory / "vault.tv1"
    primary.unlink()
    primary.write_bytes(data)
    primary.chmod(0o600)

    def forbidden(_: int) -> bytes:
        raise AssertionError("no-op or exhausted generation consumed entropy")

    monkeypatch.setattr(owner, "_owner_nonce", forbidden)
    assert world.vault.batch(maximum, stores=(), deletes=()) == owner.CommitReceipt(
        maximum, committed=False
    )
    assert world.vault.batch(maximum, stores=(), deletes=("absent",)) == owner.CommitReceipt(
        maximum, committed=False
    )
    with Secret(b"new") as value, pytest.raises(VaultStorageError):
        world.vault.batch(maximum, stores=(("alpha", value),), deletes=())
    assert (world.directory / "vault.tv1").read_bytes() == data


def test_batch_retains_only_ten_managed_generation_backups(world: World) -> None:
    for number in range(12):
        with Secret(str(number).encode("ascii")) as value:
            previous = world.vault.generation()
            receipt = world.vault.batch(previous, stores=(("alpha", value),), deletes=())
        assert receipt == owner.CommitReceipt(previous + 1, committed=True)
    assert len(tuple((world.directory / "backup").iterdir())) == 10
    assert world.fetch("alpha") == b"11"


def test_uncertain_batch_publication_is_never_compensated(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.store("alpha", b"old-a")
    world.store("bravo", b"old-b")
    native = owner._w_replace

    def replace_then_fail(
        src: str, dst: str, *, src_dir_fd: int | None = None, dst_dir_fd: int | None = None
    ) -> None:
        native(src, dst, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
        if dst == "vault.tv1":
            raise OSError(errno.EIO, "public synthetic post-replace failure")

    monkeypatch.setattr(owner, "_w_replace", replace_then_fail)
    with Secret(b"new-a") as alpha, Secret(b"new-b") as bravo:
        with pytest.raises(VaultCommitUncertainError):
            world.vault.batch(
                world.vault.generation(), stores=(("alpha", alpha), ("bravo", bravo)), deletes=()
            )
        assert not alpha.is_wiped
        assert not bravo.is_wiped
    assert world.fetch("alpha") == b"new-a"
    assert world.fetch("bravo") == b"new-b"


def test_two_actual_writer_locks_admit_only_one_cas_batch(world: World) -> None:
    expected = world.vault.generation()
    ready = threading.Barrier(2)
    outcomes: list[tuple[str, bytes]] = []

    def writer(value: bytes) -> None:
        vault = world.reopen(real_clock=True)
        with Secret(value) as secret:
            ready.wait(timeout=5)
            try:
                vault.batch(expected, stores=(("alpha", secret), ("bravo", secret)), deletes=())
            except VaultGenerationChangedError:
                outcomes.append(("conflict", value))
            else:
                outcomes.append(("committed", value))

    threads = [
        threading.Thread(target=writer, args=(value,), daemon=True) for value in (b"one", b"two")
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=6)
    assert all(not thread.is_alive() for thread in threads)
    assert sorted(kind for kind, _ in outcomes) == ["committed", "conflict"]
    winner = next(value for kind, value in outcomes if kind == "committed")
    assert world.vault.generation() == expected + 1
    assert world.fetch("alpha") == winner
    assert world.fetch("bravo") == winner
