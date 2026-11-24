# Standalone deploy test namespace, matching existing deploy tests.
# ruff: noqa: INP001
"""Bootstrap distribution DATA tests: full source is visible, never slot approval."""

from __future__ import annotations

import hashlib
import io
import json
import tarfile
import zipfile
from typing import TYPE_CHECKING

import pytest
from deploy.router import release_manifest as rm
from scripts.deploy.build_sbox_bootstrap import (
    WHEEL_NAME,
    BootstrapBuildError,
    distribution,
    release_distribution,
)

from trader_safebox.attestd.export import validate_archive

if TYPE_CHECKING:
    from collections.abc import Mapping

MANIFEST = "src/trader_safebox/data/MANIFEST.toml"
LOCK = "deps/locks/safebox.lock"
TABLE = "src/trader_safebox/attestd/data/deciders.toml"
HEAD = "a" * 40


def release_manifest(values: Mapping[str, bytes]) -> bytes:
    """Only this test fixture creates synthetic manifest DATA; real source stays held."""
    rows = ["format = 1"]
    for name, data in sorted(values.items()):
        if name == MANIFEST:
            continue
        rows.extend(
            (
                "",
                "[[file]]",
                "path = " + json.dumps(name),
                'kind = "FILE"',
                "sha256 = " + json.dumps(hashlib.sha256(data).hexdigest()),
            )
        )
    rows.extend(
        ("", "[[lock]]", 'name = "cffi"', 'version = "2.1.1"', 'sha256 = ["' + "1" * 64 + '"]')
    )
    return ("\n".join(rows) + "\n").encode("ascii")


def release_source() -> dict[str, bytes]:
    values = source() | {
        TABLE: b"# synthetic decision table\n",
        "tests/invariants/synthetic.py": b"# frozen invariant DATA\n",
        LOCK: (
            b"--only-binary=:all:\n--require-hashes\ncffi==2.1.1 \\\n"
            b"    --hash=sha256:" + b"1" * 64 + b"\n"
        ),
    }
    values[MANIFEST] = release_manifest(values)
    return values


def source() -> dict[str, bytes]:
    return {
        "src/trader_safebox/" + name: data
        for name, data in {
            "__init__.py": b"",
            "bootstrap.py": b"# bootstrap DATA\n",
            "sbx.py": b"# maintenance DATA\n",
            "data/MANIFEST.toml": b"# DATA\n",
            "vault/vaultkey.py": b"# actual caller must supply its full frozen source\n",
        }.items()
    }


def test_every_package_byte_is_in_the_wheel_and_explicit_census_without_source_size_hiding() -> (
    None
):
    values = source()
    values["src/trader_safebox/data/extra.json"] = b'{"public":"data"}'
    wheel, census = distribution(values)
    assert distribution(dict(reversed(tuple(values.items())))) == (wheel, census)
    observed = json.loads(census)
    assert observed["source_files"] == len(values)
    assert observed["source_bytes"] == sum(map(len, values.values()))
    with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
        for name, data in values.items():
            member = name.removeprefix("src/")
            assert archive.read(member) == data
            assert observed["files"][member] == {
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data),
            }
        assert set(observed["files"]) == {name.removeprefix("src/") for name in values}
        assert archive.read("trader_safebox_bootstrap-0.dist-info/bootstrap-source.json") == census
        assert b"Tag: py3-none-any" in archive.read("trader_safebox_bootstrap-0.dist-info/WHEEL")
        assert b"Version: 0" in archive.read("trader_safebox_bootstrap-0.dist-info/METADATA")


@pytest.mark.parametrize("member", ["__init__.py", "bootstrap.py", "sbx.py", "data/MANIFEST.toml"])
def test_missing_required_bootstrap_code_or_manifest_refuses(member: str) -> None:
    values = source()
    del values["src/trader_safebox/" + member]
    with pytest.raises(BootstrapBuildError):
        distribution(values)


@pytest.mark.parametrize(
    "member", ["../outside.py", "vault/../outside.py", "__pycache__/x.pyc", "x\\y.py"]
)
def test_archive_escape_and_generated_package_members_are_refused(member: str) -> None:
    values = source()
    values["src/trader_safebox/" + member] = b"DATA"
    with pytest.raises(BootstrapBuildError):
        distribution(values)


def test_changed_source_changes_both_artifacts_and_nothing_outside_the_package_is_shipped() -> None:
    original = source()
    first = distribution(original)
    values = original | {"src/trader/core.py": b"must not ship"}
    assert distribution(values) == first
    values["src/trader_safebox/sbx.py"] += b"# changed\n"
    wheel, census = distribution(values)
    assert (wheel, census) != first
    with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
        assert not any(name.startswith("trader/") for name in archive.namelist())
        assert not any("STATE" in name or "confirmed" in name for name in archive.namelist())


@pytest.mark.parametrize("member", ["data/comma,name.json", 'data/quote"name.json'])
def test_record_csv_names_pass_the_existing_strict_wheel_verifier(member: str) -> None:
    values = source()
    values["src/trader_safebox/" + member] = b"public package DATA"
    wheel, census = distribution(values)
    assert distribution(values) == (wheel, census)
    observed = rm.inspect_wheel(WHEEL_NAME, wheel, rm.Target("cp314", "manylinux_2_41_aarch64"))
    assert observed == rm.wheel_name(WHEEL_NAME)
    assert rm.wheel_contents(wheel)["trader_safebox/" + member] == b"public package DATA"


def test_retained_original_ustar_passes_export_contract_with_exact_manifest_and_lock() -> None:
    values = release_source()
    archive, manifest, identity = release_distribution(values, HEAD)
    assert release_distribution(dict(reversed(tuple(values.items()))), HEAD) == (
        archive,
        manifest,
        identity,
    )
    assert manifest == values[MANIFEST]
    assert dict(validate_archive(archive, manifest)) == values
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as opened:
        members = opened.getmembers()
        assert [row.name for row in members] == sorted(values)
        assert all(row.isreg() and not row.pax_headers for row in members)
        assert all((row.mode, row.uid, row.gid, row.mtime) == (0o444, 0, 0, 0) for row in members)
        assert all((row.uname, row.gname, row.linkname) == ("", "", "") for row in members)
    pins = {name: hashlib.sha256(data).hexdigest() for name, data in values.items()}
    inventory = (json.dumps(pins, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    expected = {
        "format": "trader.sbox-bootstrap-release.v1",
        "sv": HEAD,
        "source_head": HEAD,
        "source_sha256": hashlib.sha256(inventory).hexdigest(),
        "archive_sha256": hashlib.sha256(archive).hexdigest(),
        "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
    }
    assert json.loads(identity) == expected
    assert identity == (json.dumps(expected, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "ascii"
    )


@pytest.mark.parametrize(
    "member", ["src/trader_safebox/sbx.py", LOCK, "tests/invariants/synthetic.py"]
)
@pytest.mark.parametrize("fault", ["missing", "changed"])
def test_original_release_never_rehashes_missing_or_changed_frozen_members(
    member: str, fault: str
) -> None:
    values = release_source()
    original = release_distribution(values, HEAD)
    changed = dict(values)
    if fault == "missing":
        del changed[member]
    else:
        changed[member] += b"# unapproved change\n"
    with pytest.raises(BootstrapBuildError):
        release_distribution(changed, HEAD)
    assert values[MANIFEST] == original[1]
    assert release_distribution(values, HEAD) == original


def test_unlisted_frozen_bytes_change_source_identity_without_entering_original_archive() -> None:
    values = release_source()
    archive, manifest, identity = release_distribution(values, HEAD)
    changed = values | {"docs/unlisted.md": b"public frozen source DATA\n"}
    second_archive, second_manifest, second_identity = release_distribution(changed, HEAD)
    assert (second_archive, second_manifest) == (archive, manifest)
    assert json.loads(second_identity)["source_sha256"] != json.loads(identity)["source_sha256"]
    assert dict(validate_archive(second_archive, second_manifest)) == values
    other_head = release_distribution(values, "b" * 40)
    assert other_head[:2] == (archive, manifest)
    assert json.loads(other_head[2])["sv"] == "b" * 40


@pytest.mark.parametrize(
    "fault",
    ["table", "lock", "lock-row", "lock-hash", "duplicate", "extra-field", "escape", "pin-bound"],
)
def test_release_manifest_refuses_incomplete_or_ambiguous_export_contract(fault: str) -> None:
    values = release_source()
    if fault in {"table", "lock"}:
        del values[TABLE if fault == "table" else LOCK]
        values[MANIFEST] = release_manifest(values)
    elif fault == "lock-row":
        values[MANIFEST] = values[MANIFEST].replace(b"[[lock]]", b"[[foreign]]")
    elif fault == "lock-hash":
        values[MANIFEST] = values[MANIFEST].replace(b"1" * 64, b"2" * 64)
    elif fault == "duplicate":
        row = (
            '\n[[file]]\npath = "'
            + TABLE
            + '"\nkind = "FILE"\nsha256 = "'
            + hashlib.sha256(values[TABLE]).hexdigest()
            + '"\n'
        ).encode("ascii")
        values[MANIFEST] += row
    elif fault == "extra-field":
        values[MANIFEST] = values[MANIFEST].replace(
            b'kind = "FILE"', b'kind = "FILE"\nforeign = true', 1
        )
    elif fault == "escape":
        values[MANIFEST] = values[MANIFEST].replace(TABLE.encode(), b"../outside")
    else:
        values[MANIFEST] = values[MANIFEST].replace(
            b'kind = "FILE"', b'kind = "PIN"\nbound = "not/listed"', 1
        )
    with pytest.raises(BootstrapBuildError):
        release_distribution(values, HEAD)


@pytest.mark.parametrize("head", ["", "a" * 39, "A" * 40, "a" * 41])
def test_release_source_head_requires_exact_frozen_commit(head: str) -> None:
    with pytest.raises(BootstrapBuildError):
        release_distribution(release_source(), head)


def test_original_release_member_limit_refuses_before_archive_assembly() -> None:
    values = release_source()
    values[TABLE] = b"x" * (8 * 1024 * 1024 + 1)
    values[MANIFEST] = release_manifest(values)
    with pytest.raises(BootstrapBuildError):
        release_distribution(values, HEAD)
