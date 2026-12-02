"""Closed public DATA inputs share the original x86 qualification/container lifetime."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace, TracebackType
from typing import IO, Self

import pytest
from scripts import linux_gate as gate


def _stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[gate._GrokPublicInputs, Path]:
    cache = tmp_path / "canonical-cache"
    origin = cache / "p8-cli-artifacts/grok-1.0.52"
    origin.mkdir(parents=True)
    rows: list[tuple[str, int, str]] = []
    for index, (name, _, _) in enumerate(gate.GROK_PUBLIC_INPUT_ROWS):
        content = f"public synthetic input {index}\n".encode("ascii")
        (origin / name).write_bytes(content)
        rows.append((name, len(content), hashlib.sha256(content).hexdigest()))
    monkeypatch.setattr(gate, "GROK_PUBLIC_INPUT_ROWS", tuple(rows))
    monkeypatch.setattr(gate, "_root_role_cache", lambda: cache)
    monkeypatch.setattr(gate, "git_head", lambda: "f" * 40)
    run = tmp_path / "run-0001"
    run.mkdir()
    return gate._GrokPublicInputs(run), origin


def _delay_snapshot_handle_times(
    stage: gate._GrokPublicInputs, monkeypatch: pytest.MonkeyPatch
) -> list[int]:
    original_fstat = os.fstat
    writing_handles: list[int] = []

    def before_close(fd: int) -> os.stat_result | SimpleNamespace:
        info = original_fstat(fd)
        if not stage.path.is_dir():
            return info
        owned = {(p.stat().st_dev, p.stat().st_ino) for p in stage.path.iterdir()}
        if (info.st_dev, info.st_ino) not in owned:
            return info
        writing_handles.append(fd)
        return SimpleNamespace(
            st_dev=info.st_dev,
            st_ino=info.st_ino,
            st_mode=info.st_mode,
            st_nlink=info.st_nlink,
            st_size=info.st_size,
            st_mtime_ns=info.st_mtime_ns - 100,
            st_ctime_ns=info.st_ctime_ns - 100,
        )

    monkeypatch.setattr(os, "fstat", before_close)
    return writing_handles


def _facts() -> dict[str, object]:
    return {
        "decoder": "libbrotlidec.so.1",
        "decoder_version": 0x1000001,
        "platform": "linux",
        "provider": "grok_cli",
        "version": "1.0.52",
        "wrapper_sha256": gate.GROK_PUBLIC_INPUT_ROWS[0][2],
        "platform_sha256": gate.GROK_PUBLIC_INPUT_ROWS[1][2],
        "payload_sha256": "727735de8615b3f96b0499c37d2b4ad9f0b803ff1bc8da71e856955570ec4f1c",
        "payload_bytes": 48_838_260,
        "input_consumed": 48_838_260,
        "decoder_finished": True,
        "decoded_bytes": 160_670_952,
        "decoded_sha256": gate.GROK_PUBLIC_INPUT_ROWS[2][2],
        "decoded_header64": (
            "7f454c460201010000000000000000000200b70001000000006b3a020000000040000000"
            "00000000a89f93090000000000000000400038000a00400015001400"
        ),
        "installable": False,
        "installed_tree_measured": False,
        "installed": False,
        "executed": False,
        "signature_verified": False,
    }


def test_public_case_keeps_the_original_scope_uid_broker_and_network_denial() -> None:
    extra = ["tests/architecture", "tests/unit/deploy/test_grok_linux_decode.py"]
    spec = gate.leg_spec(
        "image", "label", "B", extra, public_input_case=gate.GROK_PUBLIC_INPUT_CASE
    )
    assert spec.user == "0:0"  # Existing broker; inner/test subject still drops to1000.
    assert not spec.network
    assert "--public-input-case=grok-linux-decode-1.0.52" in spec.command
    assert list(spec.command[-2:]) == extra
    assert all(mount.target != gate.GROK_PUBLIC_INPUT_MOUNT for mount in spec.mounts)
    ordinary = gate.leg_spec("image", "label", "B", extra)
    assert all("public-input" not in argument for argument in ordinary.command)
    assert ordinary.mounts == spec.mounts


@pytest.mark.parametrize(("leg", "case"), [("A", gate.GROK_PUBLIC_INPUT_CASE), ("B", "other")])
def test_public_case_refuses_a_different_leg_or_case(leg: str, case: str) -> None:
    with pytest.raises(gate.UsageError, match="closed ordinary x86 B"):
        gate.leg_spec("image", "label", leg, ["tests"], public_input_case=case)


def test_wrong_leg_refuses_before_image_build_or_any_container(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        gate, "ensure_image", lambda *_args: pytest.fail("unexpected Docker side effect")
    )
    args = argparse.Namespace(
        command="pytest", leg="A", public_input_case=gate.GROK_PUBLIC_INPUT_CASE
    )
    with pytest.raises(gate.UsageError, match="closed ordinary x86 B"):
        gate._dispatch_single(args, "LABEL")


def test_duplicate_case_flags_cannot_be_normalised_before_dispatch() -> None:
    values = ["pytest", "--leg", "B", "--public-input-case", gate.GROK_PUBLIC_INPUT_CASE]
    with pytest.raises(SystemExit):
        gate._parser().parse_args([*values, "--public-input-case", gate.GROK_PUBLIC_INPUT_CASE])


def test_old_default_namespace_keeps_its_original_constructor_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gate, "ensure_image", lambda _: "image")
    seen: list[str] = []

    def single(job: str, spec: gate.ContainerSpec, label: str, timeout: int) -> int:
        del label, timeout
        assert "public-input" not in " ".join(spec.command)
        seen.append(job)
        return 0

    monkeypatch.setattr(gate, "_single", single)
    args = argparse.Namespace(command="pytest", leg="B", rest=["tests/unit"])
    assert gate._dispatch_single(args, "LABEL") == 0
    assert seen == ["pytest-B"]


def test_capture_copies_only_the_fixed_canonical_cohort_and_retires_owned_snapshots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stage, origin = _stage(tmp_path, monkeypatch)
    before = {path.name: path.read_bytes() for path in origin.iterdir()}
    stage.prepare()
    assert {path.name: path.read_bytes() for path in stage.path.iterdir()} == before
    assert all(path.stat().st_mode & 0o777 == 0o444 for path in stage.path.iterdir())
    assert stage.path.stat().st_mode & 0o777 == 0o555
    stage.recheck_originals()
    stage.retire()
    assert not stage.path.exists()
    assert json.loads(stage.record_path.read_text(encoding="utf-8"))["retired"] is True
    assert {path.name: path.read_bytes() for path in origin.iterdir()} == before


def test_bad_original_content_refuses_before_it_can_be_mounted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stage, origin = _stage(tmp_path, monkeypatch)
    (origin / gate.GROK_PUBLIC_INPUT_ROWS[0][0]).write_bytes(b"wrong public content")
    with pytest.raises(gate.InfraError, match="fixed public input content"):
        stage.prepare()
    stage.retire()
    assert not stage.path.exists()
    assert (origin / gate.GROK_PUBLIC_INPUT_ROWS[0][0]).read_bytes() == b"wrong public content"


def test_capture_accepts_its_own_post_close_timestamp_update(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows guarantees writing-handle timestamps only after close; inode binding remains."""
    stage, _ = _stage(tmp_path, monkeypatch)
    writing_handles = _delay_snapshot_handle_times(stage, monkeypatch)
    stage.prepare()
    assert len(writing_handles) == 3
    for name, identity in stage.files.items():
        actual = (stage.path / name).stat()
        assert identity == (
            actual.st_dev,
            actual.st_ino,
            actual.st_mode,
            actual.st_nlink,
            actual.st_size,
            actual.st_mtime_ns,
            actual.st_ctime_ns,
        )
    stage.retire()
    assert stage.record["retired"] is True
    assert not stage.path.exists()


def test_origin_change_is_visible_and_cleanup_never_deletes_the_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stage, origin = _stage(tmp_path, monkeypatch)
    stage.prepare()
    target = origin / gate.GROK_PUBLIC_INPUT_ROWS[0][0]
    target.write_bytes(b"later original bytes")
    with pytest.raises(gate.InfraError, match="origin changed"):
        stage.recheck_originals()
    stage.retire()
    assert target.read_bytes() == b"later original bytes"


def test_failed_snapshot_fsync_still_owns_and_retires_only_its_partial_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stage, origin = _stage(tmp_path, monkeypatch)
    _delay_snapshot_handle_times(stage, monkeypatch)
    primary = OSError("synthetic fsync failure")

    def fail_sync(_: int) -> None:
        raise primary

    monkeypatch.setattr(os, "fsync", fail_sync)
    with pytest.raises(OSError, match="fsync failure") as raised:
        stage.prepare()
    assert raised.value is primary
    assert stage.path.is_dir()
    stage.retire()
    assert not stage.path.exists()
    assert len(list(origin.iterdir())) == 3


class _FailingSnapshotWriter:
    def __init__(self, stream: IO[bytes], failure: str, primary: OSError) -> None:
        self.stream, self.failure, self.primary = stream, failure, primary

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        del kind, error, traceback
        was_closed = self.stream.closed
        self.stream.close()
        if not was_closed and self.failure == "close":
            raise self.primary

    @property
    def closed(self) -> bool:
        return self.stream.closed

    def write(self, data: bytes) -> int:
        return self.stream.write(data[:7] if self.failure == "short-write" else data)

    def flush(self) -> None:
        self.stream.flush()

    def fileno(self) -> int:
        return self.stream.fileno()


@pytest.mark.parametrize("failure", ["short-write", "close"])
def test_snapshot_write_or_close_failure_preserves_primary_and_retires_after_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    stage, origin = _stage(tmp_path, monkeypatch)
    original_open = Path.open
    primary = OSError("synthetic snapshot close failure")
    handles = _delay_snapshot_handle_times(stage, monkeypatch)
    originals = {path.name: path.read_bytes() for path in origin.iterdir()}

    def controlled_open(
        path: Path,
        mode: str = "r",
        buffering: int = -1,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> IO[str] | IO[bytes] | _FailingSnapshotWriter:
        if path.parent == stage.path and mode == "xb":
            return _FailingSnapshotWriter(original_open(path, "xb"), failure, primary)
        return original_open(path, mode, buffering, encoding, errors, newline)

    monkeypatch.setattr(Path, "open", controlled_open)
    with pytest.raises((OSError, gate.InfraError)) as raised:
        stage.prepare()
    if failure == "close":
        assert raised.value is primary
    else:
        assert isinstance(raised.value, gate.InfraError)
        assert str(raised.value) == "public input snapshot write incomplete"
    assert len(handles) == 1
    stage.retire()
    assert stage.record["retired"] is True
    assert not stage.path.exists()
    assert {path.name: path.read_bytes() for path in origin.iterdir()} == originals


def test_snapshot_primary_and_post_close_binding_error_both_remain_visible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stage, _ = _stage(tmp_path, monkeypatch)
    original_identity = gate._public_input_identity
    primary = OSError("synthetic snapshot fsync failure")

    def fail_sync(_: int) -> None:
        raise primary

    def replaced_identity(path: Path) -> tuple[int, ...]:
        identity = original_identity(path)
        if path.parent == stage.path:
            return (identity[0], identity[1] + 1, *identity[2:])
        return identity

    monkeypatch.setattr(os, "fsync", fail_sync)
    monkeypatch.setattr(gate, "_public_input_identity", replaced_identity)
    with pytest.raises(BaseExceptionGroup) as raised:
        stage.prepare()
    assert raised.value.exceptions[0] is primary
    binding = raised.value.exceptions[1]
    assert isinstance(binding, gate.InfraError)
    assert str(binding) == "public input snapshot identity changed after close"
    with pytest.raises(gate.InfraError, match="ownership changed"):
        stage.retire()
    assert stage.path.is_dir()
    assert stage.record["retired"] is False
    monkeypatch.setattr(gate, "_public_input_identity", original_identity)
    stage.retire()


def test_symbolic_original_is_refused_before_any_content_reader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stage, origin = _stage(tmp_path, monkeypatch)
    target = origin / gate.GROK_PUBLIC_INPUT_ROWS[0][0]
    target.unlink()
    target.symlink_to(origin / gate.GROK_PUBLIC_INPUT_ROWS[1][0])
    monkeypatch.setattr(
        gate, "_role_host_artifact", lambda *_args: pytest.fail("unexpected content read")
    )
    with pytest.raises(gate.InfraError, match="snapshot type refused"):
        stage.prepare()
    stage.retire()
    assert target.is_symlink()


def test_unexpected_stage_member_prevents_cleanup_of_the_whole_cohort(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stage, _ = _stage(tmp_path, monkeypatch)
    stage.prepare()
    stage.path.chmod(0o700)
    foreign = stage.path / "foreign.data"
    foreign.write_bytes(b"foreign")
    with pytest.raises(gate.InfraError, match="ownership changed"):
        stage.retire()
    assert foreign.read_bytes() == b"foreign"
    assert all((stage.path / row[0]).is_file() for row in gate.GROK_PUBLIC_INPUT_ROWS)
    assert json.loads(stage.record_path.read_text(encoding="utf-8"))["retired"] is False
    foreign.unlink()
    stage.retire()


def test_unknown_container_terminality_preserves_input_ownership_and_debt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stage, _ = _stage(tmp_path, monkeypatch)
    stage.prepare()
    stage.started = True
    with pytest.raises(gate.InfraError, match="terminality unproven"):
        stage.retire()
    assert stage.path.is_dir()
    record = json.loads(stage.record_path.read_text(encoding="utf-8"))
    assert record["retired"] is False
    assert "terminality" in record["cleanup_error"]
    # Only this synthetic fake has no process; permit its explicit test teardown.
    stage.terminal = True
    stage.retire()


@pytest.mark.parametrize(
    ("code", "output"), [(1, ""), (0, "trader-linux-0\n"), (0, "unexpected\n")]
)
def test_container_removal_uses_only_exact_name_query_and_preserves_any_debt(
    monkeypatch: pytest.MonkeyPatch, code: int, output: str
) -> None:
    seen: list[list[str]] = []

    def query(command: list[str]) -> subprocess.CompletedProcess[str]:
        seen.append(command)
        return subprocess.CompletedProcess(command, code, output, "")

    monkeypatch.setattr(gate, "_docker", query)
    name = gate._slot_name(0)
    record: dict[str, object] = {"container_removed": False}
    with pytest.raises(gate.InfraError, match="removal unproven"):
        gate._grok_public_container_removed(
            gate.ContainerOutcome(name, 0, Path("unused"), {}), record
        )
    assert record["container_removed"] is False
    assert seen == [
        [
            "docker",
            "container",
            "ls",
            "--all",
            "--no-trunc",
            "--filter",
            f"name=^/?{re.escape(name)}$",
            "--format",
            "{{.Names}}",
        ]
    ]
    assert all(
        "inspect" not in command and "rm" not in command and "kill" not in command
        for command in seen
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("decoder_version", 0),
        ("decoder_version", True),
        ("decoded_bytes", 1),
        ("input_consumed", 48_838_259),
        ("decoder_finished", False),
        ("decoded_sha256", "0" * 64),
        ("installed", True),
        ("executed", True),
        ("installable", 0),
        ("signature_verified", True),
    ],
)
def test_missing_or_inexact_data_facts_never_become_acceptance(field: str, value: object) -> None:
    facts = _facts()
    assert gate._grok_public_facts_valid(facts)
    facts[field] = value
    assert not gate._grok_public_facts_valid(facts)
    del facts[field]
    assert not gate._grok_public_facts_valid(facts)


def test_the_data_step_keeps_the_original_decoder_cleanup_cause_visible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    primary = ValueError("primary decoder refusal")
    primary.add_note("Grok Brotli decoder cleanup failed")

    def fail(_: Path) -> dict[str, object]:
        raise primary

    monkeypatch.setattr(gate, "_grok_public_decode", fail)
    run = gate._InnerRun()
    with pytest.raises(ValueError, match="primary decoder refusal") as seen:
        run.grok_public_data()
    assert seen.value is primary
    assert "grok-public-data" not in run.steps


@pytest.mark.parametrize("missing", [None, "grok-public-data", "pytest-B"])
def test_the_original_single_lifetime_requires_data_and_pytest_then_cleans(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: str | None
) -> None:
    stage, origin = _stage(tmp_path, monkeypatch)
    run = stage.path.parent
    monkeypatch.setattr(gate, "new_run_directory", lambda _: run)

    def run_fake(
        spec: gate.ContainerSpec, log: Path, timeout_s: int, *, echo: bool = False
    ) -> gate.ContainerOutcome:
        del timeout_s, echo
        mount = spec.mounts[-1]
        assert mount.target == gate.GROK_PUBLIC_INPUT_MOUNT
        assert mount.readonly
        assert Path(mount.source) == run / "public-inputs"
        assert {path.name for path in Path(mount.source).iterdir()} == {
            row[0] for row in gate.GROK_PUBLIC_INPUT_ROWS
        }
        steps = {
            "grok-public-data": {"exit": 0, "facts": _facts()},
            "pytest-B": {
                "exit": 0,
                "report": {
                    "exit_status": 0,
                    "outcomes": {"passed": 1},
                    "failures": [],
                    "skips": {},
                },
            },
        }
        if missing is not None:
            del steps[missing]
        return gate.ContainerOutcome(gate._slot_name(0), 0, log, {"steps": steps})

    monkeypatch.setattr(gate, "run_container", run_fake)
    monkeypatch.setattr(gate, "_docker", lambda _: subprocess.CompletedProcess([], 0, "", ""))
    spec = gate.leg_spec(
        "image", "label", "B", ["tests/unit"], public_input_case=gate.GROK_PUBLIC_INPUT_CASE
    )
    code = gate._single("pytest-B", spec, "label", 1, public_input_case=gate.GROK_PUBLIC_INPUT_CASE)
    assert code == (gate.EXIT_GREEN if missing is None else gate.EXIT_RED)
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    assert summary["public_inputs"]["retired"] is True
    assert not (run / "public-inputs").exists()
    assert len(list(origin.iterdir())) == 3
