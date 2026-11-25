"""The TEST-ONLY image trader-test 0.1.3 (scripts/router_test_image.py; user decision of
2026-10-31: root in the router's test container for the test UID helper).

The builder never runs arm64 code: it rewrites an OCI layout. These tests give it a small base of
the same shape as trader-vps 0.1.2 (two gzip layers holding /etc/shadow with a locked root and
the product sshd_config) and check that the result is that base plus exactly one layer of test
files, that every digest of the result is right, that the same base always gives the same bytes,
that any other base is refused without leaving a file, and that deploy/router-test/sshd_config is
the sshd_config of trader-vps 0.1.2 (deploy/router-test/sshd_config.trader-vps-0.1.2, pinned by
sha256) with exactly the test changes.
"""

import gzip
import hashlib
import io
import json
import re
import tarfile
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from scripts import router_test_image as image

from tests.conftest import PROJECT_ROOT

PRODUCT = (PROJECT_ROOT / "deploy" / "router-test" / "sshd_config.trader-vps-0.1.2").read_bytes()
# 0.1.2's built-in sshd_config: layer 5 of the deployed trader-test 0.1.3, blob e8fba51b5.
PRODUCT_SHA256 = "1e997b22a48b7e6413b7433610e9960381bb5924e7fb4282aaf0c7d4717bb9ab"
TEST = (PROJECT_ROOT / "deploy" / "router-test" / "sshd_config").read_bytes()
CREATED = "2026-10-15T02:51:04.533440686Z"
EPOCH = int(datetime.fromisoformat(CREATED).timestamp())
SHADOW = (
    b"root:!*:20731:0:99999:7:::\n"
    b"daemon:*:20731:0:99999:7:::\n"
    b"sshd:!*:20741::::::\n"
    b"trader:*:20741:0:99999:7:::\n"
)
ROOT_SSH_PATH = "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

Member = tuple[str, bytes | None, int, int, int]  # name, data (None: a directory), mode, uid, gid


def _tar(members: Sequence[Member]) -> bytes:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, data, mode, uid, gid in members:
            info = tarfile.TarInfo(name)
            info.type = tarfile.DIRTYPE if data is None else tarfile.REGTYPE
            info.mode, info.uid, info.gid, info.size = mode, uid, gid, len(data or b"")
            archive.addfile(info, io.BytesIO(data) if data is not None else None)
    return raw.getvalue()


def _digest(data: bytes) -> str:
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def _layers(*, shadow: bytes = SHADOW, sshd: bytes = PRODUCT) -> list[list[Member]]:
    return [
        [("etc", None, 0o755, 0, 0), ("etc/shadow", shadow, 0o640, 0, 42),
         ("usr", None, 0o755, 0, 0)],
        [("etc", None, 0o755, 0, 0), ("etc/ssh", None, 0o755, 0, 0),
         ("etc/ssh/sshd_config", sshd, 0o644, 0, 0)],
    ]  # fmt: skip


def _base(
    path: Path,
    layers: Sequence[Sequence[Member]] | None = None,
    *,
    diff_ids: Sequence[str] | None = None,
    media_type: str = image.LAYER_TYPE,
    tamper: bool = False,
) -> str:
    """Write a base OCI layout as ``docker save`` does; its manifest digest."""
    tars = [_tar(members) for members in (_layers() if layers is None else layers)]
    blobs = [gzip.compress(data, mtime=0) for data in tars]
    config = {
        "architecture": "arm64", "os": "linux", "created": CREATED,
        "config": {"Entrypoint": ["/usr/local/sbin/trader-vps-entrypoint"],
                   "Labels": {"org.opencontainers.image.title": "trader-vps",
                              "org.opencontainers.image.version": "0.1.2"}},
        "history": [{"created": CREATED, "created_by": "COPY sshd_config"}],
        "rootfs": {"type": "layers",
                   "diff_ids": list(diff_ids or [_digest(data) for data in tars])},
    }  # fmt: skip
    config_bytes = json.dumps(config).encode()
    manifest = {
        "schemaVersion": 2, "mediaType": image.MANIFEST_TYPE,
        "config": {"mediaType": image.CONFIG_TYPE, "digest": _digest(config_bytes),
                   "size": len(config_bytes)},
        "layers": [{"mediaType": media_type, "digest": _digest(blob), "size": len(blob)}
                   for blob in blobs],
    }  # fmt: skip
    manifest_bytes = json.dumps(manifest).encode()
    index = {"schemaVersion": 2, "manifests": [
        {"mediaType": image.MANIFEST_TYPE, "digest": _digest(manifest_bytes),
         "size": len(manifest_bytes)}]}  # fmt: skip
    docker = [{"Config": image.blob_path(_digest(config_bytes)), "RepoTags": ["trader-vps:0.1.2"],
               "Layers": [image.blob_path(_digest(blob)) for blob in blobs]}]  # fmt: skip
    files = {
        image.blob_path(_digest(data)): data for data in (*blobs, config_bytes, manifest_bytes)
    }
    if tamper:  # a layer whose bytes are not its name any more
        name = image.blob_path(_digest(blobs[0]))
        files[name] = gzip.compress(_tar([("etc", None, 0o777, 0, 0)]), mtime=0)
    files["index.json"] = json.dumps(index).encode()
    files["manifest.json"] = json.dumps(docker).encode()
    files["oci-layout"] = b'{"imageLayoutVersion":"1.0.0"}'
    with tarfile.open(path, mode="w") as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return _digest(manifest_bytes)


def _member(archive: tarfile.TarFile, name: str) -> bytes:
    reader = archive.extractfile(name)
    assert reader is not None
    return reader.read()


def test_the_test_image_is_the_base_plus_one_layer_of_test_files(tmp_path: Path) -> None:
    base, out = tmp_path / "base.tar", tmp_path / "out" / "trader-test.tar"
    out.parent.mkdir()
    pinned = _base(base)
    built = image.build(base, out, manifest_digest=pinned)
    assert (built.path, built.size) == (out, out.stat().st_size)
    assert built.sha256 == hashlib.sha256(out.read_bytes()).hexdigest()
    with tarfile.open(base) as source:
        old_manifest = json.loads(_member(source, image.blob_path(pinned)))
        old_config = json.loads(_member(source, image.blob_path(old_manifest["config"]["digest"])))
    with tarfile.open(out) as archive:
        names = archive.getnames()
        blobs = {name: _member(archive, name) for name in names if name.startswith("blobs/sha256/")}
        index = json.loads(_member(archive, "index.json"))
        docker = json.loads(_member(archive, "manifest.json"))
        assert _member(archive, "oci-layout") == b'{"imageLayoutVersion":"1.0.0"}'
    for name, data in blobs.items():  # every blob is its name, and only the image's are there
        assert name == image.blob_path(_digest(data))
    assert names[:2] == ["blobs", "blobs/sha256"]
    assert names[-3:] == ["index.json", "manifest.json", "oci-layout"]
    [entry] = index["manifests"]
    assert entry["digest"] == built.manifest
    assert entry["annotations"] == {
        "io.containerd.image.name": "docker.io/library/trader-test:0.1.3",
        "org.opencontainers.image.ref.name": "0.1.3",
    }
    manifest = json.loads(blobs[image.blob_path(built.manifest)])
    assert manifest["layers"][:-1] == old_manifest["layers"]  # the base's layers, untouched
    assert manifest["layers"][-1]["digest"] == built.layer
    assert manifest["config"]["digest"] == built.config
    referenced = {built.manifest, built.config, *(layer["digest"] for layer in manifest["layers"])}
    assert set(blobs) == {image.blob_path(digest) for digest in referenced}
    assert docker == [{"Config": image.blob_path(built.config), "RepoTags": ["trader-test:0.1.3"],
                       "Layers": [image.blob_path(layer["digest"])
                                  for layer in manifest["layers"]]}]  # fmt: skip
    config = json.loads(blobs[image.blob_path(built.config)])
    layer = gzip.decompress(blobs[image.blob_path(built.layer)])
    assert config["rootfs"]["diff_ids"] == [*old_config["rootfs"]["diff_ids"], _digest(layer)]
    assert _digest(layer) == built.diff_id
    assert config["config"]["Entrypoint"] == old_config["config"]["Entrypoint"]
    assert (config["created"], config["architecture"]) == (CREATED, "arm64")
    assert config["config"]["Labels"] == {
        "org.opencontainers.image.title": "trader-test",
        "org.opencontainers.image.version": "0.1.3",
        "org.opencontainers.image.description": image.DESCRIPTION,
    }
    assert "TEST-ONLY" in image.DESCRIPTION
    assert config["history"][:-1] == old_config["history"]
    assert config["history"][-1] == {"created": CREATED, "created_by": image.HISTORY,
                                     "comment": "TEST-ONLY"}  # fmt: skip
    with tarfile.open(fileobj=io.BytesIO(layer)) as added:
        rows = [(m.name, m.type, oct(m.mode), m.uid, m.gid, m.uname, m.gname, m.mtime)
                for m in added.getmembers()]  # fmt: skip
        shadow = _member(added, "etc/shadow")
        sshd = _member(added, "etc/ssh/sshd_config")
    directory, regular = tarfile.DIRTYPE, tarfile.REGTYPE
    assert rows == [
        ("etc", directory, "0o755", 0, 0, "", "", EPOCH),
        ("etc/shadow", regular, "0o640", 0, 42, "", "", EPOCH),
        ("etc/ssh", directory, "0o755", 0, 0, "", "", EPOCH),
        ("etc/ssh/sshd_config", regular, "0o644", 0, 0, "", "", EPOCH),
        ("scratch", directory, "0o755", 0, 0, "", "", EPOCH),
    ]
    assert shadow == SHADOW.replace(b"root:!*:", b"root:*:", 1)  # sshd's lock stays
    assert sshd == TEST


def test_the_same_base_always_gives_the_same_file(tmp_path: Path) -> None:
    base = tmp_path / "base.tar"
    pinned = _base(base)
    first = image.build(base, tmp_path / "one.tar", manifest_digest=pinned)
    second = image.build(base, tmp_path / "two.tar", manifest_digest=pinned)
    assert first.sha256 == second.sha256
    assert (tmp_path / "one.tar").read_bytes() == (tmp_path / "two.tar").read_bytes()
    assert sorted(path.name for path in tmp_path.iterdir()) == ["base.tar", "one.tar", "two.tar"]


def _whiteout(name: str) -> list[Member]:
    return [("etc", None, 0o755, 0, 0), (name, b"", 0o644, 0, 0)]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"layers": [*_layers(), [("scratch", None, 0o777, 1000, 1000)]]},
         "/scratch exists in the base already"),
        ({"layers": [*_layers(), _whiteout("etc/.wh.shadow")]},
         "/etc/shadow is not a regular file in the base"),
        ({"layers": [*_layers(), _whiteout("etc/.wh..wh..opq")]},
         "is not that of trader-vps 0.1.2"),
        ({"layers": _layers(sshd=PRODUCT + b"PermitRootLogin yes\n")},
         "is not that of trader-vps 0.1.2"),
        ({"layers": _layers(sshd=TEST)}, "is not that of trader-vps 0.1.2"),
        ({"layers": _layers(shadow=SHADOW.replace(b"root:!*:", b"root:*:"))},
         "root's /etc/shadow line is not a locked account"),
        ({"layers": _layers(shadow=SHADOW + b"root:!:1:2:3:4:::\n")},
         "/etc/shadow has 2 root lines"),
        ({"diff_ids": [_digest(b"x"), _digest(b"y")]}, "is not the diff_id"),
        ({"media_type": "application/vnd.oci.image.layer.v1.tar+zstd"}, "not application/vnd"),
        ({"tamper": True}, "content or size does not match the manifest"),
    ],
)  # fmt: skip
def test_any_other_base_is_refused_and_leaves_no_file(
    tmp_path: Path, change: dict[str, Any], message: str
) -> None:
    base, out = tmp_path / "base.tar", tmp_path / "out.tar"
    pinned = _base(base, **change)
    with pytest.raises(image.ImageError, match=re.escape(message)):
        image.build(base, out, manifest_digest=pinned)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["base.tar"]


def test_only_the_reviewed_product_image_is_a_base(tmp_path: Path) -> None:
    base = tmp_path / "base.tar"
    _base(base)
    with pytest.raises(image.ImageError, match="the base is not the reviewed image"):
        image.build(base, tmp_path / "out.tar")  # the pin of trader-vps 0.1.2
    readme = (PROJECT_ROOT / "deploy" / "router" / "README.md").read_text(encoding="utf-8")
    assert f"Build of 2026-10-15 (0.1.2): image id `{image.BASE_MANIFEST}`" in readme
    assert image.OUT_TAR.name == "trader-test-0.1.3-arm64.tar"
    assert image.BASE_TAR.name == "trader-vps-0.1.2-arm64.tar"


def test_the_command_line_writes_the_checksum_or_reports_the_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base, out = tmp_path / "base.tar", tmp_path / ".cache" / "router" / "t.tar"
    out.parent.mkdir(parents=True)
    pinned = _base(base)
    assert image.main(["--base", str(base), "--out", str(out)]) == 1
    assert "the base is not the reviewed image" in capsys.readouterr().err
    assert not out.exists()
    monkeypatch.setattr(image, "BASE_MANIFEST", pinned)
    assert image.main(["--base", str(base), "--out", str(out)]) == 0
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    checksum = out.with_name("t.tar.sha256").read_text(encoding="utf-8")
    assert checksum == f"{digest} *.cache/router/t.tar\n"
    printed = capsys.readouterr().out
    assert f"sha256 {digest}" in printed
    assert "(trader-test:0.1.3, TEST-ONLY)" in printed


def test_root_is_unlocked_and_every_other_byte_of_shadow_stays() -> None:
    assert image.unlock_root(SHADOW) == SHADOW.replace(b"root:!*:", b"root:*:")
    assert image.unlock_root(b"root:!$6$x:1:0:99999:7:::") == b"root:*:1:0:99999:7:::"
    for refused in (b"", b"daemon:!*:1:0:99999:7:::\n", b"root:!*:1\n", b"xroot:!*:1:0::::::\n"):
        with pytest.raises(image.ImageError):
            image.unlock_root(refused)


def _directives(text: bytes) -> list[tuple[str, str]]:
    rows = []
    for line in text.decode("ascii").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            keyword, _, value = stripped.partition(" ")
            rows.append((keyword, value.strip()))
    return rows


def test_the_test_sshd_config_is_the_product_one_with_exactly_the_test_changes() -> None:
    assert hashlib.sha256(PRODUCT).hexdigest() == PRODUCT_SHA256
    product = _directives(PRODUCT)
    assert ("AllowUsers", "trader") in product
    assert ("PermitRootLogin", "no") in product
    [setenv] = [value for keyword, value in product if keyword == "SetEnv"]
    changed = {"AllowUsers": "trader root", "PermitRootLogin": "prohibit-password"}
    expected = [(k, changed.get(k, v)) for k, v in product if k != "SetEnv"]
    expected += [
        ("Match", "User trader"), ("SetEnv", setenv),
        ("Match", "User root"), ("AuthorizedKeysFile", "/etc/ssh/authorized_keys/trader"),
        ("SetEnv", f"LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 {ROOT_SSH_PATH}"),
    ]  # fmt: skip
    assert _directives(TEST) == expected
    assert b"\r" not in TEST
    assert TEST.endswith(b"\n")
    assert b"TEST-ONLY" in TEST.splitlines()[0]
    assert "/home" not in ROOT_SSH_PATH
