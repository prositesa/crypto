# Standalone deploy test namespace, matching existing deploy tests.
# ruff: noqa: INP001
"""Bootstrap distribution DATA tests: full source is visible, never slot approval."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile

import pytest
from deploy.router import release_manifest as rm
from scripts.deploy.build_sbox_bootstrap import WHEEL_NAME, BootstrapBuildError, distribution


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
