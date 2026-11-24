"""Pinned OCI derivation and Linux shell mechanics; no production or native acceptance."""

import gzip
import hashlib
import io
import os
import shlex
import tarfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from scripts import router_autostart_image as autostart
from scripts import router_test_image as image

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded
from tests.unit.scaffold.test_router_test_image import _base, _layers, _member

ORIGINAL = b'#!/bin/sh\nset -eu\nSSHD_PID=$!\nsshd_rc=\nwait "$SSHD_PID"\n'
ORIGINAL_SHA256 = hashlib.sha256(ORIGINAL).hexdigest()
HOOK = autostart.HOOK.read_bytes()
ENTRY_MODE = 0o755


def base_at(
    path: Path, *, uid: int = 0, gid: int = 0, mode: int = ENTRY_MODE, regular: bool = True
) -> str:
    layers = _layers()
    layers.append([(autostart.ENTRYPOINT, ORIGINAL if regular else None, mode, uid, gid)])
    return _base(path, layers)


def build_at(source: Path, target: Path, digest: str) -> image.Built:
    return autostart.build(
        source,
        target,
        manifest_digest=digest,
        entrypoint_sha256=ORIGINAL_SHA256,
    )


def test_derivation_keeps_every_base_layer_and_changes_only_one_root_owned_file(
    tmp_path: Path,
) -> None:
    source, target = tmp_path / "base.tar", tmp_path / "derived.tar"
    digest = base_at(source)
    built = build_at(source, target, digest)
    with tarfile.open(source) as before, tarfile.open(target) as after:
        original = image.read_base(before, digest)
        result = image.read_base(after, built.manifest)
        assert result.layers[:-1] == original.layers
        for layer in original.layers:
            name = image.blob_path(layer["digest"])
            assert _member(after, name) == _member(before, name)
        changed = _member(after, image.blob_path(result.layers[-1]["digest"]))
        with tarfile.open(fileobj=io.BytesIO(gzip.decompress(changed))) as overlay:
            assert overlay.getnames() == [autostart.ENTRYPOINT]
            entry = overlay.getmember(autostart.ENTRYPOINT)
            assert (entry.uid, entry.gid, entry.mode) == (0, 0, ENTRY_MODE)
            content = _member(overlay, autostart.ENTRYPOINT)
        expected = ORIGINAL.split(autostart.ANCHOR)
        prefix, suffix = expected
        assert content == prefix + autostart.ANCHOR + b"\n" + HOOK + b"\n" + suffix
        # Runtime environment, entrypoint, SSH/account policy and every other config item stay.
        before_runtime = dict(original.config["config"])
        after_runtime = dict(result.config["config"])
        before_runtime.pop("Labels")
        after_runtime.pop("Labels")
        assert after_runtime == before_runtime
        for name in (image.SHADOW, image.SSHD_CONFIG):
            assert result.entries[name].data == original.entries[name].data
        assert result.config["rootfs"]["diff_ids"][:-1] == original.config["rootfs"]["diff_ids"]
        assert result.config["history"][:-1] == original.config["history"]


def test_same_inputs_produce_identical_archives(tmp_path: Path) -> None:
    source = tmp_path / "base.tar"
    digest = base_at(source)
    first = build_at(source, tmp_path / "first.tar", digest)
    second = build_at(source, tmp_path / "second.tar", digest)
    assert first.path.read_bytes() == second.path.read_bytes()
    assert first.sha256 == second.sha256
    assert first.manifest == second.manifest


def test_cli_base_pin_is_the_reviewed_production_image() -> None:
    assert autostart.BASE_MANIFEST == (
        "sha256:72847991816eeef918f2da1360c1bb30bb663494309b28db8d0f0415c5a9c643"
    )
    assert autostart.BASE_ENTRYPOINT_SHA256 == (
        "c1815f73b675632776d717acc49def1beb8b5741077ed2ad005189a3d52d8df9"
    )


@pytest.mark.parametrize("changed", ["manifest", "entrypoint"])
def test_different_base_is_refused_without_output(tmp_path: Path, changed: str) -> None:
    source, target = tmp_path / "base.tar", tmp_path / "derived.tar"
    digest = base_at(source)
    with pytest.raises(image.ImageError):
        autostart.build(
            source,
            target,
            manifest_digest="sha256:" + "0" * 64 if changed == "manifest" else digest,
            entrypoint_sha256="0" * 64 if changed == "entrypoint" else ORIGINAL_SHA256,
        )
    assert not target.exists()
    assert not target.with_suffix(".tar.partial").exists()


@pytest.mark.parametrize(
    ("uid", "gid", "mode", "regular"),
    [
        (1000, 0, ENTRY_MODE, True),
        (0, 1000, ENTRY_MODE, True),
        (0, 0, 0o777, True),
        (0, 0, ENTRY_MODE, False),
    ],
)
def test_unsafe_base_entrypoint_owner_mode_or_kind_is_refused(
    tmp_path: Path, uid: int, gid: int, mode: int, regular: bool
) -> None:
    source, target = tmp_path / "base.tar", tmp_path / "derived.tar"
    digest = base_at(source, uid=uid, gid=gid, mode=mode, regular=regular)
    with pytest.raises(image.ImageError, match="root-owned regular executable"):
        build_at(source, target, digest)
    assert not target.exists()


@pytest.mark.parametrize("suffix", ["", ".partial"])
def test_existing_output_is_preserved(tmp_path: Path, suffix: str) -> None:
    source, target = tmp_path / "base.tar", tmp_path / "derived.tar"
    digest = base_at(source)
    prior = target.with_name(target.name + suffix)
    prior.write_bytes(b"prior saved artifact")
    with pytest.raises(image.ImageError, match="already exists"):
        build_at(source, target, digest)
    assert prior.read_bytes() == b"prior saved artifact"


@pytest.mark.parametrize("suffix", ["", ".partial"])
def test_dangling_output_or_partial_symlink_is_preserved(tmp_path: Path, suffix: str) -> None:
    source, target = tmp_path / "base.tar", tmp_path / "derived.tar"
    digest = base_at(source)
    external = tmp_path / "not-created"
    prior = target.with_name(target.name + suffix)
    prior.symlink_to(external)
    with pytest.raises(image.ImageError, match="already exists"):
        build_at(source, target, digest)
    assert prior.is_symlink()
    assert not external.exists()
    assert not list(tmp_path.glob("derived.tar.partial-*"))


def test_final_artifact_created_during_write_is_not_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, target = tmp_path / "base.tar", tmp_path / "derived.tar"
    digest = base_at(source)
    write = image._write_layout

    def write_then_other_output(*args: Any, **kwargs: Any) -> None:
        write(*args, **kwargs)
        target.write_bytes(b"another completed artifact")

    monkeypatch.setattr(image, "_write_layout", write_then_other_output)
    with pytest.raises(FileExistsError):
        build_at(source, target, digest)
    assert target.read_bytes() == b"another completed artifact"
    assert not list(tmp_path.glob("derived.tar.partial-*"))


def test_concurrent_builds_own_separate_files_and_only_one_publishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, target = tmp_path / "base.tar", tmp_path / "derived.tar"
    digest = base_at(source)
    entered = threading.Barrier(2)
    write = image._write_layout

    def simultaneous_writes(*args: Any, **kwargs: Any) -> None:
        entered.wait(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        write(*args, **kwargs)

    monkeypatch.setattr(image, "_write_layout", simultaneous_writes)
    winners: list[image.Built] = []
    refused: list[BaseException] = []
    with ThreadPoolExecutor(max_workers=2) as workers:
        jobs = [workers.submit(build_at, source, target, digest) for _ in range(2)]
        for job in jobs:
            try:
                winners.append(job.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000))
            except FileExistsError as error:
                refused.append(error)
    assert len(winners) == len(refused) == 1
    assert hashlib.sha256(target.read_bytes()).hexdigest() == winners[0].sha256
    with tarfile.open(target) as result:
        assert image.read_base(result, winners[0].manifest).layers
    assert not list(tmp_path.glob("derived.tar.partial-*"))


def test_failed_serialization_cleans_only_its_own_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, target = tmp_path / "base.tar", tmp_path / "derived.tar"
    digest = base_at(source)
    sibling = tmp_path / "another-build.partial"
    sibling.write_bytes(b"keep another build")

    def failed_write(*_args: Any, **_kwargs: Any) -> None:
        raise OSError("injected image serialization failure")

    monkeypatch.setattr(image, "_write_layout", failed_write)
    with pytest.raises(OSError, match="image serialization failure"):
        build_at(source, target, digest)
    assert not target.exists()
    assert sibling.read_bytes() == b"keep another build"
    assert not list(tmp_path.glob("derived.tar.partial-*"))


def test_hook_paths_and_log_redirection_are_inside_the_privilege_dropped_shell() -> None:
    # The existing pinned as_trader function owns setpriv. shlex proves the full
    # trader-writable path handling is its shell argument, not a root redirection.
    source = HOOK.decode("utf-8")
    command = source[source.index("    as_trader ") : source.rindex(" &")].strip()
    words = shlex.split(command)
    assert words[:5] == ["as_trader", "env", "--default-signal=INT,QUIT", "/bin/sh", "-c"]
    assert len(words) == 6
    body = words[5]
    assert "exec >>/data/boot.log 2>&1" in body
    assert "/data/recorder/start-recorder.sh /data/archive/start-venues.sh" in body
    assert "wait" in body
    assert source.endswith("    ' &\nfi\n")


def test_real_linux_hook_starts_both_despite_one_blocked_service_and_continues_parent(
    tmp_path: Path,
) -> None:
    """Actual shell/process mechanics at tester UID; not native root-drop acceptance."""
    recorder, archive = tmp_path / "recorder", tmp_path / "archive"
    recorder.mkdir()
    archive.mkdir()
    gate, first, second = tmp_path / "gate", tmp_path / "first", tmp_path / "second"
    first_script = recorder / "start-recorder.sh"
    first_script.write_text(
        "#!/bin/sh\nprintf entered >"
        + shlex.quote(str(first))
        + "\nread -r released <"
        + shlex.quote(str(gate))
        + "\n",
        encoding="utf-8",
    )
    second_script = archive / "start-venues.sh"
    second_script.write_text(
        "#!/bin/sh\nprintf entered >" + shlex.quote(str(second)) + "\nexit 7\n",
        encoding="utf-8",
    )
    first_script.chmod(ENTRY_MODE)
    second_script.chmod(ENTRY_MODE)
    data = shlex.quote(str(tmp_path))
    hook = HOOK.decode("utf-8").replace("/data/", '"$_AUTO_TEST_DATA"/')
    harness = (
        'set -eu\nSTOP_SIGNAL=\nas_trader() { exec "$@"; }\n'
        "_AUTO_TEST_DATA="
        + shlex.quote(str(tmp_path))
        + "\nexport _AUTO_TEST_DATA\n"
        + "mkfifo "
        + shlex.quote(str(gate))
        + "\n"
        + hook
        + "printf 'parent continued\\n'\n"
        + "while [ ! -f "
        + shlex.quote(str(first))
        + " ] || [ ! -f "
        + shlex.quote(str(second))
        + " ]; do sleep 0.01; done\n"
        + "printf 'released\\n' >"
        + shlex.quote(str(gate))
        + "\nwait\n"
        + "cat "
        + data
        + "/boot.log\n"
    )
    result = run_bounded(
        ["/bin/sh", "-c", harness],
        cwd=tmp_path,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("parent continued\n")
    assert "service start failed (7):" in result.stdout
    assert "service start returned:" in result.stdout
    assert first.read_text(encoding="utf-8") == second.read_text(encoding="utf-8") == "entered"


def test_real_linux_stopped_hook_does_not_start_services(tmp_path: Path) -> None:
    marker = tmp_path / "called"
    harness = (
        "set -eu\nSTOP_SIGNAL=TERM\nas_trader() { printf called >"
        + shlex.quote(str(marker))
        + "; }\n"
        + HOOK.decode("utf-8")
    )
    result = run_bounded(
        ["/bin/sh", "-c", harness],
        cwd=tmp_path,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr
    assert not marker.exists()
