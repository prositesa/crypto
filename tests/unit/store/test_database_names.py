"""Plain database names and path lengths on Linux (SWSC-01, SWSC-14; Linux port task L2).

SW-1 needs one name per file: ``DatabaseSettings`` and the resolver refuse what cannot be a plain
name or path (NUL and control characters, ``..`` segments), and the file plus its longest sidecar
(``.writer-lock``) must fit NAME_MAX and PATH_MAX of <linux/limits.h>, both counted in bytes of
the file system encoding (exact boundaries below). The Windows rules (trailing dots and spaces,
streams, device names, 8.3 short names, MAX_PATH 260) were deleted with their code; the
volume tests moved to test_volume.py (the mount table replaced the drive type).
"""

import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from trader.store import (
    DatabaseSettings,
    StoreError,
    StoreRefusal,
    SynchronousMode,
    core_database_settings,
    resolve_database_file,
)
from trader.store import database_file as database_file_module
from trader.store.constants import NAME_MAX, PATH_MAX, WRITER_LOCK_SUFFIX
from trader.store.database_file import (
    LONGEST_SIDECAR_SUFFIX,
    database_name_problem,
    database_path_problem,
)

# The Arabic word for market: three letters, two bytes each in UTF-8.
ARABIC_WORD = "\N{ARABIC LETTER SEEN}\N{ARABIC LETTER WAW}\N{ARABIC LETTER QAF}"

# -- file name rules (settings and resolver share ``database_name_problem``) ----------------

REFUSED_NAMES = {
    "dot-dot": "..",
    "NUL": "core\x00.db",
    "control character": "core\x01.db",
    "escape": "core\x1b[31m.db",
    "newline": "core\n.db",
    "tab": "core\t.db",
    "delete": "core\x7f.db",
    "right-to-left override": "core\N{RIGHT-TO-LEFT OVERRIDE}.db",
    "zero-width joiner": "core\N{ZERO WIDTH JOINER}.db",
    "line separator": "core\N{LINE SEPARATOR}.db",
    "no-break space": "core\N{NO-BREAK SPACE}.db",
}


@pytest.mark.parametrize("name", REFUSED_NAMES.values(), ids=REFUSED_NAMES.keys())
def test_a_name_that_is_not_plain_is_refused(tmp_path: Path, name: str) -> None:
    assert database_name_problem(name) is not None
    with pytest.raises(ValidationError):
        DatabaseSettings(path=tmp_path / "x" / name, synchronous=SynchronousMode.FULL)


@pytest.mark.parametrize(
    "name",
    [
        "core.db",
        "market.db",
        "CORE.DB",  # a different file on Linux, not a second spelling
        "core.db.",  # trailing dots and spaces are ordinary characters on Linux
        "core.db ",
        "core.sqlite3",
        "my database.db",
        "CON",
        "nul.db",
        "A_LONG~1.DB",
        "core:stream.db",
        'quote".db',
        "star*.db",
        "a.b.c",
        "core-1.db",
        "...db",
    ],
)
def test_ordinary_names_are_accepted(tmp_path: Path, name: str) -> None:
    assert database_name_problem(name) is None
    assert (
        DatabaseSettings(path=tmp_path / name, synchronous=SynchronousMode.FULL).path.name == name
    )


def test_the_default_file_names_are_plain(tmp_path: Path) -> None:
    assert core_database_settings(tmp_path).path.name == "core.db"


@pytest.mark.parametrize("name", ["", "."])
def test_an_empty_name_and_a_dot_are_refused(name: str) -> None:
    """``Path`` drops a trailing ``.`` segment, so these reach the rule only as bare names."""
    assert database_name_problem(name) is not None


def test_a_name_the_file_system_encoding_cannot_write_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Leg A of the gate runs with an ASCII file system encoding: a non-ASCII name would make the
    kernel call raise ``UnicodeEncodeError`` instead of a Store refusal."""

    def ascii_only(text: str | bytes) -> bytes:
        assert isinstance(text, str)
        return text.encode("ascii")

    monkeypatch.setattr(os, "fsencode", ascii_only)
    problem = database_name_problem(f"{ARABIC_WORD}.db")
    assert problem is not None
    assert "encoding" in problem
    path_problem = database_path_problem(Path(f"/data/{ARABIC_WORD}/core.db"))
    assert path_problem is not None
    assert "encoding" in path_problem


def test_a_non_ascii_name_follows_the_encoding_of_the_process() -> None:
    """Arabic letters are two bytes each in UTF-8 (the router's encoding, leg B); with an ASCII
    encoding (leg A) the same name is refused instead of crashing a kernel call."""
    name = f"{ARABIC_WORD}.db"
    try:
        encoded = os.fsencode(name)
    except UnicodeEncodeError:
        problem = database_name_problem(name)
        assert problem is not None
        assert "encoding" in problem
    else:
        assert len(encoded) == 9
        assert database_name_problem(name) is None


# -- NAME_MAX: exact boundary in bytes -------------------------------------------------------------


def test_the_longest_sidecar_is_the_writer_lock() -> None:
    assert len(WRITER_LOCK_SUFFIX) == LONGEST_SIDECAR_SUFFIX == 12


def test_the_longest_accepted_name_leaves_room_for_the_lock_sidecar_and_the_next_is_refused(
    tmp_path: Path,
) -> None:
    longest = "a" * (NAME_MAX - LONGEST_SIDECAR_SUFFIX)
    assert len(longest) == 243
    assert database_name_problem(longest) is None
    assert len(longest + WRITER_LOCK_SUFFIX) == NAME_MAX  # the sidecar exactly fits
    too_long = longest + "a"
    problem = database_name_problem(too_long)
    assert problem is not None
    assert "NAME_MAX" in problem
    with pytest.raises(ValidationError, match="too long"):
        DatabaseSettings(path=tmp_path / too_long, synchronous=SynchronousMode.FULL)


def test_the_name_limit_is_counted_in_bytes() -> None:
    """Two-byte characters halve the room (``os.fsencode`` decides, as the kernel counts)."""
    two_byte = "\N{LATIN SMALL LETTER E WITH ACUTE}"
    try:
        os.fsencode(two_byte)
    except UnicodeEncodeError:
        assert database_name_problem(two_byte) is not None  # leg A: not writable at all
        return
    fits = two_byte * ((NAME_MAX - LONGEST_SIDECAR_SUFFIX) // 2)
    assert database_name_problem(fits) is None
    assert database_name_problem(fits + two_byte) is not None


def test_a_real_file_with_the_longest_name_and_its_sidecar_can_exist(tmp_path: Path) -> None:
    """The boundary is the kernel's: the name and its lock sidecar can both be created."""
    longest = tmp_path / ("a" * (NAME_MAX - LONGEST_SIDECAR_SUFFIX))
    longest.write_bytes(b"")
    (tmp_path / (longest.name + WRITER_LOCK_SUFFIX)).write_bytes(b"")
    with pytest.raises(OSError, match="too long"):
        (tmp_path / (longest.name + WRITER_LOCK_SUFFIX + "x")).write_bytes(b"")


# -- PATH_MAX: exact boundary in bytes -------------------------------------------------------------


def path_of_length(length: int) -> Path:
    """An absolute database path whose text is exactly ``length`` bytes long (200-byte dirs)."""
    tail = "/core.db"
    directories: list[str] = []
    remaining = length - len(tail)
    while remaining > 0:
        size = min(200, remaining - 1)
        directories.append("d" * size)
        remaining -= size + 1
    path = Path("/" + "/".join(directories) + tail)
    assert len(str(path)) == length
    return path


def test_the_longest_accepted_path_is_one_below_the_boundary_and_the_next_is_refused() -> None:
    """Path text plus the 12 bytes of ``.writer-lock`` must be below PATH_MAX (the NUL)."""
    accepted = PATH_MAX - 1 - LONGEST_SIDECAR_SUFFIX
    ok = path_of_length(accepted)
    too_long = path_of_length(accepted + 1)
    assert (len(str(ok)), len(str(too_long))) == (4083, 4084)
    assert database_path_problem(ok) is None
    problem = database_path_problem(too_long)
    assert problem is not None
    assert "PATH_MAX" in problem
    assert DatabaseSettings(path=ok, synchronous=SynchronousMode.FULL).path == ok
    with pytest.raises(ValidationError, match="too long"):
        DatabaseSettings(path=too_long, synchronous=SynchronousMode.FULL)
    assert len(str(ok)) + len(WRITER_LOCK_SUFFIX) == PATH_MAX - 1


def test_a_directory_name_longer_than_name_max_is_refused() -> None:
    assert database_path_problem(Path("/" + "d" * NAME_MAX + "/core.db")) is None
    problem = database_path_problem(Path("/" + "d" * (NAME_MAX + 1) + "/core.db"))
    assert problem is not None
    assert "NAME_MAX" in problem


# -- the directory part ----------------------------------------------------------------------------

REFUSED_PATHS = {
    "dot-dot segment": "/data/x/../core.db",
    "leading dot-dot": "/../data/core.db",
    "NUL in a directory": "/data/st\x00ate/core.db",
    "control character in a directory": "/data/st\x01ate/core.db",
    "newline in a directory": "/data/st\nate/core.db",
}


@pytest.mark.parametrize("text", REFUSED_PATHS.values(), ids=REFUSED_PATHS.keys())
def test_a_path_with_a_second_spelling_or_a_control_character_is_refused(text: str) -> None:
    path = Path(text)
    assert database_path_problem(path) is not None
    with pytest.raises(ValidationError):
        DatabaseSettings(path=path, synchronous=SynchronousMode.FULL)


@pytest.mark.parametrize("text", REFUSED_PATHS.values(), ids=REFUSED_PATHS.keys())
def test_the_resolver_refuses_them_before_any_kernel_call(
    text: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The maintenance-tool route (``WriterLock`` without ``DatabaseSettings``) goes through
    ``resolve_database_file``: it refuses by itself, before ``lstat``, ``realpath`` or a create."""

    def no_kernel_call(*_args: object, **_kwargs: object) -> object:
        message = "the resolver reached the kernel"
        raise AssertionError(message)

    monkeypatch.setattr(database_file_module, "_lstat_or_none", no_kernel_call)
    monkeypatch.setattr(database_file_module, "_create_empty", no_kernel_call)
    for create in (True, False):
        with pytest.raises(StoreError) as refused:
            resolve_database_file(Path(text), create=create)
        assert refused.value.refusal is StoreRefusal.PATH_INVALID


def test_ordinary_directories_are_accepted() -> None:
    for text in ("/data/state/core.db", "/data/my state/core.db", "/data/st.ate./core.db"):
        assert database_path_problem(Path(text)) is None
