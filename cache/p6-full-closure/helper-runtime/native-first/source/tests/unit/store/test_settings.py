"""Per-file settings of the Store (GLOSSARY.md 1.10, research/runtime.md 9.2)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from trader.store import (
    DatabaseSettings,
    SynchronousMode,
    core_database_settings,
    market_database_settings,
)
from trader.store.constants import (
    DEFAULT_BUSY_TIMEOUT_MS,
    DEFAULT_WAL_AUTOCHECKPOINT_PAGES,
    NAME_MAX,
    PATH_MAX,
)


def test_core_db_is_synchronous_full_and_market_db_is_normal(tmp_path: Path) -> None:
    """GL 1.10: core.db FULL, market.db NORMAL."""
    core = core_database_settings(tmp_path)
    market = market_database_settings(tmp_path)
    assert (core.path.name, core.synchronous) == ("core.db", SynchronousMode.FULL)
    assert (market.path.name, market.synchronous) == ("market.db", SynchronousMode.NORMAL)


def test_documented_defaults(tmp_path: Path) -> None:
    """research/runtime.md 9.2: busy_timeout 5000 ms, wal_autocheckpoint 1000 pages."""
    core = core_database_settings(tmp_path)
    assert core.busy_timeout_ms == DEFAULT_BUSY_TIMEOUT_MS == 5000
    assert core.wal_autocheckpoint_pages == DEFAULT_WAL_AUTOCHECKPOINT_PAGES == 1000


def test_synchronous_off_does_not_exist() -> None:
    """DB-02 / DB-03: OFF can corrupt on power loss; it is not an option."""
    assert {mode.value for mode in SynchronousMode} == {"NORMAL", "FULL"}


def test_relative_and_pseudo_paths_are_refused() -> None:
    for text in ("core.db", "data/core.db", ":memory:", "file:core.db"):
        with pytest.raises(ValidationError, match="absolute"):
            DatabaseSettings(path=Path(text), synchronous=SynchronousMode.FULL)


def test_a_path_without_a_file_name_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="name a file"):
        DatabaseSettings(path=Path(tmp_path.anchor), synchronous=SynchronousMode.FULL)


def test_path_too_long_for_the_sidecars_is_refused(tmp_path: Path) -> None:
    """PATH_MAX of <linux/limits.h> (exact boundary in test_database_names.py)."""
    padding = Path(*(["x" * NAME_MAX] * (PATH_MAX // NAME_MAX)))
    with pytest.raises(ValidationError, match="too long"):
        DatabaseSettings(path=tmp_path / padding / "core.db", synchronous=SynchronousMode.FULL)


def test_a_name_too_long_for_the_sidecars_is_refused(tmp_path: Path) -> None:
    """NAME_MAX of <linux/limits.h>: the name plus ``.writer-lock`` must fit."""
    with pytest.raises(ValidationError, match="too long"):
        DatabaseSettings(path=tmp_path / ("x" * NAME_MAX), synchronous=SynchronousMode.FULL)


@pytest.mark.parametrize("field", ["busy_timeout_ms", "wal_autocheckpoint_pages"])
@pytest.mark.parametrize("value", [0, -1])
def test_non_positive_numbers_are_refused(tmp_path: Path, field: str, value: int) -> None:
    with pytest.raises(ValidationError):
        DatabaseSettings.model_validate(
            {"path": tmp_path / "core.db", "synchronous": "FULL", field: value}
        )


def test_unknown_keys_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="extra"):
        DatabaseSettings.model_validate(
            {"path": tmp_path / "core.db", "synchronous": "FULL", "journal_mode": "DELETE"}
        )


def test_settings_are_immutable(tmp_path: Path) -> None:
    settings = core_database_settings(tmp_path)
    with pytest.raises(ValidationError, match="frozen"):
        settings.busy_timeout_ms = 1  # type: ignore[misc]


def test_overrides_flow_through(tmp_path: Path) -> None:
    settings = market_database_settings(tmp_path, busy_timeout_ms=1234, wal_autocheckpoint_pages=77)
    assert (settings.busy_timeout_ms, settings.wal_autocheckpoint_pages) == (1234, 77)
