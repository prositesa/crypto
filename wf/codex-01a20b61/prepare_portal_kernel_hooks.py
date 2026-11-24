"""CACHE ONLY while Root owns Kernel; exact contextual hooks for its later return."""
import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/kernel-hooks-v1"
BASE = "389541a55e5ea6a84be4cac7b42615112f54f68b"


def replace(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError("exact hook anchor refused: " + old[:90])
    return text.replace(old, new, 1)


def hooks(text):
    text = replace(text, "    from types import FrameType\n", "    from types import FrameType\n\n    from deploy.router.portal_tls import Owner as PortalTlsOwner\n")
    text = replace(text, "        self._pid_receipt_confirmed = True\n", "        self._pid_receipt_confirmed = True\n        self._portal_tls: PortalTlsOwner | None = None\n")
    point = "    def refuse_pid_receipt(self) -> None:\n"
    text = replace(text, point, '''    def bind_portal_tls(self, owner: PortalTlsOwner) -> None:
        """Internal IMAGE composition, no socket/CLI/UID permission change."""
        if self._portal_tls is not None or self._maintenance or "portal" not in self.services:
            raise SupervisorError("Portal TLS owner composition refused")
        self._portal_tls = owner

    def _start_portal(self, runtime: Runtime, now: int) -> None:
        owner = self._portal_tls
        if owner is None or not owner.ready(self.clock.wall_ns()):
            raise SupervisorError("Portal TLS native owner unavailable")
        descriptor = owner.lease()
        primary: BaseException | None = None
        try:
            group = owner.before_portal_birth()
            child = _fork_exec(
                runtime.spec.command(), runtime.spec.cwd, runtime.spec.environment(), None,
                helper_group=group, track_pidfd=True, private_read=descriptor,
            )
            # Actual Runtime ownership precedes every independent cleanup/selector effect.
            runtime.child, runtime.started, runtime.state = child, now, State.RUNNING
            runtime.kill_at = None
            owner.transfer_portal_birth(group)
            self.selector.register(child.log_fd, selectors.EVENT_READ, runtime)
            self.logs.emit("portal", "state RUNNING", now, transition=True)
        except BaseException as failure:
            owner.spawn_failed(failure)
            primary = failure
            raise
        finally:
            try:
                owner.release(descriptor)
            except BaseException as cleanup:
                if primary is not None:
                    raise primary from cleanup
                raise

''' + point)
    point = "        incoming = self.keys.pipe(uid=CORE_UID) if runtime.spec.name == \"core\" else None\n"
    text = replace(text, point, '''        if runtime.spec.name == "portal":
            self._start_portal(runtime, now)
            return
''' + point)
    point = "    def _start_tick(self, row: Runtime, now: int) -> None:\n"
    text = replace(text, point, point + '''        if row.spec.name == "portal":
            try:
                self.start(row, now)
            except (OSError, ValueError):
                if row.child is None:
                    row.state, row.retry_at = State.WAITING, now + CONFIG_RETRY * NS
                else:
                    self._terminate(row, now)
                self.logs.emit("portal", "native TLS setup HELD", now, transition=True)
            return
''')
    point = "        for pid in sorted(known - {excluded} - migration_leaders - release_pids):\n"
    text = replace(text, point, '''        portal_pids = set() if self._portal_tls is None else self._portal_tls.held_pids()
        for pid in sorted(known - {excluded} - migration_leaders - release_pids - portal_pids):
''')
    point = "    def _reap(self, now: int) -> None:\n"
    text = replace(text, point, point + '''        if self._portal_tls is not None:
            try:
                self._portal_tls.reap(now)
            except (OSError, ValueError):
                self._portal_tls.unknown()
''')
    point = "        while True:\n            try:\n                observed = os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)\n"
    text = replace(text, point, '''        if self._portal_tls is not None and self._portal_tls.owns_job():
            try:
                children = set(_native_children())
            except (OSError, SupervisorError):
                self._portal_tls.unknown()
                children = set()
            self._reap_known_children(now, children)
            return
''' + point)
    point = "        self._helper_tick(now)\n        self._installation_tick(now)\n"
    text = replace(text, point, point + '''        if self._portal_tls is not None:
            if self.stopping_at is not None:
                # A bounded refusal enters the existing independent abort path;
                # FD-only uncertainty must not leave serve polling forever.
                self._portal_tls.close()
            else:
                try:
                    self._portal_tls.tick(now, wall, stopping=False)
                except (OSError, ValueError):
                    self._portal_tls.unknown()
''')
    point = "                    self._start_tick(row, now)\n"
    text = replace(text, point, '''                    if row.spec.name == "portal" and (
                        self._portal_tls is None or not self._portal_tls.ready(wall)
                    ):
                        row.state = State.WAITING
                    else:
                        self._start_tick(row, now)
''')
    point = "        try:\n            self._abort_release()\n"
    text = replace(text, point, '''        if self._portal_tls is not None:
            try:
                self._portal_tls.close()
            except BaseException as failure:  # noqa: BLE001 -- Preserve first failure and independently retire other original owners.
                failed("Portal TLS", failure)
''' + point)
    point = "            or (self._source_migration is not None and not self._source_migration.can_close())\n        )\n        reaped = False\n"
    text = replace(text, point, '''            or (self._source_migration is not None and not self._source_migration.can_close())
            or (self._portal_tls is not None and self._portal_tls.owns_job())
        )
        reaped = False
''')
    point = "        elif isinstance(data, Runtime):\n"
    text = replace(text, point, '''        elif self._portal_tls is not None and data is self._portal_tls:
            try:
                self._portal_tls.drain()
            except (OSError, ValueError):
                self._portal_tls.unknown()
''' + point)
    point = "                        and not self._release_owned()\n"
    text = replace(text, point, point + "                        and (self._portal_tls is None or self._portal_tls.can_close())\n")
    point = "                    or self._release_run is not None\n                ):\n"
    text = replace(text, point, '''                    or self._release_run is not None
                    or (self._portal_tls is not None and not self._portal_tls.can_close())
                ):
''')
    point = "        if self._helper_group is None and (release is None or release.reaped):\n"
    text = replace(text, point, '''        if (self._helper_group is None and (release is None or release.reaped)
                and (self._portal_tls is None or self._portal_tls.can_close())):
''')
    point = "        if self._release_run is not None:\n            raise SupervisorError(\"release cleanup unconfirmed\")\n"
    text = replace(text, point, '''        if self._portal_tls is not None:
            self._portal_tls.close()
            if not self._portal_tls.can_close():
                raise SupervisorError("Portal TLS cleanup unconfirmed")
''' + point)
    text = replace(text, "    def start(self, runtime: Runtime, now: int) -> None:\n", "    def start(self, runtime: Runtime, now: int) -> None:  # noqa: PLR0912 -- Original service branches plus one closed Portal FD7 branch.\n")
    text = replace(text, "    def _reap_remaining_children(self, now: int) -> None:\n", "    def _reap_remaining_children(self, now: int) -> None:  # noqa: PLR0911 -- Keep each real native zombie anchor out of the generic waiter.\n")
    return text


def main():
    original = subprocess.run(["git", "-C", str(W), "show", BASE + ":deploy/router/supervisor.py"], check=True, capture_output=True).stdout
    candidate = hooks(original.decode()).encode()
    ast.parse(candidate)
    O.mkdir(exist_ok=True)
    (O / "candidate.py").write_bytes(candidate)
    (O / "hooks.patch").write_text("".join(difflib.unified_diff(original.decode().splitlines(keepends=True), candidate.decode().splitlines(keepends=True), fromfile="a/deploy/router/supervisor.py", tofile="b/deploy/router/supervisor.py")), encoding="utf-8", newline="\n")
    (O / "proposal.json").write_text(json.dumps({"status": "CACHE_ONLY_KERNEL_EXCLUSIVE_ROOT_NO_TRACKED_WRITE", "base": BASE,
        "before_sha256": hashlib.sha256(original).hexdigest(), "candidate_sha256": hashlib.sha256(candidate).hexdigest(),
        "adoption": "AFTER_ROOT_CLEANUP2_RETURN_CONTEXTUAL_HUNKS_ONLY", "static_runtime": "UNRUN"}, indent=2) + "\n", encoding="utf-8")
    print("Kernel hooks prepared CACHE only; Root's tracked path untouched")


if __name__ == "__main__":
    main()
