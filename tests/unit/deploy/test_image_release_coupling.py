# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""P6-S1: IMAGE release selection, Core declaration, watchdog delivery, wrapper coupling.

Real temporary files and the real frozen kernel directory checks; the receiver's own
synthetic install produces the records. Creating ``current`` here only simulates the
L10 activation flip, which stays HELD in the product. No PID1 environment, service,
probe interpreter, account or key is used; native UID/caps remain image-check work.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Literal, cast

import pytest
from deploy.router import release_manifest as rm
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from deploy.router import trader_release as release
from tests.unit.deploy.test_bundle import bundle
from tests.unit.deploy.test_release_tool import UnitBroker, UnitCommands, UnitFacts

if TYPE_CHECKING:
    from collections.abc import Iterator

K = cast("image.Kernel", kernel)
REFUSED = (image.ImageError, kernel.SupervisorError)
EPOCH_NS = 1_700_000_000 * 1_000_000_000


@pytest.fixture
def role_input_data(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Declared unit role input, not an IMAGE/native role ownership witness."""
    opened: list[object] = []
    closed: list[object] = []

    def live(role: str) -> SimpleNamespace:
        assert role == "vps"
        token = object()
        opened.append(token)
        return SimpleNamespace(close=lambda: closed.append(token))

    def require(k: object, role: str) -> None:
        assert k is K
        assert role == "vps"

    monkeypatch.setattr(image, "_role_live", live)
    monkeypatch.setattr(image, "_require_live_role", require)
    yield
    assert closed == opened  # Only the simulated metadata lease, no native cleanup claim.


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A receiver-INSTALLED release under a private releases root, test uid as deploy."""
    path = tmp_path.resolve() / "releases"
    path.mkdir(mode=0o750)
    root = release.Directory(path, os.getuid(), os.getgid())
    try:
        result = release.Receiver(root, UnitCommands(), UnitFacts(), UnitBroker()).install(bundle())
    finally:
        root.close()
    assert result["state"] == "INSTALLED"
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "RELEASES", path)
    monkeypatch.setattr(image, "DEPLOY_UID", os.getuid())
    monkeypatch.setattr(image, "CORESOCK_GID", os.getgid())
    return path / cast("str", result["version"])


def _activate(installed: Path, target: str | None = None) -> None:
    """Simulate L10's symlink flip only; the product activation verb stays HELD."""
    (installed.parent / image.CURRENT).symlink_to(installed.name if target is None else target)


def _rewrite(path: Path, change: dict[str, object]) -> None:
    value = json.loads(path.read_bytes())
    value.update(change)
    path.chmod(0o600)
    path.write_bytes(json.dumps(value).encode())
    path.chmod(0o640)


def test_absent_current_is_held_before_any_record_read(installed: Path) -> None:
    def forbidden(_path: Path, _uid: int) -> None:
        raise AssertionError("HELD must not open release records")

    fake = cast("image.Kernel", type("K", (), {"SafeDirectory": staticmethod(forbidden)}))
    assert not image.release_declared()
    assert image.active_release(fake) is None
    assert installed.is_dir()


def test_selects_the_receivers_installed_records_and_build_time(installed: Path) -> None:
    _activate(installed)
    selected = image.active_release(K)
    assert selected == image.ActiveRelease(
        installed,
        rm.parse_manifest((installed / rm.MANIFEST_NAME).read_bytes()).spec.source_date_epoch
        * image.NS,
    )
    assert selected is not None
    assert selected.path.parent == installed.parent
    assert not selected.path.is_symlink()


@pytest.mark.parametrize(
    "fault",
    [
        "staged",
        "check-refused",
        "reason-only",
        "receipt-extra",
        "receipt-bool-v",
        "receipt-version",
        "manifest-digest",
        "manifest-format",
        "manifest-epoch",
        "receipt-mode",
        "receipt-absent",
        "release-group-writable",
        "release-group",
        "interpreter-link",
        "interpreter-mode",
        "current-absolute",
        "current-traversal",
        "current-directory",
        "current-dangling",
    ],
)
def test_inconsistent_or_unsafe_activation_is_refused(  # noqa: C901, PLR0912 -- One fault per case.
    installed: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    receipt, manifest = installed / image.RECEIPT, installed / image.MANIFEST
    python = installed / "venv/bin/python"
    if fault == "staged":
        _rewrite(receipt, {"state": "STAGED", "reason": "FACTS_UNKNOWN"})
    elif fault == "check-refused":
        _rewrite(receipt, {"state": "STAGED", "reason": "CHECK_REFUSED"})
    elif fault == "reason-only":
        _rewrite(receipt, {"reason": "BROKER_UNKNOWN"})
    elif fault == "receipt-extra":
        _rewrite(receipt, {"active": True})
    elif fault == "receipt-bool-v":
        _rewrite(receipt, {"v": True})
    elif fault == "receipt-version":
        _rewrite(receipt, {"version": installed.name + ".1"})
    elif fault == "manifest-digest":
        _rewrite(manifest, {})
    elif fault in {"manifest-format", "manifest-epoch"}:
        change: dict[str, object] = (
            {"format": 2} if fault == "manifest-format" else {"source_date_epoch": 1}
        )
        _rewrite(manifest, change)
        _rewrite(receipt, {"manifest_sha256": rm.digest(manifest.read_bytes())})
    elif fault == "receipt-mode":
        receipt.chmod(0o644)
    elif fault == "receipt-absent":
        receipt.unlink()
    elif fault == "release-group-writable":
        installed.chmod(0o770)
    elif fault == "release-group":
        monkeypatch.setattr(image, "CORESOCK_GID", os.getgid() + 1)
    elif fault == "interpreter-link":
        python.unlink()
        python.symlink_to("/usr/local/bin/python3")
    elif fault == "interpreter-mode":
        python.chmod(0o775)
    if fault == "current-absolute":
        _activate(installed, str(installed))
    elif fault == "current-traversal":
        _activate(installed, "../" + installed.name)
    elif fault == "current-directory":
        (installed.parent / image.CURRENT).mkdir(mode=0o755)
    elif fault == "current-dangling":
        _activate(installed, installed.name + "0")
    else:
        _activate(installed)
    with pytest.raises((*REFUSED, OSError)):
        image.active_release(K)


def test_watchdog_poll_runs_the_fixed_registry_probe_as_core_without_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[tuple[str, ...], dict[str, object]]] = []

    def run(argv: tuple[str, ...], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, b"5\n", b"never-read")

    monkeypatch.setattr(subprocess, "run", run)
    selected = image.ActiveRelease(tmp_path, EPOCH_NS)
    assert image.watchdog_poll(K, selected) == 5
    [(argv, kwargs)] = calls
    assert argv[:3] == ("/usr/bin/setpriv", "--reuid=1001", "--regid=1001")
    # Core's coresock group, as core_service: the receiver's release dirs are deploy:1004 0750.
    for option in ("--groups=1004", "--no-new-privs", "--bounding-set=-all", "--inh-caps=-all"):
        assert option in argv
    assert "--clear-groups" not in argv
    assert argv[3] == "--groups=1004"
    core = kernel.core_service(tmp_path, image.BOOTSTRAP, (image.CORESOCK_GID,)).command()
    assert argv[: argv.index("--")] == core[: core.index("--")]
    assert argv[-6:] == (
        str(tmp_path / "venv/bin/python"),
        "-I",
        "-B",
        "-c",
        image._HEARTBEAT_PROBE,
        "/etc/trader/bootstrap.toml",
    )
    assert "RUNTIME_HEARTBEAT_INTERVAL_S" in image._HEARTBEAT_PROBE
    assert "load_settings(Path(sys.argv[1]), ())" in image._HEARTBEAT_PROBE
    assert kwargs["cwd"] == tmp_path
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert kwargs["check"] is False
    assert kwargs["timeout"] == image.PROBE_SECONDS
    environment = cast("dict[str, str]", kwargs["env"])
    assert environment == kernel.ServiceSpec("core", ("/x",), tmp_path).environment()
    assert not any(name.startswith("TRADER_VAULT_KEY") for name in environment)
    assert "close_fds" not in kwargs  # subprocess default True: no key FD3 reaches the probe.


@pytest.mark.parametrize(
    ("returncode", "stdout", "expected"),
    [
        (0, b"1\n", 1),
        (0, b"30\n", 30),
        (0, b"31\n", None),
        (0, b"60\n", None),
        (0, b"0\n", None),
        (0, b"5", None),
        (0, b"5\n5\n", None),
        (0, b"-5\n", None),
        (0, b"five\n", None),
        (0, b"", None),
        (1, b"5\n", None),
    ],
)
def test_watchdog_delivery_is_bounded_and_fails_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    returncode: int,
    stdout: bytes,
    expected: int | None,
) -> None:
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda argv, **_kwargs: subprocess.CompletedProcess(argv, returncode, stdout, b""),
    )
    selected = image.ActiveRelease(tmp_path, EPOCH_NS)
    if expected is None:
        with pytest.raises(image.ImageError, match="watchdog"):
            image.watchdog_poll(K, selected)
    else:
        assert image.watchdog_poll(K, selected) == expected


@pytest.mark.parametrize("strict", [False, True])
def test_release_declares_ssh_first_then_actual_l8_core_entry(
    installed: Path, monkeypatch: pytest.MonkeyPatch, strict: bool
) -> None:
    assert image.release_services(K, strict_modes_no=strict) is None
    _activate(installed)
    monkeypatch.setattr(
        image, "watchdog_poll", lambda _k, chosen: 5 if chosen.path == installed else 0
    )
    declared = image.release_services(K, strict_modes_no=strict)
    assert declared is not None
    sshd, core = declared.specs
    assert sshd == kernel.ServiceSpec("sshd", image._ssh_argv(strict_modes_no=strict), Path("/"))
    # The fixture binds coresock to the test gid; the image uses 1004 for both roles.
    assert core == kernel.core_service(
        installed, Path("/etc/trader/bootstrap.toml"), (os.getgid(),)
    )
    assert core.argv[1:] == (
        "-I",
        "-B",
        "-m",
        "trader.sys.service",
        "--bootstrap",
        "/etc/trader/bootstrap.toml",
        "--vault-key-fd",
        "3",
    )
    assert [spec.name for spec in declared.specs] == ["sshd", "core"]  # Portal never declared.
    assert declared.watchdog_poll_s == 5
    manifest = rm.parse_manifest((installed / rm.MANIFEST_NAME).read_bytes())
    assert declared.built_utc_ns == manifest.spec.source_date_epoch * image.NS


class Recorder:
    def __init__(self) -> None:
        self.calls: list[tuple[object, ...]] = []


@pytest.mark.parametrize("outcome", ["absent", "refused", "declared"])
@pytest.mark.usefixtures("role_input_data")
def test_serve_keeps_ssh_and_names_the_held_state(
    monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    recorder = Recorder()
    declared = image.Services((), EPOCH_NS, 5)

    def release_services(_k: object, *, strict_modes_no: bool) -> image.Services | None:
        assert strict_modes_no is True
        if outcome == "refused":
            raise image.ImageError("IMAGE release receipt refused")
        return declared if outcome == "declared" else None

    def run_services(
        _k: object,
        declarations: object,
        *,
        strict_modes_no: bool,
        held: str = image._HELD,
        release_channel: bool = False,
    ) -> None:
        recorder.calls.append((declarations, strict_modes_no, held, release_channel))

    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "load_kernel", lambda: K)
    monkeypatch.setattr(image, "release_services", release_services)
    monkeypatch.setattr(image, "run_services", run_services)
    assert image.main(("--serve", "--strict-modes-no")) == 0
    expected = {
        "absent": (None, True, "HELD_RELEASE_DECLARATION_UNAVAILABLE", True),
        "refused": (None, True, "HELD_RELEASE_DECLARATION_REFUSED", True),
        "declared": (declared, True, "HELD_RELEASE_DECLARATION_UNAVAILABLE", True),
    }[outcome]
    assert recorder.calls == [expected]


@pytest.mark.parametrize(
    "error",
    [
        OSError("synthetic"),
        kernel.SupervisorError("synthetic"),
        subprocess.TimeoutExpired(("probe",), 60),
        RecursionError("synthetic"),
        MemoryError(),
        RuntimeError("synthetic"),
    ],
    ids=["os", "supervisor", "timeout", "recursion", "memory", "runtime"],
)
@pytest.mark.usefixtures("role_input_data")
def test_any_release_refusal_keeps_ssh_and_names_the_refused_state(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], error: Exception
) -> None:
    calls: list[tuple[object, bool, str, bool]] = []

    def release_services(_k: object, *, strict_modes_no: bool) -> image.Services | None:
        assert strict_modes_no is False
        raise error

    def run_services(
        _k: object,
        declarations: object,
        *,
        strict_modes_no: bool,
        held: str = image._HELD,
        release_channel: bool = False,
    ) -> None:
        calls.append((declarations, strict_modes_no, held, release_channel))

    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "load_kernel", lambda: K)
    monkeypatch.setattr(image, "release_services", release_services)
    monkeypatch.setattr(image, "run_services", run_services)
    assert image.main(("--serve",)) == 0
    assert calls == [(None, False, "HELD_RELEASE_DECLARATION_REFUSED", True)]
    assert capsys.readouterr().err == ""


@pytest.mark.usefixtures("role_input_data")
def test_deeply_nested_receipt_is_a_closed_refusal_and_ssh_still_serves(
    installed: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    receipt = installed / image.RECEIPT
    nested = b"[" * 60000
    assert len(nested) < image.MAX_META
    receipt.chmod(0o600)
    receipt.write_bytes(nested)
    receipt.chmod(image.RELEASE_FILE_MODE)
    _activate(installed)
    with pytest.raises(image.ImageError, match="metadata refused"):
        image.active_release(K)
    calls: list[tuple[object, bool, str, bool]] = []

    def run_services(
        _k: object,
        declarations: object,
        *,
        strict_modes_no: bool,
        held: str = image._HELD,
        release_channel: bool = False,
    ) -> None:
        calls.append((declarations, strict_modes_no, held, release_channel))

    monkeypatch.setattr(image, "load_kernel", lambda: K)
    monkeypatch.setattr(image, "run_services", run_services)
    assert image.main(("--serve", "--strict-modes-no")) == 0
    assert calls == [(None, True, "HELD_RELEASE_DECLARATION_REFUSED", True)]


def test_metadata_parser_turns_deep_nesting_into_a_closed_refusal() -> None:
    with pytest.raises(RecursionError):  # The path under test: the parser itself recurses out.
        json.loads(b"[" * 70000)
    for data in (b"[" * 70000, b'{"a":' * 70000):
        with pytest.raises(image.ImageError, match="metadata refused") as caught:
            image._object(data)
        assert caught.value.__cause__ is None
        assert caught.value.__suppress_context__


def test_run_services_rejects_an_unknown_held_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(image, "require_root", lambda: None)

    def forbidden(_fd: int) -> None:
        raise AssertionError("key must not be taken for a refused held state")

    fake = cast("image.Kernel", type("K", (), {"take_root_key": staticmethod(forbidden)}))
    with pytest.raises(image.ImageError, match="held state"):
        image.run_services(fake, None, strict_modes_no=False, held="READY")


@pytest.mark.parametrize(("mode", "kind"), [("--wrapper-vault", "vault"), ("--wrapper-ctl", "ctl")])
@pytest.mark.usefixtures("role_input_data")
def test_wrapper_executes_only_the_selected_release(
    installed: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    mode: str,
    kind: Literal["vault", "ctl"],
) -> None:
    executed: list[tuple[object, ...]] = []
    monkeypatch.setattr(image, "load_kernel", lambda: K)
    monkeypatch.setattr(
        image,
        "execute_wrapper",
        lambda k, chosen, path, words: executed.append((k, chosen, path, tuple(words))),
    )
    _activate(installed)
    # The fake exec returns; a real exec never does, so returning is a closed refusal.
    assert image.main((mode, "status")) == 78
    assert executed == [(K, kind, installed, ("status",))]
    assert capsys.readouterr().err == "IMAGE operation refused\n"


@pytest.mark.parametrize("mode", ["--wrapper-vault", "--wrapper-ctl"])
def test_wrapper_refuses_an_inconsistent_release_before_credentials(
    installed: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    mode: str,
) -> None:
    def forbidden(*_args: object) -> None:
        raise AssertionError("refused release must not read credentials or exec")

    monkeypatch.setattr(image, "load_kernel", lambda: K)
    monkeypatch.setattr(image, "execute_wrapper", forbidden)
    monkeypatch.setattr(image, "read_pid1_payload", forbidden)
    _rewrite(installed / image.RECEIPT, {"state": "STAGED", "reason": "FACTS_UNKNOWN"})
    _activate(installed)
    assert image.main((mode, "synthetic-untrusted-word")) == 78
    error = capsys.readouterr().err
    assert error == "IMAGE operation refused\n"
    assert "synthetic-untrusted-word" not in error


def test_liveness_is_independent_of_a_declared_core_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Directory:
        def read(self, name: str, _limit: int) -> bytes:
            if name == "supervisor.pid":
                return b'{"pid":20,"start_ticks":100}'
            return json.dumps(
                {
                    "ts_mono_ns": 50_000_000_000,
                    "stopping": False,
                    "services": {
                        "sshd": {"pid": 21, "state": "RUNNING"},
                        "core": {"pid": None, "state": "CRASH_LOOP"},
                    },
                }
            ).encode()

        def close(self) -> None:
            return None

    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "_proc", lambda pid: ("S", 1 if pid == 20 else 20, 100))
    monkeypatch.setattr(os, "kill", lambda _pid, _number: None)
    fake = type(
        "K",
        (),
        {
            "SafeDirectory": staticmethod(lambda _path, _uid: Directory()),
            "NativeClock": type("C", (), {"mono_ns": staticmethod(lambda: 60_000_000_000)}),
        },
    )
    # Health stays liveness only: a crash-looping Core never fails the container check.
    assert image.liveness(cast("image.Kernel", fake)) == (20, 21)


def test_root_observe_projects_complete_schema_pair_through_original_artifact_path(
    installed: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Real candidate IO with declared metadata DATA, never a native Root witness."""
    digest = rm.digest((installed / "bundle.tar").read_bytes())
    image_data: dict[str, object] = {
        "image": "0.2.1",
        "target": {"python": "cp314", "platform": "manylinux_2_41_aarch64"},
        "python_sha256": "a" * 64,
    }
    monkeypatch.setattr(image, "_release_image_identity", lambda: image_data)
    monkeypatch.setattr(image, "_release_live", lambda _kernel: False)
    monkeypatch.setattr(
        image,
        "_release_metadata",
        lambda _kernel: (False, (("core.db", 4), ("market.db", 5))),
        raising=False,
    )
    assert image._release_job(K, ("observe", installed.name, digest, "b" * 32)) == 0
    observed = json.loads(capsys.readouterr().out)
    assert observed == {
        "bundle_sha256": digest,
        **image_data,
        "live_authorized": False,
        "schemas": {"core.db": 4, "market.db": 5},
        "reason": "NATIVE_FACTS_OBSERVED",
    }


def test_actual_release_declaration_includes_original_portal_module_after_core(
    installed: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real receiver artifacts and Kernel declarations; no listener or native role claim."""
    _activate(installed)
    monkeypatch.setattr(image, "watchdog_poll", lambda _k, _chosen: 5)
    declared = image.release_services(K, strict_modes_no=False)
    assert declared is not None
    assert tuple(spec.name for spec in declared.specs) == ("sshd", "core", "portal")
    portal = declared.specs[2]
    assert portal.argv == (
        str(installed / "venv/bin/python"),
        "-I",
        "-B",
        "-m",
        "trader_dash",
        "--bootstrap",
        "/etc/trader/bootstrap.toml",
    )
    assert portal.cwd == installed
    assert portal.supplementary_groups == (os.getgid(),)
