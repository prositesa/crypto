"""B8 real private FD/fsync publication tests, not CoreUID1001/IMAGE or feed authenticity proof."""

import asyncio
import hashlib
import os
import stat
from pathlib import Path

import pytest

from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Explicit scoped pytest fixture re-export.
from tests.unit.brain.test_pack_builder import COUNTS, CUT, Facts, built
from tests.unit.brain.test_runtime import owner
from tests.unit.service.brain_status_fixture import (
    owned_status_files as account_context_files,  # noqa: F401 -- Non-autouse actual-files DATA fixture.
)
from tests.unit.service.test_app import settings_at
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.pack import PackBuilder, PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.sys.service import brain
from trader.sys.service import brain_packs as files
from trader.sys.service.brain import BrainService
from trader.sys.service.server import BrainServer
from trader_domain.brain_pack import MAX_PACK_BYTES, pack_bytes
from trader_domain.clock import ManualClock


def test_native_atomic_pack_reopens_exact_hashes_and_duplicate_never_replaces(
    tmp_path: Path,
) -> None:
    pack = built(Facts())
    digest = pack.content_sha256()
    path = tmp_path / (digest + ".json")
    with files.PackStore(tmp_path) as store:
        first = store.put(pack)
        inode = path.stat().st_ino
        assert first.content_sha256 == digest
        assert first.file_sha256 == hashlib.sha256(pack_bytes(pack)).hexdigest()
        assert first.pack_ref == pack.pack_ref
        assert store.get(digest) == pack
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert path.stat().st_nlink == 1
        assert store.put(pack) == first
        assert path.stat().st_ino == inode
        assert sorted(p.name for p in tmp_path.iterdir()) == [digest + ".json"]
    with files.PackStore(tmp_path) as restored:
        loaded = restored.get(digest)
        assert loaded is not None
        assert pack_bytes(loaded) == pack_bytes(pack)
    with pytest.raises(files.PackStoreError):
        store.get(digest)


@pytest.mark.parametrize(
    "attack", ["symlink", "hardlink", "mode", "directory", "wrong_json", "oversize", "noncanonical"]
)
def test_existing_foreign_or_invalid_object_is_never_repaired(tmp_path: Path, attack: str) -> None:
    directory = tmp_path / "packs"
    directory.mkdir(mode=0o700)
    pack = built(Facts())
    digest = pack.content_sha256()
    path = directory / (digest + ".json")
    victim = tmp_path / "victim"
    victim.write_bytes(b"private-synthetic-victim")
    victim.chmod(0o600)
    if attack == "symlink":
        path.symlink_to(victim)
    elif attack == "hardlink":
        os.link(victim, path)
    elif attack == "directory":
        path.mkdir(mode=0o700)
    else:
        body = pack_bytes(pack)
        if attack == "wrong_json":
            body = b"{}"
        elif attack == "oversize":
            body = b"x" * (MAX_PACK_BYTES + 1)
        elif attack == "noncanonical":
            body += b"\n"
        path.write_bytes(body)
        path.chmod(0o644 if attack == "mode" else 0o600)
    before = path.lstat()
    original = None if stat.S_ISDIR(before.st_mode) else path.read_bytes()
    with files.PackStore(directory) as store:
        with pytest.raises(files.PackStoreError):
            store.put(pack)
        assert store.broken
        assert path.lstat().st_ino == before.st_ino
        if original is not None:
            assert path.read_bytes() == original
        assert victim.read_bytes() == b"private-synthetic-victim"
        assert not any(p.name.startswith(".pack.") for p in directory.iterdir())


def test_directory_replacement_refuses_and_never_deletes_a_foreign_successor(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "packs"
    directory.mkdir(mode=0o700)
    old = tmp_path / "original"
    with files.PackStore(directory) as store:
        directory.rename(old)
        directory.mkdir(mode=0o700)
        sentinel = directory / "foreign"
        sentinel.write_bytes(b"untouched")
        with pytest.raises(files.PackStoreError):
            store.put(built(Facts()))
        assert sentinel.read_bytes() == b"untouched"
        assert list(old.iterdir()) == []


def test_real_directory_flock_excludes_a_second_pack_owner(tmp_path: Path) -> None:
    with files.PackStore(tmp_path) as first:
        with pytest.raises(BlockingIOError):
            files.PackStore(tmp_path)
        assert first.get("a" * 64) is None


def test_fsync_failure_latches_and_cleans_only_its_actual_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pack = built(Facts())

    def failed(_fd: int) -> None:
        raise OSError("synthetic uncertain flush")

    with files.PackStore(tmp_path) as store:
        monkeypatch.setattr(files, "_sync", failed)
        with pytest.raises(files.PackStoreError):
            store.put(pack)
        assert store.broken
        assert list(tmp_path.iterdir()) == []
        with pytest.raises(files.PackStoreError):
            store.get(pack.content_sha256())


def test_foreign_name_collision_is_retained_not_cleaned(tmp_path: Path) -> None:
    foreign = tmp_path / f".pack.{os.getpid()}.1"
    foreign.write_bytes(b"foreign")
    with files.PackStore(tmp_path) as store:
        with pytest.raises(files.PackStoreError):
            store.put(built(Facts()))
        assert foreign.read_bytes() == b"foreign"
        assert list(tmp_path.iterdir()) == [foreign]


@pytest.mark.parametrize("digest", ["../escape", "A" * 64, "g" * 64, "a" * 63])
def test_caller_hash_cannot_be_a_path_or_noncanonical_name(tmp_path: Path, digest: str) -> None:
    with files.PackStore(tmp_path) as store:
        with pytest.raises(files.PackStoreError):
            store.get(digest)
        assert not store.broken
        assert list(tmp_path.iterdir()) == []


def test_forged_frozen_pack_cannot_be_written_but_does_not_poison_an_untouched_owner(
    tmp_path: Path,
) -> None:
    pack = built(Facts())
    object.__setattr__(pack, "as_of_exch_ms", True)
    with files.PackStore(tmp_path) as store:
        with pytest.raises(files.PackStoreError):
            store.put(pack)
        assert not store.broken
        assert list(tmp_path.iterdir()) == []
        store.put(built(Facts()))


def test_service_build_publishes_real_pack_before_return_and_closes_owned_store(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "packs"
    directory.mkdir(mode=0o700)
    journal_directory = tmp_path / "journal"
    journal_directory.mkdir(mode=0o700)
    clock = ManualClock(CUT * 1000000)

    class Log:
        def emit(self, event: str, **fields: str | int | None) -> None:
            pass

    with BrainJournal.open(journal_directory, clock, state_digest=provider_state_digest) as journal:
        store = files.PackStore(directory)
        runtime = owner(journal, clock)
        service = BrainService(
            runtime,
            BrainServer(runtime, path=tmp_path / "brain.sock", socket_gid=os.getegid()),
            journal,
            Log(),
            packs=store,
        )
        # Explicit synthetic market seam; production bind_market requires actual MarketHub.
        service.pack_builder = PackBuilder(Facts(), PackPolicy(COUNTS))
        result = service.build_pack(CUT, ("BTCUSDT",))
        assert result.pack is not None
        assert store.get(result.pack.content_sha256()) == result.pack
        assert runtime.budget.view(runtime.settings.budgets[0].provider_id).hour == 0
        asyncio.run(service.close())
        with pytest.raises(files.PackStoreError):
            store.get(result.pack.content_sha256())
        with pytest.raises(RuntimeError, match="PACK_OWNER_UNAVAILABLE"):
            service.build_pack(CUT, ("BTCUSDT",))


def test_uncertain_directory_fsync_keeps_published_bytes_without_an_ack(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pack = built(Facts())
    original = files._sync

    def fail_directory(descriptor: int) -> None:
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            raise OSError("synthetic directory sync failure")
        original(descriptor)

    with files.PackStore(tmp_path) as store:
        monkeypatch.setattr(files, "_sync", fail_directory)
        with pytest.raises(files.PackStoreError):
            store.put(pack)
        assert store.broken
        assert (tmp_path / (pack.content_sha256() + ".json")).read_bytes() == pack_bytes(pack)
        with pytest.raises(files.PackStoreError):
            store.get(pack.content_sha256())
    monkeypatch.setattr(files, "_sync", original)
    with files.PackStore(tmp_path) as recovered:
        assert recovered.get(pack.content_sha256()) == pack
        assert recovered.put(pack).pack_ref == pack.pack_ref


@pytest.mark.parametrize("failure", [False, True])
@pytest.mark.usefixtures("account_context_files")
def test_production_factory_binds_single_real_pack_owner_and_releases_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, failure: bool
) -> None:
    settings = settings_at(tmp_path)
    clock = ManualClock(CUT * 1000000)
    # Explicit unit composition seams only: real FD owners, no claim UID1001 or
    # IMAGE brainrun provisioning succeeded under the unit runner's native uid.
    monkeypatch.setattr(brain, "_CORE_UID", os.geteuid())
    monkeypatch.setattr(brain, "_native_group", os.getegid)

    class Log:
        def emit(self, event: str, **fields: str | int | None) -> None:
            pass

    def fail(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("synthetic composition failure")

    if failure:
        monkeypatch.setattr(brain, "BrainRuntime", fail)
    directory = settings.bootstrap.data_path() / "brain"
    if failure:
        with pytest.raises(RuntimeError, match="synthetic composition failure"):
            brain.production_brain(settings, clock, Log())
    else:
        service = brain.production_brain(settings, clock, Log())
        with pytest.raises(BlockingIOError):
            files.PackStore(directory / "packs")
        with pytest.raises(JournalBrokenError):
            BrainJournal.open(directory / "journal", clock, state_digest=provider_state_digest)
        asyncio.run(service.close())
    with files.PackStore(directory / "packs") as packs:
        assert packs.get("a" * 64) is None
    with BrainJournal.open(
        directory / "journal", clock, state_digest=provider_state_digest
    ) as journal:
        assert journal.replay() == ()
