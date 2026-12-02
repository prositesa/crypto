"""A model packet carries explicit pinned bytes without opening adjacent files."""

import hashlib
from pathlib import Path

import pytest
from scripts.lab_assets import AssetFile, AssetProfile, build_packet, verify_packet


def _profile(data: bytes) -> AssetProfile:
    return AssetProfile(
        "public-fixture",
        "publisher/model",
        "fixed-revision",
        (AssetFile("weights.bin", len(data), hashlib.sha256(data).hexdigest()),),
    )


def test_packet_is_deterministic_and_checks_the_complete_payload(tmp_path: Path) -> None:
    data = b"bounded public model fixture"
    (tmp_path / "weights.bin").write_bytes(data)
    profile = _profile(data)
    first = build_packet(tmp_path, tmp_path / "first.tar", profile)
    second = build_packet(tmp_path, tmp_path / "second.tar", profile)
    assert first == second == verify_packet(tmp_path / "first.tar", profile)
    assert first["files"] == 1
    assert first["sha256"] == hashlib.sha256((tmp_path / "first.tar").read_bytes()).hexdigest()


def test_packet_refuses_changed_source_and_preserves_failed_stage(tmp_path: Path) -> None:
    (tmp_path / "weights.bin").write_bytes(b"changed")
    with pytest.raises(ValueError, match="explicit pin"):
        build_packet(tmp_path, tmp_path / "output.tar", _profile(b"correct"))
    assert not (tmp_path / "output.tar").exists()
    assert (tmp_path / "output.tar.part").is_file()


def test_packet_checks_payload_hash_after_transport(tmp_path: Path) -> None:
    data = b"unique-payload-sentinel"
    (tmp_path / "weights.bin").write_bytes(data)
    packet = tmp_path / "output.tar"
    profile = _profile(data)
    build_packet(tmp_path, packet, profile)
    transported = bytearray(packet.read_bytes())
    offset = transported.index(data)
    transported[offset] ^= 1
    packet.write_bytes(transported)
    with pytest.raises(ValueError, match="SHA256"):
        verify_packet(packet, profile)


def test_packet_refuses_a_link_and_ignores_undeclared_adjacent_names(tmp_path: Path) -> None:
    data = b"public-fixture"
    target = tmp_path / "public.bin"
    target.write_bytes(data)
    (tmp_path / "weights.bin").symlink_to(target)
    with pytest.raises(ValueError, match="non-symlink"):
        build_packet(tmp_path, tmp_path / "linked.tar", _profile(data))
    (tmp_path / "weights.bin").unlink()
    (tmp_path / "weights.bin").write_bytes(data)
    # A broken adjacent link would fail any directory-discovery/read-all approach.
    (tmp_path / "not-an-asset").symlink_to(tmp_path / "missing")
    assert build_packet(tmp_path, tmp_path / "explicit.tar", _profile(data))["files"] == 1


def test_packet_never_overwrites_an_existing_output(tmp_path: Path) -> None:
    packet = tmp_path / "foreign.tar"
    packet.write_bytes(b"existing owner")
    with pytest.raises(FileExistsError):
        build_packet(tmp_path, packet, _profile(b"unused"))
    assert packet.read_bytes() == b"existing owner"


@pytest.mark.parametrize("name", ["../foreign", "/absolute", "folder/asset", "C:stream", ""])
def test_packet_refuses_non_leaf_asset_names_before_source_io(tmp_path: Path, name: str) -> None:
    profile = AssetProfile("fixture", "publisher/model", "fixed", (AssetFile(name, 0, "0" * 64),))
    with pytest.raises(ValueError, match="explicit asset"):
        build_packet(tmp_path / "absent", tmp_path / "output.tar", profile)
    assert not (tmp_path / "output.tar.part").exists()
