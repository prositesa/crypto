"""CACHE fixed-layout adapter borrowed by the existing Graph Root case only.

No new case, timer, UID interface, shell runner or module-verification fence.
The actual existing RolePrefixes/install/retire APIs own the installed bootstrap.
The original Graph RoleChildren must retire ALL descendants before retire().
"""

from __future__ import annotations

# ruff: noqa: ANN401, SLF001 -- Original protected Root module/owner types are loaded by the official broker.
import hashlib
import json
import os
import stat
import sys
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

TIMER = 3
SBOX_UID = 1010
PORTAL_UID = 1002
SHA_WIDTH = 64
GENERATION_WIDTH = 32
FIXTURE_PREFIXES = (
    ("/run/trader-sbox", 1010, 1010, 0o755, 1010),
    ("/run/trader-attest", 1010, 1010, 0o755, 1010),
    ("/data/sb", 0, 0, 0o755, 1010),
    ("/data/root-control", 0, 0, 0o700, 0),
    ("/run/trader-trade-portal-control/default-ca", 0, 0, 0o700, 1001),
)


class NativeDefaultLayout:
    """Retained original owners, no imitation Prefix/Child/group registries."""

    def __init__(
        self,
        custody: Any,
        data: Any,
        parents: Mapping[str, int],
        public_prefix: Any,
        report_directory: int,
    ) -> None:
        from tests.unit.service import default_ca_native_controls as control  # noqa: PLC0415 -- Only the actual native Root constructor imports product fixture.

        self.control = control
        self.custody, self.data = custody, data
        self.report_directory = report_directory
        self.roles = None
        self.prefixes: list[tuple[Any, int]] = []
        custody._role_active(TIMER)
        custody._role_uid_preabsence(frozenset({1010}))
        self.control._profile_root()  # Actual target observation before new-case effects.
        # No temporary fake sshd or production config/key. Original installed
        # sshd uses its real fixed privilege-separation directory unchanged.
        sshd = Path("/run/sshd").lstat()
        self.control.require(
            stat.S_ISDIR(sshd.st_mode) and sshd.st_uid == 0 and sshd.st_mode & 0o022 == 0,
            "ORIGINAL_SSHD_DIRECTORY_PROFILE_REQUIRED",
        )
        borrowed = {**parents, str(self.control.PUBLIC): public_prefix.fd}
        # Preflight ALL extra destinations before ANY prefix is created.
        for raw, _uid, _gid, _mode, _retirement_uid in FIXTURE_PREFIXES:
            path = Path(raw)
            parent = borrowed[str(path.parent)]
            try:
                os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                continue
            raise self.control.NativeControlRefusedError("DEFAULT_FIXED_PREFIX_ALREADY_EXISTS")
        try:
            self.roles = custody._RolePrefixes()  # Genuine original six-prefix owner.
            for raw, _uid, _gid, _mode, retirement_uid in FIXTURE_PREFIXES:
                path = Path(raw)
                self.prefixes.append(
                    (custody._OwnedPrefix(borrowed[str(path.parent)], path.name), retirement_uid)
                )
        except BaseException:
            self.close()
            raise

    def _created(self, path: str, prefix: Any) -> None:
        raw = json.dumps(
            {"path": path, "identity": prefix.identity}, sort_keys=True, separators=(",", ":")
        ).encode("ascii")
        name = "native-default-prefix-" + str(len(self.births)) + ".json"
        self.custody._role_write(self.report_directory, name, raw, 0o444, TIMER)
        self.births.append(path)

    def create(self, source: dict[str, bytes], artifacts: dict[str, bytes], base: Path) -> None:
        self.births: list[str] = []
        self.custody._role_active(TIMER)
        roles = self.roles
        if roles is None:
            raise self.control.NativeControlRefusedError("ORIGINAL_ROLE_PREFIX_OWNER_REQUIRED")
        self.control.require(
            set(self.custody.ROLE_PAYLOAD_NAMES) <= artifacts.keys(),
            "COMPLETE_ORIGINAL_BOOTSTRAP_ARTIFACTS_REQUIRED",
        )
        roles.create(TIMER, self._created)
        for (prefix, _retirement_uid), (raw, uid, gid, mode, _allowed_uid) in zip(
            self.prefixes, FIXTURE_PREFIXES, strict=True
        ):
            self.custody._role_active(TIMER)
            prefix.create()
            self._created(raw, prefix)
            os.fchown(prefix.fd, uid, gid)
            os.fchmod(prefix.fd, mode)
            info = os.fstat(prefix.fd)
            prefix.root_attributes = info.st_mode, info.st_uid, info.st_gid
            prefix.check_root()
        # These are NEW owned fixture directories, not adoption of existing DATA.
        sb = next(
            prefix
            for (prefix, _uid), row in zip(self.prefixes, FIXTURE_PREFIXES, strict=True)
            if row[0] == "/data/sb"
        )
        for name, uid, mode in (
            ("releases", 0, 0o700),
            ("trust", 0, 0o700),
            ("state", 1010, 0o700),
        ):
            os.mkdir(name, mode=mode, dir_fd=sb.fd)
            descriptor = os.open(name, self.control.DIRECTORY, dir_fd=sb.fd)
            try:
                os.fchown(descriptor, uid, uid)
                os.fchmod(descriptor, mode)
            finally:
                self.control.close_all((partial(os.close, descriptor),), sys.exception())
        self.custody._role_copy_cohort(source, roles, artifacts, TIMER)
        library = roles.prefixes[str(self.control.LIB)]
        for name, source_name in (("native_default_ca.py", "scripts/native_default_ca.py"),):
            self.custody._role_write(library.fd, name, source[source_name], 0o644, TIMER)
        # Existing original offline hash-locked install; no custom venv recipe,
        # resolution, provider calls, pip internet, extra authority or CAP.
        self.custody._role_install(base, roles, TIMER)
        self.control.require(
            len(self.births) == len(roles.prefixes) + len(FIXTURE_PREFIXES),
            "FULL_FIXED_LAYOUT_REQUIRED",
        )

    def run(self) -> dict[str, object]:
        return self.control.run_controls(self.custody)

    def retire(self, owner: Any, timer: int) -> None:
        # Call ONLY after the original owner's actual retirement, including any
        # descendants left by an initiating error. An uncertain owner holds DATA.
        self.control.require(
            not owner.enabled and not owner.children(), "ALL_NATIVE_CHILDREN_MUST_RETIRE_FIRST"
        )
        actions = tuple(
            partial(self.data.retire_fresh_prefix, prefix, self.custody, timer, uid)
            for prefix, uid in reversed(self.prefixes)
            if prefix.created
        )
        if self.roles is not None:
            actions += (partial(self.custody._role_retire_prefixes, self.roles, owner, timer),)
        self.control.close_all(actions, sys.exception())

    def close(self) -> None:
        actions = tuple(prefix.close for prefix, _uid in self.prefixes)
        if self.roles is not None:
            actions += (self.roles.close,)
        self.control.close_all(actions, sys.exception())


def _shape(value: object, fields: str) -> dict[str, Any] | None:
    return value if type(value) is dict and set(value) == set(fields.split()) else None


def _hex(value: object, width: int) -> bool:
    return (
        type(value) is str and len(value) == width and all(x in "0123456789abcdef" for x in value)
    )


def _positive(value: object) -> bool:
    return type(value) is int and value > 0


_OBSERVATION_LIMIT = 32


def _observation_shape(value: object, fields: str) -> dict[str, Any] | None:
    """Absent optional telemetry follows the unchanged original closed grammar."""
    if type(value) is not dict or "observations" not in value:
        return _shape(value, fields)
    observation = _shape(value["observations"], "format events unmeasured recording_failed")
    events = [
        "worker_launch_entered",
        "worker_fork_returned_upper",
        "worker_retirement_requested",
        "worker_reap_drain_fd_complete",
        "durable_pair_readback_confirmed",
        "sealed_bundle_entered",
        "sealed_bundle_lease_registered",
        "portal_birth_transfer_entered_upper",
        "portal_birth_transfer_fd_complete",
        "owner_close_complete",
    ]
    if (
        observation is None
        or observation["format"] != "trader.portal-tls-observations.v1"
        or type(observation["recording_failed"]) is not bool
        or type(observation["events"]) is not list
        or len(observation["events"]) > _OBSERVATION_LIMIT
        or type(observation["unmeasured"]) is not list
    ):
        return None
    seen: set[str] = set()
    previous = -1
    for raw in observation["events"]:
        row = _shape(raw, "event mono_ns")
        if (
            row is None
            or type(row["event"]) is not str
            or row["event"] not in events
            or type(row["mono_ns"]) is not int
            or row["mono_ns"] < 0
            or row["mono_ns"] < previous
        ):
            return None
        previous = row["mono_ns"]
        seen.add(row["event"])
    if observation["unmeasured"] != [event for event in events if event not in seen]:
        return None
    return _shape({key: item for key, item in value.items() if key != "observations"}, fields)


def _valid_budgets(value: object) -> bool:
    policy = _shape(value, "operation_timeout_ns retirement_timeout_ns")
    return policy is not None and all(
        type(policy[name]) is int and policy[name] == expected
        for name, expected in (
            ("operation_timeout_ns", 5_000_000_000),
            ("retirement_timeout_ns", 1_000_000_000),
        )
    )


# Linux x86/aarch64 receipt values, independent of the development host OS.
_LINUX_SIGKILL = 9
_LINUX_SIGSTOP = 19
_LINUX_SIGCONT = 18


def _linux_reaped_sigkill(status: int) -> bool:
    # Preserve CPython's signed C-int conversion before POSIX wait-status decoding.
    if not -(1 << 31) <= status < (1 << 31):
        raise OverflowError("Python int too large to convert to C int")
    return (status & 0x7F) == _LINUX_SIGKILL


def _valid_cancel(value: object) -> bool:
    envelope = _shape(value, "control issuer_stop issuer_continue")
    if envelope is None:
        return False
    cancelled = _observation_shape(
        envelope["control"],
        (
            "actual_worker_socket worker_reaped_sigkill wait_status "
            "owner_cleanup_complete root_tls_absent terminal_mono_ns production_budgets"
        ),
    )
    if (
        cancelled is None
        or not _valid_budgets(cancelled["production_budgets"])
        or any(
            cancelled[k] is not expected
            for k, expected in (
                ("worker_reaped_sigkill", True),
                ("owner_cleanup_complete", True),
                ("root_tls_absent", True),
            )
        )
    ):
        return False
    facts = _shape(
        cancelled["actual_worker_socket"],
        (
            "worker_pid worker_start_ticks socket_inode socket_fd observed_mono_ns "
            "original_deadline_ns"
        ),
    )
    status, terminal = cancelled["wait_status"], cancelled["terminal_mono_ns"]
    if (
        facts is None
        or not all(_positive(x) for x in facts.values())
        or type(status) is not int
        or not _linux_reaped_sigkill(status)
        or not _positive(terminal)
    ):
        return False
    stop = _shape(envelope["issuer_stop"], "issuer_pid signal observed_mono_ns")
    continued = _shape(envelope["issuer_continue"], "issuer_pid signal observed_mono_ns")
    if (
        stop is None
        or continued is None
        or not all(_positive(x) for event in (stop, continued) for x in event.values())
    ):
        return False
    return bool(
        stop["signal"] == _LINUX_SIGSTOP
        and continued["signal"] == _LINUX_SIGCONT
        and stop["issuer_pid"] == continued["issuer_pid"]
        and facts["observed_mono_ns"] < facts["original_deadline_ns"]
        and stop["observed_mono_ns"]
        <= facts["observed_mono_ns"]
        <= terminal
        <= continued["observed_mono_ns"]
    )


def valid_report(value: object) -> bool:
    """Closed external receipt grammar; no imports/product effects on the host."""
    report = _shape(
        value,
        (
            "scope caps actual_issuer_uid actual_portal_uid retained_ca_restart "
            "portal_original_watch_restart actual_https_leaf_sha256 owner "
            "production_budgets installed_image_accepted native_renewal_calendar_accepted"
            " native_inflight_cancel_accepted inflight_cancel"
        ),
    )
    if (
        report is None
        or not _valid_budgets(report["production_budgets"])
        or any(
            report[name] is not expected
            for name, expected in (
                ("retained_ca_restart", True),
                ("portal_original_watch_restart", True),
                ("installed_image_accepted", False),
                ("native_renewal_calendar_accepted", False),
                ("native_inflight_cancel_accepted", False),
            )
        )
    ):
        return False
    if report["scope"] != "verified-bound-native-mechanism-only" or any(
        type(report[name]) is not int or report[name] != number
        for name, number in (("actual_issuer_uid", SBOX_UID), ("actual_portal_uid", PORTAL_UID))
    ):
        return False
    leaf = report["actual_https_leaf_sha256"]
    caps = _shape(report["caps"], "CapEff CapPrm CapBnd")
    if (
        not _hex(leaf, SHA_WIDTH)
        or caps is None
        or any(type(x) is not int or x < 0 for x in caps.values())
        or not caps["CapEff"] & (1 << 1)
    ):
        return False
    owner = _observation_shape(
        report["owner"],
        (
            "scope explicit_none_held original_supervisor_watch owner_cleanup_complete "
            "generation leaf_sha256 not_after_ns started_mono_ns terminal_mono_ns caps "
            "calendar_not_elapsed production_budgets installed_image_accepted"
        ),
    )
    if (
        owner is None
        or not _valid_budgets(owner["production_budgets"])
        or any(
            owner[name] is not expected
            for name, expected in (
                ("explicit_none_held", True),
                ("original_supervisor_watch", True),
                ("owner_cleanup_complete", True),
                ("calendar_not_elapsed", True),
                ("installed_image_accepted", False),
            )
        )
    ):
        return False
    return bool(
        owner["scope"] == report["scope"]
        and owner["caps"] == caps
        and _hex(owner["generation"], GENERATION_WIDTH)
        and owner["leaf_sha256"] == leaf
        and all(
            _positive(owner[name])
            for name in ("not_after_ns", "started_mono_ns", "terminal_mono_ns")
        )
        and owner["started_mono_ns"] <= owner["terminal_mono_ns"]
        and _valid_cancel(report["inflight_cancel"])
    )


BOOTSTRAP_WHEEL = "trader_safebox_bootstrap-0-py3-none-any.whl"
BOOTSTRAP_PINS = {
    BOOTSTRAP_WHEEL: "26282d6546a4f1b76d8296f758324d670386e39a36a6206f689727a446db78ca",
    "source.json": "255bd28fda26e595f165269ea1e387ed1014c9f5b4a1d381786ad08f001f4990",
    "safebox.lock": "3543514eb79cd5cc7a8631efc1b71f93b0e33c3cee69e63886ca13f76944f98d",
}


def fresh_artifacts(
    source: Mapping[str, bytes], cache: Path, *, read: Callable[[Path, int], bytes]
) -> dict[str, bytes]:
    """Three new current-build artifacts; approved4 already in Graph's27 wheels.

    Host build/payload boundary only, no product imports, downloads or rebuilding.
    Original immutable legacy153 reuse recipe remains unchanged for other cases.
    """
    root = cache / "integration/p6-current-tls-bootstrap-build-01a20b61/v1/artifacts"
    result = {name: read(root / name, 32 * 1024 * 1024) for name in BOOTSTRAP_PINS}
    if any(hashlib.sha256(result[name]).hexdigest() != pin for name, pin in BOOTSTRAP_PINS.items()):
        raise ValueError("CURRENT_DECLARED_BOOTSTRAP_ARTIFACT_CHANGED")
    census = json.loads(result["source.json"])
    actual = {
        name.removeprefix("src/"): {"sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}
        for name, raw in source.items()
        if name.startswith("src/trader_safebox/")
    }
    if census != {
        "format": "trader.sbox-bootstrap-source.v1",
        "files": dict(sorted(actual.items())),
        "source_files": len(actual),
        "source_bytes": sum(
            len(raw) for name, raw in source.items() if name.startswith("src/trader_safebox/")
        ),
    }:
        raise ValueError("CURRENT_DECLARED_BOOTSTRAP_SOURCE_DIFFERS")
    if result["safebox.lock"] != source["deps/locks/safebox.lock"]:
        raise ValueError("CURRENT_DECLARED_BOOTSTRAP_LOCK_DIFFERS")
    return result
