# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""Policy DATA controls and separately requested native Root filesystem witnesses.

No facade in this module proves a real approved installation, clock domain,
provider registration or mount topology. The explicit native entry point proves
only actual Root file ownership, atomic retirement and directory-flock behavior
inside a throwaway native x86 Docker container. No real CLI or credential is used.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import secrets
import shutil
import stat
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_spawn_helper as helper
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image

if TYPE_CHECKING:
    from collections.abc import Iterator

PIN = "a" * 64
BODY_ROOT = Path("/run/trader-brain-installed")
POLICY = BODY_ROOT / "account-operation-policy.json"
BOOT = "11111111-1111-1111-1111-111111111111"


def encoded(value: object) -> bytes:
    """Independent wire canonicalizer for declared non-authoritative test DATA."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def profile() -> SimpleNamespace:
    logout = {"argv": ("auth", "logout"), "capture_sha256": "1" * 64}
    verifier = {
        "parser_id": "CLAUDE_AUTH_STATUS_JSON_V1",
        "status_argv": ("auth", "status"),
        "stream": "STDOUT",
        "signed_out_wait_status": 256,
        "capture_sha256": "2" * 64,
        "parser_source_sha256": "3" * 64,
    }
    return SimpleNamespace(
        provider="claude_cli",
        version="1.0.0-data",
        timeout_ms=30000,
        purposes=("LOGOUT", "REMOVE"),
        logout=logout,
        verifier=verifier,
        logout_sha256=hashlib.sha256(encoded(logout)).hexdigest(),
        verifier_sha256=hashlib.sha256(encoded(verifier)).hexdigest(),
    )


def projection() -> dict[str, object]:
    return {
        "format": "brain.installation.v1",
        "boot_id": BOOT,
        "time_namespace": "kernel-global",
        "published_mono_ns": 200,
        "observation_max_age_ms": 60000,
        "release": {
            "sv": "1.0.0-data",
            "seq": 1,
            "bundle_sha256": "b" * 64,
            "table_sha256": "c" * 64,
            "receipt_sha256": "d" * 64,
        },
        "observations": [
            {
                "provider_id": "claude_cli",
                "runner_uid": 1131,
                "cli_uid": 1101,
                "cli_version": "1.0.0-data",
                "tree_pin_sha256": PIN,
                "tree_sha256": PIN,
                "measured_mono_ns": 150,
            }
        ],
    }


class PolicyData:
    """Pure registration DATA facade, explicitly not an approved RootPolicy."""

    def __init__(self, registration: SimpleNamespace | None, pin: str = PIN) -> None:
        self.registration, self.pin = registration, pin

    def account_operation_profile(
        self, _provider: str
    ) -> image.AccountOperationRegistration | None:
        return cast("image.AccountOperationRegistration | None", self.registration)

    def account_operation_approved_tree_pin(self, _provider: str) -> str:
        return self.pin


def owner_data(patch: pytest.MonkeyPatch, policy: PolicyData) -> image.BrainInstallationOwner:
    """Unsafe construction is test DATA ONLY; never returned as native authority."""
    owner = object.__new__(image.BrainInstallationOwner)
    owner._kernel = cast("image.Kernel", kernel)
    owner._release = image.BrainRelease(
        Path("/fixture-DATA/1.0.0-data"), "1.0.0-data", 1, "b" * 64, "c" * 64
    )
    module = SimpleNamespace(
        RootPolicy=SimpleNamespace(from_paths=lambda _release: policy), helper=helper
    )
    patch.setattr(image, "_image_module", lambda *_args: module)
    patch.setattr(owner, "_common", lambda _generation: None)
    return owner


def test_policy_rows_bind_approved_values_to_observation_and_stable_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = projection()
    registration = profile()
    owner = owner_data(monkeypatch, PolicyData(registration))
    first = owner._account_operation_policy_body(encoded(data))
    data["published_mono_ns"] = 900
    observations = cast("list[dict[str, object]]", data["observations"])
    observations[0]["measured_mono_ns"] = 800
    assert owner._account_operation_policy_body(encoded(data)) == first
    row = cast("list[dict[str, object]]", first["providers"])[0]
    assert row["tree_pin_sha256"] == row["tree_sha256"] == PIN
    assert row["runner_uid"] == 1131
    assert row["cli_uid"] == 1101
    assert row["account_operation_timeout_ms"] == 30000
    assert row["logout_registration_sha256"] == registration.logout_sha256
    assert row["verifier_registration_sha256"] == registration.verifier_sha256
    registration.timeout_ms = 30001
    assert owner._account_operation_policy_body(encoded(data)) != first


def test_missing_or_version_inapplicable_registration_holds_only_operation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = projection()
    owner = owner_data(monkeypatch, PolicyData(None))
    assert owner._account_operation_policy_body(encoded(data))["providers"] == []
    registration = profile()
    registration.version = "other-approved-version"
    owner = owner_data(monkeypatch, PolicyData(registration))
    assert owner._account_operation_policy_body(encoded(data))["providers"] == []
    assert cast("list[object]", data["observations"])


@pytest.mark.parametrize(
    ("field_name", "changed"),
    [
        ("runner_uid", 1132),
        ("cli_uid", 1102),
        ("tree_pin_sha256", "e" * 64),
        ("tree_sha256", "e" * 64),
    ],
)
def test_foreign_observation_never_becomes_approved_policy(
    monkeypatch: pytest.MonkeyPatch, field_name: str, changed: object
) -> None:
    data = projection()
    cast("list[dict[str, object]]", data["observations"])[0][field_name] = changed
    owner = owner_data(monkeypatch, PolicyData(profile()))
    with pytest.raises(image.ImageError):
        owner._account_operation_policy_body(encoded(data))


@pytest.mark.parametrize(
    ("field_name", "changed"),
    [
        ("timeout_ms", True),
        ("timeout_ms", 0),
        ("timeout_ms", 300001),
        ("purposes", ("OTHER",)),
        ("purposes", ("LOGOUT", "LOGOUT")),
        ("logout_sha256", "e" * 64),
        ("verifier_sha256", "e" * 64),
    ],
)
def test_malformed_registration_is_not_a_default_or_missing_capability(
    monkeypatch: pytest.MonkeyPatch, field_name: str, changed: object
) -> None:
    registration = profile()
    setattr(registration, field_name, changed)
    owner = owner_data(monkeypatch, PolicyData(registration))
    with pytest.raises(image.ImageError):
        owner._account_operation_policy_body(encoded(projection()))


@pytest.mark.parametrize("failure", [helper.HeldError, ValueError])
def test_actual_policy_error_class_is_a_fixed_closed_image_refusal(
    monkeypatch: pytest.MonkeyPatch, failure: type[Exception]
) -> None:
    owner = owner_data(monkeypatch, PolicyData(None))

    def refused(_release: Path) -> image.AccountOperationPolicy:
        raise failure("DECLARED_DATA_POLICY_REFUSAL")

    module = SimpleNamespace(RootPolicy=SimpleNamespace(from_paths=refused), helper=helper)
    monkeypatch.setattr(image, "_image_module", lambda *_args: module)
    with pytest.raises(image.ImageError, match="approved policy refused"):
        owner._account_operation_policy_body(encoded(projection()))


class CoordinatorData:
    """Only file/lock behavior below is native; installation and clock are DATA."""

    class InstallationHeldError(RuntimeError):
        pass

    def __init__(self, data: bytes, *, fail_after_commit: bool = False) -> None:
        self.data = data
        self.fail_after_commit = fail_after_commit
        self.reads = 0
        self.lock_observations: list[bool] = []
        self.lock_depth = 0

    def _boot_id(self) -> str:
        return BOOT

    def _time_namespace(self) -> str:
        return "kernel-global"

    @contextmanager
    def _publication_parent(self) -> Iterator[int]:
        descriptor = os.open(BODY_ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.lock_depth += 1
            try:
                yield descriptor
            finally:
                self.lock_depth -= 1
        finally:
            os.close(descriptor)

    def read_installed_projection(
        self, *_args: object, **_kwargs: object
    ) -> tuple[bytes, tuple[tuple[str, int], ...]]:
        self.reads += 1
        probe = os.open(BODY_ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            try:
                fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                locked = True
            else:
                locked = False
            self.lock_observations.append(locked)
        finally:
            os.close(probe)
        if self.fail_after_commit and self.reads == 2:
            raise self.InstallationHeldError("DATA_POSTCOMMIT_REFUSAL")
        return self.data, (("claude_cli", 150),)

    def verify_installed_projection_absence(self) -> None:
        with self._publication_parent() as descriptor, pytest.raises(FileNotFoundError):
            os.stat("providers.json", dir_fd=descriptor, follow_symlinks=False)


def native_owner(
    patch: pytest.MonkeyPatch, coordinator: CoordinatorData
) -> image.BrainInstallationOwner:
    owner = owner_data(patch, PolicyData(None))
    owner._coordinator = cast("image.InstallationCoordinator", coordinator)
    return owner


def _native_publish_controls(generation: kernel.HelperGeneration, data: bytes) -> list[str]:
    controls: list[str] = []
    with pytest.MonkeyPatch.context() as patch:
        coordinator = CoordinatorData(data)
        owner = native_owner(patch, coordinator)
        owner._publish_account_operation_policy(generation, data, 120, 200)
        info = POLICY.lstat()
        assert info.st_uid == info.st_gid == 0
        assert info.st_nlink == 1
        assert stat.S_IMODE(info.st_mode) == 0o444
        assert json.loads(POLICY.read_bytes())["policy"]["providers"] == []
        controls.append("publish-root444")
        assert coordinator.lock_observations == [True, True]
        controls.append("shared-directory-flock")
        POLICY.unlink()
    with pytest.MonkeyPatch.context() as patch:
        coordinator = CoordinatorData(data, fail_after_commit=True)
        owner = native_owner(patch, coordinator)
        with pytest.raises(CoordinatorData.InstallationHeldError):
            owner._publish_account_operation_policy(generation, data, 120, 200)
        assert not POLICY.exists()
        controls.append("postcommit-failure-retired")
    return controls


def _native_retire_controls(
    generation: kernel.HelperGeneration, data: bytes, retained: Path
) -> list[str]:
    controls: list[str] = []
    POLICY.write_bytes(b"previous-policy-DATA\n")
    POLICY.chmod(0o444)
    with pytest.MonkeyPatch.context() as patch:
        coordinator = CoordinatorData(data)
        owner = native_owner(patch, coordinator)
        owner.accept(generation, None, 120, b"brain-installed-empty-v1\n", 200)
        assert not POLICY.exists()
        controls.append("empty-installation-retired")
    POLICY.write_bytes(b"different-current-DATA\n")
    POLICY.chmod(0o444)
    with CoordinatorData(data)._publication_parent() as descriptor:
        assert not image._withdraw_account_operation_bytes(descriptor, b"other-attempt")
    assert POLICY.read_bytes() == b"different-current-DATA\n"
    controls.append("different-publication-preserved")
    POLICY.unlink()
    outside = retained / "outside-DATA"
    outside.write_bytes(b"unchanged-DATA\n")
    POLICY.symlink_to(outside)
    with CoordinatorData(data)._publication_parent() as descriptor, pytest.raises(image.ImageError):
        image._publish_account_operation_bytes(descriptor, b"policy-DATA\n")
    assert outside.read_bytes() == b"unchanged-DATA\n"
    assert POLICY.is_symlink()
    controls.append("foreign-leaf-refused")
    POLICY.unlink()
    return controls


def _native_accept_final_fence(generation: kernel.HelperGeneration, data: bytes) -> list[str]:
    with pytest.MonkeyPatch.context() as patch:
        coordinator = CoordinatorData(data)
        owner = native_owner(patch, coordinator)

        def final_fence(_generation: kernel.HelperGeneration) -> None:
            if POLICY.exists() and coordinator.lock_depth == 0:
                raise image.ImageError("DATA_FINAL_ACCEPT_COMMON_REFUSAL")

        patch.setattr(owner, "_common", final_fence)
        receipt = b"brain-installed-v1 " + hashlib.sha256(data).hexdigest().encode() + b"\n"
        with pytest.raises(kernel.SupervisorError):
            owner.accept(generation, None, 120, receipt, 200)
        assert not POLICY.exists()
    return ["accept-final-fence-retired"]


def native_filesystem_witness() -> dict[str, object]:
    if sys.platform != "linux" or os.geteuid() != 0 or os.getegid() != 0:
        raise RuntimeError("actual Linux Root required")
    if os.uname().machine != "x86_64" or not Path("/.dockerenv").is_file():
        raise RuntimeError("explicit native x86 throwaway Docker supplement required")
    if BODY_ROOT.exists() or BODY_ROOT.is_symlink():
        raise RuntimeError("refuse pre-existing target")
    retained = Path("/run") / ("trader-policy-projection-" + secrets.token_hex(16))
    retained.mkdir(mode=0o700)
    BODY_ROOT.mkdir(mode=0o755)
    BODY_ROOT.chmod(0o755)
    generation = cast("kernel.HelperGeneration", SimpleNamespace(ready_mono_ns=100))
    data = encoded(projection()) + b"\n"
    try:
        controls = _native_publish_controls(generation, data)
        controls.extend(_native_accept_final_fence(generation, data))
        controls.extend(_native_retire_controls(generation, data, retained))
    finally:
        assert BODY_ROOT.resolve() == Path("/run/trader-brain-installed")
        assert BODY_ROOT.lstat().st_uid == 0
        shutil.rmtree(BODY_ROOT)
    result: dict[str, object] = {
        "status": "ROOT_POLICY_PROJECTION_FS_ONLY_PASS",
        "controls": controls,
        "approval_or_installation_accepted": False,
        "clock_or_mount_topology_accepted": False,
        "retained_fixture": str(retained),
    }
    (retained / "result-DATA.json").write_bytes(encoded(result) + b"\n")
    return result


if __name__ == "__main__":
    if sys.argv[1:] != ["--root-native-policy-projection"]:
        raise SystemExit("explicit --root-native-policy-projection required")
    print(json.dumps(native_filesystem_witness(), sort_keys=True))  # noqa: T201 -- Explicit native receipt.
