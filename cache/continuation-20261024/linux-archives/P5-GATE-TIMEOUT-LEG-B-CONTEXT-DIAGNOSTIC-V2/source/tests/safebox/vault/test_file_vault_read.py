"""New reader only: synthetic encrypted index and private Docker tmpfs files.

Owner/device stat fault tests are controlled metadata stubs, not privileged
native ownership/device proofs. Native files/FIFO/symlinks/modes/links/reads are
real. No actual key/vault/account path or external service is used.
"""

import errno
import inspect
import os
import shutil
import stat
import traceback
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from trader_safebox.vault import entry_payload
from trader_safebox.vault import filevault as reader
from trader_safebox.vault.composition import open_index_file, seal_entry_record, seal_index_file
from trader_safebox.vault.errors import (
    InvalidNameError,
    VaultError,
    VaultFileAbsentError,
    VaultFileCorruptError,
    VaultFormatError,
    VaultKeyMissingError,
    VaultKeyWrongError,
    VaultPermissionError,
    VaultStorageError,
    VaultUnavailableError,
)
from trader_safebox.vault.fileformat import MAX_FILE_BYTES
from trader_safebox.vault.index_codec import make_index
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.subkeys import Subkeys

UID = 1000
NAMESPACE = "trader"
CANARY = "PUBLIC_SYNTHETIC_READER_CANARY_01a16039"


def keys(label: int = 1) -> Subkeys:
    return Subkeys(bytes([label]) * 16, AESGCM(bytes(range(32))), AESGCM(bytes(range(31, -1, -1))))


def sealed(key: Subkeys, generation: int = 7) -> bytes:
    return seal_index_file(
        key,
        make_index(NAMESPACE, ()),
        generation,
        5,
        lambda n: b"n" * n,
        expected_namespace=NAMESPACE,
    )


@pytest.fixture
def directory(tmp_path: Path) -> Iterator[Path]:
    root = tmp_path
    assert os.getuid() == UID
    assert root.stat().st_uid == UID
    assert stat.S_IMODE(root.stat().st_mode) == 0o700
    path = root / ("reader-" + uuid.uuid4().hex)
    path.mkdir(mode=0o700)
    try:
        yield path
    finally:
        assert path.parent == root
        assert path.name.startswith("reader-")
        shutil.rmtree(path)


def write_file(directory: Path, data: bytes, name: str = "vault.tv1") -> Path:
    path = directory / name
    path.write_bytes(data)
    path.chmod(0o600)
    return path


def read(directory: Path, offered: object, namespace: object = NAMESPACE) -> object:
    return reader.read_index(
        str(directory),
        cast("tuple[Subkeys, ...]", offered),
        expected_uid=UID,
        expected_namespace=cast("str", namespace),
    )


def refusal(action: Callable[[], object], error_type: type[VaultError], message: str) -> VaultError:
    with pytest.raises(error_type) as caught:
        action()
    error = caught.value
    assert type(error) is error_type
    assert str(error) == message
    assert error.__context__ is None
    assert error.__cause__ is None
    assert CANARY not in repr(error.args) + "".join(traceback.format_exception(error))
    tb = error.__traceback__
    found = False
    forbidden = {
        "directory",
        "candidates",
        "expected_namespace",
        "expected_uid",
        "error",
        "fd",
        "fds",
        "before",
        "after",
        "chunks",
        "data",
        "keys",
        "namespace",
        "parts",
        "header",
        "index",
        "selected",
    }
    while tb is not None:
        frame = tb.tb_frame
        if frame.f_code.co_filename == reader.__file__:
            found = True
            local = frame.f_locals
            assert frame.f_code.co_freevars == ()
            assert all(n not in local or local[n] is None for n in forbidden)
            assert CANARY not in repr(local)
        tb = tb.tb_next
    assert found
    return error


def test_real_authenticated_read_no_files_created_or_entry_plaintext(directory: Path) -> None:
    key = keys()
    blob = sealed(key)
    write_file(directory, blob)
    before = set(directory.iterdir())
    header, index, selected = reader.read_index(
        str(directory), (key,), expected_uid=UID, expected_namespace=NAMESPACE
    )
    assert header.generation == 7
    assert index.namespace == NAMESPACE
    assert index.entries == ()
    assert selected is not key
    assert selected.index is key.index
    assert selected.entry is key.entry
    assert set(directory.iterdir()) == before
    assert (directory / "vault.tv1").read_bytes() == blob


def test_absent_primary_is_not_missing_ancestor_or_prev_fallback(directory: Path) -> None:
    key = keys()
    write_file(directory, sealed(key), "vault.tv1.prev")
    refusal(lambda: read(directory, (key,)), VaultFileAbsentError, "ABSENT")
    refusal(lambda: read(directory / "missing", (key,)), VaultStorageError, "STORAGE_UNAVAILABLE")
    assert {p.name for p in directory.iterdir()} == {"vault.tv1.prev"}


def test_nonempty_native_authenticated_index_does_not_decrypt_entry(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = keys()
    value = Secret(b"public synthetic entry value")
    try:
        record = seal_entry_record(
            key,
            NAMESPACE,
            "api_token",
            value,
            lambda n: b"e" * n,
            created_utc_ns=1,
            updated_utc_ns=2,
        )
    finally:
        value.wipe()
    index = make_index(NAMESPACE, (record,))
    data = seal_index_file(key, index, 7, 5, lambda n: b"n" * n, expected_namespace=NAMESPACE)
    write_file(directory, data)
    monkeypatch.setattr(
        entry_payload, "open_value", lambda *_a, **_k: pytest.fail("reader decrypted entry")
    )
    result = reader.read_index(
        str(directory), (key,), expected_uid=UID, expected_namespace=NAMESPACE
    )
    assert len(result[1].entries) == len(index.entries) == 1
    assert result[1].entries[0] is not record
    assert all(
        getattr(result[1].entries[0], name) == getattr(record, name)
        for name in ("name", "created_utc_ns", "updated_utc_ns", "nonce", "sealed")
    )
    assert result[1].entries[0].name == "api_token"


def test_reader_ignores_umask_and_uses_later_matching_detached_key(directory: Path) -> None:
    key, wrong = keys(), keys(2)
    write_file(directory, sealed(key))
    original_mask = os.umask(0o777)
    try:
        result = reader.read_index(
            str(directory), (wrong, key), expected_uid=UID, expected_namespace=NAMESPACE
        )
    finally:
        os.umask(original_mask)
    assert result[0].generation == 7
    assert result[2] is not key
    assert result[2].index is key.index
    assert {p.name for p in directory.iterdir()} == {"vault.tv1"}


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "",
        "relative",
        "/vault-test/",
        "/vault-test//a",
        "/vault-test/./a",
        "/vault-test/../a",
        "/vault-test/a\0b",
    ],
)
def test_lexical_path_rejected_before_io(path: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reader, "_open", lambda *_a, **_k: pytest.fail("no I/O for invalid path"))
    refusal(
        lambda: reader.read_index(path, (), expected_uid=UID, expected_namespace=NAMESPACE),
        VaultPermissionError,
        "PERMISSIONS",
    )


@pytest.mark.parametrize("uid", [True, -1, 2**32 - 1, 2**32, "1000"])
def test_native_linux_uid_domain_before_io(uid: object, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reader, "_open", lambda *_a, **_k: pytest.fail("no I/O for invalid uid"))
    refusal(
        lambda: reader.read_index(
            "/vault-test", (), expected_uid=cast("int", uid), expected_namespace=NAMESPACE
        ),
        VaultPermissionError,
        "PERMISSIONS",
    )


def test_pathlike_protocol_is_not_called(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[str] = []

    class Foreign:
        def __fspath__(self) -> str:
            events.append("fspath")
            return CANARY

    monkeypatch.setattr(reader, "_open", lambda *_a, **_k: pytest.fail("no foreign path I/O"))
    refusal(
        lambda: reader.read_index(
            cast("str", Foreign()), (), expected_uid=UID, expected_namespace=NAMESPACE
        ),
        VaultPermissionError,
        "PERMISSIONS",
    )
    assert events == []


@pytest.mark.parametrize("mode", [0o750, 0o1700, 0o2700, 0o4700])
def test_real_final_directory_mode_and_special_bits(directory: Path, mode: int) -> None:
    directory.chmod(mode)
    assert stat.S_IMODE(directory.stat().st_mode) == mode
    refusal(lambda: read(directory, ()), VaultPermissionError, "PERMISSIONS")


def test_real_writable_ancestor_and_final_symlink_refused(directory: Path) -> None:
    child = directory / "child"
    child.mkdir(mode=0o700)
    directory.chmod(0o770)
    refusal(lambda: read(child, ()), VaultPermissionError, "PERMISSIONS")
    directory.chmod(0o700)
    link = directory / "alias"
    link.symlink_to(child, target_is_directory=True)
    refusal(lambda: read(link, ()), VaultPermissionError, "PERMISSIONS")


@pytest.mark.parametrize("mode", [0o640, 0o700, 0o1600, 0o2600, 0o4600])
def test_real_primary_exact_mode_and_special_bits(directory: Path, mode: int) -> None:
    path = write_file(directory, sealed(keys()))
    path.chmod(mode)
    assert stat.S_IMODE(path.stat().st_mode) == mode
    refusal(lambda: read(directory, ()), VaultPermissionError, "PERMISSIONS")


@pytest.mark.parametrize("kind", ["symlink", "fifo", "directory"])
def test_real_primary_symlink_fifo_and_directory_refuse_without_read(
    directory: Path, kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    primary = directory / "vault.tv1"
    if kind == "symlink":
        target = write_file(directory, sealed(keys()), "elsewhere")
        primary.symlink_to(target)
    elif kind == "fifo":
        os.mkfifo(primary, 0o600)
    else:
        primary.mkdir(mode=0o700)
    monkeypatch.setattr(reader, "_read", lambda *_a: pytest.fail("unsafe type was read"))
    refusal(lambda: read(directory, ()), VaultPermissionError, "PERMISSIONS")


def test_real_hardlinked_ciphertext_is_allowed(directory: Path) -> None:
    key = keys()
    primary = write_file(directory, sealed(key))
    os.link(primary, directory / "backup")
    assert primary.stat().st_nlink == 2
    assert (
        reader.read_index(str(directory), (key,), expected_uid=UID, expected_namespace=NAMESPACE)[
            0
        ].generation
        == 7
    )


def altered(info: os.stat_result, **updates: int) -> os.stat_result:
    values = {
        name: getattr(info, name)
        for name in [
            "st_dev",
            "st_ino",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
            "st_uid",
            "st_gid",
            "st_mode",
            "st_nlink",
        ]
    }
    values.update(updates)
    return cast("os.stat_result", SimpleNamespace(**values))


@pytest.mark.parametrize("case", ["root_uid", "root_mode", "file_uid", "file_device"])
def test_controlled_stat_owner_device_faults_are_not_native_privilege_claims(
    directory: Path, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = keys()
    write_file(directory, sealed(key))
    original = reader._fstat
    calls = 0

    def fault(fd: int) -> os.stat_result:
        nonlocal calls
        calls += 1
        info = original(fd)
        if calls == 1 and case == "root_uid":
            return altered(info, st_uid=1234)
        if calls == 1 and case == "root_mode":
            return altered(info, st_mode=stat.S_IFDIR | 0o777)
        if stat.S_ISREG(info.st_mode) and case == "file_uid":
            return altered(info, st_uid=0)
        if stat.S_ISREG(info.st_mode) and case == "file_device":
            return altered(info, st_mode=stat.S_IFCHR | 0o600)
        return info

    monkeypatch.setattr(reader, "_fstat", fault)
    refusal(lambda: read(directory, (key,)), VaultPermissionError, "PERMISSIONS")


@pytest.mark.parametrize("size", [0, 1, 63, MAX_FILE_BYTES])
def test_all_bounded_complete_bad_files_reach_original_parser_once(
    directory: Path, size: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_file(directory, b"\0" * size)
    calls: list[int] = []

    def auth(data: bytes, candidates: tuple[Subkeys, ...], *, expected_namespace: str) -> object:
        calls.append(len(data))
        return open_index_file(data, candidates, expected_namespace=expected_namespace)

    monkeypatch.setattr(reader, "open_index_file", auth)
    refusal(lambda: read(directory, None, None), VaultFileCorruptError, "FILE_CORRUPT")
    assert calls == [size]


def test_pre_stat_oversize_refuses_before_read_or_composition(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_file(directory, b"x" * (MAX_FILE_BYTES + 1))
    monkeypatch.setattr(reader, "_read", lambda *_a: pytest.fail("oversize read"))
    monkeypatch.setattr(reader, "open_index_file", lambda *_a, **_k: pytest.fail("oversize auth"))
    refusal(lambda: read(directory, ()), VaultFileCorruptError, "FILE_CORRUPT")


@pytest.mark.parametrize("chunk_size", [1, 7, 64])
def test_real_repeated_short_reads_and_requested_cap(
    directory: Path, chunk_size: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = keys()
    blob = sealed(key)
    write_file(directory, blob)
    original = reader._read
    requests: list[int] = []

    def short(fd: int, count: int) -> bytes:
        requests.append(count)
        return original(fd, min(count, chunk_size))

    monkeypatch.setattr(reader, "_read", short)
    assert (
        reader.read_index(str(directory), (key,), expected_uid=UID, expected_namespace=NAMESPACE)[
            0
        ].generation
        == 7
    )
    assert len(requests) > 1
    assert max(requests) <= MAX_FILE_BYTES + 1


@pytest.mark.parametrize(
    "case", ["early_eof", "cap_growth", "size_change", "ctime_change", "nlink_change"]
)
def test_controlled_read_and_stat_changes_refuse_before_auth(
    directory: Path, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = keys()
    write_file(directory, sealed(key))
    original_read, original_stat = reader._read, reader._fstat
    file_stats = 0

    def changed_stat(fd: int) -> os.stat_result:
        nonlocal file_stats
        info = original_stat(fd)
        if stat.S_ISREG(info.st_mode):
            file_stats += 1
            if file_stats == 2:
                updates = {
                    "size_change": {"st_size": info.st_size + 1},
                    "ctime_change": {"st_ctime_ns": info.st_ctime_ns + 1},
                    "nlink_change": {"st_nlink": info.st_nlink + 1},
                }
                return altered(info, **updates.get(case, {}))
        return info

    def changed_read(fd: int, count: int) -> bytes:
        if case == "early_eof":
            return b""
        if case == "cap_growth":
            assert count == MAX_FILE_BYTES + 1
            return b"x" * count
        return original_read(fd, count)

    monkeypatch.setattr(reader, "_fstat", changed_stat)
    monkeypatch.setattr(reader, "_read", changed_read)
    monkeypatch.setattr(
        reader, "open_index_file", lambda *_a, **_k: pytest.fail("changed file authenticated")
    )
    refusal(lambda: read(directory, (key,)), VaultFileCorruptError, "FILE_CORRUPT")


def test_real_inplace_mutation_between_read_and_poststat_is_corrupt(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = keys()
    path = write_file(directory, sealed(key))
    before = path.stat()
    original_read = reader._read
    changed = False

    def mutate(fd: int, count: int) -> bytes:
        nonlocal changed
        data = original_read(fd, count)
        if data and not changed:
            changed = True
            with path.open("r+b") as stream:
                stream.seek(-1, os.SEEK_END)
                stream.write(bytes([data[-1] ^ 1]))
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1))
            assert path.stat().st_mtime_ns != before.st_mtime_ns
        return data

    monkeypatch.setattr(reader, "_read", mutate)
    monkeypatch.setattr(
        reader, "open_index_file", lambda *_a, **_k: pytest.fail("in-place mutation authenticated")
    )
    refusal(lambda: read(directory, (key,)), VaultFileCorruptError, "FILE_CORRUPT")
    assert changed


@pytest.mark.parametrize("when", ["inside_stat_window", "after_poststat"])
def test_real_atomic_rename_may_refuse_or_return_historical_generation(
    directory: Path, when: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = keys()
    write_file(directory, sealed(key, 7))
    newer = write_file(directory, sealed(key, 8), "new-generation")
    original_read, original_stat = reader._read, reader._fstat
    file_stats = 0
    replaced = False

    def replace_now() -> None:
        nonlocal replaced
        if not replaced:
            Path(newer).replace(directory / "vault.tv1")
            replaced = True

    def changed_read(fd: int, count: int) -> bytes:
        data = original_read(fd, count)
        if when == "inside_stat_window" and data:
            replace_now()
        return data

    def changed_stat(fd: int) -> os.stat_result:
        nonlocal file_stats
        info = original_stat(fd)
        if stat.S_ISREG(info.st_mode):
            file_stats += 1
            if when == "after_poststat" and file_stats == 2:
                replace_now()
        return info

    monkeypatch.setattr(reader, "_read", changed_read)
    monkeypatch.setattr(reader, "_fstat", changed_stat)
    if when == "inside_stat_window":
        refusal(lambda: read(directory, (key,)), VaultFileCorruptError, "FILE_CORRUPT")
    else:
        assert (
            reader.read_index(
                str(directory), (key,), expected_uid=UID, expected_namespace=NAMESPACE
            )[0].generation
            == 7
        )
    assert replaced
    assert (
        open_index_file(
            (directory / "vault.tv1").read_bytes(), (key,), expected_namespace=NAMESPACE
        )[0].generation
        == 8
    )


@pytest.mark.parametrize(
    ("case", "error_type", "message"),
    [
        ("format", VaultFormatError, "FORMAT_UNSUPPORTED"),
        ("empty", VaultKeyMissingError, "KEY_MISSING"),
        ("wrong", VaultKeyWrongError, "KEY_WRONG"),
        ("invalid_keys", VaultUnavailableError, "vault composition operation refused"),
        ("invalid_namespace", InvalidNameError, "vault name or namespace refused"),
        ("auth", VaultFileCorruptError, "FILE_CORRUPT"),
    ],
)
def test_exact_existing_crypto_and_namespace_precedence(
    directory: Path, case: str, error_type: type[VaultError], message: str
) -> None:
    key = keys()
    data = sealed(key)
    offered: object = (key,)
    namespace: object = NAMESPACE
    if case == "format":
        data = b"!" + data[1:]
        offered, namespace = None, None
    elif case == "empty":
        offered, namespace = (), None
    elif case == "wrong":
        offered, namespace = (keys(2),), None
    elif case == "invalid_keys":
        offered = (key, object())
    elif case == "invalid_namespace":
        namespace = CANARY
    elif case == "auth":
        data = data[:-1] + bytes([data[-1] ^ 1])
        namespace = None
    write_file(directory, data)
    refusal(lambda: read(directory, offered, namespace), error_type, message)


def test_all_original_key_and_namespace_refs_deleted_before_first_io_and_selected_is_detached(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key, donor = keys(), keys(2)
    original_id, original_index, original_entry = key.key_id, key.index, key.entry
    write_file(directory, sealed(key))
    original_open = reader._open
    held: list[Subkeys] = []

    def opened(path: str, flags: int, *, dir_fd: int | None = None) -> int:
        frame = inspect.currentframe()
        while frame is not None and frame.f_code is not reader.read_index.__code__:
            frame = frame.f_back
        assert frame is not None
        local = frame.f_locals
        assert "candidates" not in local
        assert "expected_namespace" not in local
        captured = local["keys"]
        assert type(captured) is tuple
        assert len(captured) == 1
        assert captured[0] is not key
        if not held:
            held.append(captured[0])
            object.__setattr__(key, "key_id", donor.key_id)
            object.__setattr__(key, "index", donor.index)
            object.__setattr__(key, "entry", donor.entry)
        return original_open(path, flags, dir_fd=dir_fd)

    monkeypatch.setattr(reader, "_open", opened)
    selected = reader.read_index(
        str(directory), (key,), expected_uid=UID, expected_namespace=NAMESPACE
    )[2]
    assert selected is held[0]
    assert selected is not key
    assert selected.key_id == original_id
    assert selected.index is original_index
    assert selected.entry is original_entry


def test_constructor_failure_deferred_not_empty_tuple(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = keys()
    data = sealed(key)
    path = write_file(directory, data)

    def refuse(_value: object) -> None:
        raise ValueError(CANARY)

    monkeypatch.setattr(reader, "_held_keys", refuse)
    refusal(
        lambda: read(directory, (key,)),
        VaultUnavailableError,
        "vault composition operation refused",
    )
    path.write_bytes(b"!" + data[1:])
    refusal(lambda: read(directory, (key,)), VaultFormatError, "FORMAT_UNSUPPORTED")


@pytest.mark.parametrize("code", [errno.EIO, errno.EACCES, errno.EPERM])
def test_foreign_oserror_path_never_escapes_owned_error(
    directory: Path, code: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_file(directory, sealed(keys()))

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise OSError(code, CANARY, CANARY)

    monkeypatch.setattr(reader, "_read", refuse)
    if code == errno.EIO:
        refusal(lambda: read(directory, ()), VaultStorageError, "STORAGE_UNAVAILABLE")
    else:
        refusal(lambda: read(directory, ()), VaultPermissionError, "PERMISSIONS")


def test_real_fd_stability_on_success_and_refusals(directory: Path) -> None:
    key = keys()
    primary = write_file(directory, sealed(key))
    before = set(Path("/proc/self/fd").iterdir())
    for _ in range(8):
        assert read(directory, (key,)) is not None
        refusal(lambda: read(directory, ()), VaultKeyMissingError, "KEY_MISSING")
    primary.unlink()
    refusal(lambda: read(directory, (key,)), VaultFileAbsentError, "ABSENT")
    assert set(Path("/proc/self/fd").iterdir()) == before


@pytest.mark.parametrize(
    "operation", ["success", "format", "control", "two_controls", "close_control"]
)
def test_close_once_reverse_order_failure_precedence_and_process_control(
    directory: Path, operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = keys()
    data = sealed(key)
    write_file(directory, b"!" + data[1:] if operation == "format" else data)
    original_open, original_close = reader._open, reader._close
    acquired: list[int] = []
    attempted: list[int] = []

    def opened(path: str, flags: int, *, dir_fd: int | None = None) -> int:
        fd = original_open(path, flags, dir_fd=dir_fd)
        acquired.append(fd)
        return fd

    def closed(fd: int) -> None:
        attempted.append(fd)
        original_close(fd)  # This injection closes first; it makes no leaked-FD promise otherwise.
        if operation == "two_controls":
            raise SystemExit("secondary cleanup control")
        if operation == "close_control":
            raise KeyboardInterrupt("cleanup control")
        raise OSError(errno.EIO, CANARY)

    monkeypatch.setattr(reader, "_open", opened)
    monkeypatch.setattr(reader, "_close", closed)
    if operation in {"control", "two_controls"}:

        def stop(*_args: object) -> None:
            raise KeyboardInterrupt("synthetic control")

        monkeypatch.setattr(reader, "_read", stop)
        with pytest.raises(KeyboardInterrupt, match="synthetic control"):
            read(directory, (key,))
    elif operation == "close_control":
        with pytest.raises(KeyboardInterrupt, match="cleanup control"):
            read(directory, (key,))
    elif operation == "format":
        refusal(lambda: read(directory, (key,)), VaultFormatError, "FORMAT_UNSUPPORTED")
    else:
        refusal(lambda: read(directory, (key,)), VaultStorageError, "STORAGE_UNAVAILABLE")
    assert attempted == list(reversed(acquired))
    assert len(set(attempted)) == len(attempted)
    for fd in acquired:
        with pytest.raises(OSError, match="Bad file descriptor") as caught:
            os.fstat(fd)
        assert caught.value.errno == errno.EBADF


def test_registration_failure_closes_new_untracked_native_fd_once(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original_close = reader._close
    attempted: list[int] = []

    class FailAppend(list[int]):
        def append(self, _fd: int) -> None:
            raise MemoryError("synthetic registration failure")

    def close(fd: int) -> None:
        attempted.append(fd)
        original_close(fd)
        raise OSError(errno.EIO, CANARY)

    monkeypatch.setattr(reader, "_close", close)
    with pytest.raises(MemoryError, match="synthetic registration failure"):
        reader._acquire(str(directory), reader._DIR_FLAGS, FailAppend())
    assert len(attempted) == 1
    with pytest.raises(OSError, match="Bad file descriptor") as caught:
        os.fstat(attempted[0])
    assert caught.value.errno == errno.EBADF
