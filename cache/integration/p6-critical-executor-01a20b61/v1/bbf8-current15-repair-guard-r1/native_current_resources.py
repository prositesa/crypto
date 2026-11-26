"""Current closed15 resources over the original caller-owned FD primitives."""

from __future__ import annotations

# ruff: noqa: ANN401, SLF001, INP001 -- Existing dynamically assembled CACHE interfaces.
import os
import stat
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

PRESENT_PREFIX = "CURRENT_CLOSED15"
PREFIX_COUNT = 15
ROLE_PATHS = frozenset(
    {
        "/usr/local/lib/trader-vps",
        "/opt/wheels",
        "/opt/bootstrap",
        "/opt/sbox-bootstrap",
        "/run/sbox-local",
        "/run/trader-image-control",
    }
)
# Original RolePrefixes.create/_role_readonly, NativeDefaultLayout and Graph PREFIXES.
# mode, uid, gid, allowed descendant UIDs.
PROFILE = {
    "/usr/local/lib/trader-vps": (0o755, 0, 0, frozenset({0})),
    "/opt/wheels": (0o755, 0, 0, frozenset({0})),
    "/opt/bootstrap": (0o755, 0, 0, frozenset({0})),
    "/opt/sbox-bootstrap": (0o555, 0, 0, frozenset({0})),
    "/run/sbox-local": (0o700, 1010, 1010, frozenset({1010})),
    "/run/trader-image-control": (0o700, 0, 0, frozenset({0})),
    "/run/trader-sbox": (0o755, 1010, 1010, frozenset({0, 1010})),
    "/run/trader-attest": (0o755, 1010, 1010, frozenset({0, 1010})),
    "/data/sb": (0o755, 0, 0, frozenset({0, 1010})),
    "/data/root-control": (0o700, 0, 0, frozenset({0})),
    "/run/trader-trade-portal-control/default-ca": (0o700, 0, 0, frozenset({0, 1001})),
    "/run/trader-trade-portal-control": (0o755, 0, 0, frozenset({0, 1001})),
    "/run/trader-core": (0o750, 1001, 1004, frozenset({0, 1001})),
    "/run/trader-portal": (0o750, 1002, 1004, frozenset({0, 1002})),
    "/data/portal": (0o700, 1002, 1002, frozenset({0, 1002})),
}
NESTED = "/run/trader-trade-portal-control/default-ca"
PUBLIC = "/run/trader-trade-portal-control"
RETIRE_ORDER = (
    "/data/root-control",
    "/data/sb",
    "/run/trader-attest",
    "/run/trader-sbox",
    "/run/trader-image-control",
    "/run/sbox-local",
    "/opt/sbox-bootstrap",
    "/opt/bootstrap",
    "/opt/wheels",
    "/usr/local/lib/trader-vps",
    "/data/portal",
    "/run/trader-portal",
    "/run/trader-core",
    PUBLIC,
)


def check_parent_edges(
    core: Any,
    edges: list[tuple[int, str, int, tuple[int, ...]]],
    active: Callable[[], None],
) -> None:
    """Recheck the real fixed-parent chain retained by the caller."""
    for parent, name, child, initial in edges:
        active()
        held = core.identity(os.fstat(child))
        named = core.identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
        core.require(held == named and held[:5] == initial, "FIXED_PARENT_NAMED_HELD_CHANGED")


def active_with_parent_edges(
    core: Any,
    edges: list[tuple[int, str, int, tuple[int, ...]]],
    base_active: Callable[[], None],
) -> Callable[[], None]:
    """Carry fixed named ancestry through the original delegated effect checks."""

    def checked_active() -> None:
        base_active()
        check_parent_edges(core, edges, base_active)

    return checked_active


def check_nested_birth(core: Any, directory: int, expected: tuple[int, ...]) -> None:
    """The fixed default-ca child is part of the recorded parent tree."""
    current = core.identity(os.stat("default-ca", dir_fd=directory, follow_symlinks=False))
    core.require(current == expected, "CURRENT_NESTED_PREFIX_CHANGED")


class RoleLinks:
    """Original O_PATH unlink bookkeeping; Role-only nlink1 symlinks add no target read."""

    def __init__(self, core: Any, active: Callable[[], None]) -> None:
        self.core = core
        self.active = active
        self.rows: dict[tuple[int, int], tuple[int, ...]] = {}
        self.paths: dict[tuple[str, ...], tuple[int, int]] = {}
        self.remaining: dict[tuple[int, int], int] = {}
        self.fds: dict[tuple[int, int], int] = {}
        self.sealed = False
        core._ClosedPrefixLinks.__init__(self, active)

    def add(
        self, _directory: int, _name: str, parts: tuple[str, ...], row: tuple[int, ...]
    ) -> None:
        self.active()
        self.core.require(
            (stat.S_ISREG(row[2]) or stat.S_ISLNK(row[2])) and row[5] == 1,
            "ROLE_ENTRY_KIND_OR_LINKS",
        )
        key = row[0], row[1]
        self.core.require(not self.sealed and parts not in self.paths, "ROLE_PLAN_CHANGED")
        self.core.require(key not in self.rows, "ROLE_ALIAS_NOT_SINGLE_LINK")
        self.paths[parts] = key
        self.rows[key] = row
        self.remaining[key] = 1

    def seal(self) -> None:
        self.core._ClosedPrefixLinks.seal(self)

    def unlink(
        self, parts: tuple[str, ...], directory: int, name: str, *, check: Callable[[], None]
    ) -> None:
        self.core._ClosedPrefixLinks.unlink(self, parts, directory, name, check=check)

    def close(self, primary: BaseException | None = None) -> None:
        self.core._ClosedPrefixLinks.close(self, primary)


class RolePrefix:
    """Original Prefix functions delegated unchanged; only Role preflight accepts symlinks."""

    active: Callable[[], None]
    expected: tuple[int, ...]
    allowed_uids: frozenset[int]
    fd: int
    parent_fd: int
    name: str
    entries: Any
    links: Any
    removed: bool

    def __init__(
        self,
        core: Any,
        parent: int,
        name: str,
        expected: tuple[int, ...],
        allowed_uids: frozenset[int],
        *,
        active: Callable[[], None],
    ) -> None:
        self.core = core
        core.Prefix.__init__(self, parent, name, expected, allowed_uids, active=active)

    def check(self) -> None:
        self.core.Prefix.check(self)

    def _parent(self, parts: tuple[str, ...], index: Mapping[tuple[str, ...], Any]) -> Any:
        return self.core.Prefix._parent(self, parts, index)

    def retire(self) -> dict[str, Any]:
        result: dict[str, Any] = self.core.Prefix.retire(self)
        return result

    def close(self, primary: BaseException | None = None) -> None:
        self.core.Prefix.close(self, primary)

    def preflight(self) -> dict[str, object]:
        """Refuse a foreign entry anywhere before the first removal of this tree."""
        core = self.core
        self.check()
        planned: list[Any] = []
        links = RoleLinks(core, self.active)

        def walk(fd: int, parts: tuple[str, ...]) -> None:
            self.active()
            core.require(len(parts) <= core.MAX_DEPTH, "PREFIX_DEPTH_BOUND")
            before_dir = core.identity(os.fstat(fd))
            for name in sorted(os.listdir(fd)):
                self.active()
                core.require(name not in {"", ".", ".."} and "/" not in name, "PREFIX_ENTRY_NAME")
                row = core.identity(os.stat(name, dir_fd=fd, follow_symlinks=False))
                core.require(
                    row[0] == self.expected[0] and row[3] in self.allowed_uids,
                    "PREFIX_DEVICE_OR_UID",
                )
                if stat.S_ISDIR(row[2]):
                    self.active()
                    child = os.open(name, core.DIR_FLAGS, dir_fd=fd)
                    try:
                        core.require(core.identity(os.fstat(child)) == row, "PREFIX_CHILD_CHANGED")
                        walk(child, (*parts, name))
                    except BaseException as error:
                        core.close_owned([child], error)
                        raise
                    else:
                        core.close_owned([child])
                else:
                    links.add(fd, name, (*parts, name), row)
                core.require(
                    core.identity(os.stat(name, dir_fd=fd, follow_symlinks=False)) == row,
                    "PREFIX_ENTRY_CHANGED",
                )
                planned.append(core.Entry((*parts, name), row))
                core.require(len(planned) <= core.MAX_PREFIX_ENTRIES, "PREFIX_COUNT_BOUND")
            self.active()
            core.require(core.identity(os.fstat(fd)) == before_dir, "PREFIX_DIRECTORY_CHANGED")

        try:
            walk(self.fd, ())
            links.seal()
            self.check()
            current_plan = tuple(planned)
            if self.entries is not None:
                core.require(current_plan == self.entries, "PREFIX_PLAN_CHANGED")
            else:
                self.entries = current_plan
        except BaseException as primary:
            links.close(primary)
            raise
        previous, self.links = (self.links, links)
        if previous is not None:
            previous.close()
        return {
            "dev": self.expected[0],
            "ino": self.expected[1],
            "entries": len(planned),
            "private_content_read": False,
        }


class CurrentResources:
    """Only the complete current15 fixed birth records and recorded DATA baseline."""

    def __init__(
        self,
        core: Any,
        probe: Any,
        held_parents: Mapping[str, int],
        expected: dict[str, Any],
        *,
        guard: Callable[[], None],
        active: Callable[[], None],
    ) -> None:
        self.core, self.probe, self.guard, self.active = core, probe, guard, active
        self._base_active = active
        self.parents = dict(held_parents)
        self.expected = expected
        self.data = -1
        self.opened: list[int] = []
        self.edges: list[tuple[int, str, int, tuple[int, ...]]] = []
        self.active = active_with_parent_edges(core, self.edges, self._base_active)
        self.prefixes: dict[str, Any] = {}
        self.removed: list[dict[str, Any]] = []
        self.preflighted = self.restored = False
        core.require(set(held_parents) == {"/", "/run", "/data"}, "CURRENT_PARENT_KEYS")
        self.current = expected["fixed_prefix_metadata_only"]
        core.require(set(self.current) == set(PROFILE) == set(probe.PREFIXES), "CURRENT_CLOSED15")
        self.births = self._births(expected)
        self.initial: dict[str, tuple[int, ...]] = {}
        for path, (mode, uid, gid, _uids) in PROFILE.items():
            row = self.current[path]
            core.require(row["state"] == "PRESENT" and row["symlink"] is False, "CURRENT_PRESENT15")
            initial = tuple(row["stat"])
            core.require(
                len(initial) == core.STAT_FIELDS
                and initial[:2] == self.births[path]
                and initial[2:5] == (stat.S_IFDIR | mode, uid, gid),
                "CURRENT_PREFIX_PRODUCER_METADATA",
            )
            self.initial[path] = initial
        original = expected["public_records"]["data_before"]["public"]
        before = original["stat"]
        core.require(
            original["disposition"] == "LEGACY"
            and original["reader_witness"] is None
            and original["xattr_names"] == [],
            "CURRENT_ORIGINAL_DATA_CONTRACT",
        )
        self.basis = core.DataBefore(
            before["dev"],
            before["ino"],
            before["uid"],
            before["gid"],
            before["mode"],
            original["entry_count"],
            original["entry_metadata_sha256"],
            (),
        )
        core.require(
            (self.basis.uid, self.basis.gid, self.basis.mode) == (1000, 1000, stat.S_IFDIR | 0o750),
            "CURRENT_ORIGINAL_DATA_ATTRIBUTES",
        )
        data_now = expected["data_parent_metadata_only"]
        core.require(
            data_now["state"] == "PRESENT" and not data_now["symlink"], "CURRENT_DATA_PRESENT"
        )
        core.require(
            tuple(data_now["stat"][:5])
            == (self.basis.dev, self.basis.ino, stat.S_IFDIR | 0o755, 0, 0),
            "CURRENT_DATA_OBSERVED_ATTRIBUTES",
        )
        try:
            self.data = os.dup(held_parents["/data"])
            core.require(
                core.identity(os.fstat(self.data)) == tuple(data_now["stat"]),
                "CURRENT_DATA_INITIAL_CHANGED",
            )
            self.parents["/opt"] = self._open_parent(("opt",))
            self.parents["/usr/local/lib"] = self._open_parent(("usr", "local", "lib"))
            self.check_data_named()
            self.recheck_legacy_entries()
            for path in RETIRE_ORDER:
                parent, name = path.rsplit("/", 1)
                mode, uid, gid, allowed = PROFILE[path]
                if path in ROLE_PATHS:
                    prefix = RolePrefix(
                        core,
                        self.parents[parent],
                        name,
                        self.initial[path],
                        allowed,
                        active=self.active,
                    )
                else:
                    prefix = core.Prefix(
                        self.parents[parent], name, self.initial[path], allowed, active=self.active
                    )
                self.prefixes[path] = prefix
        except BaseException as primary:
            self.close(primary)
            raise

    def _births(self, expected: dict[str, Any]) -> dict[str, tuple[int, ...]]:
        births: dict[str, tuple[int, ...]] = {}
        for name, record in expected["public_records"].items():
            if name.startswith(("native-default-prefix-", "trade-portal-prefix-")):
                row = record["public"]
                self.core.require(
                    set(row) == {"path", "identity"}
                    and row["path"] in PROFILE
                    and row["path"] not in births,
                    "CURRENT_PREFIX_BIRTH_RECORD",
                )
                value = row["identity"]
                self.core.require(
                    type(value) is list
                    and len(value) == self.core.BIRTH_FIELDS
                    and all(type(x) is int and x > 0 for x in value),
                    "CURRENT_PREFIX_BIRTH_SHAPE",
                )
                births[row["path"]] = tuple(value)
        self.core.require(set(births) == set(PROFILE), "CURRENT_ALL15_PREFIX_BIRTHS_REQUIRED")
        return births

    def _open_parent(self, parts: tuple[str, ...]) -> int:
        current = self.parents["/"]
        root = self.core.identity(os.fstat(current))
        self.core.require(
            stat.S_ISDIR(root[2]) and root[3:5] == (0, 0) and not root[2] & 0o022,
            "FIXED_ROOT_PARENT_PROFILE",
        )
        for name in parts:
            self.active()
            initial = self.core.identity(os.stat(name, dir_fd=current, follow_symlinks=False))
            child = os.open(name, self.core.DIR_FLAGS, dir_fd=current)
            self.opened.append(child)
            self.core.require(
                self.core.identity(os.fstat(child)) == initial, "FIXED_PARENT_CHANGED"
            )
            self.core.require(
                stat.S_ISDIR(initial[2]) and initial[3:5] == (0, 0) and not initial[2] & 0o022,
                "FIXED_PARENT_PROFILE",
            )
            self.edges.append((current, name, child, initial[:5]))
            current = child
        return current

    def _parents_current(self) -> None:
        check_parent_edges(self.core, self.edges, self._base_active)

    def check_data_named(self) -> None:
        self.active()
        held = self.core.identity(os.fstat(self.data))
        named = self.core.identity(os.stat("data", dir_fd=self.parents["/"], follow_symlinks=False))
        self.core.require(
            held == named and held[:2] == (self.basis.dev, self.basis.ino),
            "CURRENT_SAME_DATA_FD_NAMED_BIRTH",
        )
        self.core.require(
            held[2:5]
            in {
                (stat.S_IFDIR | 0o755, 0, 0),
                (self.basis.mode, 0, 0),
                (self.basis.mode, self.basis.uid, self.basis.gid),
            },
            "CURRENT_DATA_METADATA_STATE_CHANGED",
        )

    def _excluded(self) -> dict[str, tuple[int, ...]]:
        removed = {row["path"] for row in self.removed}
        return {
            path.rsplit("/", 1)[1]: self.births[path]
            for path in ("/data/sb", "/data/portal", "/data/root-control")
            if path not in removed
        }

    def recheck_legacy_entries(self) -> dict[str, Any]:
        self.check_data_named()
        result: dict[str, Any] = self.core.recheck_legacy(
            self.data, self.basis, self._excluded(), active=self.active
        )
        self.check_data_named()
        return result

    def _absences(self) -> dict[str, Any]:
        result = {}
        for row in self.removed:
            self.active()
            observed = self.probe.stat_leaf(row["path"])
            self.core.require(observed == {"state": "ABSENT"}, "CURRENT_RETIRED_PREFIX_REAPPEARED")
            result[row["path"]] = observed
        return result

    def _nested_current(self) -> None:
        prefix = self.prefixes[PUBLIC]
        self.active()
        check_nested_birth(self.core, prefix.fd, self.initial[NESTED])

    def preflight(self) -> dict[str, Any]:
        self.guard()
        self._parents_current()
        legacy = self.recheck_legacy_entries()
        self._nested_current()
        plans = {}
        for path, prefix in self.prefixes.items():
            plans[path] = prefix.preflight()
            if path == PUBLIC:
                for entry in prefix.entries:
                    permitted = {0, 1001} if entry.parts[0] == "default-ca" else {0}
                    self.core.require(entry.stat[3] in permitted, "CURRENT_PUBLIC_PREFIX_UID_SCOPE")
            if path == "/run/sbox-local":
                for entry in prefix.entries:
                    self.core.require(
                        len(entry.parts) == 1
                        and entry.parts[0] in {".root-maintenance.lock", "status.json"},
                        "ROLE_RUNTIME_ENTRY_SET",
                    )
                    expected_mode = 0o600 if entry.parts[0].startswith(".") else 0o644
                    self.core.require(
                        stat.S_ISREG(entry.stat[2])
                        and entry.stat[3:6] == (1010, 1010, 1)
                        and stat.S_IMODE(entry.stat[2]) == expected_mode,
                        "ROLE_RUNTIME_ENTRY_METADATA",
                    )
        self.preflighted = True
        return {"prefixes": plans, "nested_birth_verified": NESTED, "legacy": legacy}

    def retire_present(self) -> dict[str, Any]:
        self.core.require(
            self.preflighted and not self.removed and not self.restored, "CURRENT_PREFIX_PHASE"
        )
        for path in RETIRE_ORDER:
            self.guard()
            self._parents_current()
            self._absences()
            self.recheck_legacy_entries()
            if path == PUBLIC:
                self._nested_current()
            report = self.prefixes[path].retire()
            self.removed.append({"path": path, "result": report})
            if path == PUBLIC:
                self.removed.append({"path": NESTED, "removed_with_recorded_parent": PUBLIC})
            self._absences()
        return {"prefixes": self.removed, "all15_absent": self._absences()}

    def restore_data(self) -> dict[str, Any]:
        self.core.require(
            len(self.removed) == PREFIX_COUNT and not self.restored,
            "CURRENT_ALL15_RETIREMENT_REQUIRED",
        )
        self.guard()
        self._absences()
        report: dict[str, Any] = self.core.restore_data_fd(
            self.data, self.basis, check_named=self.check_data_named, active=self.active
        )
        self.restored = True
        return report

    def verify_final(self) -> dict[str, Any]:
        self.core.require(self.restored, "CURRENT_DATA_RESTORE_REQUIRED")
        absent = self._absences()
        legacy = self.recheck_legacy_entries()
        info = self.core.identity(os.fstat(self.data))
        self.core.require(
            info[:5]
            == (self.basis.dev, self.basis.ino, self.basis.mode, self.basis.uid, self.basis.gid),
            "CURRENT_DATA_RESTORE_FINAL_ATTRIBUTES",
        )
        return {"all_prefixes_absent": absent, "restored_DATA_stat": list(info), "legacy": legacy}

    def close(self, primary: BaseException | None = None) -> None:
        errors = []
        prefixes, self.prefixes = self.prefixes, {}
        for prefix in prefixes.values():
            try:
                prefix.close(primary)
            except BaseException as error:  # noqa: BLE001 -- Retire every owned FD and preserve primary.
                if error is not primary:
                    errors.append(error)
        descriptors, self.opened, self.data = [*self.opened, self.data], [], -1
        try:
            self.core.close_owned(descriptors, primary)
        except BaseException as error:  # noqa: BLE001 -- Preserve primary and ambiguous FD debt.
            if error is not primary:
                errors.append(error)
        if errors:
            if primary is not None:
                prior = primary.__cause__
                raise primary from BaseExceptionGroup(
                    "current15 resources descriptor retirement", ([prior] if prior else []) + errors
                )
            raise BaseExceptionGroup("current15 resources descriptor retirement", errors)
