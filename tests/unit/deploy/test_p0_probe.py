"""P0 software/OCI controls; DATA maps are never cross-container acceptance."""

import gzip
import hashlib
import io
import json
import os
import socket
import tarfile
import threading
from pathlib import Path

import pytest

from deploy.router import p0_probe as probe
from scripts import router_p0_image as image


def facts(uid: int, gid: int) -> dict[str, object]:
    return {
        "pid": 123,
        "uid": uid,
        "gid": gid,
        "groups": [],
        "uid_map": "0 0 4294967295\n",
        "gid_map": "0 0 4294967295\n",
        "boot_id": "synthetic-boot",
        "pid_ns": "pid:[100]",
        "hostname": "synthetic-host",
        "source_sha256": "a" * 64,
    }


def test_pid_visibility_is_separate_from_p0_uid_acceptance() -> None:
    server, client = facts(0, 0), facts(1000, 1000)
    assert probe.identity_pass(server, client, {"pid": 0, "uid": 1000, "gid": 1000})
    assert probe.pid_observation({"pid": 0, "uid": 1000, "gid": 1000}) == {
        "visible": False,
        "peer_pid": 0,
    }


@pytest.mark.parametrize(
    ("side", "field", "value"),
    [
        ("server", "uid", 1000),
        ("server", "gid", 1000),
        ("client", "uid", 0),
        ("client", "gid", 0),
        ("client", "uid_map", "0 100000 65536\n"),
        ("client", "gid_map", "0 100000 65536\n"),
        ("client", "boot_id", "other-boot"),
        ("client", "source_sha256", "b" * 64),
    ],
)
def test_foreign_identity_maps_boot_or_source_cannot_pass(
    side: str, field: str, value: object
) -> None:
    server, client = facts(0, 0), facts(1000, 1000)
    (server if side == "server" else client)[field] = value
    assert not probe.identity_pass(server, client, {"pid": 1, "uid": 1000, "gid": 1000})


@pytest.mark.parametrize("uid", [0, 1001, 65534])
def test_kernel_peer_uid_not_client_claims_decides(uid: int) -> None:
    assert not probe.identity_pass(
        facts(0, 0), facts(1000, 1000), {"pid": 1, "uid": uid, "gid": 1000}
    )


@pytest.mark.parametrize("value", ["", "0 0\n", "a 0 1\n", "0 0 0\n", "0 0 4294967296\n", None])
def test_malformed_maps_are_refused(value: object) -> None:
    with pytest.raises(probe.ProbeError):
        probe.mapping(value)


def test_native_unix_peer_and_framing_use_actual_kernel_metadata() -> None:
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    with left, right:
        native = probe.peer(left)
        assert native == {"pid": os.getpid(), "uid": os.geteuid(), "gid": os.getegid()}
        value = {"v": 1, "run_id": probe.RUN_ID, "facts": facts(1000, 1000)}
        sender = threading.Thread(target=probe.send, args=(right, value))
        sender.start()
        try:
            assert probe.receive(left) == value
        finally:
            sender.join(timeout=2)
        assert not sender.is_alive()


@pytest.mark.parametrize(
    "raw", [b'{"x":1,"x":1}', b'{ "x":1}', b"[]", b"", b"x" * (probe.MAX_FRAME + 1)]
)
def test_ambiguous_or_noncanonical_frames_are_refused(raw: bytes) -> None:
    with pytest.raises((probe.ProbeError, ValueError)):
        probe.decode(raw)


def test_receipt_is_exclusive_native_single_link_and_read_only(tmp_path: Path) -> None:
    path = tmp_path / "receipt.json"
    raw = probe.write_receipt(path, {"v": 1, "run_id": probe.RUN_ID})
    observed, info = probe.read_receipt(path)
    assert observed == raw
    assert info.st_uid == os.geteuid()
    assert info.st_gid == os.getegid()
    assert info.st_mode & 0o777 == 0o444
    with pytest.raises(FileExistsError):
        probe.write_receipt(path, {"changed": True})
    assert path.read_bytes() == raw
    alias = tmp_path / "alias.json"
    os.link(path, alias)
    with pytest.raises(probe.ProbeError, match="RECEIPT_FILE"):
        probe.read_receipt(path)


def test_receipt_symlink_is_not_followed(tmp_path: Path) -> None:
    path = tmp_path / "receipt.json"
    probe.write_receipt(path, {"v": 1})
    alias = tmp_path / "alias.json"
    alias.symlink_to(path)
    with pytest.raises(OSError):
        probe.read_receipt(alias)


def base_archive(tmp_path: Path, architecture: str = "arm64") -> tuple[Path, str, bytes]:
    uncompressed = io.BytesIO()
    with tarfile.open(fileobj=uncompressed, mode="w") as archive:
        member = tarfile.TarInfo("test-only-base-data")
        member.size = 4
        archive.addfile(member, io.BytesIO(b"DATA"))
    layer = gzip.compress(uncompressed.getvalue(), mtime=0)
    config = image.compact(
        {
            "architecture": architecture,
            "os": "linux",
            "config": {"Env": ["SENTINEL=test-only-data"], "ExposedPorts": {"22/tcp": {}}},
            "rootfs": {"type": "layers", "diff_ids": [image.digest(uncompressed.getvalue())]},
            "history": [],
        }
    )
    manifest = image.compact(
        {
            "schemaVersion": 2,
            "mediaType": image.MANIFEST_TYPE,
            "config": {
                "mediaType": image.CONFIG_TYPE,
                "digest": image.digest(config),
                "size": len(config),
            },
            "layers": [
                {"mediaType": image.LAYER_TYPE, "digest": image.digest(layer), "size": len(layer)}
            ],
        }
    )
    index = image.compact({"schemaVersion": 2, "manifests": [{"digest": image.digest(manifest)}]})
    path = tmp_path / "base.tar"
    with tarfile.open(path, "w") as archive:
        for name, raw in [
            ("index.json", index),
            (image.blob_name(image.digest(manifest)), manifest),
            (image.blob_name(image.digest(config)), config),
            (image.blob_name(image.digest(layer)), layer),
        ]:
            member = tarfile.TarInfo(name)
            member.size = len(raw)
            archive.addfile(member, io.BytesIO(raw))
    return path, image.digest(manifest), layer


def test_image_copies_verified_base_and_adds_only_probe_without_running_arm(tmp_path: Path) -> None:
    base, expected, layer = base_archive(tmp_path)
    out = tmp_path / "p0.tar"
    source = b"# test-only inert probe\n"
    built = image._build(base, source, out, expected_manifest=expected)
    assert built["ARM_code_executed"] is False
    assert built["source_sha256"] == hashlib.sha256(source).hexdigest()
    with tarfile.open(out, "r") as archive:
        config_raw = archive.extractfile(image.blob_name(str(built["config"])))
        assert config_raw is not None
        config = json.loads(config_raw.read())
        assert config["config"]["User"] == "0:0"
        assert "ExposedPorts" not in config["config"]
        assert config["config"]["Env"] == [
            "PATH=/usr/local/bin:/usr/bin:/bin",
            "LANG=C.UTF-8",
            "PYTHONDONTWRITEBYTECODE=1",
        ]
        unchanged = archive.extractfile(image.blob_name(image.digest(layer)))
        assert unchanged is not None and unchanged.read() == layer
        overlay = archive.extractfile(image.blob_name(str(built["layer"])))
        assert overlay is not None
        with tarfile.open(fileobj=io.BytesIO(gzip.decompress(overlay.read())), mode="r:") as added:
            files = [m for m in added.getmembers() if m.isfile()]
            assert len(files) == 1
            assert files[0].name == "usr/local/lib/trader-p0/p0_probe.py"
            stream = added.extractfile(files[0])
            assert stream is not None and stream.read() == source
            assert files[0].uid == files[0].gid == 0
            assert files[0].mode == 0o444


def test_image_wrong_base_or_architecture_refuses_before_output(tmp_path: Path) -> None:
    base, expected, _ = base_archive(tmp_path, "amd64")
    out = tmp_path / "out.tar"
    with pytest.raises(image.ImageError, match="UNREVIEWED_BASE"):
        image._build(base, b"DATA", out, expected_manifest="sha256:" + "0" * 64)
    assert not out.exists()
    with pytest.raises(image.ImageError, match="ARM64_LINUX_BASE_REQUIRED"):
        image._build(base, b"DATA", out, expected_manifest=expected)
    assert not out.exists()
