"""Remaining PUBLIC/default-ca resources; prior absences never become removals."""

from __future__ import annotations

# ruff: noqa: ANN401, SLF001, INP001 -- Existing closed dynamically assembled CACHE APIs.
import os
import stat
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
PRESENT_PREFIX = "/run/trader-trade-portal-control"
PUBLIC = PRESENT_PREFIX
NESTED = PUBLIC + "/default-ca"
PREFIX_COUNT = 15
PRESENT = frozenset({PUBLIC, NESTED})
ABSENT_GROUPS = {
    "/data": ("portal", "root-control", "sb"),
    "/opt": ("bootstrap", "sbox-bootstrap", "wheels"),
    "/usr/local/lib": ("trader-vps",),
    "/run": (
        "sbox-local",
        "trader-attest",
        "trader-core",
        "trader-image-control",
        "trader-portal",
        "trader-sbox",
    ),
}
PROFILE = {
    "/usr/local/lib/trader-vps": (493, 0, 0, frozenset({0})),
    "/opt/wheels": (493, 0, 0, frozenset({0})),
    "/opt/bootstrap": (493, 0, 0, frozenset({0})),
    "/opt/sbox-bootstrap": (365, 0, 0, frozenset({0})),
    "/run/sbox-local": (448, 1010, 1010, frozenset({1010})),
    "/run/trader-image-control": (448, 0, 0, frozenset({0})),
    "/run/trader-sbox": (493, 1010, 1010, frozenset({0, 1010})),
    "/run/trader-attest": (493, 1010, 1010, frozenset({0, 1010})),
    "/data/sb": (493, 0, 0, frozenset({0, 1010})),
    "/data/root-control": (448, 0, 0, frozenset({0})),
    "/run/trader-trade-portal-control/default-ca": (448, 0, 0, frozenset({0, 1001})),
    "/run/trader-trade-portal-control": (493, 0, 0, frozenset({0, 1001})),
    "/run/trader-core": (488, 1001, 1004, frozenset({0, 1001})),
    "/run/trader-portal": (488, 1002, 1004, frozenset({0, 1002})),
    "/data/portal": (448, 1002, 1002, frozenset({0, 1002})),
}


def require_absent_names(
    core: Any, directory: int, names: tuple[str, ...], active: Callable[[], None]
) -> None:
    """Observe absence through held parents; never open or recreate an absent leaf."""
    for name in names:
        active()
        try:
            os.stat(name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            continue
        raise core.RetirementRefusedError("PRIOR_ABSENT_PREFIX_REAPPEARED")


def sync_directory(
    core: Any, directory: int, verify: Callable[[], None], active: Callable[[], None]
) -> tuple[int, ...]:
    """Unconditional own-directory sync, with fresh post-active full9 validation."""
    active()
    verify()
    before = core.identity(os.fstat(directory))
    core.require(stat.S_ISDIR(before[2]), "DURABILITY_DIRECTORY_KIND")
    os.fsync(directory)
    active()
    verify()
    after: tuple[int, ...] = core.identity(os.fstat(directory))
    core.require(after == before, "DURABILITY_DIRECTORY_CHANGED")
    return after


def flush_absent_parent(
    core: Any,
    directory: int,
    names: tuple[str, ...],
    verify: Callable[[], None],
    active: Callable[[], None],
) -> None:
    """Settle an observed-absence parent's historical debt, without visiting leaves."""
    require_absent_names(core, directory, names, active)
    sync_directory(core, directory, verify, active)
    require_absent_names(core, directory, names, active)


def check_parent_edges(
    core: Any, edges: list[tuple[int, str, int, tuple[int, ...]]], active: Callable[[], None]
) -> None:
    """Recheck the real fixed-parent chain retained by the caller."""
    for parent, name, child, initial in edges:
        active()
        held = core.identity(os.fstat(child))
        named = core.identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
        core.require(held == named and held[:5] == initial, "FIXED_PARENT_NAMED_HELD_CHANGED")


def active_with_parent_edges(
    core: Any, edges: list[tuple[int, str, int, tuple[int, ...]]], base_active: Callable[[], None]
) -> Callable[[], None]:
    """Carry fixed named ancestry through the original delegated effect checks."""

    def checked_active() -> None:
        base_active()
        check_parent_edges(core, edges, base_active)

    return checked_active


class DurablePrefix:
    """Original metadata/hardlink plan; same-directory fsync before every rmdir."""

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
        observation: tuple[Callable[[str, dict[str, Any]], None] | None, dict[str, Any]]
        | None = None,
    ) -> None:
        self.core = core
        self.completed: Callable[[str, dict[str, Any]], None] | None
        self.effect: dict[str, Any]
        self.completed, self.effect = (
            observation
            if observation is not None
            else (None, {"prefix": PUBLIC, "operation": "NONE", "confirmed": True})
        )
        core.Prefix.__init__(self, parent, name, expected, allowed_uids, active=active)

    def check(self) -> None:
        self.core.Prefix.check(self)

    def _parent(self, parts: tuple[str, ...], index: Mapping[tuple[str, ...], Any]) -> Any:
        return self.core.Prefix._parent(self, parts, index)

    def preflight(self) -> dict[str, Any]:
        result: dict[str, Any] = self.core.Prefix.preflight(self)
        return result

    def close(self, primary: BaseException | None = None) -> None:
        self.core.Prefix.close(self, primary)

    def _state(self, operation: str, *, confirmed: bool, prefix: str = PUBLIC) -> None:
        self.effect.update(prefix=prefix, operation=operation, confirmed=confirmed)

    def _rmdir_child(self, parent: Any, entry: Any) -> None:
        core = self.core
        parent.check()
        name = entry.parts[-1]
        scope = NESTED if entry.parts[0] == "default-ca" else PUBLIC
        current = core.identity(os.stat(name, dir_fd=parent.fd, follow_symlinks=False))
        core.require(current[:5] == entry.stat[:5], "PREFIX_DIRECTORY_REPLACED")
        child = os.open(name, core.DIR_FLAGS, dir_fd=parent.fd)

        def verify() -> None:
            parent.check()
            held = core.identity(os.fstat(child))
            named = core.identity(os.stat(name, dir_fd=parent.fd, follow_symlinks=False))
            core.require(
                held == named and held[:5] == entry.stat[:5], "DIRECTORY_HELD_NAMED_CHANGED"
            )

        try:
            core.require(core.identity(os.fstat(child)) == current, "DIRECTORY_OPEN_CHANGED")
            self._state("OWN_DIRECTORY_FSYNC", confirmed=False, prefix=scope)
            sealed = sync_directory(core, child, verify, self.active)
            core.require(
                core.identity(os.fstat(child))
                == core.identity(os.stat(name, dir_fd=parent.fd, follow_symlinks=False))
                == sealed,
                "DIRECTORY_POST_SYNC_FULL9_CHANGED",
            )
            self._state("RMDIR", confirmed=False, prefix=scope)
            os.rmdir(name, dir_fd=parent.fd)
            self._state("PARENT_FSYNC", confirmed=False, prefix=scope)
            os.fsync(parent.fd)
            self._state("NONE", confirmed=True, prefix=scope)
            if entry.parts == ("default-ca",) and self.completed is not None:
                self.completed(NESTED, {"dev": current[0], "ino": current[1], "removed": True})
        except BaseException as error:
            core.close_owned([child], error)
            raise
        else:
            core.close_owned([child])

    def _retire_entry(self, entry: Any, index: Mapping[tuple[str, ...], Any]) -> None:
        self.active()
        parent = self._parent(entry.parts[:-1], index)
        try:
            parent.check()
            if stat.S_ISDIR(entry.stat[2]):
                self._rmdir_child(parent, entry)
            else:
                self._state(
                    "LEAF_UNLINK_OR_BARRIER",
                    confirmed=False,
                    prefix=NESTED if entry.parts[0] == "default-ca" else PUBLIC,
                )
                self.links.unlink(entry.parts, parent.fd, entry.parts[-1], check=parent.check)
                self._state("NONE", confirmed=True)
        except BaseException as error:
            parent.close(error)
            raise
        else:
            parent.close()

    def _remove_root(self) -> None:
        self.check()
        self._state("OWN_DIRECTORY_FSYNC", confirmed=False)
        sealed = sync_directory(self.core, self.fd, self.check, self.active)
        self.core.require(
            self.core.identity(os.fstat(self.fd))
            == self.core.identity(os.stat(self.name, dir_fd=self.parent_fd, follow_symlinks=False))
            == sealed,
            "ROOT_POST_SYNC_FULL9_CHANGED",
        )
        self._state("RMDIR", confirmed=False)
        os.rmdir(self.name, dir_fd=self.parent_fd)
        self._state("PARENT_FSYNC", confirmed=False)
        os.fsync(self.parent_fd)
        self.removed = True
        self._state("NONE", confirmed=True)
        if self.completed is not None:
            self.completed(PUBLIC, {"dev": sealed[0], "ino": sealed[1], "removed": True})

    def retire(self) -> dict[str, Any]:
        self.check()
        self.core.require(self.entries is not None, "PREFIX_PREFLIGHT_REQUIRED")
        entries = self.entries
        index = {entry.parts: entry.stat for entry in entries}
        self.preflight()
        self.core.require(self.entries == entries, "PREFIX_PLAN_CHANGED")
        for entry in sorted(entries, key=lambda item: (-len(item.parts), item.parts)):
            self._retire_entry(entry, index)
        self._remove_root()
        return {
            "dev": self.expected[0],
            "ino": self.expected[1],
            "removed": True,
            "entries": len(entries),
        }


class CurrentResources:
    """Thirteen measured prior absences and two current recorded present roots."""

    def __init__(
        self,
        core: Any,
        probe: Any,
        held_parents: Mapping[str, int],
        expected: dict[str, Any],
        *,
        guard: Callable[[], None],
        active: Callable[[], None],
        progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.core, self.probe, self.guard = (core, probe, guard)
        self._base_active, self.progress = (active, progress)
        self.parents, self.expected = (dict(held_parents), expected)
        self.data = self.nested_fd = -1
        self.opened: list[int] = []
        self.edges: list[tuple[int, str, int, tuple[int, ...]]] = []
        self.debt_edges: dict[str, tuple[int, str, int, tuple[int, ...]]] = {}
        self.active = active_with_parent_edges(core, self.edges, self._base_active)
        self.prefixes: dict[str, Any] = {}
        self.removed: list[dict[str, Any]] = []
        self.effect: dict[str, Any] = {"prefix": PUBLIC, "operation": "NONE", "confirmed": True}
        self.prior_parent_debt_settled = False
        self.preflighted = self.restored = False
        core.require(set(held_parents) == {"/", "/run", "/data"}, "CURRENT_PARENT_KEYS")
        self.current = expected["fixed_prefix_metadata_only"]
        core.require(set(self.current) == set(PROFILE) == set(probe.PREFIXES), "CURRENT_CLOSED15")
        self.births = self._births(expected)
        self.initial = self._present_and_absent()
        self._data_basis(expected)
        try:
            self.data = os.dup(held_parents["/data"])
            core.require(
                core.identity(os.fstat(self.data))
                == tuple(expected["data_parent_metadata_only"]["stat"]),
                "CURRENT_DATA_INITIAL_CHANGED",
            )
            self.parents["/opt"] = self._open_parent(("opt",))
            self.parents["/usr/local/lib"] = self._open_parent(("usr", "local", "lib"))
            for path in ("/run",):
                directory = self.parents[path]
                self.debt_edges[path] = (
                    self.parents["/"],
                    path[1:],
                    directory,
                    core.identity(os.fstat(directory))[:5],
                )
            for path in ("/opt", "/usr/local/lib"):
                self.debt_edges[path] = next(
                    edge for edge in self.edges if edge[2] == self.parents[path]
                )
            self.check_data_named()
            self._absences()
            self.recheck_legacy_entries()
            self.prefixes[PUBLIC] = DurablePrefix(
                core,
                self.parents["/run"],
                "trader-trade-portal-control",
                self.initial[PUBLIC],
                PROFILE[PUBLIC][3],
                active=self.active,
                observation=(self._completed, self.effect),
            )
            self.nested_fd = os.open("default-ca", core.DIR_FLAGS, dir_fd=self.prefixes[PUBLIC].fd)
            self.opened.append(self.nested_fd)
            self._nested_current()
        except BaseException as primary:
            self.close(primary)
            raise

    def _present_and_absent(self) -> dict[str, tuple[int, ...]]:
        present = {path for path, row in self.current.items() if row["state"] == "PRESENT"}
        self.core.require(present == PRESENT, "CURRENT_PARTIAL_PRESENT_SET")
        initial = {}
        for path, row in self.current.items():
            if path not in PRESENT:
                self.core.require(row == {"state": "ABSENT"}, "CURRENT_PRIOR_ABSENT_BASIS")
                continue
            mode, uid, gid, _allowed = PROFILE[path]
            value = tuple(row["stat"])
            self.core.require(
                row["symlink"] is False
                and len(value) == self.core.STAT_FIELDS
                and (value[:2] == self.births[path])
                and (value[2:5] == (stat.S_IFDIR | mode, uid, gid)),
                "CURRENT_PRESENT_BIRTH_METADATA",
            )
            initial[path] = value
        return initial

    def _data_basis(self, expected: dict[str, Any]) -> None:
        original = expected["public_records"]["data_before"]["public"]
        before = original["stat"]
        self.core.require(
            original["disposition"] == "LEGACY"
            and original["reader_witness"] is None
            and (original["xattr_names"] == []),
            "CURRENT_ORIGINAL_DATA_CONTRACT",
        )
        self.basis = self.core.DataBefore(
            before["dev"],
            before["ino"],
            before["uid"],
            before["gid"],
            before["mode"],
            original["entry_count"],
            original["entry_metadata_sha256"],
            (),
        )
        self.core.require(
            (self.basis.uid, self.basis.gid, self.basis.mode) == (1000, 1000, stat.S_IFDIR | 488),
            "CURRENT_ORIGINAL_DATA_ATTRIBUTES",
        )
        data_now = expected["data_parent_metadata_only"]
        self.core.require(
            data_now["state"] == "PRESENT"
            and data_now["symlink"] is False
            and (
                tuple(data_now["stat"][:5])
                == (self.basis.dev, self.basis.ino, stat.S_IFDIR | 493, 0, 0)
            ),
            "CURRENT_DATA_OBSERVED_ATTRIBUTES",
        )

    def _excluded(self) -> dict[str, tuple[int, ...]]:
        return {}

    def _absences(self) -> dict[str, Any]:
        removed = {row["path"] for row in self.removed}
        result = {}
        for path in self.current:
            if path not in PRESENT or path in removed:
                self.active()
                row = self.probe.stat_leaf(path)
                self.core.require(row == {"state": "ABSENT"}, "CURRENT_ABSENT_PREFIX_REAPPEARED")
                result[path] = row
        return result

    def _nested_current(self) -> None:
        self.active()
        named = self.core.identity(
            os.stat("default-ca", dir_fd=self.prefixes[PUBLIC].fd, follow_symlinks=False)
        )
        self.core.require(
            self.core.identity(os.fstat(self.nested_fd)) == named == self.initial[NESTED],
            "CURRENT_NESTED_HELD_NAMED_CHANGED",
        )

    def public_progress(self) -> dict[str, Any]:
        return {
            "confirmed_prefixes": [row["path"] for row in self.removed],
            "in_flight": dict(self.effect),
            "prior_absent_parent_debt_settled": self.prior_parent_debt_settled,
        }

    def _completed(self, path: str, report: dict[str, Any]) -> None:
        self.core.require(
            path in PRESENT
            and path not in {row["path"] for row in self.removed}
            and ((report["dev"], report["ino"]) == self.births[path]),
            "CURRENT_COMPLETION_BIRTH",
        )
        self.removed.append({"path": path, "result": report})
        if self.progress is not None:
            self.progress({"path": path, "result": report, **self.public_progress()})
        self.active()

    def preflight(self) -> dict[str, Any]:
        self.guard()
        self._parents_current()
        absent = self._absences()
        legacy = self.recheck_legacy_entries()
        self._nested_current()
        plan = self.prefixes[PUBLIC].preflight()
        for entry in self.prefixes[PUBLIC].entries:
            allowed = {0, 1001} if entry.parts[0] == "default-ca" else {0}
            self.core.require(entry.stat[3] in allowed, "CURRENT_PUBLIC_PREFIX_UID_SCOPE")
        self.preflighted = True
        return {"observed_prior_absent": absent, "present_prefix": plan, "legacy": legacy}

    def retire_present(self) -> dict[str, Any]:
        self.core.require(
            self.preflighted and (not self.removed) and (not self.restored), "CURRENT_PREFIX_PHASE"
        )
        self.guard()
        self._absences()
        self.recheck_legacy_entries()
        self._nested_current()
        self.prefixes[PUBLIC].retire()
        absent = self._absences()
        self.core.require(len(absent) == PREFIX_COUNT, "CURRENT_ALL15_ABSENT_REQUIRED")
        return {"prefixes": self.removed, "all15_absent": absent, **self.public_progress()}

    def _flush_prior_parent_debt(self) -> None:
        for path, names in ABSENT_GROUPS.items():
            self.effect.update(prefix=None, operation="PRIOR_PARENT_FSYNC", confirmed=False)

            def verify(path: str = path) -> None:
                self._parents_current()
                if path == "/data":
                    self.check_data_named()
                else:
                    check_parent_edges(self.core, [self.debt_edges[path]], self._base_active)

            flush_absent_parent(self.core, self.parents[path], names, verify, self.active)
        self._absences()
        self.prior_parent_debt_settled = True
        self.effect.update(operation="NONE", confirmed=True)

    def restore_data(self) -> dict[str, Any]:
        self.core.require(
            {row["path"] for row in self.removed} == PRESENT and (not self.restored),
            "CURRENT_PRESENT_RETIREMENT_REQUIRED",
        )
        self.guard()
        self.core.require(len(self._absences()) == PREFIX_COUNT, "CURRENT_ALL15_ABSENT_REQUIRED")
        self._flush_prior_parent_debt()
        self.effect.update(prefix=None, operation="DATA_RESTORE_OR_BARRIER", confirmed=False)
        report: dict[str, Any] = self.core.restore_data_fd(
            self.data, self.basis, check_named=self.check_data_named, active=self.active
        )
        self.restored = True
        self.effect.update(operation="NONE", confirmed=True)
        return report

    def verify_final(self) -> dict[str, Any]:
        self.core.require(
            self.restored and self.prior_parent_debt_settled,
            "CURRENT_DATA_RESTORE_DURABILITY_REQUIRED",
        )
        absent = self._absences()
        self.core.require(len(absent) == PREFIX_COUNT, "CURRENT_ALL15_ABSENT_REQUIRED")
        legacy = self.recheck_legacy_entries()
        info = self.core.identity(os.fstat(self.data))
        self.core.require(
            info[:5]
            == (self.basis.dev, self.basis.ino, self.basis.mode, self.basis.uid, self.basis.gid),
            "CURRENT_DATA_RESTORE_FINAL_ATTRIBUTES",
        )
        return {
            "all_prefixes_absent": absent,
            "restored_DATA_stat": list(info),
            "legacy": legacy,
            **self.public_progress(),
        }

    def _births(self, expected: dict[str, Any]) -> dict[str, tuple[int, ...]]:
        births: dict[str, tuple[int, ...]] = {}
        for name, record in expected["public_records"].items():
            if name.startswith(("native-default-prefix-", "trade-portal-prefix-")):
                row = record["public"]
                self.core.require(
                    set(row) == {"path", "identity"}
                    and row["path"] in PROFILE
                    and (row["path"] not in births),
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
            stat.S_ISDIR(root[2]) and root[3:5] == (0, 0) and (not root[2] & 18),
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
                stat.S_ISDIR(initial[2]) and initial[3:5] == (0, 0) and (not initial[2] & 18),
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
                (stat.S_IFDIR | 493, 0, 0),
                (self.basis.mode, 0, 0),
                (self.basis.mode, self.basis.uid, self.basis.gid),
            },
            "CURRENT_DATA_METADATA_STATE_CHANGED",
        )

    def recheck_legacy_entries(self) -> dict[str, Any]:
        self.check_data_named()
        result: dict[str, Any] = self.core.recheck_legacy(
            self.data, self.basis, self._excluded(), active=self.active
        )
        self.check_data_named()
        return result

    def close(self, primary: BaseException | None = None) -> None:
        errors = []
        prefixes, self.prefixes = (self.prefixes, {})
        for prefix in prefixes.values():
            try:
                prefix.close(primary)
            except BaseException as error:  # noqa: BLE001 -- Preserve every owned FD retirement failure.
                if error is not primary:
                    errors.append(error)
        descriptors, self.opened, self.data = ([*self.opened, self.data], [], -1)
        try:
            self.core.close_owned(descriptors, primary)
        except BaseException as error:  # noqa: BLE001 -- Preserve primary/ambiguous FD debt.
            if error is not primary:
                errors.append(error)
        if errors:
            if primary is not None:
                prior = primary.__cause__
                raise primary from BaseExceptionGroup(
                    "current15 resources descriptor retirement", ([prior] if prior else []) + errors
                )
            raise BaseExceptionGroup("current15 resources descriptor retirement", errors)
