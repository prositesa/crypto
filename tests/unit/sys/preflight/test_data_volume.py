"""FN23 (bounded component): the install anchor, its truth table and the data mount options."""

import ast
import errno
import hashlib
import hmac
import os
import stat
import sys
from dataclasses import replace
from itertools import count, product
from pathlib import Path
from typing import Final

import pytest

from trader.sys.preflight import data_volume
from trader.sys.preflight.data_volume import (
    ANCHOR_NAME,
    ANCHOR_TEMP_NAME,
    EXIT_DATA_VOLUME,
    INSTALL_ID_INFO,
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
# Arabic-Indic (U+0660..U+0669) and Extended Arabic-Indic (U+06F0..U+06F9) digits of "2026".
ARABIC_INDIC_2026: Final = "\u0662\u0660\u0662\u0666"
EXTENDED_ARABIC_INDIC_2026: Final = "\u06f2\u06f0\u06f2\u06f6"


def _anchor(install_id: str = KEY_INSTALL_ID) -> InstallAnchor:
    return InstallAnchor(install_id=install_id, created_utc="2026-11-12T08:30:00Z", release="0.1.3")


def _module_source() -> str:
    return Path(data_volume.__file__).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# The identifier
# ---------------------------------------------------------------------------


def _reference_first_block(key_material: bytes, info: bytes) -> bytes:
    """Test-only RFC 5869 reference (no salt, first expand block); the product never runs it."""
    pseudo_random = hmac.new(bytes(32), key_material, hashlib.sha256).digest()
    return hmac.new(pseudo_random, info + b"\x01", hashlib.sha256).digest()


def test_the_reference_gives_the_rfc5869_vector_without_salt_and_info() -> None:
    # RFC 5869 A.3: IKM 22 bytes of 0x0b, no salt, no info; the first 32 bytes of the OKM.
    block = _reference_first_block(bytes([0x0B]) * 22, b"")
    assert block.hex() == "8da4e775a563c18f715f802a063c5a31b8a11f5c5ee1879ec3454e5f3c738d2d"


def test_the_known_answer_vector_for_the_vault_owner_derivation() -> None:
    # The cross-check the vault owner's derivation must reproduce (label INSTALL_ID_INFO).
    assert INSTALL_ID_INFO == b"trader-install-id-v1"
    assert _reference_first_block(KEY, INSTALL_ID_INFO).hex()[:32] == KEY_INSTALL_ID
    assert _reference_first_block(bytes(32), INSTALL_ID_INFO).hex()[:32] == ZERO_KEY_INSTALL_ID
    assert _reference_first_block(KEY, b"trader-install-id-v2").hex()[:32] != KEY_INSTALL_ID


_KEYED_MODULES: Final = ("hashlib", "hmac", "cryptography", "trader.admin")
_DYNAMIC_IMPORTERS: Final = frozenset({"import_module", "__import__"})
# The package of data_volume: a relative import is resolved from it.
_MODULE_PACKAGE: Final = "trader.sys.preflight"


def _absolute_module(node: ast.ImportFrom) -> str:
    if not node.level:
        return node.module or ""
    parts = _MODULE_PACKAGE.split(".")
    base = parts[: len(parts) - (node.level - 1)]
    return ".".join([*base, *([node.module] if node.module else [])])


def _is_dynamic_import(call: ast.Call) -> bool:
    if isinstance(call.func, ast.Name):
        return call.func.id in _DYNAMIC_IMPORTERS
    return isinstance(call.func, ast.Attribute) and call.func.attr in _DYNAMIC_IMPORTERS


def _imported_names(tree: ast.AST) -> list[str]:
    """Every module name an import statement or a literal dynamic import can load."""
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            module = _absolute_module(node)
            # ``from trader import admin`` loads trader.admin: the alias names count too.
            names += [module, *(f"{module}.{alias.name}" for alias in node.names)]
        elif isinstance(node, ast.Call) and _is_dynamic_import(node) and node.args:
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                names.append(first.value)
    return names


def _keyed_imports(source: str) -> set[str]:
    return {
        root
        for name in _imported_names(ast.parse(source))
        for root in _KEYED_MODULES
        if name == root or name.startswith(root + ".")
    }


def _dynamic_imports(source: str) -> int:
    return sum(
        isinstance(node, ast.Call) and _is_dynamic_import(node)
        for node in ast.walk(ast.parse(source))
    )


def test_the_module_holds_no_key_derivation_and_no_keyed_primitive() -> None:
    source = _module_source()
    assert _keyed_imports(source) == set()
    assert _dynamic_imports(source) == 0
    assert not hasattr(data_volume, "derive_install_id")
    # The second control bites: a dynamic import with a computed name is counted.
    assert _dynamic_imports(f"{source}\nimportlib.import_module(name)\n") == 1


@pytest.mark.parametrize(
    ("addition", "found"),
    [
        ("import hashlib", {"hashlib"}),
        ("import hmac as mac", {"hmac"}),
        ("from cryptography.hazmat.primitives.kdf.hkdf import HKDF", {"cryptography"}),
        ("from trader.admin.vault import fileformat", {"trader.admin"}),
        ("from trader import admin", {"trader.admin"}),
        ("from trader import admin as owner", {"trader.admin"}),
        ("from ... import admin", {"trader.admin"}),
        ("import importlib\nimportlib.import_module('hashlib')", {"hashlib"}),
        (
            "from importlib import import_module\nimport_module('trader.admin.vault')",
            {"trader.admin"},
        ),
        ("__import__('hmac')", {"hmac"}),
        ("import builtins\nbuiltins.__import__('cryptography.fernet')", {"cryptography"}),
        # whole names only: a longer name that starts with a keyed one is not keyed
        ("import hashlibx", set()),
        ("from trader import administration", set()),
        ("from trader.sys import admin", set()),
    ],
)
def test_the_keyed_import_scan_finds_every_form_that_is_added(
    addition: str, found: set[str]
) -> None:
    source = _module_source()
    assert _keyed_imports(source) == set()
    assert _keyed_imports(f"{source}\n{addition}\n") == found


def _os_calls(source: str) -> set[str]:
    return {
        node.func.attr
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "os"
    }


def test_the_anchor_is_published_by_a_link_and_never_by_a_rename() -> None:
    source = _module_source()
    calls = _os_calls(source)
    assert "link" in calls
    assert calls.isdisjoint({"replace", "rename", "renames"})
    # The control bites: an added rename is seen.
    assert "replace" in _os_calls(f"{source}\nos.replace('a', 'b')\n")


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
        # ASCII digits only: \d would take every Unicode decimal digit and int() reads them
        ("created_utc", f"{ARABIC_INDIC_2026}-11-12T08:30:00Z"),
        ("created_utc", "2026-11-12T08:30:0\u0660Z"),
        ("created_utc", f"{EXTENDED_ARABIC_INDIC_2026}-11-12T08:30:00Z"),
        ("created_utc", "2026-\u0661\u0661-12T08:30:00Z"),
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
        # Arabic-Indic digits in the canonical escape form: the bytes would round-trip, so only
        # the ASCII-digit grammar refuses them
        CANONICAL.replace(b"2026", b"\\u0662\\u0660\\u0662\\u0666"),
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

_SERIALS: Final = count(2)


class _Node:
    def __init__(self, mode: int, uid: int) -> None:
        self.mode = mode
        self.uid = uid
        self.nlink = 1
        self.data = bytearray()
        self.version = 0
        self.offset = 0
        # The inode number: never reused, so two files never share an identity.
        self.serial = next(_SERIALS)


class _Stat:
    def __init__(self, record: _Node) -> None:
        self.st_mode = record.mode
        self.st_uid = record.uid
        self.st_nlink = record.nlink
        self.st_dev = 7
        self.st_ino = record.serial
        self.st_size = len(record.data)
        self.st_mtime_ns = record.version
        self.st_ctime_ns = record.version


class RecordingFiles:
    """An in-memory directory with the ``os`` calls of the anchor; every effect is recorded.

    It has no ``replace`` or ``rename``: the anchor is published by a link only.
    """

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
        self.handles: dict[int, tuple[str, _Node]] = {}
        self.events: list[tuple[object, ...]] = []
        self.synced: list[_Node] = []
        self.failing: set[str] = set()
        self.write_chunk = 1 << 20
        self._next = 10

    def _fail(self, what: str, code: int = errno.EIO) -> None:
        if what in self.failing:
            raise OSError(code, what)

    def _handle(self, name: str, node: _Node) -> int:
        self._next += 1
        self.handles[self._next] = (name, node)
        return self._next

    def _in_directory(self, descriptor: int) -> None:
        assert self.handles[descriptor][1] is self.directory

    def open(
        self, path: object, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        if dir_fd is None:
            self.events.append(("open_dir", flags))
            self._fail("open_dir")
            return self._handle("<dir>", self.directory)
        self._in_directory(dir_fd)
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
        name, node = self.handles[descriptor]
        self._fail(f"fstat:{name}")
        return _Stat(node)

    def stat(self, path: object, *, dir_fd: int, follow_symlinks: bool) -> _Stat:
        name = str(path)
        self.events.append(("stat", name, follow_symlinks))
        self._in_directory(dir_fd)
        self._fail(f"stat:{name}", errno.EACCES)
        node = self.nodes.get(name)
        if node is None:
            raise FileNotFoundError(errno.ENOENT, name)
        return _Stat(node)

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
        name, node = self.handles[descriptor]
        self.events.append(("fsync", name))
        self.synced.append(node)
        self._fail(f"fsync:{name}")

    def close(self, descriptor: int) -> None:
        name, _ = self.handles.pop(descriptor)
        self.events.append(("close", name))

    def link(
        self,
        source: str,
        target: str,
        *,
        src_dir_fd: int,
        dst_dir_fd: int,
        follow_symlinks: bool,
    ) -> None:
        self._in_directory(src_dir_fd)
        self._in_directory(dst_dir_fd)
        self.events.append(("link", source, target, follow_symlinks))
        self._fail("link")
        if target in self.nodes:
            raise FileExistsError(errno.EEXIST, target)
        node = self.nodes.get(source)
        if node is None:
            raise FileNotFoundError(errno.ENOENT, source)
        node.nlink += 1
        self.nodes[target] = node

    def unlink(self, path: str, *, dir_fd: int) -> None:
        self._in_directory(dir_fd)
        self.events.append(("unlink", path))
        self._fail(f"unlink:{path}")
        node = self.nodes.pop(path, None)
        if node is None:
            raise FileNotFoundError(errno.ENOENT, path)
        node.nlink -= 1

    def effects(self) -> list[tuple[object, ...]]:
        """What changed the directory or asked for durability, in order."""
        kinds = {"write", "fsync", "link", "unlink"}
        created = [
            event
            for event in self.events
            if event[0] in kinds or (event[0] == "open" and int(str(event[2])) & self.O_CREAT)
        ]
        return [event if event[0] != "open" else ("create", event[1]) for event in created]

    def fsync_count(self) -> int:
        return sum(1 for event in self.events if event[0] == "fsync")


@pytest.fixture
def files(monkeypatch: pytest.MonkeyPatch) -> RecordingFiles:
    layer = RecordingFiles()
    monkeypatch.setattr(data_volume, "os", layer)
    return layer


DATA: Final = Path("/data/state")
PUBLISH: Final = (
    ("create", ANCHOR_TEMP_NAME),
    ("write", ANCHOR_TEMP_NAME, len(CANONICAL)),
    ("fsync", ANCHOR_TEMP_NAME),
    ("link", ANCHOR_TEMP_NAME, ANCHOR_NAME, False),
    ("unlink", ANCHOR_TEMP_NAME),
    ("fsync", "<dir>"),
)


def test_the_write_is_temp_fsync_link_unlink_and_directory_fsync_in_that_order(
    files: RecordingFiles,
) -> None:
    write_install_anchor(DATA, _anchor(), owner_uid=UID)
    # The link does not follow a symbolic link (False) and the temporary name is removed
    # BEFORE the single directory fsync.
    assert files.effects() == list(PUBLISH)
    assert sorted(files.nodes) == [ANCHOR_NAME]
    assert files.nodes[ANCHOR_NAME].nlink == 1
    assert bytes(files.nodes[ANCHOR_NAME].data) == CANONICAL
    assert files.handles == {}
    # the temporary file is closed before it is linked
    order = [event for event in files.events if event[0] in {"close", "link"}]
    assert order[0] == ("close", ANCHOR_TEMP_NAME)
    assert order[1] == ("link", ANCHOR_TEMP_NAME, ANCHOR_NAME, False)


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
    assert files.effects()[-2:] == [("unlink", ANCHOR_TEMP_NAME), ("fsync", "<dir>")]
    assert sorted(files.nodes) == [ANCHOR_NAME]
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


def test_an_anchor_that_appears_before_the_link_is_kept_and_never_replaced(
    files: RecordingFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = _Node(stat.S_IFREG | 0o600, UID)
    other.data += _anchor(OTHER_INSTALL_ID).canonical()
    original_link = files.link

    def concurrent_start(
        source: str, target: str, *, src_dir_fd: int, dst_dir_fd: int, follow_symlinks: bool
    ) -> None:
        # Another start published its anchor after this writer found the name free.
        files.nodes.setdefault(ANCHOR_NAME, other)
        original_link(
            source,
            target,
            src_dir_fd=src_dir_fd,
            dst_dir_fd=dst_dir_fd,
            follow_symlinks=follow_symlinks,
        )

    monkeypatch.setattr(files, "link", concurrent_start)
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.ALREADY_PRESENT
    # the other anchor is kept untouched and the own temporary file is gone
    assert files.nodes == {ANCHOR_NAME: other}
    assert other.nlink == 1
    assert files.effects()[-2:] == [
        ("link", ANCHOR_TEMP_NAME, ANCHOR_NAME, False),
        ("unlink", ANCHOR_TEMP_NAME),
    ]
    assert ("fsync", "<dir>") not in files.effects()
    assert files.handles == {}
    assert read_install_anchor(DATA, owner_uid=UID) == _anchor(OTHER_INSTALL_ID)


def test_a_link_that_names_another_file_is_refused_and_nothing_is_removed(
    files: RecordingFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    foreign = _Node(stat.S_IFREG | 0o600, UID)
    foreign.data += b"another start"
    original_link = files.link

    def swapped(
        source: str, target: str, *, src_dir_fd: int, dst_dir_fd: int, follow_symlinks: bool
    ) -> None:
        # Another start replaced the temporary name between the write and the link.
        files.nodes[source] = foreign
        original_link(
            source,
            target,
            src_dir_fd=src_dir_fd,
            dst_dir_fd=dst_dir_fd,
            follow_symlinks=follow_symlinks,
        )

    monkeypatch.setattr(files, "link", swapped)
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.RECORD_CHANGED
    assert files.nodes == {ANCHOR_TEMP_NAME: foreign, ANCHOR_NAME: foreign}
    assert foreign.nlink == 2
    assert bytes(foreign.data) == b"another start"
    assert [event for event in files.effects() if event[0] == "unlink"] == []
    assert ("fsync", "<dir>") not in files.effects()
    assert files.handles == {}


def test_a_stale_private_temporary_file_is_removed_before_a_fresh_write(
    files: RecordingFiles,
) -> None:
    # Left by an earlier process: a crash before the link, or a failed fsync.
    stale = _Node(stat.S_IFREG | 0o600, UID)
    stale.data += b"partial"
    files.nodes[ANCHOR_TEMP_NAME] = stale
    write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert files.effects() == [("unlink", ANCHOR_TEMP_NAME), *PUBLISH]
    assert stale.nlink == 0
    # the stale file is never synced: the fresh file is another inode
    assert all(node is not stale for node in files.synced)
    assert sorted(files.nodes) == [ANCHOR_NAME]
    assert files.nodes[ANCHOR_NAME] is not stale
    assert bytes(files.nodes[ANCHOR_NAME].data) == CANONICAL
    assert files.handles == {}
    assert read_install_anchor(DATA, owner_uid=UID) == _anchor()


@pytest.mark.parametrize(
    ("mode", "uid", "nlink"),
    [
        (stat.S_IFREG | 0o644, UID, 1),
        (stat.S_IFREG | 0o600, UID + 1, 1),
        (stat.S_IFREG | 0o600, UID, 2),
        (stat.S_IFIFO | 0o600, UID, 1),
        (stat.S_IFDIR | 0o700, UID, 1),
        (stat.S_IFLNK | 0o777, UID, 1),
    ],
)
def test_a_temporary_name_this_writer_never_leaves_is_refused_and_left_alone(
    files: RecordingFiles, mode: int, uid: int, nlink: int
) -> None:
    stale = _Node(mode, uid)
    stale.nlink = nlink
    stale.data += b"partial"
    files.nodes[ANCHOR_TEMP_NAME] = stale
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.TEMP_PRESENT
    assert files.effects() == []
    assert files.nodes == {ANCHOR_TEMP_NAME: stale}
    assert stale.nlink == nlink
    assert bytes(stale.data) == b"partial"
    assert files.handles == {}


@pytest.mark.parametrize("failure", [f"stat:{ANCHOR_TEMP_NAME}", f"unlink:{ANCHOR_TEMP_NAME}"])
def test_a_temporary_name_that_cannot_be_inspected_or_removed_is_refused(
    files: RecordingFiles, failure: str
) -> None:
    stale = _Node(stat.S_IFREG | 0o600, UID)
    files.nodes[ANCHOR_TEMP_NAME] = stale
    files.failing.add(failure)
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.TEMP_PRESENT
    assert files.nodes == {ANCHOR_TEMP_NAME: stale}
    # nothing was created, written, linked or synced
    assert [event for event in files.effects() if event[0] != "unlink"] == []
    assert files.handles == {}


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


def test_a_failed_link_removes_the_temporary_file_and_skips_the_directory_fsync(
    files: RecordingFiles,
) -> None:
    files.failing.add("link")
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.WRITE_FAILED
    assert files.effects()[-2:] == [
        ("link", ANCHOR_TEMP_NAME, ANCHOR_NAME, False),
        ("unlink", ANCHOR_TEMP_NAME),
    ]
    assert ("fsync", "<dir>") not in files.effects()
    assert files.nodes == {}
    assert files.handles == {}


def test_a_publish_whose_temporary_name_stayed_is_settled_by_the_next_read(
    files: RecordingFiles,
) -> None:
    files.failing.add(f"unlink:{ANCHOR_TEMP_NAME}")
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.WRITE_FAILED
    node = files.nodes[ANCHOR_NAME]
    assert files.nodes == {ANCHOR_NAME: node, ANCHOR_TEMP_NAME: node}
    assert node.nlink == 2
    assert ("fsync", "<dir>") not in files.effects()
    files.failing.clear()
    mark = len(files.effects())
    assert read_install_anchor(DATA, owner_uid=UID) == _anchor()
    assert files.effects()[mark:] == [("unlink", ANCHOR_TEMP_NAME), ("fsync", "<dir>")]
    assert files.nodes == {ANCHOR_NAME: node}
    assert node.nlink == 1
    # settled once: the next read removes and syncs nothing
    mark = len(files.effects())
    assert read_install_anchor(DATA, owner_uid=UID) == _anchor()
    assert files.effects()[mark:] == []
    assert files.handles == {}


def test_a_crash_between_the_link_and_the_removal_is_settled_by_the_read(
    files: RecordingFiles,
) -> None:
    write_install_anchor(DATA, _anchor(), owner_uid=UID)
    node = files.nodes[ANCHOR_NAME]
    # the state a crash after the link and before the removal leaves
    files.nodes[ANCHOR_TEMP_NAME] = node
    node.nlink = 2
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(OTHER_INSTALL_ID), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.ALREADY_PRESENT
    mark = len(files.effects())
    assert read_install_anchor(DATA, owner_uid=UID) == _anchor()
    assert files.effects()[mark:] == [("unlink", ANCHOR_TEMP_NAME), ("fsync", "<dir>")]
    assert files.nodes == {ANCHOR_NAME: node}
    assert node.nlink == 1
    assert files.handles == {}


@pytest.mark.parametrize("case", ["no temporary name", "another file", "three names", "open mode"])
def test_a_second_name_that_is_not_an_interrupted_publish_is_refused_and_kept(
    files: RecordingFiles, case: str
) -> None:
    write_install_anchor(DATA, _anchor(), owner_uid=UID)
    node = files.nodes[ANCHOR_NAME]
    node.nlink = 2
    if case == "another file":
        files.nodes[ANCHOR_TEMP_NAME] = _Node(stat.S_IFREG | 0o600, UID)
    elif case == "three names":
        files.nodes[ANCHOR_TEMP_NAME] = node
        node.nlink = 3
    elif case == "open mode":
        files.nodes[ANCHOR_TEMP_NAME] = node
        node.mode = stat.S_IFREG | 0o644
    before = dict(files.nodes)
    mark = len(files.effects())
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.RECORD_UNSAFE
    assert files.nodes == before
    assert files.effects()[mark:] == []
    assert files.handles == {}


def test_settling_an_interrupted_publish_fails_closed_and_never_syncs_twice(
    files: RecordingFiles,
) -> None:
    write_install_anchor(DATA, _anchor(), owner_uid=UID)
    node = files.nodes[ANCHOR_NAME]
    files.nodes[ANCHOR_TEMP_NAME] = node
    node.nlink = 2
    files.failing.add(f"unlink:{ANCHOR_TEMP_NAME}")
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.RECORD_UNSAFE
    assert files.nodes == {ANCHOR_NAME: node, ANCHOR_TEMP_NAME: node}
    files.failing.clear()
    files.failing.add("fsync:<dir>")
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.FSYNC_FAILED
    assert files.nodes == {ANCHOR_NAME: node}
    assert node.nlink == 1
    files.failing.clear()
    syncs = files.fsync_count()
    assert read_install_anchor(DATA, owner_uid=UID) == _anchor()
    assert files.fsync_count() == syncs
    assert files.handles == {}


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


def test_a_directory_that_cannot_be_inspected_is_refused_and_its_descriptor_closed(
    files: RecordingFiles,
) -> None:
    files.failing.add("fstat:<dir>")
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.DIRECTORY_UNSAFE
    assert files.handles == {}
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(DATA, owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.DIRECTORY_UNSAFE
    assert files.handles == {}
    assert files.effects() == []


def test_an_anchor_name_that_cannot_be_inspected_refuses_the_write_closed(
    files: RecordingFiles,
) -> None:
    # EACCES is a refusal, never absence: it is not a raw OSError either.
    files.failing.add(f"stat:{ANCHOR_NAME}")
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(DATA, _anchor(), owner_uid=UID)
    assert caught.value.reason is AnchorRefusal.RECORD_UNSAFE
    assert files.effects() == []
    assert files.nodes == {}
    assert files.handles == {}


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
def test_a_real_failed_fsync_is_called_once_and_the_next_write_uses_a_fresh_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path.chmod(0o700)
    uid = os.geteuid()
    real_fsync = os.fsync
    failed: list[int] = []

    def failing(descriptor: int) -> None:
        failed.append(os.fstat(descriptor).st_ino)
        raise OSError(errno.EIO, "injected")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", failing)
        with pytest.raises(AnchorError) as caught:
            write_install_anchor(tmp_path, _anchor(), owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.FSYNC_FAILED
    assert len(failed) == 1
    stale = tmp_path / ANCHOR_TEMP_NAME
    assert [entry.name for entry in tmp_path.iterdir()] == [ANCHOR_TEMP_NAME]
    assert read_install_anchor(tmp_path, owner_uid=uid) is None
    # Held open, the stale file keeps its inode: no later file can take its number.
    held = os.open(stale, os.O_RDONLY | os.O_CLOEXEC)
    try:
        assert os.fstat(held).st_ino == failed[0]
        synced: list[int] = []

        def recording(descriptor: int) -> None:
            synced.append(os.fstat(descriptor).st_ino)
            real_fsync(descriptor)

        with monkeypatch.context() as patch:
            patch.setattr(os, "fsync", recording)
            write_install_anchor(tmp_path, _anchor(), owner_uid=uid)
        # the fresh temporary file and the directory, never the stale file again
        assert len(synced) == 2
        assert failed[0] not in synced
        assert os.fstat(held).st_nlink == 0
    finally:
        os.close(held)
    assert [entry.name for entry in tmp_path.iterdir()] == [ANCHOR_NAME]
    assert read_install_anchor(tmp_path, owner_uid=uid) == _anchor()


@ONLY_LINUX
def test_a_real_anchor_that_appears_before_the_link_is_never_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path.chmod(0o700)
    uid = os.geteuid()
    record = tmp_path / ANCHOR_NAME
    other = _anchor(OTHER_INSTALL_ID).canonical()
    real_fsync = os.fsync

    def concurrent_start(descriptor: int) -> None:
        # The fsync of the temporary file: another start publishes its anchor meanwhile.
        real_fsync(descriptor)
        if not record.exists():
            record.write_bytes(other)
            record.chmod(0o600)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", concurrent_start)
        with pytest.raises(AnchorError) as caught:
            write_install_anchor(tmp_path, _anchor(), owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.ALREADY_PRESENT
    assert [entry.name for entry in tmp_path.iterdir()] == [ANCHOR_NAME]
    assert record.read_bytes() == other
    assert record.lstat().st_nlink == 1
    assert read_install_anchor(tmp_path, owner_uid=uid) == _anchor(OTHER_INSTALL_ID)


@ONLY_LINUX
def test_a_real_publish_stopped_between_link_and_removal_is_settled_by_the_read(
    tmp_path: Path,
) -> None:
    tmp_path.chmod(0o700)
    uid = os.geteuid()
    write_install_anchor(tmp_path, _anchor(), owner_uid=uid)
    record = tmp_path / ANCHOR_NAME
    os.link(record, tmp_path / ANCHOR_TEMP_NAME)
    assert record.lstat().st_nlink == 2
    with pytest.raises(AnchorError) as caught:
        write_install_anchor(tmp_path, _anchor(OTHER_INSTALL_ID), owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.ALREADY_PRESENT
    assert read_install_anchor(tmp_path, owner_uid=uid) == _anchor()
    assert [entry.name for entry in tmp_path.iterdir()] == [ANCHOR_NAME]
    assert record.lstat().st_nlink == 1
    # a second name that is not the temporary name is still refused and kept
    os.link(record, tmp_path / "elsewhere")
    with pytest.raises(AnchorError) as caught:
        read_install_anchor(tmp_path, owner_uid=uid)
    assert caught.value.reason is AnchorRefusal.RECORD_UNSAFE
    assert sorted(entry.name for entry in tmp_path.iterdir()) == sorted([ANCHOR_NAME, "elsewhere"])


# ---------------------------------------------------------------------------
# The decision
# ---------------------------------------------------------------------------

# Every row: (anchor, core.db present, vault present, first-run token present) -> decision.
TRUTH_TABLE: Final = (
    (AnchorState.ABSENT, False, False, False, VolumeDecision.DATA_VOLUME_MISSING),
    (AnchorState.ABSENT, False, False, True, VolumeDecision.WRITE_ANCHOR_FIRST_RUN),
    (AnchorState.ABSENT, False, True, False, VolumeDecision.INIT_INTERRUPTED),
    (AnchorState.ABSENT, False, True, True, VolumeDecision.WRITE_ANCHOR_FIRST_RUN),
    (AnchorState.ABSENT, True, False, False, VolumeDecision.VAULT_MISSING),
    (AnchorState.ABSENT, True, False, True, VolumeDecision.VAULT_MISSING),
    (AnchorState.ABSENT, True, True, False, VolumeDecision.WRITE_ANCHOR_LEGACY),
    (AnchorState.ABSENT, True, True, True, VolumeDecision.WRITE_ANCHOR_LEGACY),
    (AnchorState.MATCH, False, False, False, VolumeDecision.VAULT_MISSING),
    (AnchorState.MATCH, False, False, True, VolumeDecision.VAULT_MISSING),
    (AnchorState.MATCH, False, True, False, VolumeDecision.OK),
    (AnchorState.MATCH, False, True, True, VolumeDecision.OK),
    (AnchorState.MATCH, True, False, False, VolumeDecision.VAULT_MISSING),
    (AnchorState.MATCH, True, False, True, VolumeDecision.VAULT_MISSING),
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


def _facts(anchor: AnchorState, core_db: bool, vault: bool, token: bool) -> VolumeFacts:
    return VolumeFacts(
        anchor=anchor, core_db_present=core_db, vault_present=vault, first_run_token_present=token
    )


def test_the_truth_table_names_every_combination_of_facts_once() -> None:
    rows = [row[:4] for row in TRUTH_TABLE]
    assert sorted(rows) == sorted(product(AnchorState, (False, True), (False, True), (False, True)))
    assert len(set(rows)) == len(rows) == 24


@pytest.mark.parametrize(("anchor", "core_db", "vault", "token", "expected"), TRUTH_TABLE)
def test_the_decision_of_every_row(
    anchor: AnchorState, core_db: bool, vault: bool, token: bool, expected: VolumeDecision
) -> None:
    assert decide(_facts(anchor, core_db, vault, token)) is expected


def test_an_anchor_or_core_db_without_the_vault_is_refused_never_ok_or_legacy() -> None:
    keyed = [
        (anchor, core_db, token)
        for anchor, core_db, token in product(AnchorState, (False, True), (False, True))
        if anchor is not AnchorState.ABSENT or core_db
    ]
    assert len(keyed) == 10
    for anchor, core_db, token in keyed:
        decision = decide(_facts(anchor, core_db, vault=False, token=token))
        assert decision in REFUSING_DECISIONS
        assert decision not in {VolumeDecision.OK, VolumeDecision.WRITE_ANCHOR_LEGACY}


def test_a_vault_alone_without_a_token_is_an_interrupted_init_not_a_missing_volume() -> None:
    facts = _facts(AnchorState.ABSENT, core_db=False, vault=True, token=False)
    assert decide(facts) is VolumeDecision.INIT_INTERRUPTED
    assert VolumeDecision.INIT_INTERRUPTED in REFUSING_DECISIONS
    # without the vault the same volume is the missing volume
    assert decide(replace(facts, vault_present=False)) is VolumeDecision.DATA_VOLUME_MISSING
    # with the token, init writes the anchor for the vault it created
    assert (
        decide(replace(facts, first_run_token_present=True))
        is VolumeDecision.WRITE_ANCHOR_FIRST_RUN
    )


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
        frozenset(
            {
                VolumeDecision.WRONG_VOLUME_OR_KEY,
                VolumeDecision.DATA_VOLUME_MISSING,
                VolumeDecision.VAULT_MISSING,
                VolumeDecision.INIT_INTERRUPTED,
            }
        )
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
        "VAULT_MISSING",
        "INIT_INTERRUPTED",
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


def test_the_anchor_state_compares_the_read_anchor_with_the_expected_id() -> None:
    assert anchor_state(None, KEY_INSTALL_ID) is AnchorState.ABSENT
    assert anchor_state(_anchor(), KEY_INSTALL_ID) is AnchorState.MATCH
    assert anchor_state(_anchor(), ZERO_KEY_INSTALL_ID) is AnchorState.MISMATCH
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
    with pytest.raises(TypeError, match=r"vault_present"):
        VolumeFacts(
            anchor=AnchorState.ABSENT,
            core_db_present=False,
            vault_present="yes",  # type: ignore[arg-type]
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
    ("super_options", "expected"),
    [
        (b"rw,barrier=0", MountRefusal.BARRIER_ZERO),
        (b"rw,barrier=00", MountRefusal.BARRIER_ZERO),
        (b"rw,barrier=000000", MountRefusal.BARRIER_ZERO),
        # longer than int()'s default digit limit: judged by its digits, never by int()
        (b"rw,barrier=" + b"0" * 5000, MountRefusal.BARRIER_ZERO),
        (b"rw,barrier=1", None),
        (b"rw,barrier=01", None),
        (b"rw,barrier=10", None),
        (b"rw,barrier", None),
    ],
)
def test_barrier_is_judged_by_its_integer_value(
    super_options: bytes, expected: MountRefusal | None
) -> None:
    assert _assess(_line(super_options=super_options)).refusal is expected


@pytest.mark.parametrize(
    "super_options",
    [
        # a field after the super options
        b"rw extra",
        b"rw,errors=remount-ro shared:2",
        # an upper-case option name
        b"rw,NOBARRIER",
        b"rw,Barrier=0",
        b"rw,DATA=writeback",
        b"rw,Errors=remount-ro",
        b"RW,errors=remount-ro",
        # a barrier value that is not ASCII decimal digits
        b"rw,barrier=x",
        b"rw,barrier=",
        b"rw,barrier=-0",
        b"rw,barrier=+1",
        b"rw,barrier=0x0",
        b"rw,barrier= 0",
        "rw,barrier=\u0660".encode(),
        rb"rw,barrier=\060",
        # a raw control byte or an empty name inside a word
        b"rw,a\x01b",
        b"rw,a\x7fb",
        b"rw,\tdata=writeback",
        b"rw,=x",
        # the access mode is not first
        b"errors=remount-ro",
        b"errors=remount-ro,rw",
        # an octal escape above \377 is no byte
        rb"rw,subvol=/a\400",
    ],
)
def test_super_options_the_kernel_never_writes_refuse_the_table(super_options: bytes) -> None:
    assert _assess(_line()).refusal is None
    result = _assess(_line(super_options=super_options))
    assert result.refusal is MountRefusal.MOUNT_TABLE_MALFORMED
    assert result.mount_point is None
    assert result.super_options == ()


@pytest.mark.parametrize("options", [b"rw,NOATIME", b"RW,relatime", b"rw,rel\x0batime"])
def test_mount_options_the_kernel_never_writes_refuse_the_table(options: bytes) -> None:
    assert _assess(_line()).refusal is None
    assert _assess(_line(options=options)).refusal is MountRefusal.MOUNT_TABLE_MALFORMED


def test_a_shape_the_kernel_never_writes_on_another_mount_still_refuses_the_table() -> None:
    other = _line(point=b"/other", super_options=b"rw,NOBARRIER")
    assert _assess(_line(), _line(point=b"/other")).refusal is None
    assert _assess(_line(), other).refusal is MountRefusal.MOUNT_TABLE_MALFORMED


def test_an_upper_case_value_is_kept_and_accepted() -> None:
    result = _assess(_line(file_system=b"btrfs", super_options=b"rw,subvol=/Data,space_cache=v2"))
    assert result.refusal is None
    assert result.super_options == ("rw", "subvol=/Data", "space_cache=v2")


def test_a_table_with_a_carriage_return_is_malformed() -> None:
    healthy = _table(ROOT_LINE, _line())
    assert assess_data_mount("/data/state", healthy).refusal is None
    crlf = healthy.replace(b"\n", b"\r\n")
    assert assess_data_mount("/data/state", crlf).refusal is MountRefusal.MOUNT_TABLE_MALFORMED
    # a CR inside a path of another mount is not told apart: refused as well
    with_cr = _assess(_line(), _line(point=b"/me\rdia"))
    assert with_cr.refusal is MountRefusal.MOUNT_TABLE_MALFORMED


def test_an_escape_above_377_in_a_path_refuses_the_table() -> None:
    result = _assess(_line(), _line(point=rb"/da\777ta"))
    assert result.refusal is MountRefusal.MOUNT_TABLE_MALFORMED
    assert result.mount_point is None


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


@pytest.mark.parametrize(
    "path",
    [
        "/data/../tmp",
        "/data/../data/state",
        "/data/./state",
        "/data/.",
        "/data//state",
        "/data/state/",
        "//data/state",
    ],
)
def test_a_path_that_is_not_normalised_is_refused_not_judged_by_its_prefix(path: str) -> None:
    table = _table(ROOT_LINE, _line())
    assert assess_data_mount("/data/state", table).refusal is None
    # the root is a normalised path: it is judged, not refused for its form
    assert assess_data_mount("/", table).refusal is MountRefusal.FILE_SYSTEM_NOT_LOCAL_DISK
    result = assess_data_mount(path, table)
    assert result.refusal is MountRefusal.PATH_NOT_NORMALISED
    assert result.mount_point is None


def test_the_mount_table_is_bytes() -> None:
    with pytest.raises(TypeError, match=r"must be bytes"):
        assess_data_mount("/data", _table(_line()).decode("ascii"))  # type: ignore[arg-type]


def test_the_mount_refusals_are_closed() -> None:
    assert [member.value for member in MountRefusal] == [
        "PATH_NOT_ABSOLUTE",
        "PATH_NOT_NORMALISED",
        "MOUNT_TABLE_MALFORMED",
        "MOUNT_NOT_FOUND",
        "FILE_SYSTEM_NOT_LOCAL_DISK",
        "STORE_READONLY",
        "NOBARRIER",
        "BARRIER_ZERO",
        "DATA_WRITEBACK",
    ]
