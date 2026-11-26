# Standalone deploy tests retain the accepted namespace convention.
# ruff: noqa: INP001
"""B10 deploy-side CLI bundle intake: actual temporary IO, no unpack, install or execution.

UNRUN-PENDING-LINUX. Each payload is the builder's fixed gzip envelope followed by synthetic
bytes: DATA for the intake's bound, header and identity rules only, never a verified bundle,
an installed tree, a provider run or a native UID proof. Authoritative verification and the
root-owned installation belong to the root installer (slice r4b, brain_cli_install). Every
control names the trader_release.py source mutant that turns it RED (lesson 81).
"""

from __future__ import annotations

import errno
import fcntl
import gzip
import io
import json
import os
import secrets
import stat
import sys
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import release_manifest as rm
from deploy.router import trader_release as release
from tests.unit.deploy.test_bundle import bundle

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from pathlib import Path

PROVIDER = "claude_cli"
VERSION = "2.1.292"
NEXT = "2.1.293"
PAYLOAD = release.CLI_GZIP_HEADER + b"synthetic deflate body, never unpacked here"
OTHER = release.CLI_GZIP_HEADER + b"another synthetic body of a different build"
# Names no closed provider table may ever contain (checked as a precondition below).
FOREIGN = ("shell", "claude-cli", "CLAUDE_CLI")
# The source mutant named by the isolation controls: CLI_INTAKE = MUTANT_INTAKE. It is a flat
# name that _version accepts (rm._VERSION allows "_" but no "-"), so _records opens it as a
# release and _record's read of its absent receipt.json raises FileNotFoundError.
MUTANT_INTAKE = "0cli_intake"
EMPTY_RELEASES = {
    "releases": [],
    "active": "UNKNOWN",
    "runtime": "UNKNOWN",
    "incomplete_staging": [],
}


class NoCommands:
    """The intake never reaches the command port; any call is recorded and refused."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []

    def run(self, argv: tuple[str, ...], directory: Path) -> object:
        self.calls.append(argv)
        raise AssertionError(directory.name)


def record(data: bytes = PAYLOAD, version: str = VERSION) -> dict[str, object]:
    """The closed intake record, spelled out independently of the code under test."""
    return {
        "v": 1,
        "provider": PROVIDER,
        "version": version,
        "bundle_sha256": rm.digest(data),
        "bundle_bytes": len(data),
        "state": "ROOT_INSTALL_PENDING",
    }


def target(root: release.Directory, version: str = VERSION) -> Path:
    """The fixed intake location the root installer reads, as a literal path."""
    return root.path / "cli-intake" / PROVIDER / version


def stamps(paths: Iterable[Path]) -> list[tuple[int, int, int]]:
    return [
        (info.st_ino, info.st_mtime_ns, info.st_ctime_ns) for info in (p.lstat() for p in paths)
    ]


def native(root: release.Directory) -> release.Directory:
    """A fresh descriptor for main(), which closes the root it opened."""
    return release.Directory(root.path, root.owner, root.group)


@pytest.fixture
def root(tmp_path: Path) -> Iterator[release.Directory]:
    path = tmp_path / "releases"
    path.mkdir(mode=0o750)
    directory = release.Directory(path, os.getuid(), os.getgid())
    try:
        yield directory
    finally:
        directory.close()


@pytest.mark.parametrize(
    "text",
    ["cli-list", f"cli-install {PROVIDER} {VERSION}", f"cli-install {PROVIDER} 0.0.1+local_1"],
)
def test_cli_grammar_accepts_the_closed_provider_and_a_release_version(text: str) -> None:
    # Mutants: drop the ("cli-list",) row or the cli-install TRIPLE branch of command().
    assert release.command(text) == tuple(text.split(" "))


@pytest.mark.parametrize(
    "text",
    [
        "cli-install",
        f"cli-install {PROVIDER}",
        f"cli-install {PROVIDER} {VERSION} extra",
        f"cli-install {VERSION} {PROVIDER}",
        f"cli-install {PROVIDER} ../{VERSION}",
        f"cli-install {PROVIDER} v{VERSION}",
        f"cli-install {PROVIDER} " + "1" * (rm.MAX_NAME + 1),
        f"cli-install  {PROVIDER} {VERSION}",
        f"cli-install {PROVIDER} {VERSION};id",
        "cli-list x",
        f"cli-list {PROVIDER}",
        " cli-list",
        "cli-list ",
        f"cli-activate {PROVIDER} {VERSION}",
    ],
)
def test_cli_grammar_refuses_open_shapes(text: str) -> None:
    # Mutants: accept any word count for cli-install; drop _version(words[2]); match cli-list
    # by its first word only. Each makes at least one row return instead of raising.
    with pytest.raises((release.ReleaseError, rm.BundleError)):
        release.command(text)


@pytest.mark.parametrize("provider", FOREIGN)
def test_provider_outside_the_closed_table_is_refused_by_its_own_guard(
    root: release.Directory, provider: str
) -> None:
    assert PROVIDER in release.CLI_PROVIDERS
    assert provider not in release.CLI_PROVIDERS
    receiver = release.Receiver(root, NoCommands(), None, None)
    # Mutant: _cli_provider accepts every str (drop `value not in CLI_PROVIDERS`).
    with pytest.raises(release.ReleaseError, match="CLI_PROVIDER_REFUSED"):
        release.command(f"cli-install {provider} {VERSION}")
    with pytest.raises(release.ReleaseError, match="CLI_PROVIDER_REFUSED"):
        receiver.cli_install(provider, VERSION, PAYLOAD)
    assert root.names() == []


def test_bundle_bound_bites_before_any_intake_effect(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rm, "MAX_BUNDLE", len(PAYLOAD))
    receiver = release.Receiver(root, NoCommands(), None, None)
    # The existing reader main() uses: the exact bound passes, one more byte is refused.
    assert release.read_bundle(io.BytesIO(PAYLOAD)) == PAYLOAD
    with pytest.raises(release.ReleaseError, match="INPUT_LIMIT"):
        release.read_bundle(io.BytesIO(PAYLOAD + b"x"))
    # Mutant: drop `len(data) > rm.MAX_BUNDLE` in cli_install; the oversize call then writes.
    with pytest.raises(release.ReleaseError, match="INPUT_LIMIT"):
        receiver.cli_install(PROVIDER, VERSION, PAYLOAD + b"x")
    # Mutant: drop `type(data) is not bytes`; a bytearray then reaches the writer.
    with pytest.raises(release.ReleaseError, match="INPUT_LIMIT"):
        receiver.cli_install(PROVIDER, VERSION, cast("bytes", bytearray(PAYLOAD)))
    assert root.names() == []
    assert receiver.cli_install(PROVIDER, VERSION, PAYLOAD)["bundle_bytes"] == len(PAYLOAD)


def test_header_is_the_fixed_envelope_cpython_gzip_writes() -> None:
    # Mutant: any changed byte of CLI_GZIP_HEADER (for example XFL 0 or OS 3).
    assert release.CLI_GZIP_HEADER == b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
    assert gzip.compress(b"synthetic", compresslevel=9, mtime=0)[:10] == release.CLI_GZIP_HEADER


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        release.CLI_GZIP_HEADER,
        b"\x1f\x8b\x08\x08\x00\x00\x00\x00\x02\xff" + b"name\x00body",
        b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x03" + b"body",
        b"\x1f\x8b\x08\x00\x01\x00\x00\x00\x02\xff" + b"body",
        b"PK\x03\x04" + b"\x00" * 26,
        b"synthetic plain text, not gzip",
    ],
)
def test_other_envelopes_are_refused_before_any_intake_effect(
    root: release.Directory, payload: bytes
) -> None:
    receiver = release.Receiver(root, NoCommands(), None, None)
    # Mutants: drop the header comparison; compare only the two magic bytes (rows 3-5 then
    # pass); drop the `len(data) <= len(CLI_GZIP_HEADER)` term (row 2 then passes).
    with pytest.raises(release.ReleaseError, match="CLI_BUNDLE_REFUSED"):
        receiver.cli_install(PROVIDER, VERSION, payload)
    assert root.names() == []


def test_intake_writes_bundle_and_closed_record_once_at_the_fixed_location(
    root: release.Directory,
) -> None:
    commands = NoCommands()
    result = release.Receiver(root, commands, None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    # Mutants: omit "state" or "bundle_bytes" from the row; report installed as anything but
    # UNKNOWN; leave the stage unpublished (no _rename_new). Each turns an assertion RED.
    assert result == {**record(), "installed": "UNKNOWN", "intake": "RECEIVED"}
    place = target(root)
    assert sorted(path.name for path in place.iterdir()) == ["bundle.tar.gz", "record.json"]
    assert (place / "bundle.tar.gz").read_bytes() == PAYLOAD
    assert json.loads((place / "record.json").read_bytes()) == record()
    assert sorted(path.name for path in place.parent.iterdir()) == [VERSION]
    for directory in (root.path / "cli-intake", place.parent, place):
        info = directory.lstat()
        assert stat.S_ISDIR(info.st_mode)
        assert stat.S_IMODE(info.st_mode) == 0o750
        assert (info.st_uid, info.st_gid) == (root.owner, root.group)
    for name in ("bundle.tar.gz", "record.json"):
        info = (place / name).lstat()
        assert stat.S_ISREG(info.st_mode)
        assert stat.S_IMODE(info.st_mode) == 0o640
        assert (info.st_uid, info.st_gid, info.st_nlink) == (root.owner, root.group, 1)
    assert commands.calls == []


def test_same_bundle_is_idempotent_and_never_rewritten(root: release.Directory) -> None:
    receiver = release.Receiver(root, NoCommands(), None, None)
    first = receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    place = target(root)
    paths = (place, place / "bundle.tar.gz", place / "record.json")
    before = stamps(paths)
    # Mutant: drop the `version in versions.names()` branch; the no-replace rename then raises
    # VERSION_COLLISION instead of returning ALREADY_RECEIVED.
    assert receiver.cli_install(PROVIDER, VERSION, PAYLOAD) == {
        **first,
        "intake": "ALREADY_RECEIVED",
    }
    assert stamps(paths) == before
    assert sorted(path.name for path in place.parent.iterdir()) == [VERSION]


def test_other_bytes_for_the_same_provider_and_version_are_refused(
    root: release.Directory,
) -> None:
    receiver = release.Receiver(root, NoCommands(), None, None)
    receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    place = target(root)
    paths = (place, place / "bundle.tar.gz", place / "record.json")
    before = stamps(paths)
    # Mutant: drop the bundle_sha256 comparison in _cli_existing; the call then returns the
    # earlier record as ALREADY_RECEIVED.
    with pytest.raises(release.ReleaseError, match="CLI_VERSION_COLLISION"):
        receiver.cli_install(PROVIDER, VERSION, OTHER)
    assert stamps(paths) == before
    assert (place / "bundle.tar.gz").read_bytes() == PAYLOAD
    assert json.loads((place / "record.json").read_bytes()) == record()
    assert sorted(path.name for path in place.parent.iterdir()) == [VERSION]
    # Positive control: the same bytes under another version are their own record.
    assert receiver.cli_install(PROVIDER, NEXT, OTHER) == {
        **record(OTHER, NEXT),
        "installed": "UNKNOWN",
        "intake": "RECEIVED",
    }


def test_changed_stored_bundle_is_refused_never_adopted(root: release.Directory) -> None:
    receiver = release.Receiver(root, NoCommands(), None, None)
    receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    changed = bytearray(PAYLOAD)
    changed[-1] ^= 0xFF
    # Same inode, size, owner and mode: only the bytes differ from the record.
    (target(root) / "bundle.tar.gz").write_bytes(bytes(changed))
    # Mutant: drop the stored-bytes digest check in _cli_existing.
    with pytest.raises(release.ReleaseError, match="CLI_INTAKE_CHANGED"):
        receiver.cli_install(PROVIDER, VERSION, PAYLOAD)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"extra": 1}, "CLI_RECORD_REFUSED"),  # Mutant: a subset key test, not equality.
        ({"v": True}, "CLI_RECORD_REFUSED"),  # Mutant: drop `type(row["v"]) is not int`.
        ({"v": 2}, "CLI_RECORD_REFUSED"),  # Mutant: drop `row["v"] != 1`.
        ({"provider": "shell"}, "CLI_RECORD_REFUSED"),  # Mutant: drop the provider binding.
        ({"version": NEXT}, "CLI_RECORD_REFUSED"),  # Mutant: drop the version binding.
        ({"state": "INSTALLED"}, "CLI_RECORD_REFUSED"),  # Mutant: drop the pending state.
        ({"bundle_sha256": "F" * 64}, "DIGEST_REFUSED"),  # Mutant: drop _hash(bundle_sha256).
        ({"bundle_bytes": len(PAYLOAD) + 1}, "CLI_INTAKE_CHANGED"),  # Mutant: drop size test.
    ],
)
def test_listing_refuses_open_or_unbound_intake_records(
    root: release.Directory, change: dict[str, object], code: str
) -> None:
    receiver = release.Receiver(root, NoCommands(), None, None)
    receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    assert receiver.cli_listing()["cli_bundles"] == [{**record(), "installed": "UNKNOWN"}]
    (target(root) / "record.json").write_bytes(json.dumps({**record(), **change}).encode("ascii"))
    with pytest.raises(release.ReleaseError, match=code):
        receiver.cli_listing()


@pytest.mark.parametrize("kind", ["extra", "symlink", "hardlink"])
def test_listing_refuses_foreign_members_and_links_in_a_published_intake(
    root: release.Directory, kind: str
) -> None:
    receiver = release.Receiver(root, NoCommands(), None, None)
    receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    stored = target(root) / "bundle.tar.gz"
    outside = root.path.parent / "outside"
    if kind == "extra":
        (target(root) / "extra").write_bytes(b"x")  # Mutant: drop the member-name check.
    elif kind == "symlink":
        outside.write_bytes(PAYLOAD)  # Same size and bytes behind a link.
        outside.chmod(0o640)
        stored.unlink()
        stored.symlink_to(outside)  # Mutant: follow_symlinks=True in the bundle stat.
    else:
        outside.hardlink_to(stored)  # Mutant: drop `info.st_nlink != 1`.
    with pytest.raises(release.ReleaseError, match="CLI_INTAKE_CHANGED"):
        receiver.cli_listing()


def test_intake_is_invisible_to_release_records_listing_and_have(root: release.Directory) -> None:
    # Precondition: the named mutant really is a release-version name, so it can bite here.
    assert release._version(MUTANT_INTAKE) == MUTANT_INTAKE
    receiver = release.Receiver(root, NoCommands(), None, None)
    absent = {"have": {rm.digest(PAYLOAD): False}, "scope": "ARTIFACT_BYTES_ONLY"}
    assert receiver.listing() == EMPTY_RELEASES
    assert receiver.have((rm.digest(PAYLOAD),)) == absent
    receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    assert release.CLI_INTAKE in root.names()
    # Mutant: CLI_INTAKE = MUTANT_INTAKE. _records then passes its _version check, opens the
    # intake as a release, and _record's read of the absent receipt.json raises
    # FileNotFoundError: the next line turns RED. listing() and have() iterate that same loop.
    assert list(release._records(root)) == []
    assert receiver.listing() == EMPTY_RELEASES
    assert receiver.have((rm.digest(PAYLOAD),)) == absent
    # Why the real name is skipped: it is neither a stage nor a release version.
    assert release._STAGE.fullmatch(release.CLI_INTAKE) is None
    with pytest.raises(rm.BundleError):
        release._version(release.CLI_INTAKE)


def test_release_install_and_listing_are_unchanged_beside_an_intake(
    root: release.Directory,
) -> None:
    commands = NoCommands()
    receiver = release.Receiver(root, commands, None, None)
    receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    data = bundle()
    # Mutant: CLI_INTAKE = MUTANT_INTAKE. install's _find iterates _records, which opens the
    # intake as a release; _record's read of its absent receipt.json raises FileNotFoundError
    # before any stage is created.
    result = receiver.install(data)
    assert (result["state"], result["reason"]) == ("STAGED", "FACTS_UNKNOWN")
    rows = cast("list[dict[str, object]]", receiver.listing()["releases"])
    assert [row["version"] for row in rows] == [rm.validate_bundle(data).spec.version]
    assert receiver.cli_listing()["cli_bundles"] == [{**record(), "installed": "UNKNOWN"}]
    assert commands.calls == []


def test_cli_listing_reports_intake_records_with_installed_unknown(
    root: release.Directory,
) -> None:
    receiver = release.Receiver(root, NoCommands(), None, None)
    # Mutant: cli_listing creates the intake (_cli_make for _cli_child); names then gain it.
    assert receiver.cli_listing() == {
        "cli_bundles": [],
        "installed": "UNKNOWN",
        "incomplete_intake": [],
    }
    assert root.names() == [".transaction"]
    receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    receiver.cli_install(PROVIDER, NEXT, OTHER)
    crashed = "stage-" + "0" * 32
    (target(root).parent / crashed).mkdir(mode=0o750)
    # Mutants: report installed as anything but UNKNOWN; adopt a stage as a version.
    assert receiver.cli_listing() == {
        "cli_bundles": [
            {**record(), "installed": "UNKNOWN"},
            {**record(OTHER, NEXT), "installed": "UNKNOWN"},
        ],
        "installed": "UNKNOWN",
        "incomplete_intake": [
            {"provider": PROVIDER, "name": crashed, "reason": "UNPUBLISHED_INTAKE"}
        ],
    }


def test_cli_listing_refuses_a_provider_directory_outside_the_table(
    root: release.Directory,
) -> None:
    receiver = release.Receiver(root, NoCommands(), None, None)
    receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    (root.path / "cli-intake" / "shell").mkdir(mode=0o750)
    # Mutant: list provider directories without _cli_provider.
    with pytest.raises(release.ReleaseError, match="CLI_PROVIDER_REFUSED"):
        receiver.cli_listing()


def test_main_cli_install_reads_bounded_stdin_and_exits_78_pending(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", f"cli-install {PROVIDER} {VERSION}")
    monkeypatch.setattr(release, "native_root", lambda: native(root))
    with io.TextIOWrapper(io.BytesIO(PAYLOAD), encoding="utf-8") as stdin:
        monkeypatch.setattr(sys, "stdin", stdin)
        # Mutants: drop the CLI_PENDING exit line (main returns 0); drop the cli-install elif
        # (the verb then falls to NATIVE_RUNTIME_VERB_UNAVAILABLE).
        assert release.main() == 78
    assert json.loads(capsys.readouterr().out) == {
        **record(),
        "installed": "UNKNOWN",
        "intake": "RECEIVED",
        "native_reason": "NATIVE_CLI_INSTALL_UNCONFIRMED",
    }
    assert (target(root) / "bundle.tar.gz").read_bytes() == PAYLOAD


def test_main_refuses_a_foreign_envelope_without_any_intake(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", f"cli-install {PROVIDER} {VERSION}")
    monkeypatch.setattr(release, "native_root", lambda: native(root))
    foreign = b"synthetic plain text, not gzip"
    with io.TextIOWrapper(io.BytesIO(foreign), encoding="utf-8") as stdin:
        monkeypatch.setattr(sys, "stdin", stdin)
        # Mutant: drop the header comparison; main then records the bytes as pending.
        assert release.main() == 78
    assert json.loads(capsys.readouterr().out) == {
        "state": "REFUSED",
        "reason": "RELEASE_COMMAND_REFUSED",
    }
    assert root.names() == []


def test_main_cli_list_exits_0_with_installed_unknown(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", "cli-list")
    monkeypatch.setattr(release, "native_root", lambda: native(root))
    # Mutant: drop the cli-list elif (the verb then falls to HOLD with exit 78).
    assert release.main() == 0
    assert json.loads(capsys.readouterr().out) == {
        "cli_bundles": [{**record(), "installed": "UNKNOWN"}],
        "installed": "UNKNOWN",
        "incomplete_intake": [],
    }


@pytest.mark.parametrize("verb", ["status", "list"])
def test_main_status_and_list_outputs_are_unchanged_by_an_intake(
    root: release.Directory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    verb: str,
) -> None:
    release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", verb)
    monkeypatch.setattr(release, "native_root", lambda: native(root))
    # Declare this ordinary-uid artifact root; use the real port constructor and listing.
    # No Root exchange, peer identity or installed-state proof is supplied by this fixture.
    monkeypatch.setattr(release, "RELEASES", root.path)
    # Mutant: CLI_INTAKE = MUTANT_INTAKE. listing() then raises FileNotFoundError from
    # _record's read of the intake's absent receipt.json, and main()'s OSError handler prints
    # RELEASE_COMMAND_REFUSED and returns 78.
    assert release.main() == 0
    assert json.loads(capsys.readouterr().out) == EMPTY_RELEASES


class IntakeCancelled(BaseException):
    """A cancellation keeps its type and object through intake cleanup."""


@pytest.mark.parametrize("member", [release.CLI_BUNDLE, release.CLI_RECORD])
def test_failed_intake_write_keeps_first_error_and_removes_only_own_stage(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch, member: str
) -> None:
    original = release._CliDirectory.write
    failure = OSError(errno.EIO, "synthetic intake write")

    def fail(
        directory: release._CliDirectory, name: str, data: bytes, *, mode: int = 0o640
    ) -> None:
        original(directory, name, data, mode=mode)
        if name == member and directory.path.name.startswith("stage-"):
            raise failure

    monkeypatch.setattr(release._CliDirectory, "write", fail)
    receiver = release.Receiver(root, NoCommands(), None, None)
    with pytest.raises(OSError, match="synthetic") as caught:
        receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    assert caught.value is failure
    assert list(target(root).parent.iterdir()) == []
    assert not target(root).exists()


def test_failed_intake_cleanup_keeps_both_errors_and_owned_stage(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    primary = OSError(errno.EIO, "synthetic record write")
    cleanup = PermissionError(errno.EACCES, "synthetic cleanup")
    original = release._CliDirectory.write

    def fail(
        directory: release._CliDirectory, name: str, data: bytes, *, mode: int = 0o640
    ) -> None:
        original(directory, name, data, mode=mode)
        if name == release.CLI_RECORD:
            raise primary

    def refuse_cleanup(_directory: release._CliDirectory, _name: str) -> None:
        raise cleanup

    monkeypatch.setattr(release._CliDirectory, "write", fail)
    monkeypatch.setattr(release, "_cli_remove_stage", refuse_cleanup)
    with pytest.raises(OSError, match="synthetic") as caught:
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert caught.value is primary
    cause = caught.value.__cause__
    assert isinstance(cause, BaseExceptionGroup)
    assert cause.exceptions == (cleanup,)
    stages = list(target(root).parent.glob("stage-*"))
    assert len(stages) == 1
    assert sorted(item.name for item in stages[0].iterdir()) == [
        release.CLI_BUNDLE,
        release.CLI_RECORD,
    ]
    assert not target(root).exists()


def test_intake_cancellation_keeps_its_exact_identity(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    cancelled = IntakeCancelled()
    original = release._CliDirectory.write

    def cancel(
        directory: release._CliDirectory, name: str, data: bytes, *, mode: int = 0o640
    ) -> None:
        original(directory, name, data, mode=mode)
        if name == release.CLI_RECORD:
            raise cancelled

    monkeypatch.setattr(release._CliDirectory, "write", cancel)
    with pytest.raises(IntakeCancelled) as caught:
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert caught.value is cancelled
    assert list(target(root).parent.iterdir()) == []


def test_prepublication_failure_removes_stage_and_keeps_competing_version(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = OSError(errno.EIO, "synthetic rename refusal")

    def fail(directory: release.Directory, _old: str, new: str) -> None:
        competitor = directory.path / new
        competitor.mkdir(mode=0o750)
        (competitor / "foreign").write_bytes(b"preserve competitor")
        raise failure

    monkeypatch.setattr(release, "_rename_new", fail)
    with pytest.raises(OSError, match="synthetic") as caught:
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert caught.value is failure
    assert sorted(item.name for item in target(root).parent.iterdir()) == [VERSION]
    assert (target(root) / "foreign").read_bytes() == b"preserve competitor"


def test_postrename_fsync_failure_keeps_published_bytes_and_original_error(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = OSError(errno.EIO, "synthetic publish fsync")
    original_publish, original_sync = release._rename_new, os.fsync
    publishing = False

    def fsync(descriptor: int) -> None:
        if publishing:
            raise failure
        original_sync(descriptor)

    def publish(directory: release.Directory, old: str, new: str) -> None:
        nonlocal publishing
        publishing = True
        try:
            original_publish(directory, old, new)
        finally:
            publishing = False

    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(release, "_rename_new", publish)
    receiver = release.Receiver(root, NoCommands(), None, None)
    with pytest.raises(OSError, match="synthetic") as caught:
        receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    assert caught.value is failure
    assert (target(root) / release.CLI_BUNDLE).read_bytes() == PAYLOAD
    assert json.loads((target(root) / release.CLI_RECORD).read_bytes()) == record()
    assert sorted(item.name for item in target(root).parent.iterdir()) == [VERSION]
    assert caught.value.__cause__ is None


def test_intake_cleanup_never_removes_a_replaced_stage(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = OSError(errno.EIO, "synthetic stage replacement")
    original = release._CliDirectory.write

    def replace_stage(
        directory: release._CliDirectory, name: str, data: bytes, *, mode: int = 0o640
    ) -> None:
        original(directory, name, data, mode=mode)
        if name == release.CLI_RECORD:
            directory.path.rename(directory.path.with_name("retained-original"))
            directory.path.mkdir(mode=0o750)
            (directory.path / "foreign").write_bytes(b"preserve replacement")
            raise failure

    monkeypatch.setattr(release._CliDirectory, "write", replace_stage)
    with pytest.raises(OSError, match="synthetic") as caught:
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert caught.value is failure
    stages = list(target(root).parent.glob("stage-*"))
    assert len(stages) == 1
    assert (stages[0] / "foreign").read_bytes() == b"preserve replacement"
    retained = target(root).parent / "retained-original"
    assert (retained / release.CLI_BUNDLE).read_bytes() == PAYLOAD
    cause = failure.__cause__
    assert isinstance(cause, BaseExceptionGroup)
    assert any(str(error) == "CLI_STAGE_MEMBERS_REFUSED" for error in cause.exceptions)


def test_intake_stage_fsync_failure_preserves_first_error_and_cleans_stage(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = OSError(errno.EIO, "synthetic stage fsync")
    original_write, original_sync = release._CliDirectory.write, os.fsync
    stage_descriptor = -1

    def write(
        directory: release._CliDirectory, name: str, data: bytes, *, mode: int = 0o640
    ) -> None:
        nonlocal stage_descriptor
        original_write(directory, name, data, mode=mode)
        if name == release.CLI_RECORD:
            stage_descriptor = directory.fd

    def sync(descriptor: int) -> None:
        if descriptor == stage_descriptor:
            raise failure
        original_sync(descriptor)

    monkeypatch.setattr(release._CliDirectory, "write", write)
    monkeypatch.setattr(os, "fsync", sync)
    with pytest.raises(OSError, match="synthetic stage fsync") as caught:
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert caught.value is failure
    assert list(target(root).parent.iterdir()) == []


@pytest.mark.parametrize("after_rename", [False, True])
def test_main_intake_failure_refuses_without_secret_or_path_output(
    root: release.Directory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    after_rename: bool,
) -> None:
    primary = OSError(errno.EIO, "synthetic secret-looking original error")
    cleanup = PermissionError(errno.EACCES, "synthetic secret-looking cleanup error")
    publish = release._rename_new
    original_sync = os.fsync
    publishing = False

    def sync(descriptor: int) -> None:
        if publishing:
            raise primary
        original_sync(descriptor)

    def fail(directory: release.Directory, old: str, new: str) -> None:
        nonlocal publishing
        if after_rename:
            publishing = True
            try:
                publish(directory, old, new)
            finally:
                publishing = False
        else:
            raise primary

    def refuse_cleanup(_directory: release._CliDirectory, _name: str) -> None:
        raise cleanup

    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", f"cli-install {PROVIDER} {VERSION}")
    monkeypatch.setattr(release, "native_root", lambda: native(root))
    monkeypatch.setattr(release, "_rename_new", fail)
    monkeypatch.setattr(release, "_cli_remove_stage", refuse_cleanup)
    monkeypatch.setattr(os, "fsync", sync)
    with io.TextIOWrapper(io.BytesIO(PAYLOAD), encoding="utf-8") as stdin:
        monkeypatch.setattr(sys, "stdin", stdin)
        assert release.main() == 78
    output = capsys.readouterr().out
    response = json.loads(output)
    assert response == {"state": "REFUSED", "reason": "RELEASE_COMMAND_REFUSED"}
    assert target(root).exists() is after_rename
    assert "secret-looking" not in output
    assert str(root.path) not in output


def test_intake_primary_cause_is_not_lost_when_cleanup_also_fails(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    prior = ValueError("original cause")
    primary = OSError(errno.EIO, "synthetic first error")
    cleanup = OSError(errno.EACCES, "synthetic cleanup")
    original = release._CliDirectory.write

    def fail(
        directory: release._CliDirectory, name: str, data: bytes, *, mode: int = 0o640
    ) -> None:
        original(directory, name, data, mode=mode)
        if name == release.CLI_RECORD:
            raise primary from prior

    def refuse_cleanup(_directory: release._CliDirectory, _name: str) -> None:
        raise cleanup

    monkeypatch.setattr(release._CliDirectory, "write", fail)
    monkeypatch.setattr(release, "_cli_remove_stage", refuse_cleanup)
    with pytest.raises(OSError, match="synthetic first error") as caught:
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert caught.value is primary
    cause = primary.__cause__
    assert isinstance(cause, BaseExceptionGroup)
    assert cause.exceptions == (prior, cleanup)


def test_intake_descriptor_close_failure_is_attempted_once_and_preserved(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = OSError(errno.EIO, "synthetic close failure")
    original_close = os.close
    original_write = release._CliDirectory.write
    stage_descriptor = -1
    close_attempts = 0
    cleanup_started = False
    original_remove = release._cli_remove_stage

    def remove(directory: release._CliDirectory, name: str) -> None:
        nonlocal cleanup_started
        cleanup_started = True
        original_remove(directory, name)

    def write(
        directory: release._CliDirectory, name: str, data: bytes, *, mode: int = 0o640
    ) -> None:
        nonlocal stage_descriptor
        original_write(directory, name, data, mode=mode)
        if name == release.CLI_RECORD:
            stage_descriptor = directory.fd

    def close(descriptor: int) -> None:
        nonlocal close_attempts
        if descriptor == stage_descriptor and not cleanup_started:
            close_attempts += 1
            original_close(descriptor)
            if close_attempts == 1:
                raise failure
            return
        original_close(descriptor)

    monkeypatch.setattr(release._CliDirectory, "write", write)
    monkeypatch.setattr(os, "close", close)
    monkeypatch.setattr(release, "_cli_remove_stage", remove)
    with pytest.raises(OSError, match="synthetic close failure") as caught:
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert caught.value is failure
    assert close_attempts == 1
    assert list(target(root).parent.iterdir()) == []


@pytest.mark.parametrize(
    "resource", ["file:record.json", "directory:claude_cli", "directory:cli-intake", "transaction"]
)
@pytest.mark.parametrize("cancelled", [False, True])
def test_cli_outer_retirement_preserves_first_failure_and_each_close_once(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch, resource: str, cancelled: bool
) -> None:
    primary = (
        IntakeCancelled() if cancelled else OSError(errno.EIO, "synthetic first write failure")
    )
    secondary = OSError(errno.EIO, "synthetic close-after-close")
    original_write, original_close = os.write, os.close
    original_hold, original_retire = release._CliResources.hold, release._CliResources.close
    selected: set[int] = set()
    retiring = False
    attempts: dict[str, int] = {}
    fd_labels: dict[int, str] = {}
    armed = False

    def hold(
        state: release._CliResources,
        fd: int,
        label: str,
        directory: release.Directory | None = None,
    ) -> None:
        nonlocal armed
        original_hold(state, fd, label, directory)
        fd_labels[fd] = label
        if label == resource:
            selected.add(fd)
        if label == "file:record.json":
            armed = True

    def write(fd: int, data: bytes | memoryview) -> int:
        if armed and fd_labels.get(fd) == "file:record.json":
            raise primary
        return original_write(fd, data)

    def retire(state: release._CliResources, fd: int) -> None:
        nonlocal retiring
        label = state.held[fd][0]
        attempts[label] = attempts.get(label, 0) + 1
        retiring = fd in selected
        try:
            original_retire(state, fd)
        finally:
            retiring = False

    def close(fd: int) -> None:
        original_close(fd)
        if retiring:
            raise secondary

    monkeypatch.setattr(release._CliResources, "hold", hold)
    monkeypatch.setattr(release._CliResources, "close", retire)
    monkeypatch.setattr(os, "write", write)
    monkeypatch.setattr(os, "close", close)
    with pytest.raises(type(primary)) as caught:
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert caught.value is primary
    assert attempts[resource] == 1
    cause = primary.__cause__
    assert isinstance(cause, BaseExceptionGroup)
    assert secondary in cause.exceptions
    assert list(target(root).parent.iterdir()) == []


def test_cli_stage_does_not_depend_on_a_cleanup_inode_readback(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = os.stat
    cleanup_reads: list[str] = []

    def stat_call(
        path: int | str | bytes | os.PathLike[str] | os.PathLike[bytes],
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        if isinstance(path, str) and path.startswith("stage-"):
            cleanup_reads.append(path)
            raise OSError(errno.EIO, "synthetic staging inode readback")
        return original(path, dir_fd=dir_fd, follow_symlinks=follow_symlinks)

    # The inherited source reads back a staging inode after mkdir and fails here.
    # Mutant: restore that staging-only os.stat after mkdir; this control turns RED.
    # Directory.check's real descriptor/path/owner checks remain active.
    monkeypatch.setattr(os, "stat", stat_call)
    result = release.Receiver(root, NoCommands(), None, None).cli_install(
        PROVIDER, VERSION, PAYLOAD
    )
    assert result == {**record(), "installed": "UNKNOWN", "intake": "RECEIVED"}
    assert cleanup_reads == []
    assert (target(root) / release.CLI_BUNDLE).read_bytes() == PAYLOAD
    assert sorted(item.name for item in target(root).parent.iterdir()) == [VERSION]


def test_cli_stage_collision_never_cleans_another_jobs_temporary_name(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    receiver = release.Receiver(root, NoCommands(), None, None)
    receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    name = "stage-" + "0" * 32
    existing = target(root).parent / name
    existing.mkdir(mode=0o750)
    existing_bundle = existing / release.CLI_BUNDLE
    existing_bundle.write_bytes(b"preserve other job")
    existing_bundle.chmod(0o640)
    monkeypatch.setattr(secrets, "token_hex", lambda _count: "0" * 32)
    # Mutant: created=True before mkdir could remove this other job's fixed bundle file.
    with pytest.raises(FileExistsError):
        receiver.cli_install(PROVIDER, NEXT, OTHER)
    assert existing_bundle.read_bytes() == b"preserve other job"
    assert list(existing.iterdir()) == [existing_bundle]
    assert (target(root) / release.CLI_BUNDLE).read_bytes() == PAYLOAD


def test_cli_stage_first_metadata_failure_cleans_its_own_empty_stage(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = OSError(errno.EIO, "synthetic first stage metadata")
    original_child = release._CliDirectory.child
    original_fstat = os.fstat
    checking_stage = False
    failed = False

    def fstat(fd: int) -> os.stat_result:
        nonlocal failed
        if checking_stage and not failed:
            failed = True
            raise failure
        return original_fstat(fd)

    def child(
        directory: release._CliDirectory, name: str, *, group: int | None = None
    ) -> release._CliDirectory:
        nonlocal checking_stage
        checking_stage = name.startswith("stage-")
        try:
            return original_child(directory, name, group=group)
        finally:
            checking_stage = False

    # Causal control: the first metadata error occurs AFTER mkdir, before any stage identity.
    # Mutant: setting created only after versions.child(name) leaves this owned stage behind.
    monkeypatch.setattr(os, "fstat", fstat)
    monkeypatch.setattr(release._CliDirectory, "child", child)
    with pytest.raises(OSError, match="synthetic first stage metadata") as caught:
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert failed
    assert caught.value is failure
    assert list(target(root).parent.iterdir()) == []
    assert not target(root).exists()


@pytest.mark.parametrize("failure_point", ["chown", "open"])
def test_cli_stage_creation_failure_and_cleanup_failure_retain_both(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch, failure_point: str
) -> None:
    primary = OSError(errno.EIO, "synthetic stage creation")
    cleanup = OSError(errno.EACCES, "synthetic cleanup denied")
    original_chown, original_child = os.chown, release._CliDirectory.child

    def chown(
        path: int | str | bytes | os.PathLike[str] | os.PathLike[bytes],
        uid: int,
        gid: int,
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> None:
        if failure_point == "chown" and isinstance(path, str) and path.startswith("stage-"):
            raise primary
        original_chown(path, uid, gid, dir_fd=dir_fd, follow_symlinks=follow_symlinks)

    def child(
        directory: release._CliDirectory, name: str, *, group: int | None = None
    ) -> release._CliDirectory:
        if failure_point == "open" and name.startswith("stage-"):
            raise primary
        return original_child(directory, name, group=group)

    def remove(_directory: release._CliDirectory, _name: str) -> None:
        raise cleanup

    monkeypatch.setattr(os, "chown", chown)
    monkeypatch.setattr(release._CliDirectory, "child", child)
    monkeypatch.setattr(release, "_cli_remove_stage", remove)
    with pytest.raises(OSError, match="synthetic stage creation") as caught:
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert caught.value is primary
    cause = primary.__cause__
    assert isinstance(cause, BaseExceptionGroup)
    assert cleanup in cause.exceptions
    retained = list(target(root).parent.glob("stage-*"))
    assert len(retained) == 1
    assert retained[0].is_dir()
    assert not target(root).exists()


def test_main_waits_for_root_retirement_before_any_cli_result(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failure = OSError(errno.EIO, "synthetic root close-after-close")
    original_close, original_hold = os.close, release._CliResources.hold
    root_fd = -1
    attempted = 0
    observed_stdout: list[str] = []

    def hold(
        state: release._CliResources,
        fd: int,
        label: str,
        directory: release.Directory | None = None,
    ) -> None:
        nonlocal root_fd
        original_hold(state, fd, label, directory)
        if label == "root":
            root_fd = fd

    def close(fd: int) -> None:
        nonlocal attempted
        if fd == root_fd:
            attempted += 1
            observed_stdout.append(capsys.readouterr().out)
            original_close(fd)
            raise failure
        original_close(fd)

    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", f"cli-install {PROVIDER} {VERSION}")
    monkeypatch.setattr(release, "native_root", lambda: native(root))
    monkeypatch.setattr(release._CliResources, "hold", hold)
    monkeypatch.setattr(os, "close", close)
    with io.TextIOWrapper(io.BytesIO(PAYLOAD), encoding="utf-8") as stdin:
        monkeypatch.setattr(sys, "stdin", stdin)
        assert release.main() == 78
    output = capsys.readouterr().out
    assert observed_stdout == [""]
    assert attempted == 1
    row = json.loads(output)
    assert row == {"state": "REFUSED", "reason": "RELEASE_COMMAND_REFUSED"}
    assert target(root).exists()
    assert output.count("\n") == 1
    assert "synthetic" not in output


@pytest.mark.parametrize("kind", ["mode", "hardlink", "fifo", "changed", "oversized", "owner"])
def test_cli_owned_read_keeps_original_type_owner_link_mode_bound_and_stamp_guards(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    receiver = release.Receiver(root, NoCommands(), None, None)
    receiver.cli_install(PROVIDER, VERSION, PAYLOAD)
    path = target(root) / release.CLI_BUNDLE
    original_fstat = os.fstat
    selected_fd = -1
    calls = 0
    original_hold = release._CliResources.hold

    def hold(
        state: release._CliResources,
        fd: int,
        label: str,
        directory: release.Directory | None = None,
    ) -> None:
        nonlocal selected_fd
        original_hold(state, fd, label, directory)
        if label == "file:" + release.CLI_BUNDLE:
            selected_fd = fd

    def fstat(fd: int) -> os.stat_result:
        nonlocal calls
        details = original_fstat(fd)
        if fd != selected_fd:
            return details
        calls += 1
        values = list(details)
        if kind == "owner":
            values[4] = details.st_uid + 1
        if kind == "changed" and calls == 2:
            values[6] = details.st_size + 1
        return (
            os.stat_result(values)
            if kind == "owner" or (kind == "changed" and calls == 2)
            else details
        )

    if kind == "mode":
        path.chmod(0o666)
    elif kind == "hardlink":
        path.with_name("extra-link").hardlink_to(path)
    elif kind == "fifo":
        path.unlink()
        os.mkfifo(path, 0o640)
    elif kind == "oversized":
        path.write_bytes(PAYLOAD + b"x")
    monkeypatch.setattr(release._CliResources, "hold", hold)
    monkeypatch.setattr(os, "fstat", fstat)

    # Read the bundle through the actual private subtype without _cli_record prechecking it.
    def read_owned() -> None:
        with release._cli_session(root) as owned:
            intake = owned.child(release.CLI_INTAKE)
            versions = intake.child(PROVIDER)
            version = versions.child(VERSION)
            version.read(release.CLI_BUNDLE, len(PAYLOAD))

    with pytest.raises(release.ReleaseError, match=r"FILE_(REFUSED|CHANGED)"):
        read_owned()


@pytest.mark.parametrize("kind", ["mode", "hardlink", "fifo"])
def test_cli_transaction_keeps_original_lock_file_guards(
    root: release.Directory, kind: str
) -> None:
    lock = root.path / ".transaction"
    if kind == "fifo":
        os.mkfifo(lock, 0o600)
    else:
        lock.write_bytes(b"")
        lock.chmod(0o640 if kind == "mode" else 0o600)
        if kind == "hardlink":
            lock.with_name("lock-link").hardlink_to(lock)
    with pytest.raises(release.ReleaseError, match="LOCK_REFUSED"):
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert not (root.path / release.CLI_INTAKE).exists()


def test_cli_transaction_keeps_original_nonblocking_contention_semantics(
    root: release.Directory,
) -> None:
    with root.lock(), pytest.raises(release.ReleaseError, match="BUSY"):
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert not (root.path / release.CLI_INTAKE).exists()


def test_cli_transaction_requests_the_original_flock_flags(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    flags: list[int] = []
    original = fcntl.flock

    def flock(fd: int, operation: int) -> None:
        flags.append(operation)
        original(fd, operation)

    monkeypatch.setattr(fcntl, "flock", flock)
    release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert flags == [fcntl.LOCK_EX | fcntl.LOCK_NB]


def test_original_contract_constants_are_literal_pinned() -> None:
    """Keep fixture values independent of the subject code under test."""
    assert release.CLI_BUNDLE == "bundle.tar.gz"
    assert release.CLI_RECORD == "record.json"
    assert frozenset({"claude_cli"}) == release.CLI_PROVIDERS
    assert release.CLI_INTAKE == "cli-intake"
    assert rm.MAX_NAME == 100


def test_actual_intake_path_hands_explicit_request_to_original_root_port(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual private intake IO plus a declared Root-port DATA leaf, never UID/tree proof."""
    report: dict[str, object] = {
        "status": "CLI_TREE_INSTALLED",
        "provider": "claude_cli",
        "version": "2.1.292",
        "target_root": "/data/bin/claude_cli/2.1.292",
        "tar_sha256": "a" * 64,
        "installed_tree_format": "brain.cli.tree.v1",
        "installed_tree_sha256": "b" * 64,
        "installed_tree_measured": True,
        "activated": False,
        "executed": False,
    }
    calls: list[tuple[str, str]] = []

    class DeclaredRootData:
        def __init__(self, directory: release.Directory) -> None:
            directory.check()

        def cli_install(self, provider: str, version: str) -> dict[str, object]:
            calls.append((provider, version))
            return {"state": "PASS", "reason": "CLI_TREE_INSTALLED", "observation": dict(report)}

    monkeypatch.setattr(release, "NativeReleasePorts", DeclaredRootData)
    with io.TextIOWrapper(io.BytesIO(PAYLOAD), encoding="utf-8") as stdin:
        monkeypatch.setattr(sys, "stdin", stdin)
        result = release._cli_native_result(native(root), ("cli-install", PROVIDER, VERSION))
    assert result["state"] == "CLI_TREE_INSTALLED"
    assert result["installed"] == report
    assert calls == [("claude_cli", "2.1.292")]
    assert (target(root) / "bundle.tar.gz").read_bytes() == PAYLOAD
