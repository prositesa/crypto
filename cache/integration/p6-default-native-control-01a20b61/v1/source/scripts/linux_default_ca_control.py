"""CACHE fixed-layout adapter borrowed by the existing Graph Root case only.

No new case, timer, UID interface, shell runner or module-verification fence.
The actual existing RolePrefixes/install/retire APIs own the installed bootstrap.
The original Graph RoleChildren must retire ALL descendants before retire().
"""

from __future__ import annotations

# ruff: noqa: ANN401, SLF001 -- Original protected Root module/owner types are loaded by the official broker.
import json
import os
import stat
import sys
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any


if TYPE_CHECKING:
    from collections.abc import Mapping

TIMER = 3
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
        for name, source_name in (
            ("portal_tls.py", "deploy/router/portal_tls.py"),
            ("native_default_ca.py", "scripts/native_default_ca.py"),
        ):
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



def valid_report(value: object) -> bool:
    """Closed external receipt grammar; no imports/product effects on the host."""
    if type(value) is not dict or set(value) != {
        "scope", "caps", "actual_issuer_uid", "actual_portal_uid", "retained_ca_restart",
        "portal_original_watch_restart", "actual_https_leaf_sha256", "owner", "production_budgets",
        "installed_image_accepted", "native_renewal_calendar_accepted", "native_inflight_cancel_accepted",
    }:
        return False
    if any(value[name] is not expected for name, expected in (
        ("retained_ca_restart", True), ("portal_original_watch_restart", True),
        ("production_budgets", None), ("installed_image_accepted", False),
        ("native_renewal_calendar_accepted", False), ("native_inflight_cancel_accepted", False),
    )):
        return False
    if value["scope"] != "verified-bound-native-mechanism-only" or value["actual_issuer_uid"] != 1010 or value["actual_portal_uid"] != 1002:
        return False
    leaf = value["actual_https_leaf_sha256"]
    if type(leaf) is not str or len(leaf) != 64 or any(c not in "0123456789abcdef" for c in leaf):
        return False
    caps, owner = value["caps"], value["owner"]
    if type(caps) is not dict or set(caps) != {"CapEff", "CapPrm", "CapBnd"} or any(type(x) is not int or x < 0 for x in caps.values()) or not caps["CapEff"] & (1 << 1):
        return False
    if type(owner) is not dict or set(owner) != {
        "scope", "default_none_held", "original_supervisor_watch", "owner_cleanup_complete",
        "generation", "leaf_sha256", "not_after_ns", "started_mono_ns", "terminal_mono_ns",
        "caps", "calendar_algorithm_only", "production_budgets", "installed_image_accepted",
    }:
        return False
    if any(owner[name] is not expected for name, expected in (
        ("default_none_held", True), ("original_supervisor_watch", True), ("owner_cleanup_complete", True),
        ("calendar_algorithm_only", True), ("production_budgets", None), ("installed_image_accepted", False),
    )):
        return False
    if owner["scope"] != value["scope"] or owner["caps"] != caps:
        return False
    generation, digest = owner["generation"], owner["leaf_sha256"]
    if type(generation) is not str or len(generation) != 32 or any(c not in "0123456789abcdef" for c in generation):
        return False
    if type(digest) is not str or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        return False
    if any(type(owner[name]) is not int or owner[name] <= 0 for name in ("not_after_ns", "started_mono_ns", "terminal_mono_ns")):
        return False
    return bool(owner["started_mono_ns"] <= owner["terminal_mono_ns"])
