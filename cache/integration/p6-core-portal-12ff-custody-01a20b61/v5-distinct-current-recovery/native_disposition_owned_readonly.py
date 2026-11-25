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

RUN = "DIAG-P6-CORE-PORTAL-12FF-TEST-20261125--role-6d296398fd7ef79c581bee7a8cd9b5c7"
HEAD = "12ff07ffcd71791b1d4dc32b4490254f241fb7f4"
DEV, INO = 19, 23074372
OWNER_PID, OWNER_BIRTH = 5794, 35239208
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
    readonly_invocation_rows: list[dict[str, Any]] | None = None,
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
        if readonly_invocation_rows is not None and verifier_row_matches(
            item, readonly_invocation_rows
        ):
            emit("OWN_READONLY_TRANSPORT_LIFETIME_MATCH", observation_only=True, process=item)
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
        self.restored_context: Any = None
        self.geometry: Any = None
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

    def kernel_guard(self) -> None:  # noqa: PLR0915 -- One physical guard plus once-only real-row control.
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
        emit(
            "OBSERVER_CONNECTION_LIFETIME_AT_READ",
            observation_only=True,
            boot_id=self.expected["native_boot_id"],
            namespaces=self.expected["native_namespaces"],
            ancestry_before=ancestry_before,
            ancestry_after=ancestry_after,
            chain_equal=ancestry_before == ancestry_after,
        )
        prior = self.expected.get("verified_owned_readonly_invocation")
        readonly_rows = None
        if prior is not None:
            require(
                prior["purpose"] == "FIXED5921_READ_ONLY"
                and prior["effects"] is False
                and prior["source_head"] == HEAD
                and prior["tool_head"] == "53273bd3d0af12ccabe84f97cc61ba5d7d422948"
                and prior["boot_id"] == self.expected["native_boot_id"]
                and prior["namespaces"] == self.expected["native_namespaces"],
                "OWN_READONLY_INVOCATION_CONTEXT_CHANGED",
            )
            readonly_rows = prior["ancestry"]
            # One changed-predicate control uses genuine current pidfd-backed Root rows.
            # It is not a Root-profile fixture or an execution admission certificate.
            if not getattr(self, "readonly_predicate_observed", False):
                ancestors = {item["pid"] for item in ancestry_before["processes"]}
                candidates = [
                    item
                    for item in processes
                    if item["pid"] not in ancestors
                    and item["start_ticks"] >= OWNER_BIRTH
                    and verifier_row_matches(item, present_verifier_rows(chain_before))
                ]
                if candidates:
                    actual = candidates[0]
                    wanted = {
                        key: actual[key]
                        for key in ("pid", "ppid", "pgid", "session", "start_ticks")
                    }
                    wanted.update(
                        uid=actual["credentials"]["Uid"], gid=actual["credentials"]["Gid"]
                    )
                    try:
                        process_projection([actual], ancestry_before, ancestry_after, [], [])
                    except ValueError as error:
                        require(
                            str(error) == "ROOT_PROCESS_SINCE_CASE_UNRESOLVED",
                            "PREDICATE_CONTROL_WRONG_REFUSAL",
                        )
                    else:
                        raise ValueError("PREDICATE_CONTROL_OLD_BRANCH_DID_NOT_REFUSE")
                    require(
                        process_projection(
                            [actual], ancestry_before, ancestry_after, [], [], [wanted]
                        )
                        == [],
                        "PREDICATE_CONTROL_OWN_TRANSPORT_NOT_RECOGNIZED",
                    )
                    different = dict(wanted)
                    different["start_ticks"] = OWNER_BIRTH
                    try:
                        process_projection(
                            [actual], ancestry_before, ancestry_after, [], [], [different]
                        )
                    except ValueError as error:
                        require(
                            str(error) == "ROOT_PROCESS_SINCE_CASE_UNRESOLVED",
                            "PREDICATE_CONTROL_DIFFERENT_LIFETIME_WRONG_REFUSAL",
                        )
                    else:
                        raise ValueError("PREDICATE_CONTROL_DIFFERENT_LIFETIME_ACCEPTED")
                    emit(
                        "OWN_READONLY_CHANGED_PREDICATE_CONTROL",
                        actual_pidfd_row=True,
                        original_refused=True,
                        exact_lifetime_matched=True,
                        different_birth_refused=True,
                    )
                    self.readonly_predicate_observed = True
                else:
                    emit(
                        "OWN_READONLY_CHANGED_PREDICATE_CONTROL",
                        state="NO_LIVE_DISTINCT_W_ROW_AT_READ_NOT_A_PASS",
                    )
        pre_case = process_projection(
            processes,
            ancestry_before,
            ancestry_after,
            unobserved,
            present_verifier_rows(chain_before),
            readonly_rows,
        )
        require(
            verifier_chain_snapshot(self.probe, verifier_rows, self.fast) == chain_before,
            "WITNESS_CHAIN_CHANGED_AFTER_FINAL_BOUNDARY",
        )
        emit("ROOT_LIFETIMES_AT_READ", pre_case_root_processes=pre_case)
        self.fast()

    def guard(self) -> None:
        """Remaining-only physical guard; consumed namespace files are not live authority."""
        self.kernel_guard()
        require(
            self.restored_context is not None and self.geometry is not None,
            "RESTORED_CONTEXT_UNBOUND",
        )
        self.restored_context.observe(self, self.geometry)
        self.fast()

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
