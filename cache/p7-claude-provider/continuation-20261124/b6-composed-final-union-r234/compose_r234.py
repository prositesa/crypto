from pathlib import Path
import ast,hashlib,json,re
P=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124');R=P/'b6-composed-final-union-r234';S=R/'shadow';R23=P/'b6-security-calls-union-r23/source';R4=P/'b6-special-scenarios-r4/source'
def read(root,rel):return (root/rel).read_text(encoding='utf-8')
def once(s,a,b):
 assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
def node(s,key):
 for n in ast.parse(s).body:
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==key:return n
  if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==key for t in n.targets):return n
  if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==key:return n
 raise KeyError(key)
def span(n):return min([n.lineno]+[x.lineno for x in getattr(n,'decorator_list',[])])-1,n.end_lineno
def sym(s,key):
 a,b=span(node(s,key));return ''.join(s.splitlines(keepends=True)[a:b])
def replace(s,key,fragment):
 a,b=span(node(s,key));lines=s.splitlines(keepends=True);return ''.join(lines[:a])+fragment.rstrip()+'\n'+''.join(lines[b:])
def insert(s,key,fragment):
 a,b=span(node(s,key));lines=s.splitlines(keepends=True);return ''.join(lines[:a])+fragment.rstrip()+'\n\n\n'+''.join(lines[a:])
def write(rel,s):
 ast.parse(s,filename=rel);p=S/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s,encoding='utf-8',newline='\n')
# Original global behavior table stays byte-identical; native special behavior is explicit.
rel='tests/unit/brain/fakecli/__init__.py';s=read(R23,rel);four=read(R4,rel)
s=replace(s,'BEHAVIOUR_KEYS',sym(four,'BEHAVIOUR_KEYS'));s=insert(s,'_checked_behaviour',sym(four,'RSS_ALLOCATION_MAX_BYTES'));s=replace(s,'_checked_behaviour',sym(four,'_checked_behaviour'))
s=once(s,'    ready_fd: int | None = None,\n','    ready_fd: int | None = None,\n    ready_path: Path | None = None,\n')
s=s.replace('    if public_canaries is not None:\n','    if ready_path is not None:\n        if not ready_path.is_absolute():\n            raise ValueError("ready_path must be an absolute public test notice")\n        document["ready_path"] = str(ready_path)\n    if public_canaries is not None:\n',1);write(rel,s)
rel='tests/unit/brain/fakecli/fake_cli.py';s=read(R23,rel);four=read(R4,rel)
s=replace(s,'BEHAVIOUR_KEYS',sym(four,'BEHAVIOUR_KEYS'));s=insert(s,'FakeConfigError',sym(four,'RSS_ALLOCATION_MAX_BYTES'))
s=replace(s,'_Plan',sym(s,'_Plan')+'    ready_path: str | None\n')
s=once(s,'set(config) not in (CONFIG_KEYS, CONFIG_KEYS | {"public_canaries"})','set(config) - {"public_canaries", "ready_path"} != CONFIG_KEYS')
s=once(s,'    if ready_fd is not None and (type(ready_fd) is not int or ready_fd <= STDERR_FD):','    ready_path = config.get("ready_path")\n    if ready_path is not None and (type(ready_path) is not str or not Path(ready_path).is_absolute()):\n        raise FakeConfigError("ready_path must be an absolute public test notice or null")\n    if ready_fd is not None and (type(ready_fd) is not int or ready_fd <= STDERR_FD):')
s=once(s,'fixture, given, argv[3:], behaviour, frozenset(env_allow), observe, ready_fd, public','fixture, given, argv[3:], behaviour, frozenset(env_allow), observe, ready_fd, public, ready_path')
s=insert(s,'main',sym(four,'_stdout_flood'))
main=sym(s,'main');main=once(main,'    _flood(1, _count(behaviour, "stdout_flood_bytes"))','    _stdout_flood(behaviour)');s=replace(s,'main',main)
a='''    if plan.ready_path is not None:
        target = Path(plan.ready_path)
        partial = target.with_name(target.name + ".partial")
        with partial.open("xb") as stream:
            stream.write(str(os.getpid()).encode("ascii"))
        partial.chmod(0o644)
        partial.replace(target)
    allocation = _count(behaviour, "rss_allocate_bytes")
    if allocation > RSS_ALLOCATION_MAX_BYTES:
        raise FakeConfigError("RSS fixture exceeds its declared allocation bound")
    if allocation:
        resident = bytearray(allocation)
        for offset in range(0, allocation, 4096):
            resident[offset] = 1
'''
s=once(s,'    _pause(sleep_s)\n',a+'    _pause(sleep_s)\n');write(rel,s)
# Fixture: retain e191/R23 outside B6 and merge the frozen special constructors/owners.
rel='tests/unit/deploy/test_brain_spawn_helper.py';s=read(R23,rel);four=read(R4,rel)
s=once(s,'from tests.unit.brain.fakecli import read_observation, write_fake','from tests.unit.brain.fakecli import behaviour_of, read_observation, write_fake')
s=once(s,'    from tests.unit.brain.cli_fixtures import Fixture\n','    from tests.unit.brain.cli_fixtures import Fixture\n\n    from trader_domain.brain_wire import BrainInvocationV1\n    from trader_safebox.attestd.server import AttestationPort, ExecutionPort\n    from trader_safebox.attestd.status_execution import HelperStatusExecution\n')
s=once(s,'from trader_harness.supervisor.invocation import _WorkPort','from trader_harness.supervisor.invocation import _WorkPort, context_of')
for module in ['tests.unit.deploy.brain_special_process','tests.unit.deploy.brain_special_status']:
 n=next(n for n in ast.parse(four).body if isinstance(n,ast.ImportFrom) and n.module==module)
 fragment=ast.get_source_segment(four,n);assert fragment is not None
 s=once(s,'from trader_domain.brain_catalog import ProviderId',fragment+'\n\nfrom trader_domain.brain_catalog import ProviderId')
s=once(s,'    PROCESS_SPECIAL_SCENARIOS,\n','    PROCESS_SPECIAL_SCENARIOS,\n    RSS_ALLOCATION_BYTES,\n')
fields='    public_canaries: dict[str, str] = field(default_factory=dict)\n    probe_target: tuple[int, int] | None = None\n    log_fd: int | None = None\n'
s=replace(s,'CorpusCase',sym(four,'CorpusCase')+fields);s=insert(s,'prepare_case',sym(four,'AdmissionCase')+fields)
stage=sym(four,'_b6_stage_profile');stage=once(stage,'    scenario: str, profiles: ProfileTable, observation: Path','    scenario: str, profiles: ProfileTable, observation: Path, *, public_canaries: dict[str, str] | None = None')
stage=once(stage,'    else:\n        launcher = write_fake(','    else:\n        chosen = behaviour_of(ProviderId.CLAUDE_CLI, scenario)\n        if scenario == "S20":\n            chosen.update(ignore_sigterm=True, rss_allocate_bytes=RSS_ALLOCATION_BYTES)\n        elif scenario == "S21":\n            chosen["hold_on_stdout_close"] = True\n        launcher = write_fake(')
stage=once(stage,'            observe=observation,','            observe=observation,\n            behaviour=chosen,\n            public_canaries=public_canaries,');s=insert(s,'prepare_case',stage)
prep=sym(four,'prepare_case');prep=once(prep,'    charter: bytes,\n','    charter: bytes,\n    public_canaries: dict[str, str] | None = None,\n');prep=once(prep,'_b6_stage_profile(scenario, profiles, observation)','_b6_stage_profile(scenario, profiles, observation, public_canaries=public_canaries)');prep=once(prep,'        invocation,\n','        invocation,\n        public_canaries={} if public_canaries is None else dict(public_canaries),\n');s=replace(s,'prepare_case',prep)
s=insert(s,'attestd_worker',sym(four,'_B6AttestServer'));s=replace(s,'attestd_worker',sym(four,'attestd_worker'))
runner=sym(four,'runner_worker');runner=once(runner,'    case: CorpusCase, *, clock_reads: dict[str, int]','    case: CorpusCase, *, clock_reads: dict[str, int], ready: tuple[int, int, int] | None = None');runner=once(runner,'    clock_reads["deadline_utc_ns"] =','    await security.guarded_ready(ready)\n    clock_reads["deadline_utc_ns"] =');s=replace(s,'runner_worker',runner)
for key in ['CorpusPolicy','helper_connection']:s=replace(s,key,sym(four,key))
for key in ['CorpusStatusPolicy','_b6_status_connection']:s=insert(s,'_b6_read_one',sym(four,key))
worker='''def _b6_worker(  # noqa: PLR0915 -- Fixed original native worker/handshake/result lifetime.
    role: str, case: CorpusCase | StatusCase | AdmissionCase, listener: socket.socket,
    report: int, proceed: int, finish: int, parent: int,
) -> None:
    assert role in {"attestd", "runner", "core-cancel", "proc-attacker"}
    custody = sys.modules["_governed_installed_role_control"]
    retained = {0, 1, 2, report, proceed}
    if role in {"attestd", "core-cancel"}:
        retained.add(listener.fileno())
    if role == "attestd":
        retained.add(finish)
    assert case.log_fd is not None
    os.dup2(case.log_fd, 1)
    os.dup2(case.log_fd, 2)
    helper._close_except(retained)
    custody._b6_worker_drop("runner" if role == "proc-attacker" else role, parent)
    guard_process()
    guarded_ns = SystemClock().monotonic_ns()
    assert _fd_set() == retained
    if role != "runner":
        packet = b"R" + guarded_ns.to_bytes(8, "big")
        assert os.write(report, packet) == len(packet)
        assert os.read(proceed, 1) == b"G"
        os.close(proceed)

    async def serve() -> None:
        assert not isinstance(case, AdmissionCase)
        ready, finished = asyncio.Event(), asyncio.Event()
        task = asyncio.create_task(attestd_worker(case, listener, ready=ready, finished=finished))
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await ready.wait()
            assert os.write(report, b"L") == 1
            assert await _b6_read_one(finish) == b"F"
            finished.set()
            await task
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            os.close(finish)

    try:
        with security.worker_debug():
            if role == "attestd":
                asyncio.run(serve())
                result: dict[str, object] = {"retired": True}
            elif role == "proc-attacker":
                assert os.getresuid() == (1131, 1131, 1131)
                assert case.probe_target is not None
                result = security.proc_open_attempts(case.probe_target[0])
            elif role == "core-cancel":
                assert isinstance(case, CorpusCase)
                assert case.invocation is not None
                result = asyncio.run(core_cancel_peer(case.invocation, cancel_hello(case.call.profile), listener, report, public_canaries=case.public_canaries))
            else:
                clock_reads: dict[str, int] = {}
                ready_pipe = (report, proceed, guarded_ns)
                value: BrainCallResult | AdmissionRefusal
                if isinstance(case, AdmissionCase):
                    execution_observation: dict[str, bool] = {}
                    value = asyncio.run(run_model_refusal(case.request, case.profiles.for_peer(1131), case.home, expected=case.expected, clock_reads=clock_reads, execution_observation=execution_observation, ready=ready_pipe))
                    full = {"reason": value.reason.value, "detail_code": value.detail_code}
                    result_scan = security.serialize_result_read(full, case.public_canaries)
                    result = {"result": regular_result_summary(value, clock_reads), "execution_observation": execution_observation, "result_scan": result_scan}
                elif isinstance(case, StatusCase):
                    status = asyncio.run(status_runner(case, clock_reads=clock_reads, ready=ready_pipe))
                    full_status = status.model_dump(mode="json")
                    result_scan = security.serialize_result_read(full_status, case.public_canaries)
                    result = {"result_type": "AccountStatusReportV1", "report": full_status, "clock": clock_reads, "result_scan": result_scan}
                elif case.scenario == "S19":
                    assert case.invocation is not None
                    result = asyncio.run(cancel_runner_session(case.invocation, cancel_hello(case.call.profile), case.call.profile, Path(case.binding.home), ready=ready_pipe))
                    result_scan = security.serialize_result_read(result, case.public_canaries)
                    result["result_scan"] = result_scan
                else:
                    value = asyncio.run(runner_worker(case, clock_reads=clock_reads, ready=ready_pipe))
                    actual_result = value.model_dump(mode="json") if isinstance(value, BrainCallResult) else {"reason": value.reason.value, "detail_code": value.detail_code}
                    result_scan = security.serialize_result_read(actual_result, case.public_canaries)
                    result = regular_result_summary(value, clock_reads)
                    result["result_scan"] = result_scan
            encoded = json.dumps(result, sort_keys=True, separators=(",", ":")).encode("ascii")
            assert os.write(report, encoded) == len(encoded)
    finally:
        sys.stdout.flush()
        sys.stderr.flush()
        os.close(report)
'''
s=replace(s,'_b6_worker',worker)
start=sym(s,'_b6_start_worker');start=once(start,'role: str, case: CorpusCase, listener:', 'role: str, case: CorpusCase | StatusCase | AdmissionCase, listener:');s=replace(s,'_b6_start_worker',start)
probe='''def _b6_probe_runner(
    runner: tuple[int, int, int, int, dict[str, object], int],
    case: CorpusCase | StatusCase | AdmissionCase, listener: socket.socket,
    children: list[tuple[int, int, int, int, dict[str, object], int]], log_fd: int,
) -> dict[str, object]:
    custody = sys.modules["_governed_installed_role_control"]
    target_before = _b6_target_check(runner)
    runner_birth = runner[4]["start_ticks"]
    assert type(runner_birth) is int
    attacker = _b6_start_worker("proc-attacker", replace(case, probe_target=(runner[0], runner_birth), log_fd=log_fd), listener, -1)
    children.append(attacker)
    assert custody._wait(attacker[0], 3) == 0
    attacker[4]["wait_status"] = 0
    probe = json.loads(os.read(attacker[2], 4096))
    target_after = _b6_target_check(runner)
    probe.update(attacker=attacker[4], target_pid=runner[0], target_start_ticks=runner_birth, target_guarded_mono_ns=runner[5], target_alive_before=True, target_alive_after=True, target_checks=[target_before, target_after])
    print("B6_PROC_OPEN " + json.dumps(probe, sort_keys=True), flush=True)  # noqa: T201 -- Bounded public kernel metadata only, never proc contents.
    security.require_proc_denial(probe)
    return probe


def _b6_collect_security(
    canaries: dict[str, str], probe: dict[str, object], observed: dict[str, object] | None,
    result_reads: list[dict[str, object]], log_fds: dict[str, int],
    children: list[tuple[int, int, int, int, dict[str, object], int]], *, root_logged: bool,
) -> dict[str, object]:
    reads: dict[str, list[dict[str, object]]] = {}
    if observed is not None:
        driver = observed["public_surface_reads"]
        assert isinstance(driver, dict)
        for surface in ("argv", "env", "stdin", "cwd"):
            row = driver[surface]
            assert isinstance(row, dict)
            reads[surface] = [row]
    reads["results"] = result_reads
    sources = [("root", os.getpid())] if root_logged else []
    sources.extend((str(child[4]["role"]), child[0]) for child in children)
    reads["logs"] = [security.read_owned_log(log_fds[role], pid, canaries) for role, pid in sources]
    absent = ("argv", "env", "stdin", "cwd") if observed is None else ()
    poison = security.summarize_reads(canaries, reads, unobserved_surfaces=absent)
    return {"poisoned_parent": poison, "proc_probe": probe}
'''
s=insert(s,'_native_composed_security_case',probe);write(rel,s)
print('prepared R234 fakes and real worker/client/observer union; native cell wiring next')
