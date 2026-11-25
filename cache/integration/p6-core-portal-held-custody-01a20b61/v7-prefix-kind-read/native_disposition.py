"""One fixed failed-case disposition, never the original case's success path."""

from __future__ import annotations

# ruff: noqa: INP001, T201, ANN401 -- CACHE coordination of the reviewed fixed native modules.
import fcntl
import json
import os
import select
import stat
import sys
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

RUN = "DIAG-P6-CORE-PORTAL-6648-TEST-20261125--role-e694271f3aa3007d33c21f979a0425bc"
HEAD = "66488808ed24257d6cdec9c03cad1c82d576f023"
DEV, INO = 19, 23074372
OWNER_PID, OWNER_BIRTH = 5511, 31614909
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
RESOURCE_NS = 30_000_000_000  # Original FUNCTIONAL_JOURNAL_WAIT_MS, not production policy.
PRIVATE_MODE = 0o700
LOCK_MODE = 0o600
STATUS_LIMIT = 65536
NAMESPACE_NS = 2_000_000_000  # Original _ROOT_ROLE_CLEAN native bound.


def require(ok: object, word: str) -> None:
    if not ok:
        raise ValueError(word)


def emit(phase: str, **values: Any) -> None:
    print(
        json.dumps(
            {
                "purpose": "EXPLICIT_FAILED_CASE_DISPOSITION_NOT_CASE_GREEN",
                "phase": phase,
                "run": RUN,
                **values,
            },
            sort_keys=True,
        ),
        flush=True,
    )


def verifier_row_matches(process: dict[str, Any], owned_rows: list[dict[str, Any]]) -> bool:
    """Only a live pidfd-associated process, projected into actual W numeric fields."""
    if process.get("state") != "OBSERVED" or process.get("pidfd_terminal") is not False:
        return False
    view = {key: process[key] for key in ("pid", "ppid", "pgid", "session", "start_ticks")}
    view["uid"] = process["credentials"]["Uid"]
    view["gid"] = process["credentials"]["Gid"]
    return any(view == row for row in owned_rows)


def verifier_rows_for_context(
    witness: dict[str, Any] | None,
    contract: dict[str, Any] | None,
    boot: str,
    mandatory_namespaces: dict[str, Any],
) -> list[dict[str, Any]]:
    """Actual W numeric fields; no synthetic Groups, status normalization or arbitrary PID list."""
    if contract is None or contract.get("format") is None or contract.get("state") is None:
        raise ValueError("TOOL_W_CONTRACT_UNBOUND_HOLD")
    if witness is None:
        raise ValueError("SAME_CALL_WITNESS_MISSING")
    require(
        witness["format"] == contract["format"] and witness["state"] == contract["state"],
        "SAME_CALL_WITNESS_NOT_COMPLETE",
    )
    require(
        witness["boot_id"] == boot and witness["namespaces"] == mandatory_namespaces,
        "SAME_CALL_WITNESS_CONTEXT_CHANGED",
    )
    rows: list[dict[str, Any]] = witness["ancestry"]
    return rows


def admitted_verifier_rows(
    witness: dict[str, Any] | None,
    contract: dict[str, Any] | None,
    boot: str,
    mandatory_namespaces: dict[str, Any],
) -> list[dict[str, Any]]:
    """Admission only within existing resource30; later boundaries use live chain+owned timers."""
    if witness is None:
        raise ValueError("SAME_CALL_WITNESS_MISSING")
    rows = verifier_rows_for_context(witness, contract, boot, mandatory_namespaces)
    now = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    require(
        0 <= now - witness["read_mono_ns"] <= RESOURCE_NS,
        "SAME_CALL_WITNESS_OUTSIDE_RESOURCE_ADMISSION",
    )
    return rows


def verifier_chain_snapshot(
    probe: Any, rows: list[dict[str, Any]], active: Callable[[], None]
) -> list[dict[str, Any]]:
    """Recheck the COMPLETE chain: absent stays absent, live matches all producer fields."""
    result = []
    for wanted in rows:
        active()
        pid = wanted["pid"]
        if pid > 1:
            actual = probe.proc_record(pid)
        else:
            require(pid == 1, "WITNESS_CHAIN_PID")
            pidfd = directory = -1
            try:
                pidfd = os.pidfd_open(pid)
                directory = os.open("/proc/1", DIRECTORY)
                actual = probe.process_from_held(pid, pidfd, directory)
            finally:
                probe.close_all((directory, pidfd), sys.exception())
        if actual["state"] == "ABSENT_AT_READ":
            result.append({"pid": pid, "state": "ABSENT_AT_READ"})
        else:
            require(verifier_row_matches(actual, [wanted]), "WITNESS_CHAIN_CHANGED_OR_UNOBSERVED")
            result.append({"pid": pid, "state": "OBSERVED", "process": wanted})
    active()
    return result


def present_verifier_rows(snapshot: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row["process"] for row in snapshot if row["state"] == "OBSERVED"]


def process_projection(
    processes: list[dict[str, Any]],
    ancestry_before: dict[str, Any],
    ancestry_after: dict[str, Any],
    unobserved: list[dict[str, Any]],
    verifier_rows: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """At-read numeric lifetime exclusion, never a trusted-infrastructure claim."""
    require(not unobserved, "PROCESS_READ_UNOBSERVED")
    require(
        ancestry_before == ancestry_after and ancestry_before["state"] == "OBSERVED_AT_READ",
        "OBSERVER_ANCESTRY_UNSTABLE",
    )
    ancestors = {item["pid"]: item for item in ancestry_before["processes"]}
    pre_case = []
    for item in processes:
        require(item["state"] == "OBSERVED", "PROCESS_NOT_OBSERVED")
        require(
            item["pgid"] != OWNER_PID and item["session"] != OWNER_PID,
            "CASE_GROUP_OR_SESSION_PRESENT",
        )
        uids = set(item["credentials"]["Uid"])
        require(not uids & {1000, 1001, 1002, 1003, 1010}, "NONROOT_CASE_ACTOR_PRESENT")
        require(0 in uids, "SELECTED_PROCESS_UNRESOLVED")
        if item == ancestors.get(item["pid"]):
            continue
        if verifier_rows is not None and verifier_row_matches(item, verifier_rows):
            continue
        try:
            require(0 < item["start_ticks"] < OWNER_BIRTH, "ROOT_PROCESS_SINCE_CASE_UNRESOLVED")
        except ValueError as primary:
            try:
                emit(
                    "UNRESOLVED_ROOT_LIFETIME_AT_READ",
                    observation_only=True,
                    owner_birth=OWNER_BIRTH,
                    process={
                        "pid": item["pid"],
                        "ppid": item["ppid"],
                        "pgid": item["pgid"],
                        "session": item["session"],
                        "start_ticks": item["start_ticks"],
                        "uid": item["credentials"]["Uid"][:4],
                        "gid": item["credentials"]["Gid"][:4],
                        "pidfd_terminal": item["pidfd_terminal"],
                    },
                )
            except BaseException as secondary:  # noqa: BLE001 -- Keep the original refusal primary if evidence output fails.
                prior = primary.__cause__
                raise primary from BaseExceptionGroup(
                    "precheck numeric evidence output", ([prior] if prior else []) + [secondary]
                )
            raise
        pre_case.append({"classification": "PRE_CASE_ROOT_PROCESS", "process": item})
    return pre_case


def stat_tuple(values: Iterable[int]) -> tuple[int, ...]:
    """Same nine producer values across native tuple and decoded JSON-list boundaries."""
    return tuple(values)


def arm_namespace_timer(timer: int, fresh: Callable[[], None]) -> None:
    """Never renew an expired resource lifetime into the original final2s phase."""
    fresh()
    os.timerfd_settime_ns(timer, initial=NAMESPACE_NS, interval=0)


class FixedDisposition:
    """Retain real FDs/flock and only the progress this invocation performed."""

    def __init__(
        self,
        probe: Any,
        core: Any,
        namespace: Any,
        expected: dict[str, Any],
        verifier_witness: dict[str, Any] | None = None,
        witness_contract: dict[str, Any] | None = None,
    ) -> None:
        self.probe, self.core, self.namespace, self.expected = probe, core, namespace, expected
        self.verifier_witness, self.witness_contract = verifier_witness, witness_contract
        self.witness_admission_checked = False
        self.opened: list[int] = []
        self.edges: list[tuple[int, str, int]] = []
        self.parents: dict[str, int] = {}
        self.base = self.stage_parent = self.lock = self.timer = -1
        self.resources: Any = None
        self.namespace_removed = self.marker_removed = False
        self.phase = "PRECHECK"
        require(
            expected["run"] == RUN
            and (expected["dev"], expected["ino"]) == (DEV, INO)
            and expected["source_head"] == HEAD
            and expected["target"] == "test",
            "FIXED_INCIDENT",
        )

    def own(self, descriptor: int) -> int:
        self.opened.append(descriptor)
        return descriptor

    def open(self) -> None:
        require(
            sys.platform == "linux"
            and os.uname().machine == "aarch64"
            and os.uname().nodename == "trader-test"
            and sys.version_info[:3] == (3, 14, 8),
            "NATIVE_P6_ONLY",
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
        self.lock = self.own(
            os.open(".runner.lock", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=runs)
        )
        self.edges.append((self.parents["/data"], "test-runs", runs))
        self.lock_parent = runs
        lock_meta = os.fstat(self.lock)
        require(
            stat.S_ISREG(lock_meta.st_mode)
            and lock_meta.st_nlink == 1
            and (lock_meta.st_uid, lock_meta.st_gid) in {(0, 0), (1000, 1000)}
            and stat.S_IMODE(lock_meta.st_mode) == LOCK_MODE,
            "EXISTING_LOCK_CUSTODY",
        )
        self.lock_identity = self.probe.identity(lock_meta)
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.fast()

    def fast(self) -> None:
        require(not select.select([self.timer], [], [], 0)[0], "DISPOSITION_DEADLINE")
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
        fcntl.flock(
            self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB
        )  # Same held FD, never unlock/overwrite.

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

    def kernel_guard(self) -> None:
        """Final live facts remain checkable after original namespace records are removed."""
        self.fast()
        self.capabilities()
        require(
            self.probe._native_namespace_view()  # noqa: SLF001 -- Reuse original closed native namespace metadata view.
            == self.expected["native_namespaces"],
            "FINAL_NAMESPACE_CONTEXT_CHANGED",
        )
        fd = os.open("/proc/sys/kernel/random/boot_id", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            require(
                os.read(fd, 129).decode("ascii").strip() == self.expected["native_boot_id"],
                "FINAL_BOOT_CHANGED",
            )
        finally:
            self.probe.close_all((fd,), sys.exception())
        require(
            self.probe.proc_record(OWNER_PID) == {"pid": OWNER_PID, "state": "ABSENT_AT_READ"},
            "FINAL_OWNER_UNRESOLVED",
        )
        verifier_rows = verifier_rows_for_context(
            self.verifier_witness,
            self.witness_contract,
            self.expected["native_boot_id"],
            self.expected["native_namespaces"]["mandatory"],
        )
        chain_before = verifier_chain_snapshot(self.probe, verifier_rows, self.fast)
        ancestry_before = self.probe.observer_ancestry(self.timer)
        names = [int(name) for name in os.listdir("/proc") if name.isdecimal() and int(name) > 1]  # noqa: PTH208 -- Transient public proc metadata names.
        require(len(names) <= self.probe.PROCESS_LIMIT, "FINAL_PROCESS_LIMIT")
        processes = []
        unobserved = []
        for pid in names:
            self.fast()
            process = self.probe.proc_record(pid)
            if process["state"] == "UNOBSERVED_CHANGED":
                unobserved.append(process)
            credentials = process.get("credentials", {}).get("Uid", [])
            if (
                set(credentials) & self.probe.ACTOR_UIDS
                or pid == OWNER_PID
                or process.get("pgid") == OWNER_PID
                or process.get("session") == OWNER_PID
            ):
                processes.append(process)
        ancestry_after = self.probe.observer_ancestry(self.timer)
        pre_case = process_projection(
            processes,
            ancestry_before,
            ancestry_after,
            unobserved,
            present_verifier_rows(chain_before),
        )
        require(
            verifier_chain_snapshot(self.probe, verifier_rows, self.fast) == chain_before,
            "WITNESS_CHAIN_CHANGED_AFTER_FINAL_BOUNDARY",
        )
        emit("ROOT_LIFETIMES_AT_READ", pre_case_root_processes=pre_case)
        self.fast()

    def guard(self) -> None:
        self.fast()
        self.capabilities()
        verifier_rows = verifier_rows_for_context(
            self.verifier_witness,
            self.witness_contract,
            self.expected["native_boot_id"],
            self.expected["native_namespaces"]["mandatory"],
        )
        if not self.witness_admission_checked:
            verifier_rows = admitted_verifier_rows(
                self.verifier_witness,
                self.witness_contract,
                self.expected["native_boot_id"],
                self.expected["native_namespaces"]["mandatory"],
            )
            self.witness_admission_checked = True
        chain_before = verifier_chain_snapshot(self.probe, verifier_rows, self.fast)
        fresh = self.probe.capture()
        require(
            fresh["native_boot_id"] == self.expected["native_boot_id"]
            and fresh["native_namespaces"] == self.expected["native_namespaces"],
            "BOOT_NAMESPACE_CHANGED",
        )
        require(
            fresh["original_pid_at_read"] == {"pid": OWNER_PID, "state": "ABSENT_AT_READ"},
            "OWNER_UNRESOLVED",
        )
        pre_case = process_projection(
            fresh["actor_group_session_processes_at_read"],
            fresh["observer_ancestry_before"],
            fresh["observer_ancestry_after"],
            fresh["unobserved_processes_at_read"],
            present_verifier_rows(chain_before),
        )
        for name, before in self.expected["public_records"].items():
            row = fresh["public_records"].get(name)
            require(
                row is not None
                and row["state"] == "READ"
                and row["sha256"] == before["sha256"]
                and stat_tuple(row["stat"]) == stat_tuple(before["stat"]),
                "PUBLIC_RECORD_CHANGED",
            )
        owner = fresh["public_records"]["bootstrap"]["public"]
        require(
            (owner["pid"], owner["pgid"], owner["session"], owner["start_ticks"])
            == (OWNER_PID, OWNER_PID, OWNER_PID, OWNER_BIRTH),
            "BOOTSTRAP_OWNER_CHANGED",
        )
        require(
            fresh["runner_lock_read_only_no_flock"]["sha256"]
            == self.expected["runner_lock_read_only_no_flock"]["sha256"],
            "LOCK_RECORD_CHANGED",
        )
        removed = (
            {row["path"] for row in self.resources.removed} if self.resources is not None else set()
        )
        for path, old in self.expected["fixed_prefix_metadata_only"].items():
            now = fresh["fixed_prefix_metadata_only"][path]
            if path in removed or old["state"] == "ABSENT":
                require(now["state"] == "ABSENT", "PREFIX_UNEXPECTEDLY_PRESENT")
            else:
                require(
                    now["state"] == "PRESENT"
                    and stat_tuple(now["stat"])[:5] == stat_tuple(old["stat"])[:5]
                    and now["symlink"] is False,
                    "REMAINING_PREFIX_CHANGED",
                )
        before = self.expected["public_records"]["data_before"]["public"]["stat"]
        data = fresh["data_parent_metadata_only"]["stat"]
        restored = self.resources is not None and self.resources.restored
        attributes = (
            (before["mode"], before["uid"], before["gid"])
            if restored
            else (self.expected["data_parent_metadata_only"]["stat"][2], 0, 0)
        )
        require(
            tuple(data[:2]) == (before["dev"], before["ino"]) and tuple(data[2:5]) == attributes,
            "DATA_PROGRESS_CHANGED",
        )
        if self.resources is not None:
            self.resources.recheck_legacy_entries()
        require(
            verifier_chain_snapshot(self.probe, verifier_rows, self.fast) == chain_before,
            "WITNESS_CHAIN_CHANGED_AFTER_BOUNDARY",
        )
        emit("ROOT_LIFETIMES_AT_READ", pre_case_root_processes=pre_case)
        self.fast()

    def execute(self) -> dict[str, Any]:
        self.open()
        self.guard()
        namespace_plan = self.namespace.capture(self.base, uid=0, gid=0, active=self.fast)
        self.resources = self.core.FixedResources(
            self.parents, self.expected, guard=self.guard, active=self.fast
        )
        core_plan = self.resources.preflight()
        emit("ALL_PREFLIGHT_COMPLETE", namespace_entries=len(namespace_plan), core=core_plan)
        for path in self.core.RETIRE_ORDER:
            self.phase = "PREFIX:" + path
            report = self.resources.retire_prefix(path)
            emit("PREFIX_RETIRED", report=report)
            self.guard()
        self.phase = "RESTORE_DATA"
        report = self.resources.restore_data()
        emit("DATA_RESTORED", report=report)
        final = self.resources.verify_final()
        self.guard()
        require(
            self.namespace.capture(self.base, uid=0, gid=0, active=self.fast) == namespace_plan,
            "NAMESPACE_CHANGED_BEFORE_FINAL_STAGE",
        )
        # Original CLEAN2s is a distinct final namespace lifetime, after resource30s completed.
        arm_namespace_timer(self.timer, self.fast)
        self.phase = "NAMESPACE_ENTRIES"
        removed = self.namespace.remove_entries(
            self.base, namespace_plan, uid=0, gid=0, active=self.fast
        )
        self.kernel_guard()
        marker = self.probe.read_record(
            self.base, "uncertainty.json", frozenset({"format", "run"}), uid=0
        )
        require(
            marker["sha256"] == self.expected["public_records"]["uncertainty"]["sha256"],
            "FINAL_UNCERTAINTY_CHANGED",
        )
        require(
            tuple(marker["stat"]) == namespace_plan["uncertainty.json"], "FINAL_MARKER_IDENTITY"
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
            raise ValueError("NAMESPACE_REMOVAL_UNPROVEN")
        return {
            "namespace_removed": True,
            "data_and_prefixes": final,
            "namespace_entries_removed": removed,
            "runner_lock_record_unchanged": True,
            "original_case_is_still_INFRA": True,
        }

    def retain_marker(self) -> str:
        if self.namespace_removed:
            return "NAMESPACE_REMOVED"
        if self.base < 0:
            return "UNOBSERVED"
        try:
            os.stat("uncertainty.json", dir_fd=self.base, follow_symlinks=False)
            return "PRESENT"  # noqa: TRY300 -- Same held namespace scope, no fallback effect.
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
        errors: list[BaseException] = []
        if self.resources is not None:
            try:
                self.resources.close(primary)
            except BaseException as error:  # noqa: BLE001 -- Attempt independent retirement preserving the initiating error.
                if error is not primary:
                    errors.append(error)
        try:
            self.probe.close_all(tuple(reversed(self.opened)), primary)
        except BaseException as error:  # noqa: BLE001 -- Attempt independent retirement preserving the initiating error.
            if error is not primary:
                errors.append(error)
        if errors:
            if primary is not None:
                prior = primary.__cause__
                raise primary from BaseExceptionGroup(
                    "disposition retirement", ([prior] if prior else []) + errors
                )
            raise BaseExceptionGroup("disposition retirement", errors)


def _run_owned(owner: FixedDisposition) -> int:
    primary: BaseException | None = None
    result: dict[str, Any] | None = None
    try:
        result = owner.execute()
    except BaseException as error:  # noqa: BLE001 -- Attempt independent retirement preserving the initiating error.
        primary = error
        try:
            marker = owner.retain_marker()
        except BaseException as marker_error:  # noqa: BLE001 -- Preserve uncertainty restoration debt.
            marker = "RETENTION_UNCONFIRMED"
            prior = error.__cause__
            error.__cause__ = BaseExceptionGroup(
                "marker retention", ([prior] if prior else []) + [marker_error]
            )
        try:
            emit(
                "PARTIAL_OR_REFUSED",
                failed_phase=owner.phase,
                error_type=type(error).__name__,
                error=str(error),
                namespace_removed=owner.namespace_removed,
                uncertainty=marker,
            )
        except BaseException as secondary:  # noqa: BLE001 -- Evidence failure cannot replace the original P6 primary.
            prior = error.__cause__
            error.__cause__ = BaseExceptionGroup(
                "partial disposition evidence", ([prior] if prior else []) + [secondary]
            )
    finally:
        owner.close(primary)
    if primary is not None:
        raise primary
    emit("DISPOSITION_COMPLETE", result=result)
    return 0


def run(
    probe: Any,
    core: Any,
    namespace: Any,
    expected: dict[str, Any],
    verifier_witness: dict[str, Any] | None = None,
    witness_contract: dict[str, Any] | None = None,
) -> int:
    return _run_owned(
        FixedDisposition(probe, core, namespace, expected, verifier_witness, witness_contract)
    )


def run_metadata_preflight(
    probe: Any,
    core: Any,
    namespace: Any,
    expected: dict[str, Any],
    verifier_witness: dict[str, Any] | None,
    witness_contract: dict[str, Any] | None,
) -> int:
    """Read-only: original custody and resource preflight; no effects or marker recovery."""
    owner = FixedDisposition(probe, core, namespace, expected, verifier_witness, witness_contract)
    primary: BaseException | None = None
    try:
        owner.open()
        owner.guard()
        owner.resources = core.FixedResources(
            owner.parents, expected, guard=owner.guard, active=owner.fast
        )
        report = owner.resources.preflight()
        owner.fast()
        emit("METADATA_PREFLIGHT_COMPLETE", observation_only=True, report=report, effects=False)
    except BaseException as error:  # noqa: BLE001 -- Preserve the actual read refusal across independent FD retirement.
        primary = error
    finally:
        owner.close(primary)
    if primary is not None:
        raise primary
    return 0
