"""FN23 (bounded component): the install anchor, its truth table and the data mount options."""

import ast
import errno
import hashlib
import hmac
import os
import stat
import sys
from itertools import product
from pathlib import Path
from typing import Final

import pytest

from trader.sys.preflight import data_volume
from trader.sys.preflight.data_volume import (
    ANCHOR_NAME,
    ANCHOR_TEMP_NAME,
    EXIT_DATA_VOLUME,
    MAX_ANCHOR_BYTES,
    REFUSING_DECISIONS,
    WRITING_DECISIONS,
    AnchorError,
    AnchorRefusal,
    AnchorState,
    DataMountAssessment,
    InstallAnchor,
    MountRefusal,
    VolumeDecision,
    VolumeFacts,
    anchor_state,
    assess_data_mount,
    decide,
    derive_install_id,
    parse_install_anchor,
    read_install_anchor,
    write_install_anchor,
)

LINUX: Final = sys.platform == "linux"
ONLY_LINUX: Final = pytest.mark.skipif(not LINUX, reason="real POSIX files, modes and links")

KEY: Final = bytes(range(32))
# HKDF-SHA256(KEY, salt none, info "trader-install-id-v1"), first 16 bytes; measured with the
# cryptography library and with the standard hmac module on 2026-11-12 (both gave this value).
KEY_INSTALL_ID: Final = "ce36eac1367ded3369e2d1a27828140e"
ZERO_KEY_INSTALL_ID: Final = "6ec35a8a1ba799a2ffe66b8b67a78fa4"
OTHER_INSTALL_ID: Final = "0123456789abcdef0123456789abcdef"
CANONICAL: Final = (
    b'{"created_utc":"2026-11-12T08:30:00Z",'
    b'"install_id":"ce36eac1367ded3369e2d1a27828140e","release":"0.1.3"}'
)
UID: Final = 1000


def _anchor(install_id: str = KEY_INSTALL_ID) -> InstallAnchor:
    return InstallAnchor(install_id=install_id, created_utc="2026-11-12T08:30:00Z", release="0.1.3")


# ---------------------------------------------------------------------------
# The identifier
# ---------------------------------------------------------------------------


def test_the_install_id_is_the_known_answer() -> None:
    assert derive_install_id(KEY) == KEY_INSTALL_ID
    assert derive_install_id(bytes(32)) == ZERO_KEY_INSTALL_ID


def test_the_install_id_equals_an_independent_rfc5869_computation() -> None:
    pseudo_random = hmac.new(bytes(32), KEY, hashlib.sha256).digest()
    block = hmac.new(pseudo_random, b"trader-install-id-v1\x01", hashlib.sha256).digest()
    assert derive_install_id(KEY) == block.hex()[:32]
    assert len(block.hex()[:32]) == 32


@pytest.mark.parametrize(
    ("key", "message", "expected"),
    [
        (  # RFC 4231 test case 1
            bytes([0x0B]) * 20,
            b"Hi There",
            "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7",
        ),
        (  # RFC 4231 test case 2
            b"Jefe",
            b"what do ya want for nothing?",
            "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843",
        ),
        (  # RFC 4231 test case 6: a key longer than the block is hashed first
            bytes([0xAA]) * 131,
            b"Test Using Larger Than Block-Size Key - Hash Key First",
            "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54",
        ),
    ],
)
def test_the_keyed_hash_gives_the_rfc4231_vectors(
    key: bytes, message: bytes, expected: str
) -> None:
    assert data_volume._keyed_sha256(key, message).hex() == expected


def test_extract_and_expand_give_the_rfc5869_vector_without_salt_and_info() -> None:
    # RFC 5869 A.3: IKM 22 bytes of 0x0b, no salt, no info; the first 32 bytes of the OKM.
    block = data_volume._hkdf_sha256_first_block(bytes([0x0B]) * 22, b"")
    assert block.hex() == "8da4e775a563c18f715f802a063c5a31b8a11f5c5ee1879ec3454e5f3c738d2d"


def test_another_key_or_another_label_gives_another_id() -> None:
    changed = bytes([1, *range(1, 32)])
    assert derive_install_id(changed) != KEY_INSTALL_ID
    other = data_volume._hkdf_sha256_first_block(KEY, b"trader-install-id-v2").hex()[:32]
    assert other != KEY_INSTALL_ID


@pytest.mark.parametrize("material", [b"", bytes(31), bytes(33), bytes(64)])
def test_key_material_of_another_length_is_refused(material: bytes) -> None:
    with pytest.raises(ValueError, match=r"exactly 32 bytes"):
        derive_install_id(material)


@pytest.mark.parametrize("material", [bytearray(32), memoryview(bytes(32)), "0" * 32, None])
def test_key_material_that_is_not_bytes_is_refused(material: object) -> None:
    with pytest.raises(TypeError, match=r"must be bytes"):
        derive_install_id(material)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# The record and its bytes
# ---------------------------------------------------------------------------


def test_the_canonical_bytes_are_exact_and_round_trip() -> None:
    anchor = _anchor()
    assert anchor.canonical() == CANONICAL
    assert parse_install_anchor(CANONICAL) == anchor
    assert parse_install_anchor(anchor.canonical()).canonical() == CANONICAL


def test_the_record_is_frozen() -> None:
    anchor = _anchor()
    with pytest.raises(ValueError, match=r"frozen"):
        anchor.install_id = OTHER_INSTALL_ID  # type: ignore[misc]


@pytest.mark.parametrize(
    ("member", "value"),
    [
        ("install_id", "CE36EAC1367DED3369E2D1A27828140E"),
        ("install_id", "ce36eac1367ded3369e2d1a27828140"),
        ("install_id", "ce36eac1367ded3369e2d1a27828140e0"),
        ("install_id", "ge36eac1367ded3369e2d1a27828140e"),
        ("install_id", "ce36eac1367ded3369e2d1a27828140e\n"),
        ("install_id", 7),
        ("created_utc", "2026-11-12T08:30:00"),
        ("created_utc", "2026-11-12 08:30:00Z"),
        ("created_utc", "2026-11-12T08:30:00+00:00"),
        ("created_utc", "2026-02-30T08:30:00Z"),
        ("created_utc", "2026-11-12T24:00:00Z"),
        ("created_utc", "2026-11-12T08:30:00.5Z"),
        ("created_utc", 1_800_000_000),
        ("release", ""),
        ("release", "-0.1.3"),
        ("release", "0.1.3 beta"),
        ("release", "0.1.3/../x"),
        ("release", "r" * 65),
    ],
)
def test_a_member_outside_its_grammar_is_refused(member: str, value: object) -> None:
    members: dict[str, object] = {
        "install_id": KEY_INSTALL_ID,
        "created_utc": "2026-11-12T08:30:00Z",
        "release": "0.1.3",
    }
    assert InstallAnchor.model_validate(members) == _anchor()
    members[member] = value
    with pytest.raises(ValueError, match=member):
        InstallAnchor.model_validate(members)


def test_an_extra_member_is_refused_by_the_model() -> None:
    with pytest.raises(ValueError, match=r"extra"):
        InstallAnchor.model_validate(
            {
                "install_id": KEY_INSTALL_ID,
                "created_utc": "2026-11-12T08:30:00Z",
                "release": "0.1.3",
                "extra": "x",
            }
        )


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"null",
        b"[]",
        b"{}",
        CANONICAL + b"\n",
        b" " + CANONICAL,
        b"\xef\xbb\xbf" + CANONICAL,
        CANONICAL.replace(b'","release"', b'", "release"'),
        # the same members in another order
        (
            b'{"install_id":"ce36eac1367ded3369e2d1a27828140e",'
            b'"created_utc":"2026-11-12T08:30:00Z","release":"0.1.3"}'
        ),
        # a member missing, a member added, a member twice
        b'{"created_utc":"2026-11-12T08:30:00Z","install_id":"ce36eac1367ded3369e2d1a27828140e"}',
        CANONICAL[:-1] + b',"volume":"x"}',
        CANONICAL[:-1] + b',"release":"0.1.3"}',
        CANONICAL.replace(b"ce36", b"CE36"),
        CANONICAL.replace(b'"0.1.3"', b"0.5"),
        CANONICAL.replace(b'"0.1.3"', b"13"),
        CANONICAL[:-1],
        b"\xff\xfe",
    ],
)
def test_bytes_that_are_not_the_canonical_record_are_refused(raw: bytes) -> None:
    assert parse_install_anchor(CANONICAL) == _anchor()
    with pytest.raises(AnchorError) as caught:
        parse_install_anchor(raw)
    assert caught.value.reason is AnchorRefusal.RECORD_MALFORMED


def test_text_in_place_of_bytes_is_refused() -> None:
    with pytest.raises(AnchorError) as caught:
        parse_install_anchor(CANONICAL.decode("ascii"))  # type: ignore[arg-type]
    assert caught.value.reason is AnchorRefusal.RECORD_MALFORMED


# ---------------------------------------------------------------------------
# The write and the read over a recording file layer (runs on every host)
# ---------------------------------------------------------------------------


class _Stat:
    def __init__(self, record: "_Node", ino: int) -> None:
        self.st_mode = record.mode
        self.st_uid = record.uid
        self.st_nlink = record.nlink
        self.st_dev = 7
        self.st_ino = ino
        self.st_size = len(record.data)
        self.st_mtime_ns = record.version
        self.st_ctime_ns = record.version


class _Node:
    def __init__(self, mode: int, uid: int) -> None:
        self.mode = mode
        self.uid = uid
        self.nlink = 1
        self.data = bytearray()
        self.version = 0
        self.offset = 0


class RecordingFiles:
    """An in-memory directory with the ``os`` calls of the anchor; every effect is recorded."""

    O_RDONLY = 0
    O_WRONLY = 1
    O_CREAT = 0x40
    O_EXCL = 0x80
    O_NONBLOCK = 0x800
    O_DIRECTORY = 0x10000
    O_NOFOLLOW = 0x20000
    O_CLOEXEC = 0x80000

    def __init__(self, *, uid: int = UID, directory_mode: int = stat.S_IFDIR | 0o700) -> None:
        self.directory = _Node(directory_mode, uid)
        self.uid = uid
        self.nodes: dict[str, _Node] = {}
        self.inodes: dict[int, int] = {id(self.directory): 1}
        self.handles: dict[int, tuple[str, _Node]] = {}
        self.events: list[tuple[object, ...]] = []
        self.failing: set[str] = set()
        self.write_chunk = 1 << 20
        self._next = 10

    def _ino(self, node: _Node) -> int:
        return self.inodes.setdefault(id(node), len(self.inodes) + 1)

    def _fail(self, what: str, code: int = errno.EIO) -> None:
        if what in self.failing:
            raise OSError(code, what)

    def _handle(self, name: str, node: _Node) -> int:
        self._next += 1
        self.handles[self._next] = (name, node)
        return self._next

    def open(
        self, path: object, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        if dir_fd is None:
            self.events.append(("open_dir", flags))
            self._fail("open_dir")
            return self._handle("<dir>", self.directory)
        name = str(path)
        self.events.append(("open", name, flags, mode))
        self._fail(f"open:{name}")
        node = self.nodes.get(name)
        if flags & self.O_CREAT:
            if node is not None and flags & self.O_EXCL:
                raise FileExistsError(errno.EEXIST, name)
            node = _Node(stat.S_IFREG | mode, self.uid)
            self.nodes[name] = node
        elif node is None:
            raise FileNotFoundError(errno.ENOENT, name)
        node.offset = 0
        return self._handle(name, node)

    def fstat(self, descriptor: int) -> _Stat:
        _, node = self.handles[descriptor]
        return _Stat(node, self._ino(node))

    def stat(self, path: object, *, dir_fd: int, follow_symlinks: bool) -> _Stat:
        name = str(path)
        self.events.append(("stat", name, follow_symlinks))
        assert self.handles[dir_fd][1] is self.directory
        node = self.nodes.get(name)
        if node is None:
            raise FileNotFoundError(errno.ENOENT, name)
        return _Stat(node, self._ino(node))

    def write(self, descriptor: int, data: memoryview) -> int:
        name, node = self.handles[descriptor]
        self._fail("write", errno.ENOSPC)
        chunk = bytes(data[: self.write_chunk])
        node.data += chunk
        node.version += 1
        self.events.append(("write", name, len(chunk)))
        return len(chunk)

    def read(self, descriptor: int, size: int) -> bytes:
        _, node = self.handles[descriptor]
        chunk = bytes(node.data[node.offset : node.offset + size])
        node.offset += len(chunk)
        return chunk

    def fsync(self, descriptor: int) -> None:
        name, _ = self.handles[descriptor]
        self.events.append(("fsync", name))
        self._fail(f"fsync:{name}")

    def close(self, descriptor: int) -> None:
        name, _ = self.handles.pop(descriptor)
        self.events.append(("close", name))

    def replace(self, source: str, target: str, *, src_dir_fd: int, dst_dir_fd: int) -> None:
        assert src_dir_fd == dst_dir_fd
        self.events.append(("replace", source, target))
        self._fail("replace")
        self.nodes[target] = self.nodes.pop(source)

    def unlink(self, path: str, *, dir_fd: int) -> None:
        assert self.handles[dir_fd][1] is self.directory
        self.events.append(("unlink", path))
        del self.nodes[path]

    def effects(self) -> list[tuple[object, ...]]:
        """What changed the directory or asked for durability, in order."""
        kinds = {"write", "fsync", "replace", "unlink"}
        created = [
            event
            for event in self.events
            if event[0] in kinds or (event[0] == "open" and int(str(event[2])) & self.O_CREAT)
        ]
        return [event if event[0] != "open" else ("create", event[1]) for event in created]


@pytest.fixture
def files(monkeypatch: pytest.MonkeyPatch) -> RecordingFiles:
    layer = RecordingFiles()
    monkeypatch.setattr(data_volume, "os", layer)
    return layer


DATA: Final = Path("/data/state")


def test_the_write_is_temp_fsync_rename_and_directory_fsync_in_that_order(
    files: RecordingFiles,
) -> None:
    write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert files.effects() == [
        ("create", ANCHOR_TEMP_NAME),
        ("write", ANCHOR_TEMP_NAME, len(CANONICAL)),
        ("fsync", ANCHOR_TEMP_NAME),
        ("replace", ANCHOR_TEMP_NAME, ANCHOR_NAME),
        ("fsync", "<dir>"),
    ]
    assert sorted(files.nodes) == [ANCHOR_NAME]
    assert bytes(files.nodes[ANCHOR_NAME].data) == CANONICAL
    assert files.handles == {}
    # the temporary file is closed before it is renamed
    order = [event for event in files.events if event[0] in {"close", "replace"}]
    assert order[0] == ("close", ANCHOR_TEMP_NAME)
    assert order[1] == ("replace", ANCHOR_TEMP_NAME, ANCHOR_NAME)


def test_the_temporary_file_is_created_exclusively_and_private(files: RecordingFiles) -> None:
    write_install_anchor(DATA, _anchor(), owner_uid=UID)
    (created,) = [event for event in files.events if event[0] == "open"]
    flags = int(str(created[2]))
    assert created[1] == ANCHOR_TEMP_NAME
    assert flags & files.O_CREAT
    assert flags & files.O_EXCL
    assert flags & files.O_NOFOLLOW
    assert flags & files.O_WRONLY
    assert created[3] == 0o600
    assert stat.S_IMODE(files.nodes[ANCHOR_NAME].mode) == 0o600
    (directory,) = [event for event in files.events if event[0] == "open_dir"]
    assert int(str(directory[1])) & files.O_DIRECTORY
    assert int(str(directory[1])) & files.O_NOFOLLOW


def test_a_short_write_is_continued_until_every_byte_is_written(files: RecordingFiles) -> None:
    files.write_chunk = 7
    write_install_anchor(DATA, _anchor(), owner_uid=UID)
    writes = [event for event in files.events if event[0] == "write"]
    assert len(writes) == -(-len(CANONICAL) // 7)
    assert bytes(files.nodes[ANCHOR_NAME].data) == CANONICAL


def test_a_failed_file_fsync_is_never_repeated_and_nothing_more_is_written(
    files: RecordingFiles,
) -> None:
    files.failing.add(f"fsync:{ANCHOR_TEMP_NAME}")
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.FSYNC_FAILED
    assert files.effects() == [
        ("create", ANCHOR_TEMP_NAME),
        ("write", ANCHOR_TEMP_NAME, len(CANONICAL)),
        ("fsync", ANCHOR_TEMP_NAME),
    ]
    assert sorted(files.nodes) == [ANCHOR_TEMP_NAME]
    assert files.handles == {}


def test_a_failed_directory_fsync_is_never_repeated(files: RecordingFiles) -> None:
    files.failing.add("fsync:<dir>")
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.FSYNC_FAILED
    assert [event for event in files.events if event[0] == "fsync"] == [
        ("fsync", ANCHOR_TEMP_NAME),
        ("fsync", "<dir>"),
    ]
    assert files.effects()[-1] == ("fsync", "<dir>")
    assert files.handles == {}


def test_an_existing_anchor_is_never_replaced(files: RecordingFiles) -> None:
    write_install_anchor(DATA, _anchor(OTHER_INSTALL_ID), owner_uid=UID)
    before = list(files.effects())
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.ALREADY_PRESENT
    assert files.effects() == before
    assert parse_install_anchor(bytes(files.nodes[ANCHOR_NAME].data)) == _anchor(OTHER_INSTALL_ID)
    assert files.handles == {}


def test_an_unfinished_earlier_write_is_refused_and_left_alone(files: RecordingFiles) -> None:
    stale = _Node(stat.S_IFREG | 0o600, UID)
    stale.data += b"partial"
    files.nodes[ANCHOR_TEMP_NAME] = stale
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.TEMP_PRESENT
    assert files.effects() == [("create", ANCHOR_TEMP_NAME)]
    assert files.nodes == {ANCHOR_TEMP_NAME: stale}
    assert bytes(stale.data) == b"partial"


def test_a_failed_write_removes_its_own_temporary_file_and_syncs_nothing(
    files: RecordingFiles,
) -> None:
    files.failing.add("write")
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.WRITE_FAILED
    assert files.effects() == [("create", ANCHOR_TEMP_NAME), ("unlink", ANCHOR_TEMP_NAME)]
    assert files.nodes == {}
    assert files.handles == {}


def test_a_failed_rename_removes_the_temporary_file_and_skips_the_directory_fsync(
    files: RecordingFiles,
) -> None:
    files.failing.add("replace")
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.WRITE_FAILED
    assert files.effects()[-2:] == [
        ("replace", ANCHOR_TEMP_NAME, ANCHOR_NAME),
        ("unlink", ANCHOR_TEMP_NAME),
    ]
    assert files.nodes == {}


@pytest.mark.parametrize(
    ("uid", "mode"),
    [
        (UID + 1, stat.S_IFDIR | 0o700),
        (UID, stat.S_IFDIR | 0o720),
        (UID, stat.S_IFDIR | 0o702),
        (UID, stat.S_IFREG | 0o700),
    ],
)
def test_a_foreign_or_writable_directory_is_refused_before_any_effect(
    monkeypatch: pytest.MonkeyPatch, uid: int, mode: int
) -> None:
    layer = RecordingFiles(uid=uid, directory_mode=mode)
    monkeypatch.setattr(data_volume, "os", layer)
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.DIRECTORY_UNSAFE
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.DIRECTORY_UNSAFE
    assert layer.effects() == []
    assert layer.handles == {}


def test_a_directory_that_cannot_be_opened_is_refused(files: RecordingFiles) -> None:
    files.failing.add("open_dir")
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.DIRECTORY_UNSAFE


@pytest.mark.parametrize("owner", [-1, True, 1000.0, "1000", None])
def test_an_owner_that_is_not_a_native_uid_is_refused(files: RecordingFiles, owner: object) -> None:
    with pytest.raises(ValueError, match=r"owner_uid"):
        write_install_anchor(DATA, _anchor(), owner_uid=owner)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"owner_uid"):
        read_install_anchor(DATA, owner_uid=owner)  # type: ignore[arg-type]
    assert files.events == []


def test_only_a_real_anchor_is_written(files: RecordingFiles) -> None:
    with pytest.raises(TypeError, match=r"InstallAnchor"):
        write_install_anchor(DATA, CANONICAL, owner_uid=UID)  # type: ignore[arg-type]
    assert files.events == []


def test_the_read_returns_what_was_written_and_none_only_when_absent(
    files: RecordingFiles,
) -> None:
    assert read_install_anchor(DATA, owner_uid=UID) is None
    assert files.effects() == []
    assert files.nodes == {}
    write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert read_install_anchor(DATA, owner_uid=UID) == _anchor()
    assert files.handles == {}


@pytest.mark.parametrize(
    ("mode", "uid", "nlink"),
    [
        (stat.S_IFREG | 0o644, UID, 1),
        (stat.S_IFREG | 0o400, UID, 1),
        (stat.S_IFREG | 0o600, UID + 1, 1),
        (stat.S_IFREG | 0o600, UID, 2),
        (stat.S_IFIFO | 0o600, UID, 1),
        (stat.S_IFDIR | 0o600, UID, 1),
    ],
)
def test_a_record_that_is_not_one_private_regular_file_is_refused(
    files: RecordingFiles, mode: int, uid: int, nlink: int
) -> None:
    write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert read_install_anchor(DATA, owner_uid=UID) == _anchor()
    node = files.nodes[ANCHOR_NAME]
    node.mode, node.uid, node.nlink = mode, uid, nlink
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.RECORD_UNSAFE
    assert files.handles == {}


def test_an_unreadable_record_is_refused_and_is_not_absence(files: RecordingFiles) -> None:
    write_install_anchor(DATA, _anchor(), owner_uid=UID)
    files.failing.add(f"open:{ANCHOR_NAME}")
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.RECORD_UNSAFE


def test_an_oversized_record_is_refused(files: RecordingFiles) -> None:
    node = _Node(stat.S_IFREG | 0o600, UID)
    node.data += b"x" * MAX_ANCHOR_BYTES
    files.nodes[ANCHOR_NAME] = node
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.RECORD_MALFORMED
    node.data += b"x"
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.RECORD_TOO_LARGE
    assert files.handles == {}


def test_a_record_replaced_or_changed_during_the_read_is_refused(
    files: RecordingFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_install_anchor(DATA, _anchor(), owner_uid=UID)
    original_read = files.read
    state = {"swap": True, "touch": False}

    def interfering(descriptor: int, size: int) -> bytes:
        chunk = original_read(descriptor, size)
        if not chunk and state["swap"]:
            replacement = _Node(stat.S_IFREG | 0o600, UID)
            replacement.data += CANONICAL
            files.nodes[ANCHOR_NAME] = replacement
        if not chunk and state["touch"]:
            files.nodes[ANCHOR_NAME].version += 1
        return chunk

    monkeypatch.setattr(files, "read", interfering)
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.RECORD_CHANGED
    state.update(swap=False, touch=True)
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.RECORD_CHANGED
    state.update(touch=False)
    assert read_install_anchor(DATA, owner_uid=UID) == _anchor()


def test_a_record_with_other_bytes_is_refused_by_the_reader(files: RecordingFiles) -> None:
    node = _Node(stat.S_IFREG | 0o600, UID)
    node.data += CANONICAL + b"\n"
    files.nodes[ANCHOR_NAME] = node
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.RECORD_MALFORMED


# ---------------------------------------------------------------------------
# The same on a real directory (Linux only)
# ---------------------------------------------------------------------------


@ONLY_LINUX
def test_a_real_write_leaves_one_private_canonical_file(tmp_path: Path) -> None:
    tmp_path.chmod(0o700)
    uid = os.geteuid()
    assert read_install_anchor(tmp_path, owner_uid=uid) is None
    assert list(tmp_path.iterdir()) == []
    write_install_anchor(tmp_path, _anchor(), owner_uid=uid)
    assert [entry.name for entry in tmp_path.iterdir()] == [ANCHOR_NAME]
    info = (tmp_path / ANCHOR_NAME).lstat()
    assert stat.S_ISREG(info.st_mode)
    assert stat.S_IMODE(info.st_mode) == 0o600
    assert info.st_nlink == 1
    assert (tmp_path / ANCHOR_NAME).read_bytes() == CANONICAL
    assert read_install_anchor(tmp_path, owner_uid=uid) == _anchor()
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(tmp_path, _anchor(OTHER_INSTALL_ID), owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.ALREADY_PRESENT
    assert (tmp_path / ANCHOR_NAME).read_bytes() == CANONICAL


@ONLY_LINUX
def test_a_real_symlink_fifo_hard_link_or_open_mode_is_refused(tmp_path: Path) -> None:
    tmp_path.chmod(0o700)
    uid = os.geteuid()
    record = tmp_path / ANCHOR_NAME
    victim = tmp_path / "victim"
    victim.write_bytes(CANONICAL)
    victim.chmod(0o600)

    record.symlink_to(victim)
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(tmp_path, owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.RECORD_UNSAFE
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(tmp_path, _anchor(), owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.ALREADY_PRESENT
    record.unlink()

    os.mkfifo(record, 0o600)
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(tmp_path, owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.RECORD_UNSAFE
    record.unlink()

    os.link(victim, record)
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(tmp_path, owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.RECORD_UNSAFE
    victim.unlink()
    assert read_install_anchor(tmp_path, owner_uid=uid) == _anchor()

    record.chmod(0o640)
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(tmp_path, owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.RECORD_UNSAFE


@ONLY_LINUX
def test_a_real_symlinked_or_group_writable_directory_is_refused(tmp_path: Path) -> None:
    uid = os.geteuid()
    real = tmp_path / "state"
    real.mkdir(mode=0o700)
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(link, _anchor(), owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.DIRECTORY_UNSAFE
    real.chmod(0o770)
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(real, _anchor(), owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.DIRECTORY_UNSAFE
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(tmp_path / "missing", owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.DIRECTORY_UNSAFE
    assert list(real.iterdir()) == []


@ONLY_LINUX
def test_a_real_failed_fsync_is_called_once_and_leaves_no_anchor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path.chmod(0o700)
    calls: list[int] = []

    def failing(descriptor: int) -> None:
        calls.append(descriptor)
        raise OSError(errno.EIO, "injected")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", failing)
        with pytest.raises(AnchorError) as caught:
            write_install_anchor(tmp_path, _anchor(), owner_uid=os.geteuid())
    assert caught.value.reason is AnchorRefusal.FSYNC_FAILED
    assert len(calls) == 1
    assert [entry.name for entry in tmp_path.iterdir()] == [ANCHOR_TEMP_NAME]
    assert read_install_anchor(tmp_path, owner_uid=os.geteuid()) is None


# ---------------------------------------------------------------------------
# The decision
# ---------------------------------------------------------------------------

# Every row: (anchor, core.db present, vault present, first-run token present) -> decision.
TRUTH_TABLE: Final = (
    (AnchorState.ABSENT, False, False, False, VolumeDecision.DATA_VOLUME_MISSING),
    (AnchorState.ABSENT, False, False, True, VolumeDecision.WRITE_ANCHOR_FIRST_RUN),
    (AnchorState.ABSENT, False, True, False, VolumeDecision.DATA_VOLUME_MISSING),
    (AnchorState.ABSENT, False, True, True, VolumeDecision.WRITE_ANCHOR_FIRST_RUN),
    (AnchorState.ABSENT, True, False, False, VolumeDecision.WRITE_ANCHOR_LEGACY),
    (AnchorState.ABSENT, True, False, True, VolumeDecision.WRITE_ANCHOR_LEGACY),
    (AnchorState.ABSENT, True, True, False, VolumeDecision.WRITE_ANCHOR_LEGACY),
    (AnchorState.ABSENT, True, True, True, VolumeDecision.WRITE_ANCHOR_LEGACY),
    (AnchorState.MATCH, False, False, False, VolumeDecision.OK),
    (AnchorState.MATCH, False, False, True, VolumeDecision.OK),
    (AnchorState.MATCH, False, True, False, VolumeDecision.OK),
    (AnchorState.MATCH, False, True, True, VolumeDecision.OK),
    (AnchorState.MATCH, True, False, False, VolumeDecision.OK),
    (AnchorState.MATCH, True, False, True, VolumeDecision.OK),
    (AnchorState.MATCH, True, True, False, VolumeDecision.OK),
    (AnchorState.MATCH, True, True, True, VolumeDecision.OK),
    (AnchorState.MISMATCH, False, False, False, VolumeDecision.WRONG_VOLUME_OR_KEY),
    (AnchorState.MISMATCH, False, False, True, VolumeDecision.WRONG_VOLUME_OR_KEY),
    (AnchorState.MISMATCH, False, True, False, VolumeDecision.WRONG_VOLUME_OR_KEY),
    (AnchorState.MISMATCH, False, True, True, VolumeDecision.WRONG_VOLUME_OR_KEY),
    (AnchorState.MISMATCH, True, False, False, VolumeDecision.WRONG_VOLUME_OR_KEY),
    (AnchorState.MISMATCH, True, False, True, VolumeDecision.WRONG_VOLUME_OR_KEY),
    (AnchorState.MISMATCH, True, True, False, VolumeDecision.WRONG_VOLUME_OR_KEY),
    (AnchorState.MISMATCH, True, True, True, VolumeDecision.WRONG_VOLUME_OR_KEY),
)


def test_the_truth_table_names_every_combination_of_facts_once() -> None:
    rows = [row[:4] for row in TRUTH_TABLE]
    assert sorted(rows) == sorted(product(AnchorState, (False, True), (False, True), (False, True)))
    assert len(set(rows)) == len(rows) == 24


@pytest.mark.parametrize(("anchor", "core_db", "vault", "token", "expected"), TRUTH_TABLE)
def test_the_decision_of_every_row(
    anchor: AnchorState, core_db: bool, vault: bool, token: bool, expected: VolumeDecision
) -> None:
    facts = VolumeFacts(
        anchor=anchor, core_db_present=core_db, vault_present=vault, first_run_token_present=token
    )
    assert decide(facts) is expected


def test_an_empty_volume_without_a_token_creates_nothing(files: RecordingFiles) -> None:
    anchor = read_install_anchor(DATA, owner_uid=UID)
    facts = VolumeFacts(
        anchor=anchor_state(anchor, KEY_INSTALL_ID),
        core_db_present=False,
        vault_present=False,
        first_run_token_present=False,
    )
    decision = decide(facts)
    assert decision is VolumeDecision.DATA_VOLUME_MISSING
    assert decision in REFUSING_DECISIONS
    assert decision not in WRITING_DECISIONS
    assert files.effects() == []
    assert files.nodes == {}


def test_the_refusing_and_writing_decisions_are_closed_and_disjoint() -> None:
    assert (
        frozenset({VolumeDecision.WRONG_VOLUME_OR_KEY, VolumeDecision.DATA_VOLUME_MISSING})
        == REFUSING_DECISIONS
    )
    assert (
        frozenset({VolumeDecision.WRITE_ANCHOR_FIRST_RUN, VolumeDecision.WRITE_ANCHOR_LEGACY})
        == WRITING_DECISIONS
    )
    assert set(VolumeDecision) - REFUSING_DECISIONS - WRITING_DECISIONS == {VolumeDecision.OK}
    assert [member.value for member in VolumeDecision] == [
        "OK",
        "WRITE_ANCHOR_FIRST_RUN",
        "WRITE_ANCHOR_LEGACY",
        "WRONG_VOLUME_OR_KEY",
        "DATA_VOLUME_MISSING",
    ]


def test_the_exit_value_is_78_and_equals_the_service_config_exit() -> None:
    assert EXIT_DATA_VOLUME == 78
    app = Path(data_volume.__file__).resolve().parents[1] / "service" / "app.py"
    tree = ast.parse(app.read_text(encoding="utf-8"))
    values = [
        node.value.value
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "EXIT_CONFIG"
        and isinstance(node.value, ast.Constant)
    ]
    assert values == [EXIT_DATA_VOLUME]


def test_the_anchor_state_compares_the_read_anchor_with_the_derived_id() -> None:
    assert anchor_state(None, KEY_INSTALL_ID) is AnchorState.ABSENT
    assert anchor_state(_anchor(), derive_install_id(KEY)) is AnchorState.MATCH
    assert anchor_state(_anchor(), derive_install_id(bytes(32))) is AnchorState.MISMATCH
    assert anchor_state(_anchor(OTHER_INSTALL_ID), KEY_INSTALL_ID) is AnchorState.MISMATCH


@pytest.mark.parametrize("expected", ["", KEY_INSTALL_ID.upper(), KEY_INSTALL_ID[:-1], None, 5])
def test_an_expected_id_outside_the_grammar_is_refused(expected: object) -> None:
    with pytest.raises(ValueError, match=r"32 lowercase hex"):
        anchor_state(_anchor(), expected)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"32 lowercase hex"):
        anchor_state(None, expected)  # type: ignore[arg-type]


def test_facts_take_native_values_only() -> None:
    with pytest.raises(TypeError, match=r"core_db_present"):
        VolumeFacts(
            anchor=AnchorState.ABSENT,
            core_db_present=1,  # type: ignore[arg-type]
            vault_present=False,
            first_run_token_present=False,
        )
    with pytest.raises(TypeError, match=r"first_run_token_present"):
        VolumeFacts(
            anchor=AnchorState.ABSENT,
            core_db_present=False,
            vault_present=False,
            first_run_token_present=None,  # type: ignore[arg-type]
        )
    with pytest.raises(TypeError, match=r"AnchorState"):
        VolumeFacts(
            anchor="ABSENT",  # type: ignore[arg-type]
            core_db_present=False,
            vault_present=False,
            first_run_token_present=True,
        )
    with pytest.raises(TypeError, match=r"VolumeFacts"):
        decide({"anchor": AnchorState.MATCH})  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# The mount of the data path
# ---------------------------------------------------------------------------

ROOT_LINE: Final = b"22 1 0:20 / / rw,relatime - overlay overlay rw,lowerdir=/l,upperdir=/u"


def _line(
    *,
    point: bytes = b"/data",
    options: bytes = b"rw,relatime",
    file_system: bytes = b"ext4",
    super_options: bytes = b"rw,errors=remount-ro",
    device: bytes = b"259:1",
) -> bytes:
    return b" ".join(
        [
            b"36",
            b"22",
            device,
            b"/",
            point,
            options,
            b"shared:1",
            b"-",
            file_system,
            b"/dev/nvme0n1p1",
            super_options,
        ]
    )


def _table(*lines: bytes) -> bytes:
    return b"\n".join(lines) + b"\n"


def _assess(*lines: bytes, path: str = "/data/state") -> DataMountAssessment:
    return assess_data_mount(path, _table(ROOT_LINE, *lines))


@pytest.mark.parametrize(
    ("file_system", "super_options"),
    [
        (b"ext4", b"rw,errors=remount-ro"),
        (b"ext4", b"rw,barrier=1,data=ordered"),
        (b"ext4", b"rw,data=journal"),
        (b"xfs", b"rw,attr2,inode64,logbufs=8,noquota"),
        (b"btrfs", b"rw,ssd,space_cache=v2,subvolid=5,subvol=/"),
    ],
)
def test_a_writable_local_disk_is_accepted(file_system: bytes, super_options: bytes) -> None:
    result = _assess(_line(file_system=file_system, super_options=super_options))
    assert result.refusal is None
    assert result.accepted
    assert result.mount_point == "/data"
    assert result.file_system == file_system.decode("ascii")
    assert result.mount_options == ("rw", "relatime")
    assert result.super_options == tuple(super_options.decode("ascii").split(","))


@pytest.mark.parametrize(
    ("options", "super_options", "expected"),
    [
        (b"ro,relatime", b"rw", MountRefusal.STORE_READONLY),
        (b"rw,relatime", b"ro", MountRefusal.STORE_READONLY),
        (b"ro,relatime", b"ro,errors=remount-ro", MountRefusal.STORE_READONLY),
        (b"rw,relatime", b"rw,nobarrier", MountRefusal.NOBARRIER),
        (b"rw,nobarrier", b"rw", MountRefusal.NOBARRIER),
        (b"rw,relatime", b"rw,barrier=0", MountRefusal.BARRIER_ZERO),
        (b"rw,relatime", b"rw,data=writeback", MountRefusal.DATA_WRITEBACK),
        (b"rw,relatime", b"rw,data=writeback,barrier=0", MountRefusal.BARRIER_ZERO),
        (b"rw,relatime", b"rw,barrier=0,nobarrier", MountRefusal.NOBARRIER),
        (b"ro,relatime", b"rw,nobarrier,data=writeback", MountRefusal.STORE_READONLY),
    ],
)
def test_a_refused_option_gives_its_closed_reason(
    options: bytes, super_options: bytes, expected: MountRefusal
) -> None:
    healthy = _assess(_line())
    assert healthy.refusal is None
    result = _assess(_line(options=options, super_options=super_options))
    assert result.refusal is expected
    assert not result.accepted
    assert result.mount_point == "/data"


def test_read_only_is_the_store_readonly_reason() -> None:
    assert MountRefusal.STORE_READONLY.value == "STORE_READONLY"
    assert _assess(_line(options=b"ro")).refusal is MountRefusal.STORE_READONLY


@pytest.mark.parametrize(
    "super_options",
    [
        b"rw,errors=remount-ro",
        b"rw,zero",
        b"rw,robust",
        b"rw,barrier=01",
        b"rw,xnobarrier",
        b"rw,data=writeback2",
        b"rw,metadata=writeback",
    ],
)
def test_an_option_is_compared_as_a_whole_word(super_options: bytes) -> None:
    assert _assess(_line(super_options=super_options)).refusal is None


@pytest.mark.parametrize(
    "file_system",
    [b"tmpfs", b"overlay", b"nfs4", b"cifs", b"fuse.sshfs", b"squashfs", b"vfat", b"ext3", b"EXT4"],
)
def test_another_file_system_is_refused(file_system: bytes) -> None:
    result = _assess(_line(file_system=file_system))
    assert result.refusal is MountRefusal.FILE_SYSTEM_NOT_LOCAL_DISK
    assert result.file_system == file_system.decode("ascii")


def test_the_file_system_is_judged_before_its_options() -> None:
    result = _assess(_line(file_system=b"tmpfs", options=b"ro", super_options=b"ro,nobarrier"))
    assert result.refusal is MountRefusal.FILE_SYSTEM_NOT_LOCAL_DISK


def test_the_longest_mount_point_holds_the_path() -> None:
    read_only_root = b"22 1 259:2 / / ro,relatime - ext4 /dev/nvme0n1p2 ro"
    table = _table(read_only_root, _line())
    assert assess_data_mount("/data/state", table).refusal is None
    assert assess_data_mount("/data", table).refusal is None
    # /database is not under /data: it is held by the read-only root
    other = assess_data_mount("/database", table)
    assert other.mount_point == "/"
    assert other.refusal is MountRefusal.STORE_READONLY
    nested = _table(_line(), _line(point=b"/data/state", options=b"ro,relatime"))
    assert assess_data_mount("/data/state/core.db", nested).refusal is MountRefusal.STORE_READONLY
    assert assess_data_mount("/data/vault", nested).refusal is None


def test_the_last_mount_on_one_point_is_the_visible_one() -> None:
    writable, read_only = _line(), _line(options=b"ro,relatime")
    assert _assess(writable, read_only).refusal is MountRefusal.STORE_READONLY
    assert _assess(read_only, writable).refusal is None
    # two lines that differ only in their options: the entries are equal, the mounts are not
    barrier = _line(super_options=b"rw,nobarrier")
    assert _assess(_line(super_options=b"rw"), barrier).refusal is MountRefusal.NOBARRIER
    assert _assess(barrier, _line(super_options=b"rw")).refusal is None


def test_an_escaped_mount_point_is_decoded() -> None:
    result = assess_data_mount(
        "/da ta/state", _table(ROOT_LINE, _line(point=rb"/da\040ta", options=b"ro"))
    )
    assert result.mount_point == "/da ta"
    assert result.refusal is MountRefusal.STORE_READONLY


def test_an_escaped_option_is_decoded_and_stays_one_word() -> None:
    result = _assess(_line(super_options=rb"rw,subvol=/a\040b"))
    assert result.super_options == ("rw", "subvol=/a b")
    assert result.refusal is None


@pytest.mark.parametrize(
    "line",
    [
        b"36 22 259:1 / /data rw,relatime shared:1 ext4 /dev/nvme0n1p1 rw",
        b"36 22 259:1 / /data rw,relatime shared:1 - ext4 /dev/nvme0n1p1",
        b"36 22 259:1 / /data rw,relatime shared:1 - ext4",
        b"36 22 2591 / /data rw,relatime shared:1 - ext4 /dev/nvme0n1p1 rw",
        b"36 22 259:1 / data rw,relatime shared:1 - ext4 /dev/nvme0n1p1 rw",
        b"36 22 259:1 / /data relatime shared:1 - ext4 /dev/nvme0n1p1 rw",
        b"36 22 259:1 / /data rw,,relatime shared:1 - ext4 /dev/nvme0n1p1 rw",
        b"36 22 259:1 / /data rw,relatime shared:1 - ext4 /dev/nvme0n1p1 rw,",
        b"36 22 259:1 / /data  shared:1 - ext4 /dev/nvme0n1p1 rw",
        b"36 22 259:1 / /data rw,relatime shared:1 - ext4 /dev/nvme0n1p1 ",
        b"garbage",
    ],
)
def test_a_malformed_line_refuses_the_whole_table(line: bytes) -> None:
    assert _assess(_line()).refusal is None
    result = _assess(_line(), line)
    assert result.refusal is MountRefusal.MOUNT_TABLE_MALFORMED
    assert result.mount_point is None
    assert result.mount_options == ()


def test_a_malformed_line_of_another_mount_still_refuses() -> None:
    broken = b"40 22 0:30 / /proc relatime - proc proc rw"
    assert _assess(_line(), broken).refusal is MountRefusal.MOUNT_TABLE_MALFORMED


def test_a_table_that_holds_no_mount_for_the_path_is_refused() -> None:
    assert assess_data_mount("/data", b"").refusal is MountRefusal.MOUNT_NOT_FOUND
    assert assess_data_mount("/data", b"\n\n").refusal is MountRefusal.MOUNT_NOT_FOUND
    only_other = _table(_line(point=b"/other"))
    assert assess_data_mount("/data", only_other).refusal is MountRefusal.MOUNT_NOT_FOUND


@pytest.mark.parametrize("path", ["data/state", "", "./data", "C:/data"])
def test_a_path_that_is_not_absolute_is_refused(path: str) -> None:
    result = assess_data_mount(path, _table(ROOT_LINE, _line()))
    assert result.refusal is MountRefusal.PATH_NOT_ABSOLUTE
    assert result.mount_point is None


def test_the_mount_table_is_bytes() -> None:
    with pytest.raises(TypeError, match=r"must be bytes"):
        assess_data_mount("/data", _table(_line()).decode("ascii"))  # type: ignore[arg-type]


def test_the_mount_refusals_are_closed() -> None:
    assert [member.value for member in MountRefusal] == [
        "PATH_NOT_ABSOLUTE",
        "MOUNT_TABLE_MALFORMED",
        "MOUNT_NOT_FOUND",
        "FILE_SYSTEM_NOT_LOCAL_DISK",
        "STORE_READONLY",
        "NOBARRIER",
        "BARRIER_ZERO",
        "DATA_WRITEBACK",
    ]
