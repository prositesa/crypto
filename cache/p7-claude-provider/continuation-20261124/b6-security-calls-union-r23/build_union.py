from pathlib import Path
import ast,hashlib,json,subprocess
ROOT=Path(r"C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124")
R=ROOT/"b6-security-calls-union-r23"
R2=ROOT/"b6-security-controls-r2/source"
R3=ROOT/"b6-call-scenarios-r3/source"
S=R/"shadow"
PATHS=("scripts/linux_gate.py","scripts/linux_si9_root_control.py","tests/unit/deploy/test_brain_spawn_helper.py","tests/unit/brain/fakecli/__init__.py","tests/unit/brain/fakecli/fake_cli.py","tests/unit/brain/test_fakecli.py","tests/unit/deploy/brain_security_controls.py","tests/unit/deploy/test_brain_security_controls.py","tests/unit/scaffold/test_linux_gate_brain_composed.py","tests/unit/deploy/brain_call_scenarios.py")
def read(root,rel):return (root/rel).read_text(encoding="utf-8")
def once(s,a,b):
 assert s.count(a)==1,(a,s.count(a))
 return s.replace(a,b)
def nodes(s):return ast.parse(s).body
def name(n):
 if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):return n.name
 if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name):return n.target.id
 if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name):return n.targets[0].id
 return None
def bounds(n):return min([n.lineno]+[d.lineno for d in getattr(n,"decorator_list",[])])-1,n.end_lineno
def symbol(s,key):
 n=next(n for n in nodes(s) if name(n)==key);a,b=bounds(n);return "".join(s.splitlines(keepends=True)[a:b])
def replace_symbol(s,key,fragment):
 n=next(n for n in nodes(s) if name(n)==key);a,b=bounds(n);lines=s.splitlines(keepends=True);return "".join(lines[:a])+fragment.rstrip()+"\n"+"".join(lines[b:])
def insert_before(s,key,fragment):
 n=next(n for n in nodes(s) if name(n)==key);a,b=bounds(n);lines=s.splitlines(keepends=True);return "".join(lines[:a])+fragment.rstrip()+"\n\n\n"+"".join(lines[a:])
def write(rel,s):
 ast.parse(s,filename=rel);p=S/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s,encoding="utf-8",newline="\n")
BASE_PATHS=set(subprocess.run(["git","-C","C:/Users/NSDAA/CRYPTO","ls-tree","-r","--name-only","e191dd12a31089c465ce56c54016e378a58c9b56","--",*PATHS],capture_output=True,text=True,check=True).stdout.splitlines())
for rel in PATHS:
 p=S/rel
 if rel in BASE_PATHS and not (R/"before"/rel).exists():
  t=R/"before"/rel;t.parent.mkdir(parents=True,exist_ok=True);t.write_bytes(p.read_bytes())
for rel in PATHS[3:8]:
 actual=R/"before"/rel
 if rel in BASE_PATHS:assert actual.read_bytes()==(ROOT/"b6-security-controls-r2/before"/rel).read_bytes(),rel
 write(rel,read(R2,rel))
write(PATHS[9],read(R3,PATHS[9]))
rel=PATHS[2];actual=read(R/"before",rel);two=read(R2,rel);three=read(R3,rel);s=actual
s=once(s,"from dataclasses import dataclass, replace","from dataclasses import dataclass, field, replace")
s=once(s,"from tests.unit.brain.cli_fixtures import load\n","")
s=once(s,"from tests.unit.brain.fakecli import fixture_path, read_observation, write_fake","from tests.unit.brain.fakecli import read_observation, write_fake")
s=once(s,"from tests.unit.brain.test_wire import call_request\n","from tests.unit.brain.test_wire import call_request\nfrom tests.unit.deploy import brain_security_controls as security\nfrom tests.unit.deploy.brain_call_scenarios import (\n    REGULAR_CALL_SCENARIOS,\n    assert_regular_result,\n    regular_fixture,\n    regular_result_summary,\n)\n")
s=once(s,"    from collections.abc import Callable, Iterator\n","    from collections.abc import Callable, Iterator\n\n    from tests.unit.brain.cli_fixtures import Fixture\n")
s=once(s,"from trader_domain.brain_wire import BrainCallRequest, BrainCallResult, BrainReason, CallOutcome","from trader_domain.brain_wire import BrainCallRequest, BrainCallResult")
case=symbol(three,"CorpusCase")+"    public_canaries: dict[str, str] = field(default_factory=dict)\n    probe_target: tuple[int, int] | None = None\n    log_fd: int | None = None\n"
s=replace_symbol(s,"CorpusCase",case)
prep=symbol(three,"prepare_case")
prep=once(prep,"    charter: bytes,\n","    charter: bytes,\n    public_canaries: dict[str, str] | None = None,\n")
prep=once(prep,"launcher = write_fake(binary_dir, ProviderId.CLAUDE_CLI, scenario, observe=observation)","launcher = write_fake(binary_dir, ProviderId.CLAUDE_CLI, scenario, observe=observation, public_canaries=public_canaries)")
prep=once(prep,"scenario, request, context, call, table, binding, rendered, observation, tree, expected","scenario, request, context, call, table, binding, rendered, observation, tree, expected, {} if public_canaries is None else dict(public_canaries)")
s=replace_symbol(s,"prepare_case",prep)
runner=symbol(three,"runner_worker")
runner=once(runner,"    case: CorpusCase, *, clock_reads: dict[str, int]","    case: CorpusCase, *, clock_reads: dict[str, int], ready: tuple[int, int, int] | None = None")
ready=symbol(two,"runner_worker");ready=ready[ready.index("    if ready is not None:"):ready.index("    result = await runner.run")]
runner=once(runner,'    clock_reads["deadline_utc_ns"] =',ready+'    clock_reads["deadline_utc_ns"] =')
s=replace_symbol(s,"runner_worker",runner)
s=replace_symbol(s,"helper_connection",symbol(three,"helper_connection"))
worker=symbol(two,"_b6_worker")
a='''            value = asyncio.run(runner_worker(case, ready=(report, proceed, guarded_ns)))
            assert isinstance(value, BrainCallResult)
            result = {
                "outcome": value.outcome.value,
                "reason": None if value.reason is None else value.reason.value,
                "detail_code": value.detail_code,
                "result_scan": security.serialize_result_read(
                    value.model_dump(mode="json"), case.public_canaries
                ),
            }
'''
b='''            clock_reads: dict[str, int] = {}
            value = asyncio.run(runner_worker(case, ready=(report, proceed, guarded_ns), clock_reads=clock_reads))
            # Scan the complete actual return before projecting the receipt summary.
            # AdmissionRefusal's actual dataclass has only reason/detail_code.
            actual_result = (
                value.model_dump(mode="json")
                if isinstance(value, BrainCallResult)
                else {"reason": value.reason.value, "detail_code": value.detail_code}
            )
            result_scan = security.serialize_result_read(actual_result, case.public_canaries)
            result = regular_result_summary(value, clock_reads)
            result["result_scan"] = result_scan
'''
a="".join("    "+line for line in a.splitlines(keepends=True));b="".join("    "+line for line in b.splitlines(keepends=True))
worker=once(worker,a,b);s=replace_symbol(s,"_b6_worker",worker)
start=symbol(actual,"_b6_start_worker")
start=once(start,'role: str, case: CorpusCase, listener: socket.socket, finish: int','role: str, case: CorpusCase, listener: socket.socket, finish: int, *, release: bool = True')
start=start.replace('tuple[int, int, int, int, dict[str, object]]:', 'tuple[int, int, int, int, dict[str, object], int]:')
start=once(start,'        assert os.read(reader, 1) == b"R"','        packet = os.read(reader, 9)\n        assert len(packet) == 9\n        assert packet[:1] == b"R"\n        guarded_ns = int.from_bytes(packet[1:], "big")')
start=once(start,'custody._release_native_child(pid, pidfd, "brain-" + role)','custody._release_native_child(pid, pidfd, "brain-runner" if role == "proc-attacker" else "brain-" + role)')
start=once(start,'        assert os.write(go_write, b"G") == 1\n        result = pid, pidfd, reader, go_write, witness','        if release:\n            assert os.write(go_write, b"G") == 1\n        result = pid, pidfd, reader, go_write, witness, guarded_ns')
s=replace_symbol(s,"_b6_start_worker",start)
native=symbol(two,"_native_composed_security_case")
native=once(native,'assert scenario in {"S01", "S09"}','assert scenario in REGULAR_CALL_SCENARIOS')
native=once(native,'        os.close(finish_read)\n        finish_read = -1','        closing, finish_read = finish_read, -1\n        os.close(closing)')
native=once(native,'            helper_connection(case, connection, fixture=fixture)','            image_exit = helper_connection(case, connection, fixture=fixture)')
native=once(native,'            "runner": runner_data,','            "runner": runner_data,\n            "image_exit": {\n                "reason": image_exit.reason,\n                "wait_status": image_exit.wait_status,\n                "peak_rss_bytes": image_exit.peak_rss_bytes,\n                "cleanup": image_exit.cleanup,\n                "protocol_version": image_exit.protocol_version,\n            },')
actual_final=symbol(actual,"native_composed_case");actual_final=actual_final[actual_final.rindex('    finally:\n        # The ORIGINAL Root owner'):]
actual_final=once(actual_final,'(finish_read, finish_write, *(fd for child in children for fd in child[1:4]))','(finish_read, finish_write, *log_fds.values(), *(fd for child in children for fd in child[1:4]))')
native=native[:native.rindex('    finally:\n        # The ORIGINAL Root owner')]+actual_final
s=replace_symbol(s,"native_composed_case",native+'\n\n'+symbol(two,"_b6_target_check")+'\n\n'+symbol(two,"native_composed_case"))
write(rel,s)
rel=PATHS[1];s=read(R/"before",rel);three=read(R3,rel)
s=replace_symbol(s,'B6_FORMAT',symbol(three,'B6_FORMAT')+'\n'+symbol(three,'B6_SCENARIOS'))
export=symbol(s,'_b6_export');tests=next(n for n in ast.walk(ast.parse(symbol(three,'_b6_export'))) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='tests')
assert all(not isinstance(el,ast.Name) or el.id=='B6_FIXTURE' for el in tests.value.elts)
newtests={PATHS[2] if isinstance(el,ast.Name) else ast.literal_eval(el) for el in tests.value.elts}|{'tests/unit/deploy/brain_security_controls.py'}
oldset=next(n for n in ast.walk(ast.parse(export)) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='tests')
oldsrc=ast.get_source_segment(export,oldset.value);assert oldsrc is not None
export=once(export,oldsrc,'{\n        B6_FIXTURE,\n'+''.join('        '+repr(x)+',\n' for x in sorted(newtests) if x!=PATHS[2])+'    }');s=replace_symbol(s,'_b6_export',export)
s=once(s,'for scenario in ("S01", "S09"):','for scenario in B6_SCENARIOS:');s=once(s,'"scenarios": ["S01", "S09"],','"scenarios": list(B6_SCENARIOS),')
s=once(s,'"""First S01/S09 lower-chain fixture only; no provider/SF1/account acceptance."""','"""Eighteen ordinary calls with public security controls; no whole-B6 or account acceptance."""')
pin=hashlib.sha256((S/PATHS[2]).read_bytes()).hexdigest();s=replace_symbol(s,'B6_FIXTURE_SHA256',f'B6_FIXTURE_SHA256 = "{pin}"');write(rel,s)
rel=PATHS[0];s=read(R/"before",rel);two=read(R2,rel);three=read(R3,rel)
required=ast.literal_eval(next(n for n in nodes(three) if name(n)=='_BRAIN_COMPOSED_REQUIRED_SOURCE').value.args[0])|{'tests/unit/deploy/brain_security_controls.py'}
s=replace_symbol(s,'_BRAIN_COMPOSED_REQUIRED_SOURCE','_BRAIN_COMPOSED_REQUIRED_SOURCE: Final = frozenset(\n    {\n'+''.join('        '+repr(x)+',\n' for x in sorted(required))+'    }\n)')
for key in ['_BRAIN_COMPOSED_EXPECTATIONS','_BRAIN_COMPOSED_SCENARIOS','_BRAIN_COMPOSED_CAPTURED_RESET_NS','_BRAIN_COMPOSED_ANSWER_SHA256','_BRAIN_COMPOSED_MAX_EXIT','_BRAIN_COMPOSED_MAX_SIGNAL','_BRAIN_COMPOSED_MAX_WAIT_STATUS']:
 s=insert_before(s,'_BRAIN_COMPOSED_CASE_COUNT',symbol(three,key))
s=replace_symbol(s,'_BRAIN_COMPOSED_CASE_COUNT',symbol(three,'_BRAIN_COMPOSED_CASE_COUNT'))
keys=[name(n) for n in nodes(two) if name(n) and name(n).startswith('_BRAIN_COMPOSED_') and name(n) not in {name(n) for n in nodes(s)}]
for key in keys:s=insert_before(s,'_BRAIN_COMPOSED_CASE_COUNT',symbol(two,key))
for key in ['_brain_composed_readings_refused','_brain_composed_runner_refused','_brain_composed_image_exit_refused']:
 s=insert_before(s,'brain_composed_native_findings',symbol(three,key))
for key in ['_brain_composed_surface_read_refused','_brain_composed_poison_refused','_brain_composed_target_checks_refused','_brain_composed_proc_refused','_brain_composed_security_refused']:
 s=insert_before(s,'brain_composed_native_findings',symbol(two,key))
parser=symbol(three,'brain_composed_native_findings');parser=once(parser,'            "image_exit",','            "image_exit",\n            "security",')
needle='''            workers.add((child["pid"], child["start_ticks"]))
    if (
        len(workers) != _BRAIN_COMPOSED_CASE_COUNT * _BRAIN_COMPOSED_WORKER_COUNT'''
replacement='''            workers.add((child["pid"], child["start_ticks"]))
        if _brain_composed_security_refused(case, report["root_pid"]):
            return failure
        attacker = case["security"]["proc_probe"]["attacker"]
        workers.add((attacker["pid"], attacker["start_ticks"]))
    if (
        len(workers) != _BRAIN_COMPOSED_CASE_COUNT * (_BRAIN_COMPOSED_WORKER_COUNT + _BRAIN_COMPOSED_SECURITY_WORKER_COUNT)'''
parser=once(parser,needle,replacement);s=replace_symbol(s,'brain_composed_native_findings',parser)
s=once(s,'"NATIVE_BRAIN_B6_COMPOSED_TWO_CASES_ONLY"','"NATIVE_BRAIN_B6_COMPOSED_REGULAR_CALLS_SECURITY_ONLY"');write(rel,s)
rel=PATHS[8];actual=read(R/"before",rel);two=read(R2,rel);three=read(R3,rel);s=actual
s=once(s,'import errno\n','import errno\nimport hashlib\n')
s=insert_before(s,'RUN',symbol(three,'SCENARIOS')+'\n'+symbol(three,'EXPECTED'))
grammar=symbol(three,'_grammar_data');grammar=once(grammar,'                "observation": {','                "security": _security_grammar_data(pid),\n                "observation": {');grammar=once(grammar,'"stdin_sha256": "5" * 64','"stdin_sha256": hashlib.sha256(b"synthetic-stdin").hexdigest()');s=replace_symbol(s,'_grammar_data',grammar)
existing={name(n) for n in nodes(s)}
for n in nodes(two):
 key=name(n)
 if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and key not in existing:
  s+='\n\n'+symbol(two,key);existing.add(key)
for n in nodes(three):
 key=name(n)
 if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and key not in existing:
  s+='\n\n'+symbol(three,key);existing.add(key)
s+='''\n\n@pytest.mark.parametrize("scenario", SCENARIOS)
def test_security_controls_cover_every_declared_regular_call(scenario: str) -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["cases"][SCENARIOS.index(scenario)]
    poison = case["security"]["poisoned_parent"]
    poison["surface_reads"]["results"][0]["hits"] = 1
    _refresh_read_aggregates(poison, "results")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_admission_refusal_keeps_its_own_security_observations() -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["cases"][SCENARIOS.index("S12")]
    clock = case["runner"]["clock"]
    case["runner"] = {"result_type": "AdmissionRefusal", "reason": "PROV.VERSION_MISMATCH", "detail_code": "response_version", "clock": clock}
    assert gate.brain_composed_native_findings(result, inputs, RUN) == []
    poison = case["security"]["poisoned_parent"]
    poison["surface_reads"]["results"][0]["hits"] = 1
    _refresh_read_aggregates(poison, "results")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_last_cell_cannot_reuse_a_previous_cells_security_process() -> None:
    result, inputs = _grammar_data()
    cases = result["root_control"]["cases"]
    prior = cases[0]["security"]["proc_probe"]["attacker"]
    later = cases[-1]["security"]["proc_probe"]["attacker"]
    later.update(pid=prior["pid"], start_ticks=prior["start_ticks"])
    assert gate.brain_composed_native_findings(result, inputs, RUN)
'''
write(rel,s)
(R/'SOURCE_PATHS_PENDING.json').write_text(json.dumps({'paths':PATHS,'fixture_sha256_pre_format':pin,'source_base':'actuale191','source_adopted':False,'runtime_executed':False},indent=2)+'\n')
print('prepared contextual union10',pin)
