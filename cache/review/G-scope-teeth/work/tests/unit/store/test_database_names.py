"""Plain database names, path length and volume resolution (SWSC-01, SWSC-14, F3 item f).

SW-1 needs one name per file (``DatabaseSettings`` refuses the spellings Windows maps to another
file), the file plus its longest sidecar must fit in ``MAX_PATH`` (exact boundary below), and the
volume check must judge the volume that really stores the file, not the one the spelled path
starts with (``volume_root_of`` resolves junctions and symlinks).
"""

import _winapi
import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.store.support import windows_only
from trader.store import (
    DatabaseSettings,
    StoreError,
    StoreRefusal,
    SynchronousMode,
    core_database_settings,
)
from trader.store import volume as volume_module
from trader.store.constants import (
    DRIVE_FIXED,
    DRIVE_REMOTE,
    WINDOWS_MAX_PATH,
    WRITER_LOCK_SUFFIX,
)
from trader.store.database_file import (
    LONGEST_SIDECAR_SUFFIX,
    database_name_problem,
    path_length_problem,
)

# -- file name rules (settings and resolver share ``database_name_problem``) ----------------

REFUSED_NAMES = {
    "trailing dot": "core.db.",
    "trailing space": "core.db ",
    "several trailing dots": "core.db...",
    "alternate data stream": "core.db:stream",
    "default stream": "core.db::$DATA",
    "device CON": "CON",
    "device with extension": "nul.db",
    "device in lower case": "aux",
    "device COM1": "COM1.db",
    "device LPT9": "lpt9.sqlite",
    "device with trailing space": "COM1 .db",
    "device CONIN": "CONIN$",
    "short name": "A_LONG~1.DB",
    "short name with long counter": "DATABA~12.SQL",
    "short name without extension": "CORE~1",
    "double quote": 'core".db',
    "star": "core*.db",
    "question mark": "core?.db",
    "less than": "core<.db",
    "greater than": "core>.db",
    "pipe": "core|.db",
    "control character": "core\x01.db",
}


@pytest.mark.parametrize("name", REFUSED_NAMES.values(), ids=REFUSED_NAMES.keys())
def test_a_name_that_windows_maps_to_another_file_is_refused(tmp_path: Path, name: str) -> None:
    assert database_name_problem(name) is not None
    with pytest.raises(ValidationError):
        DatabaseSettings(path=tmp_path / name, synchronous=SynchronousMode.FULL)


@pytest.mark.parametrize(
    "name",
    [
        "core.db",
        "market.db",
        "CORE.DB",
        "core.sqlite3",
        "my database.db",
        "console.db",  # starts like CON but is not the device
        "COM10.db",  # only COM0..COM9 are devices
        "a.b.c",
        "core-1.db",
        "tilde~name.db",  # a tilde that is not followed by digits
        "database~1.db",  # more than six characters before the tilde: not an 8.3 short name
    ],
)
def test_ordinary_names_are_accepted(tmp_path: Path, name: str) -> None:
    assert database_name_problem(name) is None
    assert (
        DatabaseSettings(path=tmp_path / name, synchronous=SynchronousMode.FULL).path.name == name
    )


def test_the_default_file_names_are_plain(tmp_path: Path) -> None:
    assert core_database_settings(tmp_path).path.name == "core.db"


# -- MAX_PATH (SWSC-14 W3): exact boundary --------------------------------------------------


def path_of_length(length: int) -> Path:
    """An absolute database path whose text is exactly ``length`` characters long."""
    prefix = "C:\\"
    tail = "\\core.db"
    padding = length - len(prefix) - len(tail)
    return Path(prefix + "a" * padding + tail)


def test_the_longest_sidecar_is_the_writer_lock() -> None:
    assert len(WRITER_LOCK_SUFFIX) == LONGEST_SIDECAR_SUFFIX


def test_the_longest_accepted_path_is_one_below_the_boundary_and_the_next_is_refused() -> None:
    """Database text 247 characters plus the 12 of ``.writer-lock`` is 259: MAX_PATH minus NUL."""
    accepted = WINDOWS_MAX_PATH - 1 - LONGEST_SIDECAR_SUFFIX
    ok = path_of_length(accepted)
    too_long = path_of_length(accepted + 1)
    assert (len(str(ok)), len(str(too_long))) == (247, 248)
    assert path_length_problem(ok) is None
    assert path_length_problem(too_long) is not None
    assert DatabaseSettings(path=ok, synchronous=SynchronousMode.FULL).path == ok
    with pytest.raises(ValidationError, match="too long"):
        DatabaseSettings(path=too_long, synchronous=SynchronousMode.FULL)
    # The sidecar built from the accepted path really is below MAX_PATH.
    assert len(str(ok)) + len(WRITER_LOCK_SUFFIX) == WINDOWS_MAX_PATH - 1


# -- volume resolution (F3 item f, SWSC-14 W1) ----------------------------------------------


def test_the_volume_is_judged_by_the_resolved_path_not_the_spelled_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``os.path.realpath`` must be what ``volume_root_of`` starts from (not ``abspath``)."""
    seen: list[str] = []

    def resolved(path: str | os.PathLike[str]) -> str:
        seen.append(os.fspath(path))
        return "\\\\server\\share\\data\\core.db"

    monkeypatch.setattr(os.path, "realpath", resolved)
    assert volume_module.volume_root_of(Path("C:\\spelled\\core.db")) == "\\\\server\\share\\"
    assert seen == ["C:\\spelled\\core.db"]


@windows_only
def test_a_junction_onto_another_drive_is_judged_by_that_drive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real junction on the test volume that points at the root of another local drive.

    Nothing is created on the other drive: only ``volume_root_of`` and the drive check run, with
    the drive-type hook faking that the other drive is a network drive.
    """
    own_root = os.path.splitdrive(os.path.realpath(tmp_path))[0] + "\\"
    # Only fixed drives are probed: asking a disconnected network drive can take many seconds.
    others = [
        root
        for root in os.listdrives()
        if root.lower() != own_root.lower()
        and volume_module._get_drive_type(root) == DRIVE_FIXED
        and Path(root).is_dir()
    ]
    if not others:
        pytest.skip("this PC has no second drive that a junction can point at")
    other_root = others[0]
    junction = tmp_path / "to-other-drive"
    _winapi.CreateJunction(other_root, str(junction))
    try:
        database = junction / "core.db"
        assert volume_module.volume_root_of(database).lower() == other_root.lower()
        monkeypatch.setattr(
            volume_module,
            "_get_drive_type",
            lambda root: DRIVE_REMOTE if root.lower() == other_root.lower() else DRIVE_FIXED,
        )
        with pytest.raises(StoreError) as refused:
            volume_module.require_local_fixed_volume(database)
        assert refused.value.refusal is StoreRefusal.VOLUME_NOT_LOCAL_FIXED
        volume_module.require_local_fixed_volume(tmp_path / "core.db")  # the spelled volume is fine
    finally:
        junction.rmdir()
