"""Fixed P7 failed TTL disposition; no retry, prefix deletion or DATA restoration."""

from __future__ import annotations

# ruff: noqa: INP001, T201, ANN401 -- Fixed CACHE coordinator of reviewed native mechanisms.
import fcntl
import hashlib
import json
import os
import re
import select
import stat
import sys
import time
from typing import Any

RUN = "DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125--role-28065dcd445a89c8064e3ddf842a396e"
HEAD = "73768959738008a3ae79e310128c6d67f3198fbf"
DEV, INO = 27, 36966953
OWNER_PID, OWNER_BIRTH = 6380, 32238773
PREVIOUS_UNKNOWN_ROOTS = (
    (6394, 32675876),
    (6396, 32675885),
    (6404, 33203044),
    (6414, 33310753),
    (6416, 33310762),
)
ACTOR_UIDS = frozenset({1000, 1001, 1101, 1120, 1131})
PREFIXES = ("/run/brain", "/data/bin", "/home/ai")
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
RESOURCE_NS = 30_000_000_000
NAMESPACE_NS = 2_000_000_000
PRIVATE_MODE = 0o700
LOCK_MODE = 0o600
STATUS_LIMIT = 65536
DATA_ENTRY_LIMIT = 4096
ID_WIDTH = 4


class DispositionRefusedError(ValueError):
    """Closed reason and public numeric facts; never raw messages or an owner guess."""

    def __init__(self, reason: str, item: dict[str, Any] | None = None) -> None:
        if re.fullmatch(r"[A-Z0-9_]{1,64}", reason) is None:
            reason = "INVALID_CLOSED_REASON"
        item = item or {}
        numeric = {
            key: item[key] if type(item.get(key)) is int else "UNKNOWN"
            for key in ("pid", "start_ticks", "ppid", "pgid", "session")
        }
        uids = item.get("credentials", {}).get("Uid", [])
        self.facts = {
            **numeric,
            "uid": uids if type(uids) is list and all(type(v) is int for v in uids) else "UNKNOWN",
            "reason": reason,
            "state": item.get("state")
            if item.get("state") in {"OBSERVED", "ABSENT_AT_READ", "UNOBSERVED_CHANGED"}
            else "UNKNOWN",
        }
        super().__init__(reason)


def require(ok: object, word: str) -> None:
    if not ok:
        raise DispositionRefusedError(word)


def emit(phase: str, **values: Any) -> None:
    print(
        json.dumps(
            {
                "purpose": "FIXED_P7_FAILED_TTL_DISPOSITION_NOT_CASE_GREEN",
                "phase": phase,
                "run": RUN,
                **values,
            },
            sort_keys=True,
        ),
        flush=True,
    )


def process_projection(
    processes: list[dict[str, Any]],
    ancestry_before: dict[str, Any],
    ancestry_after: dict[str, Any],
    unobserved: list[dict[str, Any]],
    current_check: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Same-boot fresh-fork temporal relation; never a PID/infrastructure whitelist."""
    if unobserved:
        raise DispositionRefusedError("PROCESS_READ_UNOBSERVED", unobserved[0])
    require(
        ancestry_before == ancestry_after
        and ancestry_before.get("state") == "OBSERVED_CHAIN_TO_PID1_RECHECKED",
        "OBSERVER_ANCESTRY_UNSTABLE",
    )
    ancestors = {row["pid"]: row for row in ancestry_before["nodes"]}
    pre_case = []
    for item in processes:

        def refuse(word: str, item: dict[str, Any] = item) -> None:
            raise DispositionRefusedError(word, item)

        if item.get("state") != "OBSERVED":
            refuse("PROCESS_NOT_OBSERVED")
        if item.get("pgid") == OWNER_PID or item.get("session") == OWNER_PID:
            refuse("CASE_GROUP_OR_SESSION_PRESENT")
        uids = set(item.get("credentials", {}).get("Uid", []))
        if uids & ACTOR_UIDS:
            refuse("NONROOT_CASE_ACTOR_PRESENT")
        if 0 not in uids:
            refuse("SELECTED_PROCESS_UNRESOLVED")
        if item == ancestors.get(item["pid"]):
            continue
        projection = numeric_lifetime(item)
        if projection is not None and projection == current_check.get(item["pid"]):
            continue
        birth = item.get("start_ticks")
        if type(birth) is not int or not 0 < birth < OWNER_BIRTH:
            refuse("ROOT_PROCESS_SINCE_CASE_UNRESOLVED")
        pre_case.append(
            {"classification": "PRE_CASE_ROOT_PROCESS_NOT_INFRASTRUCTURE", "process": item}
        )
    return pre_case


def previous_unknown_projection(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Only explicit absence of each fixed PID; no changed-birth/transport whitelist."""
    require(len(rows) == len(PREVIOUS_UNKNOWN_ROOTS), "FIXED_UNKNOWN_ROOT_COUNT")
    result = []
    for (pid, previous_birth), row in zip(PREVIOUS_UNKNOWN_ROOTS, rows, strict=True):
        if row != {"pid": pid, "state": "ABSENT_AT_READ"}:
            raise DispositionRefusedError("PREVIOUS_UNKNOWN_ROOT_NOT_ABSENT", row)
        result.append({"pid": pid, "previous_birth": previous_birth, "state": "ABSENT_AT_READ"})
    return result


def numeric_lifetime(item: dict[str, Any]) -> dict[str, Any] | None:
    """Only public exact lifetime fields; no PID/parent/session-only acceptance."""
    fields = ("pid", "start_ticks", "ppid", "pgid", "session")
    credentials = item.get("credentials", {})
    if item.get("state") != "OBSERVED" or item.get("pidfd_terminal") is not False:
        return None
    if any(type(item.get(key)) is not int for key in fields):
        return None
    if any(
        type(credentials.get(key)) is not list
        or len(credentials[key]) != ID_WIDTH
        or any(type(value) is not int or value < 0 for value in credentials[key])
        for key in ("Uid", "Gid")
    ):
        return None
    return {
        **{key: item[key] for key in fields},
        "uid": credentials["Uid"],
        "gid": credentials["Gid"],
    }


def current_check_matches(
    witness: dict[str, Any], before: dict[int, dict[str, Any]], after: dict[int, dict[str, Any]]
) -> dict[int, dict[str, Any]]:
    """An ended W self is not a live match; only complete equal rows are eligible."""
    return {
        row["pid"]: row
        for row in witness["ancestry"]
        if numeric_lifetime(before[row["pid"]]) == row == numeric_lifetime(after[row["pid"]])
    }


class FixedDisposition:
    """The one incident namespace, same named flock, and no /data/prefix mutations."""

    def __init__(
        self, probe: Any, namespace: Any, expected: dict[str, Any], check_witness: dict[str, Any]
    ) -> None:
        self.probe, self.namespace, self.expected = probe, namespace, expected
        self.check_witness = check_witness
        self.opened: list[int] = []
        self.edges: list[tuple[int, str, int]] = []
        self.parents: dict[str, int] = {}
        self.base = self.stage_parent = self.lock = self.timer = -1
        self.namespace_removed = self.marker_removed = False
        self.phase = "PRECHECK"
        self.namespace_progress = namespace.NamespaceProgress()
        require(
            expected["run"] == RUN
            and (expected["dev"], expected["ino"]) == (DEV, INO)
            and expected["source_head"] == HEAD
            and expected["target"] == "test2",
            "FIXED_INCIDENT",
        )

    def own(self, descriptor: int) -> int:
        self.opened.append(descriptor)
        return descriptor

    def open(self) -> None:
        require(
            sys.platform == "linux"
            and os.uname().machine == "aarch64"
            and os.uname().nodename == "trader-test2"
            and sys.version_info[:3] == (3, 14, 8),
            "NATIVE_P7_ONLY",
        )
        require(
            os.getresuid() == os.getresgid() == (0, 0, 0) and os.getgroups() == [0], "ROOT_PROFILE"
        )
        self.timer = self.own(
            os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        )
        os.timerfd_settime_ns(self.timer, initial=RESOURCE_NS, interval=0)
        root = self.own(os.open("/", DIRECTORY))
        self.parents["/"] = root
        for path in ("/run", "/data"):
            fd = self.own(os.open(path[1:], DIRECTORY, dir_fd=root))
            self.parents[path] = fd
            self.edges.append((root, path[1:], fd))
        current = root
        for name in ("scratch", "linux-gate-installed-role", RUN):
            parent = current
            current = self.own(os.open(name, DIRECTORY, dir_fd=parent))
            self.edges.append((parent, name, current))
            meta = os.fstat(current)
            require(
                (meta.st_uid, meta.st_gid) == (0, 0) and not meta.st_mode & 0o022, "STAGING_PARENT"
            )
            if name != "scratch":
                require(stat.S_IMODE(meta.st_mode) == PRIVATE_MODE, "STAGING_MODE")
            if name == RUN:
                self.stage_parent = parent
        self.base = current
        require((os.fstat(current).st_dev, os.fstat(current).st_ino) == (DEV, INO), "STAGING_BIRTH")
        runs = self.own(os.open("test-runs", DIRECTORY, dir_fd=self.parents["/data"]))
        self.edges.append((self.parents["/data"], "test-runs", runs))
        self.lock_parent = runs
        self.lock = self.own(
            os.open(".runner.lock", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=runs)
        )
        meta = os.fstat(self.lock)
        require(
            stat.S_ISREG(meta.st_mode)
            and meta.st_nlink == 1
            and (meta.st_uid, meta.st_gid) == (0, 0)
            and stat.S_IMODE(meta.st_mode) == LOCK_MODE,
            "EXISTING_LOCK_CUSTODY",
        )
        self.lock_identity = self.probe.identity(meta)
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.fast()

    def fast(self) -> None:
        require(not select.select([self.timer], [], [], 0)[0], "DISPOSITION_DEADLINE")
        self.association()

    def association(self) -> None:
        """Held namespace and lock, also required for recovery after the timer expires."""
        for parent, name, child in self.edges:
            if self.namespace_removed and name == RUN:
                continue
            require(
                self.probe.identity(os.fstat(child))[:5]
                == self.probe.identity(os.stat(name, dir_fd=parent, follow_symlinks=False))[:5],
                "HELD_ANCESTOR_CHANGED",
            )
        require(
            self.probe.identity(os.fstat(self.lock))
            == self.lock_identity
            == self.probe.identity(
                os.stat(".runner.lock", dir_fd=self.lock_parent, follow_symlinks=False)
            ),
            "RUNNER_LOCK_CHANGED",
        )
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def capabilities(self) -> None:
        fd = os.open("/proc/self/status", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            raw = os.read(fd, 65537)
            require(len(raw) <= STATUS_LIMIT, "ROOT_CAP_LIMIT")
            rows = [line.split()[1] for line in raw.splitlines() if line.startswith(b"CapEff:")]
            required = (1 << 0) | (
                1 << 1
            )  # Existing CHOWN and DAC_OVERRIDE only; no capability raised.
            require(
                len(rows) == 1 and int(rows[0], 16) & required == required, "EXISTING_CAPS_REQUIRED"
            )
        finally:
            self.probe.close_all((fd,), sys.exception())

    def data_guard(self) -> None:
        self.fast()
        fd = self.parents["/data"]
        before = self.probe.identity(os.fstat(fd))
        original = self.expected["public_records"]["data_before"]["public"]
        base = original["stat"]
        require(
            before[:5] == (base["dev"], base["ino"], base["mode"], base["uid"], base["gid"]),
            "DATA_BEFORE_ATTRIBUTES_CHANGED",
        )
        require(
            before == tuple(self.expected["data_parent_metadata_only"]["stat"]),
            "DATA_PARENT_CHANGED",
        )
        require(not os.listxattr(fd), "DATA_XATTRS_CHANGED")
        names = sorted(os.listdir(fd))  # noqa: PTH208 -- Held DATA FD, no path traversal.
        require(len(names) <= DATA_ENTRY_LIMIT, "DATA_ENTRY_LIMIT")
        entries = []
        for name in names:
            self.fast()
            require(name not in {"", ".", ".."} and "/" not in name, "DATA_ENTRY_NAME")
            meta = os.stat(name, dir_fd=fd, follow_symlinks=False)
            entries.append([name, meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid])
        require(
            self.probe.identity(os.fstat(fd)) == before and not os.listxattr(fd),
            "DATA_INVENTORY_CHANGED",
        )
        require(
            len(entries) == original["entry_count"]
            and hashlib.sha256(self.probe.canonical(entries)).hexdigest()
            == original["entry_metadata_sha256"],
            "LEGACY_TWO_METADATA_CHANGED",
        )
        for path in PREFIXES:
            require(self.probe.stat_leaf(path)["state"] == "ABSENT", "PREFIX_UNEXPECTEDLY_PRESENT")
        self.fast()

    def check_context(self) -> None:
        """Fresh SAME-call context inside the original active30s/final2s timer."""
        self.fast()
        namespace = self.probe._native_namespace_view()  # noqa: SLF001 -- Original public namespace helper, unchanged.
        self.fast()
        require(
            namespace["mandatory"]
            == self.check_witness["namespaces"]
            == self.expected["native_namespaces"]["mandatory"],
            "CURRENT_CHECK_NAMESPACE_CHANGED",
        )
        self.fast()
        fd = os.open("/proc/sys/kernel/random/boot_id", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            boot = os.read(fd, 129).decode("ascii").strip()
            self.fast()
            require(
                boot == self.check_witness["boot_id"] == self.expected["native_boot_id"],
                "CURRENT_CHECK_BOOT_CHANGED",
            )
        finally:
            self.probe.close_all((fd,), sys.exception())
        self.fast()

    def check_samples(self) -> dict[int, dict[str, Any]]:
        self.fast()
        rows = self.check_witness["ancestry"]
        require(len(rows) <= self.probe.ANCESTOR_LIMIT, "CURRENT_CHECK_ANCESTRY_BOUND")
        result = {}
        for row in rows:
            self.fast()
            result[row["pid"]] = self.probe.proc_record(row["pid"])
            self.fast()
        return result

    def kernel_guard(self) -> None:
        self.fast()
        self.capabilities()
        require(
            self.probe._native_namespace_view() == self.expected["native_namespaces"],  # noqa: SLF001 -- Exact reused standalone namespace definition.
            "NAMESPACE_CONTEXT_CHANGED",
        )
        fd = os.open("/proc/sys/kernel/random/boot_id", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            require(
                os.read(fd, 129).decode("ascii").strip() == self.expected["native_boot_id"],
                "BOOT_CHANGED",
            )
        finally:
            self.probe.close_all((fd,), sys.exception())
        owner = self.probe.proc_record(OWNER_PID)
        if owner != {"pid": OWNER_PID, "state": "ABSENT_AT_READ"}:
            raise DispositionRefusedError("OWNER_UNRESOLVED", owner)
        previous_unknown = []
        for pid, _previous_birth in PREVIOUS_UNKNOWN_ROOTS:
            self.fast()
            previous_unknown.append(self.probe.proc_record(pid))
        emit("PREVIOUS_UNKNOWN_ROOTS_AT_READ", rows=previous_unknown_projection(previous_unknown))
        self.check_context()
        check_before = self.check_samples()
        ancestry_before = self.probe.observed_ancestor_chain(os.getpid(), self.timer)
        names = [int(n) for n in os.listdir("/proc") if n.isdecimal() and int(n) >= 1]  # noqa: PTH208 -- Transient public proc names, no private reads.
        require(len(names) <= self.probe.PROCESS_LIMIT, "PROCESS_LIMIT")
        processes = []
        unknown = []
        for pid in names:
            self.fast()
            row = self.probe.proc_record(pid)
            if row["state"] == "UNOBSERVED_CHANGED":
                unknown.append(row)
            uids = set(row.get("credentials", {}).get("Uid", []))
            if (
                0 in uids
                or uids & ACTOR_UIDS
                or pid == OWNER_PID
                or row.get("pgid") == OWNER_PID
                or row.get("session") == OWNER_PID
            ):
                processes.append(row)
        ancestry_after = self.probe.observed_ancestor_chain(os.getpid(), self.timer)
        check_after = self.check_samples()
        self.check_context()
        current_check = current_check_matches(self.check_witness, check_before, check_after)
        self.fast()
        classified = process_projection(
            processes, ancestry_before, ancestry_after, unknown, current_check
        )
        emit(
            "ROOT_LIFETIMES_AT_READ",
            pre_case_root_processes=classified,
            current_own_check_numeric_matches=list(current_check.values()),
            matches_are_not_ownership_or_infrastructure=True,
        )
        self.data_guard()
        self.fast()

    def guard(self) -> None:
        self.kernel_guard()
        for name, before in self.expected["public_records"].items():
            filename = {
                "bootstrap": "bootstrap-owner.json",
                "owner": "owner.json",
                "uncertainty": "uncertainty.json",
                "data_before": "trade-portal-data-before.json",
            }.get(name, name)
            fields = frozenset(before["public"])
            row = self.probe.read_record(self.base, filename, fields, uid=0)
            require(
                row["sha256"] == before["sha256"] and row["stat"] == tuple(before["stat"]),
                "PUBLIC_RECORD_CHANGED",
            )
        bootstrap = self.expected["public_records"]["bootstrap"]["public"]
        require(
            (bootstrap["pid"], bootstrap["pgid"], bootstrap["session"], bootstrap["start_ticks"])
            == (OWNER_PID, OWNER_PID, OWNER_PID, OWNER_BIRTH),
            "BOOTSTRAP_OWNER_CHANGED",
        )
        lock = self.probe.runner_lock()
        require(
            lock["state"] == "READ"
            and lock["public"]["run"] == RUN
            and lock["sha256"] == self.expected["runner_lock_read_only_no_flock"]["sha256"]
            and tuple(lock["stat"]) == self.lock_identity,
            "LOCK_RECORD_CHANGED",
        )
        require(
            self.probe.stat_leaf("/scratch/linux-gate-installed-role/" + RUN + "/result.json")[
                "state"
            ]
            == "ABSENT"
            and self.probe.stat_leaf(
                "/scratch/linux-gate-installed-role/" + RUN + "/namespace-census.json"
            )["state"]
            == "ABSENT",
            "UNEXPECTED_SUCCESS_OR_CENSUS",
        )
        self.fast()

    def execute(self) -> dict[str, Any]:
        self.open()
        self.guard()
        plan = self.namespace.capture(self.base, uid=0, gid=0, active=self.fast)
        emit("ALL_PREFLIGHT_COMPLETE", namespace_entries=len(plan), prefix_or_DATA_effects=False)
        self.guard()
        require(
            self.namespace.capture(self.base, uid=0, gid=0, active=self.fast) == plan,
            "STAGING_CHANGED",
        )
        self.fast()
        os.timerfd_settime_ns(self.timer, initial=NAMESPACE_NS, interval=0)
        self.phase = "NAMESPACE_ENTRIES"
        count = self.namespace.remove_entries(
            self.base, plan, uid=0, gid=0, active=self.fast, progress=self.namespace_progress
        )
        self.kernel_guard()
        marker = self.probe.read_record(
            self.base, "uncertainty.json", frozenset({"format", "run"}), uid=0
        )
        require(
            marker["sha256"] == self.expected["public_records"]["uncertainty"]["sha256"]
            and tuple(marker["stat"]) == plan["uncertainty.json"],
            "FINAL_MARKER_CHANGED",
        )
        self.phase = "FINAL_MARKER_AND_NAMESPACE"
        self.fast()
        os.unlink("uncertainty.json", dir_fd=self.base)
        self.marker_removed = True
        os.fsync(self.base)
        require(
            self.probe.identity(os.stat(RUN, dir_fd=self.stage_parent, follow_symlinks=False))[:2]
            == (DEV, INO),
            "FINAL_NAMESPACE_CHANGED",
        )
        self.fast()
        os.rmdir(RUN, dir_fd=self.stage_parent)
        self.namespace_removed = True
        os.fsync(self.stage_parent)
        try:
            os.stat(RUN, dir_fd=self.stage_parent, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise DispositionRefusedError("NAMESPACE_REMOVAL_UNPROVEN")
        return {
            "namespace_removed": True,
            "namespace_entries_removed": count,
            "namespace_progress": self.namespace_progress.public(),
            "prefixes_modified": False,
            "DATA_modified": False,
            "runner_lock_record_unchanged": True,
            "original_case_still_INFRA": True,
        }

    def retain_marker(self) -> str:
        if self.namespace_removed:
            return "NAMESPACE_REMOVED"
        if self.base < 0:
            return "UNOBSERVED"
        self.association()
        try:
            marker = self.probe.read_record(
                self.base, "uncertainty.json", frozenset({"format", "run"}), uid=0
            )
            original = self.expected["public_records"]["uncertainty"]
            require(
                marker["sha256"] == original["sha256"]
                and marker["stat"] == tuple(original["stat"]),
                "RETAINED_MARKER_CHANGED",
            )
            return "PRESENT_VERIFIED"  # noqa: TRY300 -- Verified held original marker, no effect.
        except FileNotFoundError:
            if not self.marker_removed:
                return "MISSING_UNEXPECTEDLY"
        # Only recover our own last-step marker removal after exact base/path identity recheck.
        require(
            self.probe.identity(os.fstat(self.base))[:2]
            == (DEV, INO)
            == self.probe.identity(os.stat(RUN, dir_fd=self.stage_parent, follow_symlinks=False))[
                :2
            ],
            "MARKER_RESTORE_SCOPE",
        )
        raw = self.probe.canonical({"format": "linux-gate.role-uncertainty.v1", "run": RUN})
        fd = os.open(
            "uncertainty.json",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o444,
            dir_fd=self.base,
        )
        try:
            require(os.write(fd, raw) == len(raw), "MARKER_RESTORE_WRITE")
            os.fchmod(fd, 0o444)
            os.fsync(fd)
            os.fsync(self.base)
        finally:
            self.probe.close_all((fd,), sys.exception())
        return "RESTORED_AFTER_OWN_LAST_STEP_FAILURE"

    def close(self, primary: BaseException | None) -> None:
        self.probe.close_all(tuple(reversed(self.opened)), primary)


def run(probe: Any, namespace: Any, expected: dict[str, Any], check_witness: dict[str, Any]) -> int:
    owner = FixedDisposition(probe, namespace, expected, check_witness)
    primary = None
    result = None
    try:
        result = owner.execute()
    except BaseException as error:  # noqa: BLE001 -- Preserve the initiating effect failure and retain the marker.
        primary = error
        retention_error = None
        try:
            marker = owner.retain_marker()
        except BaseException as marker_error:  # noqa: BLE001 -- Retain the primary failure and independent retention failure.
            marker = "RETENTION_UNCONFIRMED"
            retention_error = {
                "error_type": type(marker_error).__name__,
                "reason": marker_error.facts["reason"]
                if isinstance(marker_error, DispositionRefusedError)
                else "RETENTION_MECHANISM_FAILURE",
                "errno": getattr(marker_error, "errno", None),
            }
            prior = error.__cause__
            error.__cause__ = BaseExceptionGroup(
                "marker retention", ([prior] if prior else []) + [marker_error]
            )
        try:
            emit(
                "PARTIAL_OR_REFUSED",
                failed_phase=owner.phase,
                error_type=type(error).__name__,
                errno=getattr(error, "errno", None),
                facts=getattr(error, "facts", None),
                namespace_removed=owner.namespace_removed,
                uncertainty=marker,
                retention_error=retention_error,
                namespace_progress=owner.namespace_progress.public(),
            )
        except BaseException as output_error:  # noqa: BLE001 -- Evidence output is secondary to the initiating effect refusal.
            prior = error.__cause__
            error.__cause__ = BaseExceptionGroup(
                "refusal evidence output", ([prior] if prior else []) + [output_error]
            )
    finally:
        owner.close(primary)
    if primary is not None:
        return 3
    emit("DISPOSITION_COMPLETE", result=result)
    return 0
