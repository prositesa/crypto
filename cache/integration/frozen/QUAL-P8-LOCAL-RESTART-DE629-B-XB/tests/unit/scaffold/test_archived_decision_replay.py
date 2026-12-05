"""The offline archived-replay CLI chooses the published release before any interpreter runs."""

from pathlib import Path

import pytest
from scripts import replay_archived_decision as archive

_RELEASE = "e630805ce38693f97016518bf831cdda1234421f967daff79647a8e8d46e45d8"
_CONTEXT_HASH = "107bf0127274a5f69f034e5a0c30041e0868ff8a9340c27a645490e962a4d15b"


def _request(folder: Path, release: str) -> list[str]:
    return [
        "--context",
        str(folder / "context"),
        "--record",
        str(folder / "record"),
        "--context-hash",
        _CONTEXT_HASH,
        "--release-sha256",
        release,
    ]


def test_unsupported_release_is_refused_before_accessing_artifacts(tmp_path: Path) -> None:
    with pytest.raises(archive.ArchiveUnavailableError, match="Unknown archived risk release"):
        archive.main([*_request(tmp_path, "f" * 64), "--archive", str(tmp_path / "missing")])


def test_substituted_local_archive_is_refused_before_launch(tmp_path: Path) -> None:
    source = tmp_path / "wrong.zip"
    source.write_bytes(b"PK\x03\x04unqualified historical source")
    with pytest.raises(
        archive.ArchiveUnavailableError, match="Historical source archive must have SHA-256"
    ):
        archive.main([*_request(tmp_path, _RELEASE), "--archive", str(source)])


def test_missing_historical_git_object_identifies_retained_source(tmp_path: Path) -> None:
    with pytest.raises(archive.ArchiveUnavailableError, match="locally retained P5 product commit"):
        archive.main([*_request(tmp_path, _RELEASE), "--repository", str(tmp_path / "absent")])
