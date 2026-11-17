# ruff: noqa: INP001
# Existing standalone/namespace tree; no new package initializer in this four-file lease.
"""P0 software/OCI controls; DATA maps are never cross-container acceptance."""

import array
import errno
import gzip
import hashlib
import io
import json
import os
import socket
import struct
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
        "boot_id": "00000000-0000-0000-0000-000000000001",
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
        ("client", "boot_id", "00000000-0000-0000-0000-000000000002"),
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
    with pytest.raises(OSError, match=r"symbolic links|Symbolic link"):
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
            "history": [{"created_by": "SENTINEL-BASE-DATA"}],
            "container_config": {"Env": ["SENTINEL=test-only-data"]},
            "unknown_top_level": "SENTINEL-BASE-DATA",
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
    index = image.compact(
        {
            "schemaVersion": 2,
            "manifests": [
                {
                    "mediaType": image.MANIFEST_TYPE,
                    "digest": image.digest(manifest),
                    "size": len(manifest),
                }
            ],
        }
    )
    path = tmp_path / "base.tar"
    with tarfile.open(path, "w") as archive:
        for name, raw in [
            ("index.json", index),
            ("oci-layout", b'{"imageLayoutVersion":"1.0.0"}'),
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
    assert built["file_sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
    assert built["bytes"] == out.stat().st_size
    with tarfile.open(out, "r") as archive:
        config_raw = archive.extractfile(image.blob_name(str(built["config"])))
        assert config_raw is not None
        config = json.loads(config_raw.read())
        assert set(config) == {"architecture", "os", "created", "config", "rootfs", "history"}
        assert "SENTINEL" not in json.dumps(config)
        assert config["config"]["User"] == "0:0"
        assert "ExposedPorts" not in config["config"]
        assert config["config"]["Env"] == [
            "PATH=/usr/local/bin:/usr/bin:/bin",
            "LANG=C.UTF-8",
            "PYTHONDONTWRITEBYTECODE=1",
        ]
        unchanged = archive.extractfile(image.blob_name(image.digest(layer)))
        assert unchanged is not None
        assert unchanged.read() == layer
        overlay = archive.extractfile(image.blob_name(str(built["layer"])))
        assert overlay is not None
        with tarfile.open(fileobj=io.BytesIO(gzip.decompress(overlay.read())), mode="r:") as added:
            files = [m for m in added.getmembers() if m.isfile()]
            assert len(files) == 1
            assert files[0].name == "usr/local/lib/trader-p0/p0_probe.py"
            stream = added.extractfile(files[0])
            assert stream is not None
            assert stream.read() == source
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


@pytest.mark.parametrize(
    "value",
    [
        "0 0 10\n5 20 10\n",
        "0 0 10\n20 5 10\n",
        "1 0 4294967295\n",
        "0 1 4294967295\n",
        "4294967295 0 1\n",
    ],
)
def test_overlapping_or_wrapping_native_map_ranges_are_refused(value: str) -> None:
    with pytest.raises(probe.ProbeError, match="UID_MAP"):
        probe.mapping(value)


@pytest.mark.parametrize("raw", [b'{"x":NaN}', b'{"x":Infinity}', b'{"x":-Infinity}'])
def test_nonfinite_json_never_becomes_probe_evidence(raw: bytes) -> None:
    with pytest.raises(probe.ProbeError, match="INVALID_FRAME"):
        probe.decode(raw)


def test_received_rights_are_closed_and_refused_using_real_owned_descriptors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_close = os.close
    closed: list[int] = []

    def close(fd: int) -> None:
        closed.append(fd)
        original_close(fd)

    reader, writer = os.pipe()
    left, right = socket.socketpair()
    try:
        monkeypatch.setattr(os, "close", close)
        right.sendmsg(
            [struct.pack("!I", 2) + b"{}"],
            [
                (socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [reader]).tobytes()),
            ],
        )
        with pytest.raises(probe.ProbeError, match="UNEXPECTED_CONTROL"):
            probe.receive(left)
        assert closed
        for fd in closed:
            with pytest.raises(OSError, match="Bad file descriptor"):
                os.fstat(fd)
        os.fstat(reader)
    finally:
        left.close()
        right.close()
        original_close(reader)
        original_close(writer)


def test_receipt_mode_owner_parent_alias_and_real_read_mutation_are_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory = tmp_path / "owned"
    directory.mkdir()
    path = directory / "receipt.json"
    probe.write_receipt(path, {"v": 1})
    with pytest.raises(probe.ProbeError, match="RECEIPT_FILE"):
        probe.read_receipt(path, owner=(os.geteuid() + 1, os.getegid()))
    path.chmod(0o600)
    with pytest.raises(probe.ProbeError, match="RECEIPT_FILE"):
        probe.read_receipt(path)
    mutator = os.open(path, os.O_WRONLY)
    path.chmod(0o444)
    alias = tmp_path / "parent-alias"
    alias.symlink_to(directory, target_is_directory=True)
    with pytest.raises(probe.ProbeError, match="RECEIPT_PATH"):
        probe.read_receipt(alias / path.name)
    actual = os.read
    fired = False

    def read(fd: int, size: int) -> bytes:
        nonlocal fired
        value = actual(fd, size)
        if not fired:
            fired = True
            before = os.fstat(fd)
            os.pwrite(mutator, b" ", 0)
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1))
        return value

    try:
        monkeypatch.setattr(os, "read", read)
        with pytest.raises(probe.ProbeError, match="RECEIPT_CHANGED"):
            probe.read_receipt(path)
        assert fired
    finally:
        os.close(mutator)


def test_expired_deadline_refuses_before_receiving_without_wait_or_sleep() -> None:
    left, right = socket.socketpair()
    with left, right, pytest.raises(probe.ProbeError, match="DEADLINE_EXPIRED"):
        probe.receive(left, deadline=0)


def test_terminal_trailing_bytes_are_never_accepted_as_eof() -> None:
    left, right = socket.socketpair()
    with left, right:
        right.sendall(b"extra")
        right.shutdown(socket.SHUT_WR)
        with pytest.raises(probe.ProbeError, match="TERMINAL_EOF"):
            probe._read_exact_eof(left, probe._deadline())


def receipt_set() -> tuple[dict[str, object], dict[str, object], dict[str, object], bytes, bytes]:
    a, b = facts(0, 0), facts(1000, 1000)
    server = {
        "v": 1,
        "run_id": probe.RUN_ID,
        "server": a,
        "client": b,
        "native_peer": {"pid": 0, "uid": 1000, "gid": 1000},
        "pid_observation": {"visible": False, "peer_pid": 0},
        "identity_pass": True,
    }
    raw = probe.canonical(server)
    client = {
        "v": 1,
        "run_id": probe.RUN_ID,
        "facts": b,
        "server_peer": {"pid": 0, "uid": 0, "gid": 0},
        "server_sha256": hashlib.sha256(raw).hexdigest(),
    }
    client_raw = probe.canonical(client)
    complete = {
        "v": 1,
        "run_id": probe.RUN_ID,
        "server_sha256": hashlib.sha256(raw).hexdigest(),
        "client_sha256": hashlib.sha256(client_raw).hexdigest(),
        "client_file_uid": 1000,
        "client_file_gid": 1000,
        "identity_pass": True,
    }
    return server, client, complete, raw, client_raw


@pytest.mark.parametrize("fault", ["version", "identity", "peer", "extra"])
def test_server_receipt_contradictions_cannot_pass_closed_validation(fault: str) -> None:
    server, _, _, _, _ = receipt_set()
    if fault == "version":
        server["v"] = True
    elif fault == "identity":
        server["identity_pass"] = False
    elif fault == "peer":
        server["native_peer"] = {"pid": 0, "uid": 1001, "gid": 1000}
    else:
        server["extra"] = 1
    with pytest.raises(probe.ProbeError):
        probe.check_server(server)


def test_complete_and_client_receipts_bind_exact_original_hashes_and_native_roles() -> None:
    server, client, complete, raw, client_raw = receipt_set()
    probe.check_server(server)
    b = probe.check_facts(server["client"])
    probe.check_client(client, b, hashlib.sha256(raw).hexdigest())
    probe.check_complete(complete, raw, client_raw)
    client["server_sha256"] = "0" * 64
    with pytest.raises(probe.ProbeError, match="CLIENT_CORRELATION"):
        probe.check_client(client, b, hashlib.sha256(raw).hexdigest())
    complete["client_file_uid"] = True
    with pytest.raises(probe.ProbeError, match="COMPLETE_CORRELATION"):
        probe.check_complete(complete, raw, client_raw)


@pytest.mark.parametrize("raw", [b'{"schemaVersion":2,"schemaVersion":2}', b'{"x":NaN}', b"[]"])
def test_oci_ambiguous_and_nonfinite_json_is_refused(raw: bytes) -> None:
    with pytest.raises(image.ImageError):
        image._json(raw)


def rewrite_member(path: Path, name: str, raw: bytes, *, duplicate: bool = False) -> None:
    with tarfile.open(path, "r") as source:
        entries = []
        for member in source.getmembers():
            stream = source.extractfile(member)
            assert stream is not None
            with stream:
                entries.append((member.name, stream.read()))
    with tarfile.open(path, "w") as target:
        for member_name, data in entries:
            selected = raw if member_name == name and not duplicate else data
            info = tarfile.TarInfo(member_name)
            info.size = len(selected)
            target.addfile(info, io.BytesIO(selected))
        if duplicate:
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            target.addfile(info, io.BytesIO(raw))


@pytest.mark.parametrize("fault", ["duplicate", "version", "size", "layout"])
def test_malformed_oci_package_is_refused_before_any_output(tmp_path: Path, fault: str) -> None:
    base, expected, _ = base_archive(tmp_path)
    with tarfile.open(base, "r") as archive:
        stream = archive.extractfile("index.json")
        assert stream is not None
        with stream:
            index = json.loads(stream.read())
    if fault == "duplicate":
        rewrite_member(base, "index.json", image.compact(index), duplicate=True)
    elif fault == "version":
        index["schemaVersion"] = True
        rewrite_member(base, "index.json", image.compact(index))
    elif fault == "size":
        index["manifests"][0]["size"] = True
        rewrite_member(base, "index.json", image.compact(index))
    else:
        rewrite_member(base, "oci-layout", b'{"imageLayoutVersion":"2.0.0"}')
    out = tmp_path / "out.tar"
    with pytest.raises(image.ImageError):
        image._build(base, b"DATA", out, expected_manifest=expected)
    assert not out.exists()


def test_oci_never_decompresses_base_or_overwrites_existing_artifact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base, expected, _ = base_archive(tmp_path)

    def forbidden(_raw: bytes) -> bytes:
        raise AssertionError("base filesystem/credential members must not be inspected")

    monkeypatch.setattr(gzip, "decompress", forbidden)
    out = tmp_path / "out.tar"
    built = image._build(base, b"DATA", out, expected_manifest=expected)
    assert built["ARM_code_executed"] is False
    original = out.read_bytes()
    with pytest.raises(image.ImageError, match="OUTPUT_ALREADY_EXISTS"):
        image._build(base, b"CHANGED", out, expected_manifest=expected)
    assert out.read_bytes() == original


def test_receipt_own_read_can_update_atime_without_a_false_mutation_refusal(tmp_path: Path) -> None:
    path = tmp_path / "old-atime.json"
    expected = probe.write_receipt(path, {"v": 1, "run_id": probe.RUN_ID})
    before = path.stat()
    os.utime(path, ns=(0, before.st_mtime_ns))
    raw, info = probe.read_receipt(path, owner=(os.geteuid(), os.getegid()))
    assert raw == expected
    assert info.st_mtime_ns == before.st_mtime_ns
    assert info.st_mode & 0o777 == 0o444


def test_oci_input_alias_and_unknown_output_are_not_adopted_or_modified(tmp_path: Path) -> None:
    base, expected, _ = base_archive(tmp_path)
    alias = tmp_path / "base-alias.tar"
    alias.symlink_to(base)
    out = tmp_path / "out.tar"
    with pytest.raises(image.ImageError, match="INPUT_FILE"):
        image._build(alias, b"DATA", out, expected_manifest=expected)
    assert not out.exists()
    out.write_bytes(b"UNKNOWN-ARTIFACT-DATA")
    before = out.stat()
    with pytest.raises(image.ImageError, match="OUTPUT_ALREADY_EXISTS"):
        image._build(base, b"DATA", out, expected_manifest=expected)
    after = out.stat()
    assert (after.st_dev, after.st_ino) == (before.st_dev, before.st_ino)
    assert out.read_bytes() == b"UNKNOWN-ARTIFACT-DATA"


@pytest.mark.parametrize("phase", ["walk", "read"])
@pytest.mark.parametrize("replacement", ["directory", "symlink"])
def test_receipt_parent_swap_refuses_and_closes_all_actual_owned_fds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    phase: str,
    replacement: str,
) -> None:
    parent = tmp_path / "parent"
    parent.mkdir()
    path = parent / "receipt.json"
    expected = probe.write_receipt(path, {"v": 1, "run_id": probe.RUN_ID})
    foreign = tmp_path / "foreign-ready"
    foreign.mkdir()
    foreign_path = foreign / path.name
    foreign_raw = probe.write_receipt(foreign_path, {"foreign": "DATA-never-adopt"})
    foreign_before = foreign_path.stat()
    moved = tmp_path / "original-moved"
    actual_open, actual_read = os.open, os.read
    owned: list[int] = []
    fired = False

    def swap() -> None:
        nonlocal fired
        fired = True
        parent.rename(moved)
        if replacement == "directory":
            foreign.rename(parent)
        else:
            parent.symlink_to(foreign, target_is_directory=True)

    def open_(
        name: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        descriptor = actual_open(name, flags, mode, dir_fd=dir_fd)
        owned.append(descriptor)
        if phase == "walk" and not fired and name == parent.name and flags & os.O_DIRECTORY:
            swap()
        return descriptor

    def read(fd: int, size: int) -> bytes:
        raw = actual_read(fd, size)
        if phase == "read" and not fired:
            swap()
        return raw

    monkeypatch.setattr(os, "open", open_)
    monkeypatch.setattr(os, "read", read)
    with pytest.raises(probe.ProbeError, match="RECEIPT_PATH"):
        probe.read_receipt(path)
    assert fired
    assert owned
    for descriptor in owned:
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)
    assert (moved / path.name).read_bytes() == expected
    selected = parent / path.name if replacement == "directory" else foreign_path
    after = selected.stat()
    assert (after.st_dev, after.st_ino) == (foreign_before.st_dev, foreign_before.st_ino)
    assert selected.read_bytes() == foreign_raw


def test_receipt_parent_stat_failure_closes_actual_root_fd_before_propagating(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "receipt.json"
    probe.write_receipt(path, {"v": 1})
    actual_open, actual_fstat = os.open, os.fstat
    opened: list[int] = []
    measured: list[int] = []

    def open_(
        name: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        descriptor = actual_open(name, flags, mode, dir_fd=dir_fd)
        opened.append(descriptor)
        return descriptor

    def fstat(fd: int) -> os.stat_result:
        info = actual_fstat(fd)
        measured.append(fd)
        if len(measured) == 1:
            raise OSError(errno.EIO, "synthetic IO refusal after actual owned fstat")
        return info

    monkeypatch.setattr(os, "open", open_)
    monkeypatch.setattr(os, "fstat", fstat)
    with pytest.raises(OSError, match="synthetic IO refusal"):
        probe.read_receipt(path)
    assert len(opened) == 1
    assert measured == opened
    with pytest.raises(OSError, match="Bad file descriptor"):
        actual_fstat(opened[0])


def shifted_ctime(info: os.stat_result, shift: int) -> os.stat_result:
    """DATA: distinct path/handle ctime semantics, never a measured hardware fact."""
    return os.stat_result(
        tuple(info),
        {
            "st_atime_ns": info.st_atime_ns,
            "st_mtime_ns": info.st_mtime_ns,
            "st_ctime_ns": info.st_ctime_ns + shift,
        },
    )


@pytest.mark.parametrize("mutation", ["path", "descriptor"])
def test_image_input_keeps_both_ctime_domains_and_refuses_each_native_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    path = tmp_path / "input.bin"
    path.write_bytes(b"unchanged")
    native = Path.lstat
    shift = 1_000_000_000
    named_mutated = False

    def lstat(owner: Path) -> os.stat_result:
        result = native(owner)
        return shifted_ctime(result, shift + int(named_mutated)) if owner == path else result

    monkeypatch.setattr(Path, "lstat", lstat)
    stream, before = image._input(path, 100)
    with stream:
        image._check_input(path, stream, before)
        if mutation == "path":
            named_mutated = True
        else:
            native_fstat = os.fstat

            def fstat(fd: int) -> os.stat_result:
                result = native_fstat(fd)
                return shifted_ctime(result, 1) if fd == stream.fileno() else result

            monkeypatch.setattr(os, "fstat", fstat)
        with pytest.raises(image.ImageError, match=r"^INPUT_CHANGED$"):
            image._check_input(path, stream, before)


def test_image_output_digest_links_actual_file_without_equating_ctime_domains(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "output.bin"
    native = Path.lstat

    def lstat(owner: Path) -> os.stat_result:
        result = native(owner)
        return shifted_ctime(result, 1_000_000_000) if owner == path else result

    monkeypatch.setattr(Path, "lstat", lstat)
    with path.open("x+b") as stream:
        stream.write(b"actual output")
        stream.flush()
        os.fsync(stream.fileno())
        digest_, size = image._output_digest(path, stream)
    assert digest_ == hashlib.sha256(b"actual output").hexdigest()
    assert size == len(b"actual output")


# --- RouterOS mount root (hardware run aab47684, 2026-11-05: RUN_DIRECTORY before LISTEN) ----


def _me() -> tuple[int, int]:
    return os.geteuid(), os.getegid()


def test_own_root_tightens_the_routeros_0777_root_to_0755(tmp_path: Path) -> None:
    root = tmp_path / "p0"
    root.mkdir()
    root.chmod(0o777)
    probe.own_root(root, owner=_me())
    assert root.stat().st_mode & 0o7777 == 0o755


def test_own_root_leaves_an_exact_root_unchanged(tmp_path: Path) -> None:
    root = tmp_path / "p0"
    root.mkdir()
    root.chmod(0o755)
    before = root.stat()
    probe.own_root(root, owner=_me())
    after = root.stat()
    assert (after.st_mode, after.st_ctime_ns) == (before.st_mode, before.st_ctime_ns)


@pytest.mark.parametrize("kind", ["symlink", "file", "absent", "foreign"])
def test_own_root_refuses_anything_but_the_owned_real_directory(tmp_path: Path, kind: str) -> None:
    root = tmp_path / "p0"
    real = tmp_path / "real"
    real.mkdir()
    real.chmod(0o777)
    owner = _me()
    if kind == "symlink":
        root.symlink_to(real, target_is_directory=True)
    elif kind == "file":
        root.write_bytes(b"x")
    elif kind == "foreign":
        root = real
        owner = (owner[0] + 1, owner[1])
    with pytest.raises(probe.ProbeError, match="RUN_DIRECTORY"):
        probe.own_root(root, owner=owner)
    assert real.stat().st_mode & 0o7777 == 0o777


def test_serve_tightens_the_root_before_creating_its_exclusive_run_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "p0"
    root.mkdir()
    calls: list[str] = []

    class StopError(Exception):
        pass

    def refuse(path: Path, *, owner: tuple[int, int] = (0, 0)) -> None:
        calls.append(f"own_root {path.name} {owner}")
        raise StopError

    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(os, "getegid", lambda: 0)
    monkeypatch.setattr(probe, "own_root", refuse)
    with pytest.raises(StopError):
        probe.serve(root)
    assert calls == ["own_root p0 (0, 0)"]
    assert not (root / probe.RUN_ID).exists()
