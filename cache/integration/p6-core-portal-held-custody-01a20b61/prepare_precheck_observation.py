"""CACHE preparation only. No runtime, remote command or effect."""
import ast
from pathlib import Path

B = Path(__file__).resolve().parent
OLD = B / "v4-r3-disposition"
NEW = B / "v4-precheck-observation"
NEW.mkdir(exist_ok=False)
for name in ("native_prefix_retirement.py", "namespace_mechanics.py", "native_readonly_probe.py", "actual-root-facts.json", "projection_selfcheck.py"):
    (NEW / name).write_bytes((OLD / name).read_bytes())
body = (OLD / "native_disposition.py").read_text()
anchor = '        require(0 < item["start_ticks"] < OWNER_BIRTH, "ROOT_PROCESS_SINCE_CASE_UNRESOLVED")'
replacement = '''        try:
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
            raise'''
assert body.count(anchor) == 1
body = body.replace(anchor, replacement)
body += '''

def run_precheck(probe: Any, core: Any, namespace: Any, expected: dict[str, Any]) -> int:
    """Only the original readonly open/firstguard/close lifetime; no execute/resources."""
    owner = FixedDisposition(probe, core, namespace, expected)
    primary: BaseException | None = None
    try:
        owner.open()
        owner.guard()
    except BaseException as error:  # noqa: BLE001 -- Archive the initiating real guard failure, never run effects.
        primary = error
        try:
            emit(
                "PRECHECK_ONLY_REFUSED",
                error_type=type(error).__name__,
                error=str(error),
                effect_attempted=False,
            )
        except BaseException as secondary:  # noqa: BLE001 -- Keep the original guard failure primary.
            prior = error.__cause__
            error.__cause__ = BaseExceptionGroup(
                "precheck terminal evidence", ([prior] if prior else []) + [secondary]
            )
    finally:
        owner.close(primary)
    if primary is not None:
        raise primary
    emit(
        "PRECHECK_ONLY_GUARD_COMPLETE",
        guard_complete=True,
        effect_attempted=False,
        readonly_descriptors_retired=True,
    )
    return 0
'''
ast.parse(body)
(NEW / "native_disposition.py").write_text(body, newline="\n")
host = (OLD / "retire_once.py").read_text()
host = host.replace('"""Fixed manual-Root disposition driver; default HOLD, no product acceptance."""', '"""Fixed readonly firstguard observation; default HOLD, no resource/effect entry point."""')
host = host.replace('LABEL = "DISPOSE-P6-CORE-PORTAL-E694-20261125"', 'LABEL = "READ-P6-E694-PRECHECK-ROOT-20261125"')
host = host.replace("modules['coordinator'].run(", "modules['coordinator'].run_precheck(")
anchor = '''        (
            "READ-P6-ROOT-SCOPE-E694-20261125.zip",
            "c58c6d1b7718ad2e56db622b49b5b09c7e9cc6b664c354f811d3bad233c82bd2",
        ),'''
assert host.count(anchor) == 1
host = host.replace(anchor, anchor + '''
        (
            "DISPOSE-P6-CORE-PORTAL-E694-20261125.zip",
            "b16adf7603a0d05f9ee2322a51d86ca6a9282faa53353208112fd4965ee29286",
        ),''')
host = host.replace('def execute() -> int:', 'def observe() -> int:').replace('    return execute()', '    return observe()')
start = host.index('    retained = load(A / "reconstruct_public_records.py"')
end = host.index('    output = A / "disposition"', start)
host = host[:start] + '    output = A / "observation"' + host[end + len('    output = A / "disposition"'):]
host = host.replace('"purpose": "EXPLICIT_MANUAL_ROOT_FAILED_CASE_DISPOSITION"', '"purpose": "READ_ONLY_ORIGINAL_FIRSTGUARD_NUMERIC_OBSERVATION_NO_EFFECT"')
host = host.replace('            "retained_public_archive": records["archive_sha256"],', '            "retained_public_archive": manifest["retained_public_archive_sha256"],')
host = host.replace('"DISPOSITION_COMPLETE"', '"PRECHECK_ONLY_GUARD_COMPLETE"')
host = host.replace('complete[0]["result"]["namespace_removed"] is not True', 'complete[0].get("guard_complete") is not True or complete[0].get("effect_attempted") is not False')
host = host.replace('"purpose": "MANUAL_ROOT_DISPOSITION_NOT_NATIVE_CASE_ACCEPTANCE"', '"purpose": "PRECHECK_READ_ONLY_NOT_EFFECT_OR_NATIVE_CASE_ACCEPTANCE"')
host = host.replace('"Disposition completion unproven; retain records"', '"Readonly firstguard completion unproven; retain records"')
host = host.replace('"state": "HOLD_PREPARATION_ONLY"', '"state": "HOLD_READONLY_PRECHECK_PREPARATION_ONLY"')
host = host.replace('"effect_executed": False', '"effect_executed": False')
ast.parse(host)
assert ".run_precheck(" in host and "modules['coordinator'].run(" not in host
assert 'retained.reconstruct()' not in host
(NEW / "observe_precheck_once.py").write_text(host, newline="\n")
print(NEW)
