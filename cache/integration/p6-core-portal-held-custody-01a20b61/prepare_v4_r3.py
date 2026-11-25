"""CACHE source preparation only. No PLAN, native or remote execution."""
import ast
from pathlib import Path

A = Path(__file__).resolve().parent
OLD = A / "v4-disposition"
NEW = A / "v4-r3-disposition"
NEW.mkdir(exist_ok=False)
for name in ("retire_once.py", "native_prefix_retirement.py", "namespace_mechanics.py", "reconstruct_public_records.py"):
    (NEW / name).write_bytes((OLD / name).read_bytes())
body = (A / "v4-r2-disposition/native_disposition.py").read_text()
addition = '''def process_projection(
    processes: list[dict[str, Any]],
    ancestry_before: dict[str, Any],
    ancestry_after: dict[str, Any],
    unobserved: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """At-read numeric lifetime exclusion, never a trusted-infrastructure claim."""
    require(not unobserved, "PROCESS_READ_UNOBSERVED")
    require(
        ancestry_before == ancestry_after
        and ancestry_before["state"] == "OBSERVED_AT_READ",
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
        require(0 < item["start_ticks"] < OWNER_BIRTH, "ROOT_PROCESS_SINCE_CASE_UNRESOLVED")
        pre_case.append({"classification": "PRE_CASE_ROOT_PROCESS", "process": item})
    return pre_case


'''
anchor = "class FixedDisposition:"
assert body.count(anchor) == 1
body = body.replace(anchor, addition + anchor)
start = body.index('        names = [int(name) for name in os.listdir("/proc")')
end = body.index('\n    def guard(self)', start)
body = body[:start] + '''        ancestry_before = self.probe.observer_ancestry(self.timer)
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
        pre_case = process_projection(processes, ancestry_before, ancestry_after, unobserved)
        emit("ROOT_LIFETIMES_AT_READ", pre_case_root_processes=pre_case)
        self.fast()
''' + body[end:]
old = '''        require(
            fresh["original_pid_at_read"] == {"pid": OWNER_PID, "state": "ABSENT_AT_READ"}
            and not fresh["actor_group_session_processes_at_read"]
            and not fresh["unobserved_processes_at_read"],
            "OWNER_OR_ACTORS_UNRESOLVED",
        )'''
new = '''        require(
            fresh["original_pid_at_read"] == {"pid": OWNER_PID, "state": "ABSENT_AT_READ"},
            "OWNER_UNRESOLVED",
        )
        pre_case = process_projection(
            fresh["actor_group_session_processes_at_read"],
            fresh["observer_ancestry_before"],
            fresh["observer_ancestry_after"],
            fresh["unobserved_processes_at_read"],
        )
        emit("ROOT_LIFETIMES_AT_READ", pre_case_root_processes=pre_case)'''
assert body.count(old) == 1
body = body.replace(old, new)
ast.parse(body)
(NEW / "native_disposition.py").write_text(body, newline="\n")
host = (NEW / "retire_once.py").read_text().replace('PROBE = A.parent / "v3-r2-worker/native_readonly_probe.py"', 'PROBE = A.parent / "v3-root-scope-read/native_readonly_probe.py"')
anchor = '''        (
            "READ-P6-CORE-PORTAL-E694-20261125.zip",
            "fa2644921396b0e022dfbf8b6e38b103a8eb4b156443ad68ce47382d912d4266",
        ),'''
assert host.count(anchor) == 1
host = host.replace(anchor, anchor + '''
        (
            "READ-P6-ROOT-SCOPE-E694-20261125.zip",
            "c58c6d1b7718ad2e56db622b49b5b09c7e9cc6b664c354f811d3bad233c82bd2",
        ),''')
anchor = '\n\ndef execute() -> int:'
assert host.count(anchor) == 1
host = host.replace(anchor, '''
    latest = A.parent / "v3-root-scope-read/observation/public-facts.json"
    if hashlib.sha256(latest.read_bytes()).hexdigest() != "62da7862b2469dfba5ac0c6cfeca6f03a3614d80346e0aec0f34c1f81507ee3e":
        raise RuntimeError("Retained actual Root-scope observation changed")
''' + anchor)
(NEW / "retire_once.py").write_text(host, newline="\n")
print(NEW)
