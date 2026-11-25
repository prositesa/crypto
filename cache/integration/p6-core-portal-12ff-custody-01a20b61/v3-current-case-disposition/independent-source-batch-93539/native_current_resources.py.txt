"""Current12ff closed15 observation adapter over unchanged real-FD core mechanics."""

from __future__ import annotations

# ruff: noqa: INP001, ANN401 -- Original assembled CACHE modules expose dynamic typed seams.
import os
import stat
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

PRESENT_PREFIX = "/run/trader-trade-portal-control"
PRESENT_NAME = "trader-trade-portal-control"
PREFIX_COUNT = 15
PRIVATE_MODE = 0o700
DATA_ORIGINAL_MODE = stat.S_IFDIR | 0o750
DATA_CURRENT_MODE = stat.S_IFDIR | 0o755


class CurrentResources:
    """Only the one observed surviving prefix; absence never authorizes a new birth."""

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
        self.parents = held_parents
        self.data = -1
        self.prefix: Any = None
        self.removed: list[dict[str, Any]] = []
        self.preflighted = self.restored = False
        self.expected = expected
        core.require(set(held_parents) == {"/", "/run", "/data"}, "CURRENT_PARENT_KEYS")
        current = expected["fixed_prefix_metadata_only"]
        core.require(
            set(current) == set(probe.PREFIXES) and len(current) == PREFIX_COUNT,
            "CURRENT_CLOSED_PREFIX_SET",
        )
        births = {}
        for name, record in expected["public_records"].items():
            if name.startswith(("native-default-prefix-", "trade-portal-prefix-")):
                row = record["public"]
                core.require(
                    set(row) == {"path", "identity"}
                    and row["path"] in current
                    and row["path"] not in births,
                    "CURRENT_PREFIX_BIRTH_RECORD",
                )
                value = row["identity"]
                core.require(
                    type(value) is list
                    and len(value) == core.BIRTH_FIELDS
                    and all(type(item) is int and item > 0 for item in value),
                    "CURRENT_PREFIX_BIRTH_SHAPE",
                )
                births[row["path"]] = tuple(value)
        core.require(set(births) == set(current), "CURRENT_ALL_PREFIX_BIRTHS_REQUIRED")
        present = {path for path, row in current.items() if row["state"] == "PRESENT"}
        core.require(present == {PRESENT_PREFIX}, "CURRENT_OBSERVED_PRESENT_SET")
        for path, row in current.items():
            if path != PRESENT_PREFIX:
                core.require(row == {"state": "ABSENT"}, "CURRENT_ABSENT_PREFIX_BASIS")
        row = current[PRESENT_PREFIX]
        core.require(row["symlink"] is False, "CURRENT_PREFIX_SYMLINK")
        self.prefix_initial = tuple(row["stat"])
        core.require(
            len(self.prefix_initial) == core.STAT_FIELDS
            and self.prefix_initial[:2] == births[PRESENT_PREFIX]
            and self.prefix_initial[2:5] == (stat.S_IFDIR | PRIVATE_MODE, 0, 0),
            "CURRENT_SURVIVING_PREFIX_METADATA",
        )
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
            (self.basis.uid, self.basis.gid, self.basis.mode) == (1000, 1000, DATA_ORIGINAL_MODE),
            "CURRENT_ORIGINAL_DATA_ATTRIBUTES",
        )
        data_now = expected["data_parent_metadata_only"]
        core.require(
            data_now["state"] == "PRESENT" and data_now["symlink"] is False,
            "CURRENT_DATA_PRESENT",
        )
        core.require(
            tuple(data_now["stat"][:5])
            == (self.basis.dev, self.basis.ino, DATA_CURRENT_MODE, 0, 0),
            "CURRENT_DATA_OBSERVED_ATTRIBUTES",
        )
        try:
            self.active()
            self.data = os.dup(held_parents["/data"])
            core.require(
                core.identity(os.fstat(self.data)) == tuple(data_now["stat"]),
                "CURRENT_DATA_INITIAL_CHANGED",
            )
            self.check_data_named()
            self.recheck_legacy_entries()
            self.prefix = core.Prefix(
                held_parents["/run"],
                PRESENT_NAME,
                self.prefix_initial,
                frozenset({0}),
                active=self.active,
            )
        except BaseException as primary:
            self.close(primary)
            raise

    def check_data_named(self) -> None:
        self.active()
        held = self.core.identity(os.fstat(self.data))
        named = self.core.identity(os.stat("data", dir_fd=self.parents["/"], follow_symlinks=False))
        self.core.require(
            held == named and held[:2] == (self.basis.dev, self.basis.ino),
            "CURRENT_SAME_DATA_FD_NAMED_BIRTH",
        )
        allowed = {
            (DATA_CURRENT_MODE, 0, 0),
            (self.basis.mode, 0, 0),
            (self.basis.mode, self.basis.uid, self.basis.gid),
        }
        self.core.require(held[2:5] in allowed, "CURRENT_DATA_METADATA_STATE_CHANGED")

    def check_absences(self, *, all_removed: bool = False) -> dict[str, Any]:
        result = {}
        for path in self.probe.PREFIXES:
            if path == PRESENT_PREFIX and not all_removed:
                continue
            self.active()
            row = self.probe.stat_leaf(path)
            self.core.require(row == {"state": "ABSENT"}, "CURRENT_PREFIX_NOT_ABSENT")
            result[path] = row
        self.active()
        return result

    def recheck_legacy_entries(self) -> dict[str, Any]:
        self.check_data_named()
        result: dict[str, Any] = self.core.recheck_legacy(
            self.data, self.basis, {}, active=self.active
        )
        self.check_data_named()
        return result

    def preflight(self) -> dict[str, Any]:
        self.guard()
        absent = self.check_absences()
        legacy = self.recheck_legacy_entries()
        plan = self.prefix.preflight()
        self.preflighted = True
        return {"absent_prefixes": absent, "legacy": legacy, "present_prefix": plan}

    def retire_present(self) -> dict[str, Any]:
        self.core.require(
            self.preflighted and not self.removed and not self.restored, "CURRENT_PREFIX_PHASE"
        )
        self.guard()
        self.check_absences()
        self.recheck_legacy_entries()
        report = self.prefix.retire()
        self.removed.append({"path": PRESENT_PREFIX, "result": report})
        self.check_absences(all_removed=True)
        return {"path": PRESENT_PREFIX, **report}

    def restore_data(self) -> dict[str, Any]:
        self.core.require(
            len(self.removed) == 1 and self.prefix.removed and not self.restored,
            "CURRENT_PRESENT_PREFIX_RETIREMENT_REQUIRED",
        )
        self.guard()
        self.check_absences(all_removed=True)
        report: dict[str, Any] = self.core.restore_data_fd(
            self.data, self.basis, check_named=self.check_data_named, active=self.active
        )
        self.restored = True
        return report

    def verify_final(self) -> dict[str, Any]:
        self.core.require(self.restored, "CURRENT_DATA_RESTORE_REQUIRED")
        absent = self.check_absences(all_removed=True)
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
        if self.prefix is not None:
            prefix, self.prefix = self.prefix, None
            try:
                prefix.close(primary)
            except BaseException as error:  # noqa: BLE001 -- Independent FD retirement preserves first failure.
                if error is not primary:
                    errors.append(error)
        data, self.data = self.data, -1
        try:
            self.core.close_owned([data], primary)
        except BaseException as error:  # noqa: BLE001 -- Attempt remaining descriptor retirement.
            if error is not primary:
                errors.append(error)
        if errors:
            if primary is not None:
                prior = primary.__cause__
                raise primary from BaseExceptionGroup(
                    "current resources descriptor retirement", ([prior] if prior else []) + errors
                )
            raise BaseExceptionGroup("current resources descriptor retirement", errors)
